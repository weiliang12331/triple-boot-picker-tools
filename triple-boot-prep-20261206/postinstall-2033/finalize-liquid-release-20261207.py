"""Finalize an exact production release after UEFI/GRUB, image and timing checks."""
from pathlib import Path
from datetime import datetime
import hashlib,importlib.util,json,os
R=Path(__file__).resolve().parent;L=R/'usb-liquid-ui-20261207'
CHOICES=('windows','macos','ubuntu','install','safe','firmware')
CASES=CHOICES+('timeout','escape','missing-assets','malformed-assets','missing-env','write-failure','stale-choice-reset','motion','performance')
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text('utf-8-sig'))
def require(b,s):
 if not b:raise RuntimeError(s)
def evidence(*paths):return {'passed':True,'evidence':list(dict.fromkeys(p.relative_to(L).as_posix() for p in paths))}
def put(p,v):
 b=(json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode()
 with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 require(p.read_bytes()==b,'Release readback differs')
def inside(rel):
 p=L/rel;require(p.is_file() and p.resolve().is_relative_to(L.resolve()),'Evidence escaped or absent');return p

def main():
 require(not (L/'release-manifest.json').exists() and not (L/'validation-summary.json').exists(),'Already finalized; inspect before changing release')
 paths=['EFI/TribootLiquid/Picker.efi','EFI/TribootLiquid/assets.bin','EFI/TribootLiquid/choice.env','boot/grub/grub.cfg']
 rows=[{'path':p,'bytes':(L/'stage'/p).stat().st_size,'SHA256':sha((L/'stage'/p).read_bytes())} for p in paths];hashes={r['path']:r['SHA256'] for r in rows}
 build=read(L/'build-report.json');require(build['binarySHA256']==hashes[paths[0]] and build['warningsAsErrors'] and build['optimization']=='O2' and not build['externalImports'],'Production compile binding differs')
 for name,h in build['sourcesSHA256'].items():require(sha(inside('src/'+name).read_bytes())==h,'Source changed since compile: '+name)
 artwork=read(L/'artwork-approved-staging.json');require(artwork['assetSHA256']==hashes[paths[1]] and artwork['confirmedRenderSHA256']=='8f9d35c083da95bb5a39779db0f7a9173c984f3fe8ad65c7e6e21f4d0c87849b','Confirmed artwork binding differs')
 passing={};modes={}
 def valid_report(p):
  t=read(p)
  require(t['status']=='LIQUID_UEFI_CASE_PASSED' and t['pickerSHA256']==hashes[paths[0]] and t['assetSHA256']==hashes[paths[1]] and t['productionConfigSHA256']==hashes[paths[3]],'Case release binding differs: '+str(p))
  require(t['physicalUEFITest'] is False and t['hostDrivesExposed'] is False and t['networkExposed'] is False,'Test isolation missing')
  require(isinstance(t.get('screenshotsSHA256'),dict) and t['screenshotsSHA256'],'Case screenshot binding absent')
  for n,h in t['screenshotsSHA256'].items():
   require(Path(n).name==n and n.endswith('.png') and sha((p.parent/n).read_bytes())==h,'Case screenshot differs: '+n)
  return t
 for p in sorted((L/'test-results').glob('*/report.json')):
  t=read(p)
  if t.get('status')!='LIQUID_UEFI_CASE_PASSED' or t['pickerSHA256']!=hashes[paths[0]] or t['assetSHA256']!=hashes[paths[1]] or t['productionConfigSHA256']!=hashes[paths[3]]:continue
  t=valid_report(p)
  if not t['direct']:
   require(all(m in t.get('serialText','') for m in ('TEST_AFTER_WRAPPER','TEST_ROOT_RESTORED=yes')) and 'syntax error' not in t['serialText'] and 'Incorrect command' not in t['serialText'],'Actual GRUB return/parse proof missing')
   passing[t['case']]=p
  if t['pickerRendered']:
   d=t['display'];require([d['width'],d['height']]==t['requestedResolution'],'Simulated native panel mismatch')
   require(min(d['logoPixels'])>150*d['scale']**2,'Logos absent or incorrectly scaled');modes[tuple(t['requestedResolution'])]=p
 require(set(CASES).issubset(passing),'Missing integrated cases '+repr(set(CASES)-set(passing)))
 require(set(((2560,1600),(1920,1080),(1280,800))).issubset(modes),'Missing scaling/native EDID runs')
 frames=L/'motion-frame-analysis.json';fr=read(frames)
 require(fr['status']=='LIQUID_REAL_FRAME_MOTION_OBSERVED' and fr['pickerSHA256']==hashes[paths[0]] and fr['assetSHA256']==hashes[paths[1]],'Moving glass evidence missing')
 motion_source=inside(fr['sourceReport']);valid_report(motion_source)
 require(motion_source==passing['motion'] and sha((motion_source.parent/'serial.log').read_bytes())==fr['sourceSerialSHA256'],'Motion source binding differs')
 performance=L/'performance-analysis.json';pf=read(performance);perfsource=inside(pf['sourceReport']);pt=valid_report(perfsource)
 require(pt['case']=='performance' and pt['timingCapturePolicy']=='No QMP screendumps during the measured transition window','Timing measurement scope differs')
 require(sha(perfsource.read_bytes())==pf['sourceReportSHA256'] and sha((perfsource.parent/'serial.log').read_bytes())==pf['sourceSerialSHA256'],'Timing report/serial binding differs')
 analyzer=L/'tests/analyze_liquid_performance.py';require(sha(analyzer.read_bytes())==pf.get('analyzerSHA256'),'Timing analysis implementation binding absent or changed')
 spec=importlib.util.spec_from_file_location('release_frame_analysis',analyzer);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);recomputed=module.analyze(perfsource.parent)
 for name,value in recomputed.items():
  if name!='analyzedAt':require(pf.get(name)==value,'Timing result differs from current strict analyzer: '+name)
 require(pf['status']=='LIQUID_EMULATOR_FRAME_BUDGET_PASSED' and pf['softwareFrameBudgetPassed'] is True and pf['over60HzWorkBudgetFrames']==0 and pf['sameEpisodeGapsOver16667Us']==0 and pf['telemetryFramesLost']==0,'Renderer work/cadence failed strict 16.667ms budget')
 tests={'productionPE':evidence(L/'build-report.json'),'confirmedLogoArtwork':evidence(L/'artwork-approved-staging.json'),'nativeModeAndScaling':evidence(*modes.values()),'motionFrames':evidence(frames,motion_source,motion_source.parent/'serial.log',L/'tests/analyze_liquid_frames.py'),'measuredFrameBudget':evidence(performance,perfsource,perfsource.parent/'serial.log',analyzer),'keyboardNavigation':evidence(passing['windows'],passing['macos'],passing['ubuntu'],passing['motion']),'rescueNavigation':evidence(passing['install'],passing['safe'],passing['firmware'],passing['motion']),'timeout15s':evidence(passing['timeout']),'grubReturnDispatch':evidence(*(passing[c] for c in CHOICES)),'escapeFallback':evidence(passing['escape']),'missingAssetsFallback':evidence(passing['missing-assets']),'malformedAssetsFallback':evidence(passing['malformed-assets']),'writeFailureFallback':evidence(passing['missing-env'],passing['write-failure']),'staleChoiceReset':evidence(passing['stale-choice-reset'])}
 for mode,p in modes.items():
  if read(p).get('syntheticPanelEDID'):
    t=read(p);adapter=inside(t['panelAdapter'])
    require(sha(adapter.read_bytes())==t['panelAdapterSHA256'],'Synthetic panel adapter digest differs')
    record=tests.setdefault('syntheticNativePanelEDID',{'passed':True,'evidence':[]})
    record['evidence']=list(dict.fromkeys(record['evidence']+evidence(p,L/'tests/panel_edid_loader.c',adapter)['evidence']))
 at=datetime.now().astimezone().isoformat();manifest={'finalizedAt':at,'status':'LIQUID_TESTED_RELEASE_NOT_DEPLOYED','files':rows,'priorMenuSHA256':'8fc9133db6ca3f2f388f03ea9a7d4de5da6c9ec39e82a42a7c2ff00131740b6f','priorManifestSHA256':'40501a73b7dcc54889eafa5ec6e8d7459d12781d860802f5499822d77e396fd6'}
 summary={'validatedAt':at,'status':'LIQUID_RELEASE_VALIDATION_PASSED','releaseFiles':rows,'tests':tests,'sourcesSHA256':build['sourcesSHA256'],'physicalUEFITest':False,'physicalHardwareFPSMeasured':False,'actualOSBootTested':False,'physicalZeroDroppedFramesVerified':False,'integratedCases':len(passing),'simulatedNativeOutputModes':[list(m) for m in modes],'performanceSummary':{k:pf[k] for k in ('framesMeasured','renderAndPresentUs','adjacentActiveFrameStartGapUs','over60HzWorkBudgetFrames','over120HzWorkBudgetFrames','sameEpisodeGapsOver16667Us','softwareFrameBudgetPassed','emulatorMeasurement')},'userConfirmedPriorBlackBlocksGone':True,'priorPhysicalFeedback':'physical-feedback-prior-motion.json','newPhysicalAppearanceVerified':False,'fallbackMode':'Readable original console entries','writeFailureCoverage':'Missing/invalid-size choice rejection, not hardware I/O fault injection','USBWritten':False,'restartRequested':False,'wholeAcceptancePassed':False}
 put(L/'release-manifest.json',manifest);put(L/'validation-summary.json',summary);print(json.dumps({'status':summary['status'],'cases':len(passing),'modes':summary['simulatedNativeOutputModes'],'performance':summary['performanceSummary'],'files':rows},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
