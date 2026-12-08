from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json,subprocess,hashlib,tarfile,base64
P=Path(__file__).parent
MEDIA=Path(r'E:\三系统安装介质-20261206')
SOFT=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件')
products=json.loads((P/'apple-installassistant-products.json').read_text())
jobs=[]
for product,name,version in [('142-54128','macOS-Tahoe-26.7.3','26.7.3 (25G342)'),('142-50013','macOS-Sequoia-15.8.2','15.8.2 (24H232)')]:
 r=next(x for x in products if x['product']==product);p=r['packages'][0]
 jobs.append({'kind':'Apple InstallAssistant (full package; must be expanded/used in macOS)','path':str(MEDIA/name/'InstallAssistant.pkg'),'url':p['URL'],'expectedBytes':p['Size'],'expectedSHA1':p['Digest'],'version':version,'catalogProduct':product})
meta=json.loads((P/'dsh-npm.json').read_text())
jobs.append({'kind':'DSH official npm CLI/Web package (dependencies separately required)','path':str(SOFT/f"deepseek-ai-dsh-{meta['version']}.tgz"),'url':meta['dist']['tarball'],'npmIntegrity':meta['dist']['integrity']})
for repo,name in [('WhiteSur-gtk-theme','WhiteSur-gtk-theme-master.tar.gz'),('WhiteSur-icon-theme','WhiteSur-icon-theme-master.tar.gz'),('WhiteSur-cursors','WhiteSur-cursors-master.tar.gz')]:
 jobs.append({'kind':'Upstream WhiteSur source archive; no scripts executed','path':str(SOFT/'macOS风格主题'/name),'url':f'https://codeload.github.com/vinceliuice/{repo}/tar.gz/refs/heads/master'})
def run(j):
 dst=Path(j['path']);dst.parent.mkdir(parents=True,exist_ok=True)
 if dst.exists():raise RuntimeError('Refusing existing '+str(dst))
 print('DOWNLOADING '+j.get('version',dst.name),flush=True)
 ec=subprocess.run(['curl.exe','-fLsS','--retry','2','--connect-timeout','20','--max-time','3600','-o',str(dst),j['url']]).returncode
 if ec:return {**j,'ok':False,'exit':ec}
 hs={x:hashlib.new(x) for x in ('sha256','sha1','sha512')}
 with dst.open('rb') as f:
  while b:=f.read(8*1024**2):
   for v in hs.values():v.update(b)
 checks=[]
 if 'expectedBytes'in j:checks.append(dst.stat().st_size==j['expectedBytes'])
 if 'expectedSHA1'in j:checks.append(hs['sha1'].hexdigest().lower()==j['expectedSHA1'].lower())
 if 'npmIntegrity'in j:checks.append('sha512-'+base64.b64encode(hs['sha512'].digest()).decode()==j['npmIntegrity'])
 if dst.suffix=='.pkg':
  with dst.open('rb')as f:checks.append(f.read(4)==b'xar!')
 if dst.name.endswith(('.tar.gz','.tgz')):
  with tarfile.open(dst,'r:gz')as t:
   names=t.getnames();checks.append(all(not n.startswith(('/', '\\')) and '..' not in Path(n).parts for n in names))
 return {**j,'ok':all(checks),'bytes':dst.stat().st_size,'sha256':hs['sha256'].hexdigest(),'sha1':hs['sha1'].hexdigest(),'note':'Downloaded only; no software installed. Apple package signing must be checked with pkgutil on macOS.'}
with ThreadPoolExecutor(max_workers=4)as ex:
 results=[]
 for r in ex.map(run,jobs):
  results.append(r);print(json.dumps(r,ensure_ascii=False),flush=True)
report={'completedAt':datetime.now().astimezone().isoformat(),'files':results}
(MEDIA/'downloads-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
(P/'additional-downloads-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
if not all(x['ok'] for x in results):raise SystemExit(1)
