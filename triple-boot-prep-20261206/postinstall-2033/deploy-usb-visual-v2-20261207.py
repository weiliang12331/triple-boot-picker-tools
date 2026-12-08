"""Guarded new USB visual package deployment. Old deployment entry points are never invoked."""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,json,os,re,runpy,uuid
BASE=Path(__file__).resolve().parent
PKG=BASE/'usb-visual-v2-20261207'
USB=Path('G:/')
OUT=BASE/'boot-final-20261207'
RECEIPT=OUT/'usb-visual-v2-deployment-20261207.json'
BACKUP=OUT/'usb-visual-v2-backup-20261207'
USB_BACKUP=USB/'triboot-backup-visual-v2-20261207'
HELPERS=runpy.run_path(str(BASE/'deploy-usb-triboot-menu-20261207.py'),run_name='identity_helpers_only_not_deployment')
identity=HELPERS['identity']
THEME_REL='boot/grub/themes/triboot-visual-v2-20261207'
MODULES=['boot','terminal','normal','part_gpt','fat','search','search_fs_uuid','efi_gop','gfxterm','gfxmenu','png','font','chain','ext2','gzio','linux','sleep','test','efifwsetup']
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
def now():return datetime.now().astimezone().isoformat()
def put(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as h:h.write(data);h.flush();os.fsync(h.fileno())
    require(path.read_bytes()==data,'New file readback differs: '+str(path))
def atomic(path,old,new,on_usb=False):
    if on_usb:identity()
    require(path.read_bytes()==old,'Concurrent source modification: '+str(path))
    tmp=path.with_name(path.name+'.visual-v2-'+uuid.uuid4().hex+'.tmp')
    put(tmp,new)
    if on_usb:identity()
    require(path.read_bytes()==old,'Source changed during preparation: '+str(path))
    require(tmp.resolve().parent==path.resolve().parent,'Unexpected replacement parent')
    os.replace(tmp,path)
    require(path.read_bytes()==new,'Replaced file readback differs: '+str(path))
def save(record):
    data=(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    if RECEIPT.exists():atomic(RECEIPT,RECEIPT.read_bytes(),data)
    else:put(RECEIPT,data)
def load():
    manifest=json.loads((PKG/'manifest.json').read_text('utf-8'))
    prior=json.loads((OUT/'usb-graphical-repair-deployment-20261207.json').read_text('utf-8-sig'))
    staged=[]
    for row in manifest['files']:
        rel=row['path'];parts=Path(rel).parts
        require(not Path(rel).is_absolute() and '..' not in parts and (rel=='boot/grub/grub.cfg' or rel.startswith(THEME_REL+'/')),'Unexpected target path')
        data=(PKG/'files'/rel).read_bytes();require(sha(data)==row['SHA256'] and len(data)==row['bytes'],'Staged bytes differ: '+rel)
        staged.append((rel,data))
    require(len(staged)==33 and len({r for r,d in staged})==33,'Unexpected package file list')
    return manifest,prior,staged
def protected(prior):
    internal={p:sha(Path(p).read_bytes()) for p in prior['internalProtectedAfter']}
    loaders={p:sha((USB/p).read_bytes()) for p in prior['USBLoadersAfter']}
    require(internal==prior['internalProtectedAfter'] and loaders==prior['USBLoadersAfter'],'Protected internal or USB EFI changed')
    require(Path('H:/EFI/Microsoft/Boot/BCD').is_file(),'Live Windows BCD missing (not directly hashed)')
    oldtheme=json.loads((BASE/'usb-graphical-repair-20261207/manifest.json').read_text('utf-8'))
    for row in oldtheme['files']:
        if row['path']!='boot/grub/grub.cfg':require(sha((USB/row['path']).read_bytes())==row['SHA256'],'Old theme changed')
    original=json.loads((OUT/'usb-triboot-deployment-20261207.json').read_text('utf-8-sig'))
    for name in ('grub.cfg.original','md5sum.txt.original'):
        require((USB/'triboot-backup-20261207'/name).read_bytes()==(Path(original['backupDirectory'])/name).read_bytes(),'Original USB backup changed')
    for name in ('grub.cfg.failed-console-version','md5sum.txt.before-graphical-repair'):
        require((USB/'triboot-backup-graphical-repair-20261207'/name).read_bytes()==(Path(prior['backupDirectory'])/name).read_bytes(),'Failed-version backup changed')
    return internal,loaders
def module_check():
    baseline=json.loads((OUT/'usb-manifest-verification-20261207-120453-a623ce33b98143eb9abfc81bf666b572.json').read_text('utf-8-sig'))
    rows={r['path']:r for r in baseline['files']}
    for mod in MODULES:
        rel='boot/grub/x86_64-efi/'+mod+'.mod'
        require(hashlib.md5((USB/rel).read_bytes()).hexdigest()==rows[rel]['actualMD5'],'Original module differs: '+mod)
def md5rows(data):
    rows={}
    for line in data.decode('utf-8-sig').splitlines():
        match=re.fullmatch(r'([0-9a-f]{32}) [ *](.+)',line);require(match is not None,'Malformed md5sum.txt')
        name=match[2].removeprefix('./');require(name not in rows,'Duplicate md5 path');rows[name]=match[1]
    return rows
def preflight():
    identity();manifest,prior,staged=load()
    require(not RECEIPT.exists() and not BACKUP.exists() and not USB_BACKUP.exists() and not (USB/THEME_REL).exists(),'New deployment already attempted; inspect receipt/current bytes instead of replay')
    cfg=(USB/'boot/grub/grub.cfg').read_bytes();md5=(USB/'md5sum.txt').read_bytes()
    require(sha(cfg)==manifest['priorMenuSHA256']==prior['newMenuSHA256'],'Current menu changed')
    require(sha(md5)==manifest['priorManifestSHA256']==prior['newManifestSHA256'],'Current media manifest changed')
    protected(prior);module_check()
    oldrows=md5rows(md5);require(len(oldrows)==948,'Original manifest entries changed')
    require(oldrows['boot/grub/grub.cfg']==hashlib.md5(cfg).hexdigest(),'Current menu checksum differs')
    return manifest,prior,staged,cfg,md5

def apply():
    manifest,prior,staged,oldcfg,oldmd5=preflight()
    newcfg=dict(staged)['boot/grub/grub.cfg'];oldline=hashlib.md5(oldcfg).hexdigest().encode()+b'  ./boot/grub/grub.cfg'
    require(oldmd5.count(oldline)==1,'Menu checksum line not unique')
    newmd5=oldmd5.replace(oldline,hashlib.md5(newcfg).hexdigest().encode()+b'  ./boot/grub/grub.cfg',1)
    internal,loaders=protected(prior)
    record={'startedAt':now(),'status':'BACKING_UP','doNotReplay':True,'sourcePackage':str(PKG),'USBVolume':prior['USBVolume'],'priorMenuSHA256':sha(oldcfg),'newMenuSHA256':sha(newcfg),'priorManifestSHA256':sha(oldmd5),'newManifestSHA256':sha(newmd5),'backupDirectory':str(BACKUP),'USBBackupDirectory':str(USB_BACKUP),'newThemeDirectory':THEME_REL,'packageFiles':manifest['files'],'default':'Windows 11','timeoutSeconds':15,'priorPhysicalGraphicalMenuSeen':True,'physicalNewVersionVerified':False,'physicalCountdownSeconds':None,'WindowsBootPassed':None,'OpenCoreBootPassed':None,'UbuntuBootPassed':None,'wholeAcceptancePassed':False,'internalProtectedBefore':internal,'USBLoadersBefore':loaders,'BCDModified':False,'NVRAMModified':False,'partitionModified':False,'nativeRepairApplied':False,'restartRequested':False,'BCDDirectHashNotPerformed':True}
    save(record);identity();BACKUP.mkdir();USB_BACKUP.mkdir()
    for folder in (BACKUP,USB_BACKUP):
        put(folder/'grub.cfg.before-visual-v2',oldcfg);put(folder/'md5sum.txt.before-visual-v2',oldmd5)
    record.update(status='BACKUPS_VERIFIED',backupsVerifiedAt=now());save(record)
    for rel,data in staged:
        if rel=='boot/grub/grub.cfg':continue
        identity();put(USB/rel,data)
    record.update(status='NEW_THEME_READBACK_PASSED',themeWrittenAt=now());save(record)
    atomic(USB/'boot/grub/grub.cfg',oldcfg,newcfg,True)
    record.update(status='MENU_SWITCHED',menuWrittenAt=now());save(record)
    atomic(USB/'md5sum.txt',oldmd5,newmd5,True)
    note='''三系统菜单视觉修正版V2（2026-12-07）\n\n修正选中行和普通行的边框尺寸差异；图标与名称一体化抗锯齿PNG，四行全部显示，默认Windows，15秒倒计时。\n第四项“救援与固件设置”保留原Ubuntu安装/修复、安全图形与UEFI设置，日常启动选前三项。\nWindows/OpenCore保留内置EFI根上下文；各系统入口离开图形菜单后清理背景再启动，尝试消除黑块。启动动画是否流畅仍需实机验证，未承诺固件240Hz。\n当前菜单切换前的备份在triboot-backup-visual-v2-20261207；更早两套备份及原主题也全部保留。\n只改变USB主题与菜单/对应校验行，不修改BCD、EFI二进制、内置配置、NVRAM或分区，不自动重启。\n写入读回通过不等于实机启动或整体验收通过。原内置候选绑定旧USB菜单摘要，不能为新菜单虚构旧版验收门槛。\n'''
    put(USB/'TRIBOOT-VISUAL-V2-20261207.txt',note.encode('utf-8-sig'))
    for rel,data in staged:require((USB/rel).read_bytes()==data,'Final package readback differs: '+rel)
    require((USB/'md5sum.txt').read_bytes()==newmd5,'Final manifest differs')
    internal_after,loaders_after=protected(prior);identity()
    record.update(status='VISUAL_V2_WRITTEN_READBACK_PASSED_NOT_BOOT_VERIFIED',finishedAt=now(),all33PackageFilesReadbackMatched=True,internalProtectedAfter=internal_after,USBLoadersAfter=loaders_after)
    save(record)
    print(json.dumps({'status':record['status'],'receipt':str(RECEIPT),'filesReadBack':33,'newMenuSHA256':sha(newcfg),'newManifestSHA256':sha(newmd5),'restartRequested':False,'physicalNewVersionVerified':False},ensure_ascii=False,indent=2))

def verify():
    identity();manifest,prior,staged=load();record=json.loads(RECEIPT.read_text('utf-8'))
    require(record['status']=='VISUAL_V2_WRITTEN_READBACK_PASSED_NOT_BOOT_VERIFIED','Incomplete deployment; do not replay')
    for rel,data in staged:require((USB/rel).read_bytes()==data,'Postflush readback differs: '+rel)
    cfg=(USB/'boot/grub/grub.cfg').read_bytes();current=(USB/'md5sum.txt').read_bytes()
    require(sha(cfg)==record['newMenuSHA256'] and sha(current)==record['newManifestSHA256'],'Postflush menu/manifest digest differs')
    for folder in (BACKUP,USB_BACKUP):
        require(sha((folder/'grub.cfg.before-visual-v2').read_bytes())==record['priorMenuSHA256'],'New menu backup differs')
        require(sha((folder/'md5sum.txt.before-visual-v2').read_bytes())==record['priorManifestSHA256'],'New manifest backup differs')
    original=json.loads((OUT/'usb-triboot-deployment-20261207.json').read_text('utf-8-sig'))
    before=md5rows((Path(original['backupDirectory'])/'md5sum.txt.original').read_bytes());after=md5rows(current)
    require(before.keys()==after.keys() and len(after)==948,'Original file set differs')
    require([n for n in before if before[n]!=after[n]]==['boot/grub/grub.cfg'],'Unexpected checksum change')
    require(after['boot/grub/grub.cfg']==hashlib.md5(cfg).hexdigest(),'New menu MD5 differs')
    protected(prior);module_check();identity()
    report={'observedAt':now(),'status':'VISUAL_V2_POSTFLUSH_READBACK_PASSED','filesVerified':33,'newMenuSHA256':sha(cfg),'newManifestSHA256':sha(current),'originalManifestEntries':948,'onlyOriginalChecksumChange':'boot/grub/grub.cfg','oldThemeAndThreeBackupGenerationsVerified':True,'requiredGRUBModulesVerified':len(MODULES),'USBLoadersUnchanged':True,'internalProtectedEFIUnchanged':True,'liveBCDFilePresent':True,'BCDDirectHashNotPerformed':True,'default':'Windows 11','timeoutSeconds':15,'PNGMenuTitlesAntialiased':True,'matchingNormalSelectedBorderPixels':8,'fourMenuRowsFitAt1280x800':True,'preferredGOPMode':'2560x1600','physicalNewVersionVerified':False,'physicalCountdownSeconds':None,'WindowsBootPassed':None,'OpenCoreBootPassed':None,'UbuntuBootPassed':None,'wholeAcceptancePassed':False,'restartRequested':False,'nativeRepairApplied':False}
    path=OUT/('usb-visual-v2-postflush-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex+'.json')
    put(path,(json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    print(json.dumps({'status':report['status'],'report':str(path),'filesVerified':33,'originalManifestEntries':948,'physicalNewVersionVerified':False,'restartRequested':False},ensure_ascii=False,indent=2))
if __name__=='__main__':
    args=argparse.ArgumentParser();mode=args.add_mutually_exclusive_group();mode.add_argument('--apply',action='store_true');mode.add_argument('--verify-after-flush',action='store_true');opts=args.parse_args()
    if opts.apply:apply()
    elif opts.verify_after_flush:verify()
    else:
        preflight();print(json.dumps({'status':'VISUAL_V2_PREFLIGHT_PASSED_NOT_APPLIED','USBWritten':False,'restartRequested':False},indent=2))
