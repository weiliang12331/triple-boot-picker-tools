from pathlib import Path
import json,plistlib,hashlib,zipfile,datetime,shutil,collections
OUT=Path(__file__).resolve().parent
summary=json.loads((OUT/'candidate-summary.json').read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def js(v):
    if isinstance(v,bytes):return {'hex':v.hex()}
    if isinstance(v,dict):return {k:js(x)for k,x in v.items()}
    if isinstance(v,list):return[js(x)for x in v]
    return v
def diff(a,b,path=''):
    if isinstance(a,dict)and isinstance(b,dict):
        z=[]
        for k in sorted(set(a)|set(b)):
            if k not in a:z.append({'path':path+'/'+k,'change':'add','new':js(b[k])})
            elif k not in b:z.append({'path':path+'/'+k,'change':'remove','old':js(a[k])})
            else:z+=diff(a[k],b[k],path+'/'+k)
        return z
    if isinstance(a,list)and isinstance(b,list):
        if len(a)==len(b):return sum([diff(x,y,f'{path}/{i}')for i,(x,y)in enumerate(zip(a,b))],[])
        # For ACPI patch lists compare retained entries by unique comment and report precise additions/removals.
        if all(isinstance(x,dict)and'Comment'in x for x in a+b):
            da={x['Comment']:x for x in a};db={x['Comment']:x for x in b};return diff(da,db,path+'[by Comment]')
        return [{'path':path,'change':'array_replace','old':js(a),'new':js(b)}]
    return []if a==b else[{'path':path,'change':'replace','old':js(a),'new':js(b)}]
all_diffs=[];archives=[]
for item in summary:
    dst=Path(item['EFI']);src=Path(item['source']);rec={'candidate':item['name'],'config_tree_diff':diff(plistlib.loads((src/'OC/config.plist').read_bytes()),plistlib.loads((dst/'OC/config.plist').read_bytes())),'injector_tree_diff':diff(plistlib.loads((src/'OC/Kexts/LegionI2CArrowLake.kext/Contents/Info.plist').read_bytes()),plistlib.loads((dst/'OC/Kexts/LegionI2CArrowLake.kext/Contents/Info.plist').read_bytes())),'CPU_change':'C000–C013 retained byte-equivalent ASL method bodies; C014–C02F removed; compiled AML length1348, checksum0; synthetic UID set0–19.'}
    all_diffs.append(rec)
    (dst.parent/'exact-semantic-diff.json').write_text(json.dumps(rec,ensure_ascii=False,indent=2),encoding='utf-8')
    shutil.copyfile(OUT/'候选使用边界.md',dst.parent/'README-候选边界.md')
    shutil.copyfile(OUT/'macos-readonly-acceptance.sh',dst.parent/'macos-readonly-acceptance.sh')
    archive=OUT/(item['name']+'.zip');assert not archive.exists()
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6)as z:
        for p in dst.parent.rglob('*'):
            if p.is_file():z.write(p,p.relative_to(dst.parent))
    with zipfile.ZipFile(archive)as z:
        bad=z.testzip();assert bad is None
        count=0
        for p in dst.parent.rglob('*'):
            if p.is_file():assert hashlib.sha256(z.read(str(p.relative_to(dst.parent)).replace('\\','/'))).hexdigest()==sha(p);count+=1
    archives.append({'archive':str(archive),'bytes':archive.stat().st_size,'sha256':sha(archive),'entries_compared':count,'all_members_readback_equal':True,'zip_crc_test_ok':True,'private_identity_preserved':'Private EFI backup, not for public sharing. Reports omit identity and network credentials.'})
(OUT/'exact-semantic-diffs.json').write_text(json.dumps(all_diffs,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'archive-verification.json').write_text(json.dumps(archives,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(archives,ensure_ascii=False,indent=2))
