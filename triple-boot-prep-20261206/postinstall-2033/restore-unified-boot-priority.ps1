[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$evidence=Join-Path $root 'boot-final-20261207'
$receipt=Join-Path $evidence 'firmware-priority-restored.json'
if(Test-Path -LiteralPath $receipt){throw 'Boot-order receipt already exists; read actual state instead of replaying'}
$mutex=[System.Threading.Mutex]::new($false,'Global\DSH-Triboot-AutoMigration-20261206')
if(-not $mutex.WaitOne(0)){$mutex.Dispose();throw 'A migration or reviewed boot operation is active'}
try {
 $cfg=Get-Content -LiteralPath (Join-Path $root 'migration-config.json') -Raw -Encoding UTF8|ConvertFrom-Json
 $check=Get-Content -LiteralPath (Join-Path $evidence 'current-boot-inspection.json') -Raw -Encoding UTF8|ConvertFrom-Json
 if($check.allThreeMenuTargetsMatch -ne $true -or $check.normalMenu.visible -ne $true -or $check.normalMenu.timeoutSeconds -ne 8 -or $check.normalMenu.defaultEntry -ne 'triboot-windows' -or $check.grubEnvironment.next_entry){throw 'Current unified menu was not fully verified'}
 if(@($check.protectedEFI).Count -ne 3 -or @($check.ubuntuLoaders).Count -ne 3){throw 'Exact boot-chain evidence is incomplete'}
 foreach($file in $check.protectedEFI){if($file.unchanged -ne $true -or (Get-FileHash -LiteralPath $file.path -Algorithm SHA256).Hash -ne $file.sha256){throw 'Protected EFI changed since inspection'}}
 foreach($file in $check.ubuntuLoaders){if($file.matchesInstalledLoader -ne $true -or (Get-FileHash -LiteralPath ('H:\EFI\ubuntu\'+$file.name) -Algorithm SHA256).Hash -ne $file.sha256){throw 'Ubuntu loader changed since inspection'}}
 $state=Get-Content -LiteralPath 'H:\EFI\triboot-auto\state.json' -Raw -Encoding UTF8|ConvertFrom-Json
 if($state.token -ne $cfg.TOKEN -or $state.phase -ne 'DONE' -or $state.appsOK -ne $true){throw 'Completed migration state changed'}
 $task=Get-ScheduledTask -TaskName 'DSH-Triboot-AutoMigration-20261206'
 if([string]$task.State -ne 'Disabled' -or $task.Settings.Enabled -or @(Get-StorageJob).Count){throw 'Migration task or storage work is active'}
 $before=bcdedit.exe /enum firmware
 if($LASTEXITCODE -ne 0){throw 'Firmware enumeration failed'}
 $beforeText=$before -join "`n"
 if($beforeText -match '(?im)^bootsequence\s'){throw 'An unknown one-time boot operation must be reconciled'}
 if($beforeText -notmatch '(?ms)^displayorder\s+\{bootmgr\}\s+\{0cc6bcc6-ec8a-11f1-bfc9-ba4c005534ff\}\s+\{31771732-f16e-11f1-ae9d-806e6f6e6963\}'){throw 'Current firmware order is different from the reviewed Windows-first state'}
 $ubuntu=bcdedit.exe /enum '{31771732-f16e-11f1-ae9d-806e6f6e6963}'
 if($LASTEXITCODE -ne 0 -or ($ubuntu -join "`n") -notmatch '(?im)^device\s+partition=H:\s*$' -or ($ubuntu -join "`n") -notmatch '(?im)^path\s+\\EFI\\ubuntu\\shimx64\.efi\s*$'){throw 'Reviewed Ubuntu firmware entry identity changed'}
 $before|Set-Content -LiteralPath (Join-Path $evidence 'firmware-before.txt') -Encoding UTF8
 & bcdedit.exe /export (Join-Path $evidence 'BCD-before-unified-order.bak')
 if($LASTEXITCODE -ne 0){throw 'BCD store backup failed; no firmware change made'}
 [ordered]@{preparedAt=(Get-Date -Format o);action='Set firmware displayorder to verified Ubuntu unified menu, native Windows, existing OpenCore';previousOrder=@('{bootmgr}','{0cc6bcc6-ec8a-11f1-bfc9-ba4c005534ff}','{31771732-f16e-11f1-ae9d-806e6f6e6963}');requestedOrder=@('{31771732-f16e-11f1-ae9d-806e6f6e6963}','{bootmgr}','{0cc6bcc6-ec8a-11f1-bfc9-ba4c005534ff}');restartRequested=$false;doNotBlindlyRepeat=$true}|ConvertTo-Json -Depth 4|Set-Content -LiteralPath (Join-Path $evidence 'firmware-order-intent.json') -Encoding UTF8
 & bcdedit.exe /set '{fwbootmgr}' displayorder '{31771732-f16e-11f1-ae9d-806e6f6e6963}' '{bootmgr}' '{0cc6bcc6-ec8a-11f1-bfc9-ba4c005534ff}'
 if($LASTEXITCODE -ne 0){throw 'Firmware order update failed; inspect current order before another action'}
 $after=bcdedit.exe /enum firmware
 if($LASTEXITCODE -ne 0){throw 'Firmware readback failed after update'}
 $afterText=$after -join "`n"
 if($afterText -notmatch '(?ms)^displayorder\s+\{31771732-f16e-11f1-ae9d-806e6f6e6963\}\s+\{bootmgr\}\s+\{0cc6bcc6-ec8a-11f1-bfc9-ba4c005534ff\}' -or $afterText -match '(?im)^bootsequence\s'){throw 'Final boot priority differs or unexpected one-time entry appeared'}
 $after|Set-Content -LiteralPath (Join-Path $evidence 'firmware-after.txt') -Encoding UTF8
 foreach($file in $check.protectedEFI){if((Get-FileHash -LiteralPath $file.path -Algorithm SHA256).Hash -ne $file.sha256){throw 'Protected file changed during priority update'}}
 [ordered]@{completedAt=(Get-Date -Format o);firmwarePriorityReadbackVerified=$true;entry='{31771732-f16e-11f1-ae9d-806e6f6e6963}';entryPath='\EFI\ubuntu\shimx64.efi';sharedESPPARTUUID=$cfg.ESP_PARTUUID;normalMenuTimeoutSeconds=8;normalMenuDefault='Windows';noBootsequence=$true;protectedEFIUnchanged=$true;taskRemainsDisabled=$true;partitionsModified=$false;EFIFileModified=$false;globalPluginOrProfileModified=$false;restartRequested=$false;macOSCurrentNativeBootAcceptance=$false}|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $receipt -Encoding UTF8
 Get-Content -LiteralPath $receipt -Raw -Encoding UTF8
} finally {$mutex.ReleaseMutex();$mutex.Dispose()}
