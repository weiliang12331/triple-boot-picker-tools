#!/usr/bin/env bash
set -euo pipefail
scriptdir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
kit="$scriptdir/三件套离线安装包"
command -v sha256sum >/dev/null || { printf '%s\n' '缺少 sha256sum。请在 Ubuntu 终端运行。' >&2; exit 1; }
[[ -s "$kit/SHA256SUMS" && -s "$scriptdir/三件套清单.sha256" ]] || { echo '安装包不完整：请复制/解包整个软件目录，不能只复制sh。' >&2; exit 1; }
(cd -- "$scriptdir" && sha256sum -c -- 三件套清单.sha256)
(cd -- "$kit" && sha256sum -c -- SHA256SUMS)
command -v python3 >/dev/null || { echo '缺少 Python3；Ubuntu26.04标准桌面自带。' >&2; exit 1; }
exec python3 "$kit/installer.py" --launch "$@"
