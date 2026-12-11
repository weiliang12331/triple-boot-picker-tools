"""Run the reviewed real-GRUB five-case suite with the approved local candidate; dispatch uses stubs."""
from pathlib import Path
import argparse,hashlib,json,os,sys
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT.parents[1]/'releases/five-item-picker-20261209'
OUTPUT=Path(r'C:\Users\Administrator\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\LocalLow\DSH-Gear-Align-20261211')
EXPECTED='fbd237aa39eba2ea3401924222858a34bc7d9f97262a88634927cd8bebe2e07f'
sys.dont_write_bytecode=True
sys.path.insert(0,str(BASE/'tests'))
import isolated_default_test as isolation
import candidate_qemu as q
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--stage',type=Path,default=ROOT/'stage')
args=parser.parse_args()
stage=args.stage.resolve()
assert stage.is_relative_to(ROOT), 'Candidate-local stage only'
q.ROOT=ROOT;q.STAGED_EFI=stage/'EFI/TribootSnap/Picker.efi';q.STAGED_ASSETS=stage/'EFI/TribootSnap/assets.bin';q.STAGED_ENV=stage/'EFI/TribootSnap/choice.env'
isolation.INPUT_ROOTS=(ROOT,isolation.PROJECT)
isolation.TEST_OUTPUT_ROOT=OUTPUT
q.TEST_OUTPUT_ROOT=OUTPUT
assert hashlib.sha256(q.STAGED_EFI.read_bytes()).hexdigest()==EXPECTED and q.STAGED_EFI.stat().st_size==570880
os.environ['SNAP_VERIFY_STAGE']=str(stage)
source=(BASE/'tests/verify_grub.py').read_text(encoding='utf-8')
assert source.count('ROOT = Path(__file__).resolve().parents[1]')==1
source=source.replace('ROOT = Path(__file__).resolve().parents[1]','ROOT = q.ROOT')
sys.argv=[str(BASE/'tests/verify_grub.py'),'--expected-picker-sha256',EXPECTED]
# Preserve all five original cases. Record every guest only after deterministic stop.
original_stop=q.stop_machine
stopped=[]
def record_stop(process,qmp):
    original_stop(process,qmp)
    stopped.append({'pid':process.pid if process is not None else None,'qemuStopped':process is None or process.poll() is not None,'returnCode':process.poll() if process is not None else None})
q.stop_machine=record_stop
namespace={'__file__':str(BASE/'tests/verify_grub.py'),'__name__':'__main__'}
try:
    exec(compile(source,str(BASE/'tests/verify_grub.py'),'exec'),namespace)
finally:
    report=namespace.get('report')
    if report is not None:
        report['guestStops']=stopped
        report['qemuStopped']=bool(stopped) and all(item['qemuStopped'] for item in stopped)
        report['binaryBytes']=q.STAGED_EFI.stat().st_size
        report['usbWritten']=False
        report['physicalNoFlickerClaimed']=False
        report['baselineRunnerSHA256']=hashlib.sha256((BASE/'tests/verify_grub.py').read_bytes()).hexdigest()
        (namespace['OUT']/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({'qemuStopped':report['qemuStopped'],'report':str(namespace['OUT']/'report.json'),'guests':len(stopped)}),flush=True)
if report is not None:
    assert report['status']=='PASSED' and report['passedCases']==5 and report['qemuStopped']
    assert all(item['qemuStopped'] for item in report['cases'])
