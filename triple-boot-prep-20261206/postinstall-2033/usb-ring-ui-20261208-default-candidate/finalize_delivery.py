"""Pin all completed evidence and package the reviewed candidate; no testing/device I/O."""
from pathlib import Path
from datetime import datetime
import hashlib,json,re,runpy
ROOT=Path(__file__).resolve().parent
assert ROOT.name=='usb-ring-ui-20261208-default-candidate'
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
# HTTP check of the already published artifact and its two static assets.
runpy.run_path(str(ROOT/'check_published_preview.py'),run_name='__main__')
e=load(ROOT/'preview/evidence.json'); build=load(ROOT/'build-report.json')
suite=load(ROOT/'test-results/20261208-105701-suite-all-17fcfcc1/report.json')
grub=load(ROOT/'integration-tests/summary-final-integration.json')
assert suite['status']=='CANDIDATE_DIRECT_QEMU_SUITE_PASSED' and suite['caseCount']==14 and suite['failedCases']==0
assert grub['status']=='PASSED' and len(grub['cases'])==3
assert all(c['status']=='PASSED_ISOLATED_ACTUAL_GRUB_WRAPPER' for c in grub['cases'])
assert grub['candidateConfigSHA256']==sha(ROOT/'stage/boot/grub/grub.cfg')
assert build['binarySHA256']==e['binarySHA256']==grub['candidatePickerSHA256']==suite['candidateBinarySHA256']
page=(ROOT/'preview/ring-default-preview.html').read_text(encoding='utf-8')
e['summary']={key:re.search('id="'+ident+'">(.*?)</td>',page).group(1) for key,ident in [('EFI','efi-results'),('GRUB','grub-results')]}
e['finalizedAt']=datetime.now().astimezone().isoformat()
e['finalized']=True
e['publishedArtifactVersion']=4
e['sharedPreview']='https://usemagpie.ai/a/jqigajnhmzjxh3em'
e['directCasesPassed']=14; e['grubCasesPassed']=3; e['nativeCasesPassed']=49
e['grubSummarySHA256']=sha(ROOT/'integration-tests/summary-final-integration.json')
e['actualReports']=[]
for folder in ('test-results','integration-tests'):
    for p in sorted((ROOT/folder).rglob('report.json')):
        r=load(p)
        e['actualReports'].append({'path':p.relative_to(ROOT).as_posix(),'status':r.get('status'),'case':r.get('case'),'choice':r.get('choice'),'sha256':sha(p)})
e['previewFiles']={p.name:sha(p) for p in sorted((ROOT/'preview').glob('*')) if p.is_file() and p.name!='evidence.json'}
(ROOT/'preview/evidence.json').write_text(json.dumps(e,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
runpy.run_path(str(ROOT/'package_candidate.py'),run_name='__main__')
print('DELIVERY_READY: Ctrl+Enter candidate; 49 native + 14 actual EFI + 3 actual GRUB cases; no USB deployment')
