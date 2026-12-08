from pathlib import Path
from datetime import datetime
import json,tarfile,shutil,subprocess,os,hashlib
O=Path(__file__).resolve().parent;B=O/'bundle';V=O/'verification-final-fullmeta';assert not V.exists();V.mkdir()
P=V/'fresh-project';P.mkdir();home=V/'isolated-home';home.mkdir()
for name in ['package.json','pnpm-lock.yaml','pnpm-workspace.yaml','.npmrc']:shutil.copyfile(B/'project'/name,P/name)
shutil.copyfile(B/'payloads/deepseek-ai-dsh-0.2.2-rc.5.tgz',P/'deepseek-ai-dsh-0.2.2-rc.5.tgz')
for name,dest in [('dsh-pnpm-store-v11.tar.gz',V),('dsh-pnpm-metadata-v12.tar.gz',home/'cache'),('pnpm-11.28.5.tgz',V/'pnpm-bootstrap')]:
 with tarfile.open(B/'payloads'/name,'r:gz') as t:t.extractall(dest,filter='data')
assert not (home/'cache/pnpm/lockfile-verified.jsonl').exists(),'Do not ship the lock verification skip cache'
node=r'C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe'
args=[node,str(V/'pnpm-bootstrap/package/bin/pnpm.cjs'),'install','--offline','--frozen-lockfile','--ignore-scripts','--package-import-method=copy','--store-dir',str(V/'pnpm-store'),'--reporter','append-only']
env=dict(os.environ);env.update(USERPROFILE=str(home),HOME=str(home),LOCALAPPDATA=str(home/'AppData/Local'),APPDATA=str(home/'AppData/Roaming'),XDG_CACHE_HOME=str(home/'cache'),XDG_STATE_HOME=str(home/'state'),npm_config_cache=str(home/'npm-cache'),npm_config_userconfig=str(P/'.npmrc'),COREPACK_ENABLE_AUTO_PIN='0')
log=V/'final-offline-reconstruction.log'
with log.open('w',encoding='utf8') as stream:proc=subprocess.run(args,cwd=P,env=env,stdout=stream,stderr=subprocess.STDOUT)
text=log.read_text('utf8');print(text.encode('ascii','backslashreplace').decode('ascii'),flush=True)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
r={'time':datetime.now().astimezone().isoformat(),'exit_code':proc.returncode,'started_without_node_modules':True,'started_without_prior_lockfile_verification_cache':True,'new_isolated_home_and_cache':True,'store_archive':sha(B/'payloads/dsh-pnpm-store-v11.tar.gz'),'metadata_archive':sha(B/'payloads/dsh-pnpm-metadata-v12.tar.gz'),'pnpm_tarball':sha(B/'payloads/pnpm-11.28.5.tgz'),'lock_unchanged':sha(P/'pnpm-lock.yaml')==sha(B/'project/pnpm-lock.yaml'),'scripts_executed':False,'network_fetch_disabled_by_offline':True,'supply_chain_policies_not_disabled':True,'supply_chain_passed':('Lockfile passes supply-chain policies' in text),'all_599_reused_zero_downloads':'reused 599, downloaded 0, added 599' in text,'host_execution':'Windows x64','package_target':'Linux x64 glibc','linux_runtime_executed':False,'scope':'Exact portable cache+metadata archive reconstruction; Linux execution, GUI, kernel sandbox and service login still require Ubuntu','command':args}
(V/'final-offline-reconstruction.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(r,ensure_ascii=True,indent=2),flush=True)
raise SystemExit(0 if proc.returncode==0 and r['supply_chain_passed'] and r['all_599_reused_zero_downloads'] and r['lock_unchanged'] else 1)
