[CmdletBinding()]
param([Parameter(Mandatory=$true)][ValidateSet('syntax','prepare','apply','verify')][string]$Mode)
$ErrorActionPreference='Stop'
if ($PSVersionTable.PSVersion.Major -lt 7) { throw 'Use PowerShell 7.' }
$env:PYTHONUTF8='1'
$env:PYTHONIOENCODING='utf-8'
$env:PYTHONDONTWRITEBYTECODE='1'
[Console]::InputEncoding=[System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$python='C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
$root=Split-Path $PSScriptRoot -Parent
$deployer=Join-Path $root 'deploy-align-usb.py'
if ($Mode -eq 'syntax') {
    & $python -B -c 'import ast,pathlib,sys; root=pathlib.Path(sys.argv[1]); files=[root/"deploy-align-usb.py",root/"tests/verify_usb_align.py"]; [ast.parse(p.read_text(encoding="utf-8")) for p in files]; print("DEPLOYMENT_SYNTAX_PASSED")' $root
    exit $LASTEXITCODE
}
$receiptPath='D:\DSH\project\三系统\gop-screen-R3-20261210-final\r3-usb-deployment\r3-receipt.json'
if ((Get-FileHash -LiteralPath $receiptPath -Algorithm SHA256).Hash.ToLowerInvariant() -ne '0bc7fca36ca079ea9369751ad18bef2bc47eadd03cf22dbc0f85729825b64293') { throw 'Historical R3 receipt changed.' }
$receipt=Get-Content -LiteralPath $receiptPath -Raw -Encoding utf8 | ConvertFrom-Json
if ($receipt.status -ne 'R3_USB_WRITTEN_UNBUFFERED_READBACK_VERIFIED') { throw 'R3 receipt is not successful.' }
# Expected identities come from the verified historical receipt, never discovery.
$env:TRIBOOT_USB_VOLUME_PATH=$receipt.identityAfter.VolumePath
$env:TRIBOOT_USB_SERIAL=$receipt.identityAfter.SerialNumber.Trim()
$env:TRIBOOT_USB_PARTITION_GUID=$receipt.identityAfter.PartitionGuid
$env:TRIBOOT_USB_VOLUME_SERIAL=$receipt.identityAfter.VolumeSerial
$state=Join-Path $root 'deployment-local'
$executed=Join-Path $state 'deploy-align-usb.py'
$wrapperArchive=Join-Path $state 'invoke_usb_align.ps1'
if ($Mode -in @('apply','verify')) {
    if (!(Test-Path -LiteralPath $executed -PathType Leaf) -or !(Test-Path -LiteralPath $wrapperArchive -PathType Leaf)) { throw 'Prepared script archives missing.' }
    if ((Get-FileHash -LiteralPath $executed -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $deployer -Algorithm SHA256).Hash) { throw 'Deployer changed after prepare.' }
    if ((Get-FileHash -LiteralPath $wrapperArchive -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash) { throw 'Wrapper changed after prepare.' }
}
if ($Mode -eq 'verify') {
    & $python -B (Join-Path $PSScriptRoot 'verify_usb_align.py')
} else {
    & $python -B $deployer "--$Mode"
}
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if ($Mode -eq 'prepare') {
    foreach ($pair in @(@($deployer,$executed),@($PSCommandPath,$wrapperArchive))) {
        if (Test-Path -LiteralPath $pair[1]) { throw 'Refuse to overwrite executed script archive.' }
        Copy-Item -LiteralPath $pair[0] -Destination $pair[1]
        if ((Get-FileHash -LiteralPath $pair[0] -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $pair[1] -Algorithm SHA256).Hash) { throw 'Executed script archive mismatch.' }
    }
}
