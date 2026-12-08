"""Summarize exact production EFI rendering and same-animation frame cadence."""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,json,re
import numpy as np
L=Path(__file__).resolve().parents[1]

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def stats(values):
    a=np.asarray(values,dtype=np.float64)
    if not len(a):
        return {'samples':0}
    return {'samples':len(a),'min':float(a.min()),'median':float(np.median(a)),
            'p95':float(np.percentile(a,95)),'p99':float(np.percentile(a,99)),'max':float(a.max())}

def analyze(run):
    report=json.loads((run/'report.json').read_text('utf-8-sig'))
    if report.get('status')!='LIQUID_UEFI_CASE_PASSED' or report.get('case')!='performance':
        raise RuntimeError('Require a passing performance run')
    binary=L/'stage/EFI/TribootLiquid/Picker.efi'
    assets=L/'stage/EFI/TribootLiquid/assets.bin'
    if report['pickerSHA256']!=sha(binary) or report['assetSHA256']!=sha(assets):
        raise RuntimeError('Run does not match current release')
    text=(run/'serial.log').read_text('utf-8',errors='replace')
    frames=[]
    for m in re.finditer(r'TBUI_FRAME (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)',text):
        row=list(map(int,m.groups()))
        frames.append(dict(zip(('timestampUs','drawUs','presentUs','dirtyPixels','focusX','episode'),row)))
    if len(frames)<100:
        raise RuntimeError('Insufficient measured transition frames')
    starts=[b['timestampUs']-a['timestampUs'] for a,b in zip(frames,frames[1:]) if a['episode']==b['episode']]
    if not starts or any(b['timestampUs']<=a['timestampUs'] or b['episode']<a['episode'] for a,b in zip(frames,frames[1:])):
        raise RuntimeError('Invalid animation episode sequence')
    telemetry=re.findall(r'TBUI_STATS (\d+) (\d+)',text)
    if len(telemetry)!=1:
        raise RuntimeError('Missing or duplicated telemetry summary')
    count,lost=map(int,telemetry[0])
    if count!=len(frames)+lost:
        raise RuntimeError('Truncated telemetry stream')
    total=[f['drawUs']+f['presentUs'] for f in frames]
    frame_summary=stats(total)
    gap_summary=stats(starts)
    budget=16667
    passed=frame_summary['max']<=budget and gap_summary['max']<=budget and lost==0
    modes=re.findall(r'TBUI_MODE [\d ]+',text)
    return {
        'analyzedAt':datetime.now().astimezone().isoformat(),
        'analyzerSHA256':sha(Path(__file__).resolve()),
        'status':'LIQUID_EMULATOR_FRAME_BUDGET_PASSED' if passed else 'LIQUID_EMULATOR_FRAME_BUDGET_FAILED',
        'pickerSHA256':sha(binary),'assetSHA256':sha(assets),
        'sourceReport':(run/'report.json').relative_to(L).as_posix(),
        'sourceReportSHA256':sha(run/'report.json'),'sourceSerialSHA256':sha(run/'serial.log'),
        'mode':modes[-1] if modes else None,'framesMeasured':len(frames),'telemetryFramesLost':lost,
        'renderAndPresentUs':frame_summary,'drawUs':stats([f['drawUs'] for f in frames]),
        'presentUs':stats([f['presentUs'] for f in frames]),'adjacentActiveFrameStartGapUs':gap_summary,
        'cadenceGapPolicy':'All consecutive frames in the same animation episode, including long gaps; no duration cutoff',
        'animationEpisodes':len(set(f['episode'] for f in frames)),
        'sameEpisodeGapsOver16667Us':sum(t>budget for t in starts),
        'dirtyPixels':stats([f['dirtyPixels'] for f in frames]),
        'target60HzBudgetUs':budget,'target120HzBudgetUs':8334,
        'over60HzWorkBudgetFrames':sum(t>budget for t in total),
        'over120HzWorkBudgetFrames':sum(t>8334 for t in total),
        'workBudgetPassRule':'Every measured animation draw+present AND same-episode frame-start gap <=16667us, no lost RAM telemetry records',
        'softwareFrameBudgetPassed':bool(passed),'emulatorMeasurement':True,
        'capturePolicy':report.get('timingCapturePolicy'),'physicalHardwareFPSMeasured':False,
        'physicalZeroDroppedFramesVerified':False,'actualScanoutCadenceVerified':False,'frames':frames}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('run')
    args=parser.parse_args()
    result=analyze(Path(args.run).resolve())
    out=L/'performance-analysis.json'
    if out.exists():
        archive=L/('performance-analysis-superseded-'+sha(out)[:16]+'.json')
        if not archive.exists():
            archive.write_bytes(out.read_bytes())
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='frames'},ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
