from pathlib import Path
import json,hashlib,plistlib,struct,re,subprocess,zipfile,datetime
OUT=Path(__file__).resolve().parent;WS=OUT.parents[2]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
OCV=Path('D:/Administrator/MyDocuments/ChatGPT/黑苹果/检查备份-20261129-150330/校验工具/ocvalidate-1.0.9-matched.exe')
IASL=Path('D:/刷机/黑苹果/1401-3.2.0/1401/engine/app/upstream/OpCore-Simplify/Scripts/iasl.exe')
summary=json.loads((OUT/'candidate-summary.json').read_text(encoding='utf-8'));res=[]
for item in summary:
    base=Path(item['EFI']);cfg=plistlib.loads((base/'OC/config.plist').read_bytes());fail=[];references=[];ids={}
    for n,k in enumerate(cfg['Kernel']['Add']):
        if not k['Enabled']:continue
        p=base/'OC/Kexts'/k['BundlePath'];info=plistlib.loads((p/k['PlistPath']).read_bytes());ids.setdefault(info['CFBundleIdentifier'],[]).append(n)
        references.append({'kind':'kext_plist','path':str(p/k['PlistPath']),'exists':(p/k['PlistPath']).is_file()})
        if k['ExecutablePath']:references.append({'kind':'kext_binary','path':str(p/k['ExecutablePath']),'exists':(p/k['ExecutablePath']).is_file()})
    for section,entries,root in [('ACPI',cfg['ACPI']['Add'],base/'OC/ACPI'),('UEFI',cfg['UEFI']['Drivers'],base/'OC/Drivers'),('Tools',cfg['Misc']['Tools'],base/'OC/Tools')]:
        for a in entries:
            if a['Enabled']:references.append({'kind':section,'path':str(root/a['Path']),'exists':(root/a['Path']).is_file()})
    assert all(x['exists'] for x in references)
    assert all(len(v)==1 for v in ids.values())
    for k in cfg['Kernel']['Add']:
        if not k['Enabled']:continue
        ip=base/'OC/Kexts'/k['BundlePath']/k['PlistPath'];inf=plistlib.loads(ip.read_bytes())
        for dep,ver in inf.get('OSBundleLibraries',{}).items():
            if not dep.startswith('com.apple.'):assert dep in ids and ids[dep][0]<next(i for i,v in enumerate(cfg['Kernel']['Add'])if v is k)
    p=base/'OC/ACPI/SSDT-PLUG-ALT.aml';prefix=OUT/(item['name']+'-roundtrip')
    proc=subprocess.run([str(IASL),'-p',str(prefix),'-d',str(p)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (OUT/(item['name']+'-roundtrip.txt')).write_bytes(proc.stdout);assert proc.returncode==0
    dsl=prefix.with_suffix('.dsl').read_text(encoding='utf-8');cpu=[int(x,16)for x in re.findall(r'Processor \(C[0-9A-F]{3}, 0x([0-9A-F]+),',dsl)]
    assert cpu==list(range(20));assert sum(p.read_bytes())%256==0
    configsha=sha(base/'OC/config.plist');assert configsha==item['config_sha256']
    proc=subprocess.run([str(OCV),str(base/'OC/config.plist')],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    assert proc.returncode==0
    (base.parent/'ocvalidate-final.txt').write_bytes(proc.stdout)
    # Check the authored manifest against actual files, then compare original compiled binaries.
    manifest=json.loads((base.parent/'candidate-verification.json').read_text(encoding='utf-8'))['all_files'];assert all(sha(base/x['path'])==x['sha256']for x in manifest)
    changed=[x['path']for x in manifest if not x['equal_to_source']]
    assert not any(x.endswith('.efi')or'/Contents/MacOS/'in x for x in changed)
    res.append({'candidate':item['name'],'config_sha256':configsha,'cpu_processor_ids_roundtrip':cpu,'acpi_checksum_ok':True,'references_checked':len(references),'missing_references':0,'duplicate_enabled_bundle_ids':0,'nonapple_dependency_order_ok':True,'compiled_binary_changes':0,'changed_files':changed,'ocvalidate_exit':proc.returncode,'iasl_disassemble_exit':0,'manifest_all_hashes_ok':True})
# Firmware read-only snapshots and original H: tree manifest establish nondeployment.
static=json.loads((OUT/'two-efi-static.json').read_text(encoding='utf-8'));live=Path('H:/EFI');mismatches=[]
for x in static['live']['file_manifest']:
    p=live/x['path']
    if not p.is_file()or sha(p)!=x['sha256']:mismatches.append(x['path'])
assert not mismatches
matrix=json.loads((OUT/'hardware-efi-matrix.json').read_text(encoding='utf-8'));devices=json.loads((OUT/'all-present-devices-matrix.json').read_text(encoding='utf-8'))['devices'];assert len(devices)==len(json.loads((OUT/'hardware-current-sanitized.json').read_text(encoding='utf-8-sig'))['Devices'])
# Compare present vs original physical IDs exactly; report matching provenance, do not infer a new runtime binding.
final={'verified_at':datetime.datetime.now().astimezone().isoformat(),'candidates':res,'live_source_config_sha256':sha(live/'OC/config.plist'),'live_OC_BOOT_manifest_rechecked':len(static['live']['file_manifest']),'live_source_changed_paths':mismatches,'present_devices_accounted_for':len(devices),'capability_count':matrix['capability_count'],'no_macos_runtime_tests':True,'script_validation':'macos-readonly-acceptance.sh manually reviewed; Bash parser check recorded separately if available; macOS commands not executed in Windows.'}
(OUT/'final-verification.json').write_text(json.dumps(final,ensure_ascii=False,indent=2),encoding='utf-8')
# Sanitized source metadata should never keep temporary signed redirect query tokens.
p=OUT/'extra-source-verification.json';meta=json.loads(p.read_text(encoding='utf-8'))
for x in meta['sources']:
    if 'final_url'in x:x['final_url']=x['final_url'].split('?',1)[0]
p.write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(final,ensure_ascii=False,indent=2))
