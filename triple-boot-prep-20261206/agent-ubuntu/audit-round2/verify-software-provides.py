"""Read pre-existing official Ubuntu main metadata downloaded by parent; no new download."""
from pathlib import Path
import lzma,json,re,hashlib
from datetime import datetime
OUT=Path(__file__).resolve().parent
REPO=OUT.parents[1]/'resume'

def fields(s):
    d={};k=None
    for line in s.splitlines():
        if line.startswith(' ') and k:d[k]+='\n'+line
        elif ': ' in line:k,v=line.split(': ',1);d[k]=v
    return d
records=[];sources=[]
for p in [REPO/'resolute-main-Packages.xz',REPO/'resolute-updates-main-Packages.xz']:
    sources.append({'path':str(p),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
    for text in lzma.decompress(p.read_bytes()).decode().split('\n\n'):
        if not text.strip():continue
        d=fields(text);d['_index']=p.name;records.append(d)
metadata=json.loads((OUT/'offline-and-theme.json').read_text('utf-8'))
manifest={n.split(':')[0]:v for n,v in (x.split('\t',1) for x in Path('G:/casper/minimal.standard.manifest.full').read_text().splitlines() if '\t' in x)}
clauses=metadata['chatgpt_control']['fields']['Depends'].split(',')
result={'timestamp':datetime.now().astimezone().isoformat(),'sources_inherited_from_parent_not_downloaded_here':sources,'scope':'Package-name and versioned Provides resolution against intended standard manifest; apt resolver not executed','clauses':[]}
for clause in clauses:
    alternatives=[re.split(r'[\s(:]',a.strip())[0] for a in clause.split('|')]
    matches=[]
    for name in alternatives:
        if name in manifest:matches.append({'dependency':name,'manifest_package':name,'manifest_version':manifest[name],'kind':'direct'})
        for p in records:
            if p.get('Package') not in manifest:continue
            provides=re.split(r',\s*',p.get('Provides',''))
            if any(re.split(r'[\s(]',s)[0]==name for s in provides):
                item={'dependency':name,'manifest_package':p['Package'],'manifest_version':manifest[p['Package']],
                      'metadata_version':p['Version'],'provides':[s for s in provides if re.split(r'[\s(]',s)[0]==name],
                      'kind':'virtual-t64','metadata_index':p['_index'],'exact_manifest_version_record':p['Version']==manifest[p['Package']]}
                if item not in matches:matches.append(item)
    result['clauses'].append({'clause':clause.strip(),'matches':matches,'name_resolution_found':bool(matches)})
result['all_dependency_names_resolve']=all(c['name_resolution_found'] for c in result['clauses'])
result['unresolved']=[c['clause'] for c in result['clauses'] if not c['name_resolution_found']]
(OUT/'software-dependency-provides.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'all_dependency_names_resolve':result['all_dependency_names_resolve'],'unresolved':result['unresolved'],
                  't64':[c for c in result['clauses'] if any(m['kind']=='virtual-t64' for m in c['matches'])]},ensure_ascii=False,indent=2))
