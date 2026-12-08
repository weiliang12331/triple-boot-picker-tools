"""Isolated QEMU proof/capture for the undeployed orbit candidate only."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,socket,subprocess,sys,time,uuid
from PIL import Image,ImageChops,ImageStat
Q=Path(__file__).resolve().parents[1]
R=Q.parent
M=R/'usb-motion-ui-20261207'
sys.path.insert(0,str(M/'tests'))
from fat_image import build
from qemu_picker_test import QMP

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    w,h=1280,800
    run=Q/'test-results'/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-orbit-'+uuid.uuid4().hex[:6]);run.mkdir(parents=True,exist_ok=False)
    files={'EFI/BOOT/BOOTX64.EFI':(Q/'stage/EFI/TribootRing/Picker.efi').read_bytes(),
           'EFI/TribootRing/assets.bin':(Q/'stage/EFI/TribootRing/assets.bin').read_bytes(),
           'EFI/TribootRing/choice.env':(Q/'stage/EFI/TribootRing/choice.env').read_bytes()}
    img=run/'orbit-test-fat32.img';image=build(img,files)
    tools=M/'tools';var=run/'vars.fd';var.write_bytes((tools/'emulator-runtime-extra/OVMF_VARS_4M.fd').read_bytes())
    with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
    qemu=tools/'qemu-portable/qemu-system-x86_64.exe';code=tools/'emulator-runtime-extra/OVMF_CODE_4M.fd'
    cmd=[str(qemu),'-machine','q35,accel=tcg','-m','512','-smp','2','-nodefaults','-device','qemu-xhci','-device','usb-kbd','-device',f'VGA,xres={w},yres={h},vgamem_mb=64','-drive','if=pflash,format=raw,unit=0,readonly=on,file='+str(code),'-drive','if=pflash,format=raw,unit=1,file='+str(var),'-drive','if=none,id=stick,format=raw,file='+str(img),'-device','usb-storage,drive=stick,removable=true','-display','none','-qmp',f'tcp:127.0.0.1:{port},server=on,wait=off','-net','none','-no-reboot','-serial','file:'+str(run/'serial.log')]
    report={'status':'ORBIT_CAPTURE_RUNNING','startedAt':datetime.now().astimezone().isoformat(),'run':str(run),'resolution':[w,h],'candidateBinarySHA256':sha(Q/'stage/EFI/TribootRing/Picker.efi'),'assetsSHA256':sha(Q/'stage/EFI/TribootRing/assets.bin'),'sourceSHA256':{p.name:sha(p) for p in (Q/'src').glob('*') if p.is_file()},'testImage':image,'command':cmd,'hostDrivesExposed':False,'networkExposed':False,'usbDeviceAccessed':False,'physicalUEFITest':False,'exactAnimationTimingClaimed':False}
    out=(run/'qemu.stdout.log').open('wb');err=(run/'qemu.stderr.log').open('wb');proc=q=None;frames=[]
    try:
        proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=err);q=QMP(port,proc,timeout=30)
        found=False;boot_observations=[]
        for i in range(80):
            p=run/f'boot-{i:02}.png';q.shot(p)
            with Image.open(p) as im:
                iw,ih=im.size
                pixel=im.convert('RGB').getpixel((iw//2,ih//2))
                if i<12 or i%10==0:boot_observations.append({'frame':i,'size':[iw,ih],'centerRGB':list(pixel)})
                if iw>=w and ih>=h and pixel[2]>110 and pixel[1]>60:found=True;break
            if proc.poll() is not None:break
            time.sleep(.12)
        report['bootObservations']=boot_observations
        if not found:raise RuntimeError('Picker framebuffer not detected at requested mode; observations='+repr(boot_observations)+'; serial='+str((run/'serial.log').read_text('utf-8',errors='replace'))[:1000])
        initial=run/'frame-000.png';q.shot(initial);frames.append(initial)
        def capture(prefix,count,delay):
            for i in range(count):
                p=run/f'{prefix}-{i:03}.png';q.shot(p);frames.append(p);time.sleep(delay)
        q.key('right');capture('right',34,.012)
        q.key('left');capture('left',34,.012)
        # Exercise a quick reversal: partial right, then left without a frame reset.
        q.key('right');capture('reverse-out',8,.012);q.key('left');capture('reverse-back',32,.012)
        final=run/'frame-final.png';q.shot(final);frames.append(final)
        q.call('quit');proc.wait(timeout=15)
        # Screen-capture observations; intended movement is smooth and ring center fixed.
        images=[]
        for p in frames:
            with Image.open(p) as im:images.append(im.convert('RGB').resize((640,400),Image.Resampling.BILINEAR))
        diffs=[];ring=[]
        for a,b in zip(images,images[1:]):
            diff=ImageChops.difference(a,b);stat=ImageStat.Stat(diff);diffs.append(round(sum(stat.mean)/3,4))
            # The fixed bright glass rim around the logical center remains in place.
            crop=b.crop((300,130,340,170));ring.append(round(ImageStat.Stat(crop).mean[0],3))
        # Generate viewable GIF at a fixed illustrative cadence, preserving captured content.
        sampled=[]
        stride=max(1,len(images)//48)
        for i in range(0,len(images),stride):sampled.append(images[i])
        if sampled[-1] is not images[-1]:sampled.append(images[-1])
        palette=[]
        for im in sampled:palette.append(im.resize((960,600),Image.Resampling.LANCZOS).quantize(colors=96,method=Image.Quantize.MEDIANCUT))
        gif=Q/'preview'/'orbit-candidate-qemu-preview.gif'
        if gif.exists():raise RuntimeError('GIF path occupied; no overwrite')
        palette[0].save(gif,save_all=True,append_images=palette[1:],duration=55,loop=0,optimize=True,disposal=2)
        contact=Q/'preview'/'orbit-candidate-contact.png'
        if contact.exists():raise RuntimeError('Contact path occupied; no overwrite')
        thumbs=[]
        for i,im in enumerate(images):
            if i%max(1,len(images)//24)==0 or i in (0,len(images)-1):
                x=im.resize((320,200),Image.Resampling.LANCZOS).copy();thumbs.append((i,x))
        cols=4;rows=(len(thumbs)+cols-1)//cols;sheet=Image.new('RGB',(cols*320,rows*220),(15,18,24));from PIL import ImageDraw;d=ImageDraw.Draw(sheet)
        for k,(i,im) in enumerate(thumbs):x=(k%cols)*320;y=(k//cols)*220;sheet.paste(im,(x,y+20));d.text((x+6,y+3),f'frame {i}',fill='white')
        sheet.save(contact)
        report.update({'status':'ORBIT_CANDIDATE_QEMU_CAPTURED_NOT_PHYSICAL','finishedAt':datetime.now().astimezone().isoformat(),'framesCaptured':len(frames),'framesDistinct':len({sha(p) for p in frames}),'frameDifferenceMeanRange':[min(diffs),max(diffs)],'ringProbeLumaRange':[min(ring),max(ring)],'gif':str(gif),'gifSHA256':sha(gif),'gifBytes':gif.stat().st_size,'gifRetimedForViewing':True,'contactSheet':str(contact),'contactSheetSHA256':sha(contact),'screenshotSHA256':{p.name:sha(p) for p in frames},'noSourceOrReleaseDirectoryModified':True})
        (run/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({'status':report['status'],'report':str(run/'report.json'),'gif':str(gif),'gifSHA256':report['gifSHA256'],'framesCaptured':len(frames),'framesDistinct':report['framesDistinct'],'fixedRingCenterLumaRange':report['fixedRingCenterLumaRange'],'USBDeviceAccessed':False},ensure_ascii=False),flush=True)
    except BaseException as exc:
        report.update(status='ORBIT_CANDIDATE_QEMU_FAILED',error=repr(exc),finishedAt=datetime.now().astimezone().isoformat())
        (run/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');raise
    finally:
        if proc is not None and proc.poll() is None:
            try:
                if q:q.call('quit')
                proc.wait(timeout=5)
            except Exception:proc.kill();proc.wait()
        if q:
            try:q.close()
            except Exception:pass
        out.close();err.close()
if __name__=='__main__':main()
