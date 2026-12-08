"""Bind final Ring + FirPE assets to isolated boot, motion and failure evidence.
Creates reviewable manifests only; never writes an attached USB or host boot state.
"""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,sys
R=Path(__file__).resolve().parent;Q=R/'usb-ring-ui-20261207'
PATHS=('EFI/TribootRing/Picker.efi','EFI/TribootRing/assets.bin','EFI/TribootRing/choice.env','boot/grub/grub.cfg')
CHOICES=('windows','macos','ubuntu','install','safe','firpe')
CASES=CHOICES+('escape','missing-assets','malformed-assets','missing-env','write-failure','stale-choice-reset','motion','performance','timeout')
OFFICIAL={'MD5':'1b887083efc8bbfb916487c7e5185ce2','SHA1':'859d9aa51766e9b399b1244b44d3c6b3573f9afb','CRC32':'50275eb3'}
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_text('utf-8-sig'))
def rel(p):return p.relative_to(Q).as_posix()
def save_new(p,obj):
    data=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    with p.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    require(p.read_bytes()==data,'Final report readback differs: '+str(p))
def report(case):
    p=Q/'test-results'
    files=sorted(p.glob('*/report.json'))
    matches=[f for f in files if load(f).get('case')==case and load(f).get('direct') is False and load(f).get('requestedResolution')==[2560,1600] and load(f).get('status')=='RING_UEFI_CASE_PASSED' and load(f).get('pickerSHA256')==sha((Q/'stage'/PATHS[0]).read_bytes()) and load(f).get('assetSHA256')==sha((Q/'stage'/PATHS[1]).read_bytes()) and load(f).get('productionConfigSHA256')==sha((Q/'stage'/PATHS[3]).read_bytes())]
    require(len(matches)==1,'Expected exactly one current passing case '+case+', found '+str(len(matches)))
    p=matches[0];r=load(p)
    require(r.get('physicalUEFITest') is False and r.get('hostDrivesExposed') is False and r.get('networkExposed') is False,'Ring case isolation missing: '+case)
    require(isinstance(r.get('screenshotsSHA256'),dict) and r['screenshotsSHA256'],'Ring case screenshots absent: '+case)
    for name,digest in r['screenshotsSHA256'].items():require(Path(name).name==name and name.lower().endswith('.png') and sha((p.parent/name).read_bytes())==digest,'Ring image changed: '+name)
    return p,r
