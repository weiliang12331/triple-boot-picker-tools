"""Run reviewed five-case GRUB suite with this candidate and local read-only loader snapshot."""
from pathlib import Path
import argparse,hashlib,os,sys
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT.parents[1]/'releases/five-item-picker-20261209'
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
isolation.TEST_OUTPUT_ROOT=Path(r'C:\Users\Administrator\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\LocalLow\DSH-Gop-Screen-R3-20261210')
q.TEST_OUTPUT_ROOT=isolation.TEST_OUTPUT_ROOT
os.environ['SNAP_VERIFY_STAGE']=str(stage)
source=(BASE/'tests/verify_grub.py').read_text(encoding='utf-8')
assert source.count('ROOT = Path(__file__).resolve().parents[1]')==1
source=source.replace('ROOT = Path(__file__).resolve().parents[1]','ROOT = q.ROOT')
sys.argv=[str(BASE/'tests/verify_grub.py'),'--expected-picker-sha256',hashlib.sha256(q.STAGED_EFI.read_bytes()).hexdigest()]
exec(compile(source,str(BASE/'tests/verify_grub.py'),'exec'),{'__file__':str(BASE/'tests/verify_grub.py'),'__name__':'__main__'})
