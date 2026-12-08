"""Exercise the exact production launch block with the USB's unchanged shim/GRUB.
Only disposable file-backed FAT, private OVMF vars, no host disks or network.
OS dispatch endpoints are instrumented stubs so no operating system is booted.
"""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,json,os,socket,struct,subprocess,time,uuid
from PIL import Image
from fat_image import build,read_file
from qemu_picker_test import QMP
BASE=Path(__file__).resolve().parents[1]
USB=Path('G:/')
CHOICES=('windows','macos','ubuntu','install','safe','firmware')
EXPECTED={'EFI/boot/bootx64.efi':'4c89145e958cf592a6f16552eadf112ef2c1c525e2435c2761e6a99fa88188b3','EFI/boot/grubx64.efi':'dc505a15c1bd97878eede212a052a1bfb2f610176a5401a3679877c536fdcd62','EFI/boot/mmx64.efi':'5f9fc41db3dfe3b581fc20cae696af82c5ca21e96071ec9c4c28ee4a15f989d8'}
def sha(data):return hashlib.sha256(data).hexdigest()
def now():return datetime.now().astimezone().isoformat()
def env(value):
    raw=b'# GRUB Environment Block\ntriboot_choice='+value.encode()+b'\n'
    return raw+b'#'*(1024-len(raw))
