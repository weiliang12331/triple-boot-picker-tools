[CmdletBinding()]
param(
    [ValidateSet('prepare','syntax','qemu','grub','review-capture','archive','audit')][string]$Task='prepare',
    [string]$Binary='D:\DSH\gear-align-build-20261211\efi\align-final-20261211\diagnostic\Picker.efi',
    [string]$Snapshot='D:\DSH\project\三系统\gop-screen-R3-20261210-final\r3-usb-deployment\r3-readback',
    [string]$SelectedQemuRun='',
    [string]$SelectedGrubRun=''
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
if ($PSVersionTable.PSVersion.ToString() -ne '7.6.9') { throw 'Use the explicitly approved PowerShell 7.6.9 executable with -File.' }
$env:PYTHONUTF8='1'
$env:PYTHONIOENCODING='utf-8'
$env:LANG='C.UTF-8'
$env:LC_ALL='C.UTF-8'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:GIT_OPTIONAL_LOCKS='0'
[Console]::InputEncoding=[System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$python='C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
$root=Split-Path $PSScriptRoot -Parent
$repository=Split-Path (Split-Path $root -Parent) -Parent
$stage=Join-Path $root 'stage'
$outputRoot='C:\Users\Administrator\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\LocalLow\DSH-Gear-Align-20261211'
$evidence=Join-Path $root 'evidence'
$expectedBinary='fbd237aa39eba2ea3401924222858a34bc7d9f97262a88634927cd8bebe2e07f'
$expectedAssets='87ee4c5a69d2eeb578fc5bf62fd84afe3cea16eb9c90b50b83a414c21b5734f0'
$expectedGrub='e42cb8a44a1b3cdde121a041335bbe0af138f7786ae669597aa0c5d7c1a66cda'
$expectedEnv='debdcd240dec3bde2ae825518de88cefed80f43b10c27fe8be0507ece5f56a34'
function Hash([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Assert-Local([string]$Path,[string]$Boundary) {
    $absolute=[IO.Path]::GetFullPath($Path)
    $bound=[IO.Path]::GetFullPath($Boundary).TrimEnd('\')
    if (-not ($absolute.Equals($bound,[StringComparison]::OrdinalIgnoreCase) -or $absolute.StartsWith($bound+'\',[StringComparison]::OrdinalIgnoreCase))) { throw ('Outside approved boundary: '+$Path) }
    if ($absolute.StartsWith('\\') -or $absolute.Contains(',')) { throw 'Only ordinary local filesystem paths are accepted.' }
    $probe=$absolute
    while ($probe) {
        if (Test-Path -LiteralPath $probe) {
            $item=Get-Item -LiteralPath $probe -Force
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw ('Reparse point is prohibited: '+$probe) }
        }
        $parent=Split-Path $probe -Parent
        if ($parent -eq $probe) { break }
        $probe=$parent
    }
    $absolute
}
function Assert-Hash([string]$Path,[string]$Expected) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw ('Missing file: '+$Path) }
    if ((Hash $Path) -ne $Expected) { throw ('SHA256 mismatch: '+$Path) }
}
function Write-Json([string]$Path,$Value) { $Value | ConvertTo-Json -Depth 60 | Set-Content -LiteralPath $Path -Encoding utf8NoBOM }
function Assert-Stage {
    Assert-Hash (Join-Path $stage 'EFI\TribootSnap\Picker.efi') $expectedBinary
    if ((Get-Item -LiteralPath (Join-Path $stage 'EFI\TribootSnap\Picker.efi')).Length -ne 570880) { throw 'Unexpected approved EFI length.' }
    Assert-Hash (Join-Path $stage 'EFI\TribootSnap\assets.bin') $expectedAssets
    Assert-Hash (Join-Path $stage 'EFI\TribootSnap\choice.env') $expectedEnv
    Assert-Hash (Join-Path $stage 'boot\grub\grub.cfg') $expectedGrub
}
function Copy-Evidence([string]$Source,[string]$Relative) {
    $destination=Join-Path $root $Relative
    $null=Assert-Local $Source $outputRoot
    $null=Assert-Local $destination $evidence
    Copy-Item -LiteralPath $Source -Destination $destination
    Assert-Hash $destination (Hash $Source)
}
$null=Assert-Local $stage $root
$null=Assert-Local $outputRoot $outputRoot
switch ($Task) {
    'syntax' {
        & $python -B -c 'import ast,pathlib,sys; root=pathlib.Path(sys.argv[1]); files=[root/"run_qemu.py",root/"run_grub.py"]; [(ast.parse(p.read_text(encoding="utf-8")),print("AST PASS "+p.name)) for p in files]' $PSScriptRoot
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        $tokens=$null;$parseErrors=$null
        $null=[System.Management.Automation.Language.Parser]::ParseFile($PSCommandPath,[ref]$tokens,[ref]$parseErrors)
        if ($parseErrors.Count) { throw ($parseErrors | Out-String) }
        Write-Output ('PowerShell '+$PSVersionTable.PSVersion+' wrapper syntax PASS; UTF8; Python -B')
    }
    'prepare' {
        $null=Assert-Local $Binary 'D:\DSH\gear-align-build-20261211'
        $null=Assert-Local $Snapshot 'D:\DSH\project\三系统\gop-screen-R3-20261210-final\r3-usb-deployment\r3-readback'
        Assert-Hash $Binary $expectedBinary
        if ((Get-Item -LiteralPath $Binary).Length -ne 570880) { throw 'Unexpected approved EFI length.' }
        $inputs=@(
            @{relative='EFI\TribootSnap\assets.bin';expected=$expectedAssets},
            @{relative='EFI\TribootSnap\choice.env';expected=$expectedEnv},
            @{relative='boot\grub\grub.cfg';expected=$expectedGrub}
        )
        foreach ($inputFile in $inputs) {
            $source=Join-Path $Snapshot $inputFile.relative
            $null=Assert-Local $source $Snapshot
            Assert-Hash $source $inputFile.expected
        }
        if (Test-Path -LiteralPath $outputRoot) {
            if (@(Get-ChildItem -LiteralPath $outputRoot -Force).Count) { throw 'Fresh output required; do not reuse prior test results.' }
        }
        $null=New-Item -ItemType Directory -Path (Join-Path $stage 'EFI\TribootSnap') -Force
        $null=New-Item -ItemType Directory -Path (Join-Path $stage 'boot\grub') -Force
        Copy-Item -LiteralPath $Binary -Destination (Join-Path $stage 'EFI\TribootSnap\Picker.efi')
        foreach ($inputFile in $inputs) { Copy-Item -LiteralPath (Join-Path $Snapshot $inputFile.relative) -Destination (Join-Path $stage $inputFile.relative) }
        Assert-Stage
        $null=New-Item -ItemType Directory -Path $outputRoot -Force
        $null=New-Item -ItemType Directory -Path $evidence -Force
        $records=@()
        foreach ($relative in @('EFI\TribootSnap\Picker.efi','EFI\TribootSnap\assets.bin','EFI\TribootSnap\choice.env','boot\grub\grub.cfg')) {
            $path=Join-Path $stage $relative
            $records+=@{relative=$relative.Replace('\','/');sha256=(Hash $path);bytes=(Get-Item -LiteralPath $path).Length}
        }
        Write-Json (Join-Path $evidence 'integration-inputs.json') @{
            status='PINNED_LOCAL_INPUTS_MATCH';powerShellVersion=$PSVersionTable.PSVersion.ToString();python=$python;pythonBytecodeDisabled=$true
            inputs=$records;sourceSnapshotReadOnly=$true;usbWritten=$false;hostDrivesExposed=$false;rawDisksExposed=$false;networkExposed=$false
            physicalUEFITest=$false;preparedAt=[datetime]::Now.ToString('o')
        }
        Write-Output 'PREPARE PASS: approved EFI, assets, env, GRUB hashes match; local stage only.'
    }
    'qemu' {
        Assert-Stage
        & $python -B (Join-Path $PSScriptRoot 'run_qemu.py') --output $outputRoot
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    'grub' {
        Assert-Stage
        & $python -B (Join-Path $PSScriptRoot 'run_grub.py') --stage $stage
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    'review-capture' {
        # The first R3-style readiness probe accepted firmware splash. Keep a small correction record.
        $rejected=Join-Path $outputRoot 'qemu-20261211-132629-f1c735'
        $resolved=Assert-Local $rejected $outputRoot
        if ($resolved -ne 'C:\Users\Administrator\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\LocalLow\DSH-Gear-Align-20261211\qemu-20261211-132629-f1c735') { throw 'Unexpected cleanup target.' }
        $reportPath=Join-Path $resolved 'report.json'
        $rejectedReport=Get-Content -LiteralPath $reportPath -Raw -Encoding utf8 | ConvertFrom-Json
        if (-not $rejectedReport.qemuStopped -or $rejectedReport.binarySHA256 -ne $expectedBinary) { throw 'Rejected capture guest is not safely stopped.' }
        if (Get-Process -Id $rejectedReport.qemuPID -ErrorAction SilentlyContinue) { throw 'Rejected guest PID is active.' }
        Assert-Hash (Join-Path $resolved 'menu.png') '40d5f8145004606fbb16ac7bd24b62234d76ff87a3683a9370ed92c01f15a8f4'
        Assert-Hash (Join-Path $resolved 'gear-selected.png') '5ffff095efc80e6e4cd2d6e37bdb795bb1842e2b5023550e9a64ad55fc3024da'
        Write-Json (Join-Path $evidence 'integration-capture-correction.json') @{
            status='EARLY_CAPTURE_REJECTED_AND_REPLACED';reason='Visual review identified OVMF splash and uninitialized framebuffer in early menu/gear captures; center-white-only readiness was insufficient.'
            correction='Require five colored tiles and central logo in consecutive frames, recheck menu before sending navigation, then capture settled gear selection.'
            rejectedReportSHA256=(Hash $reportPath);binarySHA256=$expectedBinary;qemuStopped=$true;qemuPID=$rejectedReport.qemuPID;qemuReturnCode=$rejectedReport.qemuReturnCode
            rejectedMenuSHA256=(Hash (Join-Path $resolved 'menu.png'));rejectedGearSHA256=(Hash (Join-Path $resolved 'gear-selected.png'))
            discardedEvidenceUsedAsPass=$false;removedPrivateRun=$resolved;reviewedAt=[datetime]::Now.ToString('o')
        }
        # Exact resolved run path was checked above; it contains only this stopped rejected test run.
        Remove-Item -LiteralPath $resolved -Recurse -Force
        if (Test-Path -LiteralPath $resolved) { throw 'Rejected temporary run cleanup failed.' }
        Write-Output 'CAPTURE CORRECTION RECORDED: rejected early frames excluded, stopped private run removed.'
    }
    'archive' {
        Assert-Stage
        if (-not $SelectedQemuRun -or -not $SelectedGrubRun) { throw 'Archive requires explicit successful QEMU and GRUB run directories.' }
        $qemuRun=Assert-Local $SelectedQemuRun $outputRoot
        $grubRun=Assert-Local $SelectedGrubRun $outputRoot
        if (-not (Test-Path -LiteralPath $qemuRun -PathType Container) -or -not (Test-Path -LiteralPath $grubRun -PathType Container)) { throw 'Selected successful run is missing.' }
        $qemuReport=Join-Path $qemuRun 'report.json';$grubReport=Join-Path $grubRun 'report.json'
        $qr=Get-Content -LiteralPath $qemuReport -Raw -Encoding utf8 | ConvertFrom-Json
        $gr=Get-Content -LiteralPath $grubReport -Raw -Encoding utf8 | ConvertFrom-Json
        if ($qr.status -ne 'QEMU_DIAGNOSTIC_AND_SAVE_PASSED' -or $qr.binarySHA256 -ne $expectedBinary -or -not $qr.qemuStopped -or -not $qr.bootProbe.pickerHeuristic -or -not $qr.gearSelectedProbe.iconMatchesApprovedPreview) { throw 'Picker QEMU/readiness/gear gate failed.' }
        if ($gr.status -ne 'PASSED' -or $gr.passedCases -ne 5 -or $gr.caseCount -ne 5 -or $gr.pickerSHA256 -ne $expectedBinary -or -not $gr.qemuStopped) { throw 'Five-case GRUB gate failed.' }
        if (@($gr.cases | Where-Object { $_.status -ne 'PASSED' -or -not $_.qemuStopped }).Count) { throw 'A GRUB case or stopped-guest gate failed.' }
        $guestPids=@($qr.qemuPID)+@($gr.guestStops | ForEach-Object { $_.pid })
        foreach ($guestPid in $guestPids) { if ($guestPid -and (Get-Process -Id $guestPid -ErrorAction SilentlyContinue)) { throw ('Recorded guest PID remains active: '+$guestPid) } }
        # Check every actual QEMU argv: only private FAT/vars and read-only OVMF code.
        $commands=@();$commands+=,@($qr.command)
        foreach ($case in $gr.cases) { $commands+=,@($case.command) }
        foreach ($command in $commands) {
            if (-not ($command -contains '-nodefaults') -or -not ($command -contains '-net')) { throw 'QEMU isolation flags are absent.' }
            $networkIndex=[array]::IndexOf($command,'-net')
            if ($command[$networkIndex+1] -ne 'none') { throw 'QEMU networking is enabled.' }
            foreach ($argument in $command) {
                if ($argument -match 'PhysicalDrive|GLOBALROOT|host_device|hostbus=|hostaddr=|usb-host|/dev/|\\\\\.\\') { throw 'Host/raw/USB device argument is prohibited.' }
                if ($argument -like '*file=*') {
                    $filePath=($argument -split 'file=',2)[1] -replace ',readonly=on$',''
                    if ($argument -like 'if=pflash,*unit=0,*') {
                        if ($argument -notlike '*readonly=on*' -or $filePath -notlike '*\tools\emulator-runtime-extra\OVMF_CODE_4M.fd') { throw 'Unexpected firmware code input.' }
                    } else { $null=Assert-Local $filePath $outputRoot }
                }
            }
        }
        $rawText=[IO.File]::ReadAllText($qemuReport)+[IO.File]::ReadAllText($grubReport)
        if ($rawText -match '(?i)PhysicalDrive|\\\\\.\\|serialnumber|uniqueid') { throw 'Private device identity appeared in a raw report; investigate before archive.' }
        Copy-Evidence $qemuReport 'evidence/integration-qemu-report.json'
        Copy-Evidence $grubReport 'evidence/integration-grub-report.json'
        foreach ($name in @('menu.png','gear-selected.png','diagnostic.png','diagnostic-ignored-keys.png','returned.png','saved-macos.png','diagnostic-after-save.png')) {
            Copy-Evidence (Join-Path $qemuRun $name) ('evidence/integration-qemu-'+$name)
        }
        foreach ($name in @('serial.log','stderr.log')) {
            $source=Join-Path $qemuRun $name
            if (([IO.File]::ReadAllText($source)) -match '(?i)PhysicalDrive|\\\\\.\\|serialnumber|uniqueid') { throw 'Device identity in QEMU record.' }
            Copy-Evidence $source ('evidence/integration-qemu-'+$name.Replace('.log','.txt'))
        }
        foreach ($case in $gr.cases) {
            $caseDir=Join-Path $grubRun $case.case
            Copy-Evidence (Join-Path $caseDir 'report.json') ('evidence/integration-grub-'+$case.case+'-report.json')
            $serialFile=Join-Path $caseDir 'session\serial.log'
            if (([IO.File]::ReadAllText($serialFile)) -match '(?i)PhysicalDrive|\\\\\.\\|serialnumber|uniqueid') { throw 'Device identity in GRUB serial record.' }
            Copy-Evidence $serialFile ('evidence/integration-grub-'+$case.case+'-serial.txt')
        }
        $evidenceHashes=[ordered]@{}
        foreach ($item in Get-ChildItem -LiteralPath $evidence -File -Filter 'integration-*' | Sort-Object Name) {
            $relative=[IO.Path]::GetRelativePath($root,$item.FullName).Replace('\','/')
            $evidenceHashes[$relative]=Hash $item.FullName
        }
        $scriptHashes=[ordered]@{}
        foreach ($name in @('run_qemu.py','run_grub.py','verify_integration.ps1')) { $scriptHashes['tests/'+$name]=Hash (Join-Path $PSScriptRoot $name) }
        $summary=[ordered]@{
            status='ALIGN_ISOLATED_INTEGRATION_PASSED';binarySHA256=$expectedBinary;binaryBytes=570880
            qemuPassed=$true;grubPassed=$true;grubPassedCases=5;qemuStopped=$true
            physicalUEFITest=$false;physicalNoFlickerClaimed=$false;usbWritten=$false;usbDeviceAccessed=$false
            hostDrivesExposed=$false;rawDisksExposed=$false;networkExposed=$false;OSDispatchUsesStubs=$true
            qemuReport='evidence/integration-qemu-report.json';grubReport='evidence/integration-grub-report.json'
            gearSelectedFrame='evidence/integration-qemu-gear-selected.png';evidenceSHA256=$evidenceHashes;scriptsSHA256=$scriptHashes
            qemuRun=$qemuRun;grubRun=$grubRun;guestCount=$guestPids.Count;stoppedGuestPIDs=$guestPids
            grubCases=@($gr.cases | ForEach-Object { @{case=$_.case;status=$_.status;inputDefault=$_.inputDefault;envAfter=$_.envAfter;qemuStopped=$_.qemuStopped} })
            completedAt=[datetime]::Now.ToString('o');powerShellVersion=$PSVersionTable.PSVersion.ToString()
            limitations=@('Local private QEMU/FAT/OVMF only; physical boot, hardware flicker and hardware FPS are not established.','Real GRUB wrapper runs; OS/FirPE dispatch functions are test stubs.','Private stage, FAT images, OVMF variables and dependencies are excluded from archived evidence.')
        }
        Write-Json (Join-Path $root 'integration-summary.json') $summary
        Write-Output ('ARCHIVE PASS summarySHA256='+(Hash (Join-Path $root 'integration-summary.json')))
        Write-Output ('QEMU reportSHA256='+(Hash (Join-Path $evidence 'integration-qemu-report.json')))
        Write-Output ('GRUB reportSHA256='+(Hash (Join-Path $evidence 'integration-grub-report.json')))
    }
    'audit' {
        & git -C $repository diff --check -- 'candidates/gear-align-20261211/tests/run_qemu.py' 'candidates/gear-align-20261211/tests/run_grub.py' 'candidates/gear-align-20261211/tests/verify_integration.ps1' 'candidates/gear-align-20261211/evidence/integration-*' 'candidates/gear-align-20261211/integration-summary.json'
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & git -C $repository status --short -- 'candidates/gear-align-20261211'
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & git -C $repository rev-parse HEAD
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
}
