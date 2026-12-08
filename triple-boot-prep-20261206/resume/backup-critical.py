from pathlib import Path
from datetime import datetime
import os, hashlib, shutil, json, stat, traceback
DEST=Path(r'E:\三系统安全备份-20261206-1815')
OUT=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\05-续接检查')
ROOTS=[
 ('Desktop',Path(r'D:\Administrator\Desktop')),
 ('MyDocuments',Path(r'D:\Administrator\MyDocuments')),
 ('Pictures',Path(r'D:\Administrator\MyPictures')),
 ('Downloads',Path(r'D:\Administrator\Downloads')),
 ('C-Documents',Path(r'C:\Users\Administrator\Documents')),
 ('Contacts',Path(r'D:\Administrator\Contacts')),
 ('Favorites',Path(r'D:\Administrator\Favorites')),
 ('Windows-OEM-drivers',Path(r'D:\Driver')),
 ('SSH',Path(r'C:\Users\Administrator\.ssh')),
]
DEST.mkdir(exist_ok=False)
OUT.mkdir(exist_ok=True)
records=[]; errors=[]; skipped=[]; total=0
# Capture file list before copying. Never follow junctions, symlinks or other reparse points.
items=[]
for label,root in ROOTS:
 if not root.exists(): continue
 def walk_error(e): errors.append({'stage':'enumeration','path':str(e.filename),'error':str(e)})
 for parent,dirs,files in os.walk(root,followlinks=False,onerror=walk_error):
  p=Path(parent)
  kept=[]
  for name in dirs:
   d=p/name
   if d.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
    skipped.append({'path':str(d),'reason':'reparse point'})
   else: kept.append(name)
  dirs[:]=kept
  for name in files:
   source=p/name
   if source.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
    skipped.append({'path':str(source),'reason':'reparse point'});continue
   items.append((label,root,source))
print(json.dumps({'stage':'enumerated','files':len(items),'bytes':sum(p.stat().st_size for _,_,p in items)},ensure_ascii=False),flush=True)
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
with (DEST/'file-sha256.jsonl').open('w',encoding='utf8') as log:
 for n,(label,root,source) in enumerate(items,1):
  relative=Path(label)/source.relative_to(root); target=DEST/relative
  try:
   target.parent.mkdir(parents=True,exist_ok=True)
   for attempt in range(3):
    before=source.stat(); sha_before=digest(source)
    shutil.copy2(source,target)
    sha_copy=digest(target); after=source.stat()
    if before.st_size==after.st_size and before.st_mtime_ns==after.st_mtime_ns and sha_before==sha_copy:break
   else:raise RuntimeError('Source changed during all copy attempts')
   row={'path':str(relative),'source':str(source),'bytes':after.st_size,'sha256':sha_copy,'sourceMatches':True}
   log.write(json.dumps(row,ensure_ascii=False)+'\n');log.flush()
   records.append(row);total+=after.st_size
  except Exception as e:errors.append({'stage':'copy','path':str(source),'error':str(e)})
  if n%250==0: print(json.dumps({'processed':n,'files':len(items),'copiedBytes':total,'errors':len(errors)}),flush=True)
report={'completedAt':datetime.now().astimezone().isoformat(),'destination':str(DEST),'destinationDiskGuid':'075b9fae-1072-4916-ac78-a7bc3d57e005','sourcePhysicalDisk':'YMTC PC450-1TB-B (C/D/H)','files':len(records),'bytes':total,'errors':errors,'skipped':skipped,'scope':[{'label':x,'root':str(y)} for x,y in ROOTS],'limitations':['File-level snapshot, not a whole-disk or VSS system image.','E: is a different physical NVMe but remains online in this same computer and shares the planned Ubuntu physical disk.','Unlisted application folders, D: photo archive and macOS APFS contents are not included.','Files generated after enumeration are not part of this snapshot.']}
for p in [DEST/'backup-summary.json',OUT/'cross-disk-backup-summary.json']:p.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
if errors:raise SystemExit(1)
