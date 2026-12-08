"""Fresh project offline reconstruction. Never executes dependency lifecycle scripts.
Writes only under the authorized portable prep folder; no global installation.
"""
from pathlib import Path
import shutil,subprocess,os,json,datetime,hashlib
O=Path(__file__).resolve().parent
D=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件\DSH离线依赖准备')
F=D/'offline-clean-project';F.mkdir(exist_ok=False)
for name in ['package.json','pnpm-lock.yaml','pnpm-workspace.yaml','.npmrc','deepseek-ai-dsh-0.2.2-rc.5.tgz']:
    shutil.copyfile(D/name,F/name)
assert not (F/'node_modules').exists()
node=r'C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe'
pnpm=r'C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\pnpm\bin\pnpm.mjs'
env=dict(os.environ)
env.update(USERPROFILE=str(D/'private-home'),LOCALAPPDATA=str(D/'private-home/AppData/Local'),APPDATA=str(D/'private-home/AppData/Roaming'),XDG_CACHE_HOME=str(D/'cache'),XDG_STATE_HOME=str(D/'state'),npm_config_cache=str(D/'cache/npm'),COREPACK_ENABLE_AUTO_PIN='0')
args=[node,pnpm,'install','--offline','--ignore-scripts','--frozen-lockfile','--store-dir',str(D/'pnpm-store'),'--reporter','append-only']
log=D/'offline-clean-install-verification.txt'
with log.open('wb') as f:
    proc=subprocess.run(args,cwd=F,env=env,stdout=f,stderr=subprocess.STDOUT,check=False)
text=log.read_text('utf8',errors='replace')
result={'time':datetime.datetime.now().astimezone().isoformat(),'project':str(F),'began_without_node_modules':True,'copied_local_tarball_relative_path_preserved':True,'command':args,'exit_code':proc.returncode,'log':str(log),'host_process_platform':'win32','configured_supported_architectures':{'os':['linux'],'cpu':['x64'],'libc':['glibc']},'scripts_executed':False,'network_fetch_disallowed_by_offline':True,'linux_runtime_executed':False,'portability_limit':'Fresh dependency reconstruction on Windows with Linux target optional packages, not Ubuntu native execution acceptance','lock_sha256_before':hashlib.sha256((D/'pnpm-lock.yaml').read_bytes()).hexdigest(),'lock_sha256_after':hashlib.sha256((F/'pnpm-lock.yaml').read_bytes()).hexdigest()}
(D/'offline-clean-install-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
(O/'offline-clean-install-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
print(text.encode('ascii','backslashreplace').decode('ascii'))
print(json.dumps(result,ensure_ascii=True,indent=2))
raise SystemExit(proc.returncode)
