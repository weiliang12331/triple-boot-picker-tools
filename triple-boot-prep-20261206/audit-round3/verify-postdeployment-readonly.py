"""Independent readback after mainline boot-args deployment; all writes in OUT.
No writes to ESP, BCD or firmware. Executes read-only bcdedit /enum firmware and
previously pinned Windows ocvalidate, never EFI or installation programs.
"""
from pathlib import Path
import datetime, hashlib, json, plistlib, subprocess, zipfile
OUT=Path(__file__).resolve().parent
assert OUT.name=='audit-round3'
BASE=OUT.parent/'agent-efi'
PARENT=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\06-macOS配置与回退\deployment-verification.json')
readj=lambda p:json.loads(p.read_text('utf-8-sig'))
sha=lambda b:hashlib.sha256(b).hexdigest()
parent=readj(PARENT)
before=readj(OUT/'hardware-current-round3.json')
config=Path('H:/EFI/OC/config.plist')
raw=config.read_bytes(); candidate=(BASE/'config-bootargs-candidate.plist').read_bytes(); snapshot=(OUT/'config-current-readonly-snapshot.plist').read_bytes()
assert sha(raw)=='c145ff43c580e320d9b9b48852022829b906c8251327ebbf8695fb53ca8cc7db'
assert raw==candidate

def diff(a,b,p=''):
    if type(a) is not type(b):return [p]
    if isinstance(a,dict):
        assert a.keys()==b.keys();return [q for k in a for q in diff(a[k],b[k],p+'/'+k)]
    if isinstance(a,list):
        assert len(a)==len(b);return [q for i,(x,y) in enumerate(zip(a,b)) for q in diff(x,y,p+'/'+str(i))]
    return [] if a==b else [p]
old=plistlib.loads(snapshot);current=plistlib.loads(raw)
changes=diff(old,current)
assert changes==['/NVRAM/Add/7C436110-AB2A-4BBB-A880-FE41995C9F82/boot-args']
block=next(x for x in current['Kernel']['Block'] if x['Identifier']=='com.apple.iokit.IONDRVSupport')
assert block['Enabled'] is True and block['Strategy']=='Exclude'
known={x['Path'].lower():x['SHA256'] for x in before['KeyFiles']}
loader=[]
paths=[*parent['otherLoaderHashesUnchanged'],r'H:\EFI\BOOT\BOOTx64.efi']
for name in paths:
    p=Path(name); b=p.read_bytes();d=sha(b)
    row={'path':str(p),'bytes':len(b),'sha256':d}
    if name in parent['otherLoaderHashesUnchanged']:
        row['matches_mainline_deployment_record']=d==parent['otherLoaderHashesUnchanged'][name]
        assert row['matches_mainline_deployment_record']
    if name.lower() in known:
        row['matches_own_predeployment_snapshot']=d==known[name.lower()]
        assert row['matches_own_predeployment_snapshot']
    loader.append(row)
firmware_file=OUT/'firmware-postdeployment-round3.txt'
assert not firmware_file.exists()
with firmware_file.open('wb') as f:
    proc=subprocess.run([r'C:\Windows\System32\bcdedit.exe','/enum','firmware'],stdout=f,stderr=subprocess.STDOUT,check=False)
assert proc.returncode==0
firmware=firmware_file.read_bytes().decode('utf8')
normalize=lambda x:x.lstrip('\ufeff').replace('\r\n','\n').strip()
firmware_same=normalize(firmware)==normalize((OUT/'firmware-current-round3.txt').read_text('utf-8-sig'))
assert firmware_same
validator=Path(r'D:\Administrator\MyDocuments\ChatGPT\黑苹果\检查备份-20261129-150330\校验工具\ocvalidate-1.0.9-matched.exe')
assert sha(validator.read_bytes())=='a7cc577a8a83d5cee05071925d89897a3cf6a17e477caa8d49d2f1ca5f1a7b98'
with zipfile.ZipFile(BASE/'OpenCore-1.0.9-DEBUG.zip') as z:
    members=[n for n in z.namelist() if n.endswith('/ocvalidate.exe')]
    assert len(members)==1 and z.read(members[0])==validator.read_bytes()
validation=OUT/'ocvalidate-postdeployment-round3.txt';assert not validation.exists()
with validation.open('wb') as f:
    vp=subprocess.run([str(validator),str(config)],stdout=f,stderr=subprocess.STDOUT,check=False)
validation_text=validation.read_text('utf8',errors='replace')
assert vp.returncode==0 and 'No issues found' in validation_text
assert config.read_bytes()==raw,'Source changed during readback'
result={
 'verified_at':datetime.datetime.now().astimezone().isoformat(),
 'mainline_deployment_record':{'path':str(PARENT),'sha256':sha(PARENT.read_bytes()),'completedAt':parent['completedAt']},
 'audit_baseline_sha256':sha(snapshot),
 'live_configuration':{'path':str(config),'bytes':len(raw),'sha256':sha(raw),'byte_equal_to_previously_independently_verified_minimal_candidate':True,'changed_leaf_paths_versus_own_audit_snapshot':changes,'IONDRVSupport_block_remains_enabled':True,'recovery_candidate_not_deployed':True},
 'other_loaders':loader,
 'firmware':{'read_only_command':'bcdedit.exe /enum firmware','returncode':proc.returncode,'path':str(firmware_file),'normalized_equal_to_own_predeployment_capture':firmware_same,'unchanged_order_and_targets':'GRUB / Windows Boot Manager / OpenCore, all H:'},
 'ocvalidate':{'executable_sha256':sha(validator.read_bytes()),'returncode':vp.returncode,'output_path':str(validation),'output':validation_text},
 'boundary':'Only independent source reads. New evidence written to audit-round3. No H/G/APFS/BCD/firmware writes, EFI or installer execution, reboot or macOS runtime test.'
}
output=OUT/'postdeployment-independent-readback.json';assert not output.exists()
output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(result,ensure_ascii=True,indent=2))
