"""Independent read-only rehash and control inspection of parent's downloaded set."""
from pathlib import Path
import json,hashlib,tarfile,io,subprocess,re
from datetime import datetime
OUT=Path(__file__).resolve().parent
REPO=OUT.parents[1]/'resume'
plan=json.loads((REPO/'ubuntu-offline-package-plan.json').read_text('utf-8'))
verification=json.loads((REPO/'ubuntu-offline-download-verification.json').read_text('utf-8'))

def fields(s):
    d={};k=None
    for line in s.splitlines():
        if line.startswith(' ') and k:d[k]+='\n'+line
        elif ': ' in line:k,v=line.split(': ',1);d[k]=v
    return d

def member(p,wanted):
    with p.open('rb') as f:
        assert f.read(8)==b'!<arch>\n'
        while True:
            h=f.read(60)
            if not h:raise ValueError('member not found')
            n=int(h[48:58]);name=h[:16].decode().strip().rstrip('/')
            if name.startswith(wanted):return name,f.read(n)
            f.seek(n+n%2,1)
def text_file(b,name):
    return subprocess.run(['tar.exe','-xOf','-',name],input=b,capture_output=True,check=True).stdout.decode('utf-8','replace')
result={'timestamp':datetime.now().astimezone().isoformat(),'read_only':True,'scope':'Fresh local rehash and ar/control read; apt/dpkg/install hooks not run','parent_completed_at':verification['completedAt'],'files':[],'key_controls':[]}
controls={}
lookup={p['Package']:p for p in plan['packages']}
for row in verification['files']:
    p=Path(row['path'])
    with p.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
    cn,b=member(p,'control.tar');c=fields(text_file(b,'./control'))
    controls[c['Package']]=c
    record={'package':c['Package'],'bytes':p.stat().st_size,'sha256':h,'parent_official_sha256':row['officialSHA256'],'sha_match':h==row['officialSHA256'],
            'version':c['Version'],'planned_version':row['version'],'version_match':c['Version']==row['version'],'control_member':cn}
    result['files'].append(record)
    if c['Package'] in ['nvidia-driver-595-open','linux-modules-nvidia-595-open-generic-hwe-26.04','linux-modules-nvidia-595-open-7.0.0-44-generic','nvidia-kernel-source-595-open','nvidia-kernel-common-595','linux-image-7.0.0-44-generic','xserver-xorg-core']:
        result['key_controls'].append({'package':c['Package'],'fields':{k:v for k,v in c.items() if k in ['Package','Version','Architecture','Depends','Provides','Conflicts','Description','Built-Using']},
              'modalias_2d19':bool(re.search('v000010DEd00002D19',c.get('Modaliases',''),re.I)),
              'repo_modalias_2d19':bool(re.search('v000010DEd00002D19',lookup.get(c['Package'],{}).get('Modaliases',''),re.I))})
    if c['Package']=='nvidia-kernel-source-595-open':
        dn,b=member(p,'data.tar')
        paths=subprocess.run(['tar.exe','-tf','-'],input=b,capture_output=True,check=True).stdout.decode().splitlines()
        snippets=[]
        for name in [s for s in paths if s.endswith('/nvidia/nv.c') or s.endswith('/nv-linux.h')]:
            text=text_file(b,name)
            snippets.extend({'path':name,'line':i,'text':s} for i,s in enumerate(text.splitlines(),1) if 'MODULE_LICENSE' in s or 'NV_MODULE_LICENSE' in s or 'Dual MIT/GPL' in s)
        result['open_source_license']={'data_member':dn,'snippets':snippets,'binary_object_paths':[s for s in paths if 'o_binary' in s]}
result['count']=len(result['files']);result['bytes']=sum(r['bytes'] for r in result['files'])
result['all_hashes_and_versions_match']=all(r['sha_match'] and r['version_match'] for r in result['files'])
provider=controls['linux-modules-nvidia-595-open-generic-hwe-26.04']
result['provider_matches_driver']='nvidia-dkms-595-open (= '+controls['nvidia-driver-595-open']['Version']+')' in provider.get('Provides','')
result['driver_explicitly_requires_source']='nvidia-kernel-source-595-open (= '+controls['nvidia-kernel-source-595-open']['Version']+')' in controls['nvidia-driver-595-open'].get('Depends','')
(OUT/'parent-offline-independent-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k!='files'},ensure_ascii=False,indent=2))
