from pathlib import Path
from urllib.request import urlopen
import hashlib,json
ROOT=Path(__file__).resolve().parent
BASE='http://127.0.0.1:3425/a/7tiie25pun5bumilvltdvoniz4/'
results=[]
for relative,local in [('',ROOT/'preview/ring-default-preview.html'),('candidate-carousel.gif',ROOT/'preview/candidate-carousel.gif'),('saved-default.png',ROOT/'preview/saved-default.png')]:
    with urlopen(BASE+relative,timeout=10) as r:
        content=r.read(); status=r.status; mime=r.headers.get('Content-Type')
    expected=local.read_bytes()
    if relative:
        assert content==expected,'Published asset differs: '+relative
    else:
        assert '保存以后默认进入的系统'.encode() in content and b'candidate-carousel.gif' in content and b'saved-default.png' in content
    results.append({'path':relative or 'index','status':status,'contentType':mime,'bytes':len(content),'sha256':hashlib.sha256(content).hexdigest()})
report={'status':'PUBLISHED_PREVIEW_AND_ASSETS_VERIFIED','url':BASE,'sharedUrl':'https://usemagpie.ai/a/jqigajnhmzjxh3em','version':4,'files':results}
(ROOT/'preview/published-check.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
