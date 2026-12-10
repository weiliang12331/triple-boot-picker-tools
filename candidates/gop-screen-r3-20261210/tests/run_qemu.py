"""Exercise candidate EFI in a private FAT image with private OVMF vars; no host drives/network."""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,importlib.util,json,os,re,socket,subprocess,time,uuid
from PIL import Image,ImageChops
ROOT=Path(__file__).resolve().parents[1]
TOOLS=Path(r'D:\Administrator\MyDocuments\deepseek-harness\default-workspace\triple-boot-prep-20261206\postinstall-2033\usb-motion-ui-20261207\tools')
HELPER=TOOLS.parent/'tests/fat_image.py'
DEFAULT_OUT=Path(r'C:\Users\Administrator\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\LocalLow\DSH-Gop-Screen-R3-20261210')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
class QMP:
    def __init__(self,port,process):
        deadline=time.monotonic()+25
        while True:
            if process.poll() is not None:raise RuntimeError('QEMU exited before QMP')
            try:self.sock=socket.create_connection(('127.0.0.1',port),1);break
            except OSError:
                if time.monotonic()>deadline:raise
                time.sleep(.1)
        self.sock.settimeout(15);self.stream=self.sock.makefile('rwb',buffering=0)
        assert 'QMP' in json.loads(self.stream.readline());self.call('qmp_capabilities')
    def call(self,command,arguments=None):
        ident=uuid.uuid4().hex;req={'execute':command,'id':ident}
        if arguments is not None:req['arguments']=arguments
        self.stream.write((json.dumps(req)+'\n').encode())
        while True:
            reply=json.loads(self.stream.readline())
            if reply.get('id')==ident:
                if 'error' in reply:raise RuntimeError(reply['error'])
                return reply.get('return')
    def key(self,*keys):self.call('send-key',{'keys':[{'type':'qcode','data':k} for k in keys],'hold-time':80})
    def shot(self,path):
        ppm=path.with_suffix('.ppm');self.call('screendump',{'filename':str(ppm)})
        with Image.open(ppm) as im:im.convert('RGB').save(path)
        assert ppm.resolve().parent==path.resolve().parent;ppm.unlink();return path
    def close(self):self.stream.close();self.sock.close()
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary',type=Path,default=Path(r'D:\DSH\gop-screen-build-20261209\diagnostic\Picker.efi'))
    parser.add_argument('--assets',type=Path,default=Path(r'D:\DSH\project\三系统\usb-snap-menu-20261209\stage\EFI\TribootSnap\assets.bin'))
    parser.add_argument('--output',type=Path,default=DEFAULT_OUT)
    args=parser.parse_args()
    assert sha(HELPER)=='ada9cdec8ba97ac354afc9b950cdf75a82cfed12b071e88d552ba4a35d58cf28'
    spec=importlib.util.spec_from_file_location('fat_helper',HELPER);fat=importlib.util.module_from_spec(spec);spec.loader.exec_module(fat)
    run=args.output.resolve()/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]);run.mkdir(parents=True)
    assert str(run).isascii() and run.drive.upper()!='G:'
    code=TOOLS/'emulator-runtime-extra/OVMF_CODE_4M.fd';template=TOOLS/'emulator-runtime-extra/OVMF_VARS_4M.fd'
    variables=run/'OVMF_VARS.fd';variables.write_bytes(template.read_bytes())
    env=b'# GRUB Environment Block\ntriboot_choice=none\ntriboot_default=windows\n';env+=b'#'*(1024-len(env))
    disk=run/'isolated.img';fat.build(disk,{'EFI/BOOT/BOOTX64.EFI':args.binary.read_bytes(),'EFI/TribootSnap/assets.bin':args.assets.read_bytes(),'EFI/TribootSnap/choice.env':env})
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    serial=run/'serial.log'
    cmd=[str(TOOLS/'qemu-portable/qemu-system-x86_64.exe'),'-machine','q35,accel=tcg','-m','512','-smp','1','-nodefaults','-device','qemu-xhci','-device','usb-kbd','-device','VGA,xres=1280,yres=800,vgamem_mb=64','-drive',f'if=pflash,format=raw,unit=0,readonly=on,file={code}','-drive',f'if=pflash,format=raw,unit=1,file={variables}','-drive',f'if=none,id=stick,format=raw,file={disk}','-device','usb-storage,drive=stick,removable=true','-display','none','-qmp',f'tcp:127.0.0.1:{port},server=on,wait=off','-net','none','-no-reboot','-serial',f'file:{serial}']
    report={'status':'RUNNING','binarySHA256':sha(args.binary),'command':cmd,'physicalUEFITest':False,'hostDrivesExposed':False,'networkExposed':False,'usbWritten':False,'gpuRegistersAccessed':False}
    process=qmp=None
    try:
        with (run/'stdout.log').open('wb') as stdout,(run/'stderr.log').open('wb') as stderr:
            process=subprocess.Popen(cmd,cwd=run,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr)
            qmp=QMP(port,process)
            deadline=time.monotonic()+60
            while True:
                shot=qmp.shot(run/'boot.png')
                with Image.open(shot) as im:
                    rgb=im.convert('RGB');w,h=rgb.size;s=min(w/1280,h/800);ox=w/2-640*s;oy=h/2-400*s
                    crop=rgb.crop((int(ox+600*s),int(oy+320*s),int(ox+680*s),int(oy+400*s)))
                    white=sum(min(p)>165 and max(p)-min(p)<65 for p in crop.getdata())
                if white>150*s*s:break
                if time.monotonic()>deadline:raise RuntimeError('Picker not observed')
                time.sleep(.25)
            qmp.key('spc');time.sleep(.4);qmp.shot(run/'menu.png')
            # Both wrap directions, then rapid reversal, all within real EFI.
            for key in ['left']*5+['right']*5:
                qmp.key(key);time.sleep(.65)
            for key in ('right','left','right','left'):
                qmp.key(key);time.sleep(.07)
            time.sleep(.5)
            qmp.key('f2');time.sleep(.35);qmp.shot(run/'diagnostic.png')
            for keys in (('right',),('ret',),('ctrl','ret')):qmp.key(*keys);time.sleep(.08)
            qmp.shot(run/'diagnostic-ignored-keys.png')
            with Image.open(run/'diagnostic.png') as a,Image.open(run/'diagnostic-ignored-keys.png') as b:
                assert ImageChops.difference(a,b).getbbox() is None,'Ignored keys altered diagnostic or launched menu'
            # Keep diagnostic longer than normal deadline; no auto launch.
            started=time.monotonic()
            while time.monotonic()-started<16:
                assert process.poll() is None
                assert 'TBUI_EXIT' not in (serial.read_text(errors='replace') if serial.exists() else '')
                time.sleep(.2)
            qmp.key('esc');time.sleep(.4);qmp.shot(run/'returned.png')
            # Normalize focus to saved Windows after stress input; then select macOS.
            qmp.key('down');time.sleep(.65);qmp.key('up');time.sleep(.65)
            qmp.key('right');time.sleep(.8);qmp.key('ctrl','ret');time.sleep(.6);qmp.shot(run/'saved-macos.png')
            qmp.key('f2');time.sleep(.3);qmp.shot(run/'diagnostic-after-save.png')
            qmp.key('f2');time.sleep(.25);qmp.key('esc')
            deadline=time.monotonic()+10
            while time.monotonic()<deadline:
                text=serial.read_text(errors='replace') if serial.exists() else ''
                if 'TBUI_EXIT' in text:break
                time.sleep(.1)
            assert 'TBUI_EXIT' in text,'EFI did not return'
            def numbers(label):return [int(v) for v in re.search(r'^'+label+r' (.+)$',text,re.M).group(1).split()]
            assert numbers('TBUI_DEFAULT')[:2]==[1,1]
            assert numbers('TBUI_SELECTION')==[1,0]
            screen=numbers('TBUI_SCREEN');assert screen[0] in (1,2,3) and screen[1]==1 and screen[2]==0x11111234 and screen[3]>10
            assert numbers('TBUI_EXIT')==[0x8000000000000015]
            report.update(status='QEMU_DIAGNOSTIC_AND_SAVE_PASSED',screen=screen,default=numbers('TBUI_DEFAULT'),animationObserved=True,diagnosticHeldSeconds=16,diagnosticIgnoresLaunchAndSaveKeys=True)
    except BaseException as exc:
        report.update(status='FAILED',error=repr(exc));raise
    finally:
        if process is not None and process.poll() is None:
            try:
                if qmp:qmp.call('quit')
                process.wait(timeout=5)
            except Exception:process.kill();process.wait(timeout=5)
        if qmp:qmp.close()
        if report['status']=='QEMU_DIAGNOSTIC_AND_SAVE_PASSED':
            after=fat.read_file(disk,'EFI/TribootSnap/choice.env')
            assert b'triboot_choice=none\ntriboot_default=macos\n' in after
            report['envSHA256']=hashlib.sha256(after).hexdigest()
        report['run']=str(run);(run/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':main()
