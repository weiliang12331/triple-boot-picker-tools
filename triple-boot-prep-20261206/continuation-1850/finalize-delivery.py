from pathlib import Path
from datetime import datetime
import json,hashlib,shutil,zipfile,tarfile,subprocess
HERE=Path(__file__).parent
TASK=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06')
EVID=TASK/'08-本轮续接复核'
EVID.mkdir(exist_ok=True)
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
# This phase runs only after the independent branches report completed writes.
for name in ['storage-and-backup-verification.json','storage-current.json','firmware-current.txt','bcd-current.txt','recovery-signature-verification.json','windows-media-signatures.json','handoff-verification.json','media-publication.json']:
 src=HERE/name
 assert src.is_file(),src
 shutil.copy2(src,EVID/name)
shutil.copy2(HERE/'apple-signature-verification/verification-summary.json',EVID/'apple-signature-verification.json')
shutil.copy2(HERE/'software/verification-final-fullmeta/final-offline-reconstruction.json',EVID/'software-offline-relocation-verification.json')
software=json.loads((EVID/'software-offline-relocation-verification.json').read_text('utf-8'))
assert software['exit_code']==0 and software['all_599_reused_zero_downloads'] and software['supply_chain_passed']
# Verify the two independent candidates against their complete per-file manifests.
efi=HERE/'efi-audit';candidate_summary=json.loads((efi/'candidate-summary.json').read_text('utf-8'))
checks=[]
for item in candidate_summary:
 root=Path(item['EFI']).parent
 info=json.loads((root/'candidate-verification.json').read_text('utf-8'))
 assert info['ocvalidate_exit']==0 and info['iasl_exit']==0 and not info['deployed'] and not info['runtime_tested']
 for row in info['all_files']:
  p=root/'EFI'/row['path']
  assert p.is_file() and p.stat().st_size==row['bytes'] and digest(p)==row['sha256'],p
 checks.append({'name':item['name'],'files':len(info['all_files']),'configSHA256':digest(root/'EFI/OC/config.plist'),'ocvalidateExit':0,'iaslExit':0,'deployed':False,'runtimeTested':False})
assert digest(Path('H:/EFI/OC/config.plist'))=='c145ff43c580e320d9b9b48852022829b906c8251327ebbf8695fb53ca8cc7db'
(EVID/'candidate-independent-manifest-readback.json').write_text(json.dumps({'completedAt':datetime.now().astimezone().isoformat(),'candidates':checks,'liveHConfigUnchanged':True},ensure_ascii=False,indent=2),encoding='utf-8')
# A small readable evidence copy travels with the reviewed operational material.
for name in ['candidate-summary.json','static-summary.json','binary-acpi-verification.json']:
 shutil.copy2(efi/name,EVID/name)
# Locate real final artifacts instead of assuming any proposed filename exists.
software_files=[p for p in (TASK/'03-Ubuntu软件').iterdir() if p.is_file() and p.suffix.lower() in ['.tar','.zip','.gz'] and ('三件套' in p.name or 'Ubuntu-AI' in p.name or 'ubuntu-ai' in p.name)]
efi_files=[p for p in efi.rglob('*.zip') if 'candidate' in p.name.lower() or '测试' in p.name or 'EFI' in p.name]
if not efi_files:
 efi_files=[p for p in TASK.rglob('*.zip') if 'EFI' in p.name and ('测试' in p.name or '候选' in p.name)]
assert software_files,'Final software archive missing'
assert efi_files,'Final EFI candidate archive missing'
software_archive=max(software_files,key=lambda p:p.stat().st_mtime)
efi_archive=max(efi_files,key=lambda p:p.stat().st_mtime)
# Archive must actually include the payloads/candidate configurations.
if software_archive.suffix=='.zip':
 with zipfile.ZipFile(software_archive) as z:names=z.namelist()
else:
 with tarfile.open(software_archive) as t:names=t.getnames()
