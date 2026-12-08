from pathlib import Path
import urllib.request,tarfile,io,json,hashlib,datetime
O=Path(__file__).resolve().parent
items=['dsh-official-bundles','dsh-app-boot','dsh-tool-workspace-dependencies','dsh-web-app']
results=[]
for name in items:
    url='https://registry.npmjs.org/@deepseek-ai/'+name+'/0.2.2-rc.5'
    with urllib.request.urlopen(url,timeout=20) as f: meta=json.load(f)
    asset=meta['dist']['tarball']
    with urllib.request.urlopen(asset,timeout=30) as f:b=f.read()
    package=O/'downloaded-metadata';package.mkdir(exist_ok=True)
    (package/(name+'.json')).write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf8')
    evidence=O/'profile-evidence'/name
    with tarfile.open(fileobj=io.BytesIO(b),mode='r:gz') as t:
        for m in t.getmembers():
            if m.isfile() and m.size<2*1024*1024 and m.name.endswith(('.json','.js','.md','.yml','.ts')):
                p=evidence/m.name.removeprefix('package/');p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(t.extractfile(m).read())
    results.append({'name':name,'registry':url,'tarball':asset,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'dependencies':meta.get('dependencies')})
(O/'profile-evidence-fetch.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(results,ensure_ascii=True,indent=2))
