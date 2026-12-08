$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$path=Join-Path $root 'Continue-AutoMigration.ps1'
$tokens=$null;$errors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile($path,[ref]$tokens,[ref]$errors)
if(@($errors).Count){throw ($errors | Out-String)}
$definition=$ast.Find({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Assert-ApplicationRepairProof'},$true)
if($null -eq $definition){throw 'Proof-gate function not found'}
. ([scriptblock]::Create($definition.Extent.Text))
$cfg=Get-Content -LiteralPath (Join-Path $root 'migration-config.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$expected=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'payload\patch.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$proof=[pscustomobject]@{token=$cfg.TOKEN;repairID=$expected.repairID;targetPARTUUID=$cfg.TARGET_PARTUUID;targetFSUUID=$cfg.TARGET_FS_UUID;targetBytes=161061273600;targetWasUnmountedForFinalCheck=$true;finalReadOnlyFsckExit=0;onlyDiagnosticAndManifestChanged=$true;originalUbuntuAndFUntouched=$true;patchedArchiveSHA256=$expected.patchedArchiveSHA256;completedAt=[DateTimeOffset]::Now.AddMinutes(-3).ToString('o')}
$native=[pscustomobject]@{verifiedAt=[DateTimeOffset]::Now.AddMinutes(-2).ToString('o')}
Assert-ApplicationRepairProof $proof $expected $native
$cases=@('wrong-token','wrong-partition','mounted-target','missing-fsck-status','failed-fsck','wrong-archive','old-native-evidence','future-offline-time')
$passed=@()
foreach($case in $cases){
    $candidate=$proof | ConvertTo-Json | ConvertFrom-Json
    $candidateNative=$native | ConvertTo-Json | ConvertFrom-Json
    switch($case){
        'wrong-token' {$candidate.token='invalid'}
        'wrong-partition' {$candidate.targetPARTUUID='00000000-0000-0000-0000-000000000000'}
        'mounted-target' {$candidate.targetWasUnmountedForFinalCheck=$false}
        'missing-fsck-status' {$candidate.finalReadOnlyFsckExit=$null}
        'failed-fsck' {$candidate.finalReadOnlyFsckExit=4}
        'wrong-archive' {$candidate.patchedArchiveSHA256='invalid'}
        'old-native-evidence' {$candidateNative.verifiedAt=[DateTimeOffset]::Now.AddHours(-1).ToString('o')}
        'future-offline-time' {$candidate.completedAt=[DateTimeOffset]::Now.AddHours(1).ToString('o')}
    }
    $rejected=$false
    try {Assert-ApplicationRepairProof $candidate $expected $candidateNative} catch {$rejected=$true}
    if(-not $rejected){throw ('Unsafe proof was accepted: '+$case)}
    $passed+=$case
}
$result=[ordered]@{testedAt=(Get-Date -Format o);continuationSyntaxPassed=$true;validSyntheticProofAccepted=$true;unsafeProofCasesRejected=$passed;liveStateUnchanged=$true;executedContinuationMain=$false}
$out=Join-Path $PSScriptRoot 'proof-gate-test.json'
if(Test-Path -LiteralPath $out){throw 'Gate test report already exists'}
$result | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $out -Encoding UTF8
$result | ConvertTo-Json -Depth 4
