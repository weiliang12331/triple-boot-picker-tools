from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import subprocess,lzma,json,re,hashlib,functools,shutil
P=Path(__file__).parent
DEST=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件\Ubuntu离线驱动与主题依赖')
DEST.mkdir(parents=True,exist_ok=True)
BASE='https://archive.ubuntu.com/ubuntu/'
for suite in ['resolute','resolute-updates']:
 for component in ['main','universe']:
  # universe is needed for sassc/user-themes; compressed index is download-only metadata.
  f=P/f'{suite}-{component}-Packages.xz'
  if not f.exists():
   ec=subprocess.run(['curl.exe','-fLsS','--retry','1','--connect-timeout','15','--max-time','300','-o',str(f),BASE+f'dists/{suite}/{component}/binary-amd64/Packages.xz']).returncode
   if ec:raise RuntimeError('Cannot obtain package index '+str(f))
print('Repository indexes ready.',flush=True)
def parse(text):
 out=[]
 for b in text.split('\n\n'):
  d={};key=None
  for line in b.splitlines():
   if line.startswith(' ') and key:d[key]+='\n'+line
   elif ': ' in line:key,val=line.split(': ',1);d[key]=val
  if d.get('Package'):out.append(d)
 return out
rows=[]
for f in P.glob('resolute*-Packages.xz'):
 for row in parse(lzma.decompress(f.read_bytes()).decode()):row['index']=f.name;rows.append(row)
manifest={}
for line in Path(r'G:\casper\minimal.standard.live.manifest.full').read_text().splitlines():
 parts=line.split()
 if len(parts)==2:manifest[parts[0].split(':')[0]]=parts[1]
def vcmp(a,b):
 def split(v):
  ep,sep,rest=v.partition(':');e=int(ep)if sep else 0;s=rest if sep else v
  u,sep,r=s.rpartition('-');return e,(u if sep else s),(r if sep else '0')
 def part(a,b):
  while a or b:
   while (a and not a[0].isdigit())or(b and not b[0].isdigit()):
    def order(s):
     if not s:return 0
     c=s[0]
     return -1 if c=='~' else (0 if c.isdigit() else (ord(c) if c.isalpha()else ord(c)+256))
    oa,ob=order(a),order(b)
    if oa!=ob:return 1 if oa>ob else -1
    a=a[1:]if a else a;b=b[1:]if b else b
   da=re.match(r'\d*',a)[0];db=re.match(r'\d*',b)[0];a=a[len(da):];b=b[len(db):];da=da.lstrip('0');db=db.lstrip('0')
   if len(da)!=len(db):return 1 if len(da)>len(db)else -1
   if da!=db:return 1 if da>db else -1
  return 0
 ea,ua,ra=split(a);eb,ub,rb=split(b)
 return (1 if ea>eb else -1)if ea!=eb else part(ua,ub)or part(ra,rb)
def satisfies(v,op,w):
 if not op:return True
 c=vcmp(v,w)
 return {'=':c==0,'>=':c>=0,'<=':c<=0,'>>':c>0,'<<':c<0}[op]
def dep(s):
 m=re.match(r'([a-z0-9+.-]+)(?::[a-z0-9-]+)?(?:\s*\((>=|<=|=|>>|<<)\s*([^\)]+)\))?',s.strip())
 if not m:raise RuntimeError('Cannot parse dependency '+s)
 return m[1],m[2],m[3]
byname={}
for r in rows:
 if r.get('Architecture')in('amd64','all'):byname.setdefault(r['Package'],[]).append(r)
for rs in byname.values():rs.sort(key=functools.cmp_to_key(lambda a,b:vcmp(b['Version'],a['Version'])))
selected={};provided={};done=[];unresolved=[]
def register(r):
 name=r['Package']
 if name in selected:
  if selected[name]['Version']!=r['Version']:raise RuntimeError('Version conflict '+name)
  return
 selected[name]=r;provided[name]=r['Version']
 for p in r.get('Provides','').split(','):
  if p.strip():n,op,v=dep(p);provided[n]=v or r['Version']
def choose(name,op=None,v=None):
 if name in selected:
  if not satisfies(selected[name]['Version'],op,v):raise RuntimeError('Selected version mismatch '+name)
  return
 candidates=[r for r in byname.get(name,[])if satisfies(r['Version'],op,v)]
 if not candidates:raise RuntimeError('No repository candidate '+str((name,op,v)))
 register(candidates[0])