assert any(x.endswith('installer.py') for x in names) and any(x.endswith('dsh-pnpm-metadata-v12.tar.gz') for x in names) and any('codex-0.174.0-linux-x64.tgz' in x for x in names)
with zipfile.ZipFile(efi_archive) as z:
 assert z.testzip() is None
 names=z.namelist();assert sum(x.endswith('/EFI/OC/config.plist') for x in names)==2
# Main-thread supplemental syntax validation; the independent report correctly
# did not claim it had run this later Git Bash check.
mac_script=efi/'macos-readonly-acceptance.sh'
with (EVID/'macos-script-bash-syntax.txt').open('w',encoding='utf-8') as log:
 code=subprocess.run([r'D:\Hermes\runtime\git-2.56.1+1-win32-x64\usr\bin\bash.exe','--noprofile','--norc','-n',str(mac_script)],stdout=log,stderr=subprocess.STDOUT).returncode
assert code==0,'macOS collection script Bash syntax failed'
(EVID/'macos-script-bash-syntax.json').write_text(json.dumps({'exitCode':code,'scriptSHA256':digest(mac_script),'actualMacOSCommandsRun':False,'source':'Main-thread supplemental Git Bash syntax check after the independent report'},indent=2),encoding='utf-8')
review=TASK/'09-EFI逐项审查与测试候选';review.mkdir(exist_ok=True)
for filename in ['EFI硬件逐项独立审查报告.md','硬件逐项矩阵.md','候选使用边界.md','hardware-efi-matrix.csv','all-present-devices-matrix.csv','kext-catalog.csv','driver-development-blockers.json','exact-semantic-diffs.json','macos-readonly-acceptance.sh']:
 source=efi/filename;assert source.is_file(),source;shutil.copy2(source,review/filename)
# Keep relative report links usable by retaining a pointer to the full original
# evidence directory; the complete zip also carries its self-contained reports.
(review/'证据原目录.txt').write_text(str(efi.resolve())+'\n',encoding='utf-8')
copy=review/efi_archive.name
if not copy.exists():shutil.copy2(efi_archive,copy)
assert digest(copy)==digest(efi_archive)
efi_archive=copy
# Preserve final reviewable deliverables independently of the planned Ubuntu root.
backup=Path(r'E:\三系统安全备份-20261206-1815\Final-handoff-continued-1850')
backup.mkdir(exist_ok=True)
files=[software_archive,efi_archive,TASK/'00-现场安装步骤.md',TASK/'00-本轮完成情况与限制.md',TASK/'04-现场执行包/Ubuntu-macOS外观说明.md']
files+=list(EVID.glob('*.json'))
records=[]
for src in files:
 assert src.is_file(),src
 dst=backup/src.name
 if dst.exists():assert digest(dst)==digest(src),'Refusing to overwrite a different incremental backup'
 else:shutil.copy2(src,dst)
 a=digest(src);assert digest(dst)==a
 records.append({'path':str(src),'backup':str(dst),'bytes':src.stat().st_size,'sha256':a,'backupReadbackMatches':True})
report={'completedAt':datetime.now().astimezone().isoformat(),'softwareArchive':str(software_archive),'efiCandidateArchive':str(efi_archive),'files':records,'candidates':checks,'softwareOfflineRelocationVerified':True,'LinuxRuntimeAcceptance':False,'macOSRuntimeAcceptance':False,'bootedOrFormatted':False,'liveHConfigSHA256':digest(Path('H:/EFI/OC/config.plist')),'allFinalReadbacksPassed':True}
for p in [HERE/'final-delivery-verification.json',EVID/'final-delivery-verification.json',backup/'final-delivery-verification.json']:
 p.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'softwareArchive':str(software_archive),'efiCandidateArchive':str(efi_archive),'independentBackup':str(backup),'filesVerified':len(records),'candidates':checks,'allFinalReadbacksPassed':True},ensure_ascii=False,indent=2),flush=True)
