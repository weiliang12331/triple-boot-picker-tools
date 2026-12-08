"""Verify final candidate/source identity and immutable released staging, without disks."""
from pathlib import Path
from datetime import datetime
import hashlib,json,difflib
ROOT=Path(__file__).resolve().parent
assert ROOT.name=='usb-ring-ui-20261208-default-candidate'
OLD=ROOT.parent/'usb-ring-ui-20261207'
def sha(data): return hashlib.sha256(data).hexdigest()
def load(path): return json.loads(path.read_text(encoding='utf-8-sig'))
def main():
    build=load(ROOT/'build-report.json')
    native=load(ROOT/'native-tests/report.json')
    sources={p.name:sha(p.read_bytes()) for p in sorted((ROOT/'src').glob('*')) if p.is_file()}
    assert sources==build['sourcesSHA256']==native['sourcesSHA256'],'Build/test sources differ'
    binary=(ROOT/'stage/EFI/TribootRing/Picker.efi').read_bytes()
    assert sha(binary)==build['binarySHA256'] and binary==(ROOT/'build/Picker.efi').read_bytes()
    old_manifest=load(OLD/'release-manifest.json')
    released=[]
    for entry in old_manifest['files']:
        p=OLD/'stage'/entry['path']; data=p.read_bytes()
        assert len(data)==entry['bytes'] and sha(data)==entry['SHA256'],'Released staging differs: '+entry['path']
        released.append({'path':entry['path'],'sha256':sha(data),'bytes':len(data)})
    old_build=load(OLD/'build-report.json')
    for name,digest in old_build['sourcesSHA256'].items():
        assert sha((OLD/'src'/name).read_bytes())==digest,'Released source changed: '+name
    diff=[]
    for name in ['src/efi_min.h','src/motion.h','src/picker.c','stage/boot/grub/grub.cfg']:
        old=(OLD/name).read_text(encoding='utf-8').splitlines(keepends=True)
        new=(ROOT/name).read_text(encoding='utf-8').splitlines(keepends=True)
        diff.extend(difflib.unified_diff(old,new,fromfile='released/'+name,tofile='candidate/'+name))
    for name in ['src/choice_env.h','src/ui_text.h','src/ui_zh.h']:
        diff.extend(difflib.unified_diff([], (ROOT/name).read_text(encoding='utf-8').splitlines(keepends=True),fromfile='/dev/null',tofile='candidate/'+name))
    out=ROOT/'review'; out.mkdir(exist_ok=True)
    (out/'candidate.diff').write_text(''.join(diff),encoding='utf-8')
    report={'observedAt':datetime.now().astimezone().isoformat(),'status':'CANDIDATE_IDENTITIES_MATCH_RELEASED_FILES_UNCHANGED',
        'sourcesSHA256':sources,'binarySHA256':sha(binary),'grubSHA256':sha((ROOT/'stage/boot/grub/grub.cfg').read_bytes()),
        'nativeCases':native['cases'],'releasedStageVerified':released,'releasedSourceMatchesPriorBuild':True,
        'writesOnlyCandidateReview':True,'hostUSBRead':False,'USBWritten':False,'internalDiskModified':False,
        'NVRAMModified':False,'physicalUSBSystemBootTested':False,'wholeAcceptancePassed':False}
    (out/'review.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
