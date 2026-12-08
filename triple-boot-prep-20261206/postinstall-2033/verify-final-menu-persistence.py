"""Verify the generated menu and its persistent sources without modifying Linux."""
from pathlib import Path
from datetime import datetime
import hashlib,json,re
from ext4ro import Ext4RO
root=Path(__file__).resolve().parent
out=root/'boot-final-20261207'
report_path=out/'menu-persistence-verification.json'
assert not report_path.exists(), 'Read existing final menu review instead of overwriting it'
cfg=json.loads((root/'migration-config.json').read_text('utf-8-sig'))
fs=Ext4RO(r'\\.\PhysicalDrive1',755774070784,161061273600)
assert fs.fs_uuid==cfg['TARGET_FS_UUID']
data={}
for folder in ['/etc/default/grub.d','/etc/grub.d']:
    for item in fs.listing(folder):
        if folder.endswith('grub.d') and folder.startswith('/etc/default'):
            if item['name'].endswith('.cfg'):data[folder+'/'+item['name']]=fs.file(folder+'/'+item['name'])
        elif item['name']=='06_triboot':data[folder+'/'+item['name']]=fs.file(folder+'/'+item['name'])
settings='\n'.join(v.decode() for k,v in data.items() if k.startswith('/etc/default'))
assert re.search(r'^GRUB_DEFAULT=[\"\']?triboot-windows[\"\']?\s*$',settings,re.M)
assert re.search(r'^GRUB_TIMEOUT_STYLE=[\"\']?menu[\"\']?\s*$',settings,re.M)
assert re.search(r'^GRUB_TIMEOUT=[\"\']?8[\"\']?\s*$',settings,re.M)
assert '/boot/grub/themes/triboot/theme.txt' in settings
custom=data['/etc/grub.d/06_triboot'].decode()
assert all(x in custom for x in ['triboot-windows','triboot-macos',cfg['ESP_UUID'],'/EFI/Microsoft/Boot/bootmgfw.efi','/EFI/OC/OpenCore.efi'])
generated=fs.file('/boot/grub/grub.cfg')
assert generated==(out/'current__boot__grub__grub.cfg').read_bytes(), 'Generated menu changed during firmware-only operation'
env={}
for line in fs.file('/boot/grub/grubenv').decode().splitlines():
    if line.startswith(('next_entry=','recordfail=','saved_entry=','boot_success=')):
        key,value=line.split('=',1);env[key]=value
assert not env.get('next_entry') and env.get('recordfail','') not in ['1','true']
extra=False
try:
    extra_data=fs.file('/boot/grub/custom.cfg')
    extra=bool(extra_data.strip())
    if extra:data['/boot/grub/custom.cfg']=extra_data
except FileNotFoundError:pass
assert not extra, 'Unexpected custom.cfg may override the reviewed menu'
report={'verifiedAt':datetime.now().astimezone().isoformat(),'readOnlyLinux':True,'persistentMenuDropinsMatch':True,'persistentWindowsAndOpenCoreEntriesMatch':True,'generatedMenuUnchangedAfterFirmwareFix':True,'normalTimeoutSeconds':8,'normalDefault':'Windows','recordfailHandling':'Generated GRUB may show 30 seconds after a failed boot; normal 8-second menu verified','grubEnvironment':env,'unexpectedCustomCfg':extra,'sourceFiles':[{'path':p,'bytes':len(v),'sha256':hashlib.sha256(v).hexdigest()} for p,v in data.items()],'unverified':['Physical menu appearance after this firmware-order change','Current macOS desktop and driver/Metal/network','Application GUI windows and model-account usage']}
for p,v in data.items():(out/('persistent'+p.replace('/','__'))).write_bytes(v)
report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
fs.handle.close()
print(json.dumps(report,ensure_ascii=True,indent=2))
