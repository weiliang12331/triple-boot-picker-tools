from pathlib import Path
from datetime import datetime
import json,tarfile,io,struct,re,hashlib,urllib.request,shutil,sqlite3
O=Path(__file__).resolve().parent;P=O/'bundle/payloads';E=O/'evidence';M=O/'metadata'
S=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件\DSH离线依赖准备')

def elf(b):
 assert b[:6]==b'\x7fELF\x02\x01'
 phoff=struct.unpack_from('<Q',b,32)[0];entsize,count=struct.unpack_from('<HH',b,54);segs=[]
 for i in range(count):
  v=struct.unpack_from('<IIQQQQQQ',b,phoff+i*entsize);segs.append(dict(type=v[0],offset=v[2],vaddr=v[3],filesz=v[5]))
 info={'elf_class':64,'machine':struct.unpack_from('<H',b,18)[0],'interpreter':None,'DT_NEEDED':[]}
 for s in segs:
  if s['type']==3:info['interpreter']=b[s['offset']:s['offset']+s['filesz']].rstrip(b'\0').decode()
 dyn=next((s for s in segs if s['type']==2),None)
 if dyn:
  tags=[]
  for off in range(dyn['offset'],dyn['offset']+dyn['filesz'],16):
   tag,value=struct.unpack_from('<QQ',b,off)
   if tag==0:break
   tags.append((tag,value))
  st=next((v for t,v in tags if t==5),None);sz=next((v for t,v in tags if t==10),None)
  if st is not None and sz is not None:
   load=next(s for s in segs if s['type']==1 and s['vaddr']<=st<s['vaddr']+s['filesz']);p=load['offset']+st-load['vaddr'];strings=b[p:p+sz]
   info['DT_NEEDED']=[strings[v:].split(b'\0',1)[0].decode() for t,v in tags if t==1]
 info['glibc_symbol_versions']=sorted(set(x.decode() for x in re.findall(rb'GLIBC_[0-9]+\.[0-9]+(?:\.[0-9]+)?',b)))
 info['node_registration_symbols']=sorted(set(x.decode() for x in re.findall(rb'(?:napi_register_module_v[0-9]+|node_register_module_v[0-9]+)',b)))
 return info
report={'time':datetime.now().astimezone().isoformat(),'linux_execution':False,'elf':[]}
report['elf'].append({'file':'magpie-linux-amd64',**elf((P/'magpie-linux-amd64').read_bytes())})
for name in ['node-v26.14.0-linux-x64.tar.xz','codex-0.174.0-linux-x64.tgz']:
 with tarfile.open(P/name,'r:*') as t:
  for member in t:
   if not member.isfile():continue
   f=t.extractfile(member)
   if name.startswith('node') and not member.name.endswith('/bin/node'):continue
   head=f.read(64)
   if head[:4]!=b'\x7fELF':continue
   b=head+f.read();report['elf'].append({'archive':name,'member':member.name,'mode':oct(member.mode),'bytes':member.size,**elf(b)})
# Inspect exact deb control and payload identity from the prepared OpenAI package.
with (P/'chatgpt_amd64.deb').open('rb') as f:
 assert f.read(8)==b'!<arch>\n'
 while header:=f.read(60):
  name=header[:16].decode().strip().rstrip('/');sz=int(header[48:58]);b=f.read(sz)
  if sz%2:f.read(1)
  if name.startswith('control.tar'):
   with tarfile.open(fileobj=io.BytesIO(b),mode='r:*') as t:
    for mm in t:
     if mm.isfile():
      q=E/'chatgpt-control'/mm.name.lstrip('./');q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(t.extractfile(mm).read())
  if name.startswith('data.tar'):
   names=[];identity={}
   with tarfile.open(fileobj=io.BytesIO(b),mode='r:*') as t:
    for mm in t:
     names.append({'path':mm.name,'bytes':mm.size,'mode':oct(mm.mode),'type':mm.type.decode(errors='replace')})
     if mm.isfile() and (mm.name.endswith('.desktop') or mm.name.endswith('/resources/app/package.json')):
      identity[mm.name]=t.extractfile(mm).read().decode('utf8','replace')
     if mm.isfile() and mm.name.endswith('/resources/app.asar'):
      stream=t.extractfile(mm);head=stream.read(16);headerlen=struct.unpack_from('<I',head,4)[0];jsonlen=struct.unpack_from('<I',head,12)[0]
      if 0<jsonlen<20000000:
       obj=json.loads(stream.read(jsonlen));entry=obj.get('files',{}).get('package.json')
       if entry and 'offset'in entry:
        offset=8+headerlen+int(entry['offset']);stream.seek(offset);identity[mm.name+'!/package.json']=json.loads(stream.read(entry['size']))
   report['chatgpt_payload_identity']=identity
   (E/'chatgpt-payload-contents.json').write_text(json.dumps(names,ensure_ascii=False,indent=2),encoding='utf8')
