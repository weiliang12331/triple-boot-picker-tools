$ErrorActionPreference='Stop'
$work=$PSScriptRoot
$root=Split-Path -Parent $work
$source=Join-Path $root 'Continue-AutoMigration.ps1'
$tokens=$null
$parseErrors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile($source,[ref]$tokens,[ref]$parseErrors)
if($parseErrors.Count){throw ($parseErrors|Out-String)}
$fn=@($ast.FindAll({param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Assert-ApplicationRepairProof'},$true))
if($fn.Count -ne 1){throw 'Proof function not found exactly once'}
. ([scriptblock]::Create($fn[0].Extent.Text))
$cfg=Get-Content -LiteralPath (Join-Path $root 'migration-config.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$expected=Get-Content -LiteralPath (Join-Path $work 'payload\patch.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if($expected.repairID -ne 'web-cookie-20261207-01' -or @($expected.replacements).Count -ne 3){throw 'Wrong final proof metadata'}
$proof=[pscustomobject]@{
    token=$cfg.TOKEN
    repairID=$expected.repairID
    completedAt=[DateTimeOffset]::Now.AddMinutes(-2).ToString('o')
    targetPARTUUID=$cfg.TARGET_PARTUUID
    targetFSUUID=$cfg.TARGET_FS_UUID
    targetBytes=[uint64]161061273600
    targetWasUnmountedForFinalCheck=$true
    finalReadOnlyFsckExit=0
    patchedArchiveSHA256=$expected.patchedArchiveSHA256
    onlyInstallerManifestAndChecksumsChanged=$true
    landlockCorrectionRetained=$true
    originalUbuntuAndFUntouched=$true
    applicationRetestRequired=$true
}
$native=[pscustomobject]@{verifiedAt=[DateTimeOffset]::Now.AddMinutes(-1).ToString('o')}
Assert-ApplicationRepairProof $proof $expected $native
$cases=[ordered]@{
    'wrong-token'=@('token','wrong')
    'wrong-repair-id'=@('repairID','applications-20261206-01')
    'wrong-root-partition'=@('targetPARTUUID','00000000-0000-0000-0000-000000000000')
    'wrong-root-filesystem'=@('targetFSUUID','00000000-0000-0000-0000-000000000000')
    'wrong-size'=@('targetBytes',1)
    'mounted-final-check'=@('targetWasUnmountedForFinalCheck',$false)
    'failed-fsck'=@('finalReadOnlyFsckExit',1)
    'missing-fsck'=@('finalReadOnlyFsckExit',$null)
    'wrong-archive'=@('patchedArchiveSHA256',('0'*64))
    'checksum-scope-not-verified'=@('onlyInstallerManifestAndChecksumsChanged',$false)
    'landlock-not-retained'=@('landlockCorrectionRetained',$false)
    'original-partitions-not-retained'=@('originalUbuntuAndFUntouched',$false)
    'retest-not-required'=@('applicationRetestRequired',$false)
    'future-offline-time'=@('completedAt',[DateTimeOffset]::Now.AddHours(1).ToString('o'))
}
$rejected=@()
foreach($entry in $cases.GetEnumerator()){
    $candidate=$proof|ConvertTo-Json -Depth 5|ConvertFrom-Json
    $candidate.($entry.Value[0])=$entry.Value[1]
    $caught=$false
    try{Assert-ApplicationRepairProof $candidate $expected $native}catch{$caught=$true}
    if(-not $caught){throw ('Invalid proof accepted: '+$entry.Key)}
    $rejected+=$entry.Key
}
foreach($time in @($proof.completedAt,[DateTimeOffset]::Now.AddMinutes(-3).ToString('o'))){
    $caught=$false
    try{Assert-ApplicationRepairProof $proof $expected ([pscustomobject]@{verifiedAt=$time})}catch{$caught=$true}
    if(-not $caught){throw 'Native test at/before correction was accepted'}
}
$missing=$proof|ConvertTo-Json -Depth 5|ConvertFrom-Json
$missing.PSObject.Properties.Remove('onlyInstallerManifestAndChecksumsChanged')
$caught=$false
try{Assert-ApplicationRepairProof $missing $expected $native}catch{$caught=$true}
if(-not $caught){throw 'Missing scope flag was accepted'}
$result=[ordered]@{parserPassed=$true;actualFunctionTested=$true;validFinalProofAccepted=$true;negativeCasesRejected=$rejected;staleAndEqualNativeTimesRejected=$true;missingScopeFlagRejected=$true;noContinuationMainOrPartitionMutationExecuted=$true}
$output=Join-Path $work 'proof-gate-test.json'
if(Test-Path -LiteralPath $output){throw 'Test report already exists'}
$result|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $output -Encoding UTF8
$result|ConvertTo-Json -Depth 5
