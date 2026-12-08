"""Strict timing for unchanged production Ring EFI. No physical scanout claim."""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,json,re
import numpy as np
Q=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def stats(v):
    x=np.asarray(v,dtype=np.float64)
    if len(x)==0:return {'samples':0}
    return {'samples':len(x),'min':float(x.min()),'median':float(np.median(x)),'p95':float(np.percentile(x,95)),'p99':float(np.percentile(x,99)),'max':float(x.max())}
def analyze(run):
    report=json.loads((run/'report.json').read_text('utf-8-sig'))
    if report.get('status')!='RING_UEFI_CASE_PASSED' or report.get('case')!='performance':raise RuntimeError('Passing performance run required')
    binary=Q/'stage/EFI/TribootRing/Picker.efi';assets=Q/'stage/EFI/TribootRing/assets.bin'
    if report['pickerSHA256']!=sha(binary) or report['assetSHA256']!=sha(assets):raise RuntimeError('Timing release binding differs')
    serial=(run/'serial.log').read_text('utf-8',errors='replace');frames=[]
    for m in re.finditer(r'TBUI_FRAME (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)',serial):frames.append(dict(zip(('timestampUs','drawUs','presentUs','dirtyPixels','phase','episode'),map(int,m.groups()))))
    if len(frames)<100:raise RuntimeError('Insufficient frames')
    gaps=[b['timestampUs']-a['timestampUs'] for a,b in zip(frames,frames[1:]) if a['episode']==b['episode']]
    if not gaps or any(b['timestampUs']<=a['timestampUs'] or b['episode']<a['episode'] for a,b in zip(frames,frames[1:])):raise RuntimeError('Nonmonotonic/invalid telemetry')
    summary=re.findall(r'TBUI_STATS (\d+) (\d+)',serial)
    if len(summary)!=1:raise RuntimeError('No unique telemetry summary')
    total,lost=map(int,summary[0])
    if total!=len(frames)+lost:raise RuntimeError('Truncated telemetry')
    work=[f['drawUs']+f['presentUs'] for f in frames];w=stats(work);g=stats(gaps);passed=w['max']<=16667 and g['max']<=16667 and lost==0
    return {'analyzedAt':datetime.now().astimezone().isoformat(),'analyzerSHA256':sha(Path(__file__).resolve()),'status':'RING_EMULATOR_FRAME_BUDGET_PASSED' if passed else 'RING_EMULATOR_FRAME_BUDGET_FAILED','pickerSHA256':sha(binary),'assetSHA256':sha(assets),'sourceReport':(run/'report.json').relative_to(Q).as_posix(),'sourceReportSHA256':sha(run/'report.json'),'sourceSerialSHA256':sha(run/'serial.log'),'framesMeasured':len(frames),'telemetryFramesLost':lost,'renderAndPresentUs':w,'drawUs':stats([f['drawUs'] for f in frames]),'presentUs':stats([f['presentUs'] for f in frames]),'sameEpisodeGapUs':g,'animationEpisodes':len(set(f['episode'] for f in frames)),'sameEpisodeGapsOver16667Us':sum(t>16667 for t in gaps),'over60HzWorkBudgetFrames':sum(t>16667 for t in work),'over120HzWorkBudgetFrames':sum(t>8334 for t in work),'softwareFrameBudgetPassed':bool(passed),'capturePolicy':report.get('timingCapturePolicy'),'emulatorMeasurement':True,'physicalHardwareFPSMeasured':False,'physicalZeroDroppedFramesVerified':False,'frames':frames}
def main():
    p=argparse.ArgumentParser();p.add_argument('run');a=p.parse_args();v=analyze(Path(a.run).resolve());out=Q/'performance-analysis.json'
    if out.exists():
        old=Q/('performance-analysis-superseded-'+sha(out)[:16]+'.json')
        if not old.exists():old.write_bytes(out.read_bytes())
    out.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:x for k,x in v.items() if k!='frames'},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
