"""Measure real emulator framebuffer samples, never substitutes a synthetic UI."""
from pathlib import Path
from datetime import datetime
import argparse,json
import numpy as np
from PIL import Image
BASE=Path(__file__).resolve().parents[1]
def position(path):
 with Image.open(path) as image:
  pixels=np.asarray(image.convert('RGB'));h,w=pixels.shape[:2];x=w//2-24+590;lo=h//2-194;hi=lo+448
  line=pixels[lo:hi,x,:];distance=np.abs(line.astype(int)-np.array([213,232,255])).max(axis=1);ys=np.flatnonzero(distance<=3)
  return None if not len(ys) else float(ys.mean()+lo-55.5)
def main():
 p=argparse.ArgumentParser();p.add_argument('run');args=p.parse_args();run=Path(args.run);report=json.loads((run/'report.json').read_text('utf-8'))
 if report['status']!='ISOLATED_NATIVE_PICKER_CASE_PASSED':raise RuntimeError('Native test failed before frame analysis')
 groups={}
 for stem in ('move-down','retarget'):
  values=[{'frame':f.name,'highlightTop':position(f)} for f in sorted(run.glob(stem+'-*.png'))]
  groups[stem]=values
  found=[round(v['highlightTop'],2) for v in values if v['highlightTop'] is not None]
  if not found or len(set(found))<2:raise RuntimeError('No measured intermediate moving highlight frames: '+stem)
 result={'analyzedAt':datetime.now().astimezone().isoformat(),'status':'REAL_QEMU_FRAMEBUFFER_HIGHLIGHT_MOTION_OBSERVED','groups':groups,'sourceReport':str(run/'report.json'),'physicalHardwareFPSMeasured':False,'frameCaptureDoesNotProvePhysicalFPS':True}
 (run/'frame-analysis.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