def ev(*items):return {'passed':True,'evidence':list(dict.fromkeys(rel(Path(p)) for p in items))}
def main():
    rm=Q/'release-manifest.json';vs=Q/'validation-summary.json'
    require(not rm.exists() and not vs.exists(),'Release outputs already exist; inspect before replay')
    stage=Q/'stage';actual={p.relative_to(stage).as_posix() for p in stage.rglob('*') if p.is_file()}
    require(actual==set(PATHS),'Ring stage must have exactly four release files')
    rows=[]
    for path in PATHS:
        data=(stage/path).read_bytes();rows.append({'path':path,'bytes':len(data),'SHA256':sha(data)})
    hashes={r['path']:r['SHA256'] for r in rows};build=load(Q/'build-report.json')
    require(build.get('sourcesSHA256',{}).get('picker.c')==sha((Q/'src/picker.c').read_bytes()) and build.get('binarySHA256')==hashes[PATHS[0]] and build.get('warningsAsErrors') is True and build.get('optimization')=='O2' and build.get('subsystem')==10 and build.get('externalImports') is False,'Production EFI build/source binding differs')
    artwork=load(Q/'artwork-staging.json');require(artwork.get('assetSHA256')==hashes[PATHS[1]] and artwork.get('addedBootEntries')==['FirPE'] and artwork.get('status')=='RING_AND_FIRPE_ARTWORK_STAGED_NOT_RUNTIME_VERIFIED','Artwork/FirPE UI binding differs')
    expected_env=b'# GRUB Environment Block\ntriboot_choice=none\n';expected_env+=b'#'*(1024-len(expected_env));require(stage/PATHS[2] and (stage/PATHS[2]).read_bytes()==expected_env,'Release choice block is not clean/1024 bytes')
    cfg=(stage/PATHS[3]).read_text('utf-8');
    for text in ('triboot_dispatch_firpe','($usb)/EFI/FirPE/bootx64.efi',"triboot_choice" ,'Original OpenCore menu - recovery','UEFI firmware settings','fwsetup','triboot-original-opencore'):
        require(text in cfg,'Required Ring/fallback menu entry missing: '+text)
    require('triboot_dispatch_macos' in cfg and 'EFI/OC-MacDirect/OpenCore.efi' in cfg,'OpenCore-direct menu target missing')
    cases={case:report(case)[0] for case in CASES}
    for case in CHOICES:
        r=load(cases[case]);require(r.get('direct') is False and r.get('observedDispatch')==[case] and r.get('choiceEnvText','').find('triboot_choice='+case+'\n')>=0,'GRUB did not observe expected choice: '+case)
    timeout=load(cases['timeout']);require(timeout.get('observedDispatch')==['windows'] and 16<=timeout.get('renderToReturnSeconds',0)<=28,'15-second Windows timeout failed')
    for case in ('missing-assets','malformed-assets','missing-env','write-failure','stale-choice-reset','escape'):
        require(load(cases[case]).get('status')=='RING_UEFI_CASE_PASSED','Fallback case failed: '+case)
    frames=Q/'motion-frame-analysis.json';fr=load(frames);motion=cases['motion'];motionr=load(motion)
    require(fr.get('status')=='RING_REAL_CAROUSEL_AND_FIXED_CIRCLE_OBSERVED' and fr.get('pickerSHA256')==hashes[PATHS[0]] and fr.get('assetSHA256')==hashes[PATHS[1]] and fr.get('physicalUEFITest') is False and len(set(s['file'] for s in fr['samples']))>=6,'Real motion/fixed ring frame evidence differs')
    require(fr['sourceReport']==rel(motion) and fr['sourceReportSHA256']==sha(motion.read_bytes()) and fr['sourceSerialSHA256']==sha((motion.parent/'serial.log').read_bytes()),'Motion evidence source is not bound')
    performance=Q/'performance-analysis.json';pf=load(performance);perf=cases['performance'];perfr=load(perf)
    require(pf.get('status')=='RING_EMULATOR_FRAME_BUDGET_PASSED' and pf.get('softwareFrameBudgetPassed') is True and pf.get('over60HzWorkBudgetFrames')==0 and pf.get('sameEpisodeGapsOver16667Us')==0 and pf.get('telemetryFramesLost')==0 and pf.get('emulatorMeasurement') is True and pf.get('physicalHardwareFPSMeasured') is False and pf.get('physicalZeroDroppedFramesVerified') is False,'Strict emulator frame budget did not pass')
    require(pf['pickerSHA256']==hashes[PATHS[0]] and pf['assetSHA256']==hashes[PATHS[1]] and perfr.get('timingCapturePolicy')=='No QMP screendumps during the measured transition window' and pf.get('sourceReport')==rel(perf) and pf.get('sourceReportSHA256')==sha(perf.read_bytes()),'Performance measurement evidence source differs')
    modes=[]
    for expected in ((1280,800),(1920,1080)):
        found=[]
        for f in sorted((Q/'test-results').glob('*/report.json')):
            r=load(f)
            if r.get('case')=='escape' and r.get('direct') is True and r.get('syntheticPanelEDID') is True and r.get('requestedResolution')==list(expected) and r.get('pickerSHA256')==hashes[PATHS[0]] and r.get('assetSHA256')==hashes[PATHS[1]] and r.get('status')=='RING_UEFI_CASE_PASSED' and r.get('pickerRendered') is True and r.get('display',{}).get('rendered') is True:
                require(r.get('panelAdapterSHA256')==sha((Q/r['panelAdapter']).read_bytes()),'Synthetic EDID adapter digest differs');found.append(f)
        require(len(found)==1,'Expected exactly one scaling test at '+str(expected));modes.append(found[0])
    main_mode=motionr.get('requestedResolution');require(main_mode==[2560,1600] and motionr.get('pickerRendered') is True and motionr.get('display',{}).get('rendered') is True,'2560x1600 main mode failed')
    mac=Q/'macos-direct';mac_manifest=load(mac/'manifest.json');diff=load(mac/'config-whitelist-diff.json');readback=load(mac/'final-readback.json')
    mac_rows=mac_manifest.get('files');require(isinstance(mac_rows,list) and len(mac_rows)==146 and mac_manifest.get('ocvalidatepassed') is True and mac_manifest.get('runtimeMacBootVerified') is False and diff.get('passed') is True and readback.get('passed') is True,'macOS static package/readback evidence missing')
    require(sha((Q/'macos-direct/EFI/OC-MacDirect/OpenCore.efi').read_bytes())==mac_manifest['OpenCoreSHA256'] and sha((Q/'macos-direct/EFI/OC-MacDirect/config.plist').read_bytes())==mac_manifest['configSHA256'],'OpenCore candidate hash differs')
    firpe_run=Q/'firpe-addition/test-results/20261208-013212-isolated-ac6e21/report.json';firpe=load(firpe_run);firpe_manifest=load(Q/'firpe-addition/manifest.json');firpe_source=load(Q/'firpe-source/payload-manifest.json');download=load(Q/'firpe-source/download-status.json')
    require(firpe.get('status')=='FIRPE_QEMU_BOOT_PASSED_NOT_PHYSICAL' and firpe.get('case')=='firpe' and firpe.get('desktopVisible') is True and firpe.get('visualReview',{}).get('passed') is True and firpe.get('physicalUEFITest') is False and firpe.get('physicalFirPEBootVerified') is False,'FirPE QEMU visual acceptance missing')
    require(firpe_run.is_file() and firpe_run.parent.joinpath('report-pre-visual-review.json').is_file(),'FirPE final report and original pending report archive missing')
    require(load(firpe_run.parent/'report-pre-visual-review.json').get('status')=='FIRPE_ISOLATED_CAPTURE_PENDING_VISUAL_REVIEW','Original FirPE pending report archive is unexpected')
    require(firpe.get('sourcePackageSHA256')==firpe_source['sourcePackageSHA256']==download['actual']['SHA256'] and firpe.get('sourceISOSHA256')==firpe_source['sourceISOSHA256'] and firpe.get('sourcePayloadManifestSHA256')==sha((Q/'firpe-source/payload-manifest.json').read_bytes()),'FirPE source binding differs')
    require(firpe.get('deployedFiles')==firpe_manifest['deployedFiles'] and firpe.get('deployedPayloadSHA256')==firpe_manifest['deployedPayloadSHA256'] and firpe.get('ringConfigSHA256')==hashes[PATHS[3]] and firpe.get('ringPickerSHA256')==hashes[PATHS[0]],'FirPE payload/UI binding differs')
    dispatch=Q/firpe['ringFirPEDispatchReport'];dr=load(dispatch)
    require(dr.get('case')=='firpe' and dr.get('observedDispatch')==['firpe'] and dr.get('status')=='RING_UEFI_CASE_PASSED' and firpe.get('ringFirPEDispatchReportSHA256')==sha(dispatch.read_bytes()),'Current Ring FirPE dispatcher test differs')
    require(firpe.get('ringPerformanceCaseSHA256')==sha(perf.read_bytes()) and firpe.get('firpeAdditionManifestSHA256')==sha((Q/'firpe-addition/manifest.json').read_bytes()),'FirPE report is not bound to finalized release evidence')
    screenshots=firpe.get('screenshotsSHA256',{});require(firpe.get('desktopScreenshot')=='firpe-140.png' and firpe.get('desktopScreenshotSHA256')==screenshots.get('firpe-140.png') and screenshots.get('firpe-180.png') and firpe.get('visualReview',{}).get('reviewedBy')=='lead','FirPE screenshot/visual review record differs')
    for name,digest in screenshots.items():require(sha((firpe_run.parent/name).read_bytes())==digest,'FirPE QEMU screenshot bytes differ: '+name)
    firpe_deployed=sorted(firpe_manifest['deployedFiles'],key=lambda r:r['path']);manifest_sha=sha((Q/'firpe-source/payload-manifest.json').read_bytes())
    external={'name':'FirPE 2.0.2','status':'FIRPE_QEMU_BOOT_PASSED_NOT_PHYSICAL','sourcePackageSHA256':firpe_source['sourcePackageSHA256'],'sourceISOSHA256':firpe_source['sourceISOSHA256'],'sourceManifestSHA256':manifest_sha,'sourceOfficialHashes':OFFICIAL,'transportRepositoryOfficial':False,'transportContentMatchedOfficialHashes':True,'deployedFiles':firpe_deployed,'testEvidence':rel(firpe_run),'testEvidenceSHA256':sha(firpe_run.read_bytes())}
    tests={
        'productionPE':ev(Q/'build-report.json',Q/'src/picker.c',Q/'src/efi_min.h',Q/'src/motion.h'),
        'carouselMotion':ev(frames,motion,motion.parent/'serial.log'),
        'fixedRing':ev(frames,motion,*[motion.parent/n for n in load(motion)['screenshotsSHA256'] if n.startswith(('move-','retarget-'))]),
        'measuredFrameBudget':ev(performance,perf,perf.parent/'serial.log',Q/'tests/analyze_ring_performance.py'),
        'nativeModeAndScaling':ev(modes[0],modes[1],motion),
        'grubReturnDispatch':ev(*(cases[c] for c in CHOICES),Q/'stage/boot/grub/grub.cfg'),
        'keyboardNavigation':ev(motion,frames),
        'rescueNavigation':ev(motion,cases['firpe'],cases['escape'],Q/'stage/boot/grub/grub.cfg'),
        'timeout15s':ev(cases['timeout']),
        'escapeFallback':ev(cases['escape'],Q/'stage/boot/grub/grub.cfg'),
        'assetFallback':ev(cases['missing-assets'],cases['malformed-assets']),
        'environmentFallback':ev(cases['missing-env'],cases['write-failure']),
        'staleChoiceReset':ev(cases['stale-choice-reset']),
        'macOSDirectStatic':ev(Q/'macos-direct/manifest.json',Q/'macos-direct/final-readback.json',Q/'macos-direct/config-whitelist-diff.json',Q/'macos-direct/ocvalidate-candidate.txt',cases['macos'],cases['escape']),
        'firpeBoot':ev(firpe_run,*[firpe_run.parent/name for name in screenshots],dispatch,Q/'stage/boot/grub/grub.cfg',Q/'firpe-addition/manifest.json',Q/'firpe-source/payload-manifest.json')}
    require(len(tests)==15 and all(v['passed'] and v['evidence'] for v in tests.values()),'Incomplete acceptance matrix')
    at=datetime.now().astimezone().isoformat();manifest={'finalizedAt':at,'status':'RING_AND_FIRPE_TESTED_RELEASE_NOT_DEPLOYED','files':rows,'priorMenuSHA256':'9a58c352e396522b5df3b3a507e6d781c39f58b9f841a0bdec0f40b7f64401c8','priorManifestSHA256':'9551186f31eb2049cd307049d0772355751f36a29665fa708d6d79a78ceb9bc6'}
    summary={'validatedAt':at,'status':'RING_RELEASE_VALIDATION_PASSED','releaseFiles':rows,'tests':tests,'externalPayload':external,'physicalUEFITest':False,'physicalFirPEBootVerified':False,'physicalHardwareFPSMeasured':False,'physicalZeroDroppedFramesVerified':False,'actualOSBootTested':False,'macOSDirectPhysicallyVerified':False,'actualFirPEBootTestedInQEMU':True,'firpeQEMUDtoVisible':True,'nativeOutputModesSoftwareTested':[[2560,1600],[1920,1080],[1280,800]],'integratedGRUBCases':len(CASES),'frameBudget':{'status':pf['status'],'framesMeasured':pf['framesMeasured'],'renderAndPresentUs':pf['renderAndPresentUs'],'sameEpisodeGapUs':pf['sameEpisodeGapUs'],'over60HzWorkBudgetFrames':pf['over60HzWorkBudgetFrames'],'over120HzWorkBudgetFrames':pf['over120HzWorkBudgetFrames'],'telemetryFramesLost':pf['telemetryFramesLost'],'emulatorMeasurement':True,'physicalHardwareFPSMeasured':False},'motionAnalysis':{'status':fr['status'],'distinctCarouselFramebufferSamples':fr['distinctCarouselFramebufferSamples'],'fixedCircleLogicalCenter':fr['fixedCircleLogicalCenter']},'USBWritten':False,'restartRequested':False,'wholeAcceptancePassed':False,'notes':['QEMU/OVMF TCG shows current FirPE payload can reach WinPE desktop. This is not physical UEFI acceptance.','At 2560x1600 emulator software work had zero frames over 16.667ms; this does not prove a physical display refresh rate or zero missed scanout frames.','Original USB EFI/BOOT, preexisting GRUB assets, internal EFI/BCD/NVRAM, partition table, and boot order were not changed.','Internal boot-menu migration and boot-order priority remain deferred until the user completes physical USB acceptance of Windows/macOS/installed Ubuntu and FirPE.']}
    save_new(rm,manifest);save_new(vs,summary)
    print(json.dumps({'status':summary['status'],'releaseFiles':rows,'tests':list(tests),'externalPayload':{k:v for k,v in external.items() if k not in ('deployedFiles',)},'frameBudget':summary['frameBudget'],'USBWritten':False},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
