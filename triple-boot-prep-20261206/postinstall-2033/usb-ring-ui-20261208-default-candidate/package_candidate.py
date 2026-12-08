"""Package candidate evidence only; no device operations or test re-execution."""
from pathlib import Path
from datetime import datetime
import hashlib,json,zipfile
ROOT=Path(__file__).resolve().parent
EXPECTED='usb-ring-ui-20261208-default-candidate'
assert ROOT.name==EXPECTED

def sha(data): return hashlib.sha256(data).hexdigest()
def load(p): return json.loads(p.read_text(encoding='utf-8-sig'))

def main():
    build=load(ROOT/'build-report.json')
    native=load(ROOT/'native-tests/report.json')
    review=load(ROOT/'review/review.json')
    sources={p.name:sha(p.read_bytes()) for p in sorted((ROOT/'src').glob('*')) if p.is_file()}
    assert sources==build['sourcesSHA256']==native['sourcesSHA256']==review['sourcesSHA256']
    motion=load(ROOT/'build-tools/motion-native-runs/20261208-120314-460113-21244/motion-report.json')
    assert motion['status']=='PASSED' and motion['failedCases']==0 and motion['checks']==2381384
    assert motion['sourcesSHA256']==sources
    binary_hash=sha((ROOT/'stage/EFI/TribootRing/Picker.efi').read_bytes())
    assert binary_hash==build['binarySHA256']==review['binarySHA256']
    assert sha((ROOT/'stage/boot/grub/grub.cfg').read_bytes())==review['grubSHA256']
    reports=[]
    for parent in ('test-results','integration-tests'):
        for p in sorted((ROOT/parent).rglob('report.json')):
            r=load(p)
            if 'status' not in r or (r.get('candidateBinarySHA256') and r['candidateBinarySHA256']!=binary_hash): continue
            reports.append({'path':p.relative_to(ROOT).as_posix(),'status':r['status'],'case':r.get('case'),'choice':r.get('choice'),'sha256':sha(p.read_bytes())})
    evidence=load(ROOT/'preview/evidence.json')
    assert evidence['binarySHA256']==binary_hash
    assert evidence['finalized'] is True
    assert evidence['directCasesPassed']==13 and evidence['grubCasesPassed']==3
    assert evidence['framesCaptured']==296 and evidence['consecutivePixelSegments']==191
    assert evidence['serialRenderFrames']==212 and evidence['serialRenderDropped']==0
    assert evidence['fullPixelFrameCoverage'] is False
    assert all(load(ROOT/evidence['motionReport'])['assertions'].values())
    paths=[]
    for folder in ('src','stage','native-tests','review','preview'):
        for p in sorted((ROOT/folder).rglob('*')):
            if p.is_file() and p.suffix.lower() not in ('.exe','.pdb','.pyc'):
                if folder=='preview' and p.name in ('candidate-carousel.gif','published-check.json'):
                    continue
                paths.append(p)
    for name in ('README.md','build.py','build-report.json','review_candidate.py','package_candidate.py','finalize_preview.py','finalize_revision_preview.py','prepare_zh_motion.py'):
        p=ROOT/name
        if p.is_file(): paths.append(p)
    for name in ('tests/candidate_qemu.py','tests/run_candidate_suite.py','tests/run_revision_suite.py','tests/capture_continuous.py','tests/README.md','tests/isolated_default_test.py','tests/snapshot_from_test_image.py','tests/selfcheck_isolation.py','integration-tests/run_wrapper.py','integration-tests/revision/run_wrapper.py','integration-tests/README.md'):
        p=ROOT/name
        if p.is_file(): paths.append(p)
    for folder in ('test-results','integration-tests'):
        for p in sorted((ROOT/folder).rglob('*')):
            if p.is_file() and p.suffix.lower() in ('.json','.log','.cfg'):
                paths.append(p)
    for name in ('build-tools/motion-native-runs/20261208-120314-460113-21244/motion-report.json',
                 'build-tools/motion-native-runs/20261208-115905-076525-21132/chinese-mask-audit.json'):
        p=ROOT/name
        if p.is_file(): paths.append(p)
    paths=sorted(set(paths))
    rows=[{'path':p.relative_to(ROOT).as_posix(),'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())} for p in paths]
    record={'finalizedAt':datetime.now().astimezone().isoformat(),'status':'CANDIDATE_REVIEW_PACKAGE_NOT_DEPLOYED',
        'binarySHA256':binary_hash,'sourcesSHA256':sources,'grubSHA256':review['grubSHA256'],'nativeCases':native['cases'],
        'motionNativeCases':motion['cases'],'motionNativeChecks':motion['checks'],
        'directIsolatedEFICases':evidence['directCasesPassed'],'isolatedGrubCases':evidence['grubCasesPassed'],
        'continuousCaptureSamples':evidence['framesCaptured'],'continuousEncodedStates':evidence['consecutivePixelSegments'],
        'physicalHardwareFPSMeasured':False,'fullPixelFrameCoverage':False,
        'actualReports':reports,'files':rows,'physicalUSBSystemBootTested':False,'wholeAcceptancePassed':False,
        'USBWritten':False,'internalDiskModified':False,'NVRAMModified':False,'rebootedHost':False,
        'note':'Candidate delta with source and evidence. Not a full USB boot image; no installer or deployment script. The ZIP includes the measured WebP, native-size Chinese save screenshot, status crop, and reports, but omits the large raw PPM set; raw samples remain in workspace test-results/cc-6f74e20038.'}
    manifest=ROOT/'candidate-manifest.json'
    manifest.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    archive=ROOT/'TriBoot-CtrlEnter-20261208-v2-final.zip'
    if archive.exists(): raise RuntimeError('Candidate archive already exists; inspect before replacing')
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in paths+[manifest]: z.write(p,p.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for row in rows:
            assert sha(z.read(row['path']))==row['sha256'],row['path']
    receipt={'archive':str(archive),'bytes':archive.stat().st_size,'sha256':sha(archive.read_bytes()),'files':len(paths)+1,'zipReadbackVerified':True,
             'manifestSHA256':sha(manifest.read_bytes()),'deployed':False,'physicalUEFITest':False}
    (ROOT/'package-receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(receipt,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
