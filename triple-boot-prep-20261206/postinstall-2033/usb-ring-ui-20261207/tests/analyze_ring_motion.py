"""Verify fixed circular highlight and changing carousel content from real screens.
Screenshots prove actual intermediate pixels, not physical FPS or quiet-run timing.
"""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,json
import numpy as np
from PIL import Image
Q=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load_rgb(path):
    with Image.open(path) as im:return np.asarray(im.convert('RGB')).astype(np.int16)
def analyze(run):
    report=json.loads((run/'report.json').read_text('utf-8-sig'))
    if report.get('status')!='RING_UEFI_CASE_PASSED' or report['case']!='motion':raise RuntimeError('Passing motion case required')
    binary=Q/'stage/EFI/TribootRing/Picker.efi';assets=Q/'stage/EFI/TribootRing/assets.bin'
    if report['pickerSHA256']!=sha(binary) or report['assetSHA256']!=sha(assets):raise RuntimeError('Motion release differs')
    initial=load_rgb(run/'picker.png');h,w=initial.shape[:2];s=min(w/1280,h/800);ox=w/2-640*s;oy=h/2-400*s
    y,x=np.mgrid[:h,:w];distance=np.hypot(x-(ox+640*s),y-(oy+360*s))
    rim=(distance>70.4*s)&(distance<72.3*s)&(y<oy+355*s)
    row=(slice(int(oy+270*s),int(oy+515*s)),slice(int(ox+270*s),int(ox+1010*s)))
    screenshots=sorted(run.glob('move-*.png'))+sorted(run.glob('retarget-*.png'))
    if len(screenshots)<6:raise RuntimeError('Too few moving samples')
    distinct=set();samples=[]
    for p in screenshots:
        if sha(p)!=report['screenshotsSHA256'][p.name]:raise RuntimeError('Frame hash changed')
        a=load_rgb(p)
        if a.shape!=initial.shape:raise RuntimeError('Mode changed during carousel')
        distinct.add(hashlib.sha256(a[row].tobytes()).hexdigest())
        changed=int(np.count_nonzero(np.max(np.abs(a[row]-initial[row]),axis=2)>4))
        ring_pixels=int(np.count_nonzero(rim&(a.min(2)>75)&((a.max(2)-a.min(2))<75)))
        # The fixed startup circle should remain represented at the same location.
        samples.append({'file':p.name,'changedCarouselPixels':changed,'highlightPixelsAtFixedCircle':ring_pixels})
    if len(distinct)<4 or max(x['changedCarouselPixels'] for x in samples)<8000*s*s:raise RuntimeError('No real intermediate carousel movement')
    if min(x['highlightPixelsAtFixedCircle'] for x in samples)<50*s:raise RuntimeError('Fixed ring highlight absent during movement')
    return {'analyzedAt':datetime.now().astimezone().isoformat(),'status':'RING_REAL_CAROUSEL_AND_FIXED_CIRCLE_OBSERVED','pickerSHA256':sha(binary),'assetSHA256':sha(assets),'sourceReport':(run/'report.json').relative_to(Q).as_posix(),'sourceReportSHA256':sha(run/'report.json'),'sourceSerialSHA256':sha(run/'serial.log'),'analyzerSHA256':sha(Path(__file__).resolve()),'distinctCarouselFramebufferSamples':len(distinct),'fixedCircleLogicalCenter':[640,360],'fixedCircleLogicalRadius':71.5,'samples':samples,'physicalUEFITest':False,'physicalHardwareFPSMeasured':False,'captureTimingIsNotPerformanceEvidence':True}
def main():
    p=argparse.ArgumentParser();p.add_argument('run');args=p.parse_args();v=analyze(Path(args.run).resolve());out=Q/'motion-frame-analysis.json'
    if out.exists():
        old=Q/('motion-frame-analysis-superseded-'+sha(out)[:16]+'.json')
        if not old.exists():old.write_bytes(out.read_bytes())
    out.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(v,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
