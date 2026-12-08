"""Run only a disposable file-backed EFI test machine; never exposes host disks/network."""
from pathlib import Path
from datetime import datetime
import argparse,json,os,socket,subprocess,time,uuid
from PIL import Image
from fat_image import build,read_file
BASE=Path(__file__).resolve().parents[1]
QEMU=BASE/'tools/qemu-portable/qemu-system-x86_64.exe'

class QMP:
    def __init__(self,port,process,timeout=20):
        deadline=time.monotonic()+timeout
        while True:
            if process.poll() is not None:raise RuntimeError('QEMU exited before QMP connected')
            try:self.sock=socket.create_connection(('127.0.0.1',port),timeout=1);break
            except OSError:
                if time.monotonic()>deadline:raise
                time.sleep(.1)
        self.sock.settimeout(20);self.f=self.sock.makefile('rwb',buffering=0);hello=self.recv()
        if 'QMP' not in hello:raise RuntimeError('QMP greeting missing')
        self.call('qmp_capabilities')
    def recv(self):return json.loads(self.f.readline())
    def call(self,execute,args=None):
        ident=uuid.uuid4().hex;req={'execute':execute,'id':ident}
        if args is not None:req['arguments']=args
        self.f.write((json.dumps(req)+'\n').encode())
        while True:
            result=self.recv()
            if result.get('id')!=ident:continue
            if 'error' in result:raise RuntimeError(str(result['error']))
            return result.get('return')
    def key(self,key):return self.call('send-key',{'keys':[{'type':'qcode','data':key}],'hold-time':30})
    def shot(self,path):
        self.call('screendump',{'filename':str(path.with_suffix('.ppm'))})
        with Image.open(path.with_suffix('.ppm')) as im:im.save(path)
        return str(path)
    def close(self):self.f.close();self.sock.close()

