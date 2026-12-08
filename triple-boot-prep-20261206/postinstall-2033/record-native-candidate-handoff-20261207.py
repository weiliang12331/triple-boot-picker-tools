"""Verify the published read-only candidate/notes and close the actual work interval once."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,uuid
BASE=Path(__file__).resolve().parent
OUT=BASE/'boot-final-20261207'
EVIDENCE=Path('E:/三系统安装介质-20261206/现场验收-20261207')
PUB=OUT/'native-candidate-published-20261207-131251-baea7cfb44284a92964986365ad208cf.json'
LOG=BASE/'WORKLOG-20261207.json'
ACTIVITY='native-root-candidate-prepared-and-published-20261207'
def require(value,message):
    if not value:raise RuntimeError(message)
def sha(data):return hashlib.sha256(data).hexdigest()
def dt(value):return datetime.fromisoformat(value)
published=json.loads(PUB.read_text(encoding='utf-8'));destination=Path(published['destination'])
require(destination.resolve()==(EVIDENCE/'native-graphical-root-repair-20261207').resolve(),'Unexpected published candidate destination')
for file in published['files']:
    require(sha((destination/file['path']).read_bytes())==file['SHA256'],'Published candidate readback differs: '+file['path'])
    require(sha((BASE/destination.name/file['path']).read_bytes())==file['SHA256'],'Source candidate changed after publication: '+file['path'])
require(sha((destination/'PACKAGE.sha256').read_bytes())==published['manifestSHA256'],'Published manifest differs')
for folder in (destination,BASE/destination.name):require(not (folder/'USB-PHYSICAL-ACCEPTANCE.json').exists(),'Physical acceptance gate appeared; reconcile before recording old state')
for name in ('三系统引导设置-20261207.md','实际进度与现场验收-20261207.md'):
    local=(BASE/name).read_bytes();copy=(EVIDENCE/name).read_bytes()
    require(local==copy and '13:12:51'.encode() in local,'Latest on-site notes differ: '+name)
raw=LOG.read_bytes();work=json.loads(raw.decode('utf-8'))
require(not any(entry.get('activityId')==ACTIVITY for entry in work['entries']),'Activity already recorded; do not replay')
last=work['entries'][-1]
require(last['state']=='open' and last['kind']=='external_dependency' and last['start']=='2026-12-07T12:55:34.055011+08:00','Work log no longer matches expected open interval')
started='2026-12-07T12:55:57+08:00';finished=datetime.now().astimezone().isoformat()
last.update(end=started,state='closed')
work['entries'].append({'activityId':ACTIVITY,'kind':'active_execution','start':started,'end':finished,'state':'closed','detail':'Read actual native source files from existing Ubuntu using bounded read-only ext4 reader; prepared persistent EFI root-context and15-second graphical menu candidate. Added native identity/hash guards, rollback and atomic postcommit marker handling. Independent final review and isolated receipt-ENOSPC/KeyboardInterrupt/concurrent-change/marker-fsync tests passed. Removed optional postcommit receipt rewrite. Copied9 candidate files+manifest to E and read back10, copied --check-package passed. Updated and compared on-site notes and handoff. Native apply, EFI/BCD/NVRAM/partition changes and reboot were not performed.'})
work['entries'].append({'kind':'external_dependency','start':finished,'end':None,'state':'open','countAsActiveWork':False,'detail':'Await actual corrected SanDisk UEFI graphical screen,15-second countdown and Windows/OpenCore/macOS/Ubuntu results. Existing Windows session cannot observe preboot UI or establish native desktop/account acceptance. Native candidate remains NOT APPLIED with absent real physical acceptance gate. No automatic restart. Waiting excluded from active execution.'})
work['activeSecondsFinalized']=round(sum((dt(entry['end'])-dt(entry['start'])).total_seconds() for entry in work['entries'] if entry['kind']=='active_execution' and entry.get('end')),1)
work['currentStatus']='USB graphical/root-context repair written12:52:38 and postflush verified12:52:39; no actual corrected boot feedback. Native persistent-source candidate prepared,4 isolated recovery fault cases passed,10 files published/read back to E13:12:51; NOT APPLIED. Firmware persistence and native desktop/app/account acceptance remain pending physical/native evidence.'
work['nativeCandidate']={'publicationReceipt':str(PUB),'sourceSHA256':published['sourceSHA256'],'filesCopiedAndReadBack':len(published['files'])+1,'faultInjectionCasesPassed':4,'nativeApplied':False,'USBPhysicalAcceptancePresent':False,'firmwareOrderChanged':False,'restartRequested':False,'wholeAcceptancePassed':False}
backup=OUT/('worklog-before-native-candidate-'+uuid.uuid4().hex+'.json')
with backup.open('xb') as handle:handle.write(raw);handle.flush();os.fsync(handle.fileno())
updated=(json.dumps(work,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
temporary=BASE/('WORKLOG-20261207.json.'+uuid.uuid4().hex+'.tmp')
with temporary.open('xb') as handle:handle.write(updated);handle.flush();os.fsync(handle.fileno())
require(temporary.resolve().parent==BASE.resolve() and temporary.name.startswith('WORKLOG-20261207.json.') and LOG.resolve()==BASE/'WORKLOG-20261207.json','Unexpected atomic log replacement paths')
require(LOG.read_bytes()==raw,'Work log changed concurrently')
os.replace(temporary,LOG)
require(LOG.read_bytes()==updated,'Work log replacement readback differs')
print(json.dumps({'status':'NATIVE_CANDIDATE_NOT_APPLIED_HANDOFF_RECORDED','finalCandidateFilesVerified':len(published['files'])+1,'onSiteNotePairsMatched':2,'actualWorkFinishedAt':finished,'activeSecondsFinalized':work['activeSecondsFinalized'],'physicalAcceptancePending':True,'nativeApplied':False,'restartRequested':False},ensure_ascii=False,indent=2))