def serial(path):return path.read_text('utf-8',errors='replace') if path.exists() else ''
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--case',required=True,choices=['windows','macos','ubuntu','install','safe','firmware','timeout','escape','missing-assets','malformed-assets','missing-env','write-failure','stale-choice-reset']);args=parser.parse_args()
    run=BASE/'integration-results'/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+args.case+'-'+uuid.uuid4().hex[:8]);run.mkdir(parents=True)
    wrapper=(BASE/'stage/boot/grub/grub.cfg').read_text('utf-8')
    marker='# BEGIN TRIBOOT MOTION LAUNCH WRAPPER';endmarker='# END TRIBOOT MOTION LAUNCH WRAPPER'
    before,after=wrapper.split(marker,1);launch,tail=after.split(endmarker,1);launch=marker+launch+endmarker+'\n'
    expected_root='TEST_ROOT_RESTORED=yes'
    # Entire production prefix and original loader functions are parsed; only their endpoints are stubbed.
    overrides='\n# Disposable emulator endpoints: record dispatch instead of starting any OS.\n'
    for choice in CHOICES:
        overrides+='function triboot_dispatch_'+choice+' {\n terminal_output console serial\n echo TEST_DISPATCH='+choice+'\n if [ "$root" = "$triboot_saved_root" ]; then\n echo TEST_ROOT_RESTORED=yes\n else\n echo TEST_ROOT_RESTORED=no\n fi\n}\n'
    overrides+='set triboot_choice=firmware\n'
    config='set prefix=($root)/boot/grub\ninsmod serial\nserial --unit=0 --speed=115200\nterminal_output console serial\necho TEST_CONFIG_STARTED\n'+before+overrides+launch+'\nterminal_output console serial\necho TEST_AFTER_WRAPPER\necho TEST_READY=$triboot_dispatch_ready\necho TEST_CHOICE=$triboot_choice\nif [ "$root" = "$triboot_saved_root" ]; then\n echo TEST_ROOT_RESTORED=yes\nelse\n echo TEST_ROOT_RESTORED=no\nfi\nset timeout=-1\nterminal_output console\n'+tail
    (run/'instrumented-grub.cfg').write_text(config,encoding='utf-8',newline='\n')
    files={}
    loader_hashes={}
    for rel,digest in EXPECTED.items():
        data=(USB/rel).read_bytes()
        if sha(data)!=digest:raise RuntimeError('Original USB loader differs: '+rel)
        files[rel]=data;loader_hashes[rel]=digest
    for item in (USB/'boot/grub/x86_64-efi').iterdir():
        if item.is_file():files[item.relative_to(USB).as_posix()]=item.read_bytes()
    visual=json.loads((BASE.parent/'usb-visual-v2-20261207/manifest.json').read_text('utf-8'))
    for row in visual['files']:
        if row['path']=='boot/grub/grub.cfg':continue
        data=(USB/row['path']).read_bytes()
        if sha(data)!=row['SHA256']:raise RuntimeError('Static fallback asset differs')
        files[row['path']]=data
    for name in ('Picker.efi','assets.bin','choice.env'):files['EFI/TribootMotion/'+name]=(BASE/'stage/EFI/TribootMotion'/name).read_bytes()
    # A stale valid choice must be reset before every launch, including escape/error paths.
    files['EFI/TribootMotion/choice.env']=env('firmware')
    if args.case=='missing-assets':files.pop('EFI/TribootMotion/assets.bin')
    if args.case=='malformed-assets':files['EFI/TribootMotion/assets.bin']=b'INVALID!'+files['EFI/TribootMotion/assets.bin'][8:]
    if args.case=='missing-env':files.pop('EFI/TribootMotion/choice.env')
    if args.case=='write-failure':files['EFI/TribootMotion/choice.env']=env('firmware')+bytes(512)
    files['boot/grub/grub.cfg']=config.encode()
    # Accommodate the original ISO loader's EFI-directory config lookup as well.
    files['EFI/boot/grub.cfg']=b'configfile /boot/grub/grub.cfg\n'
    img=run/'isolated-fat32.img';image=build(img,files)
    if img.resolve().parent!=run.resolve():raise RuntimeError('Unexpected image path')
    with img.open('r+b') as f:
        for offset in (67,6*512+67):f.seek(offset);f.write(struct.pack('<I',0x111f3a1c))
        f.flush();os.fsync(f.fileno())
    tools=BASE/'tools';code=tools/'emulator-runtime-extra/OVMF_CODE_4M.fd';var=run/'vars.fd';var.write_bytes((tools/'emulator-runtime-extra/OVMF_VARS_4M.fd').read_bytes())
    with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
    cmd=[str(tools/'qemu-portable/qemu-system-x86_64.exe'),'-machine','q35,accel=tcg','-m','256','-smp','1','-nodefaults','-device','qemu-xhci','-device','usb-kbd','-device','VGA,xres=1280,yres=800','-drive','if=pflash,format=raw,unit=0,readonly=on,file='+str(code),'-drive','if=pflash,format=raw,unit=1,file='+str(var),'-drive','if=none,id=stick,format=raw,file='+str(img),'-device','usb-storage,drive=stick,removable=true','-display','none','-qmp',f'tcp:127.0.0.1:{port},server=on,wait=off','-net','none','-no-reboot','-serial','file:'+str(run/'serial.log')]
    report={'case':args.case,'startedAt':now(),'run':str(run),'command':cmd,'isolatedFAT':image,'hostDrivesExposed':False,'networkExposed':False,'physicalUEFITest':False,'originalUSBLoadersSHA256':loader_hashes,'productionConfigSHA256':sha(wrapper.encode()),'productionLaunchBlockSHA256':sha(launch.encode()),'pickerSHA256':sha((BASE/'stage/EFI/TribootMotion/Picker.efi').read_bytes()),'assetSHA256':sha((BASE/'stage/EFI/TribootMotion/assets.bin').read_bytes()),'dispatchEndpoints':'serial stubs only; no OS images exposed'}
    proc=None;q=None;out=(run/'qemu.stdout.log').open('wb');err=(run/'qemu.stderr.log').open('wb')
    log=run/'serial.log';rendered=False
    try:
        proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=err);print(json.dumps({'status':'GRUB_INTEGRATION_STARTED','case':args.case,'pid':proc.pid,'run':str(run)}),flush=True);q=QMP(port,proc)
        start=time.monotonic()
        for i in range(100):
            if 'TEST_AFTER_WRAPPER' in serial(log):break
            q.shot(run/'latest.png')
            with Image.open(run/'latest.png') as im:
                w,h=im.size;p=im.getpixel((w//2,h//2))[:3]
                if w>=1280 and h>=800 and p[2]>180 and p[0]>80 and p[1]>100:
                    rendered=True;q.shot(run/'picker.png');break
            if 'TEST_AFTER_WRAPPER' in serial(log):break
            time.sleep(.15)
        ui_observed=time.monotonic()
        report['pickerRendered']=rendered;report['renderObservedAfterSeconds']=round(ui_observed-start,3)
        no_ui=args.case in ('missing-assets','malformed-assets','missing-env')
        if not no_ui and not rendered and args.case!='write-failure':raise RuntimeError('Production GRUB did not launch picker; inspect latest.png and serial.log')
        if no_ui and rendered:raise RuntimeError('Invalid launch prerequisites unexpectedly rendered picker')
        if rendered:
            if args.case in ('escape','stale-choice-reset'):q.key('esc')
            elif args.case!='timeout':
                choice=args.case if args.case in CHOICES else 'windows'
                n=CHOICES.index(choice) if choice in ('windows','macos','ubuntu') else 3
                for i in range(n):q.key('down');time.sleep(.08)
                if choice in ('install','safe','firmware'):
                    q.key('ret');time.sleep(.10)
                    for i in range(CHOICES.index(choice)-3):q.key('down');time.sleep(.08)
                sent=time.monotonic();q.key('ret');report['enterSentMonotonic']=sent
        deadline=time.monotonic()+(22 if args.case=='timeout' else 9)
        while time.monotonic()<deadline:
            text=serial(log)
            if 'TEST_AFTER_WRAPPER' in text:break
            time.sleep(.05)
        report['renderToReturnSeconds']=round(time.monotonic()-ui_observed,3)
        time.sleep(.65)
        text=serial(log);q.shot(run/'returned-to-grub.png');report['serialText']=text
        if args.case=='timeout' and not (16<=report['renderToReturnSeconds']<=23):raise RuntimeError('15s countdown plus 3s GRUB handoff timing outside expected bounds')
        if 'TEST_AFTER_WRAPPER' not in text:raise RuntimeError('Picker did not return to the same GRUB configuration')
        if 'syntax error' in text or 'Incorrect command' in text:raise RuntimeError('GRUB parse errors detected; dispatch alone does not validate production loaders')
        selected=[x for x in CHOICES if 'TEST_DISPATCH='+x in text]
        expected='windows' if args.case=='timeout' else (args.case if args.case in CHOICES else None)
        report['observedDispatch']=selected;report['expectedDispatch']=expected
        if selected!=([expected] if expected else []):raise RuntimeError('Unexpected GRUB dispatch: '+repr(selected))
        if expected_root not in text or 'TEST_ROOT_RESTORED=no' in text:raise RuntimeError('GRUB root was not restored')
        if 'syntax error' in text or 'Incorrect command' in text:raise RuntimeError('GRUB parse errors detected; dispatch alone does not validate production loaders')
        if expected and ('TEST_READY=yes' not in text or 'TEST_CHOICE='+expected not in text):raise RuntimeError('Selection import/ready gate mismatch')
        q.call('quit');proc.wait(timeout=10)
        if args.case!='missing-env':
            result=read_file(img,'EFI/TribootMotion/choice.env');report['envBytes']=len(result);report['envHeader']=result[:96].decode('ascii',errors='replace').rstrip('#')
            if args.case not in ('write-failure',) and ('triboot_choice='+(expected or 'none')+'\n').encode() not in result:raise RuntimeError('Stale choice reset or selection readback mismatch')
        report['status']='GRUB_PICKER_RETURN_DISPATCH_CASE_PASSED'
    except BaseException as exc:report['status']='GRUB_PICKER_RETURN_DISPATCH_CASE_FAILED';report['error']=repr(exc);raise
    finally:
        if proc is not None and proc.poll() is None:
            try:
                if q:q.call('quit')
                proc.wait(timeout=5)
            except Exception:proc.kill();proc.wait()
        if q:
            try:q.close()
            except Exception:pass
        out.close();err.close();report['finishedAt']=now();(run/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({'status':report.get('status'),'report':str(run/'report.json')}),flush=True)
if __name__=='__main__':main()
