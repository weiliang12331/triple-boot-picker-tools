[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$BuildReport,
    [string]$OutputRoot='C:\Users\Administrator\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\LocalLow\DSH-Gop-Screen-R3-20261210'
)
$ErrorActionPreference='Stop'
if ($PSVersionTable.PSVersion.Major -lt 7) { throw 'Use PowerShell 7.' }
$env:PYTHONUTF8='1'
$env:PYTHONIOENCODING='utf-8'
$env:PYTHONDONTWRITEBYTECODE='1'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$python='C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
$root=Split-Path $PSScriptRoot -Parent
$build=Get-Content -LiteralPath $BuildReport -Raw -Encoding utf8 | ConvertFrom-Json
if ($build.status -ne 'EFI_R3_COMPILED_AND_PE_CHECKED' -or !$build.liveSourcesMatchSnapshot) { throw 'Current isolated EFI build is not verified.' }
$binary=$build.binaries.diagnostic.path
if ((Get-FileHash -LiteralPath $binary -Algorithm SHA256).Hash.ToLowerInvariant() -ne $build.binaries.diagnostic.sha256) { throw 'Built EFI differs from its report.' }
foreach ($entry in $build.sourcesSHA256.PSObject.Properties) {
    $source=Join-Path (Join-Path $root 'src') $entry.Name
    if ((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant() -ne $entry.Value) { throw "Source changed: $($entry.Name)" }
}
# This path is the local fixture, never a physical USB volume.
$stage=Join-Path $root 'stage'
$picker=Join-Path $stage 'EFI\TribootSnap\Picker.efi'
if (!(Test-Path -LiteralPath (Join-Path $stage 'EFI\TribootSnap\assets.bin') -PathType Leaf)) { throw 'Missing local stage assets.' }
Copy-Item -LiteralPath $binary -Destination $picker -Force
if ((Get-FileHash -LiteralPath $picker -Algorithm SHA256).Hash.ToLowerInvariant() -ne $build.binaries.diagnostic.sha256) { throw 'Local stage copy failed.' }
& $python -B (Join-Path $PSScriptRoot 'run_qemu.py') --binary $binary --assets (Join-Path $stage 'EFI\TribootSnap\assets.bin') --output $OutputRoot
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $python -B (Join-Path $PSScriptRoot 'run_grub.py') --stage $stage
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
foreach ($entry in $build.sourcesSHA256.PSObject.Properties) {
    $source=Join-Path (Join-Path $root 'src') $entry.Name
    if ((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant() -ne $entry.Value) { throw "Source changed during integration: $($entry.Name)" }
}
Write-Output 'R3 isolated QEMU and five-case GRUB checks passed.'
