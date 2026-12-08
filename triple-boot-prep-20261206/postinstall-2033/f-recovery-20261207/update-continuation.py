"""Apply the reviewed, narrowly gated post-native NTFS recovery change once."""
from pathlib import Path
import hashlib, json
work = Path(__file__).resolve().parent
root = work.parent
path = root / 'Continue-AutoMigration.ps1'
original = (work / path.name).read_bytes()
assert hashlib.sha256(original).hexdigest() == 'b5a047ec10569ac12b3153fffacb99d7ca67e12c3d9c02e09b150913bbed52e0'
s = path.read_text('utf-8-sig')
old_param = 'param([switch]$InitialStart,[switch]$CheckOnly,[switch]$RetryPrecopyFailure)'
new_param = 'param([switch]$InitialStart,[switch]$CheckOnly,[switch]$RetryPrecopyFailure,[switch]$RetryFPrecheckFailure,[switch]$DeferFinalRestart)'
assert s == original.decode('utf-8-sig').replace('\r\n', '\n').replace(old_param, new_param)

def replace(old, new):
    global s
    assert s.count(old) == 1, old[:120]
    s = s.replace(old, new)

replace("$ErrorActionPreference='Stop'", """$ErrorActionPreference='Stop'
if($RetryFPrecheckFailure -and ($InitialStart -or $CheckOnly -or $RetryPrecopyFailure)){throw 'Choose only the reviewed post-native F precheck recovery mode'}
if($DeferFinalRestart -and -not $RetryFPrecheckFailure){throw 'Final restart deferral is limited to the reviewed F recovery'}""")
replace("$log=Join-Path $root", """$executionMutex=[System.Threading.Mutex]::new($false,'Global\\DSH-Triboot-AutoMigration-20261206')
if(-not $executionMutex.WaitOne(0)){$executionMutex.Dispose();throw 'Another automatic migration execution is active; no state changed'}
$log=Join-Path $root""")
helper = r'''function Assert-ReviewedFPrecheckRecovery($failedState) {
    if($failedState.phase -ne 'FAILED' -or $failedState.appsOK -ne $false -or $failedState.detail -notlike 'Cannot shrink a partition containing a volume with errors.*'){throw 'F recovery is limited to the reviewed pre-restoration NTFS query failure'}
    $recovery=Join-Path $root 'f-recovery-20261207'
    if(Test-Path -LiteralPath (Join-Path $recovery 'resume-started.json')){throw 'F recovery was already attempted; inspect results rather than replay'}
    $task=Get-ScheduledTask -TaskName $taskName
    if([string]$task.State -ne 'Disabled' -or $task.Settings.Enabled){throw 'F recovery requires the automatic task to remain stopped'}
    $receipt=Get-Content -LiteralPath (Join-Path $recovery 'ntfs-repair-result.json') -Raw -Encoding UTF8|ConvertFrom-Json
    if($receipt.FPartitionUUID -ne $cfg.F_PARTUUID -or $receipt.FPartitionBytes -ne 23466082304 -or $receipt.FFileSystemBytes -ne 23466078208 -or $receipt.FDirtyBitSet -ne $false -or $receipt.FHealth -ne 'Healthy' -or $null -eq $receipt.finalScanExit -or $receipt.finalScanExit -ne 0 -or $receipt.partitionGeometryUnchanged -ne $true -or $receipt.oldUbuntuAndESPStillPresent -ne $true -or $receipt.defragCacheRefreshedAfterRepair -ne $true -or $receipt.supportedMax -lt 23466082304 -or $receipt.automaticContinuationInvoked -ne $false -or $receipt.restartRequested -ne $false){throw 'Complete NTFS repair and unchanged-geometry evidence is missing'}
    $expectedFailure='9C45A888C43DEB4352F6FF083E93C23D13625AE42460821D80B5C5C212B83112'
    $expectedScript='B5A047EC10569AC12B3153FFFACB99D7CA67E12C3D9C02E09B150913BBED52E0'
    if($receipt.failureStateSHA256 -ne $expectedFailure -or $receipt.originalContinuationSHA256 -ne $expectedScript){throw 'Recovery is not bound to the exact reviewed failure and script'}
    $checks=@(
        @{path=(Join-Path $auto 'state.json');hash=$receipt.failureStateSHA256},
        @{path=(Join-Path $recovery 'efi-before-state.json');hash=$receipt.failureStateSHA256},
        @{path=(Join-Path $auto 'native-boot-verification.json');hash=$receipt.nativeProofSHA256},
        @{path=(Join-Path $auto 'app-repair-result.json');hash=$receipt.offlineProofSHA256},
        @{path=(Join-Path $recovery 'Continue-AutoMigration.ps1');hash=$receipt.originalContinuationSHA256},
        @{path=(Join-Path $recovery 'chkdsk-final-scan.log');hash=$receipt.scanLogSHA256}
    )
    foreach($check in $checks){if($check.hash -notmatch '^[0-9A-Fa-f]{64}$' -or (Get-FileHash -LiteralPath $check.path -Algorithm SHA256).Hash -ne $check.hash){throw 'Recovery evidence content differs from the reviewed receipt'}}
    $originalError=Get-Content -LiteralPath (Join-Path $recovery 'automatic-migration-error.txt') -Raw -Encoding UTF8
    if($originalError -notmatch 'StorageWMI 42008,Get-PartitionSupportedSize' -or $originalError -notmatch 'ps1:187'){throw 'Original failure was not the pre-restoration supported-size query'}
    if([DateTimeOffset]::Parse($receipt.checkedAt) -le [DateTimeOffset]::Parse($failedState.time) -or [DateTimeOffset]::Parse($receipt.checkedAt) -gt [DateTimeOffset]::Now.AddMinutes(5)){throw 'Recovery proof chronology is invalid'}
    $null=Find-Part $cfg.TARGET_PARTUUID 755774070784 161061273600 $disk.Number
    $null=Find-Part $cfg.SOURCE_PARTUUID 941429358592 82778783744 $disk.Number
    $null=Find-Part $cfg.OLD_ESP_PARTUUID 940302139392 1127219200 $disk.Number
    $f=Find-Part $cfg.F_PARTUUID 916835344384 23466082304 $disk.Number
    $liveVolume=Get-CimInstance Win32_Volume -Filter "DriveLetter='F:'"
    if([string]$f.DriveLetter -ne 'F' -or $liveVolume.DeviceID -ne ('\\?\Volume{'+$cfg.F_PARTUUID+'}\') -or $liveVolume.DirtyBitSet -ne $false -or [string](Get-Volume -DriveLetter F).HealthStatus -ne 'Healthy'){throw 'Live F identity or clean-filesystem status changed'}
    # Native, application, offline-fsck and every backup gate are executed below unchanged.
}
'''
replace('function Next-Ubuntu {', helper + 'function Next-Ubuntu {')
replace("$restorationStarted=$false\ntry {", "$restorationStarted=$false\n$failureStage='PREFLIGHT'\ntry {")
replace("    if($InitialStart -and $RetryPrecopyFailure)", "    if($RetryFPrecheckFailure){Assert-ReviewedFPrecheckRecovery $state}\n    if($InitialStart -and $RetryPrecopyFailure)")
replace("        { $_ -in @('UBUNTU_BOOT_VERIFIED','F_RESTORE_REQUESTED') } {\n            $restorationStarted=$state.phase -eq 'F_RESTORE_REQUESTED'", "        { $_ -in @('UBUNTU_BOOT_VERIFIED','F_RESTORE_REQUESTED') -or ($_ -eq 'FAILED' -and $RetryFPrecheckFailure) } {\n            $failureStage='VALIDATING_NATIVE_AND_BACKUPS'")
replace("if(-not $state.appsOK -or $null -eq $native.applicationInstallExit", "if((-not $state.appsOK -and -not $RetryFPrecheckFailure) -or $null -eq $native.applicationInstallExit")
replace("            $beforeSupported=$fpart | Get-PartitionSupportedSize\n            if($beforeSupported.SizeMax -lt $fpart.Size){throw 'F does not support its current NTFS size'}\n            & chkdsk.exe ($fletter+':') /f /x\n            if($LASTEXITCODE -gt 1){throw 'F NTFS check did not complete cleanly; remaining original partitions retained'}", r'''            $failureStage='F_NTFS_PRECHECK'
            if($RetryFPrecheckFailure){
                Assert-ReviewedFPrecheckRecovery $state
                [ordered]@{startedAt=(Get-Date -Format o);mode='RetryFPrecheckFailure';originalFailureSHA256=(Get-FileHash -LiteralPath (Join-Path $auto 'state.json') -Algorithm SHA256).Hash;allNativeAndBackupGatesPassed=$true;restartDeferred=[bool]$DeferFinalRestart}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $root 'f-recovery-20261207\resume-started.json') -Encoding UTF8
            }
            & chkdsk.exe ($fletter+':') /f /x
            if($LASTEXITCODE -notin @(0,1)){throw 'F NTFS check did not complete cleanly; remaining original partitions retained'}
            $liveVolume=Get-CimInstance Win32_Volume -Filter ("DriveLetter='"+$fletter+":'")
            if($liveVolume.DirtyBitSet -ne $false -or [string](Get-Volume -DriveLetter $fletter).HealthStatus -ne 'Healthy'){throw 'F is not clean and healthy; original partitions retained'}
            $failureStage='F_SUPPORTED_SIZE_PRECHECK'
            $fpart=Get-Partition -DiskNumber $disk.Number -PartitionNumber $fpart.PartitionNumber
            $beforeSupported=$fpart | Get-PartitionSupportedSize
            if($beforeSupported.SizeMax -lt $fpart.Size){throw 'F does not support its current NTFS size'}''')
