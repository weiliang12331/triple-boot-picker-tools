"""Bind only observed passing runtime evidence to the exact four release files."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,sys,argparse
BASE=Path(__file__).resolve().parent
M=BASE/'usb-motion-ui-20261207'
sys.path.insert(0,str(M/'tests'))
from fat_image import read_file
CHOICES=('windows','macos','ubuntu','install','safe','firmware')
CASES=CHOICES+('timeout','escape','missing-assets','malformed-assets','missing-env','write-failure','stale-choice-reset')
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_text('utf-8'))
def rel(p):return p.relative_to(M).as_posix()
def put(p,obj,supersede=False):
 data=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()
 if p.exists():
  require(supersede and not (BASE/'boot-final-20261207/usb-motion-deployment-20261207.json').exists(),'Cannot replace consumed release')
  old=p.read_bytes();backup=M/(p.stem+'.superseded-'+sha(old)[:16]+p.suffix)
  with backup.open('xb') as f:f.write(old);f.flush();os.fsync(f.fileno())
  require(backup.read_bytes()==old,'Superseded release backup differs')
  temp=p.with_name(p.name+'.revision.tmp')
  with temp.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
  require(p.read_bytes()==old and temp.parent.resolve()==p.parent.resolve(),'Release changed during revision')
  os.replace(temp,p)
 else:
  with p.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
 require(p.read_bytes()==data,'Release output differs')
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--supersede-unconsumed',action='store_true');args=parser.parse_args()
 require(args.supersede_unconsumed or (not (M/'release-manifest.json').exists() and not (M/'validation-summary.json').exists()),'Release already finalized; inspect, do not replay')
 paths=['EFI/TribootMotion/Picker.efi','EFI/TribootMotion/assets.bin','EFI/TribootMotion/choice.env','boot/grub/grub.cfg']
 rows=[{'path':p,'bytes':(M/'stage'/p).stat().st_size,'SHA256':sha((M/'stage'/p).read_bytes())} for p in paths]
 hashes={r['path']:r['SHA256'] for r in rows}
 build=load(M/'build-report.json');require(build['binarySHA256']==hashes[paths[0]] and build['subsystem']==10 and not build['externalImports'],'Production EFI differs from build')
 for p,h in build['sourcesSHA256'].items():require(sha((M/'src'/p).read_bytes())==h,'EFI source changed since compile')
 math=load(M/'tests/motion-math-result.json');require(math['compiledNativeTestExit']==0 and math['cases']==8 and math['sourceSHA256']==build['sourcesSHA256']['motion.h'],'Compiled motion math assertions not bound')
 direct={}
 for p in sorted((M/'test-results').glob('*/report.json')):
  r=load(p)
  if r.get('status')=='ISOLATED_NATIVE_PICKER_CASE_PASSED':direct[r['case']]=(p,r)
 require(set(direct)==set(('motion','timeout','select','escape','missing-assets','missing-env')),'Direct EFI case set incomplete')
 for case,(p,r) in direct.items():
  require(r['physicalUEFITest'] is False and r['hostDrivesExposed'] is False,'Direct test is not isolated')
  require(sha(read_file(p.parent/'isolated-fat32.img','EFI/BOOT/BOOTX64.EFI'))==hashes[paths[0]],'Historical direct test binary differs from release')
  if case!='missing-assets':require(sha(read_file(p.parent/'isolated-fat32.img','EFI/TribootMotion/assets.bin'))==hashes[paths[1]],'Historical direct assets differ')
 frames=direct['motion'][0].parent/'frame-analysis.json';f=load(frames)
 require(f['status']=='REAL_QEMU_FRAMEBUFFER_HIGHLIGHT_MOTION_OBSERVED','No measured real framebuffer motion')
 for group in ('move-down','retarget'):require(len(set(x['highlightTop'] for x in f['groups'][group] if x['highlightTop'] is not None))>=3,'Insufficient intermediate frames')
 integration={};rejected=[]
 for p in sorted((M/'integration-results').glob('*/report.json')):
  r=load(p)
  if r.get('status')!='GRUB_PICKER_RETURN_DISPATCH_CASE_PASSED':continue
  if r.get('productionConfigSHA256')!=hashes[paths[3]] or 'syntax error' in r.get('serialText','') or 'Incorrect command' in r.get('serialText',''):
   rejected.append(rel(p));continue
  require(r['pickerSHA256']==hashes[paths[0]] and r['assetSHA256']==hashes[paths[1]],'Integration release binding differs')
  require(r['physicalUEFITest'] is False and r['hostDrivesExposed'] is False and r['networkExposed'] is False,'Integration isolation missing')
  require('TEST_AFTER_WRAPPER' in r['serialText'] and 'TEST_ROOT_RESTORED=yes' in r['serialText'] and 'TEST_ROOT_RESTORED=no' not in r['serialText'],'Actual return/root proof absent')
  expected='windows' if r['case']=='timeout' else (r['case'] if r['case'] in CHOICES else None)
  require(r['observedDispatch']==([expected] if expected else []),'Wrong integration dispatch')
  integration[r['case']]=(p,r)
 require(set(integration)==set(CASES),'Clean, exact-release GRUB cases missing: '+repr(set(CASES)-set(integration)))
 def ev(*items):return {'passed':True,'evidence':[rel(p) for p in items]}
 def ip(case):return integration[case][0]
 tests={
 'productionPE':ev(M/'build-report.json'),
 'timeout15s':ev(direct['timeout'][0],ip('timeout')),
 'motionFrames':ev(frames,M/'tests/motion-math-result.json'),
 'keyboardNavigation':ev(direct['motion'][0],direct['select'][0],ip('macos'),ip('ubuntu')),
 'rescueNavigation':ev(direct['motion'][0],ip('install'),ip('safe'),ip('firmware')),
 'choicePersistence':ev(*(ip(c) for c in CHOICES)),
 'grubReturnDispatch':ev(*(ip(c) for c in CHOICES)),
 'escapeFallback':ev(ip('escape')),
 'missingAssetsFallback':ev(ip('missing-assets')),
 'malformedAssetsFallback':ev(ip('malformed-assets')),
 'writeFailureFallback':ev(direct['missing-env'][0],ip('missing-env'),ip('write-failure')),
 'staleChoiceReset':ev(ip('stale-choice-reset'))}
 manifest={'finalizedAt':datetime.now().astimezone().isoformat(),'status':'TESTED_RELEASE_NOT_DEPLOYED','files':rows,'priorMenuSHA256':'cbe8c2de32992e889be703984ae22ea18db02e0a54f85971c5417178b6e3b288','priorManifestSHA256':'a913a76c6835484d256830488c5f5d2f1b95c6baadf013981d43e7a6e9a5abd9'}
 summary={'validatedAt':manifest['finalizedAt'],'status':'MOTION_RELEASE_VALIDATION_PASSED','releaseFiles':rows,'physicalUEFITest':False,'tests':tests,'directEFIReportsBoundToReleaseImages':6,'cleanGRUBIntegrationCases':len(integration),'compiledMotionAssertions':8,'actualOSBootTested':False,'physicalHardwareFPSMeasured':False,'writeFailureCoverage':'Missing choice file and invalid-size existing block rejection; not hardware I/O fault injection','historicalReportsExcludedForParserErrorsOrOldConfig':rejected,'sourceSHA256':build['sourcesSHA256'],'testCodeSHA256':sha((M/'tests/qemu_grub_integration.py').read_bytes()),'USBWritten':False,'restartRequested':False,'wholeAcceptancePassed':False}
 summary['fallbackMode']='Readable firmware console with original six system/rescue entry bodies; old theme preserved but disabled on fallback'
 summary['generatorSHA256']=sha((BASE/'stage-usb-motion-ui-20261207.py').read_bytes())
 summary['fallbackReason']='Exact production graphics fallback observation revealed washed-out right-side GRUB theme; normal native picker bypasses this alpha path'
 put(M/'release-manifest.json',manifest,args.supersede_unconsumed);put(M/'validation-summary.json',summary,args.supersede_unconsumed)
 print(json.dumps({'status':summary['status'],'cleanGRUBCases':len(integration),'files':rows,'physicalUEFITest':False},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
