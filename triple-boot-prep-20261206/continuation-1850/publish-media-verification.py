from pathlib import Path
from datetime import datetime
import hashlib,json,re
HERE=Path(__file__).parent
PREV=HERE.parent/'resume'
MEDIA=Path(r'E:\三系统安装介质-20261206')
TASK=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06')
summary=json.loads((HERE/'apple-signature-verification/verification-summary.json').read_text('utf-8'))
assert summary['allCryptographicChecksPassed'] and len(summary['files'])==2
oldout=HERE/'superseded-media-reports';oldout.mkdir(exist_ok=True)
def publish(target,data,label):
 if target.exists():
  previous=target.read_bytes()
  backup=oldout/(label+'.json')
  if not backup.exists():backup.write_bytes(previous)
 target.parent.mkdir(parents=True,exist_ok=True)
 target.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
for rec in summary['files']:
 image=Path(rec['path'])
 assert image.name=='InstallAssistant.pkg' and image.stat().st_size==rec['bytes']
 publish(image.parent/'verification.json',rec,image.parent.name+'-old')
summary['allVerified']=True
for target,label in [(MEDIA/'apple-complete-verification.json','media-aggregate-old'),(PREV/'apple-complete-verification.json','workspace-aggregate-old'),(TASK/'05-续接检查/apple-complete-verification.json','desktop-aggregate-old')]:
 publish(target,summary,label)
# Validate all intended absolute deletion targets before removing redundant
# generated range pieces. Full verified packages, reports and backups remain.
allowed=[Path(r'E:\三系统安装介质-20261206\macOS-Tahoe-26.7.3\verified-range-parts'),Path(r'E:\三系统安装介质-20261206\macOS-Sequoia-15.8.2\verified-range-parts')]
cleanup=[]
for literal in allowed:
 target=literal.resolve()
 assert target==literal and target.name=='verified-range-parts' and target.parent.parent==MEDIA.resolve()
 assert not literal.is_symlink()
 if not target.exists():continue
 children=list(target.iterdir())
 for child in children:
  assert child.is_file() and not child.is_symlink() and child.resolve().parent==target
  assert re.fullmatch(r'\d{12}-\d{12}\.(part|headers)',child.name)
 print('Verified redundant generated target: '+str(target),flush=True)
 count=len(children);total=sum(x.stat().st_size for x in children)
 for child in children:child.unlink()
 target.rmdir()
 cleanup.append({'absoluteTarget':str(target),'generatedFilesRemoved':count,'redundantBytesRemoved':total})
report={'completedAt':datetime.now().astimezone().isoformat(),'ApplePackageCopies':2,'allCryptographicChecksPassed':True,'onlineRootReauthenticated':False,'revocationChecked':False,'cleanup':cleanup,'bytesFreed':sum(x['redundantBytesRemoved'] for x in cleanup),'fullPackagesAndBackupsPreserved':True}
(HERE/'media-publication.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
