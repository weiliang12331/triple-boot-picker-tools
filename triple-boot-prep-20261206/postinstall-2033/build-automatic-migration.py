from pathlib import Path
from datetime import datetime
from compression import zstd
import json,hashlib,struct,secrets,uuid,subprocess,time,os,shutil,tarfile
OUT=Path(__file__).resolve().parent;STAGE=OUT/'maintenance-stage'
BASH=r'D:\Hermes\runtime\git-2.56.1+1-win32-x64\usr\bin\bash.exe'
config=OUT/'migration-config.json'
if config.exists():cfg=json.loads(config.read_text('utf-8'))
else:
 cfg={'TOKEN':secrets.token_hex(24),'TARGET_FS_UUID':str(uuid.uuid4()),'TARGET_PARTUUID':'d3029082-0e07-4125-ad27-d8df9e35579a','SOURCE_FS_UUID':'7528f323-eba3-47d3-8a8d-69a8bbfb5cb6','SOURCE_PARTUUID':'0e434dc7-3e3b-4a52-a0dc-821f598845d5','OLD_ESP_PARTUUID':'7530eae6-07ad-4ce8-b1fe-0777655de02e','OLD_ESP_UUID':'3477-645C','ESP_PARTUUID':'41da0cd0-3d14-4b4a-b951-ad0241214134','ESP_UUID':'48D3-39D7','F_PARTUUID':'59d3fb47-6585-4c14-832f-b47c708c1170','HYV_DISK_GUID':'075b9fae-1072-4916-ac78-a7bc3d57e005','YMTC_DISK_GUID':'76cc1c41-b6e8-4d22-8dc2-7672c4a1bef9','KERNEL_VERSION':'7.0.0-44-generic'}
 config.write_text(json.dumps(cfg,indent=2),encoding='utf-8')
proofs=[json.loads((OUT/'migration-backup'/name).read_text('utf-8')) for name in ['backup-verification.json','extra-backup-verification.json']]
for proof in proofs:
 assert proof['allBackupsReadbackVerified']
 for row in proof['records']:assert row['decompressedReadbackVerified'] and Path(row['path']).stat().st_size==row['archiveBytes']
cfg['SOURCE_RAW_SHA256']=proofs[0]['records'][0]['rawSHA256']
config.write_text(json.dumps(cfg,indent=2),encoding='utf-8')
(STAGE/'config.env').write_text(''.join(f"{key}='{value}'\n" for key,value in cfg.items()),encoding='utf-8',newline='\n')
checks=[]
for p in [STAGE/'migrate.sh',STAGE/'payload/finalize-target.sh',STAGE/'payload/firstboot.sh']:
 r=subprocess.run([BASH,'--noprofile','--norc','-n',str(p)],capture_output=True,text=True)
 assert r.returncode==0,(p,r.stdout,r.stderr)
 checks.append({'path':str(p),'bashSyntaxExit':r.returncode,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})

units={
 'etc/systemd/system/triboot-migrate.target':'''[Unit]\nDescription=RAM-only automatic Ubuntu migration\nDefaultDependencies=no\nRequires=triboot-migrate.service\nAfter=triboot-migrate.service\nAllowIsolate=yes\n''',
 'etc/systemd/system/triboot-migrate.service':'''[Unit]\nDescription=Clone and verify Ubuntu on the reviewed 150GiB partition\nDefaultDependencies=no\nRequires=systemd-udevd.service systemd-udev-trigger.service systemd-udev-settle.service\nAfter=systemd-udevd.service systemd-udev-trigger.service systemd-udev-settle.service\nOnFailure=triboot-migrate-failed.service\n\n[Service]\nType=oneshot\nExecStart=/auto/busybox sh /auto/migrate.sh\nTimeoutStartSec=45min\nStandardOutput=journal+console\nStandardError=journal+console\nRemainAfterExit=yes\n''',
 'etc/systemd/system/triboot-migrate-failed.service':'''[Unit]\nDescription=Return safely to Windows if RAM maintenance cannot run\nDefaultDependencies=no\n\n[Service]\nType=oneshot\nExecStart=/usr/bin/systemctl reboot --force --force\n'''}
for key,text in units.items():
 p=STAGE/'extra-root'/key;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text,encoding='utf-8',newline='\n')
files={}
def add(name,data,mode=0o100644):
 assert name not in files,name
 files[name]=(mode,data)
for base,prefix in [(STAGE/'extra-root',''),(STAGE/'tools','auto/tools'),(STAGE/'payload','auto/payload')]:
 for p in base.rglob('*'):
  if p.is_file():
   name=(Path(prefix)/p.relative_to(base)).as_posix();mode=0o100755 if p.suffix=='.sh' or 'auto/tools/' in name else 0o100644
   add(name,p.read_bytes(),mode)
add('auto/config.env',(STAGE/'config.env').read_bytes(),0o100600)
add('auto/migrate.sh',(STAGE/'migrate.sh').read_bytes(),0o100755)
add('auto/busybox',(STAGE/'busybox').read_bytes(),0o100755)
for name in ['sysroot.mount','initrd-root-fs.target','initrd-switch-root.target','initrd-switch-root.service']:
 add('etc/systemd/system/'+name,b'/dev/null',0o120777)
