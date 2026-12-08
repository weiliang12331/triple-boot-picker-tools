from pathlib import Path
from datetime import datetime
import subprocess,hashlib,json,tarfile,os
O=Path(__file__).resolve().parent;D=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件')
PY=r'C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
BASH=r'D:\Hermes\runtime\git-2.56.1+1-win32-x64\usr\bin\bash.exe'
env=dict(os.environ);env['PYTHONUTF8']='1'
p=subprocess.run([PY,str(D/'三件套离线安装包/installer.py'),'--verify-only'],capture_output=True,text=True,encoding='utf8',env=env)
assert p.returncode==0,p.stdout+p.stderr
q=subprocess.run([BASH,'-c','/d/Hermes/runtime/git-2.56.1+1-win32-x64/usr/bin/sha256sum.exe -c -- 三件套清单.sha256'],cwd=D,capture_output=True,text=True,encoding='utf8',errors='replace');assert q.returncode==0,q.stdout+q.stderr
archive=D/'Ubuntu三件套离线安装包-20261206.tar'
with tarfile.open(archive,'r:') as t:
 members=t.getmembers();names=[m.name for m in members]
 assert all(not n.startswith('/') and '..' not in Path(n).parts for n in names)
 root='Ubuntu三件套离线安装包-20261206/'
 for name in ['一键安装三件套.sh','检查三件套.sh','启动三件套.sh','三件套清单.sha256','三件套离线安装包/installer.py','三件套离线安装包/manifest.json','三件套离线安装包/payloads/dsh-pnpm-metadata-v12.tar.gz','三件套离线安装包/payloads/dsh-pnpm-store-v11.tar.gz','三件套离线安装包/payloads/codex-0.174.0-linux-x64.tgz']:
  assert root+name in names,name
 for name in ['一键安装三件套.sh','三件套离线安装包/installer.py','三件套离线安装包/manifest.json','三件套离线安装包/SHA256SUMS']:
  assert t.extractfile(root+name).read()==(D/name).read_bytes(),name
r={'time':datetime.now().astimezone().isoformat(),'desktop_complete_manifest_verify_exit':p.returncode,'desktop_manifest_output':p.stdout,'real_gitbash_outer_sha256sum_exit':q.returncode,'outer_sha256sum_output':q.stdout,'archive_headers_readable':True,'archive_member_count':len(members),'archive_contains_all_entrypoints_and_offline_payloads':True,'archived_small_files_equal_deployed_files':True,'Linux_runtime_executed':False}
(O/'final-delivery-qa.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(r,ensure_ascii=True,indent=2))