replace("            foreach($item in $removals){\n                if(@(Get-Partition", "            $failureStage='REMOVING_REVIEWED_OLD_PARTITIONS'\n            foreach($item in $removals){\n                if(@(Get-Partition")
replace("            if($fpart.Size -lt 107374181888){", "            $failureStage='RESTORING_F_SIZE'\n            if($fpart.Size -lt 107374181888){")
replace("            & chkdsk.exe ($fletter+':') /scan\n            if($LASTEXITCODE -gt 1)", "            $failureStage='FINAL_F_NTFS_SCAN'\n            & chkdsk.exe ($fletter+':') /scan\n            if($LASTEXITCODE -notin @(0,1))")
replace("            Validate-Target\n            Validate-Protected", "            $failureStage='FINAL_TARGET_EFI_READBACK'\n            Validate-Target\n            Validate-Protected")
replace("GUIResolutionVisuallyConfirmed=$false}", "GUIResolutionVisuallyConfirmed=$false;finalRestartDeferred=[bool]$DeferFinalRestart}")
replace("            Request-Restart 'Ubuntu and F partition sizes are restored. The three-system menu is ready. Ubuntu will start automatically; use your existing Ubuntu login.'", "            if($DeferFinalRestart){Write-Output 'Migration checks passed. Final restart is deferred for independent Windows readback.'}\n            else{Request-Restart 'Ubuntu and F partition sizes are restored. The three-system menu is ready. Ubuntu will start automatically; use your existing Ubuntu login.'}")
replace("        if($restorationStarted -and $auto -and (Test-Path -LiteralPath $auto)) {\n            Save-State 'F_RESTORE_REQUESTED' ('Automatic retry after restoration interruption: '+$detail) $true\n            Enable-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue | Out-Null", "        if(($restorationStarted -or $state.phase -eq 'F_RESTORE_REQUESTED') -and $auto -and (Test-Path -LiteralPath $auto)) {\n            Save-State 'F_RESTORE_REQUESTED' ('Stopped at '+$failureStage+'; inspect before any further recovery: '+$detail) $false")
replace("        if(-not $restorationStarted){Disable-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue | Out-Null}", "        Disable-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue | Out-Null")
replace("} finally { Stop-Transcript -ErrorAction SilentlyContinue | Out-Null }", "} finally { Stop-Transcript -ErrorAction SilentlyContinue | Out-Null; $executionMutex.ReleaseMutex(); $executionMutex.Dispose() }")
replace("    foreach($row in $proof.records) {\n        if(-not $row.decompressedReadbackVerified", r'''    $expectedBackups=@{
        'installed-ubuntu-before-migration'=@{offset=[uint64]941429358592;bytes=[uint64]82778783744;device='\\.\PhysicalDrive1';raw='8a255d126ea5c4a5ad6a10bf39a1810a78cd0f3f72d6dc862aa2de2f1e5d1110'}
        'reserved-150GiB-before-migration'=@{offset=[uint64]755774070784;bytes=[uint64]161061273600;device='\\.\PhysicalDrive1';raw='4ba19aec25a91db49ad8502f5d12aeeeeca4aea4eb769573d3bb1e07852e9465'}
        'shared-esp-before-migration'=@{offset=[uint64]20480;bytes=[uint64]4089446400;device='\\.\PhysicalDrive0';raw='3a8da443b17ea640baef036750a344021d9f53a73bd56af21579e981b68c4890'}
        'new-ubuntu-esp-before-migration'=@{offset=[uint64]940302139392;bytes=[uint64]1127219200;device='\\.\PhysicalDrive1';raw='f8bbd1c92e06044eb4a4c2e5d21d5d082879e1216a187cddf401e7216b23b912'}
        'F-before-space-restoration'=@{offset=[uint64]916835344384;bytes=[uint64]23466082304;device='\\.\PhysicalDrive1';raw='1e62d97d6a6a3e30fd870a5d28da4553dbbb0f107d4a90a47b76152b49c668e5'}
    }
    if(@($proof.records.name|Sort-Object -Unique).Count -ne 5){throw 'Backup records must be the five distinct reviewed partitions'}
    foreach($row in $proof.records) {
        if(-not $expectedBackups.ContainsKey([string]$row.name)){throw 'Unknown backup partition record'}
        $expected=$expectedBackups[[string]$row.name]
        if($row.path -ne (Join-Path $root ('migration-backup\'+$row.name+'.img.zst')) -or $row.sourceOffset -ne $expected.offset -or $row.sourceBytes -ne $expected.bytes -or $row.sourceDevice -ne $expected.device -or $row.rawSHA256 -ne $expected.raw -or $row.sourceReadOnly -ne $true){throw 'Backup partition identity or fixed archive location differs'}
        if(-not $row.decompressedReadbackVerified''')