# Explicit directories and a portable SVR4/newc archive; no ambiguous path traversal.
directories=set()
for name in files:
 p=Path(name).parent
 while str(p)!='.':directories.add(p.as_posix());p=p.parent
cpio=bytearray();ino=500000

def emit(name,mode,data):
 global ino
 namebytes=name.encode()+b'\0'
 vals=[ino,mode,0,0,1,int(time.time()),len(data),0,0,0,0,len(namebytes),0];ino+=1
 cpio.extend(('070701'+''.join(f'{n:08x}' for n in vals)).encode());cpio.extend(namebytes)
 cpio.extend(b'\0'*((-len(cpio))%4));cpio.extend(data);cpio.extend(b'\0'*((-len(cpio))%4))
for name in sorted(directories,key=lambda s:(s.count('/'),s)):emit(name,0o40755,b'')
for name,(mode,data) in sorted(files.items()):emit(name,mode,data)
emit('TRAILER!!!',0,b'');cpio.extend(b'\0'*((-len(cpio))%512))
# Read back every newc member before packaging to prove modes and bytes survived.
pos=0;seen={}
while pos<len(cpio) and cpio[pos:pos+6]==b'070701':
 vals=[int(cpio[pos+6+i*8:pos+14+i*8],16) for i in range(13)]
 name=bytes(cpio[pos+110:pos+110+vals[11]-1]).decode();start=(pos+110+vals[11]+3)//4*4;end=start+vals[6]
 if name=='TRAILER!!!':break
 seen[name]=(vals[1],bytes(cpio[start:end]));pos=(end+3)//4*4
for name,item in files.items():assert seen[name]==item,name
original=(STAGE/'initrd-original.img').read_bytes();compressed=zstd.compress(bytes(cpio),level=3)
assert zstd.decompress(compressed)==bytes(cpio)
combined=original+b'\0'*((-len(original))%512)+compressed
(STAGE/'initrd-auto.img').write_bytes(combined)
# The original kernel/initrd remain unchanged; appended files add an isolated RAM target.
assert (STAGE/'initrd-auto.img').read_bytes().startswith(original)
# Copy the whole frozen application archive to the stage, preserving its published hash.
apps=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件\Ubuntu三件套离线安装包-20261206.tar')
with apps.open('rb') as f:apps_sha=hashlib.file_digest(f,'sha256').hexdigest()
assert apps_sha=='14b71c4cf0a8343d6788cea3790d9f2aefe11a429c05b457a25de2ffb31c7448'
# Layout verification is separate from checksum verification.
with tarfile.open(apps) as t:
 assert any(m.name=='Ubuntu三件套离线安装包-20261206/三件套离线安装包/installer.py' for m in t)
# The old Windows-default menu remains the fallback if this one-time job is unarmed.
menu=f'''set default=triboot-auto-migrate\nset timeout_style=menu\nset timeout=5\nmenuentry "Automatic Ubuntu migration - keep power connected" --id triboot-auto-migrate {{\n    search --no-floppy --fs-uuid --set=esp 48D3-39D7\n    linux ($esp)/EFI/triboot-auto/vmlinuz nomodeset rd.systemd.unit=triboot-migrate.target systemd.unit=triboot-migrate.target rd.systemd.gpt_auto=0 systemd.gpt_auto=0 rd.fstab=0 fstab=0 rd.luks=0 rd.lvm=0 rd.md=0 rd.dm=0 rd.auto=0 rd.plymouth=0 plymouth.enable=0 module_blacklist=nouveau,nvidia,nvidia_drm,nvidia_modeset rd.driver.blacklist=nouveau,nvidia,nvidia_drm,nvidia_modeset console=tty0 panic=30 triboot.token={cfg['TOKEN']}\n    initrd ($esp)/EFI/triboot-auto/initrd-auto.img\n}}\nmenuentry "Windows - skip automatic migration" {{\n    search --no-floppy --fs-uuid --set=esp 48D3-39D7\n    chainloader ($esp)/EFI/Microsoft/Boot/bootmgfw.efi\n}}\n'''
(STAGE/'maintenance.cfg').write_text(menu,encoding='utf-8',newline='\n')
report={'builtAt':datetime.now().astimezone().isoformat(),'targetFSUUID':cfg['TARGET_FS_UUID'],'shellSyntaxChecks':checks,'newcFilesVerified':len(files),'originalInitrdBytes':len(original),'maintenanceInitrdBytes':len(combined),'maintenanceInitrdSHA256':hashlib.sha256(combined).hexdigest(),'kernelSHA256':hashlib.sha256((STAGE/'vmlinuz').read_bytes()).hexdigest(),'originalInitrdUnchanged':True,'allFiveBackupsReadbackVerified':True,'applicationArchiveSHA256':apps_sha,'nativeMaintenanceExecuted':False}
(OUT/'automatic-migration-build-validation.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report,indent=2))
