from pathlib import Path
import json,struct,hashlib,shutil
from ext4ro import Ext4RO
OUT=Path(__file__).resolve().parent;STAGE=OUT/'maintenance-stage'
fs=Ext4RO(r'\\.\PhysicalDrive1',941429358592,82778783744)
blob=fs.file('/usr/bin/busybox')
assert blob[:5]==b'\x7fELF\x02'
# Verify static busybox has no PT_INTERP or PT_DYNAMIC before use.
phoff=struct.unpack_from('<Q',blob,32)[0];sz,num=struct.unpack_from('<HH',blob,54)
assert not any(struct.unpack_from('<I',blob,phoff+i*sz)[0] in [2,3] for i in range(num)),'Busybox is not static'
(STAGE/'busybox').write_bytes(blob)
modulebase='/usr/lib/modules/7.0.0-44-generic/'
dep=fs.file(modulebase+'modules.dep').decode()
selected=set()
for line in dep.splitlines():
    name,*dependencies=line.replace(':','').split()
    if any(x in name for x in ['/fs/fat/','/fs/nls/nls_cp437.','/fs/nls/nls_iso8859-1.']):
        selected.add(name);selected.update(dependencies)
for name in selected:
    target=STAGE/'extra-root/usr/lib/modules/7.0.0-44-generic'/name
    target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(fs.file(modulebase+name))
for name in ['modules.builtin','modules.builtin.modinfo']:
    target=STAGE/'extra-root/usr/lib/modules/7.0.0-44-generic'/name
    target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(fs.file(modulebase+name))
PAY=STAGE/'payload';PAY.mkdir(exist_ok=True)
for name in ['grubx64.efi','shimx64.efi','mmx64.efi','BOOTX64.CSV']:
    blob=Path('\\\\?\\Volume{7530eae6-07ad-4ce8-b1fe-0777655de02e}\\EFI\\ubuntu\\'+name).read_bytes()
    dst=PAY/'installed-efi'/name;dst.parent.mkdir(exist_ok=True);dst.write_bytes(blob)
TASK=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06')
shutil.copytree(TASK/'04-现场执行包/boot-theme',PAY/'boot-theme',dirs_exist_ok=True)
shutil.copy2(TASK/'04-现场执行包/boot-theme.sha256',PAY/'boot-theme.sha256')
print(json.dumps({'staticBusyboxBytes':len((STAGE/'busybox').read_bytes()),'extraKernelModules':sorted(selected),'payloadDirectory':str(PAY)},ensure_ascii=False,indent=2))
