"""同条件 QEMU/OVMF 前后对照及新候选键盘/诊断隔离回归；不附加宿主设备。"""
from pathlib import Path
from datetime import datetime,timezone
import argparse,hashlib,json,os,re,shutil,statistics,sys,time,uuid
from PIL import Image,ImageChops
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
REPO=ROOT.parents[1]
SHARED=REPO/'releases/five-item-picker-20261209/tests'
sys.path.insert(0,str(SHARED))
import isolated_default_test as isolation
import candidate_qemu as q
OUTPUT=Path(r'C:\Users\Administrator\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\LocalLow\DSH-SmoothUI-20261211')
isolation.INPUT_ROOTS=(ROOT,isolation.PROJECT)
isolation.TEST_OUTPUT_ROOT=OUTPUT
q.TEST_OUTPUT_ROOT=OUTPUT
q.ROOT=ROOT

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,data):p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def utc():return datetime.now(timezone.utc).isoformat()
def wait_exit(session,timeout=12):
 deadline=time.monotonic()+timeout
 while time.monotonic()<deadline:
  text=q.serial_text(session)
  if 'TBUI_EXIT' in text:return text
  time.sleep(.1)
 raise AssertionError('EFI exit marker missing')
def frames(text):
 result=[]
 for line in text.splitlines():
  if line.startswith('TBUI_FRAME '):
   t,draw,present,pixels,focus,episode=map(int,line.split()[1:]);result.append({'timeUs':t,'drawUs':draw,'presentUs':present,'totalUs':draw+present,'pixels':pixels,'focusX':focus,'episode':episode})
 return result
def summarize(rows):
 assert rows
 def stat(k):
  x=sorted(r[k] for r in rows)
  return {'mean':round(statistics.mean(x),3),'median':statistics.median(x),'p95':x[min(len(x)-1,int(.95*len(x)))],'max':max(x)}
 return {'frames':len(rows),'drawUs':stat('drawUs'),'presentUs':stat('presentUs'),'totalUs':stat('totalUs'),'pixels':stat('pixels'),'totalPixels':sum(r['pixels'] for r in rows)}
def shot(mp,session,label):return mp.screenshot(session/(label+'.png'))
def crop_match(actual,reference,box):
 with Image.open(actual) as a,Image.open(reference) as b:
  assert a.size==b.size==(2560,1600)
  delta=ImageChops.difference(a.convert('RGB').crop(box),b.convert('RGB').crop(box))
  assert delta.getbbox() is None, 'EFI/native reference differs: '+str(actual)
 return True

def run(label,binary,assets,parent,functional,reference):
 run=parent/label;run.mkdir()
 before={'binary':sha(binary),'assets':sha(assets)}
 disk=run/'isolated.img'
 q.build_fat_image(disk,{'EFI/BOOT/BOOTX64.EFI':binary.read_bytes(),'EFI/TribootSnap/assets.bin':assets.read_bytes(),'EFI/TribootSnap/choice.env':q.env_block()})
 session=run/'session';proc=mp=None
 report={'status':'RUNNING','label':label,'binarySHA256':before['binary'],'assetSHA256':before['assets'],'hostDrivesExposed':False,'networkExposed':False,'usbWritten':False,'physicalUEFITest':False,'startedAt':utc(),'benchmarkKeys':[]}
 try:
  proc,mp,variables,command=q.launch_machine(session,disk)
  report.update(pid=proc.pid,command=command)
  ready,probe=q.wait_for_picker(mp,proc,session,90)
  report['readiness']=probe
  shot(mp,session,'main-countdown')
  # 与两版相同，首个箭头同时取消倒计时；不先使用空格清掉该情景。
  for key in ['right']*5+['left']*5:
   mp.key(key);report['benchmarkKeys'].append(key);time.sleep(.55)
  for key in ('right','left','right','left','right','left'):
   mp.key(key);report['benchmarkKeys'].append(key);time.sleep(.07)
  time.sleep(.9)
  shot(mp,session,'benchmark-end')
  # 在公共基准结束处进入诊断页冻结动画统计，后续操作另行归档。
  mp.key('f2');time.sleep(.3);shot(mp,session,'benchmark-diagnostic')
  if functional:
   for keys in (('right',),('ret',),('ctrl','ret')):
    if len(keys)==1:mp.key(keys[0])
    else:mp.combo('left')
    time.sleep(.1)
   shot(mp,session,'diagnostic-ignored')
   with Image.open(session/'benchmark-diagnostic.png') as a,Image.open(session/'diagnostic-ignored.png') as b:
    assert ImageChops.difference(a,b).getbbox() is None
   deadline=time.monotonic()+16
   while time.monotonic()<deadline:
    assert proc.poll() is None and 'TBUI_EXIT' not in q.serial_text(session)
    time.sleep(.2)
   report['diagnosticHeldSeconds']=16
  # 退出诊断后立即退出EFI，基准统计只含共同键序列。
  mp.key('f2');time.sleep(.25);mp.key('esc')
  text=wait_exit(session)
  rows=frames(text);report['benchmarkFrames']=rows;report['benchmark']=summarize(rows)
  report['mode']=q.diagnostics(text)['mode']
  assert q.diagnostics(text)['exit']==0x8000000000000015
  assert q.parse_env(q.read_fat_file(disk,'EFI/TribootSnap/choice.env'))['default']=='windows'
  report['status']='PASSED'
 finally:
  q.stop_machine(proc,mp)
  report['qemuStopped']=proc is None or proc.poll() is not None
  report['finishedAt']=utc();report['screenshotsSHA256']={str(p.relative_to(run)):sha(p) for p in run.rglob('*.png')}
  write(run/'report.json',report)
 assert report['qemuStopped'] and sha(binary)==before['binary'] and sha(assets)==before['assets']
 if functional:report['functional']=functional_run(binary,assets,parent,reference)
 write(run/'report.json',report)
 return report

