"""Observe exact uninstrumented production config after Picker ESC in private QEMU."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,socket,struct,subprocess,sys,time,uuid
sys.dont_write_bytecode=True
from diagnose_grub_syntax import extract_files,BASE,DIAG,SOURCE
from fat_image import build,read_file
from qemu_picker_test import QMP
from PIL import Image,ImageStat

run=DIAG/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-exact-escape-'+uuid.uuid4().hex[:8]);run.mkdir()
cfg=(BASE/'stage/boot/grub/grub.cfg').read_bytes()
assert hashlib.sha256(cfg).hexdigest()=='695fd9c0335c2dcc957eeaaf05421ddd3b4794fa02d5cf79c9488d3b31b0fb98'
(run/'exact-production-grub.cfg').write_bytes(cfg)
files=extract_files(SOURCE)
files['boot/grub/grub.cfg']=cfg
files['EFI/boot/grub.cfg']=b'configfile /boot/grub/grub.cfg\n'
for name in ('Picker.efi','assets.bin','choice.env'):files['EFI/TribootMotion/'+name]=(BASE/'stage/EFI/TribootMotion'/name).read_bytes()
image=run/'isolated-fat32.img';receipt=build(image,files)
with image.open('r+b') as f:
    for off in (67,6*512+67):f.seek(off);f.write(struct.pack('<I',0x111f3a1c))
    f.flush();os.fsync(f.fileno())
tools=BASE/'tools';code=tools/'emulator-runtime-extra/OVMF_CODE_4M.fd';var=run/'vars.fd';var.write_bytes((tools/'emulator-runtime-extra/OVMF_VARS_4M.fd').read_bytes())
with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
cmd=[str(tools/'qemu-portable/qemu-system-x86_64.exe'),'-machine','q35,accel=tcg','-m','256','-smp','1','-nodefaults','-device','qemu-xhci','-device','usb-kbd','-device','VGA,xres=1280,yres=800','-drive','if=pflash,format=raw,unit=0,readonly=on,file='+str(code),'-drive','if=pflash,format=raw,unit=1,file='+str(var),'-drive','if=none,id=stick,format=raw,file='+str(image),'-device','usb-storage,drive=stick,removable=true','-display','none','-qmp',f'tcp:127.0.0.1:{port},server=on,wait=off','-net','none','-no-reboot','-serial','file:'+str(run/'serial.log')]
report={'run':str(run),'sourceImage':str(SOURCE),'command':cmd,'isolatedFAT':receipt,'productionConfigSHA256':hashlib.sha256(cfg).hexdigest(),'configExactlyUnmodified':True,'dispatchStubs':False,'serialTogglingAdded':False,'hostDisksExposed':False,'networkExposed':False,'screenshots':[]}
proc=None;q=None;out=(run/'qemu.stdout.log').open('wb');err=(run/'qemu.stderr.log').open('wb')
try:
    proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=err);q=QMP(port,proc)
    print(json.dumps({'status':'EXACT_ESCAPE_STARTED','run':str(run),'pid':proc.pid}),flush=True)
    rendered=False;deadline=time.monotonic()+15
    while time.monotonic()<deadline:
        q.shot(run/'boot-latest.png')
        with Image.open(run/'boot-latest.png') as im:
            w,h=im.size;pixel=im.getpixel((w//2,h//2))[:3]
            if w>=1280 and h>=800 and pixel[2]>180 and pixel[0]>80 and pixel[1]>100:rendered=True;break
        time.sleep(.1)
    report['pickerRendered']=rendered
    if not rendered:raise RuntimeError('Picker did not render')
    q.shot(run/'picker-before-escape.png');q.key('esc');sent=time.monotonic();report['escapeSent']=True
    for target in (.25,.65,1.5,3,5,8,10):
        while time.monotonic()-sent<target:time.sleep(min(.1,target-(time.monotonic()-sent)))
        shot=run/('after-escape-'+str(target).replace('.','p')+'s.png');q.shot(shot)
        with Image.open(shot) as im:
            rgb=im.convert('RGB');stats=ImageStat.Stat(rgb);extrema=rgb.getextrema();nonblack=any(high>0 for low,high in extrema)
            record={'path':str(shot),'secondsAfterEscape':round(time.monotonic()-sent,3),'width':im.width,'height':im.height,'nonblack':nonblack,'meanRGB':stats.mean,'stddevRGB':stats.stddev}
        report['screenshots'].append(record)
        print(json.dumps(record),flush=True)
    report['status']='EXACT_ESCAPE_OBSERVATION_CAPTURED'
except BaseException as exc:
    report['status']='EXACT_ESCAPE_OBSERVATION_FAILED';report['error']=repr(exc);raise
finally:
    if proc is not None and proc.poll() is None:
        try:
            if q:q.call('quit')
            proc.wait(timeout=5)
        except Exception:proc.kill();proc.wait()
    if q:q.close()
    out.close();err.close()
    result=read_file(image,'EFI/TribootMotion/choice.env');report['envNoneAfterEscape']=b'triboot_choice=none\n' in result
    report['productionConfigUnchanged']=hashlib.sha256((BASE/'stage/boot/grub/grub.cfg').read_bytes()).hexdigest()==report['productionConfigSHA256']
    report['finishedAt']=datetime.now().astimezone().isoformat()
    (run/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':report['status'],'report':str(run/'report.json'),'envNoneAfterEscape':report['envNoneAfterEscape']}),flush=True)
