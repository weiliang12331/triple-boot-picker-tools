from pathlib import Path
from datetime import datetime
import json,hashlib,shutil,struct,uuid,os
OUT=Path(__file__).resolve().parent;STAGE=OUT/'maintenance-stage'
AUTO=Path('H:/EFI/triboot-auto')
cfg=json.loads((OUT/'migration-config.json').read_text('utf-8'))
with open(r'\\.\PhysicalDrive0','rb',buffering=0) as disk:
 disk.seek(512);head=disk.read(512)
 assert head[:8]==b'EFI PART' and str(uuid.UUID(bytes_le=head[56:72]))==cfg['YMTC_DISK_GUID']
entries=json.loads((OUT/'partitions-current.json').read_text('utf-8-sig'))
h=next(x for x in entries if x['DriveLetter']==72 or x['DriveLetter']=='H')
assert h['Guid'].strip('{}')==cfg['ESP_PARTUUID'] and h['Offset']==20480 and h['Size']==4089446400
assert not AUTO.exists(),'A previous automatic task directory exists; inspect before changing it'
assert shutil.disk_usage('H:/').free>1250*1024**2,'Insufficient safe ESP staging headroom'
AUTO.mkdir()
rows=[]
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def copy(src,relative):
 dst=AUTO/relative;dst.parent.mkdir(parents=True,exist_ok=True)
 assert not dst.exists();shutil.copy2(src,dst)
 value=digest(src);assert dst.stat().st_size==src.stat().st_size and digest(dst)==value
 rows.append({'path':relative,'bytes':src.stat().st_size,'sha256':value})
for name in ['vmlinuz','initrd-auto.img','maintenance.cfg']:
 copy(STAGE/name,name)
for p in sorted((STAGE/'payload').rglob('*')):
 if p.is_file():copy(p,'payload/'+p.relative_to(STAGE/'payload').as_posix())
apps=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件\Ubuntu三件套离线安装包-20261206.tar')
copy(apps,'apps.tar')
# Only the specifically protected Windows/OpenCore files are covered by this invariant.
old=json.loads((OUT/'protected-before.json').read_text('utf-8-sig'))
protected=[]
for rel in ['EFI/Microsoft/Boot/bootmgfw.efi','EFI/OC/OpenCore.efi','EFI/OC/config.plist']:
 p=Path('H:/')/rel;match=next(x for x in old if x['Path'].lower()==str(p).lower())
 assert digest(p).lower()==match['Hash'].lower()
 protected.append(f"{match['Hash'].lower()}  {rel}\n")
(AUTO/'protected.sha256').write_text(''.join(protected),encoding='utf-8',newline='\n')
rows.append({'path':'protected.sha256','bytes':(AUTO/'protected.sha256').stat().st_size,'sha256':digest(AUTO/'protected.sha256')})
(AUTO/'payload.sha256').write_text(''.join(f"{r['sha256']}  {r['path']}\n" for r in rows),encoding='utf-8',newline='\n')
(AUTO/'ARMED').write_text(cfg['TOKEN']+'\n',encoding='ascii',newline='\n')
(AUTO/'state.json').write_text(json.dumps({'token':cfg['TOKEN'],'phase':'PREPARED','rootUUID':cfg['TARGET_FS_UUID']},indent=2),encoding='utf-8')
report={'deployedAt':datetime.now().astimezone().isoformat(),'autoDirectory':str(AUTO),'allStagedFilesReadbackVerified':True,'files':rows,'bytes':sum(r['bytes'] for r in rows),'partitionDataModified':False,'bootSequenceChanged':False,'nativeMigrationExecuted':False}
(OUT/'automatic-payload-deployment.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k!='files'},indent=2))
