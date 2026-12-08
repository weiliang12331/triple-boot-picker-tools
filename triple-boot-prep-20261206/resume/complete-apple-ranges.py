from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime
import json,subprocess,hashlib,os,re
P=Path(__file__).parent
MEDIA=Path(r'E:\三系统安装介质-20261206')
products=json.loads((P/'apple-installassistant-products.json').read_text())
# All previous single-stream writers were cancelled and collected before this script.
plans=[];tasks=[];CHUNK=32*1024**2
for product,name,version in [('142-54128','macOS-Tahoe-26.7.3','26.7.3 (25G342)'),('142-50013','macOS-Sequoia-15.8.2','15.8.2 (24H232)')]:
 r=next(x for x in products if x['product']==product);pkg=r['packages'][0]
 dst=MEDIA/name/'InstallAssistant.pkg';prefix=dst.stat().st_size if dst.exists()else 0
 assert prefix<=pkg['Size']
 parts=dst.parent/'verified-range-parts';parts.mkdir(exist_ok=True)
 plan={'product':product,'version':version,'file':dst,'prefixBytes':prefix,'parts':[],'package':pkg}
 for start in range(prefix,pkg['Size'],CHUNK):
  end=min(start+CHUNK,pkg['Size'])-1
  part=parts/f'{start:012d}-{end:012d}.part';hdr=part.with_suffix('.headers')
  task={'url':pkg['URL'],'start':start,'end':end,'total':pkg['Size'],'part':part,'headers':hdr}
  plan['parts'].append(task);tasks.append(task)
 plans.append(plan)
print(json.dumps({'startedAt':datetime.now().astimezone().isoformat(),'ranges':len(tasks),'existingPrefixBytes':sum(x['prefixBytes']for x in plans),'remainingBytes':sum(t['end']-t['start']+1 for t in tasks)}),flush=True)
def fetch(t):
 expected=t['end']-t['start']+1
 if t['part'].exists() and t['part'].stat().st_size==expected and t['headers'].exists():
  header=t['headers'].read_text('utf8');
  if f"Content-Range: bytes {t['start']}-{t['end']}/{t['total']}".lower()in header.lower():return t
 for attempt in range(3):
  ec=subprocess.run(['curl.exe','-fLsS','--connect-timeout','15','--max-time','180','--speed-limit','32768','--speed-time','30','-r',f"{t['start']}-{t['end']}",'-D',str(t['headers']),'-o',str(t['part']),t['url']]).returncode
  if ec==0 and t['part'].stat().st_size==expected:
   header=t['headers'].read_text('utf8')
   if f"Content-Range: bytes {t['start']}-{t['end']}/{t['total']}".lower()in header.lower():return t
 raise RuntimeError('Range failed '+str(t['part']))
completed=0
with ThreadPoolExecutor(max_workers=12)as pool:
 futures=[pool.submit(fetch,t)for t in tasks]
 for fut in as_completed(futures):
  t=fut.result();completed+=t['end']-t['start']+1
  if completed//(256*1024**2)!=(completed-(t['end']-t['start']+1))//(256*1024**2):print(f'Downloaded verified ranges {completed}/{sum(x["end"]-x["start"]+1 for x in tasks)}',flush=True)
results=[]
for plan in plans:
 dst=plan['file'];pkg=plan['package'];assert dst.stat().st_size==plan['prefixBytes']
 with dst.open('ab')as out:
  for t in plan['parts']:
   assert out.tell()==t['start']
   with t['part'].open('rb')as f:
    while b:=f.read(8*1024**2):out.write(b)
  out.flush();os.fsync(out.fileno())
 hs={x:hashlib.new(x)for x in ('sha1','sha256')}
 with dst.open('rb')as f:
  assert f.read(4)==b'xar!';f.seek(0)
  while b:=f.read(16*1024**2):
   for v in hs.values():v.update(b)
 expected=pkg['Digest'];actual=hs['sha1'].hexdigest();ok=dst.stat().st_size==pkg['Size'] and actual.lower()==expected.lower()
 result={'completedAt':datetime.now().astimezone().isoformat(),'version':plan['version'],'product':plan['product'],'path':str(dst),'url':pkg['URL'],'bytes':dst.stat().st_size,'expectedBytes':pkg['Size'],'sha1':actual,'catalogSHA1':expected,'sha256':hs['sha256'].hexdigest(),'ok':ok,'signatureNote':'HTTPS Apple catalog SHA1/length verified; Apple XAR signature must be checked with pkgutil in macOS. Package is not a bootable USB by itself.'}
 results.append(result);print(json.dumps(result,ensure_ascii=False),flush=True)
 (dst.parent/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 if ok:
  # Exact files created under this package's fixed range directory; final complete package was fully verified above.
  safe=(dst.parent/'verified-range-parts').resolve()
  assert safe.parent==dst.parent.resolve() and not safe.is_symlink()
  for t in plan['parts']:
   for f in [t['part'],t['headers']]:
    assert f.resolve().parent==safe and re.fullmatch(r'\d{12}-\d{12}\.(part|headers)',f.name)and not f.is_symlink()
    f.unlink()
  safe.rmdir()
report={'completedAt':datetime.now().astimezone().isoformat(),'files':results,'allVerified':all(x['ok']for x in results)}
for f in [P/'apple-complete-verification.json',MEDIA/'apple-complete-verification.json']:f.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
if not report['allVerified']:raise SystemExit(1)
