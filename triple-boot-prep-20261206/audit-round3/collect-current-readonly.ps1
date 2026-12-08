# Round 3, strictly read-only sources; all outputs are beside this script.
$ErrorActionPreference = 'Stop'
$outDir = $PSScriptRoot
$expectedOut = 'D:\Administrator\MyDocuments\deepseek-harness\default-workspace\triple-boot-prep-20261206\audit-round3'
if ($outDir -ne $expectedOut) { throw 'Unexpected output directory' }
$inv = [ordered]@{
  Time = (Get-Date -Format o)
  Processor = @(Get-CimInstance Win32_Processor | Select-Object Name,ProcessorId)
  Graphics = @(Get-CimInstance Win32_VideoController | Select-Object Name,PNPDeviceID,DriverVersion)
  Network = @(Get-CimInstance Win32_NetworkAdapter | Where-Object {$_.PNPDeviceID -and ($_.PNPDeviceID -match '^(PCI|BTH)\\')} | Select-Object Name,PNPDeviceID,NetConnectionStatus)
  Firmware = @(Get-CimInstance Win32_BIOS | Select-Object Manufacturer,SMBIOSBIOSVersion,ReleaseDate)
  Computer = @(Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer,Model)
  UEFISecureBoot = (Confirm-SecureBootUEFI)
  D_EFI_Exists = (Test-Path -LiteralPath 'D:\EFI')
  KeyFiles = @(Get-Item -LiteralPath 'H:\EFI\OC\config.plist','H:\EFI\OC\OpenCore.efi','H:\EFI\BOOT\BOOTx64.efi','H:\EFI\ubuntu\grubx64.efi' | ForEach-Object { [ordered]@{Path=$_.FullName;Length=$_.Length;LastWriteTime=$_.LastWriteTime.ToString('o');SHA256=(Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()} })
}
$inv | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $outDir 'hardware-current-round3.json') -Encoding utf8
$partitions = @(Get-Partition | Select-Object DiskNumber,PartitionNumber,DriveLetter,Type,GptType,Guid,Size,Offset,AccessPaths)
$partitions | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $outDir 'partitions-current-round3.json') -Encoding utf8
@(Get-Disk | Select-Object Number,FriendlyName,BusType,PartitionStyle,Size,IsBoot,IsSystem,OperationalStatus) | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $outDir 'disks-current-round3.json') -Encoding utf8
$monitors = @(Get-PnpDevice -Class Monitor | ForEach-Object {
  $dev = $_
  $props = @(Get-PnpDeviceProperty -InstanceId $dev.InstanceId -KeyName 'DEVPKEY_Device_Parent','DEVPKEY_Device_BusReportedDeviceDesc' -ErrorAction SilentlyContinue | Select-Object KeyName,Data)
  [ordered]@{Status=$dev.Status;FriendlyName=$dev.FriendlyName;InstanceId=$dev.InstanceId;Properties=$props}
})
$monitors | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $outDir 'monitor-current-round3.json') -Encoding utf8
$firmware = @(& bcdedit.exe /enum firmware 2>&1)
if ($LASTEXITCODE -ne 0) { throw ('Read-only bcdedit enumeration failed: '+$LASTEXITCODE) }
$firmware | Set-Content -LiteralPath (Join-Path $outDir 'firmware-current-round3.txt') -Encoding utf8
$roots = @('E:\mac','D:\Hackintosh-Handoff-20261129','D:\Administrator\Desktop\2026-12-5黑苹果备份')
$rootEvidence = @($roots | ForEach-Object { $rootPath = $_; [ordered]@{Root=$rootPath;Exists=(Test-Path -LiteralPath $rootPath);Entries=@(Get-ChildItem -LiteralPath $rootPath -Force | Select-Object Name,FullName,Mode,Length,LastWriteTime)} })
$rootEvidence | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $outDir 'media-roots-current.json') -Encoding utf8
$inv | ConvertTo-Json -Depth 12
