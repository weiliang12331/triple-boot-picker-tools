from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import subprocess,json,re,xml.etree.ElementTree as ET
P=Path(__file__).parent
urls={
 'windows-download.js':'https://www.microsoft.com/foxtrot/etc.clientlibs/sds/components/content/sdsbase/v1/sdsbase/clientlibs/site.ACSHASHc7397f5ac1fa8aca922e7809bb92ef4d.min.js',
 'dsh-npm.json':'https://registry.npmjs.org/@deepseek-ai%2fdsh/latest',
 'whitesur-readme.md':'https://raw.githubusercontent.com/vinceliuice/WhiteSur-gtk-theme/master/README.md',
 'whitesur-icons-readme.md':'https://raw.githubusercontent.com/vinceliuice/WhiteSur-icon-theme/master/README.md',
 'whitesur-cursors-readme.md':'https://raw.githubusercontent.com/vinceliuice/WhiteSur-cursors/master/README.md',
}
products=json.loads((P/'apple-installassistant-products.json').read_text())
for r in products:
 if r['date']>='2026-09-01':urls['apple-'+r['product']+'.dist']=r['distributions'].get('English',next(iter(r['distributions'].values())))
def fetch(item):
 name,url=item;dst=P/name
 if dst.exists():return (name,0)
 ec=subprocess.run(['curl.exe','-fLsS','--connect-timeout','15','--max-time','80','-o',str(dst),url]).returncode
 return name,ec
with ThreadPoolExecutor(max_workers=6) as ex:results=list(ex.map(fetch,urls.items()))
summary=[]
for r in products:
 f=P/('apple-'+r['product']+'.dist')
 if not f.exists():continue
 text=f.read_text('utf8')
 data={'product':r['product'],'date':r['date'],'title':re.findall(r'<title>(.*?)</title>',text),'versions':re.findall(r'<key>(?:VERSION|BUILD|OSVersion|Build)</key>\s*<string>(.*?)</string>',text)}
 # Apple distributions also expose plain version/build keys in installer JavaScript.
 data['versionLines']=[x.strip() for x in text.splitlines() if any(k in x.lower() for k in ['macos','osversion','build','version'])][:25]
 summary.append(data)
(P/'apple-installer-versions.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'fetches':results,'appleVersions':summary},ensure_ascii=False,indent=2))
