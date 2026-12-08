[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$receiptPath=Join-Path $root 'desktop-acceptance-boot.json'
if(Test-Path -LiteralPath $receiptPath){throw 'Desktop boot request already exists; reconcile it rather than repeat'}
$mutex=[System.Threading.Mutex]::new($false,'Global\DSH-Triboot-AutoMigration-20261206')
if(-not $mutex.WaitOne(0)){$mutex.Dispose();throw 'Another migration/boot operation is active'}
try {
 $cfg=Get-Content -LiteralPath (Join-Path $root 'migration-config.json') -Raw -Encoding UTF8|ConvertFrom-Json
 $state=Get-Content -LiteralPath 'H:\EFI\triboot-auto\state.json' -Raw -Encoding UTF8|ConvertFrom-Json
 if($state.phase -ne 'DONE' -or $state.appsOK -ne $true -or $state.token -ne $cfg.TOKEN -or $state.rootUUID -ne $cfg.TARGET_FS_UUID){throw 'Successful migration state is missing'}
 $audit=Get-Content -LiteralPath (Join-Path $root 'postrestore-audit-20261207\audit.json') -Raw -Encoding UTF8|ConvertFrom-Json
 if($audit.migrationState -ne 'DONE' -or $audit.GPT.'0'.exactReviewedLayout -ne $true -or $audit.GPT.'1'.exactReviewedLayout -ne $true -or @($audit.protectedEFI).Count -ne 3 -or @($audit.protectedEFI|Where-Object{$_.baselineMatch -ne $true}).Count){throw 'Independent layout/EFI audit is incomplete'}
 foreach($file in $audit.protectedEFI){if((Get-FileHash -LiteralPath $file.path -Algorithm SHA256).Hash -ne $file.sha256){throw 'Protected EFI changed after audit'}}
 $delivery=Get-Content -LiteralPath (Join-Path $root 'postrestore-audit-20261207\native-acceptance-delivery.json') -Raw -Encoding UTF8|ConvertFrom-Json
 if($delivery.bashSyntaxPassed -ne $true -or @($delivery.files).Count -ne 2 -or @($delivery.files|Where-Object{$_.readbackVerified -ne $true}).Count -ne 0){throw 'Native acceptance files are not verified'}
 foreach($file in $delivery.files){if((Get-FileHash -LiteralPath (Join-Path $delivery.directory $file.name) -Algorithm SHA256).Hash -ne $file.sha256){throw 'Native acceptance deliverable changed'}}
 $disk=@(Get-Disk|Where-Object{($_.Guid -replace '[{}]','') -eq $cfg.HYV_DISK_GUID})
 if($disk.Count -ne 1 -or $disk[0].Size -ne 1024209543168){throw 'HYV identity changed'}
 $parts=@(Get-Partition -DiskNumber $disk[0].Number)
 if($parts.Count -ne 3 -or @($parts|Where-Object{($_.Guid -replace '[{}]','') -in @($cfg.SOURCE_PARTUUID,$cfg.OLD_ESP_PARTUUID)}).Count){throw 'Final partition layout changed'}
 $f=@($parts|Where-Object{($_.Guid -replace '[{}]','') -eq $cfg.F_PARTUUID})
 if($f.Count -ne 1 -or $f[0].Offset -ne 916835344384 -or $f[0].Size -ne 107374181888 -or [string]$f[0].DriveLetter -ne 'F'){throw 'Restored F geometry changed'}
 $v=Get-Volume -DriveLetter F
 if($v.Size -ne 107374178304 -or [string]$v.HealthStatus -ne 'Healthy' -or (Get-CimInstance Win32_Volume -Filter "DriveLetter='F:'").DirtyBitSet){throw 'Restored F is no longer clean'}
 $task=Get-ScheduledTask -TaskName 'DSH-Triboot-AutoMigration-20261206'
 if([string]$task.State -ne 'Disabled' -or $task.Settings.Enabled){throw 'Automatic continuation must remain disabled'}
 if(@(Get-StorageJob).Count){throw 'A storage operation remains active'}
 $power=Get-CimInstance Win32_Battery|Select-Object BatteryStatus,EstimatedChargeRemaining
 if($power -and ($power.BatteryStatus -notin @(2,3,6,7,8,9,11) -or $power.EstimatedChargeRemaining -lt 60)){throw 'AC/charge check failed'}
 $boot=(Get-CimInstance Win32_OperatingSystem).LastBootUpTime
 $rebootEvents=@()
 try{$rebootEvents=@(Get-WinEvent -FilterHashtable @{LogName='System';Id=1074;StartTime=$boot} -MaxEvents 5 -ErrorAction Stop)}catch{if($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*'){throw}}
 if($rebootEvents.Count){throw 'A shutdown request after current boot needs reconciliation before another request'}
 $firmware=bcdedit.exe /enum '{fwbootmgr}'
 if($LASTEXITCODE -ne 0){throw 'Firmware readback failed'}
 if(($firmware -join "`n") -notmatch '(?im)^bootsequence\s+\{31771732-f16e-11f1-ae9d-806e6f6e6963\}'){throw 'Expected existing Ubuntu one-time boot request is absent or different'}
 # Reuse the already-verified one-time entry; do not issue another BCD mutation.
 $request=[ordered]@{preparedAt=(Get-Date -Format o);OSBoot=$boot.ToString('o');bootEntry='{31771732-f16e-11f1-ae9d-806e6f6e6963}';existingBootsequenceReused=$true;BCDChangedByThisRequest=$false;taskRemainsDisabled=$true;power=$power;kitDirectory=$delivery.directory;purpose='Existing xf account login; actual Ubuntu desktop/display/application-window acceptance';restartAccepted=$false;restartExitCode=$null;countdownSeconds=60;doNotRepeat=$true;nextAction='Inspect actual OS/boot and existing receipt. User signs in as xf and runs staged evidence collector. Do not rerun migration, offline repair, arm, or this boot request.'}
 $request|ConvertTo-Json -Depth 6|Set-Content -LiteralPath $receiptPath -Encoding UTF8
 & shutdown.exe /r /t 60 /c 'Ubuntu native application and F restoration checks passed. Save your work. Next boot is Ubuntu desktop acceptance; sign in with your existing xf account. Keep power connected.'
 $request.restartExitCode=$LASTEXITCODE
 $request.restartAccepted=$LASTEXITCODE -eq 0
 $request.recordedAt=Get-Date -Format o
 $request|ConvertTo-Json -Depth 6|Set-Content -LiteralPath $receiptPath -Encoding UTF8
 if(-not $request.restartAccepted){throw 'Restart request was not accepted; inspect receipt without replaying completed changes'}
 $worklogPath=Join-Path $root 'WORKLOG-20261207.json'
 $worklog=Get-Content -LiteralPath $worklogPath -Raw -Encoding UTF8|ConvertFrom-Json
 $now=Get-Date -Format o
 $active=@($worklog.entries|Where-Object{$_.kind -eq 'active_execution' -and $_.state -eq 'open'})
 if($active.Count -eq 1){$active[0].end=$now;$active[0].state='closed';$active[0].detail='Actual reconciliation, NTFS repair and guarded F restore, independent GPT/EFI/BCD/menu review, native evidence kit and normal desktop-acceptance reboot preparation.'}
 $worklog.entries=@($worklog.entries)+@([pscustomobject]@{kind='restart_offline_then_external_dependency';start=$now;end=$null;state='open';countAsActiveWork=$false;detail='60-second normal reboot accepted. No active agent execution is claimed while Windows is offline. Await observed native xf desktop login, visual checks and collector report; macOS desktop and USB hardware checks also remain.'})
 $worklog.activeSecondsFinalized=[math]::Round(((($worklog.entries|Where-Object{$_.kind -eq 'active_execution' -and $_.end}|ForEach-Object{([DateTimeOffset]::Parse($_.end)-[DateTimeOffset]::Parse($_.start)).TotalSeconds}|Measure-Object -Sum).Sum)),1)
 $worklog.currentStatus='Migration and independent disk/boot review passed; reboot accepted for actual desktop acceptance. Await logged-in Ubuntu/macOS evidence and USB replug; overall task incomplete.'
 $worklog|ConvertTo-Json -Depth 8|Set-Content -LiteralPath $worklogPath -Encoding UTF8
 $request|ConvertTo-Json -Depth 6
} finally {$mutex.ReleaseMutex();$mutex.Dispose()}
