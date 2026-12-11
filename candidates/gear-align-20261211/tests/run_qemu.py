"""Exercise the approved gear-alignment EFI in private FAT/OVMF; no host disks or network."""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,importlib.util,json,os,re,socket,subprocess,sys,time,uuid
from PIL import Image,ImageChops
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
TOOLS=Path(r'D:\Administrator\MyDocuments\deepseek-harness\default-workspace\triple-boot-prep-20261206\postinstall-2033\usb-motion-ui-20261207\tools')
HELPER=TOOLS.parent/'tests/fat_image.py'
DEFAULT_OUT=Path(r'C:\Users\Administrator\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\LocalLow\DSH-Gear-Align-20261211')
PICKER_SHA256='fbd237aa39eba2ea3401924222858a34bc7d9f97262a88634927cd8bebe2e07f'
ASSETS_SHA256='87ee4c5a69d2eeb578fc5bf62fd84afe3cea16eb9c90b50b83a414c21b5734f0'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def local_path(value,root):
    path=Path(value).absolute()
    assert not str(path).startswith(('\\\\','//')) and ',' not in str(path)
    assert path.is_relative_to(root) and path.resolve()==path,'Local regular paths only'
    for part in (path,*path.parents):
        if part.exists():assert not part.is_symlink() and not (getattr(part.lstat(),'st_file_attributes',0)&0x400),'No reparse points'
    return path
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
            line=self.stream.readline()
            if not line:raise RuntimeError('QMP connection closed')
            reply=json.loads(line)
            if reply.get('id')==ident:
                if 'error' in reply:raise RuntimeError(reply['error'])
                return reply.get('return')
    def key(self,*keys):self.call('send-key',{'keys':[{'type':'qcode','data':k} for k in keys],'hold-time':80})
    def shot(self,path):
        ppm=path.with_suffix('.ppm');self.call('screendump',{'filename':str(ppm)})
        with Image.open(ppm) as im:im.convert('RGB').save(path)
        assert ppm.resolve().parent==path.resolve().parent;ppm.unlink();return path
    def close(self):self.stream.close();self.sock.close()
