"""Make a slowed GIF from real emulator screen samples; not FPS evidence."""
from pathlib import Path
from datetime import datetime
import hashlib,json
from PIL import Image
R=Path(__file__).resolve().parent;Q=R/'usb-ring-ui-20261207';RUN=Q/'test-results/20261207-224326-motion-2560x1600-a45daa'
def main():
    out=Q/'preview/Ring-Carousel-Actual-Samples-Slowed.gif'
    if out.exists():raise RuntimeError('Capture preview already exists')
    report=json.loads((RUN/'report.json').read_text('utf-8-sig'))
    if report['status']!='RING_UEFI_CASE_PASSED':raise RuntimeError('Passing actual capture required')
    files=[RUN/'picker.png']+sorted(RUN.glob('move-*.png'))+sorted(RUN.glob('retarget-*.png'))+[RUN/'wrapped.png']
    frames=[];durations=[]
    for i,path in enumerate(files):
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=report['screenshotsSHA256'][path.name]:raise RuntimeError('Screenshot differs')
        with Image.open(path) as im:frames.append(im.convert('RGB').resize((1280,800),Image.Resampling.LANCZOS).quantize(colors=128,method=Image.Quantize.MEDIANCUT))
        durations.append(500 if i in (0,len(files)-1) else 60)
    frames[0].save(out,save_all=True,append_images=frames[1:],duration=durations,loop=0,optimize=True,disposal=2)
    record={'createdAt':datetime.now().astimezone().isoformat(),'status':'SLOWED_PREVIEW_FROM_REAL_EMULATOR_SCREEN_SAMPLES','path':str(out),'sourceReport':str(RUN/'report.json'),'pickerSHA256':report['pickerSHA256'],'frames':len(frames),'timingRetimedForIllustration':True,'physicalHardwareFPSMeasured':False,'SHA256':hashlib.sha256(out.read_bytes()).hexdigest()}
    (Q/'preview/capture-preview.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(record,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
