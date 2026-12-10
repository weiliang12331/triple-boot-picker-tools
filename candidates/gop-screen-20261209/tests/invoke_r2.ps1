[CmdletBinding()]
param(
    [ValidateSet('native','build','adapt','syntax')][string]$Task='native',
    [string]$RunId='',
    [string]$Assets='D:\DSH\project\三系统\usb-snap-menu-20261209\stage\EFI\TribootSnap\assets.bin'
)
$ErrorActionPreference='Stop'
if ($PSVersionTable.PSVersion.Major -lt 7) { throw 'Run this wrapper using the explicit PowerShell 7 executable.' }
$env:PYTHONUTF8='1'
$env:PYTHONIOENCODING='utf-8'
$env:LANG='C.UTF-8'
$env:LC_ALL='C.UTF-8'
$env:PYTHONDONTWRITEBYTECODE='1'
[Console]::InputEncoding=[System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$python='C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
if ($Task -eq 'adapt') {
    & $python (Join-Path $PSScriptRoot 'adapt_render_r2.py')
} elseif ($Task -eq 'syntax') {
    & $python -c "import ast,pathlib; root=pathlib.Path(__import__('sys').argv[1]); files=[root/'tests'/'run_native_r2.py',root/'build_r2.py',root/'tests'/'adapt_render_r2.py']; [(ast.parse(p.read_text(encoding='utf-8')),print('AST PASS '+p.name)) for p in files]" (Split-Path $PSScriptRoot -Parent)
} else {
    $script=if ($Task -eq 'native') { Join-Path $PSScriptRoot 'run_native_r2.py' } else { Join-Path (Split-Path $PSScriptRoot -Parent) 'build_r2.py' }
    $arguments=@($script)
    if ($RunId) { $arguments+=@('--run-id',$RunId) }
    if ($Task -eq 'native') { $arguments+=@('--assets',$Assets) }
    & $python @arguments
}
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