def picker_probe(path):
    """Reject OVMF splash; require all five colored tiles and the centered logo."""
    with Image.open(path) as image:
        rgb=image.convert('RGB');w,h=rgb.size;s=min(w/1280,h/800);ox=w/2-640*s;oy=h/2-400*s
        counts=[]
        for center in (160,400,640,880,1120):
            x,y,r=int(ox+center*s),int(oy+360*s),max(1,int(63*s))
            crop=rgb.crop((x-r,y-r,x+r,y+r))
            counts.append(sum(max(p)-min(p)>12 and max(p)>25 for p in crop.getdata()))
        x,y,r=int(ox+640*s),int(oy+360*s),max(1,int(44*s))
        logo=rgb.crop((x-r,y-r,x+r,y+r))
        white=sum(min(p)>165 and max(p)-min(p)<65 for p in logo.getdata())
        return {'size':[w,h],'scale':s,'coloredTilePixels':counts,'centerLogoPixels':white,
                'pickerHeuristic':min(counts)>100*s*s and white>100*s*s}
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary',type=Path,default=ROOT/'stage/EFI/TribootSnap/Picker.efi')
    parser.add_argument('--assets',type=Path,default=ROOT/'stage/EFI/TribootSnap/assets.bin')
    parser.add_argument('--output',type=Path,default=DEFAULT_OUT)
    args=parser.parse_args()
    local_path(args.binary,ROOT);local_path(args.assets,ROOT)
    assert args.binary.is_file() and sha(args.binary)==PICKER_SHA256 and args.binary.stat().st_size==570880
    assert args.assets.is_file() and sha(args.assets)==ASSETS_SHA256
    assert sha(HELPER)=='ada9cdec8ba97ac354afc9b950cdf75a82cfed12b071e88d552ba4a35d58cf28'
    spec=importlib.util.spec_from_file_location('fat_helper',HELPER);fat=importlib.util.module_from_spec(spec);spec.loader.exec_module(fat)
    output=local_path(args.output,DEFAULT_OUT)
    run=output/('qemu-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]);run.mkdir(parents=True,exist_ok=False)
    assert str(run).isascii()
    code=TOOLS/'emulator-runtime-extra/OVMF_CODE_4M.fd';template=TOOLS/'emulator-runtime-extra/OVMF_VARS_4M.fd'
    variables=run/'OVMF_VARS.fd';variables.write_bytes(template.read_bytes())
    env=b'# GRUB Environment Block\ntriboot_choice=none\ntriboot_default=windows\n';env+=b'#'*(1024-len(env))
    disk=run/'isolated.img';fat.build(disk,{'EFI/BOOT/BOOTX64.EFI':args.binary.read_bytes(),'EFI/TribootSnap/assets.bin':args.assets.read_bytes(),'EFI/TribootSnap/choice.env':env})
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    serial=run/'serial.log'
    cmd=[str(TOOLS/'qemu-portable/qemu-system-x86_64.exe'),'-machine','q35,accel=tcg','-m','512','-smp','1','-nodefaults','-device','qemu-xhci','-device','usb-kbd','-device','VGA,xres=1280,yres=800,vgamem_mb=64','-drive',f'if=pflash,format=raw,unit=0,readonly=on,file={code}','-drive',f'if=pflash,format=raw,unit=1,file={variables}','-drive',f'if=none,id=stick,format=raw,file={disk}','-device','usb-storage,drive=stick,removable=true','-display','none','-qmp',f'tcp:127.0.0.1:{port},server=on,wait=off','-net','none','-no-reboot','-serial',f'file:{serial}']
    report={'status':'RUNNING','binarySHA256':sha(args.binary),'binaryBytes':args.binary.stat().st_size,'assetsSHA256':sha(args.assets),'fatHelperSHA256':sha(HELPER),'command':cmd,'physicalUEFITest':False,'physicalNoFlickerClaimed':False,'hostDrivesExposed':False,'rawDisksExposed':False,'networkExposed':False,'usbWritten':False,'usbDeviceAccessed':False,'gpuRegistersAccessed':False,'startedAt':datetime.now().astimezone().isoformat()}
    process=qmp=None
    try:
        try:
            child_env=os.environ.copy();child_env['TEMP']=str(run);child_env['TMP']=str(run)
            with (run/'stdout.log').open('wb') as stdout,(run/'stderr.log').open('wb') as stderr:
                process=subprocess.Popen(cmd,cwd=run,env=child_env,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr)
                report['qemuPID']=process.pid
                qmp=QMP(port,process)
                deadline=time.monotonic()+75;consecutive=0;observations=[]
                while True:
                    shot=qmp.shot(run/'boot.png');probe=picker_probe(shot)
                    observations.append(probe)
                    consecutive=consecutive+1 if probe['pickerHeuristic'] else 0
                    if consecutive>=2:
                        time.sleep(.5);shot=qmp.shot(run/'boot.png');probe=picker_probe(shot)
                        if probe['pickerHeuristic']:break
                        consecutive=0
                    if time.monotonic()>deadline:raise RuntimeError('Five-tile Picker not observed')
                    time.sleep(.2)
                w,h=probe['size'];report['bootProbe']=probe;report['bootProbeObservations']=observations
                qmp.key('spc');time.sleep(.4);qmp.shot(run/'menu.png')
                assert picker_probe(run/'menu.png')['pickerHeuristic'],'Menu frame is not the real Picker'
                # Real EFI gear-selected frame after the carousel has settled, then restore Windows.
                qmp.key('left');time.sleep(1.0);qmp.shot(run/'gear-selected.png')
                # Gear is intentionally gray and the carousel exposes three tiles here.
                # Compare only its icon region to the owner-reviewed native preview, not Windows readiness.
                reference=ROOT/'design-review/gear-selected_2560x1600.png'
                assert sha(reference)=='61863b2bcd11fef7cef11c07166cc49d40ca55ae1335213b315b8273929e3029'
                with Image.open(reference) as preview,Image.open(run/'gear-selected.png') as gear:
                    assert gear.size==preview.size==tuple(probe['size'])
                    icon_box=(1190,630,1370,810)
                    icon_match=ImageChops.difference(preview.convert('RGB').crop(icon_box),gear.convert('RGB').crop(icon_box)).getbbox() is None
                    assert icon_match,'Real EFI gear icon differs from approved preview'
                gear_probe={'size':probe['size'],'iconMatchesApprovedPreview':icon_match,'iconPixelBox':list(icon_box),'referenceSHA256':sha(reference),'readinessInheritedFromVerifiedMenu':True}
                with Image.open(run/'menu.png') as before,Image.open(run/'gear-selected.png') as gear:
                    assert before.size==gear.size and ImageChops.difference(before,gear).getbbox() is not None,'Gear navigation did not change the menu'
                report['gearSelectedProbe']=gear_probe
                qmp.key('right');time.sleep(.8)
                # Preserve R3: both wrap directions and rapid reversal within the real EFI.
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
                # Preserve R3: remain in diagnostics beyond the normal countdown without launch.
                started=time.monotonic()
                while time.monotonic()-started<16:
                    assert process.poll() is None
                    assert 'TBUI_EXIT' not in (serial.read_text(errors='replace') if serial.exists() else '')
                    time.sleep(.2)
                qmp.key('esc');time.sleep(.4);qmp.shot(run/'returned.png')
                # Preserve R3: normalize focus, save macOS, inspect diagnostics, and return.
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
                report.update(screen=screen,default=numbers('TBUI_DEFAULT'),selection=numbers('TBUI_SELECTION'),exit=numbers('TBUI_EXIT'),animationObserved=True,diagnosticHeldSeconds=16,diagnosticIgnoresLaunchAndSaveKeys=True,gearSelectedFrame='gear-selected.png',gearSelectedSettleSeconds=1.0,framebufferSize=[w,h])
        finally:
            if process is not None and process.poll() is None:
                try:
                    if qmp:qmp.call('quit')
                    process.wait(timeout=5)
                except Exception:process.kill();process.wait(timeout=5)
            if qmp:
                try:qmp.close()
                except OSError:pass
            report['qemuStopped']=process is None or process.poll() is not None
            report['qemuReturnCode']=process.poll() if process is not None else None
        assert report['qemuStopped'],'Guest remains running'
        after=fat.read_file(disk,'EFI/TribootSnap/choice.env')
        assert b'triboot_choice=none\ntriboot_default=macos\n' in after
        assert sha(args.binary)==PICKER_SHA256 and sha(args.assets)==ASSETS_SHA256,'Input changed during execution'
        report.update(status='QEMU_DIAGNOSTIC_AND_SAVE_PASSED',envSHA256=hashlib.sha256(after).hexdigest())
    except BaseException as exc:
        report.update(status='FAILED',error=repr(exc));raise
    finally:
        report['qemuStopped']=process is None or process.poll() is not None
        report['screenshotsSHA256']={p.name:sha(p) for p in sorted(run.glob('*.png'))}
        report['finishedAt']=datetime.now().astimezone().isoformat()
        report['run']=str(run);(run/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':main()
