"""Build software payloads from fixed official sources and existing public artifacts.
No credentials, installed user settings or Windows executables are copied.
"""
from pathlib import Path
from datetime import datetime
import urllib.request,json,hashlib,base64,tarfile,shutil,sys,re,sqlite3
O=Path(__file__).resolve().parent; M=O/'metadata';P=O/'bundle'/'payloads';E=O/'evidence'
for d in [M,P,E]:d.mkdir(parents=True,exist_ok=True)
D=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件'); S=D/'DSH离线依赖准备'

def fetch(url,p):
 if p.exists():return p.read_bytes()
 req=urllib.request.Request(url,headers={'User-Agent':'Ubuntu-offline-preparation/1.0'})
 with urllib.request.urlopen(req,timeout=180) as r:b=r.read()
 p.write_bytes(b);return b

def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def sri(b,s):
 alg,expected=s.split('-',1)
 assert base64.b64encode(hashlib.new(alg,b).digest()).decode()==expected,'registry integrity mismatch'

report={'time':datetime.now().astimezone().isoformat(),'no_lifecycle_scripts':True,'no_private_configuration_copied':True,'packages':[]}
meta=json.loads((M/'codex-latest.json').read_bytes())
version=meta['version'];assert re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',version)
platform_spec=meta['optionalDependencies']['@openai/codex-linux-x64'];assert platform_spec.startswith('npm:@openai/codex@')
pversion=platform_spec.split('@')[-1]
purl='https://registry.npmjs.org/@openai/codex/'+pversion
pm=json.loads(fetch(purl,M/f'codex-{pversion}.json'))
for x,n in [(meta,f'codex-{version}.tgz'),(pm,f'codex-{pversion}.tgz')]:
 url=x['dist']['tarball'];assert url.startswith('https://registry.npmjs.org/@openai/codex/-/')
 b=fetch(url,P/n);sri(b,x['dist']['integrity'])
 with tarfile.open(P/n,'r:gz') as t:
  members=t.getmembers();assert all(not x.name.startswith('/') and '..' not in Path(x.name).parts for x in members)
  names=[{'path':x.name,'bytes':x.size,'mode':oct(x.mode)} for x in members]
  if x is pm:pass
  for member in members:
   if member.isfile() and member.name in ['package/package.json','package/bin/codex.js','package/README.md']:
    q=E/n.removesuffix('.tgz')/member.name.removeprefix('package/');q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(t.extractfile(member).read())
 (E/(n+'.contents.json')).write_text(json.dumps(names,indent=2),encoding='utf8')
 report['packages'].append({'file':'payloads/'+n,'source':url,'name':x['name'],'version':x['version'],'bytes':len(b),'sha256':sha(P/n),'registry_integrity':x['dist']['integrity'],'registry_integrity_match':True})
 print('VERIFIED '+n,flush=True)

# Reuse tarballs and Linux ELF already downloaded in the first session.
for name in ['deepseek-ai-dsh-0.2.2-rc.5.tgz','pnpm-11.28.5.tgz']:
 src=S/name
 target=P/name
 if not target.exists():shutil.copyfile(src,target)
 metadata=O.parents[1]/('resume/dsh-npm.json' if name.startswith('deepseek') else 'software-dsh-only/pnpm-registry-metadata.json')
 x=json.loads(metadata.read_text('utf-8-sig'));sri(target.read_bytes(),x['dist']['integrity'])
 shutil.copyfile(metadata,M/('dsh-0.2.2-rc.5.json' if name.startswith('deepseek') else 'pnpm-11.28.5.json'))
 report['packages'].append({'file':'payloads/'+name,'source':x['dist']['tarball'],'name':x['name'],'version':x['version'],'bytes':target.stat().st_size,'sha256':sha(target),'registry_integrity':x['dist']['integrity'],'registry_integrity_match':True})
for name in ['magpie-linux-amd64','node-v26.14.0-linux-x64.tar.xz','node-v26.14.0-SHASUMS256.txt','chatgpt_amd64.deb']:
 if not (P/name).exists():shutil.copyfile(D/name,P/name)
 report['packages'].append({'file':'payloads/'+name,'bytes':(P/name).stat().st_size,'sha256':sha(P/name),'reused_existing_download':True})
assert sha(P/'node-v26.14.0-linux-x64.tar.xz')==next(line.split()[0] for line in (P/'node-v26.14.0-SHASUMS256.txt').read_text().splitlines() if line.split()[-1]=='node-v26.14.0-linux-x64.tar.xz')
# Official GitHub HTML exposes release asset SHA256 digests even when shared API rate limit is exhausted.
try:
 html=fetch('https://github.com/yetone/magpie-releases/releases/expanded_assets/v0.1.5824',M/'magpie-v0.1.5824-assets.html').decode()
 (E/'magpie-asset-digest-snippets.txt').write_text('\n'.join(line for line in html.splitlines() if any(k in line for k in ['magpie-linux-amd64','sha256:','digest'])),encoding='utf8')
 report['magpie_release_html']={'ok':True,'sha256':sha(M/'magpie-v0.1.5824-assets.html')}
except Exception as ex:report['magpie_release_html']={'ok':False,'error':str(ex)}
# Read only executable build strings, not settings, for identity of the host's running Magpie.
b=Path(r'D:\magpie\magpie.exe').read_bytes()
report['host_magpie_public_build_strings']=sorted(set(x.decode('utf8','replace') for x in re.findall(rb'(?:path|mod|dep)\tgithub\.com/(?:yetone|wailsapp)/[^\x00\r\n]{1,180}',b)))
# Export the exact intended ISO's public package manifest (read only, never write to media).
manifest=Path('G:/casper/minimal.standard.manifest.full')
if manifest.exists():shutil.copyfile(manifest,E/manifest.name)
for name in ['offline-clean-install-verification.json','offline-clean-install-verification.txt','pnpm-lock.yaml','pnpm-workspace.yaml','package.json','.npmrc']:
 target=(O/'bundle'/'project'/name) if name in ['pnpm-lock.yaml','pnpm-workspace.yaml','package.json','.npmrc'] else E/name
 target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(S/name,target)
# Inspect store database; never edit the original offline cache.
conn=sqlite3.connect('file:'+str(S/'pnpm-store/v11/index.db').replace('\\','/')+'?mode=ro',uri=True)
report['pnpm_store_tables']=conn.execute("select name,sql from sqlite_master where type='table'").fetchall();conn.close()
(O/'payload-preparation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(report,ensure_ascii=True,indent=2),flush=True)
