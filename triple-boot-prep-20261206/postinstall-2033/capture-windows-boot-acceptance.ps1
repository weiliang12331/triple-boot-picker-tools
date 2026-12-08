[CmdletBinding()]
param([ValidateSet('Before','After')][string]$Phase='After')
# Read system sources and write only a unique evidence report beside this script.
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$out=Join-Path $root 'boot-final-20261207'
$baseline=Get-Content -LiteralPath (Join-Path $out 'final-windows-readback.json') -Raw -Encoding UTF8|ConvertFrom-Json
$inspection=Get-Content -LiteralPath (Join-Path $out 'current-boot-inspection.json') -Raw -Encoding UTF8|ConvertFrom-Json
$failures=[System.Collections.Generic.List[string]]::new()
$os=Get-CimInstance Win32_OperatingSystem
$fw=bcdedit.exe /enum firmware
$fwExit=$LASTEXITCODE
$fwText=$fw -join "`n"
$menuPriority=$fwExit -eq 0 -and $fwText -match '(?ms)^displayorder\s+\{31771732-f16e-11f1-ae9d-806e6f6e6963\}\s+\{bootmgr\}\s+\{0cc6bcc6-ec8a-11f1-bfc9-ba4c005534ff\}'
if(-not $menuPriority){$failures.Add('Firmware order differs from the verified unified-menu order')}
$pendingOneTime=$fwText -match '(?im)^bootsequence\s'
if($pendingOneTime){$failures.Add('A one-time firmware boot request is present; inspect before any new request')}
$protected=@()
foreach($file in $inspection.protectedEFI){
 $actual=(Get-FileHash -LiteralPath $file.path -Algorithm SHA256).Hash
 $match=$actual -eq $file.sha256
 if(-not $match){$failures.Add('Protected EFI mismatch: '+$file.path)}
 $protected += [ordered]@{path=$file.path;sha256=$actual;matches=$match}
}
$partitions=@(Get-Partition|Select-Object DiskNumber,PartitionNumber,Guid,Offset,Size,GptType,DriveLetter)
foreach($label in @('HYV','YMTC')){
 $expected=$inspection.rawDisks.$label
 $disk=@(Get-Disk|Where-Object{($_.Guid -replace '[{}]','') -eq $expected.diskGUID})
 if($disk.Count -ne 1 -or $disk[0].Size -ne 1024209543168){$failures.Add('Disk identity differs: '+$label);continue}
 $live=@($partitions|Where-Object{$_.DiskNumber -eq $disk[0].Number})
 if($live.Count -ne @($expected.partitions).Count){$failures.Add('Partition count differs: '+$label)}
 foreach($p in $expected.partitions){
  $same=@($live|Where-Object{($_.Guid -replace '[{}]','') -eq $p.guid})
  if($same.Count -ne 1 -or $same[0].Offset -ne $p.offset -or $same[0].Size -ne $p.bytes -or ($same[0].GptType -replace '[{}]','') -ne $p.type){$failures.Add('Partition identity/geometry differs: '+$p.guid)}
 }
}
$vol=Get-Volume -DriveLetter F
$dirty=(Get-CimInstance Win32_Volume -Filter "DriveLetter='F:'").DirtyBitSet
if($vol.Size -ne 107374178304 -or [string]$vol.HealthStatus -ne 'Healthy' -or $dirty){$failures.Add('Restored F is not the expected clean/healthy NTFS volume')}
$task=Get-ScheduledTask -TaskName 'DSH-Triboot-AutoMigration-20261206'
if([string]$task.State -ne 'Disabled' -or $task.Settings.Enabled){$failures.Add('Migration task is unexpectedly enabled')}
$newWindowsBoot=[DateTimeOffset]$os.LastBootUpTime -gt [DateTimeOffset]::Parse($baseline.boot)
if($Phase -eq 'After' -and -not $newWindowsBoot){$failures.Add('No new Windows boot has occurred since the final-priority baseline')}
$report=[ordered]@{
 observedAt=(Get-Date -Format o)
 phase=$Phase
 OS=$os.Caption
 WindowsBoot=$os.LastBootUpTime.ToString('o')
 baselineWindowsBoot=$baseline.boot
 newWindowsBootObserved=$newWindowsBoot
 firmwarePriorityMatches=$menuPriority
 pendingOneTimeBoot=$pendingOneTime
 firmwareQueryExit=$fwExit
 firmware=$fwText
 protectedEFI=$protected
 partitionIdentitiesAndGeometryMatch=(@($failures|Where-Object{$_ -match 'Partition|Disk identity'}).Count -eq 0)
 partitions=$partitions
 FFileSystemBytes=$vol.Size
 FHealth=[string]$vol.HealthStatus
 FDirty=$dirty
 migrationTaskState=[string]$task.State
 validationFailures=@($failures)
 systemReadbackPassed=($failures.Count -eq 0)
 physicalMenuSeen='Requires user observation; not inferred from Windows boot'
 actualMenuChoice='Requires user confirmation'
 macOSCurrentNativeAcceptance='Not established by this Windows report'
 wholeThreeSystemAcceptance=$false
 sourceSystemModified=$false
 restartRequested=$false
}
$path=Join-Path $out ('windows-acceptance-'+$Phase.ToLower()+'-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff')+'-'+[guid]::NewGuid().ToString('N')+'.json')
$report|ConvertTo-Json -Depth 8|Set-Content -LiteralPath $path -Encoding UTF8
[ordered]@{report=$path;phase=$Phase;systemReadbackPassed=$report.systemReadbackPassed;newWindowsBootObserved=$newWindowsBoot;validationFailures=@($failures);physicalMenuStillRequiresUser=$true;restartRequested=$false}|ConvertTo-Json -Depth 4
if($failures.Count){exit 1}
