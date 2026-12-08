$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$auto='H:\EFI\triboot-auto'
$taskName='DSH-Triboot-AutoMigration-20261206'
$cfg=Get-Content -LiteralPath (Join-Path $root 'migration-config.json') -Raw -Encoding UTF8|ConvertFrom-Json
$tokens=$null;$parseErrors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile((Join-Path $root 'Continue-AutoMigration.ps1'),[ref]$tokens,[ref]$parseErrors)
if($parseErrors.Count){throw 'Continuation parser failed'}
$allowed=@('Find-DiskByGuid','Find-Part','Assert-ReviewedFPrecheckRecovery','Assert-ApplicationRepairProof','Validate-BackupContents')
foreach($node in $ast.FindAll({param($n)$n -is [System.Management.Automation.Language.FunctionDefinitionAst]},$true)){
 if($node.Name -in $allowed){. ([scriptblock]::Create($node.Extent.Text))}
}
$disk=Find-DiskByGuid $cfg.HYV_DISK_GUID
$failed=Get-Content -LiteralPath (Join-Path $auto 'state.json') -Raw -Encoding UTF8|ConvertFrom-Json
$realReceipt=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'ntfs-repair-result.json') -Raw -Encoding UTF8|ConvertFrom-Json
$realBackups=Get-Content -LiteralPath (Join-Path $root 'retry-backup-content-verification.json') -Raw -Encoding UTF8|ConvertFrom-Json
$native=Get-Content -LiteralPath (Join-Path $auto 'native-boot-verification.json') -Raw -Encoding UTF8|ConvertFrom-Json
$offline=Get-Content -LiteralPath (Join-Path $auto 'app-repair-result.json') -Raw -Encoding UTF8|ConvertFrom-Json
$expected=Get-Content -LiteralPath (Join-Path $root 'app-web-retry-20261207\payload\patch.json') -Raw -Encoding UTF8|ConvertFrom-Json
$script:fixtureReceipt=$realReceipt
$script:fixtureBackups=$realBackups
function Get-Content {
 [CmdletBinding()]param([string]$LiteralPath,[switch]$Raw,[string]$Encoding='UTF8')
 if($LiteralPath -eq (Join-Path $PSScriptRoot 'ntfs-repair-result.json')){return ($script:fixtureReceipt|ConvertTo-Json -Depth 8)}
 if($LiteralPath -eq (Join-Path $root 'retry-backup-content-verification.json')){return ($script:fixtureBackups|ConvertTo-Json -Depth 8)}
 Microsoft.PowerShell.Management\Get-Content @PSBoundParameters
}
Assert-ReviewedFPrecheckRecovery $failed
Assert-ApplicationRepairProof $offline $expected $native
$rejected=[System.Collections.Generic.List[string]]::new()
function Expect-Rejection([string]$label,[scriptblock]$action){
 $didReject=$false
 try{& $action}catch{$didReject=$true}
 if(-not $didReject){throw ('Invalid input accepted: '+$label)}
 $rejected.Add($label)
}
foreach($case in @(
 @{field='FPartitionUUID';value='wrong'},
 @{field='FPartitionBytes';value=107374181888},
 @{field='FDirtyBitSet';value=$true},
 @{field='FHealth';value='Warning'},
 @{field='finalScanExit';value=$null},
 @{field='finalScanExit';value=-1},
 @{field='finalScanExit';value=1},
 @{field='partitionGeometryUnchanged';value=$false},
 @{field='oldUbuntuAndESPStillPresent';value=$false},
 @{field='failureStateSHA256';value=('0'*64)},
 @{field='nativeProofSHA256';value=('0'*64)},
 @{field='offlineProofSHA256';value=('0'*64)},
 @{field='scanLogSHA256';value=('0'*64)},
 @{field='supportedMax';value=23466082303},
 @{field='checkedAt';value='2026-12-07T07:50:00+08:00'}
)){
 $script:fixtureReceipt=$realReceipt|ConvertTo-Json -Depth 8|ConvertFrom-Json
 $script:fixtureReceipt.($case.field)=$case.value
 Expect-Rejection ('receipt-'+$case.field+'-'+[string]$case.value) {Assert-ReviewedFPrecheckRecovery $failed}
}
$script:fixtureReceipt=$realReceipt
foreach($case in @(@{field='phase';value='F_RESTORE_REQUESTED'},@{field='appsOK';value=$true},@{field='detail';value='Other failure'})){
 $bad=$failed|ConvertTo-Json|ConvertFrom-Json
 $bad.($case.field)=$case.value
 Expect-Rejection ('failure-'+$case.field) {Assert-ReviewedFPrecheckRecovery $bad}
}
$script:fixtureBackups=$realBackups|ConvertTo-Json -Depth 8|ConvertFrom-Json
$script:fixtureBackups.records=@(1..5|ForEach-Object{$realBackups.records[0]})
Expect-Rejection 'duplicate-backup-coverage' {Validate-BackupContents}
foreach($field in @('path','rawSHA256','sourceDevice','sourceOffset','sourceBytes')){
 $script:fixtureBackups=$realBackups|ConvertTo-Json -Depth 8|ConvertFrom-Json
 if($field -in @('sourceOffset','sourceBytes')){$script:fixtureBackups.records[0].$field=0}else{$script:fixtureBackups.records[0].$field='wrong'}
 Expect-Rejection ('backup-'+$field) {Validate-BackupContents}
}
$script:fixtureBackups=$realBackups
$applicationIf=@($ast.FindAll({param($n)$n -is [System.Management.Automation.Language.IfStatementAst] -and $n.Extent.Text -like '*Application installation/diagnosis failed*'},$true))
if($applicationIf.Count -ne 1){throw 'Application gate AST was not uniquely found'}
$condition=[scriptblock]::Create('return ('+$applicationIf[0].Clauses[0].Item1.Extent.Text+')')
$RetryFPrecheckFailure=$true
$state=$failed
if(& $condition){throw 'Real successful native application checks were rejected'}
foreach($field in @('applicationInstallExit','applicationDiagnoseExit')){
 foreach($value in @($null,-1,1)){
  $saved=$native.$field;$native.$field=$value
  if(-not (& $condition)){throw ('Invalid actual native gate accepted: '+$field)}
  $native.$field=$saved
  $rejected.Add('native-'+$field+'-'+[string]$value)
 }
}
$report=[ordered]@{testedAt=(Get-Date -Format o);continuationSHA256=(Get-FileHash -LiteralPath (Join-Path $root 'Continue-AutoMigration.ps1') -Algorithm SHA256).Hash;parserPassed=$true;actualRecoveryFunctionAcceptedCurrentReadOnlyEvidence=$true;actualOfflineProofAcceptedFreshNative=$true;negativeCasesRejected=@($rejected);mainExecuted=$false;partitionMutationExecuted=$false;BCDOrTaskChanged=$false;testKind='Actual AST-extracted guard functions and application condition, with receipt/metadata input fixtures. No destructive main, no complete archive rehash, no new native boot.'}
$report|ConvertTo-Json -Depth 5|Set-Content -LiteralPath (Join-Path $PSScriptRoot 'recovery-gate-tests.json') -Encoding UTF8
$report|ConvertTo-Json -Depth 5
