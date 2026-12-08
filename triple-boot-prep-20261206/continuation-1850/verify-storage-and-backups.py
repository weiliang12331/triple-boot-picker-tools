from pathlib import Path
from datetime import datetime
import hashlib,json,struct,uuid,zlib
OUT=Path(__file__).parent
TASK=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06')
BASE=Path(r'E:\三系统安全备份-20261206-1815')
snapshot=json.loads((OUT/'storage-current.json').read_text('utf-8-sig'))
old_gpt=json.loads((TASK/'05-续接检查/gpt-validation.json').read_text('utf-8'))
def sha(data):return hashlib.sha256(data).hexdigest()
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def header(f,lba,sector):
 f.seek(lba*sector);raw=f.read(sector);assert raw[:8]==b'EFI PART'
 size,expected=struct.unpack_from('<II',raw,12);assert 92<=size<=sector
 check=bytearray(raw[:size]);check[16:20]=b'\0'*4
 assert zlib.crc32(check)&0xffffffff==expected
 this,other,first,last=struct.unpack_from('<QQQQ',raw,24)
 guid=str(uuid.UUID(bytes_le=raw[56:72]));table_lba,count,width,crc=struct.unpack_from('<QIII',raw,72)
 assert count<=4096 and 128<=width<=4096
 f.seek(table_lba*sector);entries=f.read(count*width)
 assert zlib.crc32(entries)&0xffffffff==crc
 return {'lba':this,'other':other,'guid':guid,'first':first,'last':last,'tableLBA':table_lba,'count':count,'entrySize':width},raw,entries
