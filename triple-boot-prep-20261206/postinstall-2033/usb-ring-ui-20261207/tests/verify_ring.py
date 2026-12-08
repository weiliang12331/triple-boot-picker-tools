"""Exact Ring EFI execution in isolated file-backed OVMF; actual OS dispatch stubs.
No host drives or network exposed. Timing case avoids screen downloads while animating.
"""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,json,os,socket,struct,subprocess,sys,time,uuid
import numpy as np
from PIL import Image
Q=Path(__file__).resolve().parents[1];R=Q.parent;M=R/'usb-motion-ui-20261207'
sys.path.insert(0,str(M/'tests'))
from fat_image import build,read_file
from qemu_picker_test import QMP
CHOICES=('windows','macos','ubuntu','install','safe','firpe')
CASES=CHOICES+('motion','performance','timeout','escape','missing-assets','malformed-assets','missing-env','write-failure','stale-choice-reset')
def sha(b):return hashlib.sha256(b).hexdigest()
def logtext(p):return p.read_text('utf-8',errors='replace') if p.exists() else ''
def env(value):
    data=b'# GRUB Environment Block\ntriboot_choice='+value.encode()+b'\n'
    return data+b'#'*(1024-len(data))
def image_info(path):
    with Image.open(path) as im:a=np.asarray(im.convert('RGB')).astype(np.int16)
    h,w=a.shape[:2];s=min(w/1280,h/800);ox=w/2-640*s;oy=h/2-400*s;counts=[];brightness=[]
    for cx in (400,640,880):
        x=int(ox+cx*s);y=int(oy+360*s);r=max(1,int(63*s));p=a[y-r:y+r,x-r:x+r]
        counts.append(int(np.count_nonzero((p.max(2)-p.min(2)>12)&(p.max(2)>25))))
        brightness.append(float(p.max(2).mean()))
    x=int(ox+640*s);y=int(oy+360*s);r=int(44*s);p=a[y-r:y+r,x-r:x+r]
    white=int(np.count_nonzero((p.min(2)>165)&(p.max(2)-p.min(2)<65)))
    return {'width':w,'height':h,'scale':s,'colorTilePixels':counts,'tileMeanBrightness':brightness,'centerLogoPixels':white,'rendered':min(counts)>150*s*s and white>100*s*s}
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--case',required=True,choices=CASES);parser.add_argument('--resolution',default='2560x1600');parser.add_argument('--direct',action='store_true');parser.add_argument('--synthetic-panel',action='store_true');args=parser.parse_args()
    if args.synthetic_panel and (not args.direct or args.resolution not in ('1280x800','1920x1080')):raise RuntimeError('Synthetic panel only for direct lower-resolution tests')
    w,h=map(int,args.resolution.split('x'))
    if (w,h) not in ((2560,1600),(1920,1080),(1280,800)):raise RuntimeError('Unsupported test mode')
    if args.synthetic_panel and (not args.direct or (w,h)==(2560,1600)):raise RuntimeError('Synthetic EDID only for explicit lower-res direct tests')
    run=Q/'test-results'/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+args.case+'-'+args.resolution+'-'+uuid.uuid4().hex[:6]);run.mkdir(parents=True)
    cfg=(Q/'stage/boot/grub/grub.cfg').read_bytes();files={};loaders={};adapter=None
    if args.direct:
        adapter=Q/('tests/panel_edid_loader_1920.efi' if w==1920 else 'tests/panel_edid_loader.efi')
        files['EFI/BOOT/BOOTX64.EFI']=(adapter if args.synthetic_panel else Q/'stage/EFI/TribootRing/Picker.efi').read_bytes()
    else:
        for name in ('bootx64.efi','grubx64.efi','mmx64.efi'):
            rel='EFI/boot/'+name;b=(Path('G:/')/rel).read_bytes();files[rel]=b;loaders[rel]=sha(b)
        for path in Path('G:/boot/grub/x86_64-efi').iterdir():
            if path.is_file():files['boot/grub/x86_64-efi/'+path.name]=path.read_bytes()
        theme=json.loads((R/'usb-visual-v2-20261207/manifest.json').read_text('utf-8'))
        for row in theme['files']:
            if row['path']!='boot/grub/grub.cfg':files[row['path']]=(Path('G:/')/row['path']).read_bytes()
        marker='# BEGIN TRIBOOT MOTION LAUNCH WRAPPER';end='# END TRIBOOT MOTION LAUNCH WRAPPER'
        before,part=cfg.decode().split(marker,1);launch,tail=part.split(end,1);launch=marker+launch+end+'\n'
        stubs=''.join('function triboot_dispatch_'+c+' {\n terminal_output console serial\n echo TEST_DISPATCH='+c+'\n}\n' for c in CHOICES)
        instrument='set prefix=($root)/boot/grub\ninsmod serial\nserial --unit=0 --speed=115200\nterminal_output console serial\n'+before+stubs+'set triboot_choice=firmware\n'+launch+'\nterminal_output console serial\necho TEST_AFTER_WRAPPER\necho TEST_READY=$triboot_dispatch_ready\necho TEST_CHOICE=$triboot_choice\nif [ "$root" = "$triboot_saved_root" ]; then\n echo TEST_ROOT_RESTORED=yes\nfi\nset timeout=-1\nterminal_output console\n'+tail
        files['boot/grub/grub.cfg']=instrument.encode();files['EFI/boot/grub.cfg']=b'configfile /boot/grub/grub.cfg\n';(run/'instrumented-grub.cfg').write_bytes(instrument.encode())
    for name in ('Picker.efi','assets.bin','choice.env'):files['EFI/TribootRing/'+name]=(Q/'stage/EFI/TribootRing'/name).read_bytes()
    if not args.direct:files['EFI/TribootRing/choice.env']=env('firmware')
    if args.case=='missing-assets':files.pop('EFI/TribootRing/assets.bin')
    if args.case=='malformed-assets':files['EFI/TribootRing/assets.bin']=b'INVALID!'+files['EFI/TribootRing/assets.bin'][8:]
    if args.case=='missing-env':files.pop('EFI/TribootRing/choice.env')
    if args.case=='write-failure':files['EFI/TribootRing/choice.env']=env('firmware')+bytes(512)
    img=run/'isolated-fat32.img';receipt=build(img,files)
    with img.open('r+b') as f:
        for offset in (67,6*512+67):f.seek(offset);f.write(struct.pack('<I',0x111f3a1c))
        f.flush();os.fsync(f.fileno())
    tools=M/'tools';var=run/'vars.fd';var.write_bytes((tools/'emulator-runtime-extra/OVMF_VARS_4M.fd').read_bytes())
    with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
    device=(f'VGA,edid=off,xres={w},yres={h},xmax={w},ymax={h},vgamem_mb=64' if args.synthetic_panel else f'VGA,xres={w},yres={h},vgamem_mb=64')
    cmd=[str(tools/'qemu-portable/qemu-system-x86_64.exe'),'-machine','q35,accel=tcg','-m','512','-smp','1','-nodefaults','-device','qemu-xhci','-device','usb-kbd','-device',device,'-drive','if=pflash,format=raw,unit=0,readonly=on,file='+str(tools/'emulator-runtime-extra/OVMF_CODE_4M.fd'),'-drive','if=pflash,format=raw,unit=1,file='+str(var),'-drive','if=none,id=stick,format=raw,file='+str(img),'-device','usb-storage,drive=stick,removable=true','-display','none','-qmp',f'tcp:127.0.0.1:{port},server=on,wait=off','-net','none','-no-reboot','-serial','file:'+str(run/'serial.log')]
    report={'case':args.case,'requestedResolution':[w,h],'direct':args.direct,'run':str(run),'startedAt':datetime.now().astimezone().isoformat(),'image':receipt,'command':cmd,'physicalUEFITest':False,'hostDrivesExposed':False,'networkExposed':False,'productionConfigSHA256':sha(cfg),'pickerSHA256':sha((Q/'stage/EFI/TribootRing/Picker.efi').read_bytes()),'assetSHA256':sha((Q/'stage/EFI/TribootRing/assets.bin').read_bytes()),'originalUSBLoadersSHA256':loaders,'OSDispatchUsesStubs':not args.direct,'syntheticPanelEDID':args.synthetic_panel}
    if args.synthetic_panel:report.update(panelAdapterSHA256=sha(adapter.read_bytes()),panelAdapter=adapter.relative_to(Q).as_posix())
    q=None;proc=None;out=(run/'stdout.log').open('wb');err=(run/'stderr.log').open('wb');serial=run/'serial.log'
    try:
        proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=err);q=QMP(port,proc);print(json.dumps({'status':'RING_TEST_STARTED','case':args.case,'run':str(run),'pid':proc.pid}),flush=True)
        found=False;observed={};deadline=time.monotonic()+70
        while time.monotonic()<deadline:
            if 'TEST_AFTER_WRAPPER' in logtext(serial):break
            q.shot(run/'latest.png');observed=image_info(run/'latest.png')
            if observed['rendered']:found=True;q.shot(run/'picker.png');break
            time.sleep(.15)
        report.update(pickerRendered=found,display=observed)
        invalid=args.case in ('missing-assets','malformed-assets','missing-env','write-failure')
        if not invalid and not found:raise RuntimeError('Ring picker did not render')
        ui_at=time.monotonic()
        if found:
            if [observed['width'],observed['height']]!=[w,h]:raise RuntimeError('Requested native output differs')
            if args.case=='motion':
                q.key('right')
                for i in range(16):q.call('screendump',{'filename':str(run/f'move-{i:02}.ppm')});time.sleep(.004)
                q.key('right');time.sleep(.04);q.key('left')
                for i in range(16):q.call('screendump',{'filename':str(run/f'retarget-{i:02}.ppm')});time.sleep(.004)
                for path in sorted(list(run.glob('move-*.ppm'))+list(run.glob('retarget-*.ppm'))):
                    with Image.open(path) as im:im.save(path.with_suffix('.png'))
                q.key('right');time.sleep(.25);q.key('right');time.sleep(.25);q.shot(run/'wrapped.png')
                q.key('down');time.sleep(.25);q.key('ret');time.sleep(.3);q.shot(run/'rescue.png');q.key('esc');time.sleep(.3);q.shot(run/'back-main.png');q.key('esc')
            elif args.case=='performance':
                report['timingCapturePolicy']='No QMP screendumps during the measured transition window'
                for cycle in range(8):
                    q.key('right');time.sleep(.055);q.key('left');time.sleep(.24);q.key('right');time.sleep(.25);q.key('left');time.sleep(.24)
                q.key('down');time.sleep(.24);q.key('ret');time.sleep(.30)
                for cycle in range(4):q.key('right');time.sleep(.08);q.key('left');time.sleep(.24)
                q.key('esc');time.sleep(.30);q.key('esc')
            elif args.case in ('escape','stale-choice-reset'):q.key('esc')
            elif args.case!='timeout':
                target=args.case if args.case in CHOICES else 'windows'
                if target in CHOICES[3:]:q.key('down');time.sleep(.22);q.key('ret');time.sleep(.25);steps=CHOICES.index(target)-3
                else:steps=CHOICES.index(target)
                for i in range(steps):q.key('right');time.sleep(.08)
                q.key('ret')
        if not args.direct:
            deadline=time.monotonic()+(28 if args.case=='timeout' else 20)
            while time.monotonic()<deadline and not all(m in logtext(serial) for m in ('TEST_AFTER_WRAPPER','TEST_ROOT_RESTORED=yes')):time.sleep(.05)
            text=logtext(serial);report['serialText']=text;report['renderToReturnSeconds']=round(time.monotonic()-ui_at,3)
            if not all(m in text for m in ('TEST_AFTER_WRAPPER','TEST_ROOT_RESTORED=yes')):raise RuntimeError('Actual GRUB return/root restoration missing')
            if 'syntax error' in text or 'Incorrect command' in text:raise RuntimeError('GRUB parser error')
            selected=[c for c in CHOICES if 'TEST_DISPATCH='+c in text];expected='windows' if args.case=='timeout' else args.case if args.case in CHOICES else None
            if selected!=([expected] if expected else []):raise RuntimeError('Wrong dispatch '+str(selected))
            report['observedDispatch']=selected
            if args.case=='timeout' and not 16<=report['renderToReturnSeconds']<=28:raise RuntimeError('Timeout differs')
        else:time.sleep(1)
        time.sleep(.4);q.shot(run/'after-return.png');q.call('quit');proc.wait(timeout=10)
        if args.case!='missing-env':
            data=read_file(img,'EFI/TribootRing/choice.env');report.update(choiceEnvBytes=len(data),choiceEnvText=data[:96].decode('ascii',errors='replace').rstrip('#'))
            expected='windows' if args.case=='timeout' else args.case if args.case in CHOICES else 'none'
            if args.case!='write-failure' and ('triboot_choice='+expected+'\n').encode() not in data:raise RuntimeError('Choice/stale reset differs')
        report['status']='RING_UEFI_CASE_PASSED'
    except BaseException as exc:report['status']='RING_UEFI_CASE_FAILED';report['error']=repr(exc);raise
    finally:
        if proc and proc.poll() is None:
            try:
                if q:q.call('quit')
                proc.wait(timeout=5)
            except Exception:proc.kill();proc.wait()
        if q:
            try:q.close()
            except Exception:pass
        out.close();err.close();report['finishedAt']=datetime.now().astimezone().isoformat();report['screenshotsSHA256']={p.name:sha(p.read_bytes()) for p in run.glob('*.png')};(run/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({'status':report.get('status'),'report':str(run/'report.json')}),flush=True)
if __name__=='__main__':main()
