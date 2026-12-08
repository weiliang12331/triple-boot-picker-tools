"""Run the exact production EFI in an isolated file-backed UEFI/GRUB machine.
No host disks, writable host folders, or network are exposed to the guest.
"""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,json,os,socket,struct,subprocess,sys,time,uuid
import numpy as np
from PIL import Image
L=Path(__file__).resolve().parents[1];R=L.parent;M=R/'usb-motion-ui-20261207'
sys.path.insert(0,str(M/'tests'))
from fat_image import build,read_file
from qemu_picker_test import QMP
CHOICES=('windows','macos','ubuntu','install','safe','firmware')
CASES=CHOICES+('motion','performance','timeout','escape','missing-assets','malformed-assets','missing-env','write-failure','stale-choice-reset')
def sha(b):return hashlib.sha256(b).hexdigest()
def readlog(p):return p.read_text('utf-8',errors='replace') if p.exists() else ''
def env(s):
 b=b'# GRUB Environment Block\ntriboot_choice='+s.encode()+b'\n';return b+b'#'*(1024-len(b))
def frame_data(path):
 with Image.open(path) as im:
  a=np.asarray(im.convert('RGB'));h,w=a.shape[:2];scale=min(w/1280,h/800);centers=[];logos=[]
  for cx in (400,640,880):
   x=int(w/2+(cx-640)*scale);y=int(h/2-40*scale);r=int(66*scale)
   crop=a[max(0,y-r):min(h,y+r),max(0,x-r):min(w,x+r)]
   centers.append(int(np.count_nonzero((crop.max(2).astype(int)-crop.min(2)>20)&(crop.max(2)>80))))
   logos.append(int(np.count_nonzero((crop.min(2)>175)&(crop.max(2).astype(int)-crop.min(2)<55))))
  return {'width':w,'height':h,'scale':scale,'colorTilePixels':centers,'logoPixels':logos,'rendered':min(centers)>500*scale*scale and min(logos)>150*scale*scale}
