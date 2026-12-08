[CmdletBinding()]
param([switch]$InitialStart,[switch]$CheckOnly,[switch]$RetryPrecopyFailure)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$cfg=Get-Content -LiteralPath (Join-Path $root 'migration-config.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$taskName='DSH-Triboot-AutoMigration-20261206'
$python='C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
$hEntry='{31771732-f16e-11f1-ae9d-806e6f6e6963}'
$oldUbuntuEntry='{0cc6bcc7-ec8a-11f1-bfc9-ba4c005534ff}'
$ocEntry='{0cc6bcc6-ec8a-11f1-bfc9-ba4c005534ff}'
$log=Join-Path $root ('windows-continuation-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'.log')
Start-Transcript -LiteralPath $log | Out-Null
function Find-DiskByGuid([string]$guid) {
    $items=@(Get-Disk | Where-Object {($_.Guid -replace '[{}]','') -eq $guid})
    if($items.Count -ne 1 -or $items[0].Size -ne 1024209543168){throw "Physical disk identity mismatch: $guid"}
    return $items[0]
}
function Find-Part([string]$guid,[uint64]$offset,[uint64]$size,[uint32]$diskNum) {
    $items=@(Get-Partition -DiskNumber $diskNum | Where-Object {($_.Guid -replace '[{}]','') -eq $guid})
    if($items.Count -ne 1 -or $items[0].Offset -ne $offset -or $items[0].Size -ne $size){throw "Partition identity mismatch: $guid"}
    return $items[0]
}
function Bcd([string[]]$items) {
    & bcdedit.exe @items
    if($LASTEXITCODE -ne 0){throw ('BCDEdit failed: '+($items -join ' '))}
}
function Save-State([string]$phase,[string]$detail='',[bool]$appsOK=$false) {
    $state=[ordered]@{token=$cfg.TOKEN;phase=$phase;rootUUID=$cfg.TARGET_FS_UUID;appsOK=$appsOK;detail=$detail;time=(Get-Date -Format o)}
    $blob=$state | ConvertTo-Json -Depth 5
    $encoding=[System.Text.UTF8Encoding]::new($false)
    [System.IO.File]::WriteAllText((Join-Path $auto 'state.json'),$blob,$encoding)
    [System.IO.File]::WriteAllText((Join-Path $root 'windows-latest-state.json'),$blob,$encoding)
}
function Validate-Protected {
    $rows=Get-Content -LiteralPath (Join-Path $root 'protected-before.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach($rel in @('EFI\Microsoft\Boot\bootmgfw.efi','EFI\OC\OpenCore.efi','EFI\OC\config.plist')) {
        $expected=@($rows | Where-Object {$_.Path -eq ('H:\'+$rel)})
        if($expected.Count -ne 1){throw 'Protected-file baseline missing'}
        if((Get-FileHash -LiteralPath ($espPath+$rel) -Algorithm SHA256).Hash -ne $expected[0].Hash){throw "Protected EFI changed: $rel"}
    }
}
function Validate-Target {
    $target=Find-Part $cfg.TARGET_PARTUUID 755774070784 161061273600 $disk.Number
    if(($target.GptType -replace '[{}]','') -ne '0fc63daf-8483-4772-8e79-3d69d8477de4'){throw 'Target is not a Linux filesystem GPT partition'}
    & $python (Join-Path $root 'validate-migrated-target.py') ('\\.\PhysicalDrive'+$disk.Number)
    if($LASTEXITCODE -ne 0){throw 'Migrated target readback verification failed'}
}
function Validate-BackupContents {
    $proof=Get-Content -LiteralPath (Join-Path $root 'retry-backup-content-verification.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if(-not $proof.allBackupsReadbackVerified -or -not $proof.allCompressedArchivesRehashed -or @($proof.records).Count -ne 5){throw 'Fresh full backup content verification is missing'}
    foreach($row in $proof.records) {
        if(-not $row.decompressedReadbackVerified -or (Get-Item -LiteralPath $row.path).Length -ne $row.archiveBytes){throw 'Verified backup archive differs in size'}
        if((Get-FileHash -LiteralPath $row.path -Algorithm SHA256).Hash -ne $row.archiveSHA256){throw ('Verified backup archive content changed: '+$row.name)}
    }
}
function Assert-ApplicationRepairProof($proof,$expected,$native=$null) {
    if($proof.token -ne $cfg.TOKEN -or $proof.repairID -ne $expected.repairID -or $proof.targetPARTUUID -ne $cfg.TARGET_PARTUUID -or $proof.targetFSUUID -ne $cfg.TARGET_FS_UUID -or $proof.targetBytes -ne 161061273600){throw 'Offline application-repair identity proof is invalid'}
    $changedFilesCorrect=$false
    if($proof.repairID -eq 'applications-20261206-01'){$changedFilesCorrect=$proof.onlyDiagnosticAndManifestChanged -eq $true}
    elseif($proof.repairID -eq 'web-cookie-20261207-01'){$changedFilesCorrect=($proof.onlyInstallerManifestAndChecksumsChanged -eq $true -and $proof.landlockCorrectionRetained -eq $true)}
    if($proof.targetWasUnmountedForFinalCheck -ne $true -or $null -eq $proof.finalReadOnlyFsckExit -or $proof.finalReadOnlyFsckExit -ne 0 -or -not $changedFilesCorrect -or $proof.originalUbuntuAndFUntouched -ne $true -or $proof.applicationRetestRequired -ne $true){throw 'Clean offline target filesystem verification is missing'}
    if($proof.patchedArchiveSHA256 -ne $expected.patchedArchiveSHA256){throw 'Corrected application archive proof differs from the reviewed archive'}
    $checkedAt=[DateTimeOffset]::Parse($proof.completedAt)
    if($checkedAt -gt [DateTimeOffset]::Now.AddMinutes(5)){throw 'Offline verification timestamp is invalid'}
    if($null -ne $native -and [DateTimeOffset]::Parse($native.verifiedAt) -le $checkedAt){throw 'Application checks must run after the offline correction'}
}
function Validate-ApplicationRepairProof($native=$null) {
    $proof=Get-Content -LiteralPath (Join-Path $auto 'app-repair-result.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if($proof.repairID -eq 'applications-20261206-01'){$patchPath=Join-Path $root 'app-retry-20261206\payload\patch.json'}
    elseif($proof.repairID -eq 'web-cookie-20261207-01'){$patchPath=Join-Path $root 'app-web-retry-20261207\payload\patch.json'}
    else{throw 'Unknown offline application-repair ID'}
    $expected=Get-Content -LiteralPath $patchPath -Raw -Encoding UTF8 | ConvertFrom-Json
    Assert-ApplicationRepairProof $proof $expected $native
}
function Next-Ubuntu {
    Bcd @('/set','{fwbootmgr}','bootsequence',$hEntry)
}
function Request-Restart([string]$message) {
    & shutdown.exe /r /t 60 /c $message
    if($LASTEXITCODE -ne 0){throw 'Unable to schedule the authorized restart'}
}
function Remove-ReviewedPart([string]$guid,[uint64]$offset,[uint64]$size) {
    $part=Find-Part $guid $offset $size $disk.Number
    $num=$part.PartitionNumber
    try { Remove-Partition -InputObject $part -Confirm:$false -ErrorAction Stop }
    catch {
        # ESP protection requires an exact reviewed diskpart override on some Windows builds.
        $part=Find-Part $guid $offset $size $disk.Number
        if($part.PartitionNumber -ne $num){throw 'Partition number drifted'}
        $script=Join-Path $root ('remove-reviewed-'+$guid+'.txt')
        @("select disk $($disk.Number)","select partition $num",'delete partition override','exit') | Set-Content -LiteralPath $script -Encoding ASCII
        & diskpart.exe /s $script
        if($LASTEXITCODE -ne 0){throw 'Reviewed partition removal failed'}
    }
    if(@(Get-Partition -DiskNumber $disk.Number | Where-Object {($_.Guid -replace '[{}]','') -eq $guid}).Count -ne 0){throw 'Partition removal did not complete'}
}
$restorationStarted=$false
try {
    $disk=Find-DiskByGuid $cfg.HYV_DISK_GUID
    $ymtc=Find-DiskByGuid $cfg.YMTC_DISK_GUID
    $esp=Find-Part $cfg.ESP_PARTUUID 20480 4089446400 $ymtc.Number
    $espPath='\\?\Volume{'+$cfg.ESP_PARTUUID+'}\'
    if(-not (Test-Path -LiteralPath ($espPath+'EFI\triboot-auto'))){throw 'Reviewed shared ESP is not accessible'}
    $auto=$espPath+'EFI\triboot-auto'
    Validate-Protected
    foreach($file in @('backup-verification.json','extra-backup-verification.json')) {
        $proof=Get-Content -LiteralPath (Join-Path $root ('migration-backup\'+$file)) -Raw -Encoding UTF8 | ConvertFrom-Json
        if(-not $proof.allBackupsReadbackVerified){throw 'A complete backup has not passed readback'}
        foreach($row in $proof.records){if((Get-Item -LiteralPath $row.path).Length -ne $row.archiveBytes -or -not $row.decompressedReadbackVerified){throw 'Backup archive differs or is incomplete'}}
    }
    $state=Get-Content -LiteralPath (Join-Path $auto 'state.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if($state.token -ne $cfg.TOKEN -or $state.rootUUID -ne $cfg.TARGET_FS_UUID){throw 'State authorization token or target UUID mismatch'}
    if($InitialStart -and $RetryPrecopyFailure){throw 'Choose only one start mode'}
    if($CheckOnly){
        if($RetryPrecopyFailure){
            & 'D:\Hermes\runtime\python-3.14.9+20261021-win32-x64\python.exe' (Join-Path $root 'prepare-retry-migration.py')
            if($LASTEXITCODE -ne 0){throw 'Guarded retry preflight failed'}
        }
        [pscustomobject]@{checked=$true;phase=$state.phase;disk=$disk.Number;targetUUID=$cfg.TARGET_FS_UUID};return
    }
    if($RetryPrecopyFailure) {
        if($state.phase -ne 'FAILED'){throw 'Retry is only allowed for the reviewed pre-copy failure'}
        & 'D:\Hermes\runtime\python-3.14.9+20261021-win32-x64\python.exe' (Join-Path $root 'prepare-retry-migration.py') --arm
        if($LASTEXITCODE -ne 0){throw 'Guarded retry refused; no migration restart requested'}
        Save-State 'START_REQUESTED'
        Next-Ubuntu
        Enable-ScheduledTask -TaskName $taskName | Out-Null
        Request-Restart 'The reviewed Ubuntu migration retry is ready. Keep AC power connected and leave all drives attached. Automatic restarts will follow.'
        return
    }
    if($InitialStart) {
        if($state.phase -ne 'PREPARED'){throw 'Initial job has already been started'}
        $null=Find-Part $cfg.TARGET_PARTUUID 755774070784 161061273600 $disk.Number
        $null=Find-Part $cfg.SOURCE_PARTUUID 941429358592 82778783744 $disk.Number
        $null=Find-Part $cfg.OLD_ESP_PARTUUID 940302139392 1127219200 $disk.Number
        $null=Find-Part $cfg.F_PARTUUID 916835344384 23466082304 $disk.Number
        $armed=Get-Content -LiteralPath (Join-Path $auto 'ARMED') -Raw -Encoding ASCII
        if($armed.Trim() -ne $cfg.TOKEN){throw 'Job is not correctly armed'}
        Next-Ubuntu
        Save-State 'START_REQUESTED'
        Enable-ScheduledTask -TaskName $taskName | Out-Null
        Request-Restart 'Automatic Ubuntu migration is ready. Keep AC power connected and leave all drives attached. Automatic restarts will follow.'
        return
    }
    switch($state.phase) {
        'MIGRATED' {
            Validate-ApplicationRepairProof
            Validate-Target
            Save-State 'BOOT_REQUESTED'
            Next-Ubuntu
            Request-Restart 'Ubuntu has migrated to the 150GiB partition. Starting its native boot test and application setup automatically.'
        }
        { $_ -in @('UBUNTU_BOOT_VERIFIED','F_RESTORE_REQUESTED') } {
            $restorationStarted=$state.phase -eq 'F_RESTORE_REQUESTED'
            Validate-Target
            $native=Get-Content -LiteralPath (Join-Path $auto 'native-boot-verification.json') -Raw -Encoding UTF8 | ConvertFrom-Json
            if($native.token -ne $cfg.TOKEN -or $native.rootUUID -ne $cfg.TARGET_FS_UUID -or $native.rootPARTUUID -ne $cfg.TARGET_PARTUUID -or $native.espPARTUUID -ne $cfg.ESP_PARTUUID -or -not $native.rootBootedNatively -or -not $native.driverNativeCheckPassed -or -not $native.desktopManagerActive -or $native.kernel -ne $cfg.KERNEL_VERSION){throw 'Real target boot and GPU verification did not pass'}
            $versions=@($native.driverVersions)
            if($versions.Count -eq 0 -or @($versions | Where-Object {$_ -notmatch '^620\.[0-9.]+$'}).Count -ne 0){throw 'Every native NVIDIA driver version must be from the 620 series'}
            if(-not $state.appsOK -or $null -eq $native.applicationInstallExit -or $null -eq $native.applicationDiagnoseExit -or $native.applicationInstallExit -ne 0 -or $native.applicationDiagnoseExit -ne 0){throw 'Application installation/diagnosis failed; original Ubuntu partitions will be retained'}
            Validate-ApplicationRepairProof $native
            Validate-BackupContents
            $resumeRestore=$state.phase -eq 'F_RESTORE_REQUESTED'
            $fparts=@(Get-Partition -DiskNumber $disk.Number | Where-Object {($_.Guid -replace '[{}]','') -eq $cfg.F_PARTUUID})
            if($fparts.Count -ne 1 -or $fparts[0].Offset -ne 916835344384 -or $fparts[0].Size -lt 23466082304 -or $fparts[0].Size -gt 107374181888){throw 'Unexpected F partition geometry'}
            $fpart=$fparts[0]
            if(-not $resumeRestore -and $fpart.Size -ne 23466082304){throw 'F was already changed outside the recorded restoration'}
            if($resumeRestore -and $fpart.Size -ne 23466082304 -and @((Get-Partition -DiskNumber $disk.Number | Where-Object {($_.Guid -replace '[{}]','') -in @($cfg.SOURCE_PARTUUID,$cfg.OLD_ESP_PARTUUID)})).Count -ne 0){throw 'Partially restored F with remaining unreviewed source partitions'}
            if(-not $fpart.DriveLetter){throw 'F volume is not mounted for native Windows NTFS verification'}
            $fletter=[string]$fpart.DriveLetter
            if((Get-Volume -DriveLetter $fletter).FileSystem -ne 'NTFS'){throw 'F is not NTFS'}
            $removals=@(
                @{guid=$cfg.SOURCE_PARTUUID;offset=[uint64]941429358592;size=[uint64]82778783744;type='0fc63daf-8483-4772-8e79-3d69d8477de4'},
                @{guid=$cfg.OLD_ESP_PARTUUID;offset=[uint64]940302139392;size=[uint64]1127219200;type='c12a7328-f81f-11d2-ba4b-00a0c93ec93b'}
            )
            foreach($item in $removals){
                $found=@(Get-Partition -DiskNumber $disk.Number | Where-Object {($_.Guid -replace '[{}]','') -eq $item.guid})
                if($found.Count -eq 0){if(-not $resumeRestore){throw 'Original Ubuntu partition missing before recorded restoration'};continue}
                $part=Find-Part $item.guid $item.offset $item.size $disk.Number
                if(($part.GptType -replace '[{}]','') -ne $item.type){throw 'Reviewed removal partition type changed'}
            }
            $futureEnd=[uint64]916835344384+[uint64]107374181888
            if($futureEnd -gt ($disk.Size-33*512)){throw 'Original F boundary exceeds the reviewed GPT usable region'}
            foreach($part in @(Get-Partition -DiskNumber $disk.Number)){
                if($part.Offset -lt $futureEnd -and ($part.Offset+$part.Size) -gt ($fpart.Offset+$fpart.Size) -and ($part.Guid -replace '[{}]','') -notin @($cfg.SOURCE_PARTUUID,$cfg.OLD_ESP_PARTUUID,$cfg.F_PARTUUID)){throw 'An unreviewed partition blocks restoring F'}
            }
            $beforeSupported=$fpart | Get-PartitionSupportedSize
            if($beforeSupported.SizeMax -lt $fpart.Size){throw 'F does not support its current NTFS size'}
            & chkdsk.exe ($fletter+':') /f /x
            if($LASTEXITCODE -gt 1){throw 'F NTFS check did not complete cleanly; remaining original partitions retained'}
            $restorationStarted=$true
            Save-State 'F_RESTORE_REQUESTED' '' $true
            foreach($item in $removals){
                if(@(Get-Partition -DiskNumber $disk.Number | Where-Object {($_.Guid -replace '[{}]','') -eq $item.guid}).Count){Remove-ReviewedPart $item.guid $item.offset $item.size}
            }
            $fparts=@(Get-Partition -DiskNumber $disk.Number | Where-Object {($_.Guid -replace '[{}]','') -eq $cfg.F_PARTUUID})
            if($fparts.Count -ne 1 -or $fparts[0].Offset -ne 916835344384){throw 'F identity changed during restoration'}
            $fpart=$fparts[0]
            if($fpart.Size -lt 107374181888){
                $supported=$fpart | Get-PartitionSupportedSize
                if($supported.SizeMax -lt 107374181888){throw 'Original F size is not fully available after reviewed removals'}
                Resize-Partition -DiskNumber $disk.Number -PartitionNumber $fpart.PartitionNumber -Size 107374181888 -Confirm:$false
            }
            $null=Find-Part $cfg.F_PARTUUID 916835344384 107374181888 $disk.Number
            $restoredVolume=Get-Volume -DriveLetter $fletter
            if($restoredVolume.FileSystem -ne 'NTFS' -or $restoredVolume.Size -lt (107374181888-4MB) -or $restoredVolume.Size -gt 107374181888){throw 'Restored F filesystem capacity differs from the reviewed partition size'}
            & chkdsk.exe ($fletter+':') /scan
            if($LASTEXITCODE -gt 1){throw 'Restored F did not pass its final native NTFS scan'}
            Validate-Target
            Validate-Protected
            Bcd @('/set','{fwbootmgr}','displayorder',$hEntry,'{bootmgr}',$ocEntry)
            Next-Ubuntu
            $result=[ordered]@{completedAt=(Get-Date -Format o);rootPARTUUID=$cfg.TARGET_PARTUUID;rootFSUUID=$cfg.TARGET_FS_UUID;rootBytes=161061273600;FRestoredBytes=107374181888;oldUbuntuPartitionsRemoved=$true;protectedWindowsAndOpenCoreUnchanged=$true;nativeBootVerified=$true;kernel=$native.kernel;driverVersions=@($native.driverVersions);targetOfflineFsckVerified=$true;applicationDiagnosticCorrected=$true;applicationInstallExit=$native.applicationInstallExit;applicationDiagnoseExit=$native.applicationDiagnoseExit;GUIResolutionVisuallyConfirmed=$false}
            $result | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $root 'automatic-migration-result.json') -Encoding UTF8
            $result | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $auto 'automatic-migration-result.json') -Encoding UTF8
            Save-State 'DONE' '' $true
            Disable-ScheduledTask -TaskName $taskName | Out-Null
            Request-Restart 'Ubuntu and F partition sizes are restored. The three-system menu is ready. Ubuntu will start automatically; use your existing Ubuntu login.'
        }
        'DONE' { Disable-ScheduledTask -TaskName $taskName | Out-Null }
        default { throw ('Automatic job returned without verified success. Phase: '+$state.phase) }
    }
} catch {
    $detail=$_.Exception.Message
    if(-not $CheckOnly) {
        if($restorationStarted -and $auto -and (Test-Path -LiteralPath $auto)) {
            Save-State 'F_RESTORE_REQUESTED' ('Automatic retry after restoration interruption: '+$detail) $true
            Enable-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue | Out-Null
        } elseif($auto -and (Test-Path -LiteralPath $auto)) {
            Save-State 'FAILED' $detail
        }
        $_ | Out-String | Set-Content -LiteralPath (Join-Path $root 'automatic-migration-error.txt') -Encoding UTF8
        if(-not $restorationStarted){Disable-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue | Out-Null}
    }
    Write-Error -Message $detail -ErrorAction Continue
    exit 1
} finally { Stop-Transcript -ErrorAction SilentlyContinue | Out-Null }
