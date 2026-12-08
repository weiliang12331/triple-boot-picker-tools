from pathlib import Path
import sys,json,struct,uuid,hashlib
from ext4ro import Ext4RO


def validate_boot_chain(fs,cfg,esp,payload):
 # Match the exact loader bytes copied by maintenance-stage/migrate.sh.
 efi_hashes={}
 for name in ['shimx64.efi','grubx64.efi','mmx64.efi','BOOTX64.CSV']:
  expected=(payload/'installed-efi'/name).read_bytes()
  actual=(esp/'EFI'/'ubuntu'/name).read_bytes()
  assert expected and actual==expected,f'Shared Ubuntu EFI differs from installed-efi: {name}'
  efi_hashes[name]=hashlib.sha256(actual).hexdigest()
 stub=('search.fs_uuid '+cfg['TARGET_FS_UUID']+' root\n'
       'set prefix=($root)/boot/grub\nconfigfile $prefix/grub.cfg\n').encode('ascii')
 assert (esp/'EFI'/'ubuntu'/'grub.cfg').read_bytes()==stub,'Shared Ubuntu GRUB stub differs from exact target stub'

 next_entry='gnulinux-simple-'+cfg['TARGET_FS_UUID']
 grubenv=fs.file('/boot/grub/grubenv')
 assert grubenv.startswith(b'# GRUB Environment Block\n'),'Invalid GRUB environment block header'
 assert [line for line in grubenv.splitlines() if line.startswith(b'next_entry=')]==[
  ('next_entry='+next_entry).encode('ascii')],'GRUB next_entry is absent, duplicated, or not the migrated target'

 service_path='/etc/systemd/system/triboot-firstboot.service'
 service=fs.file(service_path)
 assert service and service==(payload/'triboot-firstboot.service').read_bytes(),'Installed firstboot service differs from staged service'
 # Ext4RO.file follows relative and absolute links; compare enabled content,
 # without assuming an inode type, link spelling, or default.target location.
 assert fs.file('/etc/systemd/system/graphical.target.wants/triboot-firstboot.service')==service,'Enabled graphical firstboot service differs from installed service'

 report=json.loads((esp/'EFI'/'triboot-auto'/'target-configuration.json').read_text('utf-8'))
 for key,value in [('targetFSUUID',cfg['TARGET_FS_UUID']),
                   ('targetPARTUUID',cfg['TARGET_PARTUUID']),
                   ('sharedESPPARTUUID',cfg['ESP_PARTUUID']),
                   ('kernel',cfg['KERNEL_VERSION'])]:
  assert report[key]==value,f'Target configuration report identity mismatch: {key}'
 records=report['files']
 assert isinstance(records,list),'Target configuration report files must be a list'
 boot_files={}
 kernel='/boot/vmlinuz-'+cfg['KERNEL_VERSION']
 initrd='/boot/initrd.img-'+cfg['KERNEL_VERSION']
 for path in [kernel,initrd]:
  data=fs.file(path)
  assert data,f'Boot file is empty: {path}'
  matches=[row for row in records if row['path']==path]
  # finalize-target.sh records the rebuilt initrd, but currently no kernel
  # image hash. Verify a kernel record if supplied; never invent its baseline.
  assert len(matches)<=1,f'Duplicate boot-file report record: {path}'
  if path==initrd:assert matches,f'Missing initrd report record: {path}'
  digest=hashlib.sha256(data).hexdigest()
  if matches:
   assert matches[0]['bytes']==len(data),f'Boot-file size differs from target configuration report: {path}'
   assert matches[0]['sha256']==digest,f'Boot-file hash differs from target configuration report: {path}'
  boot_files[path]={'bytes':len(data),'sha256':digest,'configurationReportHashVerified':bool(matches)}
 return {'sharedUbuntuEFIHashes':efi_hashes,'sharedGrubStubMatches':True,
         'grubenvNextEntry':next_entry,'firstbootGraphicalServiceMatches':True,
         'configurationReportIdentityMatches':True,'bootFiles':boot_files}


OUT=Path(__file__).resolve().parent
cfg=json.loads((OUT/'migration-config.json').read_text('utf-8'))
device=sys.argv[1]
with open(device,'rb',buffering=0) as f:
 f.seek(512);header=f.read(512)
 assert header[:8]==b'EFI PART' and str(uuid.UUID(bytes_le=header[56:72]))==cfg['HYV_DISK_GUID']
fs=Ext4RO(device,755774070784,161061273600)
assert fs.fs_uuid==cfg['TARGET_FS_UUID']
blocks=struct.unpack_from('<I',fs.sb,4)[0]
if fs.incompat&0x80:blocks|=struct.unpack_from('<I',fs.sb,336)[0]<<32
assert 161061273600-4*1024**2<=blocks*fs.bs<=161061273600
fstab=fs.file('/etc/fstab').decode();grub=fs.file('/boot/grub/grub.cfg').decode()
assert cfg['TARGET_FS_UUID'] in fstab and cfg['SOURCE_FS_UUID'] not in fstab
assert cfg['ESP_UUID'] in fstab and cfg['OLD_ESP_UUID'] not in fstab
assert 'root=UUID='+cfg['TARGET_FS_UUID'] in grub and 'triboot-windows' in grub and 'triboot-macos' in grub
assert fs.file('/opt/triboot-auto/config.env').decode().find(cfg['TOKEN'])>=0
assert fs.file('/etc/triboot-auto.enabled').decode().strip()==cfg['TOKEN']
status=fs.file('/var/lib/dpkg/status').decode()
for name in ['nvidia-driver-620-open','linux-image-7.0.0-44-generic','linux-modules-nvidia-620-open-7.0.0-44-generic']:
 para=next(p for p in status.split('\n\n') if p.startswith('Package: '+name+'\n'))
 assert 'Status: install ok installed' in para
r={'valid':True,'targetFSUUID':fs.fs_uuid,'filesystemBytes':blocks*fs.bs,'targetPARTUUID':cfg['TARGET_PARTUUID'],'installed620OpenRetained':True,'fstabAndMenuMatch':True}
esp=Path('\\\\?\\Volume{'+cfg['ESP_PARTUUID']+'}\\')
r.update(validate_boot_chain(fs,cfg,esp,OUT/'maintenance-stage'/'payload'))
(OUT/'target-readback-latest.json').write_text(json.dumps(r,indent=2),encoding='utf-8')
print(json.dumps(r))