def main():
 p=argparse.ArgumentParser();p.add_argument('--case',required=True,choices=CASES);p.add_argument('--resolution',default='2560x1600');p.add_argument('--direct',action='store_true');p.add_argument('--synthetic-panel',action='store_true');a=p.parse_args()
 if a.synthetic_panel and (not a.direct or a.resolution not in ('1280x800','1920x1080')):raise RuntimeError('Synthetic EDID is limited to direct 1280x800 or 1920x1080 panel tests')
 w,h=map(int,a.resolution.split('x'))
 if (w,h) not in ((2560,1600),(1920,1080),(1280,800)):raise RuntimeError('Unsupported test mode')
 run=L/'test-results'/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+a.case+'-'+a.resolution+'-'+uuid.uuid4().hex[:6]);run.mkdir(parents=True)
 cfg=(L/'stage/boot/grub/grub.cfg').read_text('utf-8');files={};loaders={}
 if a.direct:
   adapter=L/('tests/panel_edid_loader_1920.efi' if a.resolution=='1920x1080' else 'tests/panel_edid_loader.efi')
   files['EFI/BOOT/BOOTX64.EFI']=(adapter if a.synthetic_panel else L/'stage/EFI/TribootLiquid/Picker.efi').read_bytes()
 else:
  for n in ('bootx64.efi','grubx64.efi','mmx64.efi'):
   rel='EFI/boot/'+n;data=(Path('G:/')/rel).read_bytes();files[rel]=data;loaders[rel]=sha(data)
  for f in Path('G:/boot/grub/x86_64-efi').iterdir():
   if f.is_file():files['boot/grub/x86_64-efi/'+f.name]=f.read_bytes()
  manifest=json.loads((R/'usb-visual-v2-20261207/manifest.json').read_text('utf-8'))
  for row in manifest['files']:
   if row['path']!='boot/grub/grub.cfg':files[row['path']]=(Path('G:/')/row['path']).read_bytes()
  marker='# BEGIN TRIBOOT MOTION LAUNCH WRAPPER';end='# END TRIBOOT MOTION LAUNCH WRAPPER'
  before,part=cfg.split(marker,1);launch,tail=part.split(end,1);launch=marker+launch+end+'\n';funcs='\n'
  for c in CHOICES:funcs+='function triboot_dispatch_'+c+' {\n terminal_output console serial\n echo TEST_DISPATCH='+c+'\n}\n'
  instrument='set prefix=($root)/boot/grub\ninsmod serial\nserial --unit=0 --speed=115200\nterminal_output console serial\n'+before+funcs+'set triboot_choice=firmware\n'+launch+'\nterminal_output console serial\necho TEST_AFTER_WRAPPER\necho TEST_READY=$triboot_dispatch_ready\necho TEST_CHOICE=$triboot_choice\nif [ "$root" = "$triboot_saved_root" ]; then\n echo TEST_ROOT_RESTORED=yes\nfi\nset timeout=-1\nterminal_output console\n'+tail
  files['boot/grub/grub.cfg']=instrument.encode();files['EFI/boot/grub.cfg']=b'configfile /boot/grub/grub.cfg\n';(run/'instrumented-grub.cfg').write_bytes(instrument.encode())
 for n in ('Picker.efi','assets.bin','choice.env'):files['EFI/TribootLiquid/'+n]=(L/'stage/EFI/TribootLiquid'/n).read_bytes()
 if not a.direct:files['EFI/TribootLiquid/choice.env']=env('firmware')
 if a.case=='missing-assets':files.pop('EFI/TribootLiquid/assets.bin')
 if a.case=='malformed-assets':files['EFI/TribootLiquid/assets.bin']=b'INVALID!'+files['EFI/TribootLiquid/assets.bin'][8:]
 if a.case=='missing-env':files.pop('EFI/TribootLiquid/choice.env')
 if a.case=='write-failure':files['EFI/TribootLiquid/choice.env']=env('firmware')+bytes(512)
 img=run/'isolated-fat32.img';receipt=build(img,files)
 with img.open('r+b') as f:
  for off in (67,6*512+67):f.seek(off);f.write(struct.pack('<I',0x111f3a1c))
  f.flush();os.fsync(f.fileno())
 tools=M/'tools';var=run/'vars.fd';var.write_bytes((tools/'emulator-runtime-extra/OVMF_VARS_4M.fd').read_bytes())
 with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
 cmd=[str(tools/'qemu-portable/qemu-system-x86_64.exe'),'-machine','q35,accel=tcg','-m','512','-smp','1','-nodefaults','-device','qemu-xhci','-device','usb-kbd','-device',(f'VGA,xres={w},yres={h},vgamem_mb=64' if (w,h)==(2560,1600) else f'VGA,edid=off,xres={w},yres={h},xmax={w},ymax={h},vgamem_mb=64' if a.synthetic_panel else f'virtio-vga,xres={w},yres={h},max_outputs=1'),'-drive','if=pflash,format=raw,unit=0,readonly=on,file='+str(tools/'emulator-runtime-extra/OVMF_CODE_4M.fd'),'-drive','if=pflash,format=raw,unit=1,file='+str(var),'-drive','if=none,id=stick,format=raw,file='+str(img),'-device','usb-storage,drive=stick,removable=true','-display','none','-qmp',f'tcp:127.0.0.1:{port},server=on,wait=off','-net','none','-no-reboot','-serial','file:'+str(run/'serial.log')]
 report={'case':a.case,'requestedResolution':[w,h],'direct':a.direct,'run':str(run),'startedAt':datetime.now().astimezone().isoformat(),'image':receipt,'command':cmd,'physicalUEFITest':False,'hostDrivesExposed':False,'networkExposed':False,'productionConfigSHA256':sha(cfg.encode()),'pickerSHA256':sha((L/'stage/EFI/TribootLiquid/Picker.efi').read_bytes()),'assetSHA256':sha((L/'stage/EFI/TribootLiquid/assets.bin').read_bytes()),'originalUSBLoadersSHA256':loaders,'OSDispatchUsesStubs':not a.direct}
 report['syntheticPanelEDID']=bool(a.synthetic_panel)
 if a.synthetic_panel:
   report['panelAdapterSHA256']=sha(adapter.read_bytes());report['panelAdapter']=adapter.relative_to(L).as_posix();report['testScope']=f'Unchanged production picker with explicit same-GOP synthetic {w}x{h} EDID, not a real panel observation'
 q=None;proc=None;out=(run/'stdout.log').open('wb');err=(run/'stderr.log').open('wb');log=run/'serial.log'
 try:
  proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=err);q=QMP(port,proc);print(json.dumps({'status':'LIQUID_TEST_STARTED','case':a.case,'run':str(run),'pid':proc.pid}),flush=True)
  found=False;observed={};boot_deadline=time.monotonic()+35
  while time.monotonic()<boot_deadline:
   if 'TEST_AFTER_WRAPPER' in readlog(log):break
   q.shot(run/'latest.png');observed=frame_data(run/'latest.png')
   if observed['rendered']:found=True;q.shot(run/'picker.png');break
   time.sleep(.12)
  report['pickerRendered']=found;report['display']=observed
  invalid=a.case in ('missing-assets','malformed-assets','missing-env','write-failure')
  if not invalid and not found:raise RuntimeError('Liquid picker did not render')
  ui_at=time.monotonic()
  if found:
   if observed['width']!=w or observed['height']!=h:raise RuntimeError('Native output differs from simulated panel')
   if a.case=='motion':
    q.key('right')
    for i in range(12):q.call('screendump',{'filename':str(run/f'move-{i:02}.ppm')});time.sleep(.004)
    q.key('right');time.sleep(.025);q.key('left')
    for i in range(12):q.call('screendump',{'filename':str(run/f'retarget-{i:02}.ppm')});time.sleep(.004)
    for image in sorted(list(run.glob('move-*.ppm'))+list(run.glob('retarget-*.ppm'))):
     with Image.open(image) as im:im.save(image.with_suffix('.png'))
    q.key('right');time.sleep(.24);q.key('right');time.sleep(.24);q.key('ret');time.sleep(.30);q.shot(run/'rescue.png');q.key('esc');time.sleep(.30);q.shot(run/'back-main.png');q.key('esc')
   elif a.case=='performance':
    report['timingCapturePolicy']='No QMP screendumps during the measured transition window'
    for cycle in range(8):
     q.key('right');time.sleep(.055);q.key('left');time.sleep(.24);q.key('right');time.sleep(.25);q.key('left');time.sleep(.24)
    for step in range(3):q.key('right');time.sleep(.24)
    q.key('ret');time.sleep(.30)
    for cycle in range(4):q.key('right');time.sleep(.08);q.key('left');time.sleep(.24)
    q.key('esc');time.sleep(.30);q.key('esc')
   elif a.case in ('escape','stale-choice-reset'):q.key('esc')
   elif a.case!='timeout':
    target=a.case if a.case in CHOICES else 'windows';n=CHOICES.index(target) if target in CHOICES[:3] else 3
    for i in range(n):q.key('right');time.sleep(.08)
    if target in CHOICES[3:]:
     q.key('ret');time.sleep(.26)
     for i in range(CHOICES.index(target)-3):q.key('right');time.sleep(.08)
    q.key('ret')
  if not a.direct:
   deadline=time.monotonic()+(26 if a.case=='timeout' else 20)
   while time.monotonic()<deadline and not all(marker in readlog(log) for marker in ('TEST_AFTER_WRAPPER','TEST_ROOT_RESTORED=yes')):time.sleep(.05)
   text=readlog(log);report['serialText']=text;report['renderToReturnSeconds']=round(time.monotonic()-ui_at,3)
   if 'TEST_AFTER_WRAPPER' not in text or 'TEST_ROOT_RESTORED=yes' not in text:raise RuntimeError('Original GRUB return/root restoration absent')
   if 'syntax error' in text or 'Incorrect command' in text:raise RuntimeError('GRUB parser error')
   selected=[c for c in CHOICES if 'TEST_DISPATCH='+c in text];expected='windows' if a.case=='timeout' else (a.case if a.case in CHOICES else None)
   if selected!=([expected] if expected else []):raise RuntimeError('Wrong dispatch '+str(selected))
   report['observedDispatch']=selected
   if a.case=='timeout' and not 16<=report['renderToReturnSeconds']<=26:raise RuntimeError('15s timeout/3s return outside tolerance')
  else:time.sleep(1)
  time.sleep(.5);q.shot(run/'after-return.png');q.call('quit');proc.wait(timeout=10)
  if a.case!='missing-env':
   result=read_file(img,'EFI/TribootLiquid/choice.env');report['choiceEnvBytes']=len(result);report['choiceEnvText']=result[:96].decode('ascii',errors='replace').rstrip('#')
   expected='windows' if a.case=='timeout' else (a.case if a.case in CHOICES else 'none')
   if a.case!='write-failure' and ('triboot_choice='+expected+'\n').encode() not in result:raise RuntimeError('Choice readback/stale reset differs')
  report['status']='LIQUID_UEFI_CASE_PASSED'
 except BaseException as exc:report['status']='LIQUID_UEFI_CASE_FAILED';report['error']=repr(exc);raise
 finally:
  if proc and proc.poll() is None:
   try:
    if q:q.call('quit')
    proc.wait(timeout=5)
   except Exception:proc.kill();proc.wait()
  if q:
   try:q.close()
   except Exception:pass
  out.close();err.close();report['finishedAt']=datetime.now().astimezone().isoformat();report['screenshotsSHA256']={f.name:sha(f.read_bytes()) for f in run.glob('*.png')};(run/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({'status':report.get('status'),'report':str(run/'report.json')}),flush=True)
if __name__=='__main__':main()
