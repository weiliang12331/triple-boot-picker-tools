$ErrorActionPreference='Stop'
$outdir=$PSScriptRoot
$p=Get-Partition -DriveLetter G
$d=$p | Get-Disk
$v=Get-Volume -DriveLetter G
$expectedSerial='01014653488660cbf4f4'
$expectedDisk='{c4bc790c-8512-4766-ae10-67a073d5e046}'
$expectedPart='{530ffed3-2e7b-4792-af0b-d793b147776c}'
$identity=[pscustomobject]@{
 Timestamp=(Get-Date -Format o)
 ReadOnly=$true
 Scope='Fresh round-2 G: identity only; not another full 951-file audit'
 Disk=($d | Select-Object Number,FriendlyName,SerialNumber,UniqueId,Guid,BusType,PartitionStyle,Size,LogicalSectorSize,PhysicalSectorSize)
 Partition=($p | Select-Object DiskNumber,PartitionNumber,DriveLetter,Guid,GptType,Offset,Size,AccessPaths)
 Volume=($v | Select-Object DriveLetter,FileSystem,FileSystemLabel,Size,HealthStatus,OperationalStatus)
 IdentityMatches=($d.SerialNumber -eq $expectedSerial -and $d.Guid -eq $expectedDisk -and $d.Size -eq 61530439680 -and $d.BusType -eq 'USB' -and $p.Guid -eq $expectedPart -and $p.Offset -eq 1048576 -and $p.Size -eq 61529325568 -and $v.FileSystem -eq 'FAT32')
}
$identity | ConvertTo-Json -Depth 7 | Set-Content -LiteralPath (Join-Path $outdir 'current-usb-identity.json') -Encoding UTF8
$identity | ConvertTo-Json -Depth 7
if (-not $identity.IdentityMatches) { throw 'Unexpected USB identity; stop key-file reread.' }
