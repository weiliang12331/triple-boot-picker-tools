from pathlib import Path
from datetime import datetime
import urllib.request,json,hashlib,sys
O=Path(__file__).resolve().parent
M=O/'metadata';M.mkdir(parents=True,exist_ok=True)
urls={
'codex-latest.json':'https://registry.npmjs.org/@openai/codex/latest',
'magpie-release-v0.1.5824.json':'https://api.github.com/repos/yetone/magpie-releases/releases/tags/v0.1.5824',
}
results=[]
for name,url in urls.items():
 p=M/name
 if p.exists():raise RuntimeError('Existing destination '+str(p))
 req=urllib.request.Request(url,headers={'User-Agent':'Ubuntu-offline-preparation/1.0','Accept':'application/json'})
 try:
  with urllib.request.urlopen(req,timeout=60) as r: b=r.read()
  x=json.loads(b);p.write_bytes(b)
  results.append({'name':name,'url':url,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'ok':True})
  if name.startswith('codex'):print(json.dumps({'name':x.get('name'),'version':x.get('version'),'dist':x.get('dist'),'optionalDependencies':x.get('optionalDependencies')},ensure_ascii=True,indent=2))
  else:print(json.dumps({'tag_name':x.get('tag_name'),'assets':[{k:a.get(k) for k in ['name','size','digest','browser_download_url']} for a in x.get('assets',[])]},ensure_ascii=True,indent=2))
 except Exception as e:results.append({'name':name,'url':url,'ok':False,'error':str(e)})
(O/'metadata-fetch.json').write_text(json.dumps({'time':datetime.now().astimezone().isoformat(),'results':results},ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(results,ensure_ascii=True,indent=2))
sys.exit(0 if all(x['ok'] for x in results) else 1)
