from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import concurrent.futures, json, re, hashlib
ROOT=Path(__file__).resolve().parent
EVID=ROOT/'official-followup'
EVID.mkdir(parents=True,exist_ok=True)
ITEMS={
'mirror-releases.html':'https://github.com/luyuanbo79/firpe/releases',
'winx-site.html':'https://www.winx.run/',
'winpebuilder-readme.md':'https://raw.githubusercontent.com/FirPE-Team/WinPEBuilder/main/README.md',
'org-client.html':'https://github.com/FirPE-Team/FirPE-Client',
'author-client.html':'https://github.com/FirTech/FirPE-Client',
'author-repositories-page2.html':'https://github.com/FirTech?tab=repositories&page=2',
}
def get(item):
 name,url=item
 try:
  with urlopen(Request(url,headers={'User-Agent':'FirPE-source-review/1.0'}),timeout=30) as response:
   data=response.read(2_000_001)
   if len(data)>2_000_000: raise ValueError('bounded-page-limit')
   record={'name':name,'url':url,'status':response.status,'bytes':len(data),'SHA256':hashlib.sha256(data).hexdigest()}
   (EVID/name).write_bytes(data)
   if name.endswith('.html'):
    text=data.decode('utf-8',errors='replace')
    record['repositories']=sorted(set(re.findall(r'href="(/(?:FirPE-Team|FirTech)/[A-Za-z0-9_.-]+)(?:["/#?])',text)))
    record['externalLinks']=sorted(set(re.findall(r'href="(https?://[^" ]+)"',text)))
    record['releaseLinks']=sorted(set(re.findall(r'(?:href|src)="([^"]*(?:expanded_assets|releases/tag|releases/download)[^"]*)"',text)))
   elif name.endswith('.json'):
    decoded=json.loads(data)
    record['repositories']=[{'full_name':x['full_name'],'description':x.get('description'),'url':x['html_url']} for x in decoded]
   return record
 except Exception as exc: return {'name':name,'url':url,'error':str(exc)}
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool: records=list(pool.map(get,ITEMS.items()))
(EVID/'results.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(records,ensure_ascii=True,indent=2))