# Select provider first: prebuilt open modules, matched kernel, no DKMS compiler dependency.
roots=['linux-modules-nvidia-595-open-generic-hwe-26.04','linux-generic-hwe-26.04','nvidia-driver-595-open','sassc','libglib2.0-dev-bin','libxml2-utils','gnome-shell-extensions']
for name in roots:choose(name)
while todo:=[r for n,r in selected.items()if n not in done]:
 for r in todo:
  done.append(r['Package'])
  for group in (r.get('Pre-Depends','')+','+r.get('Depends','')).split(','):
   if not group.strip():continue
   alts=[dep(x)for x in group.split('|')]
   found=False
   for n,op,v in alts:
    if n in provided and satisfies(provided[n],op,v):found=True;break
    if n in manifest and satisfies(manifest[n],op,v):found=True;break
   if found:continue
   # Resolve t64/virtual installed providers from repository metadata matching installed versions.
   for n,op,v in alts:
    for candidate in rows:
     if candidate['Package'] not in manifest or candidate['Version']!=manifest[candidate['Package']]:continue
     for p in candidate.get('Provides','').split(','):
      if p.strip():pn,po,pv=dep(p)
      else:continue
      if pn==n and satisfies(pv or manifest[candidate['Package']],op,v):found=True;break
     if found:break
    if found:break
   if found:continue
   errors=[]
   for n,op,v in alts:
    try:choose(n,op,v);found=True;break
    except RuntimeError as e:errors.append(str(e))
   if not found:unresolved.append({'parent':r['Package'],'dependency':group,'errors':errors})
# A later dependency can introduce a provider for an earlier virtual group.
unresolved=[r for r in unresolved if not any((n in provided and satisfies(provided[n],op,v))or(n in manifest and satisfies(manifest[n],op,v))for n,op,v in [dep(x)for x in r['dependency'].split('|')])]
# Exclude recommendations and 32-bit libraries deliberately. Record exact set and audit status.
plan={'createdAt':datetime.now().astimezone().isoformat(),'roots':roots,'packages':list(selected.values()),'unresolved':unresolved,'referenceManifest':'G:/casper/minimal.standard.live.manifest.full','note':'Static dependency planning against ISO manifest, not execution of apt. Before installation use apt -s --no-download, verify no removals and exact booted kernel/module match. No automatic restart.'}
(P/'ubuntu-offline-package-plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf8')
(DEST/'package-plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'packages':len(selected),'bytes':sum(int(r['Size'])for r in selected.values()),'unresolved':unresolved,'moduleProvider':{k:v for k,v in provided.items()if 'dkms' in k}},indent=2),flush=True)
if unresolved:raise RuntimeError('Unresolved dependency groups: review saved plan before download')
def download(r):
 dst=DEST/Path(r['Filename']).name
 if dst.exists():
  with dst.open('rb')as f:existing=hashlib.file_digest(f,'sha256').hexdigest()
  if existing!=r['SHA256'] or dst.stat().st_size!=int(r['Size']):raise RuntimeError('Existing package mismatch; preserving '+str(dst))
  return {'package':r['Package'],'version':r['Version'],'path':str(dst),'url':BASE+r['Filename'],'bytes':dst.stat().st_size,'sha256':existing,'officialSHA256':r['SHA256'],'ok':True,'reusedVerifiedFile':True}
 ec=subprocess.run(['curl.exe','-fLsS','--retry','2','--connect-timeout','20','--max-time','900','-o',str(dst),BASE+r['Filename']]).returncode
 if ec:return {'package':r['Package'],'ok':False,'exit':ec}
 with dst.open('rb')as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
 return {'package':r['Package'],'version':r['Version'],'path':str(dst),'url':BASE+r['Filename'],'bytes':dst.stat().st_size,'sha256':sha,'officialSHA256':r['SHA256'],'ok':sha==r['SHA256'] and dst.stat().st_size==int(r['Size'])}
with ThreadPoolExecutor(max_workers=6)as ex:
 results=[]
 for result in ex.map(download,selected.values()):results.append(result);print(json.dumps(result,ensure_ascii=False),flush=True)
report={'completedAt':datetime.now().astimezone().isoformat(),'files':results,'unresolved':unresolved,'allHashesMatch':all(r['ok']for r in results),'aptExecuted':False}
for f in [P/'ubuntu-offline-download-verification.json',DEST/'download-verification.json']:f.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
if not report['allHashesMatch']:raise SystemExit(1)