def functional_run(binary,assets,parent,reference):
 run=parent/'new-functional';run.mkdir();session=run/'session';disk=run/'isolated.img'
 q.build_fat_image(disk,{'EFI/BOOT/BOOTX64.EFI':binary.read_bytes(),'EFI/TribootSnap/assets.bin':assets.read_bytes(),'EFI/TribootSnap/choice.env':q.env_block()})
 proc=mp=None;report={'status':'RUNNING','usbWritten':False,'hostDrivesExposed':False,'networkExposed':False}
 def key(name,pause=1.0):mp.key(name);time.sleep(pause)
 try:
  proc,mp,variables,command=q.launch_machine(session,disk);report.update(pid=proc.pid,command=command)
  q.wait_for_picker(mp,proc,session,90);key('spc',.2)
  shot(mp,session,'main-cancelled')
  key('down');shot(mp,session,'gear-selected')
  if reference:crop_match(session/'gear-selected.png',reference/'gear-selected_2560x1600.png',(990,540,1570,1020))
  key('up');key('tab');shot(mp,session,'tab-gear')
  key('ret');shot(mp,session,'tools-install')
  if reference:crop_match(session/'tools-install.png',reference/'tools-install_2560x1600.png',(990,540,1570,1020))
  mp.combo('left');time.sleep(.3)
  assert q.parse_env(q.read_fat_file(disk,'EFI/TribootSnap/choice.env'))['default']=='windows'
  key('right');shot(mp,session,'tools-safe')
  if reference:crop_match(session/'tools-safe.png',reference/'tools-safe_2560x1600.png',(990,540,1570,1020))
  mp.combo('right');time.sleep(.3)
  assert q.parse_env(q.read_fat_file(disk,'EFI/TribootSnap/choice.env'))['default']=='windows'
  key('tab');key('left');key('left');shot(mp,session,'firpe-selected')
  if reference:crop_match(session/'firpe-selected.png',reference/'firpe-selected_2560x1600.png',(990,540,1570,1020))
  key('down');key('up');key('right');mp.combo('left');time.sleep(.5)
  assert q.parse_env(q.read_fat_file(disk,'EFI/TribootSnap/choice.env'))['default']=='macos'
  shot(mp,session,'saved-macos')
  key('right');mp.combo('right');time.sleep(.5)
  assert q.parse_env(q.read_fat_file(disk,'EFI/TribootSnap/choice.env'))['default']=='ubuntu'
  shot(mp,session,'saved-ubuntu');key('esc',.1);text=wait_exit(session)
  assert q.diagnostics(text)['exit']==0x8000000000000015
  report.update(status='PASSED',bothControlSidesSaved=True,toolsDefaultsRejected=True,tabUpDownAndEscape=True,nativeIconRegionsMatched=bool(reference),mode=q.diagnostics(text)['mode'])
 finally:
  q.stop_machine(proc,mp);report['qemuStopped']=proc is None or proc.poll() is not None
  report['screenshotsSHA256']={str(p.relative_to(run)):sha(p) for p in run.rglob('*.png')};write(run/'report.json',report)
 assert report['qemuStopped']
 return report

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--binary',type=Path,default=ROOT/'artifacts/Picker.efi')
 parser.add_argument('--assets',type=Path,default=ROOT/'artifacts/assets.bin')
 parser.add_argument('--reference',type=Path)
 args=parser.parse_args()
 assert args.binary.resolve().is_relative_to(ROOT) and args.assets.resolve().is_relative_to(ROOT)
 before_binary=REPO/'candidates/gear-align-20261211/deployment-local/align-readback/EFI/TribootSnap/Picker.efi'
 before_assets=REPO/'candidates/gear-align-20261211/deployment-local/align-readback/EFI/TribootSnap/assets.bin'
 assert sha(before_binary)=='fbd237aa39eba2ea3401924222858a34bc7d9f97262a88634927cd8bebe2e07f'
 assert sha(before_assets)=='87ee4c5a69d2eeb578fc5bf62fd84afe3cea16eb9c90b50b83a414c21b5734f0'
 parent=OUTPUT/('comparison-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]);parent.mkdir(parents=True)
 report={'status':'RUNNING','usbWritten':False,'physicalNoFlickerClaimed':False,'physicalRefreshMeasured':False,'run':str(parent)}
 try:
  report['before']=run('before',before_binary,before_assets,parent,False,None)
  report['after']=run('after',args.binary,args.assets,parent,True,args.reference)
  a=report['before']['benchmark'];b=report['after']['benchmark']
  report['comparison']={'environment':'QEMU TCG / OVMF 相同机器参数、同一键序列','before':a,'after':b,'note':'耗时是guest计时器测得的软件绘制/提交耗时；模拟显存直写不代表实体VRAM耗时或无闪烁验收。两种曲线时长不同，帧数可能不同。'}
  report['status']='PASSED'
 finally:
  write(parent/'comparison.json',report);print(json.dumps({'status':report['status'],'report':str(parent/'comparison.json')},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
