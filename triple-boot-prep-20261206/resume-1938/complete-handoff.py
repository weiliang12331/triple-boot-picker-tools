from pathlib import Path
from datetime import datetime
import hashlib,json,os,shutil

HERE=Path(__file__).resolve().parent
TASK=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06')
AUDIT=TASK/'09-EFI逐项审查与测试候选'
EFI=HERE.parent/'continuation-1850/efi-audit'
BACKUP=Path(r'E:\三系统安全备份-20261206-1815\现场交接包-20点开始\三系统安装准备-2026-12-06')
EVID=TASK/'08-本轮续接复核'
SKIP='03-Ubuntu软件/DSH离线依赖准备'
SELF='08-本轮续接复核/portable-handoff-verification.json'

def digest(p):
    with p.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def preserve_copy(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    before=digest(src)
    if dst.exists():
        assert dst.is_file() and digest(dst)==before, f'Refusing to replace different existing file: {dst}'
    else:shutil.copy2(src,dst)
    assert dst.stat().st_size==src.stat().st_size and digest(dst)==before, f'Copy readback mismatch: {dst}'
    return before

# Complete the already published audit tree without overwriting any changed file.
for base,dirs,names in os.walk(EFI):
    dirs.sort()
    for name in sorted(names):
        src=Path(base)/name
        assert not src.is_symlink(),str(src)
        preserve_copy(src,AUDIT/src.relative_to(EFI))
print('Full EFI evidence and candidate trees copied.',flush=True)

files=[]
for base,dirs,names in os.walk(TASK):
    dirs[:]=sorted(d for d in dirs if (Path(base)/d).relative_to(TASK).as_posix()!=SKIP)
    for name in sorted(names):
        src=Path(base)/name
        rel=src.relative_to(TASK).as_posix()
        if rel in [SELF,'SHA256SUMS']:continue
        assert not src.is_symlink(),str(src)
        files.append((src,rel))

BACKUP.mkdir(parents=True,exist_ok=True)
records=[]
for index,(src,rel) in enumerate(files,1):
    value=preserve_copy(src,BACKUP/rel)
    records.append({'relativePath':rel,'bytes':src.stat().st_size,'sha256':value,'backupReadbackMatches':True})
    if index%200==0:print(f'Copied and read back {index}/{len(files)} files.',flush=True)

report={
    'completedAt':datetime.now().astimezone().isoformat(),
    'desktopRoot':str(TASK),'backupRoot':str(BACKUP),
    'fileCount':len(records),'bytes':sum(r['bytes'] for r in records),
    'excludedObsoleteDirectory':SKIP,
    'exclusionReason':'Superseded experimental DSH cache; the final full three-app bundle, archive and source entrypoints are included.',
    'softwareArchiveSHA256':next(r['sha256'] for r in records if r['relativePath']=='03-Ubuntu软件/Ubuntu三件套离线安装包-20261206.tar'),
    'efiArchiveSHA256':next(r['sha256'] for r in records if r['relativePath']=='09-EFI逐项审查与测试候选/EFI-两套未实测候选-20261206.zip'),
    'allSourceAndBackupSHA256Match':True,
    'priorArchiveStageVerification':'08-本轮续接复核/final-delivery-verification.json',
    'LinuxRuntimeTested':False,'macOSRuntimeTested':False,
    'liveEFIConfigSHA256':digest(Path('H:/EFI/OC/config.plist')),
    'files':records
}
assert report['softwareArchiveSHA256']=='14b71c4cf0a8343d6788cea3790d9f2aefe11a429c05b457a25de2ffb31c7448'
assert report['efiArchiveSHA256']=='a16a00e7c8c6addc8e2ac6096398776f9d9e553a2f12537068bdb6d999541398'
assert report['liveEFIConfigSHA256']=='c145ff43c580e320d9b9b48852022829b906c8251327ebbf8695fb53ca8cc7db'
blob=json.dumps(report,ensure_ascii=False,indent=2)+'\n'
for target in [EVID/'portable-handoff-verification.json',BACKUP/SELF,HERE/'portable-handoff-verification.json']:
    assert not target.exists(),str(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(blob,encoding='utf-8',newline='\n')
lines=[f"{r['sha256']}  {r['relativePath']}\n" for r in records]
lines.append(f'{digest(EVID/"portable-handoff-verification.json")}  {SELF}\n')
for target in [TASK/'SHA256SUMS',BACKUP/'SHA256SUMS']:
    assert not target.exists(),str(target)
    target.write_text(''.join(lines),encoding='utf-8',newline='\n')
assert digest(TASK/'SHA256SUMS')==digest(BACKUP/'SHA256SUMS')
assert digest(EVID/'portable-handoff-verification.json')==digest(BACKUP/SELF)
print(json.dumps({k:v for k,v in report.items() if k!='files'},ensure_ascii=False,indent=2),flush=True)
