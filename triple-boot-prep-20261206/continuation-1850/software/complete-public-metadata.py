from pathlib import Path
from datetime import datetime
import os,json,subprocess,tarfile,hashlib
O=Path(__file__).resolve().parent;V=O/'verification';P=V/'fresh-project';home=V/'isolated-home'
node=r'C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe'
env=dict(os.environ);env.update(USERPROFILE=str(home),HOME=str(home),LOCALAPPDATA=str(home/'AppData/Local'),APPDATA=str(home/'AppData/Roaming'),XDG_CACHE_HOME=str(home/'cache'),XDG_STATE_HOME=str(home/'state'),npm_config_cache=str(home/'npm-cache'),npm_config_userconfig=str(P/'.npmrc'),COREPACK_ENABLE_AUTO_PIN='0')
args=[node,str(V/'pnpm-bootstrap/package/bin/pnpm.cjs'),'install','--frozen-lockfile','--ignore-scripts','--package-import-method=copy','--store-dir',str(V/'pnpm-store'),'--reporter','append-only']
log=V/'complete-registry-metadata.log'
with log.open('w',encoding='utf8') as stream:result=subprocess.run(args,cwd=P,env=env,stdout=stream,stderr=subprocess.STDOUT)
print(log.read_text('utf8').encode('ascii','backslashreplace').decode('ascii'),flush=True)
assert result.returncode==0,'Metadata completion failed: '+str(result.returncode)
# Only public registry mirror data; never copy a verified-lock skip record or user state.
source=home/'cache/pnpm/v12';files=[]
for folder in ['metadata','metadata-full','metadata-full-filtered']:
 d=source/folder
 if d.exists():files.extend(p for p in d.rglob('*') if p.is_file())
assert any(p.is_relative_to(source/'metadata-full') for p in files),'Full supply-chain metadata was not saved'
archive=O/'bundle/payloads/dsh-pnpm-metadata-v12.tar.gz';assert not archive.exists()
with tarfile.open(archive,'w:gz',compresslevel=5,format=tarfile.PAX_FORMAT) as t:
 for p in sorted(files):
  assert p.suffix=='.jsonl'
  t.add(p,arcname='pnpm/v12/'+p.relative_to(source).as_posix(),recursive=False)
report={'time':datetime.now().astimezone().isoformat(),'online_completion_exit':result.returncode,'file':archive.name,'bytes':archive.stat().st_size,'sha256':hashlib.file_digest(archive.open('rb'),'sha256').hexdigest(),'metadata_file_count':len(files),'uncompressed_bytes':sum(p.stat().st_size for p in files),'public_registry_only':'https://registry.npmjs.org/','lockfile_unchanged':hashlib.sha256((P/'pnpm-lock.yaml').read_bytes()).hexdigest()==hashlib.sha256((O/'bundle/project/pnpm-lock.yaml').read_bytes()).hexdigest(),'excluded':['lockfile-verified.jsonl','user configuration','authentication','state','logs'],'policies_disabled':False}
(V/'registry-metadata-completion.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(report,indent=2),flush=True)
