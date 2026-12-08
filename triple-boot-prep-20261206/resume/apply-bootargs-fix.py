from pathlib import Path
from datetime import datetime
import json,plistlib,hashlib,zipfile,subprocess,os
P=Path(__file__).parent
WORK=P.parent
TASK=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06')
OUT=TASK/'06-macOS配置与回退';OUT.mkdir(exist_ok=True)
ESP=Path(r'H:\EFI\OC\config.plist')
OLD='17de5a5f57d0b1c66511a9f8d88433c855637e1105975affd16f6aed7b3682b3'
NEW='c145ff43c580e320d9b9b48852022829b906c8251327ebbf8695fb53ca8cc7db'
GUID='7C436110-AB2A-4BBB-A880-FE41995C9F82'
def sha(b):return hashlib.sha256(b).hexdigest()
original=ESP.read_bytes();candidate=(WORK/'agent-efi'/'config-bootargs-candidate.plist').read_bytes()
assert sha(original)==OLD and sha(candidate)==NEW,'Source or candidate changed'
a=plistlib.loads(original);b=plistlib.loads(candidate)
expected=plistlib.loads(original);expected['NVRAM']['Add'][GUID]['boot-args']=b['NVRAM']['Add'][GUID]['boot-args']
assert expected==b,'More than boot-args changed'
for root in [TASK/'01-安装前备份'/'当前ESP-H',Path(r'E:\三系统安全备份-20261206-1815\Desktop\三系统安装准备-2026-12-06\01-安装前备份\当前ESP-H')]:
 assert sha((root/'EFI'/'OC'/'config.plist').read_bytes())==OLD,'Independent original backup missing'
# The ZIP/validator are from the previously independently pinned Dortania build.
z=WORK/'agent-efi'/'OpenCore-1.0.9-DEBUG.zip'
assert sha(z.read_bytes())=='67c6e84c9a548718830a728b96e5bd5f9f83a6c67251783220707a34812f7cfa'
validator=OUT/'ocvalidate.exe'
with zipfile.ZipFile(z)as t:
 names=[n for n in t.namelist()if n.lower().endswith('/win32/ocvalidate.exe')or n.lower().endswith('/win32/ocvalidate/ocvalidate.exe')]
 if not names:names=[n for n in t.namelist()if n.lower().endswith('/ocvalidate.exe')]
 assert len(names)==1,names
 data=t.read(names[0]);assert sha(data)=='a7cc577a8a83d5cee05071925d89897a3cf6a17e477caa8d49d2f1ca5f1a7b98'
 if validator.exists():assert validator.read_bytes()==data
 else:validator.write_bytes(data)
for name,data in [('config-before.plist',original),('config-bootargs-fixed.plist',candidate)]:
 f=OUT/name
 if f.exists():assert f.read_bytes()==data
 else:f.write_bytes(data)
with (OUT/'ocvalidate-candidate.txt').open('w')as log:
 ec=subprocess.run([str(validator),str(OUT/'config-bootargs-fixed.plist')],stdout=log,stderr=subprocess.STDOUT).returncode
assert ec==0,'Candidate ocvalidate failed'
protected=[Path(r'H:\EFI\Microsoft\Boot\bootmgfw.efi'),Path(r'H:\EFI\ubuntu\grubx64.efi'),Path(r'H:\EFI\ubuntu\grub.cfg'),Path(r'H:\EFI\OC\OpenCore.efi')]
before={str(p):sha(p.read_bytes())for p in protected}
# Write one verified field correction only. Temporary and final paths are fixed to the reviewed ESP OC directory.
stage=Path(r'H:\EFI\OC\config.triboot-verified.tmp')
assert stage.parent==ESP.parent and not stage.exists() and str(ESP)==r'H:\EFI\OC\config.plist'
with stage.open('xb')as f:f.write(candidate);f.flush();os.fsync(f.fileno())
assert sha(stage.read_bytes())==NEW
assert sha(ESP.read_bytes())==OLD
os.replace(stage,ESP)
try:
 assert sha(ESP.read_bytes())==NEW
 with (OUT/'ocvalidate-deployed.txt').open('w')as log:
  ec=subprocess.run([str(validator),str(ESP)],stdout=log,stderr=subprocess.STDOUT).returncode
 assert ec==0,'Deployed ocvalidate failed'
 assert before=={str(p):sha(p.read_bytes())for p in protected},'Other loader bytes changed'
except Exception:
 assert str(ESP)==r'H:\EFI\OC\config.plist'
 ESP.write_bytes(original)
 assert sha(ESP.read_bytes())==OLD
 raise
report={'completedAt':datetime.now().astimezone().isoformat(),'target':str(ESP),'originalSHA256':OLD,'deployedSHA256':NEW,'changedLeaf':'/NVRAM/Add/'+GUID+'/boot-args','addedLiteralParameters':['-v','debug=0x100','keepsyms=1','-vi2c-force-polling','ctrsmt=full','itlwm_he=1'],'otherLoaderHashesUnchanged':before,'ocvalidateExitCode':ec,'firmwareModified':False,'rebooted':False,'recoveryCandidateDeployed':False,'runtimeTested':False}
(OUT/'deployment-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(report,ensure_ascii=False,indent=2))