# Match vendor asset digest using public release metadata.
html=(M/'magpie-v0.1.5824-assets.html').read_text('utf8')
expected=re.search(r'aria-label="Copy to clipboard digest for magpie-linux-amd64"[^>]*value="sha256:([a-f0-9]{64})"',html).group(1)
actual=hashlib.sha256((P/'magpie-linux-amd64').read_bytes()).hexdigest();assert actual==expected
report['magpie_vendor_digest']={'source':'https://github.com/yetone/magpie-releases/releases/expanded_assets/v0.1.5824','sha256':expected,'match':True}
for name in ['SHA256SUMS','SHA256SUMS.sig']:
 try:
  target=M/('magpie-v0.1.5824-'+name)
  if not target.exists():
   with urllib.request.urlopen('https://github.com/yetone/magpie-releases/releases/download/v0.1.5824/'+name,timeout=60) as r:target.write_bytes(r.read())
  report['magpie_'+name]={'saved':True,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()}
 except Exception as ex:report['magpie_'+name]={'saved':False,'error':str(ex)}
# Read installed public npm package sources only; copy selected evidence.
project=S/'offline-clean-project/node_modules/.pnpm'
selected=['@deepseek-ai+dsh-base@','@deepseek-ai+dsh-web-app@','@deepseek-ai+dsh-cmdline@','@deepseek-ai+dsh-home-paths@','@deepseek-ai+dsh-terminal@','node-pty@','node-addon-system@','node-addon-require-builtin@']
for d in project.iterdir():
 if not d.is_dir() or not any(d.name.startswith(x) for x in selected):continue
 for p in (d/'node_modules').rglob('*'):
  if not p.is_file():continue
  # No dependency traversal: only physical paths contained in this package, not junctions to other packages.
  try:rel=p.resolve().relative_to(d.resolve()/'node_modules')
  except ValueError:continue
  if p.suffix in ['.js','.json','.yaml'] and p.stat().st_size<500000:
   q=E/'dsh-public-source'/rel;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(p.read_bytes())
  if p.name.endswith('.node') and ('linux-x64'in str(p) or 'linux-x86_64'in str(p)):
   b=p.read_bytes()
   if b[:4]==b'\x7fELF':report['elf'].append({'installed_package':rel.as_posix(),'bytes':len(b),**elf(b)})
(O/'binary-inspection.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'elf_count':len(report['elf']),'magpie_vendor_digest':report['magpie_vendor_digest'],'chatgpt_payload_identity':report.get('chatgpt_payload_identity')},ensure_ascii=True,indent=2),flush=True)
# Preserve complete pnpm SQLite+content store including local tarball subindex; no node_modules or private-home.
archive=P/'dsh-pnpm-store-v11.tar.gz'
assert not archive.exists(),'Do not overwrite prior archive without review'
store=S/'pnpm-store'
wal=store/'v11/index.db-wal'
assert not wal.exists() or wal.stat().st_size==0,'Store has uncheckpointed SQLite changes; do not ignore a nonempty WAL'
# A read-only SQLite connection can leave empty WAL/SHM sidecars. Snapshot the
# immutable, checkpointed DB and exclude only its transient sidecars.
source=sqlite3.connect('file:'+str(store/'v11/index.db').replace('\\','/')+'?mode=ro&immutable=1',uri=True)
assert source.execute('pragma integrity_check').fetchone()[0]=='ok'
snapshot=O/'store-snapshot.db';assert not snapshot.exists()
backup=sqlite3.connect(snapshot);source.backup(backup);backup.close();source.close()
files=sorted(p for p in store.rglob('*') if p.is_file() and p.relative_to(store).as_posix() not in ['v11/index.db-wal','v11/index.db-shm'])
count=0;total=0
with tarfile.open(archive,'w:gz',compresslevel=3,format=tarfile.PAX_FORMAT) as t:
 for p in files:
  rel=p.relative_to(store).as_posix();src=snapshot if rel=='v11/index.db' else p
  t.add(src,arcname='pnpm-store/'+rel,recursive=False);count+=1;total+=src.stat().st_size
pack={'time':datetime.now().astimezone().isoformat(),'file':'payloads/'+archive.name,'source':'existing pnpm fetch Linux x64 glibc store, verified offline fresh reconstruction','file_count':count,'uncompressed_bytes':total,'bytes':archive.stat().st_size,'sha256':hashlib.file_digest(archive.open('rb'),'sha256').hexdigest(),'includes_sqlite_index_and_local_tarball_subindex':True,'excluded':['node_modules','private-home','cache','state']}
(O/'store-archive.json').write_text(json.dumps(pack,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(pack,indent=2),flush=True)
