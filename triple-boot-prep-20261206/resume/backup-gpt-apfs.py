from pathlib import Path
from datetime import datetime
import struct,zlib,uuid,json,hashlib,shutil
BASE=Path(r'E:\三系统安全备份-20261206-1815')
OUT=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\05-续接检查')
BASE.mkdir(exist_ok=True); (BASE/'GPT').mkdir(exist_ok=True)
SNAP=json.loads((OUT/'current-snapshot.json').read_text('utf-8-sig'))
def h(data):return hashlib.sha256(data).hexdigest()
def get_header(f,lba,sector):
 f.seek(lba*sector); raw=f.read(sector)
 if raw[:8]!=b'EFI PART':raise RuntimeError('GPT signature invalid')
 size=struct.unpack_from('<I',raw,12)[0]; expected=struct.unpack_from('<I',raw,16)[0]
 b=bytearray(raw[:size]); b[16:20]=b'\0'*4
 if zlib.crc32(b)&0xffffffff!=expected:raise RuntimeError('GPT header CRC failed')
 cur,other,first,last=struct.unpack_from('<QQQQ',raw,24)
 guid=str(uuid.UUID(bytes_le=raw[56:72])); entries_lba,count,entry_size,crc=struct.unpack_from('<QIII',raw,72)
 f.seek(entries_lba*sector); entries=f.read(count*entry_size)
 if zlib.crc32(entries)&0xffffffff!=crc:raise RuntimeError('GPT entries CRC failed')
 return {'lba':cur,'other':other,'guid':guid,'entriesLBA':entries_lba,'count':count,'entrySize':entry_size,'first':first,'last':last},raw,entries
reports=[]
for d in SNAP['Disks']:
 n=d['Number']; sector=d['LogicalSectorSize'];size=d['Size']
 with open(r'\\.\PhysicalDrive'+str(n),'rb',buffering=0) as f:
  primary,pr,pe=get_header(f,1,sector);backup,br,be=get_header(f,size//sector-1,sector)
  if primary['guid']!=d['Guid'].strip('{}').lower() or primary['guid']!=backup['guid'] or pe!=be:raise RuntimeError('GPT disk identity/entry copies mismatch')
  f.seek(0);mbr=f.read(sector)
  if mbr[510:512]!=b'\x55\xaa':raise RuntimeError('Protective MBR signature invalid')
  sections={'protective-mbr':mbr,'primary-header':pr,'primary-entries':pe,'backup-header':br,'backup-entries':be}
  rec={'disk':n,'model':d['FriendlyName'],'diskGuid':primary['guid'],'diskSize':size,'sectorSize':sector,'primary':primary,'backup':backup,'primaryBackupEntriesEqual':True,'allCRCsValid':True,'files':[]}
  for name,data in sections.items():
   path=BASE/'GPT'/f'disk{n}-{name}.bin'
   with path.open('xb') as out:out.write(data)
   if path.read_bytes()!=data:raise RuntimeError('GPT backup readback failed')
   rec['files'].append({'path':str(path),'bytes':len(data),'sha256':h(data)})
  if n==0:
   matches=[]
   for i in range(primary['count']):
    e=pe[i*primary['entrySize']:(i+1)*primary['entrySize']]
    if str(uuid.UUID(bytes_le=e[16:32]))=='7ca336d0-9632-4dd4-b012-1fe1ef5dbf2d':matches.append(e)
   if len(matches)!=1:raise RuntimeError('Expected one APFS partition')
   e=matches[0];start,end=struct.unpack_from('<QQ',e,32);offset=start*sector;length=(end-start+1)*sector
   if offset!=862204198912 or length!=162005323776:raise RuntimeError('APFS extent changed')
   f.seek(offset);block=f.read(4096)
   if block[32:36]!=b'NXSB':raise RuntimeError('APFS container signature absent')
   rec['apfs']={'offset':offset,'bytes':length,'partuuid':'7ca336d0-9632-4dd4-b012-1fe1ef5dbf2d','NXSB':True,'blockSize':struct.unpack_from('<I',block,36)[0]}
 reports.append(rec)
(OUT/'gpt-validation.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding='utf8')
(BASE/'GPT'/'gpt-validation.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding='utf8')
print('All three disks primary/backup GPT CRC and identity verified; metadata backups read back.',flush=True)
# APFS is not mounted by Windows. Source physical device is opened READ ONLY.
length=162005323776;offset=862204198912
if shutil.disk_usage(BASE).free<length+50*1024**3:raise RuntimeError('Insufficient space with 50GiB reserve')
image=BASE/'macOS-APFS-7ca336d0.img';digest=hashlib.sha256();copied=0
with open(r'\\.\PhysicalDrive0','rb',buffering=0) as source,image.open('xb') as dest:
 source.seek(offset)
 while copied<length:
  data=source.read(min(16*1024*1024,length-copied))
  if not data:raise RuntimeError('Unexpected end of APFS device')
  dest.write(data);digest.update(data);copied+=len(data)
  if copied%(8*1024**3)<len(data):print(f'APFS backed up {copied}/{length}',flush=True)
 dest.flush()
print('APFS full image copied; independently re-reading destination SHA256.',flush=True)
with image.open('rb') as f:readback=hashlib.file_digest(f,'sha256').hexdigest()
report={'completedAt':datetime.now().astimezone().isoformat(),'sourceDevice':r'\\.\PhysicalDrive0','sourceDiskGuid':'76cc1c41-b6e8-4d22-8dc2-7672c4a1bef9','sourcePartUUID':'7ca336d0-9632-4dd4-b012-1fe1ef5dbf2d','offset':offset,'bytes':copied,'path':str(image),'sha256WhileReadingSource':digest.hexdigest(),'sha256Readback':readback,'match':readback==digest.hexdigest(),'sourceOpenedReadOnly':True,'scope':'Entire APFS partition, inactive in Windows; not a Windows/system disk image','restoreWarning':'Raw partition image restoration is destructive and is NOT automated or authorized in preparation. Verify destination PARTUUID, size, disk and independent backup before any future restore.'}
for p in [BASE/'macOS-APFS-image-verification.json',OUT/'macOS-APFS-image-verification.json']:p.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
if not report['match']:raise SystemExit(1)
