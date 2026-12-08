from pathlib import Path
from datetime import datetime
import json,hashlib,shutil,ast,subprocess
O=Path(__file__).resolve().parent;B=O/'bundle';D=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件')
for name,flag in [('一键安装三件套.sh',''),('检查三件套.sh','--check'),('启动三件套.sh','--launch')]:
 content='''#!/usr/bin/env bash
set -euo pipefail
scriptdir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
kit="$scriptdir/三件套离线安装包"
command -v sha256sum >/dev/null || { printf '%s\\n' '缺少 sha256sum。请在 Ubuntu 终端运行。' >&2; exit 1; }
[[ -s "$kit/SHA256SUMS" && -s "$scriptdir/三件套清单.sha256" ]] || { echo '安装包不完整：请复制/解包整个软件目录，不能只复制sh。' >&2; exit 1; }
(cd -- "$scriptdir" && sha256sum -c -- 三件套清单.sha256)
(cd -- "$kit" && sha256sum -c -- SHA256SUMS)
command -v python3 >/dev/null || { echo '缺少 Python3；Ubuntu26.04标准桌面自带。' >&2; exit 1; }
exec python3 "$kit/installer.py" '''+flag+' "$@"\n'
 (O/name).write_text(content,encoding='utf8',newline='\n')
# Exact system dependency identities. All below occur in the prepared ISO standard manifest.
system={'target':'Ubuntu 26.04 amd64 standard desktop','node_packages':['libatomic1','libstdc++6','libgcc-s1','libc6'],'magpie_packages':['libwayland-client0','libglib2.0-0t64','libwebkit2gtk-4.1-0','libgtk-3-0t64','libgdk-pixbuf-2.0-0','libsoup-3.0-0','libjavascriptcoregtk-4.1-0','libfontconfig1','libx11-6'],'desktop_optional':'OpenAI chatgpt_amd64.deb; use APT to resolve exact versioned t64 Provides','offline_system_scope':'System libraries are supplied by the existing Ubuntu26.04 standard installation, not a self-contained replacement rootfs. Complete generic APT closure was not resolved on Windows. Actual installed state is checked by dpkg/ldd/APT simulation. Missing libraries require --online-fallback or separately cached matching Ubuntu packages.','offline_application_payloads':['Magpie native ELF','Official Codex JS wrapper + complete Linux x64 native package','Node26.14.0 Linux x64','pnpm11.28.5','DSH0.2.2-rc.5 + complete599-package store + full public registry metadata for supply-chain verification'],'runtime_features_not_included':['model weights or hosted inference','user credentials or login','DSH Desktop primary runtime / Python scientific Office dependencies','optional later plugins/models','automatic source builds']}
(B/'system-dependencies.json').write_text(json.dumps(system,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
# Public origin metadata accompanies every re-used upstream artifact.
for folder in ['metadata','evidence']:
 target=B/'provenance'/folder;target.mkdir(parents=True,exist_ok=True)
 if folder=='metadata':
  for p in (O/folder).iterdir():
   if p.is_file():shutil.copyfile(p,target/p.name)
 else:
  for name in ['minimal.standard.manifest.full','offline-clean-install-verification.json','offline-clean-install-verification.txt']:
   p=O/folder/name
   if p.exists():shutil.copyfile(p,target/name)
for name in ['payload-preparation.json','binary-inspection.json','store-archive.json','complete-public-metadata.json']:
 shutil.copyfile(O/name,B/'provenance'/name)
for name in ['software-dependency-provides.json','offline-and-theme.json']:
 shutil.copyfile(O.parents[1]/'agent-ubuntu/audit-round2'/name,B/'provenance'/name)
for name in ['ubuntu-signature-verification.json']:
 shutil.copyfile(O.parents[1]/'resume'/name,B/'provenance'/name)
# Exact Codex desktop identity is a small separate factual record.
x=json.loads((O/'binary-inspection.json').read_text('utf8'));identity=x['chatgpt_payload_identity']
package=next(v for k,v in identity.items() if k.endswith('!/package.json'))
record={'source':'https://persistent.oaistatic.com/codex-app-prod/linux/deb/latest/chatgpt_amd64.deb','outer_deb_package':'chatgpt','outer_desktop_name':'ChatGPT','inner_asar_package':{k:package[k] for k in ['name','productName','author','version','description','codexBuildFlavor','codexBuildNumber','desktopName']},'conclusion':'Actual downloaded official desktop payload identifies Codex inside; outer OS packaging still says ChatGPT. Optional, independent of default Codex CLI0.174.0.','signature_limit':'OpenAI origin HTTPS and locally recorded SHA256; vendor detached signature/repository signature not available in this preparation.'}
(B/'provenance/openai-desktop-identity.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8')
print('Entry scripts and provenance prepared')
