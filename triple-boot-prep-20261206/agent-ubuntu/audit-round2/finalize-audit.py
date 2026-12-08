from pathlib import Path
import hashlib,json,re
from datetime import datetime
OUT=Path(__file__).resolve().parent
names=['Ubuntu介质现场脚本菜单-独立审查第2轮.md','候选脚本差异与现场使用说明.md','finish-ubuntu-menu.candidate.sh','live-preflight-readonly.candidate.sh','boot-theme.sha256','finish-ubuntu-menu.candidate.diff','live-preflight-readonly.candidate.diff','current-usb-identity.json','current-key-files.json','syntax-and-mock-tests.json','offline-and-theme.json','software-dependency-provides.json','nvidia-module-license.json','parent-offline-independent-verification.json']
rows=[];missing=[]
for name in names:
    p=OUT/name;b=p.read_bytes();rows.append({'file':name,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()})
    if name.endswith('.md'):
        for target in re.findall(r'\]\(<([^>]+)>\)',b.decode('utf-8')):
            if target.startswith('https://'):continue
            p2=Path(target) if Path(target).is_absolute() else OUT/target
            if not p2.exists():missing.append({'document':name,'target':target})
result={'completed_at':datetime.now().astimezone().isoformat(),'deliverables':rows,'missing_local_links':missing}
(OUT/'deliverables-manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
assert not missing
