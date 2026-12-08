from pathlib import Path
import struct,json
from compression import zstd
from ext4ro import Ext4RO
OUT=Path(__file__).resolve().parent
raw=(OUT/'maintenance-stage/initrd-original.img').read_bytes()
start=raw.index(b'\x28\xb5\x2f\xfd',92000)
data=zstd.decompress(raw[start:]);pos=0;members={}
while pos<len(data):
    while pos<len(data) and data[pos]==0:pos+=1
    if pos==len(data):break
    assert data[pos:pos+6] in [b'070701',b'070702']
    nums=[int(data[pos+6+i*8:pos+14+i*8],16) for i in range(13)]
    name=data[pos+110:pos+110+nums[11]-1].decode();begin=(pos+110+nums[11]+3)//4*4;end=begin+nums[6]
    members[name.lstrip('./')]=(nums[1],data[begin:end]);pos=(end+3)//4*4
for name in ['usr/lib/systemd/system/systemd-udevd.service','usr/lib/systemd/system/systemd-udev-trigger.service','usr/lib/systemd/system/systemd-udev-settle.service','usr/lib/systemd/system/initrd.target','usr/lib/systemd/system/sysinit.target','usr/lib/systemd/system/initrd-root-device.target','usr/lib/systemd/system/dracut-pre-udev.service']:
    if name in members:(OUT/('initrd-unit-'+Path(name).name)).write_bytes(members[name][1])
fs=Ext4RO(r'\\.\PhysicalDrive1',941429358592,82778783744)
for name in ['/usr/bin/dracut','/usr/sbin/update-initramfs','/etc/modprobe.d/nvidia-graphics-drivers-kms.conf']:
    try:(OUT/('native'+name.replace('/','-'))).write_bytes(fs.file(name))
    except FileNotFoundError:pass
status=fs.file('/var/lib/dpkg/status').decode();pkgs=[]
for para in status.split('\n\n'):
    d=dict(line.split(': ',1) for line in para.splitlines() if ': ' in line and not line.startswith(' '))
    if any(s in d.get('Package','') for s in ['dracut','initramfs','busybox','ntfs-3g','efibootmgr']):pkgs.append({k:d.get(k) for k in ['Package','Status','Version']})
print(json.dumps({'availableTools':pkgs,'targetRelatedUnits':[n for n in members if n.startswith('usr/lib/systemd/system/') and any(x in n for x in ['udev','modul','initrd'])],'links':{n:members[n][1].decode(errors='replace') for n in ['init','bin','sbin','lib','lib64','usr/bin/sh'] if n in members}},indent=2))
