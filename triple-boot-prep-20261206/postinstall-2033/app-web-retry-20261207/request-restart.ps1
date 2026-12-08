$ErrorActionPreference='Stop'
$work=$PSScriptRoot
$root=Split-Path -Parent $work
$taskName='DSH-Triboot-AutoMigration-20261206'
$entry='{31771732-f16e-11f1-ae9d-806e6f6e6963}'
$receipt=Join-Path $work 'restart-request.json'
if(Test-Path -LiteralPath $receipt){throw 'Restart receipt already exists; inspect rather than repeat'}
$power=Get-CimInstance Win32_Battery|Select-Object BatteryStatus,EstimatedChargeRemaining
if($power -and ($power.BatteryStatus -notin @(2,3,6,7,8,9,11) -or $power.EstimatedChargeRemaining -lt 60)){throw 'AC/charge preflight did not pass'}
$task=Get-ScheduledTask -TaskName $taskName
if([string]$task.State -ne 'Disabled'){throw 'Continuation task is not in the reviewed disabled state'}
$action=@($task.Actions)
if($action.Count -ne 1 -or $action[0].Execute -ne 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' -or $action[0].Arguments -notlike '*Continue-AutoMigration.ps1*'){throw 'Continuation action changed'}
$priorFirmware=bcdedit.exe /enum '{fwbootmgr}'
if($LASTEXITCODE -ne 0){throw 'Firmware query failed'}
if(($priorFirmware -join "`n") -match '(?im)^bootsequence\s'){throw 'Existing one-time firmware boot request must be inspected first'}
$archive=Get-Content -LiteralPath (Join-Path $work 'final-archive-verification.json') -Raw -Encoding UTF8|ConvertFrom-Json
$gates=Get-Content -LiteralPath (Join-Path $work 'proof-gate-test.json') -Raw -Encoding UTF8|ConvertFrom-Json
$regression=Get-Content -LiteralPath (Join-Path $work 'cookie-probe-regression.json') -Raw -Encoding UTF8|ConvertFrom-Json
if($archive.manifestFilesVerified -ne 41 -or $archive.textChecksumEntriesVerified -ne 42 -or -not $gates.validFinalProofAccepted -or @($gates.negativeCasesRejected).Count -ne 14 -or -not $regression.actualCorrectedProbeFollowsCookieRedirectAndFetchesAssets){throw 'Required validation reports are missing'}
& 'D:\Hermes\runtime\python-3.14.9+20261021-win32-x64\python.exe' (Join-Path $root 'prepare-web-retry.py') --action arm
if($LASTEXITCODE -ne 0){throw 'Full guarded preflight or arm failed; restart was not requested'}
$state=Get-Content -LiteralPath 'H:\EFI\triboot-auto\state.json' -Raw -Encoding UTF8|ConvertFrom-Json
if($state.phase -ne 'APP_REPAIR_REQUESTED' -or $state.repairID -ne 'web-cookie-20261207-01'){throw 'Armed state readback differs'}
& bcdedit.exe /set '{fwbootmgr}' bootsequence $entry
if($LASTEXITCODE -ne 0){throw 'One-time firmware boot request failed'}
Enable-ScheduledTask -TaskName $taskName|Out-Null
$enabled=Get-ScheduledTask -TaskName $taskName
if([string]$enabled.State -ne 'Ready'){throw 'Boot continuation task is not ready'}
$request=[ordered]@{requestedAt=(Get-Date -Format o);repairID=$state.repairID;phase=$state.phase;imageSHA256=$archive.imageSHA256;patchedArchiveSHA256=$archive.archiveSHA256;bootEntry=$entry;continuationTask=$taskName;taskState=[string]$enabled.State;power=$power;restartAccepted=$false;restartExitCode=$null;doNotRepeat=$true;postRebootAction='Read live state, app-repair-result.json, firstboot.log, native-boot-verification.json, local continuation/error/result logs and actual partition geometry. Do not re-arm or rerun this accepted request.'}
$request|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $receipt -Encoding UTF8
& shutdown.exe /r /t 60 /c 'The reviewed Ubuntu browser-session probe repair is ready. Save your work and keep AC connected. The verified continuation will return to Windows, retest Ubuntu and restore F only after all safety checks pass.'
$request.restartExitCode=$LASTEXITCODE
$request.restartAccepted=$LASTEXITCODE -eq 0
$request|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $receipt -Encoding UTF8
if(-not $request.restartAccepted){throw 'Restart was not accepted; inspect prepared state without replaying arm'}
$request|ConvertTo-Json -Depth 5
