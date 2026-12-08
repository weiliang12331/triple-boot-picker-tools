$ErrorActionPreference = 'Stop'
$OutDir = $PSScriptRoot
function Save-Json($Name, $Value) { $Value | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $OutDir $Name) -Encoding UTF8 }
$Disks = @(Get-Disk | Select-Object Number,FriendlyName,SerialNumber,UniqueId,Guid,PartitionStyle,Size,BusType,IsBoot,IsSystem,IsOffline,IsReadOnly,LogicalSectorSize,PhysicalSectorSize)
$Partitions = @(Get-Partition | Select-Object DiskNumber,PartitionNumber,DriveLetter,Guid,GptType,Offset,Size,IsBoot,IsSystem,IsActive,AccessPaths)
$Volumes = @(Get-Volume | Select-Object DriveLetter,FileSystemLabel,FileSystem,Size,SizeRemaining,HealthStatus,OperationalStatus,UniqueId)
$Devices = @(Get-CimInstance Win32_DiskDrive | Select-Object Index,Model,SerialNumber,Size,InterfaceType,PNPDeviceID)
$Usb = @($Disks | Where-Object { $_.SerialNumber -eq '01014653488660cbf4f4' })
$Root = @($Partitions | Where-Object { $_.Guid -eq '{d3029082-0e07-4125-ad27-d8df9e35579a}' })
$Esp = @($Partitions | Where-Object { $_.Guid -eq '{41da0cd0-3d14-4b4a-b951-ad0241214134}' })
if ($Usb.Count -ne 1 -or $Usb[0].Size -ne 61530439680 -or $Usb[0].BusType -ne 'USB') { throw 'USB identity mismatch' }
if ($Root.Count -ne 1 -or $Root[0].Offset -ne 755774070784 -or $Root[0].Size -ne 161061273600) { throw 'Root partition identity mismatch' }
$RootDisk = @($Disks | Where-Object { $_.Number -eq $Root[0].DiskNumber })
if ($RootDisk.Count -ne 1 -or $RootDisk[0].FriendlyName -ne 'HYV1TBX3(HXY)' -or $RootDisk[0].Size -ne 1024209543168) { throw 'Root disk identity mismatch' }
if ($Esp.Count -ne 1 -or $Esp[0].GptType -ne '{c12a7328-f81f-11d2-ba4b-00a0c93ec93b}') { throw 'ESP identity mismatch' }
$UsbPart = @(Get-Partition -DiskNumber $Usb[0].Number | Select-Object DiskNumber,PartitionNumber,DriveLetter,Guid,GptType,Offset,Size)
$Checks = [ordered]@{
    Timestamp = (Get-Date).ToString('o'); ReadOnlyAudit = $true; PowerShell = $PSVersionTable.PSVersion.ToString()
    Disks = $Disks; Partitions = $Partitions; Volumes = $Volumes; Win32DiskDrive = $Devices
    UsbIdentityMatches = $true; RootIdentityMatches = $true; EspIdentityMatches = $true
    RootPartition = $Root[0]; RootDisk = $RootDisk[0]; EspPartition = $Esp[0]; UsbDisk = $Usb[0]; UsbPartitions = $UsbPart
    RootDirectoryListing = @(Get-ChildItem -LiteralPath ($Root[0].DriveLetter + ':\') -Force | Select-Object Name,Length,Attributes)
    Processor = @(Get-CimInstance Win32_Processor | Select-Object Name,Manufacturer,ProcessorId)
    Graphics = @(Get-CimInstance Win32_VideoController | Select-Object Name,PNPDeviceID,DriverVersion)
    Network = @(Get-CimInstance Win32_NetworkAdapter | Where-Object { $_.PhysicalAdapter } | Select-Object Name,PNPDeviceID,NetConnectionID,NetEnabled)
    Controllers = @(Get-PnpDevice -PresentOnly | Where-Object { $_.Class -in @('SCSIAdapter','Net','Display') } | Select-Object Status,Class,FriendlyName,InstanceId)
}
try { $Checks.SecureBootEnabled = Confirm-SecureBootUEFI } catch { $Checks.SecureBootQueryError = $_.Exception.Message }
Save-Json 'inventory.json' $Checks
$SelectedManifests = @('G:\casper\minimal.manifest.full','G:\casper\minimal.standard.live.manifest.full','G:\casper\minimal.standard.enhanced-secureboot.manifest.full')
$Hits = foreach ($Manifest in $SelectedManifests) {
    Select-String -LiteralPath $Manifest -Pattern '^(linux-(image|modules|generic|firmware)|nvidia|ubuntu-drivers|casper|grub-efi|shim-signed|firmware-sof|snapd)' | Select-Object Path,LineNumber,Line
}
Save-Json 'image-packages.json' @($Hits)
Write-Output ('Validated USB serial, root PARTUUID and ESP PARTUUID; evidence at ' + $OutDir)
