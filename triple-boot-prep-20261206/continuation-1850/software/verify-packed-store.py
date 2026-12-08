"""Check the exact new store archive by a fresh real pnpm offline install.
This is Windows execution with Linux target packages, never Linux acceptance.
"""
from pathlib import Path
from datetime import datetime
import json,tarfile,shutil,hashlib,subprocess,os,sqlite3
O=Path(__file__).resolve().parent;B=O/'bundle';V=O/'verification';V.mkdir(exist_ok=True)
S=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件\DSH离线依赖准备')
# Export the published patches previously omitted by the .yaml-only selector.
for d in (S/'offline-clean-project/node_modules/.pnpm').iterdir():
 if d.is_dir() and d.name.startswith(('@deepseek-ai+dsh-base@','@deepseek-ai+dsh-web-app@','@deepseek-ai+node-addon-system@')):
  for name in ['@deepseek-ai/dsh-base','@deepseek-ai/dsh-web-app','@deepseek-ai/node-addon-system']:
   root=d/'node_modules'/name
   if not root.exists():continue
   for p in root.rglob('*'):
    if p.is_file() and p.suffix in ['.yml','.js','.json'] and p.stat().st_size<500000:
     try:rel=p.resolve().relative_to(d.resolve()/'node_modules')
     except ValueError:continue
     q=O/'evidence/dsh-public-source'/rel;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(p.read_bytes())
P=V/'fresh-project';assert not P.exists();P.mkdir()
for name in ['package.json','pnpm-lock.yaml','pnpm-workspace.yaml','.npmrc']:shutil.copyfile(B/'project'/name,P/name)
shutil.copyfile(B/'payloads/deepseek-ai-dsh-0.2.2-rc.5.tgz',P/'deepseek-ai-dsh-0.2.2-rc.5.tgz')
with tarfile.open(B/'payloads/dsh-pnpm-store-v11.tar.gz','r:gz') as t:t.extractall(V,filter='data')
with tarfile.open(B/'payloads/pnpm-11.28.5.tgz','r:gz') as t:t.extractall(V/'pnpm-bootstrap',filter='data')
conn=sqlite3.connect('file:'+str(V/'pnpm-store/v11/index.db').replace('\\','/')+'?mode=ro&immutable=1',uri=True)
assert conn.execute('pragma integrity_check').fetchone()[0]=='ok';rows=conn.execute('select count(*) from package_index').fetchone()[0];conn.close()
node=r'C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe'
args=[node,str(V/'pnpm-bootstrap/package/bin/pnpm.cjs'),'install','--offline','--frozen-lockfile','--ignore-scripts','--package-import-method=copy','--store-dir',str(V/'pnpm-store'),'--reporter','append-only']
env=dict(os.environ);home=V/'isolated-home';home.mkdir()
env.update(USERPROFILE=str(home),HOME=str(home),LOCALAPPDATA=str(home/'AppData/Local'),APPDATA=str(home/'AppData/Roaming'),XDG_CACHE_HOME=str(home/'cache'),XDG_STATE_HOME=str(home/'state'),npm_config_cache=str(home/'npm-cache'),npm_config_userconfig=str(P/'.npmrc'),COREPACK_ENABLE_AUTO_PIN='0')
log=V/'packed-store-offline-reconstruction.log'
with log.open('w',encoding='utf8') as stream:proc=subprocess.run(args,cwd=P,env=env,stdout=stream,stderr=subprocess.STDOUT)
text=log.read_text('utf8');print(text.encode('ascii','backslashreplace').decode('ascii'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
result={'time':datetime.now().astimezone().isoformat(),'started_without_node_modules':True,'store_source':'exact shipped dsh-pnpm-store-v11.tar.gz extracted into a new directory','package_manager_source':'exact shipped pnpm-11.28.5.tgz','sqlite_integrity_check':'ok','sqlite_package_index_rows':rows,'exit_code':proc.returncode,'lock_unchanged':sha(P/'pnpm-lock.yaml')==sha(B/'project/pnpm-lock.yaml'),'scripts_executed':False,'command':args,'network_fetch_disabled_by_offline':True,'host_execution':'Windows x64','package_target':'Linux x64 glibc','linux_runtime_executed':False,'success_means':'portable published dependency/store reconstruction only, not Ubuntu runtime or GUI acceptance'}
(V/'packed-store-offline-reconstruction.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(result,ensure_ascii=True,indent=2));raise SystemExit(proc.returncode)
