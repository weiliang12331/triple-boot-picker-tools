"""Finalize previews from completed, pinned candidate EFI test artifacts only."""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,json
from PIL import Image
ROOT=Path(__file__).resolve().parent
assert ROOT.name=='usb-ring-ui-20261208-default-candidate'
def sha(data):return hashlib.sha256(data).hexdigest()
def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def local_file(value):
    path=Path(value).resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():raise RuntimeError('Expected candidate-local file: '+str(value))
    return path

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--motion-report',type=Path,required=True)
    parser.add_argument('--saved-report',type=Path,required=True)
    parser.add_argument('--efi-summary',required=True)
    parser.add_argument('--grub-summary',required=True)
    args=parser.parse_args()
    motion_path=local_file(args.motion_report); saved_path=local_file(args.saved_report)
    motion=load(motion_path); saved=load(saved_path); build=load(ROOT/'build-report.json')
    digest=build['binarySHA256']
    assert motion['status']=='CANDIDATE_QEMU_CAROUSEL_GIF_CAPTURED_NOT_PHYSICAL'
    assert saved['status']=='CANDIDATE_CTRL_ENTER_CASE_PASSED'
    assert motion['candidateBinarySHA256']==saved['candidateBinarySHA256']==digest
    assert saved['choiceEnvAfter']['choice']=='none' and saved['choiceEnvAfter']['default']=='macos'
    gif=local_file(motion['gif']); screenshot=local_file(saved['ctrlEnter']['after'])
    assert sha(gif.read_bytes())==motion['gifSHA256']
    for name,expected in motion['frameHashes'].items():
        assert sha((motion_path.parent/'motion'/name).read_bytes())==expected
    with Image.open(gif) as im:
        assert im.n_frames>=8 and im.width>=800 and im.height>=500
    with Image.open(screenshot) as im:
        assert im.size==(2560,1600)
    output=ROOT/'preview'; output.mkdir(exist_ok=True)
    (output/'candidate-carousel.gif').write_bytes(gif.read_bytes())
    (output/'saved-default.png').write_bytes(screenshot.read_bytes())
    html_path=output/'ring-default-preview.html'
    text=html_path.read_text(encoding='utf-8')
    assert text.count('待将最终模拟器报告汇入。')==1 and text.count('待将最终包装器集成报告汇入。')==1
    text=text.replace('待将最终模拟器报告汇入。',args.efi_summary).replace('待将最终包装器集成报告汇入。',args.grub_summary)
    html_path.write_text(text,encoding='utf-8',newline='\n')
    reports=[]
    for parent in ('test-results','integration-tests'):
        for path in sorted((ROOT/parent).rglob('report.json')):
            r=load(path)
            reports.append({'path':path.relative_to(ROOT).as_posix(),'status':r.get('status'),'case':r.get('case'),'choice':r.get('choice'),'sha256':sha(path.read_bytes())})
    evidence={'finalizedAt':datetime.now().astimezone().isoformat(),'finalized':True,
        'binarySHA256':digest,'motionReport':str(motion_path.relative_to(ROOT)),'savedReport':str(saved_path.relative_to(ROOT)),
        'framesCaptured':motion['framesCaptured'],'framesDistinct':motion['framesDistinct'],
        'sourceGifSHA256':sha(gif.read_bytes()),'savedScreenshotSHA256':sha(screenshot.read_bytes()),
        'previewFiles':{p.name:sha(p.read_bytes()) for p in sorted(output.glob('*')) if p.is_file()},
        'actualReports':reports,'summary':{'EFI':args.efi_summary,'GRUB':args.grub_summary},
        'retimedForIllustration':True,'physicalHardwareFPSMeasured':False,'physicalUSBSystemBootTested':False,
        'wholeAcceptancePassed':False,'USBWritten':False,'hostRebooted':False,'internalDiskModified':False,'NVRAMModified':False}
    (output/'evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':'ACTUAL_CANDIDATE_PREVIEW_FINALIZED','gif':str(output/'candidate-carousel.gif'),
        'page':str(html_path),'screenshot':str(output/'saved-default.png'),'binarySHA256':digest},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
