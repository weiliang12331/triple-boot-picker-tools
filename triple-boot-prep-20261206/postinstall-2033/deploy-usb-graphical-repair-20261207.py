"""Deploy the graphical/root-context repair once, only on the identified USB."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,runpy,sys
BASE=Path(__file__).resolve().parent
PKG=BASE/'usb-graphical-repair-20261207'
USB=Path('G:/')
OUT=BASE/'boot-final-20261207'
RECEIPT=OUT/'usb-graphical-repair-deployment-20261207.json'
BACKUP=OUT/'usb-graphical-repair-backup-20261207'
USB_BACKUP=USB/'triboot-backup-graphical-repair-20261207'
# Load pure guard helpers; the previous deployment main is not invoked.
helpers=runpy.run_path(str(BASE/'deploy-usb-triboot-menu-20261207.py'),run_name='usb_guard_helpers_only')
identity=helpers['identity'];sha=helpers['sha'];write_new=helpers['write_bytes_new'];replace_guarded=helpers['replace_guarded']
def require(condition,message):
    if not condition:raise RuntimeError(message)
def now():return datetime.now().astimezone().isoformat()
def save(record):
    with RECEIPT.open('w',encoding='utf-8') as handle:
        json.dump(record,handle,ensure_ascii=False,indent=2);handle.write('\n');handle.flush();os.fsync(handle.fileno())
def main():
    require(not RECEIPT.exists() and not BACKUP.exists(),'Repair already attempted; inspect its receipt instead of replaying')
    identity()
    require(not USB_BACKUP.exists() and not (USB/'TRIBOOT-GRAPHICAL-REPAIR-20261207.txt').exists(),'USB repair artifacts already exist; inspect before retry')
    manifest=json.loads((PKG/'manifest.json').read_text('utf-8-sig'))
    require(manifest['status']=='STAGED_NOT_DEPLOYED' and manifest['originalThemeAssetsVerified']==17,'Unexpected staged graphical repair')
    previous=json.loads((OUT/'usb-triboot-deployment-20261207.json').read_text('utf-8-sig'))
    cfgpath=USB/'boot/grub/grub.cfg';md5path=USB/'md5sum.txt'
    oldcfg=cfgpath.read_bytes();oldmd5=md5path.read_bytes()
    require(sha(oldcfg)==previous['deployedMenuSHA256']==manifest['supersedesFailedUSBMenuSHA256'],'USB menu changed since the failed version; no automatic overwrite')
    require(sha(oldmd5)==previous['deployedManifestSHA256'],'USB checksum manifest changed; inspect before overwrite')
    staged=[]
    for file in manifest['files']:
        relative=file['path'];data=(PKG/'files'/relative).read_bytes()
        require(sha(data)==file['SHA256'] and len(data)==file['bytes'],'Staged repair asset mismatch: '+relative)
        if relative!='boot/grub/grub.cfg':
            destination=USB/relative
            require(not destination.exists(),'Unexpected existing theme destination: '+relative)
        staged.append((relative,data))
    require(len(staged)==18,'Unexpected repair asset count')
    baseline=json.loads((OUT/'usb-manifest-verification-20261207-120453-a623ce33b98143eb9abfc81bf666b572.json').read_text('utf-8-sig'))
    baseline_files={file['path']:file for file in baseline['files']}
    for name in manifest['requiredUSBModules']:
        relative='boot/grub/x86_64-efi/'+name+'.mod';data=(USB/relative).read_bytes()
        require(hashlib.md5(data).hexdigest()==baseline_files[relative]['actualMD5'],'Required original GRUB module differs: '+name)
    protected_before={path:sha(Path(path).read_bytes()) for path in previous['internalProtectedAfter']}
    require(protected_before==previous['internalProtectedAfter'],'Protected internal EFI changed')
    loaders_before={relative:sha((USB/relative).read_bytes()) for relative in previous['USBLoaderHashesAfter']}
    require(loaders_before==previous['USBLoaderHashesAfter'],'USB EFI loader changed')
    require(Path('H:/EFI/Microsoft/Boot/BCD').is_file(),'Internal BCD is missing; investigate without rewriting it')
    bcd_before=Path('H:/EFI/Microsoft/Boot/BCD').is_file()
    newcfg=dict(staged)['boot/grub/grub.cfg']
    oldline=hashlib.md5(oldcfg).hexdigest().encode('ascii')+b'  ./boot/grub/grub.cfg'
    require(oldmd5.count(oldline)==1,'Previous menu checksum is not unique')
    newmd5=oldmd5.replace(oldline,hashlib.md5(newcfg).hexdigest().encode('ascii')+b'  ./boot/grub/grub.cfg',1)
    identity();BACKUP.mkdir();USB_BACKUP.mkdir()
    for directory in (BACKUP,USB_BACKUP):
        write_new(directory/'grub.cfg.failed-console-version',oldcfg)
        write_new(directory/'md5sum.txt.before-graphical-repair',oldmd5)
        require((directory/'grub.cfg.failed-console-version').read_bytes()==oldcfg and (directory/'md5sum.txt.before-graphical-repair').read_bytes()==oldmd5,'Repair backup readback mismatch')
    record={'preparedAt':now(),'status':'BACKED_UP','doNotReplay':True,'USBVolume':previous['USBVolume'],
            'priorDeploymentFileReadbackWasNotBootAcceptance':True,'priorPhysicalWindowsAndMacOSBootFailed':True,
            'backupDirectory':str(BACKUP),'USBBackupDirectory':str(USB_BACKUP),
            'priorMenuSHA256':sha(oldcfg),'newMenuSHA256':sha(newcfg),'newManifestSHA256':sha(newmd5),
            'originalThemeAssets':17,'default':'Windows 11','timeoutSeconds':15,'terminal':'gfxterm',
            'chainloaderRootFSUUID':'48D3-39D7','internalProtectedBefore':protected_before,'USBLoadersBefore':loaders_before,
            'BCDFilePresentBefore':bcd_before,'BCDModified':False,'NVRAMModified':False,'partitionModified':False,'restartRequested':False,
            'physicalGraphicalMenuSeen':False,'physicalWindowsBootPassed':False,'physicalMacOSBootPassed':False,'wholeAcceptancePassed':False}
    save(record)
    for relative,data in staged:
        if relative=='boot/grub/grub.cfg':continue
        identity();target=USB/relative;target.parent.mkdir(parents=True,exist_ok=True)
        write_new(target,data);require(target.read_bytes()==data,'Theme asset readback mismatch: '+relative)
    record.update(status='THEME_WRITTEN',themeWrittenAt=now());save(record)
    replace_guarded(cfgpath,oldcfg,newcfg)
    record.update(status='GRAPHICAL_MENU_WRITTEN',menuWrittenAt=now());save(record)
    replace_guarded(md5path,oldmd5,newmd5)
    note='''三系统图形引导修正版（2026-12-07）\n\n本版恢复之前的mac风格蓝紫渐变、圆角面板、系统图标和中文倒计时主题。\n默认Windows，15秒可见倒计时。Windows与macOS入口先切到内置EFI卷48D3-39D7，再链式启动，修正上个版本EFI卷上下文错误。\n主菜单为Windows 11、macOS、Ubuntu；原安装、安全图形及UEFI设置保留在Rescue and UEFI tools子菜单。\n本版仍使用这台电脑已有的三套系统，不安装、不格式化，不重建BCD或替换原EFI程序。\n原介质菜单备份保留在triboot-backup-20261207；失败文字菜单另存triboot-backup-graphical-repair-20261207。\n文件写入和读回不代表实机启动已通过，需从UEFI SanDisk启动观察图形、倒计时和各系统。\n'''
    write_new(USB/'TRIBOOT-GRAPHICAL-REPAIR-20261207.txt',note.encode('utf-8-sig'))
    identity()
    for relative,data in staged:require((USB/relative).read_bytes()==data,'Final graphical repair readback mismatch: '+relative)
    require(md5path.read_bytes()==newmd5,'Final manifest readback mismatch')
    protected_after={path:sha(Path(path).read_bytes()) for path in protected_before}
    loaders_after={relative:sha((USB/relative).read_bytes()) for relative in loaders_before}
    bcd_after=Path('H:/EFI/Microsoft/Boot/BCD').is_file()
    require(protected_after==protected_before and loaders_after==loaders_before and bcd_after==bcd_before,'Protected EFI or BCD changed during repair')
    record.update(status='GRAPHICAL_REPAIR_WRITTEN_READBACK_PASSED_NOT_BOOT_VERIFIED',finishedAt=now(),
                  all18RepairFilesReadbackMatched=True,manifestReadbackMatched=True,internalProtectedAfter=protected_after,
                  USBLoadersAfter=loaders_after,BCDFilePresentAfter=bcd_after,originalBootBinariesUnchanged=True)
    save(record)
    print(json.dumps({'receipt':str(RECEIPT),'status':record['status'],'themeAssets':17,'filesReadbackVerified':18,'default':'Windows 11','timeoutSeconds':15,'EFIChainloaderContext':'internal ESP root=48D3-39D7','internalEFIUnchanged':True,'liveBCDFilePresent':True,'BCDDirectHashNotPerformed':True,'physicalBootVerified':False},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
