"""Independent raw read-only GPT, boot menu and protected EFI audit after restoration."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import json, struct, uuid, hashlib, zlib, re
from ext4ro import Ext4RO
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'postrestore-audit-20261207'
assert not OUT.exists(), 'Existing postrestore audit must be read; do not overwrite evidence'
CFG=json.loads((ROOT/'migration-config.json').read_text('utf-8-sig'))
TOTAL=1024209543168
EXPECTED={
 1:{'disk':CFG['HYV_DISK_GUID'],'parts':{
  '09724ac5-5921-4648-9380-0e722455c80a':(20480,755774050304,'ebd0a0a2-b9e5-4433-87c0-68b6b72699c7'),
  CFG['TARGET_PARTUUID']:(755774070784,161061273600,'0fc63daf-8483-4772-8e79-3d69d8477de4'),
  CFG['F_PARTUUID']:(916835344384,107374181888,'ebd0a0a2-b9e5-4433-87c0-68b6b72699c7')}},
 0:{'disk':CFG['YMTC_DISK_GUID'],'parts':{
  CFG['ESP_PARTUUID']:(20480,4089446400,'c12a7328-f81f-11d2-ba4b-00a0c93ec93b'),
  '7ce6909d-d94b-47a4-8052-2d65cbccb4fb':(4089466880,16777216,'e3c9e316-0b5c-4db8-817d-f92df00215ae'),
  'e518b15c-2263-47ae-8672-2e2ef872034a':(4106244096,314754613248,'ebd0a0a2-b9e5-4433-87c0-68b6b72699c7'),
  '88568da5-4fb9-4609-a35f-55b74258321d':(318860857344,543343341568,'ebd0a0a2-b9e5-4433-87c0-68b6b72699c7'),
  '7ca336d0-9632-4dd4-b012-1fe1ef5dbf2d':(862204198912,162005323776,'7c3457ef-0000-11aa-aa11-00306543ecac')}}
}

def read_gpt(number, expected):
    with open(r'\\.\PhysicalDrive'+str(number),'rb',buffering=0) as stream:
        def read_at(offset,size):
            stream.seek(offset);data=stream.read(size);assert len(data)==size;return data
        def header(lba):
            data=read_at(lba*512,512)
            assert data[:8]==b'EFI PART'
            size,stored=struct.unpack_from('<II',data,12)
            assert 92<=size<=512
            check=bytearray(data[:size]);check[16:20]=b'\0'*4
            assert zlib.crc32(check)&0xffffffff==stored
            current,alternate,first,last=struct.unpack_from('<QQQQ',data,24)
            assert current==lba and str(uuid.UUID(bytes_le=data[56:72]))==expected['disk']
            table_lba,count,entry_size,table_crc=struct.unpack_from('<QIII',data,72)
            assert count==128 and entry_size==128
            table=read_at(table_lba*512,count*entry_size)
            assert zlib.crc32(table)&0xffffffff==table_crc
            return {'current':current,'alternate':alternate,'first':first,'last':last},table
        primary,entries=header(1)
        backup,backup_entries=header(TOTAL//512-1)
        assert primary['alternate']==backup['current'] and backup['alternate']==1
        assert entries==backup_entries and primary['first']==backup['first'] and primary['last']==backup['last']
        actual={}
        for offset in range(0,len(entries),128):
            entry=entries[offset:offset+128]
            if entry[:16]==b'\0'*16:continue
            start,end=struct.unpack_from('<QQ',entry,32)
            assert primary['first']<=start<=end<=primary['last']
            guid=str(uuid.UUID(bytes_le=entry[16:32]));assert guid not in actual
            actual[guid]=(start*512,(end-start+1)*512,str(uuid.UUID(bytes_le=entry[:16])))
        assert actual==expected['parts'],(number,actual)
        ordered=sorted(actual.values())
        assert all(a[0]+a[1]<=b[0] for a,b in zip(ordered,ordered[1:]))
        return {'diskGUID':expected['disk'],'primaryAndBackupHeaderCRC':True,'primaryAndBackupEntriesCRC':True,'bothPartitionArraysMatch':True,'exactReviewedLayout':True,'partitions':actual}

report={'auditedAt':datetime.now().astimezone().isoformat(),'rawReadOnly':True,'GPT':{str(n):read_gpt(n,e) for n,e in EXPECTED.items()}}
ESP=Path('H:/')
protected=json.loads((ROOT/'protected-before.json').read_text('utf-8-sig'))
rows=[]
for rel in ['EFI/Microsoft/Boot/bootmgfw.efi','EFI/OC/OpenCore.efi','EFI/OC/config.plist']:
    p=ESP/rel
    baseline=[r for r in protected if r['Path'].replace('\\','/').casefold()==str(p).replace('\\','/').casefold()]
    assert len(baseline)==1
    digest=hashlib.sha256(p.read_bytes()).hexdigest()
    assert digest.casefold()==baseline[0]['Hash'].casefold()
    rows.append({'path':str(p),'sha256':digest,'baselineMatch':True})
report['protectedEFI']=rows
state=json.loads((ESP/'EFI/triboot-auto/state.json').read_text('utf-8-sig'))
result=json.loads((ROOT/'automatic-migration-result.json').read_text('utf-8-sig'))
assert state['phase']=='DONE' and state['appsOK'] is True and state['token']==CFG['TOKEN']
assert result==json.loads((ESP/'EFI/triboot-auto/automatic-migration-result.json').read_text('utf-8-sig'))
assert result['oldUbuntuPartitionsRemoved'] is True and result['FRestoredBytes']==107374181888 and result['finalRestartDeferred'] is True
fs=Ext4RO(r'\\.\PhysicalDrive1',755774070784,161061273600)
assert fs.fs_uuid==CFG['TARGET_FS_UUID']
contents={name:fs.file(name) for name in ['/boot/grub/grub.cfg','/etc/default/grub','/etc/grub.d/40_custom','/etc/fstab']}
try:contents['/home/xf/.config/user-dirs.dirs']=fs.file('/home/xf/.config/user-dirs.dirs')
except FileNotFoundError:report['desktopUserDirsInitialized']=False
grub=contents['/boot/grub/grub.cfg'].decode()
assert CFG['SOURCE_FS_UUID'] not in contents['/etc/fstab'].decode()
assert CFG['OLD_ESP_UUID'] not in contents['/etc/fstab'].decode()
assert 'triboot-windows' in grub and 'triboot-macos' in grub
menu={}
for marker,loader in [('triboot-windows','/EFI/Microsoft/Boot/bootmgfw.efi'),('triboot-macos','/EFI/OC/OpenCore.efi')]:
    stanza=re.search(r'^menuentry[^\n]*'+re.escape(marker)+r'[^\n]*\n(.*?)^}',grub,re.M|re.S)
    assert stanza and loader in stanza.group(1) and CFG['ESP_UUID'] in stanza.group(1),marker
    menu[marker]={'exactSharedESP':True,'loader':loader,'loaderExists':(ESP/loader.lstrip('/')).is_file()}
    assert menu[marker]['loaderExists']
users=fs.file('/etc/passwd').decode().splitlines()
xf=[row.split(':') for row in users if row.startswith('xf:')]
assert len(xf)==1 and xf[0][5]=='/home/xf'
assert fs.file('/var/lib/triboot-auto/firstboot-attempted').decode().strip()==CFG['TOKEN']
assert fs.file('/var/lib/triboot-auto/firstboot-complete').decode().strip()=='done'
report.update({'migrationState':'DONE','localAndEFIResultsIdentical':True,'nativeApplicationInstallExit':result['applicationInstallExit'],'nativeApplicationDiagnoseExit':result['applicationDiagnoseExit'],'bootMenu':menu,'existingDesktopAccount':{'name':'xf','uid':int(xf[0][2]),'gid':int(xf[0][3]),'home':xf[0][5]},'firstbootAttemptAndCompletionMarkersMatch':True,'nativeGUIVisualAcceptance':False,'macOSCurrentNativeAcceptance':False,'providerAccountConfigured':False})
report['homeDirectories']={}
for path in ['/home/xf/Desktop','/home/xf/桌面','/home/xf/.themes','/home/xf/.icons','/home/xf/.local/share/applications']:
    try:report['homeDirectories'][path]=fs.listing(path)
    except FileNotFoundError:report['homeDirectories'][path]={'exists':False}
fs.handle.close()
OUT.mkdir()
for path,data in contents.items():
    dest=OUT/('ubuntu'+path.replace('/','__'))
    dest.write_bytes(data)
(OUT/'audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k!='homeDirectories'},ensure_ascii=False,indent=2))
