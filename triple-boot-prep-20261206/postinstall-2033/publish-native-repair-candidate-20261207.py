"""One-shot copy of the checked, NOT APPLIED native candidate to the existing E evidence folder."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,subprocess,sys,uuid
BASE=Path(__file__).resolve().parent
PKG=BASE/'native-graphical-root-repair-20261207'
OUT=BASE/'boot-final-20261207'
DEST=Path('E:/三系统安装介质-20261206/现场验收-20261207')/PKG.name
TEST=OUT/'native-recovery-fault-injection-20261207-131138-9f944acae98d4c4ca75d7fbd9a34f9c6.json'
def require(value,message):
    if not value:raise RuntimeError(message)
def sha(data):return hashlib.sha256(data).hexdigest()
require(DEST.parent.is_dir() and not DEST.exists(),'Evidence parent absent or candidate already exists; inspect instead of replaying')
require(not (PKG/'USB-PHYSICAL-ACCEPTANCE.json').exists(),'Physical gate changed; inspect instead of publishing stale status')
test=json.loads(TEST.read_text(encoding='utf-8'))
require(test['status']=='ISOLATED_RECOVERY_FAULT_INJECTION_PASSED' and len(test['cases'])==4 and all(case['passed'] for case in test['cases']),'Final source fault injection not passed')
require(test['sourceSHA256']==sha((PKG/'apply-native-root-fix.py').read_bytes()),'Source changed after the final fault injection')
config=json.loads((PKG/'repair-config.json').read_text(encoding='utf-8'))
require(config['status']=='PREPARED_NOT_APPLIED' and not config['nativeApplied'],'Candidate status no longer matches publication')
relatives=[Path(item) for item in ('repair-config.json','native-theme.sha256','apply-native-root-fix.py','README-未应用.md')]
for file in config['files']:
    name=file['path'].strip('/').replace('/','__')
    relatives.append(Path('before')/name)
    if 'afterSHA256' in file:relatives.append(Path('after')/name)
# Read and hash all source bytes before creating any destination.
sources={str(relative).replace('\\','/'):(PKG/relative).read_bytes() for relative in relatives}
DEST.mkdir()
files=[]
for relative,data in sources.items():
    path=DEST/relative;path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as handle:handle.write(data);handle.flush();os.fsync(handle.fileno())
    require(path.read_bytes()==data,'Evidence copy readback differs: '+relative)
    files.append({'path':relative,'SHA256':sha(data),'bytes':len(data)})
manifest=''.join(item['SHA256']+'  '+item['path']+'\n' for item in files).encode('utf-8')
with (DEST/'PACKAGE.sha256').open('xb') as handle:handle.write(manifest);handle.flush();os.fsync(handle.fileno())
require((DEST/'PACKAGE.sha256').read_bytes()==manifest,'Evidence manifest readback differs')
check=subprocess.run([sys.executable,str(DEST/'apply-native-root-fix.py'),'--check-package'],check=True,text=True,encoding='utf-8',capture_output=True,timeout=30)
require(json.loads(check.stdout)['status']=='PACKAGE_HASHES_VERIFIED_NOT_APPLIED','Copied native candidate package check failed')
record={'publishedAt':datetime.now().astimezone().isoformat(),'status':'NATIVE_CANDIDATE_PUBLISHED_READBACK_PASSED_NOT_APPLIED','destination':str(DEST),'files':files,'manifestSHA256':sha(manifest),'faultInjectionReport':str(TEST),'sourceSHA256':test['sourceSHA256'],'copiedPackageCheckPassed':True,'nativeApplied':False,'USBPhysicalAcceptancePresent':False,'firmwareOrderChanged':False,'restartRequested':False,'wholeAcceptancePassed':False,'doNotReplay':True}
receipt=OUT/('native-candidate-published-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex+'.json')
with receipt.open('x',encoding='utf-8') as handle:json.dump(record,handle,ensure_ascii=False,indent=2);handle.write('\n');handle.flush();os.fsync(handle.fileno())
print(json.dumps({'receipt':str(receipt),'destination':str(DEST),'filesCopiedAndReadBack':len(files)+1,'status':record['status'],'nativeApplied':False,'restartRequested':False},ensure_ascii=False,indent=2))
