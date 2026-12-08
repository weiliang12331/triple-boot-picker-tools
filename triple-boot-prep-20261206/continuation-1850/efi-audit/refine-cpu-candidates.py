from pathlib import Path
import json,re,plistlib,hashlib,subprocess,copy
OUT=Path(__file__).resolve().parent;WS=OUT.parents[2]
IASL=Path('D:/刷机/黑苹果/1401-3.2.0/1401/engine/app/upstream/OpCore-Simplify/Scripts/iasl.exe')
OCV=Path('D:/Administrator/MyDocuments/ChatGPT/黑苹果/检查备份-20261129-150330/校验工具/ocvalidate-1.0.9-matched.exe')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def clean(x):
    if isinstance(x,bytes):return {'hex':x.hex()}
    if isinstance(x,dict):return {k:clean(v) for k,v in x.items()}
    if isinstance(x,list):return [clean(v) for v in x]
    return x
binary=json.loads((OUT/'binary-acpi-verification.json').read_text(encoding='utf-8'))
enabled=set(binary['firmware_api']['APIC']['enabled_uids']);disabled=set(binary['firmware_api']['APIC']['disabled_uids'])
assert enabled==set(range(20)) and disabled==set(range(20,48))
old=WS/'EFI-MECHREVO-255HX-RTX5060-Tahoe26/EFI'
oldcfg=plistlib.loads((old/'OC/config.plist').read_bytes())
hides=[p for p in oldcfg['ACPI']['Patch'] if p['Comment'].startswith('Hide processor PR')]
assert len(hides)==28
records=[]
for label,name,source in [('live','sequoia-diagnostic-I2C3-probe',Path('H:/EFI')),('old_tahoe','tahoe-installer-I2C3-probe',old)]:
    srcdsl=(OUT/(label+'-SSDT-PLUG-ALT.dsl')).read_text(encoding='utf-8');changes=[]
    for m in re.finditer(r'Processor \((C[0-9A-F]{3}), 0x([0-9A-F]+),[^\n]+\)',srcdsl):
        uid=int(m[2],16);start=srcdsl.index('{',m.end());depth=1;end=start+1
        while depth:
            if srcdsl[end]=='{':depth+=1
            if srcdsl[end]=='}':depth-=1
            end+=1
        if uid not in enabled:changes.append((m.start(),end,m[1],uid))
    assert len(changes)==28
    modified=srcdsl
    for start,end,n,uid in reversed(changes):modified=modified[:start]+f'// Removed {n}, UID {uid}: MADT entry is disabled.\n'+modified[end:]
    # Disassembler headers are comments; preserve the actual DefinitionBlock and all surviving method bodies.
    dsl=OUT/(label+'-SSDT-PLUG-ALT-20CPU.dsl');dsl.write_text(modified,encoding='utf-8')
    assert len(re.findall(r'Processor \(',modified))==20
    p=subprocess.run([str(IASL),str(dsl)],cwd=OUT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (OUT/(label+'-20CPU-compile.txt')).write_bytes(p.stdout);assert p.returncode==0
    aml=dsl.with_suffix('.aml');b=aml.read_bytes();assert sum(b)%256==0
    assert int.from_bytes(b[4:8],'little')==len(b)
    dst=OUT/'candidates'/name/'EFI';target=dst/'OC/ACPI/SSDT-PLUG-ALT.aml';target.write_bytes(b)
    cfgpath=dst/'OC/config.plist';cfg=plistlib.loads(cfgpath.read_bytes())
    if label=='live':
        assert not any(x['Comment'].startswith('Hide processor PR') for x in cfg['ACPI']['Patch'])
        for h in hides:
            assert (OUT/'DSDT-00.aml').read_bytes().count(h['Find'])==1
        cfg['ACPI']['Patch'].extend(copy.deepcopy(hides));cfgpath.write_bytes(plistlib.dumps(cfg,sort_keys=False))
    cv=subprocess.run([str(OCV),str(cfgpath)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (dst.parent/'ocvalidate.txt').write_bytes(cv.stdout);assert cv.returncode==0
    manifest=[]
    for pth in dst.rglob('*'):
        if not pth.is_file():continue
        rel=pth.relative_to(dst);sp=source/rel
        manifest.append({'path':str(rel).replace('\\','/'),'bytes':pth.stat().st_size,'sha256':sha(pth),'source_sha256':sha(sp),'equal_to_source':sha(pth)==sha(sp)})
    record={'name':name,'EFI':str(dst),'deployed':False,'runtime_tested':False,'source':str(source),'source_config_sha256':sha(source/'OC/config.plist'),'config_sha256':sha(cfgpath),'cpu_ssdt_sha256':sha(target),'injector_sha256':sha(dst/'OC/Kexts/LegionI2CArrowLake.kext/Contents/Info.plist'),'removed_synthetic_uids':sorted(disabled),'remaining_synthetic_uids':sorted(enabled),'native_dsdt_hide_patches':28,'all_native_patch_find_counts_one':True,'ocvalidate_exit':cv.returncode,'iasl_exit':0,'changed_files':[r for r in manifest if not r['equal_to_source']],'all_files':manifest,'probe_limitations':['I2C changes are codeless exact-ID/class matching only. No new executable driver or D0 implementation was added. Upstream says newer generic class includes its D0 handling, but the exact source lineage and behavior of these bundled binaries are not certified.','20CPU SSDT aligns synthetic UID population with the observed MADT; macOS CPU enumeration and power management still need runtime testing.','Live audio path-only repair preserves layout39 and 7AD0 spoof for diagnosis; it does not implement SST/DSP support.','USB map, GPIO interrupts, Apple audio link behavior, NPU/GNA and OEM sensor/control functions remain unqualified.','Sequoia candidate preserves IONDRVSupport exclusion; Tahoe candidate is installer-state and requires a separate installed NullMoth/NVAccel/AuxKC process.']}
    (dst.parent/'candidate-verification.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    (dst.parent/'SHA256SUMS.txt').write_text('\n'.join(f"{r['sha256']}  EFI/{r['path']}" for r in manifest)+'\n',encoding='utf-8')
    records.append({k:v for k,v in record.items() if k!='all_files'})
(OUT/'candidate-summary.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
# Remove query strings of ephemeral publisher download redirects from the source metadata.
p=OUT/'extra-source-verification.json';meta=json.loads(p.read_text(encoding='utf-8'))
for src in meta['sources']:
    if 'final_url'in src:src['final_url']=src['final_url'].split('?',1)[0]
p.write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps([{'name':r['name'],'config_sha256':r['config_sha256'],'cpu_ssdt_sha256':r['cpu_ssdt_sha256'],'changed_files':[f['path']for f in r['changed_files']],'iasl':r['iasl_exit'],'ocvalidate':r['ocvalidate_exit']}for r in records],ensure_ascii=False,indent=2))
