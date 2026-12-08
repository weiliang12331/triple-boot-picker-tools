from pathlib import Path
import json,plistlib,hashlib,shutil,subprocess,copy
OUT=Path(__file__).resolve().parent;WS=OUT.parents[2]
OCV=Path('D:/Administrator/MyDocuments/ChatGPT/黑苹果/检查备份-20261129-150330/校验工具/ocvalidate-1.0.9-matched.exe')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def diffs(a,b,path=''):
    if isinstance(a,dict) and isinstance(b,dict):
        z=[]
        for k in sorted(set(a)|set(b)):
            if k not in a:z.append({'path':path+'/'+k,'change':'add','new':b[k]})
            elif k not in b:z.append({'path':path+'/'+k,'change':'remove','old':a[k]})
            else:z+=diffs(a[k],b[k],path+'/'+k)
        return z
    if isinstance(a,list) and isinstance(b,list):
        if len(a)!=len(b):return [{'path':path,'change':'array_length','old_length':len(a),'new_length':len(b)}]
        return sum([diffs(x,y,f'{path}/{i}') for i,(x,y) in enumerate(zip(a,b))],[])
    if a!=b:
        return [{'path':path,'change':'replace','old':a,'new':b}]
    return []
def clean(x):
    if isinstance(x,bytes):return {'hex':x.hex()}
    if isinstance(x,dict):return {k:clean(v) for k,v in x.items()}
    if isinstance(x,list):return [clean(v) for v in x]
    return x
oldbase=WS/'EFI-MECHREVO-255HX-RTX5060-Tahoe26/EFI'
oldcfg=plistlib.loads((oldbase/'OC/config.plist').read_bytes())
rename=next(p for p in oldcfg['ACPI']['Patch'] if p['Comment']=='GPI0 _STA to XSTA Rename')
dsdt=(OUT/'DSDT-00.aml').read_bytes();assert dsdt.count(rename['Find'])==1
plans=[('sequoia-diagnostic-I2C3-probe',Path('H:/EFI'),'c145ff43c580e320d9b9b48852022829b906c8251327ebbf8695fb53ca8cc7db'),('tahoe-installer-I2C3-probe',oldbase,'bf422dd9f1e600f8fcbf23c536b2f48dc765187d4615e4e3ebe5b6284468c753')]
result=[]
for name,src,expected in plans:
    assert sha(src/'OC/config.plist')==expected
    dst=OUT/'candidates'/name/'EFI';assert not dst.exists(),f'Refusing to overwrite {dst}'
    dst.mkdir(parents=True)
    for folder in ['OC','BOOT']:shutil.copytree(src/folder,dst/folder)
    cfgpath=dst/'OC/config.plist';orig=plistlib.loads(cfgpath.read_bytes());cfg=copy.deepcopy(orig)
    if name.startswith('sequoia'):
        props=cfg['DeviceProperties']['Add'];wrong='PciRoot(0x2)/Pci(0x1f,0x3)';right='PciRoot(0x80)/Pci(0x1f,0x3)'
        assert wrong in props and right not in props
        props[right]=props.pop(wrong)  # Preserve legacy layout/spoof for isolated path testing; no support claim.
        assert not any(p['Find']==rename['Find'] for p in cfg['ACPI']['Patch'])
        cfg['ACPI']['Patch'].insert(0,copy.deepcopy(rename))
        cfgpath.write_bytes(plistlib.dumps(cfg,sort_keys=False))
    ip=dst/'OC/Kexts/LegionI2CArrowLake.kext/Contents/Info.plist';oi=plistlib.loads(ip.read_bytes());inf=copy.deepcopy(oi)
    pp=next(iter(inf['IOKitPersonalities'].values()))
    assert pp['IOClass']=='VoodooI2CPCILakeController'
    pp['IOClass']='VoodooI2CPCIController';pp['IOPCIMatch']='0x7f4f8086'
    inf['IOKitPersonalities']={'VoodooI2CPCIArrowLakeHX_I2C3Probe':pp}
    inf['CFBundleGetInfoString']='LOCAL UNTESTED MATCH-ONLY PROBE: exact 8086:7F4F with existing VoodooI2CPCIController and inherited 133MHz/42ns/171ns/208ns timing. NO custom D0 wake implementation. Runtime COMP_TYPE, D0, HID attachment and sleep/wake still require testing.'
    ip.write_bytes(plistlib.dumps(inf,sort_keys=False))
    # Compare every copied file; compiled binaries must be identical.
    manifest=[];changed=[]
    for p in dst.rglob('*'):
        if not p.is_file():continue
        rel=p.relative_to(dst);source=src/rel
        rec={'path':str(rel).replace('\\','/'),'bytes':p.stat().st_size,'sha256':sha(p),'source_sha256':sha(source),'equal_to_source':sha(p)==sha(source)}
        manifest.append(rec)
        if not rec['equal_to_source']:changed.append(rec)
    permitted={'OC/config.plist','OC/Kexts/LegionI2CArrowLake.kext/Contents/Info.plist'}
    assert all(x['path'] in permitted for x in changed)
    run=subprocess.run([str(OCV),str(cfgpath)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (dst.parent/'ocvalidate.txt').write_bytes(run.stdout);assert run.returncode==0
    r={'name':name,'path':str(dst),'deployed':False,'runtime_tested':False,'purpose':'diagnostic-only; not a production EFI or newly implemented hardware driver','source':str(src),'source_config_sha256':expected,'config_sha256':sha(cfgpath),'injector_info_sha256':sha(ip),'ocvalidate_exit':run.returncode,'config_differences':diffs(orig,cfg),'injector_differences':diffs(oi,inf),'changed_files':changed,'all_files':manifest,'limitations':['Generic class does not implement the Legion D0 fix; a controller staying D3hot can still read COMP_TYPE=0xffffffff.','Exact I2C3 match is limited to the actual touchpad bus; I2C0/1/2/4/5 remain unqualified.','USB map and INTC1082/1084 GPIO support remain incomplete.','Audio path-only correction preserves inherited 7AD0 spoof/layout39 for one isolated test; SST/DSP mode may still prevent audio. No codec pin configuration was invented.','Sequoia candidate keeps installed-system IONDRVSupport exclusion; Tahoe candidate keeps installer framebuffer policy. Do not interchange.']}
    (dst.parent/'candidate-verification.json').write_text(json.dumps(clean(r),ensure_ascii=False,indent=2),encoding='utf-8')
    (dst.parent/'SHA256SUMS.txt').write_text('\n'.join(f"{x['sha256']}  EFI/{x['path']}" for x in manifest)+'\n',encoding='utf-8')
    result.append({k:v for k,v in r.items() if k!='all_files'})
assert sha(Path('H:/EFI/OC/config.plist'))==plans[0][2]
(OUT/'candidate-summary.json').write_text(json.dumps(clean(result),ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps([{'name':x['name'],'config_sha256':x['config_sha256'],'changed_files':[p['path'] for p in x['changed_files']],'ocvalidate':x['ocvalidate_exit']} for x in result],ensure_ascii=False,indent=2))
