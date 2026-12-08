# Local offline dependency fetch check; package lifecycle scripts disabled.
$ErrorActionPreference='Stop'
$dshPrep='D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件\DSH离线依赖准备'
$env:USERPROFILE=Join-Path $dshPrep 'private-home'
$env:LOCALAPPDATA=Join-Path $dshPrep 'private-home\AppData\Local'
$env:APPDATA=Join-Path $dshPrep 'private-home\AppData\Roaming'
$env:XDG_CACHE_HOME=Join-Path $dshPrep 'cache'
$env:XDG_STATE_HOME=Join-Path $dshPrep 'state'
$env:npm_config_cache=Join-Path $dshPrep 'cache\npm'
$env:COREPACK_ENABLE_AUTO_PIN='0'
$nodeExe='C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe'
$pnpmScript='C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\pnpm\bin\pnpm.mjs'
Set-Location -LiteralPath $dshPrep
& $nodeExe $pnpmScript fetch --offline --ignore-scripts --virtual-store-dir (Join-Path $dshPrep 'offline-probe\node_modules\.pnpm') --store-dir (Join-Path $dshPrep 'pnpm-store') --reporter append-only *> (Join-Path $dshPrep 'offline-fresh-store-verification.txt')
$rc=$LASTEXITCODE
[ordered]@{Time=(Get-Date -Format o);Command='pnpm fetch --offline --ignore-scripts --virtual-store-dir ./offline-probe/node_modules/.pnpm --store-dir ./pnpm-store';ExitCode=$rc;PackageScriptsExecuted=$false;LinuxRuntimeExecuted=$false} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $dshPrep 'offline-fresh-store-verification.json') -Encoding utf8
exit $rc