report={'completedAt':None,'sourceDevicesOpenedReadOnly':True,'gpt':[]}
for disk in snapshot['Disks']:
 number=disk['Number'];sector=disk['LogicalSectorSize'];size=disk['Size']
 expected=next(x for x in old_gpt if x['diskGuid']==disk['Guid'].strip('{}').lower())
 with open(r'\\.\PhysicalDrive'+str(number),'rb',buffering=0) as f:
  p,ph,pe=header(f,1,sector);b,bh,be=header(f,size//sector-1,sector)
  assert p['guid']==b['guid']==expected['diskGuid'] and pe==be and p['other']==b['lba'] and b['other']==p['lba']
  f.seek(0);mbr=f.read(sector);assert mbr[510:512]==b'\x55\xaa'
  data={'protective-mbr':mbr,'primary-header':ph,'primary-entries':pe,'backup-header':bh,'backup-entries':be}
  files=[]
  for name,content in data.items():
   saved=BASE/'GPT'/f'disk{expected["disk"]}-{name}.bin'
   assert saved.read_bytes()==content,'Current GPT differs from saved backup'
   files.append({'section':name,'bytes':len(content),'sha256':sha(content),'matchesBackup':True})
  report['gpt'].append({'diskGuid':p['guid'],'model':disk['FriendlyName'],'allCRCsValid':True,'entriesEqual':True,'savedBackupMatchesCurrent':True,'sections':files})
# The immutable file-level snapshot was fully hashed at creation; check all sizes
# and a deterministic sample now, without claiming a new full-content hash pass.
rows=[json.loads(s) for s in (BASE/'file-sha256.jsonl').read_text('utf-8').splitlines() if s]
assert len(rows)==7567
missing=[];wrong_size=[]
for row in rows:
 p=BASE/row['path']
 if not p.is_file():missing.append(row['path'])
 elif p.stat().st_size!=row['bytes']:wrong_size.append(row['path'])
assert not missing and not wrong_size
assert all(x['sourceMatches'] for x in rows)
# 64 evenly spaced records, plus one record in each backed-up top-level scope.
indices=set(round(i*(len(rows)-1)/63) for i in range(64))
for scope in sorted({x['path'].split('\\')[0] for x in rows}):
 indices.add(next(i for i,x in enumerate(rows) if x['path'].split('\\')[0]==scope))
samples=[]
for index in sorted(indices):
 row=rows[index];actual=digest(BASE/row['path']);assert actual==row['sha256']
 samples.append({'path':row['path'],'bytes':row['bytes'],'sha256':actual,'matchesSavedHash':True})
report['fileBackup']={'creationVerificationInherited':True,'files':len(rows),'bytes':sum(x['bytes'] for x in rows),'allFilesExistAndSizesMatch':True,'newContentHashSampleFiles':len(samples),'newContentHashSampleBytes':sum(x['bytes'] for x in samples),'sample':samples,'notWholeDiskOrVSS':True}
# Verify inactive APFS samples against its verified full-partition image.
apfs=json.loads((BASE/'macOS-APFS-image-verification.json').read_text('utf-8'))
assert apfs['match'] and apfs['sha256Readback']==apfs['sha256WhileReadingSource']
image=Path(apfs['path']);assert image.stat().st_size==apfs['bytes']
source_disk=next(x for x in snapshot['Disks'] if x['Guid'].strip('{}').lower()==apfs['sourceDiskGuid'])
parts=[x for x in snapshot['Partitions'] if x['Guid'] and x['Guid'].strip('{}').lower()==apfs['sourcePartUUID']]
assert len(parts)==1 and parts[0]['DiskNumber']==source_disk['Number'] and parts[0]['Offset']==apfs['offset'] and parts[0]['Size']==apfs['bytes']
chunk=4*1024**2;offsets=sorted({0,((apfs['bytes']//2)//4096)*4096,apfs['bytes']-chunk})
aps=[]
with open(r'\\.\PhysicalDrive'+str(source_disk['Number']),'rb',buffering=0) as source,image.open('rb') as backup:
 for offset in offsets:
  source.seek(apfs['offset']+offset);backup.seek(offset);a=source.read(chunk);b=backup.read(chunk)
  assert len(a)==len(b)==chunk and a==b
  if offset==0:assert a[32:36]==b'NXSB'
  aps.append({'relativeOffset':offset,'bytes':chunk,'sha256':sha(a),'sourceMatchesImage':True})
report['APFS']={'bytes':apfs['bytes'],'originalFullSourceAndReadbackSHA256':apfs['sha256Readback'],'originalFullPassAt':apfs['completedAt'],'newReadOnlySamples':aps,'newFullImageHashNotRepeated':True,'partitionIdentityMatches':True,'notWindowsImage':True}
# Key EFI copies and explicit rollback copies must match their reviewed baselines.
review=TASK/'06-macOS配置与回退';keys=[]
for name,expected in [('config-before.plist','17de5a5f57d0b1c66511a9f8d88433c855637e1105975affd16f6aed7b3682b3'),('config-bootargs-fixed.plist','c145ff43c580e320d9b9b48852022829b906c8251327ebbf8695fb53ca8cc7db'),('config-recovery-only-candidate.plist','3d95b445a18b5b839c88c2ab9444f47c6df82619e6cf7e457208949cbe9f18e9')]:
 actual=digest(review/name);assert actual==expected;keys.append({'path':str(review/name),'sha256':actual})
assert digest(Path('H:/EFI/OC/config.plist'))==keys[1]['sha256']
for rel in ['EFI/OC/OpenCore.efi','EFI/BOOT/BOOTx64.efi','EFI/ubuntu/grubx64.efi','EFI/ubuntu/grub.cfg','EFI/Microsoft/Boot/bootmgfw.efi']:
 current=Path('H:/')/rel;saved=TASK/'01-安装前备份/当前ESP-H'/rel
 assert digest(current)==digest(saved),f'Boot file changed: {rel}'
 keys.append({'relative':rel,'sha256':digest(current),'currentMatchesPreprepBackup':True})
report['EFI']=keys
# Windows media is UDF with only a minimal ISO9660 bridge. Inspect the
# separately collected 7-Zip read-only UDF listing; do not assume SOURCES is
# exposed in ISO9660, and do not mount or execute the downloaded image.
iso=Path(r'E:\三系统安装介质-20261206\Windows\Windows11-Enterprise-Evaluation-x64-zhCN.iso')
iso_saved=json.loads((iso.parent/'Windows11-RecoveryISO-SHA256.json').read_text('utf-8-sig'))
assert digest(iso)==iso_saved['Hash'].lower()
listing=(OUT/'windows-iso-list.txt').read_text('utf-8-sig')
assert 'Type = Udf' in listing and 'LogicalVolumeId: CENA_X64FREE_ZH-CN_DV9' in listing
files=[]
for block in listing.split('\n\n'):
 fields=dict(line.split(' = ',1) for line in block.splitlines() if ' = ' in line)
 if fields.get('Path','').lower() in ('sources\\boot.wim','sources\\install.wim','efi\\boot\\bootx64.efi'):
  assert fields.get('Folder')=='-' and int(fields['Size'])>0
  files.append({'path':fields['Path'],'bytes':int(fields['Size'])})
assert len(files)==3
report['WindowsISO']={'path':str(iso),'bytes':iso.stat().st_size,'sha256':iso_saved['Hash'].lower(),'savedDownloadHashMatches':True,'fileSystem':'UDF 1.02','volume':'CENA_X64FREE_ZH-CN_DV9','files':files,'source':'Saved Microsoft Evaluation Center download; no independently published ISO digest obtained','editionScope':'Enterprise Evaluation recovery material; not a matching Pro for Workstations permanent reinstall/licensing image','mountedOrExecuted':False}
# Boot-order continuity uses the textual firmware snapshots; ignore BOM and CRLF.
def norm(p):return p.read_text('utf-8-sig').replace('\r\n','\n').strip()
report['firmwareUnchangedFromPreparation']=norm(OUT/'firmware-current.txt')==norm(TASK/'05-续接检查/firmware-before.txt')
assert report['firmwareUnchangedFromPreparation']
report['completedAt']=datetime.now().astimezone().isoformat();report['allCheckedItemsPassed']=True
(OUT/'storage-and-backup-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'gptDisks':len(report['gpt']),'backupFiles':len(rows),'backupSamples':len(samples),'APFSSamples':len(aps),'firmwareUnchanged':True,'WindowsISOReadable':True,'passed':True},ensure_ascii=False),flush=True)
