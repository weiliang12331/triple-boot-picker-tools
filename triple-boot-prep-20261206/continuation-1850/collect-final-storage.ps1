$ErrorActionPreference='Stop'
$dest=Join-Path $PSScriptRoot 'storage-current.json'
$snapshot=[ordered]@{
  SampledAt=(Get-Date).ToString('o')
  Disks=@(Get-Disk | Select-Object Number,FriendlyName,Guid,PartitionStyle,BusType,Size,LogicalSectorSize,PhysicalSectorSize,HealthStatus,IsBoot,IsSystem)
  Partitions=@(Get-Partition | Select-Object DiskNumber,PartitionNumber,DriveLetter,Guid,GptType,Offset,Size,IsBoot,IsSystem)
  Volumes=@(Get-Volume | Where-Object DriveLetter | Select-Object DriveLetter,FileSystemLabel,FileSystem,HealthStatus,OperationalStatus,Size,SizeRemaining)
}
$snapshot | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $dest -Encoding UTF8
& bcdedit.exe /enum firmware | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'firmware-current.txt') -Encoding UTF8
if($LASTEXITCODE -ne 0){throw 'Firmware query failed'}
& bcdedit.exe /enum all | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'bcd-current.txt') -Encoding UTF8
if($LASTEXITCODE -ne 0){throw 'BCD query failed'}
& powercfg.exe /a | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'power-state.txt') -Encoding UTF8
& manage-bde.exe -status | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'bitlocker-status.txt') -Encoding UTF8
if($LASTEXITCODE -ne 0){throw 'BitLocker status query failed'}
& fsutil.exe dirty query I: | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'dirty-I.txt') -Encoding UTF8
& fsutil.exe dirty query F: | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'dirty-F.txt') -Encoding UTF8
Write-Output ('Storage and boot state saved: '+$dest)
