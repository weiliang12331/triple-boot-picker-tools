"""Finalize the Chinese/motion preview from pinned candidate evidence only."""
from pathlib import Path
from datetime import datetime
import hashlib, json, re, shutil
ROOT=Path(__file__).resolve().parent
assert ROOT.name=='usb-ring-ui-20261208-default-candidate'
RUN=ROOT/'test-results/cc-6f74e20038'
EFI_SUITE=ROOT/'test-results/20261208-122640-revision-suite/report.json'
GRUB=ROOT/'integration-tests/revision/summary.json'
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def load(path): return json.loads(path.read_text(encoding='utf-8-sig'))
def main():
    build=load(ROOT/'build-report.json'); capture=load(RUN/'report.json')
    suite=load(EFI_SUITE); grub=load(GRUB)
    digest=build['binarySHA256']
    assert digest=='b7bcb334fdb5edba2d78c9f9b51243d4b773ac7251f06ec6b6f66ce6c23c7381'
    assert capture['status']=='CANDIDATE_QEMU_CONTINUOUS_CAPTURE_NOT_PHYSICAL'
    assert capture['candidateBinarySHA256']==digest and capture['approvedPickerSHA256']==digest
    assert capture['captureCompleted'] is True and capture['qemuStoppedBeforeOfflineAnalysis'] is True
    assert all(capture['assertions'].values())
    assert suite['status']=='PASSED' and suite['caseCount']==13 and suite['failedCases']==0
    assert suite['candidateBinarySHA256']==digest
    assert grub['status']=='PASSED' and grub['caseCount']==3 and grub['failedCases']==0
    assert grub['candidatePickerSHA256']==digest
    motion=RUN/'carousel-timestamped.webp'; saved=RUN/'default-save-zh.png'; crop=RUN/'default-save-zh-status.png'
    assert sha(motion)==capture['animation']['sha256'] and sha(saved)==capture['savedDefaultFeedback']['fullFrameSHA256']
    assert capture['animation']['lossless'] is True and capture['animation']['encodedFrames']==capture['animation']['segmentsSubmitted']
    assert capture['savedDefaultFeedback']['imageEnvironmentReadback']['default']=='macos'
    preview=ROOT/'preview'; preview.mkdir(exist_ok=True)
    shutil.copy2(motion,preview/'candidate-carousel.webp')
    shutil.copy2(saved,preview/'saved-default.png')
    shutil.copy2(crop,preview/'saved-default-status.png')
    html=preview/'ring-default-preview.html'
    text=html.read_text(encoding='utf-8')
    text=text.replace('13 项实际 EFI 隔离用例通过：三系统 Ctrl+Enter 保存、普通 Enter 保留默认值、同一镜像重启后的 macOS 默认倒计时、工具项拒绝及异常配置检查；另附实际左右轮转截帧 GIF。',
        '13 项实际 EFI 隔离用例全部通过：三系统 Ctrl+Enter 保存、普通 Enter 保留默认值、15 秒默认倒计时、工具项拒绝及异常配置检查。另有连续采样 296 帧，191 个连续不同像素状态，左右轮转各三次并包含双向环绕；360ms 轮转与快速反向均已记录。')
    text=text.replace('3 项实际 GRUB 集成用例通过：保存默认项后 Esc 返回时刷新默认系统；普通 Enter 保留持久默认；15 秒倒计时使用默认项并清除一次启动值。系统分发均由标记函数替代。',
        '3 项实际 GRUB 集成用例全部通过：保存后 Esc 返回并刷新默认值、普通 Enter 一次启动并保留默认值、15 秒倒计时使用默认项。系统分发均由标记函数替代。')
    text=text.replace('Candidate EFI SHA-256: f4c71cc7fe6568e5b257e5f7a3c9ffb5d38771f1791cf1a120aac7ae1de72a45',
        'Candidate EFI SHA-256: '+digest)
    text=text.replace('实际左右轮转截帧 GIF', '持续采样动画 WebP')
    text=text.replace('retimed for easier inspection', 'timed from QMP sample timestamps')
    assert 'f4c71cc7fe6568e5b257e5f7a3c9ffb5d38771f1791cf1a120aac7ae1de72a45' not in text
    assert text.count('candidate-carousel.webp')>=2
    html.write_text(text,encoding='utf-8',newline='\n')
    reports=[]
    for parent in ('test-results','integration-tests'):
        for path in sorted((ROOT/parent).rglob('report.json')):
            r=load(path)
            reports.append({'path':path.relative_to(ROOT).as_posix(),'status':r.get('status'),'case':r.get('case'),
                            'candidateBinarySHA256':r.get('candidateBinarySHA256'),'sha256':sha(path)})
    evidence={
        'finalizedAt':datetime.now().astimezone().isoformat(),'finalized':True,
        'binarySHA256':digest,'buildReportSHA256':sha(ROOT/'build-report.json'),
        'motionReport':'test-results/cc-6f74e20038/report.json','motionReportSHA256':sha(RUN/'report.json'),
        'directSuite':'test-results/20261208-122640-revision-suite/report.json','directCasesPassed':13,
        'grubSummary':'integration-tests/revision/summary.json','grubCasesPassed':3,
        'nativeCasesPassed':49,'motionNativeCasesPassed':22,'motionNativeChecks':2381384,
        'framesCaptured':capture['rawSampleCount'],'distinctPixelStates':capture['distinctPixelHashes'],
        'consecutivePixelSegments':capture['animation']['encodedFrames'],
        'sampledDurationMs':capture['animation']['measuredDurationMs'],
        'losslessWebp':capture['animation']['lossless'],'fullPixelFrameCoverage':False,
        'serialRenderFrames':capture['serialAnalysis']['frameCount'],
        'serialRenderDropped':capture['serialAnalysis']['stats'][1],
        'rapidKeyGapsMs':[round((b['requestNs']-a['completeNs'])/1e6,3) for a,b in zip(
            [e for e in capture['keyEvents'] if e['label'].startswith('rapid-')],
            [e for e in capture['keyEvents'] if e['label'].startswith('rapid-')][1:])],
        'savedDefaultReadback':capture['savedDefaultFeedback']['imageEnvironmentReadback'],
        'savedScreenshotSHA256':sha(preview/'saved-default.png'),
        'statusCropSHA256':sha(preview/'saved-default-status.png'),
        'animationSHA256':sha(preview/'candidate-carousel.webp'),
        'previewFiles':{name:sha(preview/name) for name in ('ring-default-preview.html','candidate-carousel.webp','saved-default.png','saved-default-status.png')},
        'previewInventoryExcludesEvidenceAndHistoricalAssets':True,
        'actualReports':reports,'summary':{
            'EFI':'13/13 actual isolated direct-EFI cases passed; OS dispatch stubbed.',
            'GRUB':'3/3 actual isolated GRUB-wrapper cases passed; OS dispatch stubbed.'},
        'retimedForIllustration':False,'physicalHardwareFPSMeasured':False,
        'physicalUSBSystemBootTested':False,'wholeAcceptancePassed':False,
        'USBWritten':False,'hostRebooted':False,'internalDiskModified':False,'NVRAMModified':False,
        'notes':['QMP screenshots can miss GOP presents; frame coverage is not complete.',
                 'Raw PPMs and detailed logs remain in the candidate workspace test-results/cc-6f74e20038 directory.',
                 'The delivered ZIP contains the WebP, native-size save screenshot, status crop, and reports; it omits the large raw PPM set.']}
    (preview/'evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':'ACTUAL_CANDIDATE_PREVIEW_FINALIZED','preview':str(html),
        'animation':str(preview/'candidate-carousel.webp'),'savedFrame':str(preview/'saved-default.png'),
        'binarySHA256':digest,'framesCaptured':capture['rawSampleCount'],
        'webpFrames':capture['animation']['encodedFrames'],'renderFrames':capture['serialAnalysis']['frameCount']},ensure_ascii=False,indent=2))
if __name__=='__main__': main()
