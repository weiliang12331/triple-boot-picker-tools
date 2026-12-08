[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$cfg=Get-Content -LiteralPath (Join-Path $root 'migration-config.json') -Raw -Encoding UTF8|ConvertFrom-Json
$auto='H:\EFI\triboot-auto'
$work=Join-Path $root 'f-recovery-20261207'
if(Test-Path -LiteralPath $work){throw 'Existing F recovery evidence must be inspected; do not repeat repair'}
$task=Get-ScheduledTask -TaskName 'DSH-Triboot-AutoMigration-20261206'
if([string]$task.State -ne 'Disabled'){throw 'Automatic continuation is not stopped'}
$active=@(Get-CimInstance Win32_Process|Where-Object{$_.Name -eq 'powershell.exe' -and $_.CommandLine -match '-File\s+"?[^\r\n]*Continue-AutoMigration\.ps1'})
if($active.Count){throw 'Another continuation process still exists'}
$state=Get-Content -LiteralPath (Join-Path $auto 'state.json') -Raw -Encoding UTF8|ConvertFrom-Json
if($state.token -ne $cfg.TOKEN -or $state.rootUUID -ne $cfg.TARGET_FS_UUID -or $state.phase -ne 'FAILED' -or $state.detail -notlike 'Cannot shrink a partition containing a volume with errors.*'){throw 'This is not the exact reviewed NTFS precheck failure'}
$native=Get-Content -LiteralPath (Join-Path $auto 'native-boot-verification.json') -Raw -Encoding UTF8|ConvertFrom-Json
$offline=Get-Content -LiteralPath (Join-Path $auto 'app-repair-result.json') -Raw -Encoding UTF8|ConvertFrom-Json
if($native.token -ne $cfg.TOKEN -or $native.rootUUID -ne $cfg.TARGET_FS_UUID -or $native.rootPARTUUID -ne $cfg.TARGET_PARTUUID -or $native.espPARTUUID -ne $cfg.ESP_PARTUUID -or $native.rootBootedNatively -ne $true -or $native.driverNativeCheckPassed -ne $true -or $native.desktopManagerActive -ne $true -or $native.kernel -ne $cfg.KERNEL_VERSION -or $null -eq $native.applicationInstallExit -or $native.applicationInstallExit -ne 0 -or $null -eq $native.applicationDiagnoseExit -or $native.applicationDiagnoseExit -ne 0){throw 'Actual native success evidence is incomplete'}
if($offline.token -ne $cfg.TOKEN -or $offline.repairID -ne 'web-cookie-20261207-01' -or $offline.targetPARTUUID -ne $cfg.TARGET_PARTUUID -or $offline.targetBytes -ne 161061273600 -or $offline.targetWasUnmountedForFinalCheck -ne $true -or $null -eq $offline.finalReadOnlyFsckExit -or $offline.finalReadOnlyFsckExit -ne 0 -or $offline.originalUbuntuAndFUntouched -ne $true -or [DateTimeOffset]::Parse($native.verifiedAt) -le [DateTimeOffset]::Parse($offline.completedAt)){throw 'Offline and native proof chain differs'}
$disk=@(Get-Disk|Where-Object{($_.Guid -replace '[{}]','') -eq $cfg.HYV_DISK_GUID})
if($disk.Count -ne 1 -or $disk[0].Size -ne 1024209543168){throw 'HYV disk identity changed'}
$expected=@(
 @{guid=$cfg.TARGET_PARTUUID;offset=[uint64]755774070784;size=[uint64]161061273600},
 @{guid=$cfg.SOURCE_PARTUUID;offset=[uint64]941429358592;size=[uint64]82778783744},
 @{guid=$cfg.OLD_ESP_PARTUUID;offset=[uint64]940302139392;size=[uint64]1127219200},
 @{guid=$cfg.F_PARTUUID;offset=[uint64]916835344384;size=[uint64]23466082304}
)
foreach($item in $expected){
 $part=@(Get-Partition -DiskNumber $disk[0].Number|Where-Object{($_.Guid -replace '[{}]','') -eq $item.guid})
 if($part.Count -ne 1 -or $part[0].Offset -ne $item.offset -or $part[0].Size -ne $item.size){throw 'Reviewed pre-restoration geometry changed'}
 if($item.guid -eq $cfg.F_PARTUUID -and [string]$part[0].DriveLetter -ne 'F'){throw 'Reviewed F drive assignment changed'}
}
if((Get-Volume -DriveLetter F).FileSystem -ne 'NTFS'){throw 'Reviewed F volume is not NTFS'}
$verification=Get-Content -LiteralPath (Join-Path $root 'retry-backup-content-verification.json') -Raw -Encoding UTF8|ConvertFrom-Json
$backup=@($verification.records|Where-Object{$_.name -eq 'F-before-space-restoration'})
if($backup.Count -ne 1 -or -not $verification.allBackupsReadbackVerified -or -not $verification.allCompressedArchivesRehashed -or $backup[0].decompressedReadbackVerified -ne $true -or $backup[0].sourceOffset -ne 916835344384 -or $backup[0].sourceBytes -ne 23466082304 -or (Get-Item -LiteralPath $backup[0].path).Length -ne $backup[0].archiveBytes -or (Get-FileHash -LiteralPath $backup[0].path -Algorithm SHA256).Hash -ne $backup[0].archiveSHA256){throw 'Recoverable F backup did not pass fresh rehash'}
New-Item -ItemType Directory -Path $work|Out-Null
foreach($name in @('state.json','native-boot-verification.json','app-repair-result.json','app-repair-archive.json')){Copy-Item -LiteralPath (Join-Path $auto $name) -Destination (Join-Path $work ('efi-before-'+$name))}
foreach($name in @('Continue-AutoMigration.ps1','automatic-migration-error.txt','windows-latest-state.json','windows-continuation-20261207-075056.log')){Copy-Item -LiteralPath (Join-Path $root $name) -Destination $work}
$before=@(Get-Partition -DiskNumber $disk[0].Number|Select-Object DiskNumber,PartitionNumber,Guid,Offset,Size,GptType,DriveLetter)
$before|ConvertTo-Json -Depth 4|Set-Content -LiteralPath (Join-Path $work 'partitions-before.json') -Encoding UTF8
$started=Get-Date -Format o
Start-Transcript -LiteralPath (Join-Path $work 'chkdsk-repair.log')|Out-Null
try {
 & chkdsk.exe F: /f /x
 $repairExit=$LASTEXITCODE
 if($repairExit -notin @(0,1)){throw "F NTFS repair failed: $repairExit"}
 & fsutil.exe dirty query F:
 if($LASTEXITCODE -ne 0){throw 'Dirty-state query failed'}
 $v=Get-CimInstance Win32_Volume -Filter "DriveLetter='F:'"
 if($v.DeviceID -ne ('\\?\Volume{'+$cfg.F_PARTUUID+'}\') -or $v.DirtyBitSet){throw 'Reviewed F remains dirty or volume identity changed'}
 $health=Get-Volume -DriveLetter F
 if([string]$health.HealthStatus -ne 'Healthy'){throw 'F is not healthy after repair'}
 $supported=Get-Partition -DriveLetter F|Get-PartitionSupportedSize
 if($supported.SizeMax -lt 23466082304){throw 'F does not support the existing geometry after repair'}
 $after=@(Get-Partition -DiskNumber $disk[0].Number|Select-Object DiskNumber,PartitionNumber,Guid,Offset,Size,GptType,DriveLetter)
 if(($before|ConvertTo-Json -Depth 4 -Compress) -ne ($after|ConvertTo-Json -Depth 4 -Compress)){throw 'Partition geometry changed during NTFS-only repair'}
 [ordered]@{startedAt=$started;completedAt=(Get-Date -Format o);repairExit=$repairExit;FBackupRehashed=$true;FDirtyBitSet=$v.DirtyBitSet;FHealth=[string]$health.HealthStatus;FPartitionBytes=23466082304;FFileSystemBytes=$health.Size;supportedMin=$supported.SizeMin;supportedMax=$supported.SizeMax;partitionGeometryUnchanged=$true;oldUbuntuAndESPStillPresent=$true;automaticContinuationInvoked=$false;restartRequested=$false}|ConvertTo-Json -Depth 5|Set-Content -LiteralPath (Join-Path $work 'ntfs-repair-result.json') -Encoding UTF8
} finally {Stop-Transcript|Out-Null}
Get-Content -LiteralPath (Join-Path $work 'ntfs-repair-result.json') -Raw -Encoding UTF8
