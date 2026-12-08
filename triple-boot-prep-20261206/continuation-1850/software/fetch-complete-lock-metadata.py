from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor,as_completed
import json,re,urllib.request,urllib.parse,gzip,tarfile,hashlib,time
O=Path(__file__).resolve().parent;B=O/'bundle';C=O/'public-registry-cache/pnpm/v12/metadata-full/https%3A+registry.npmjs.org';C.mkdir(parents=True,exist_ok=True)
lock=(B/'project/pnpm-lock.yaml').read_text();section=lock.split('\npackages:\n',1)[1].split('\nsnapshots:\n',1)[0]
pairs=[]
for line in section.splitlines():
 if re.match(r'^  \S',line) and line.rstrip().endswith(':'):
  key=line.strip().rstrip(':').strip("'")
  name,version=key.rsplit('@',1)
  if version.startswith(('file:','link:')):continue
  pairs.append((name,version))
names=sorted(set(n for n,v in pairs));versions={n:[v for nn,v in pairs if nn==n] for n in names}

def one(name):
 p=C/(name+'.jsonl');p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():return {'name':name,'bytes':p.stat().st_size,'reused':True}
 url='https://registry.npmjs.org/'+urllib.parse.quote(name,safe='@')
 last=None
 for attempt in range(3):
  try:
   req=urllib.request.Request(url,headers={'Accept':'application/json','Accept-Encoding':'gzip','User-Agent':'Ubuntu-offline-preparation/1.0'})
   with urllib.request.urlopen(req,timeout=60) as r:
    b=r.read()
    if r.headers.get('Content-Encoding')=='gzip':b=gzip.decompress(b)
    etag=r.headers.get('ETag')
   x=json.loads(b);assert x['name']==name
   assert all(v in x['versions'] for v in versions[name]),'Pinned version missing'
   assert x.get('time'),'Full metadata publication times missing'
   p.write_bytes(json.dumps({'etag':etag}).encode()+b'\n'+b)
   return {'name':name,'bytes':p.stat().st_size,'url':url,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'pinned_versions':versions[name]}
  except Exception as ex:last=ex;time.sleep(0.2*(attempt+1))
 raise RuntimeError(name+': '+str(last))
rows=[]
with ThreadPoolExecutor(max_workers=16) as pool:
 for future in as_completed([pool.submit(one,n) for n in names]):
  rows.append(future.result())
  if len(rows)%50==0:print(f'PUBLIC FULL METADATA {len(rows)}/{len(names)}',flush=True)
archive=B/'payloads/dsh-pnpm-metadata-v12.tar.gz'
# This named generated archive was read and previously failed clean verification;
# replacing only that exact file with a complete public mirror is intentional.
with tarfile.open(archive,'w:gz',compresslevel=4,format=tarfile.PAX_FORMAT) as t:
 for p in sorted(C.rglob('*.jsonl')):t.add(p,arcname='pnpm/v12/metadata-full/https%3A+registry.npmjs.org/'+p.relative_to(C).as_posix(),recursive=False)
r={'time':datetime.now().astimezone().isoformat(),'full_public_packuments':len(rows),'lock_entries':len(pairs),'file':archive.name,'bytes':archive.stat().st_size,'sha256':hashlib.file_digest(archive.open('rb'),'sha256').hexdigest(),'not_shipped':['lockfile-verified.jsonl','credentials','user configuration'],'policies_disabled':False,'source':'https://registry.npmjs.org/','files':sorted(rows,key=lambda x:x['name'])}
(O/'complete-public-metadata.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps({k:v for k,v in r.items() if k!='files'},indent=2),flush=True)