def main():
    p=argparse.ArgumentParser();p.add_argument('--case',choices=['motion','timeout','select','escape','missing-assets','missing-env'],default='motion');p.add_argument('--executable');args=p.parse_args()
    code=BASE/'tools/emulator-runtime-extra/OVMF_CODE_4M.fd';variables=BASE/'tools/emulator-runtime-extra/OVMF_VARS_4M.fd'
    exe=Path(args.executable) if args.executable else BASE/'stage/EFI/TribootMotion/Picker.efi'
    for item in (QEMU,code,variables,exe):
        if not item.is_file():raise RuntimeError('Missing test dependency: '+str(item))
    run=BASE/'test-results'/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+args.case+'-'+uuid.uuid4().hex[:8]);run.mkdir(parents=True)
    files={'EFI/BOOT/BOOTX64.EFI':exe.read_bytes(),'EFI/TribootMotion/assets.bin':(BASE/'stage/EFI/TribootMotion/assets.bin').read_bytes(),'EFI/TribootMotion/choice.env':(BASE/'stage/EFI/TribootMotion/choice.env').read_bytes()}
    if args.case=='missing-assets':files.pop('EFI/TribootMotion/assets.bin')
    if args.case=='missing-env':files.pop('EFI/TribootMotion/choice.env')
    img=run/'isolated-fat32.img';image_receipt=build(img,files)
    var=run/'vars.fd';var.write_bytes(variables.read_bytes())
    with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
    cmd=[str(QEMU),'-machine','q35,accel=tcg','-m','256','-smp','1','-nodefaults','-device','qemu-xhci','-device','usb-kbd','-device','VGA,xres=1280,yres=800','-drive','if=pflash,format=raw,unit=0,readonly=on,file='+str(code),'-drive','if=pflash,format=raw,unit=1,file='+str(var),'-drive','if=none,id=stick,format=raw,file='+str(img),'-device','usb-storage,drive=stick,removable=true','-display','none','-qmp','tcp:127.0.0.1:'+str(port)+',server=on,wait=off','-net','none','-no-reboot','-serial','file:'+str(run/'serial.log')]
    out=(run/'qemu.stdout.log').open('wb');err=(run/'qemu.stderr.log').open('wb');proc=None;q=None;shots=[];events=[]
    report={'case':args.case,'run':str(run),'startedAt':datetime.now().astimezone().isoformat(),'isolatedFAT':image_receipt,'hostDrivesExposed':False,'networkExposed':False,'physicalUEFITest':False,'command':cmd}
    try:
        proc=subprocess.Popen(cmd,stdout=out,stderr=err,stdin=subprocess.DEVNULL)
        print(json.dumps({'status':'QEMU_TEST_STARTED','case':args.case,'run':str(run),'pid':proc.pid}),flush=True)
        q=QMP(port,proc)
        # Observe render rather than assuming a fixed boot duration.
        found=False;start=time.monotonic()
        for i in range(60):
            shot=run/f'boot-{i:02}.png';q.shot(shot)
            with Image.open(shot) as im:
                w,h=im.size;pixel=im.getpixel((w//2,h//2))[:3]
                if w>=1280 and h>=800 and pixel[2]>180 and pixel[0]>80 and pixel[1]>100:
                    found=True;shots.append(str(shot));break
            if proc.poll() is not None:break
            time.sleep(.25)
        report['pickerRendered']=found;report['bootObservedSeconds']=round(time.monotonic()-start,3)
        if args.case in ('missing-assets',):
            report['failureFallbackObserved']=not found
        elif not found:raise RuntimeError('Native picker did not render; inspect isolated screenshots')
        elif args.case=='motion':
            q.key('down');events.append({'key':'down','at':time.monotonic()});
            for i in range(8):
                shots.append(q.shot(run/f'move-down-{i:02}.png'));time.sleep(.018)
            q.key('down');time.sleep(.035);q.key('up')
            for i in range(8):
                shots.append(q.shot(run/f'retarget-{i:02}.png'));time.sleep(.018)
            q.key('down');time.sleep(.24);q.key('down');time.sleep(.24);q.key('ret');time.sleep(.24)
            shots.append(q.shot(run/'tools-menu.png'))
            q.key('down');time.sleep(.24);shots.append(q.shot(run/'tools-selection.png'))
            q.key('esc');time.sleep(.24);shots.append(q.shot(run/'back-main.png'))
            q.key('esc');time.sleep(.5)
        elif args.case=='timeout':
            time.sleep(17);shots.append(q.shot(run/'after-timeout.png'))
        elif args.case=='select':
            q.key('down');time.sleep(.25);shots.append(q.shot(run/'macos-selected.png'));q.key('ret');time.sleep(.6)
        elif args.case=='missing-env':
            q.key('ret');time.sleep(.6);shots.append(q.shot(run/'after-rejected-write.png'))
        elif args.case=='escape':q.key('esc');time.sleep(.5)
        q.call('quit');proc.wait(timeout=10)
        if args.case!='missing-env':
            env=read_file(img,'EFI/TribootMotion/choice.env');report['choiceEnvText']=env[:96].decode('ascii').rstrip('#');report['choiceEnvBytes']=len(env)
            expected='macos' if args.case=='select' else ('windows' if args.case=='timeout' else 'none')
            if ('triboot_choice='+expected+'\n').encode() not in env:raise RuntimeError('Unexpected choice written: '+report['choiceEnvText'])
        report['status']='ISOLATED_NATIVE_PICKER_CASE_PASSED';report['screenshots']=shots
    except BaseException as exc:
        report['status']='ISOLATED_NATIVE_PICKER_CASE_FAILED';report['error']=repr(exc);raise
    finally:
        if proc is not None and proc.poll() is None:
            try:
                if q:q.call('quit')
                proc.wait(timeout=5)
            except Exception:proc.kill();proc.wait()
        if q:
            try:q.close()
            except Exception:pass
        out.close();err.close();report['finishedAt']=datetime.now().astimezone().isoformat();(run/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({'status':report['status'],'report':str(run/'report.json'),'physicalUEFITest':False},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
