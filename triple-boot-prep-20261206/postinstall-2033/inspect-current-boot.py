"""Read current native Ubuntu boot menu after the user returned to Windows."""
from pathlib import Path
from datetime import datetime
import json, hashlib, re, struct, uuid, zlib
from ext4ro import Ext4RO
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'boot-final-20261207'
assert not OUT.exists(), 'Inspect existing final-boot evidence instead of overwriting it'
CFG=json.loads((ROOT/'migration-config.json').read_text('utf-8-sig'))
ESP=Path('H:/')
fs=Ext4RO(r'\\.\PhysicalDrive1',755774070784,161061273600)
assert fs.fs_uuid==CFG['TARGET_FS_UUID']
def read_gpt(device, expected_guid):
    with open(device,'rb',buffering=0) as handle:
        def get_header(lba):
            handle.seek(lba*512);h=handle.read(512)
            assert h[:8]==b'EFI PART'
            length,crc=struct.unpack_from('<II',h,12)
            assert 92<=length<=512
            check=bytearray(h[:length]);check[16:20]=b'\0'*4
            assert zlib.crc32(check)&0xffffffff==crc
            current,other,first,last=struct.unpack_from('<QQQQ',h,24)
            assert current==lba and str(uuid.UUID(bytes_le=h[56:72]))==expected_guid
            table,count,size,tablecrc=struct.unpack_from('<QIII',h,72)
            assert count==128 and size==128
            handle.seek(table*512);data=handle.read(count*size)
            assert len(data)==count*size and zlib.crc32(data)&0xffffffff==tablecrc
            return current,other,first,last,data
        p=get_header(1);b=get_header(p[1])
        assert b[1]==1 and p[2:]==b[2:]
        rows=[]
        for offset in range(0,len(p[4]),128):
            entry=p[4][offset:offset+128]
            if entry[:16]==b'\0'*16:continue
            start,end=struct.unpack_from('<QQ',entry,32)
            assert p[2]<=start<=end<=p[3]
            rows.append({'guid':str(uuid.UUID(bytes_le=entry[16:32])),'type':str(uuid.UUID(bytes_le=entry[:16])),'offset':start*512,'bytes':(end-start+1)*512})
        return {'diskGUID':expected_guid,'primaryAndBackupCRCMatch':True,'partitions':rows}
report={'observedAt':datetime.now().astimezone().isoformat(),'readOnlySources':True,'rawDisks':{'HYV':read_gpt(r'\\.\PhysicalDrive1',CFG['HYV_DISK_GUID']),'YMTC':read_gpt(r'\\.\PhysicalDrive0',CFG['YMTC_DISK_GUID'])}}
prior=json.loads((ROOT/'postrestore-audit-20261207/audit.json').read_text('utf-8-sig'))
for label,number in [('HYV','1'),('YMTC','0')]:
    actual={r['guid']:[r['offset'],r['bytes'],r['type']] for r in report['rawDisks'][label]['partitions']}
    assert actual==prior['GPT'][number]['partitions'], 'Layout changed since successful postrestore audit'
snapshots={}
for path in ['/boot/grub/grub.cfg','/boot/grub/grubenv','/etc/fstab','/etc/default/grub','/etc/grub.d/06_triboot']:
    snapshots[path]=fs.file(path)
grub=snapshots['/boot/grub/grub.cfg'].decode()
assert CFG['SOURCE_FS_UUID'] not in snapshots['/etc/fstab'].decode()
assert CFG['OLD_ESP_UUID'] not in snapshots['/etc/fstab'].decode()
report['menuEntries']=re.findall(r"^menuentry\s+['\"]([^'\"]+)",grub,re.M)
assert re.search(r'set default=[\"\']triboot-windows[\"\']',grub)
assert 'set timeout_style=menu' in grub and 'set timeout=8' in grub
report['normalMenu']={'visible':True,'timeoutSeconds':8,'defaultEntry':'triboot-windows'}
report['grubEnvironment']={}
for line in snapshots['/boot/grub/grubenv'].decode().splitlines():
    if line.startswith(('next_entry=','saved_entry=','recordfail=','boot_success=')):
        key,value=line.split('=',1);report['grubEnvironment'][key]=value
assert not report['grubEnvironment'].get('next_entry'), 'Unexpected remaining one-time GRUB selection'
for marker,loader in [('triboot-windows','/EFI/Microsoft/Boot/bootmgfw.efi'),('triboot-macos','/EFI/OC/OpenCore.efi')]:
    stanza=re.search(r'^menuentry[^\n]*'+marker+r'[^\n]*\n(.*?)^}',grub,re.M|re.S)
    assert stanza and loader in stanza[1] and CFG['ESP_UUID'] in stanza[1]
    assert (ESP/loader.lstrip('/')).is_file()
assert 'gnulinux-simple-'+CFG['TARGET_FS_UUID'] in grub and 'root=UUID='+CFG['TARGET_FS_UUID'] in grub
report['allThreeMenuTargetsMatch']=True
report['protectedEFI']=[]
for record in prior['protectedEFI']:
    p=Path(record['path']);digest=hashlib.sha256(p.read_bytes()).hexdigest()
    assert digest==record['sha256']
    report['protectedEFI'].append({'path':str(p),'sha256':digest,'unchanged':True})
report['ubuntuLoaders']=[]
for name in ['shimx64.efi','grubx64.efi','mmx64.efi']:
    p=ESP/'EFI/ubuntu'/name;source=ROOT/'maintenance-stage/payload/installed-efi'/name
    assert p.read_bytes()==source.read_bytes()
    report['ubuntuLoaders'].append({'name':name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'matchesInstalledLoader':True})
report['themeFiles']=[]
for path in ['/boot/grub/themes/triboot/theme.txt','/boot/grub/themes/triboot/triboot28.pf2','/boot/grub/themes/triboot/triboot36.pf2']:
    data=fs.file(path);assert data
    report['themeFiles'].append({'path':path,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
report['ubuntuEvidenceFolders']=[r['name'] for r in fs.listing('/home/xf') if r['name'].startswith('三系统现场验收-')]
report['desktopFolders']=[r['name'] for r in fs.listing('/home/xf') if r['name'] in ['Desktop','桌面','.config']]
report['userReturnFromUbuntu']='Reported by user; exact GUI/window/model acceptance not assumed'
fs.handle.close()
OUT.mkdir()
for path,data in snapshots.items():(OUT/('current'+path.replace('/','__'))).write_bytes(data)
(OUT/'current-boot-inspection.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in ['rawDisks','menuEntries']},ensure_ascii=True,indent=2))