replace("            if($LASTEXITCODE -notin @(0,1)){throw 'Restored F did not pass its final native NTFS scan'}", r'''            if($LASTEXITCODE -ne 0){throw 'Restored F did not pass its final native NTFS scan'}
            $finalVolume=Get-CimInstance Win32_Volume -Filter ("DriveLetter='"+$fletter+":'")
            if($finalVolume.DirtyBitSet -ne $false -or [string](Get-Volume -DriveLetter $fletter).HealthStatus -ne 'Healthy'){throw 'Restored F is not clean and healthy'}''')
assert s.count('Get-PartitionSupportedSize') == 3  # two live queries and the pinned source-error check
assert s.count('Resize-Partition -DiskNumber') == 1
assert s.count('Remove-ReviewedPart $item.guid') == 1
path.write_text(s, encoding='utf-8', newline='\n')
report={'originalSHA256':hashlib.sha256(original).hexdigest(),'newSHA256':hashlib.sha256(path.read_bytes()).hexdigest(),'changes':['named execution mutex','exact failed-state/receipt recovery gate','native+offline+all backup gates retained','repair NTFS before supported-size query','failed restoration no longer re-enables task','defer only final restart for independent readback'],'partitionMutationExecuted':False,'restartRequested':False}
(work / 'continuation-update.json').write_text(json.dumps(report, indent=2)+'\n',encoding='utf-8')
print(json.dumps(report, indent=2))
