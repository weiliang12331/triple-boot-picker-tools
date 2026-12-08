"""Inspect existing USB package source license text in memory; no extraction to disk."""
from pathlib import Path
from datetime import datetime
import subprocess,json
OUT=Path(__file__).resolve().parent

def payload(path):
    with path.open('rb') as f:
        assert f.read(8)==b'!<arch>\n'
        while True:
            h=f.read(60)
            if not h:raise ValueError('data archive absent')
            name=h[:16].decode().strip().rstrip('/');n=int(h[48:58])
            if name.startswith('data.tar'):return name,f.read(n)
            f.seek(n+n%2,1)
results=[]
for version in ['580','595']:
    directory=Path(f'G:/pool/restricted/n/nvidia-graphics-drivers-{version}')
    p=next(directory.glob(f'nvidia-kernel-source-{version}_*.deb'))
    member,b=payload(p)
    r=subprocess.run(['tar.exe','-tf','-'],input=b,capture_output=True,check=True)
    paths=r.stdout.decode().splitlines()
    src=[s for s in paths if s.endswith('/nvidia/nv.c')]
    snippets=[]
    for s in src:
        r=subprocess.run(['tar.exe','-xOf','-',s],input=b,capture_output=True,check=True)
        lines=r.stdout.decode('utf-8','replace').splitlines()
        snippets.extend({'path':s,'line':i,'text':line} for i,line in enumerate(lines,1) if 'MODULE_LICENSE' in line or 'NV_MODULE_LICENSE' in line)
    results.append({'path':str(p),'data_member':member,'archive_paths':len(paths),'binary_objects':[s for s in paths if 'o_binary' in s][:10],
                    'open_path_examples':[s for s in paths if 'kernel-open' in s][:10],'license_snippets':snippets})
result={'timestamp':datetime.now().astimezone().isoformat(),'read_only':True,'no_extract_to_disk':True,'results':results}
(OUT/'nvidia-module-license.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
