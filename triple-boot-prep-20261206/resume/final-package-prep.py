from pathlib import Path
from datetime import datetime
import hashlib,json,shutil,tarfile,base64,os
P=Path(__file__).parent
WORK=P.parent
TASK=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06')
SOFT=TASK/'03-Ubuntu软件'
EVID=TASK/'05-续接检查'
# Validate completed small downloads against npm integrity and archive structures.
records=[]
meta=json.loads((P/'dsh-npm.json').read_text())
files=[SOFT/f"deepseek-ai-dsh-{meta['version']}.tgz",*(SOFT/'macOS风格主题').glob('*.tar.gz')]
for f in files:
 with f.open('rb')as s:sha=hashlib.file_digest(s,'sha256').hexdigest()
 if f.name.startswith('deepseek'):
  with f.open('rb')as s:integrity='sha512-'+base64.b64encode(hashlib.file_digest(s,'sha512').digest()).decode()
  assert integrity==meta['dist']['integrity'],'npm integrity mismatch'
 with tarfile.open(f)as t:
  members=t.getmembers();assert members
  assert all(not m.name.startswith(('/', '\\')) and '..' not in Path(m.name).parts for m in members),'Unsafe archive path'
 records.append({'path':str(f),'bytes':f.stat().st_size,'sha256':sha,'npmIntegrityVerified':f.name.startswith('deepseek'),'archiveMembers':len(members)})
(EVID/'small-download-verification.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf8')
# Supplementary photo/legacy backup directories are small and fit with ample reserve.
extra=Path(r'E:\三系统安全备份-20261206-1815\Extra-personal-data');extra.mkdir(exist_ok=True)
extra_records=[]
for root in [Path(r'D:\备份照片'),Path(r'D:\beifen')]:
 for source in root.rglob('*'):
  if not source.is_file()or source.is_symlink():continue
  dst=extra/root.name/source.relative_to(root);dst.parent.mkdir(parents=True,exist_ok=True)
  assert not dst.exists(),'Refusing existing supplementary backup'
  shutil.copy2(source,dst)
  with source.open('rb')as f:a=hashlib.file_digest(f,'sha256').hexdigest()
  with dst.open('rb')as f:b=hashlib.file_digest(f,'sha256').hexdigest()
  assert a==b
  extra_records.append({'source':str(source),'backup':str(dst),'bytes':source.stat().st_size,'sha256':a,'matches':True})
(extra/'verification.json').write_text(json.dumps(extra_records,ensure_ascii=False,indent=2),encoding='utf8')
(EVID/'extra-personal-backup-verification.json').write_text(json.dumps({'files':len(extra_records),'bytes':sum(x['bytes']for x in extra_records),'mismatches':0,'records':extra_records},ensure_ascii=False,indent=2),encoding='utf8')
# Preserve authoritative source metadata and the review reports together with operational material.
review=TASK/'07-独立检查报告';review.mkdir(exist_ok=True)
copylist=[
 (WORK/'agent-ubuntu'/'Ubuntu独立核查与手动安装路径.md',review/'Ubuntu第一阶段全量介质核验.md'),
 (WORK/'agent-ubuntu'/'audit-round2'/'Ubuntu介质现场脚本菜单-独立审查第2轮.md',review/'Ubuntu-第2轮独立审查.md'),
 (WORK/'agent-ubuntu'/'audit-round2'/'候选脚本差异与现场使用说明.md',review/'菜单脚本验证与回滚说明.md'),
 (WORK/'audit-round3'/'macOS-UEFI-硬件实证-第3轮独立审查报告.md',review/'macOS-第3轮独立审查.md'),
]
for src,dst in copylist:
 assert not dst.exists(),'Review copy already exists'
 shutil.copy2(src,dst)
for name in ['ubuntu-signature-verification.json','ubuntu-key-fingerprint.txt','resolute-signature-verification.txt','resolute-updates-signature-verification.txt','ubuntu-offline-download-verification.json','ubuntu-offline-package-plan.json','windows-mct-signature.json','windows-links.json','apple-installer-versions.json']:
 src=P/name
 if src.exists():shutil.copy2(src,EVID/name)
for sub,name in [('agent-ubuntu/audit-round2','parent-offline-independent-verification.json'),('audit-round3','postdeployment-independent-readback.json')]:
 shutil.copy2(WORK/sub/name,review/name)
# Top-level software and source archive manifest, used by Linux handoff scripts.
hashfiles=[f for f in SOFT.iterdir()if f.is_file() and f.name!='software.sha256']+list((SOFT/'macOS风格主题').glob('*.tar.gz'))
lines=[]
for f in sorted(hashfiles):
 with f.open('rb')as s:sha=hashlib.file_digest(s,'sha256').hexdigest()
 lines.append(sha+'  '+f.relative_to(SOFT).as_posix())
(SOFT/'software.sha256').write_text('\n'.join(lines)+'\n',encoding='utf8')
report={'completedAt':datetime.now().astimezone().isoformat(),'smallArchives':records,'supplementaryPersonalFiles':len(extra_records),'supplementaryPersonalBytes':sum(x['bytes']for x in extra_records),'softwareHashEntries':len(lines)}
(EVID/'handoff-packaging-stage.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(report,ensure_ascii=False,indent=2))
