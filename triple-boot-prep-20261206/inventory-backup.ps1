$ErrorActionPreference = 'Stop'
$taskRoot = 'D:\Administrator\Desktop\三系统安装准备-2026-12-06'
$backupRoot = Join-Path $taskRoot '01-安装前备份'
$evidenceRoot = Join-Path $taskRoot '02-检查记录'
New-Item -ItemType Directory -Path $taskRoot, $backupRoot, $evidenceRoot -Force | Out-Null
function Save-Json($value, $name) {
    $value | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $evidenceRoot $name) -Encoding UTF8
}
$inventory = [ordered]@{
    sampledAt = (Get-Date -Format o)
    system = @(Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer, Model, TotalPhysicalMemory)
    cpu = @(Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors)
    gpu = @(Get-CimInstance Win32_VideoController | Select-Object Name, PNPDeviceID, DriverVersion)
    bios = @(Get-CimInstance Win32_BIOS | Select-Object Manufacturer, SMBIOSBIOSVersion, ReleaseDate)
    disks = @(Get-Disk | Select-Object Number, FriendlyName, SerialNumber, Guid, UniqueId, PartitionStyle, BusType, Size, LogicalSectorSize, PhysicalSectorSize, IsBoot, IsSystem, OperationalStatus)
    partitions = @(Get-Partition | Select-Object DiskNumber, PartitionNumber, DriveLetter, Guid, GptType, Type, Offset, Size, IsBoot, IsSystem, AccessPaths)
    volumes = @(Get-Volume | Select-Object DriveLetter, FileSystemLabel, FileSystem, Size, SizeRemaining, HealthStatus, Path)
    network = @(Get-NetAdapter -Physical | Select-Object Name, InterfaceDescription, Status, LinkSpeed)
}
try { $inventory['secureBoot'] = Confirm-SecureBootUEFI } catch { $inventory['secureBootError'] = $_.Exception.Message }
try { $inventory['bitlocker'] = @(Get-BitLockerVolume | Select-Object MountPoint, VolumeStatus, ProtectionStatus, EncryptionPercentage) } catch { $inventory['bitlockerError'] = $_.Exception.Message }
Save-Json $inventory '01-当前硬件磁盘.json'
(& bcdedit.exe /enum firmware 2>&1 | Out-String) | Set-Content -LiteralPath (Join-Path $backupRoot '固件启动项-原始.txt') -Encoding UTF8
(& bcdedit.exe /enum all 2>&1 | Out-String) | Set-Content -LiteralPath (Join-Path $backupRoot 'Windows启动项-原始.txt') -Encoding UTF8
$bcdExport = Join-Path $backupRoot 'Windows-BCD-export'
if (Test-Path -LiteralPath $bcdExport) { throw 'Backup destination already contains a BCD export; refusing overwrite' }
& bcdedit.exe /export $bcdExport
if ($LASTEXITCODE -ne 0) { throw 'BCD export failed' }
(& bcdedit.exe /store $bcdExport /enum all 2>&1 | Out-String) | Set-Content -LiteralPath (Join-Path $backupRoot 'Windows-BCD-export-可读验证.txt') -Encoding UTF8
if ($LASTEXITCODE -ne 0) { throw 'Exported BCD cannot be read' }
$espPartition = Get-Partition -DriveLetter H
if (($espPartition.Guid -replace '[{}]', '') -ne '41da0cd0-3d14-4b4a-b951-ad0241214134') { throw 'H: EFI partition identity changed; no backup read attempted' }
if (-not (Test-Path -LiteralPath 'H:\EFI\Microsoft\Boot\bootmgfw.efi')) { throw 'Windows bootloader missing on expected ESP' }
$espBackup = Join-Path $backupRoot '当前ESP-H'
New-Item -ItemType Directory -Path $espBackup -Force | Out-Null
$espFiles = @(Get-ChildItem -LiteralPath 'H:\' -Force -File -Recurse -ErrorAction Stop | Where-Object { $_.FullName -notmatch '(?i)\\System Volume Information\\|\\\$RECYCLE\.BIN\\|\\Microsoft\\Boot\\BCD(?:\.LOG\d*)?$' })
$copied = 0
foreach ($sourceFile in $espFiles) {
    $relative = $sourceFile.FullName.Substring(3)
    $targetFile = Join-Path $espBackup $relative
    $targetDirectory = Split-Path -Parent $targetFile
    New-Item -ItemType Directory -Path $targetDirectory -Force | Out-Null
    Copy-Item -LiteralPath $sourceFile.FullName -Destination $targetFile -ErrorAction Stop
    $copied++
}
$hashRecords = @()
foreach ($sourceFile in $espFiles) {
    $relative = $sourceFile.FullName.Substring(3)
    $targetFile = Join-Path $espBackup $relative
    $sourceHash = (Get-FileHash -LiteralPath $sourceFile.FullName -Algorithm SHA256).Hash
    $targetHash = (Get-FileHash -LiteralPath $targetFile -Algorithm SHA256).Hash
    $hashRecords += [pscustomobject]@{ path = $relative; bytes = $sourceFile.Length; sourceSHA256 = $sourceHash; backupSHA256 = $targetHash; matches = ($sourceHash -eq $targetHash) }
}
Save-Json $hashRecords '02-ESP备份逐文件校验.json'
$failures = @($hashRecords | Where-Object { -not $_.matches })
$summary = [pscustomobject]@{ completedAt = (Get-Date -Format o); source = 'H:\'; partitionGuid = $espPartition.Guid; backup = $espBackup; files = $copied; bytes = ($espFiles | Measure-Object Length -Sum).Sum; mismatches = $failures.Count; bcdExportReadable = $true; note = 'Live Microsoft BCD and its logs are represented by bcdedit export; running BCD files excluded from filesystem copy. No boot settings changed.' }
Save-Json $summary '03-备份结论.json'
$inventory | ConvertTo-Json -Depth 7
$summary | ConvertTo-Json -Depth 5
if ($failures.Count -ne 0) { throw 'EFI backup hash verification failed' }
