"""Analyze actual UEFI animation framebuffer samples and buffered frame telemetry.
Measurements from QEMU are identified as emulator measurements, never physical FPS.
"""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,json,re
import numpy as np
from PIL import Image
L=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def quantiles(values):
 if not values:return {'samples':0}
 a=np.asarray(values,dtype=np.float64)
 return {'samples':len(values),'min':float(a.min()),'median':float(np.median(a)),'p95':float(np.percentile(a,95)),'p99':float(np.percentile(a,99)),'max':float(a.max())}
def analyze(run):
 report=json.loads((run/'report.json').read_text('utf-8-sig'))
 if report.get('status')!='LIQUID_UEFI_CASE_PASSED' or report.get('case')!='motion':raise RuntimeError('A passing actual EFI motion case is required')
 binary=L/'stage/EFI/TribootLiquid/Picker.efi';assets=L/'stage/EFI/TribootLiquid/assets.bin'
 if report['pickerSHA256']!=sha(binary) or report['assetSHA256']!=sha(assets):raise RuntimeError('Motion case does not match current release')
 shots=sorted(run.glob('move-*.png'))
 if len(shots)<3:raise RuntimeError('Too few motion framebuffer samples')
 with Image.open(run/'picker.png') as im:initial=np.asarray(im.convert('RGB')).astype(np.int16)
 h,w=initial.shape[:2];s=min(w/1280,h/800);ox=w/2-640*s;oy=h/2-400*s
 top=max(0,int(oy+274*s));bottom=min(h,int(oy+512*s))
 # The lower rim is below all foreground artwork, so the moving material is
 # measured without mistaking logos or static text for highlight motion.
 y0=int(oy+504*s);y1=int(oy+512*s)
 locations=[];distinct=set();samples=[]
 for p in shots:
  with Image.open(p) as im:a=np.asarray(im.convert('RGB')).astype(np.int16)
  if a.shape!=initial.shape:raise RuntimeError('Frame dimensions changed')
  crop=a[top:bottom,int(ox+280*s):int(ox+1000*s)]
  distinct.add(hashlib.sha256(crop.tobytes()).hexdigest())
  diff=np.max(np.abs(a-initial),axis=2)
  changed=int(np.count_nonzero(diff>3))
  strip=a[y0:y1].mean(axis=(0,2));smooth=np.convolve(strip,np.ones(max(3,int(5*s)))/max(3,int(5*s)),mode='same')
  lo=int(ox+290*s);hi=int(ox+985*s);candidate=smooth[lo:hi]
  # Both lower corners contribute. Its weighted luminance centroid provides a
  # coarse, measured screen position independent of internal motion equations.
  baseline=np.percentile(candidate,40);weights=np.maximum(candidate-baseline-3,0)
  center=float(np.average(np.arange(lo,hi),weights=weights)) if weights.sum()>0 else None
  if center is not None:locations.append(center)
  samples.append({'file':p.name,'changedPixels':changed,'lowerRimCentroidX':center})
 if len(distinct)<3 or len(locations)<2 or max(locations)-min(locations)<25*s:raise RuntimeError('No sufficiently sampled intermediate movement in actual framebuffer')
 serial=(run/'serial.log').read_text('utf-8',errors='replace')
 frames=[];modes=[]
 for line in serial.splitlines():
  if 'TBUI_MODE ' in line:modes.append(line[line.index('TBUI_MODE '):].strip())
  if 'TBUI_FRAME ' not in line:continue
  tail=line[line.index('TBUI_FRAME ')+len('TBUI_FRAME '):].strip()
  if re.fullmatch(r'[\d -]+',tail):
   fields=list(map(int,tail.split()))
   if len(fields)>=6:frames.append(dict(zip(('nowUs','drawUs','presentUs','dirtyPixels','focusX','episode'),fields[:6])))
   elif len(fields)>=5:frames.append(dict(zip(('nowUs','drawUs','presentUs','dirtyPixels','focusX'),fields[:5])))
 if not frames:raise RuntimeError('Actual production rendering telemetry absent; cannot substitute a timer setting')
 active=[f for f in frames if f.get('active',1)]
 if len(active)<8:raise RuntimeError('Too few actual animation frames')
 render=[f['drawUs']+f['presentUs'] for f in active]
 gaps=[b['nowUs']-a['nowUs'] for a,b in zip(active,active[1:]) if 0<b['nowUs']-a['nowUs']<100000]
 software=quantiles(render);gap=quantiles(gaps)
 summary={'analyzedAt':datetime.now().astimezone().isoformat(),'status':'LIQUID_REAL_FRAME_MOTION_OBSERVED','pickerSHA256':sha(binary),'assetSHA256':sha(assets),'sourceReport':(run/'report.json').relative_to(L).as_posix(),'sourceSerialSHA256':sha(run/'serial.log'),'modes':modes,'distinctMovingFramebufferSamples':len(distinct),'measuredRimTravelPixels':max(locations)-min(locations),'framebufferSamples':samples,'actualFrameTelemetryCount':len(frames),'activeFrameCount':len(active),'renderAndPresentUs':software,'adjacentActiveStartGapUs':gap,'dirtyPixels':quantiles([f['dirtyPixels'] for f in active]),'targetFrameBudgetUs':16667,'overBudgetFrames':sum(t>16667 for t in render),'softwareFrameBudgetPassed':software['max']<=16667,'emulatorMeasurement':True,'physicalHardwareFPSMeasured':False,'physicalZeroDroppedFramesVerified':False,'notes':'Frame timing includes the actual software compositor and framebuffer present in QEMU TCG. QMP screendump and emulator scheduling can perturb cadence; physical GOP scanout and panel refresh require separate measurement.'}
 return summary

def main():
 p=argparse.ArgumentParser();p.add_argument('run');a=p.parse_args();run=Path(a.run).resolve();summary=analyze(run)
 out=L/'motion-frame-analysis.json'
 if out.exists():
  archive=L/('motion-frame-analysis-superseded-'+sha(out)[:16]+'.json')
  if not archive.exists():archive.write_bytes(out.read_bytes())
 out.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
