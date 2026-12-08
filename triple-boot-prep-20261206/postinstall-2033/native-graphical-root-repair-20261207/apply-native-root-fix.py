"""Guarded native Ubuntu GRUB source repair. Never changes firmware order or EFI."""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,json,os,re,shutil,stat,subprocess,sys,tempfile
try:import fcntl
except ModuleNotFoundError:fcntl=None
BASE=Path(__file__).resolve().parent
ROOT_UUID='bd9d6bb5-d821-4b1b-bd57-11da8e6ea6b6'
ROOT_PART='d3029082-0e07-4125-ad27-d8df9e35579a'
ESP_UUID='48D3-39D7'
ESP_PART='41da0cd0-3d14-4b4a-b951-ad0241214134'
USB_MENU_SHA='e7671a50d1939b44ddad226d24d0dcfd3a150c88e524771c4cb62b4b0a65ee82'

def now():return datetime.now().astimezone().isoformat()
def sha(data):return hashlib.sha256(data).hexdigest()
def require(ok,message):
    if not ok:raise RuntimeError(message)
def name(path):return path.strip('/').replace('/','__')
def run(args,timeout=90):
    result=subprocess.run(args,text=True,capture_output=True,timeout=timeout)
    require(result.returncode==0,f'{args[0]} failed ({result.returncode}): {result.stderr.strip()}')
    return result.stdout

def validate_package():
    cfg=json.loads((BASE/'repair-config.json').read_text('utf-8-sig'))
    require(cfg['status']=='PREPARED_NOT_APPLIED' and cfg['rootFSUUID']==ROOT_UUID and cfg['rootPARTUUID']==ROOT_PART and cfg['espFSUUID']==ESP_UUID and cfg['espPARTUUID']==ESP_PART,'Package target differs')
    for record in cfg['files']:
        require(sha((BASE/'before'/name(record['path'])).read_bytes())==record['beforeSHA256'],'Package original snapshot mismatch')
        if 'afterSHA256' in record:require(sha((BASE/'after'/name(record['path'])).read_bytes())==record['afterSHA256'],'Package candidate mismatch')
    return cfg

def validate_mount(target,expected_uuid,expected_part):
    info=json.loads(run(['findmnt','--json','--mountpoint',target,'-o','TARGET,UUID,PARTUUID']))['filesystems']
    require(len(info)==1 and info[0]['target']==target and info[0]['uuid'].casefold()==expected_uuid.casefold() and info[0]['partuuid'].casefold()==expected_part.casefold(),'Mounted target identity differs: '+target)

def native_state(cfg):
    require(sys.platform.startswith('linux') and os.geteuid()==0,'Use sudo in the existing native Ubuntu; this tool cannot apply from Windows or a live installer')
    validate_mount('/',ROOT_UUID,ROOT_PART);validate_mount('/boot/efi',ESP_UUID,ESP_PART)
    for command in ('grub-mkconfig','grub-script-check','findmnt'):require(shutil.which(command) is not None,'Native command missing: '+command)
    for record in cfg['files']:
        path=Path(record['path'])
        require(path.is_file() and not path.is_symlink() and path.stat().st_uid==0,'Native file type or owner differs: '+str(path))
        require(sha(path.read_bytes())==record['beforeSHA256'],'Native source changed since preparation: '+str(path))
    for line in (BASE/'native-theme.sha256').read_text('utf-8-sig').splitlines():
        digest,relative=line.split('  ',1)
        require(sha((Path('/boot/grub/themes/triboot')/relative).read_bytes())==digest,'Installed graphical theme differs: '+relative)
    protected={path:sha(Path(path).read_bytes()) for path in cfg['protectedEFI']}
    require(protected==cfg['protectedEFI'],'Protected Windows/OpenCore EFI differs')
    return protected

def atomic_file(destination,data,expected_old):
    destination=Path(destination)
    require(sha(destination.read_bytes())==expected_old,'File changed before replacement: '+str(destination))
    metadata=destination.stat();fd,temp=tempfile.mkstemp(prefix='.triboot-root-',dir=destination.parent)
    try:
        with os.fdopen(fd,'wb') as handle:handle.write(data);handle.flush();os.fsync(handle.fileno())
        os.chmod(temp,stat.S_IMODE(metadata.st_mode));os.chown(temp,metadata.st_uid,metadata.st_gid)
        require(sha(destination.read_bytes())==expected_old,'File changed while staging: '+str(destination))
        os.replace(temp,destination)
        dirfd=os.open(destination.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(dirfd)
        finally:os.close(dirfd)
        require(destination.read_bytes()==data,'Native file readback differs')
    finally:
        # temp is the exact mkstemp path under the verified destination parent.
        if os.path.exists(temp):
            temporary=Path(temp)
            require(temporary.resolve().parent==destination.parent.resolve() and temporary.name.startswith('.triboot-root-'),'Unexpected native temporary cleanup target')
            temporary.unlink()

def publish_commit_marker(marker,data):
    fd,temp=tempfile.mkstemp(prefix='.triboot-marker-',dir=marker.parent)
    try:
        with os.fdopen(fd,'wb') as handle:handle.write(data);handle.flush();os.fsync(handle.fileno())
        os.chmod(temp,0o600)
        os.link(temp,marker)  # Atomic publication without replacing any existing marker.
        directory=os.open(marker.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(directory)
        finally:os.close(directory)
    finally:
        temporary=Path(temp)
        if temporary.exists():
            require(temporary.resolve().parent==marker.parent.resolve() and temporary.name.startswith('.triboot-marker-'),'Unexpected marker temporary cleanup target')
            temporary.unlink()

def require_usb_acceptance():
    path=BASE/'USB-PHYSICAL-ACCEPTANCE.json'
    require(path.is_file(),'Actual USB graphical/countdown/Windows/OpenCore acceptance is still required before native changes')
    gate=json.loads(path.read_text('utf-8-sig'))
    require(gate.get('acceptedUSBMenuSHA256')==USB_MENU_SHA and gate.get('physicalGraphicalMenuSeen') is True and gate.get('physicalCountdownSeconds')==15 and gate.get('WindowsBootPassed') is True and gate.get('OpenCoreBootPassed') is True,'USB physical acceptance does not match the deployed repair')

def apply(cfg):
    require(sys.platform.startswith('linux') and os.geteuid()==0 and fcntl is not None,'Apply only with sudo inside the existing native Ubuntu')
    validate_mount('/',ROOT_UUID,ROOT_PART);validate_mount('/boot/efi',ESP_UUID,ESP_PART)
    require_usb_acceptance()
    lockfd=os.open('/run/lock/dsh-triboot-native-root-repair.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:fcntl.flock(lockfd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except Exception:os.close(lockfd);raise
    backup=None;changed=[]
    try:
        protected=native_state(cfg)
        marker=Path('/var/lib/dsh-triboot-native-root-repair-20261207.json')
        require(not marker.exists(),'Native repair already applied; inspect its receipt instead of replaying')
        backup=Path(tempfile.mkdtemp(prefix='triboot-root-context-20261207-',dir='/var/backups'))
        for record in cfg['files']:
            path=Path(record['path']);target=backup/name(str(path));shutil.copy2(path,target)
            require(sha(target.read_bytes())==record['beforeSHA256'],'Native backup differs')
        record={'startedAt':now(),'status':'BACKED_UP','backupDirectory':str(backup),'nativeApplied':False,'firmwareOrderChanged':False,'EFIBinariesChanged':False,'restartRequested':False,'physicalNativeBootVerified':False,'wholeAcceptancePassed':False}
        def save():
            with (backup/'receipt.json').open('w',encoding='utf-8') as handle:json.dump(record,handle,ensure_ascii=False,indent=2);handle.write('\n');handle.flush();os.fsync(handle.fileno())
        save()
        try:
            for file in cfg['files']:
                if 'afterSHA256' not in file:continue
                data=(BASE/'after'/name(file['path'])).read_bytes()
                changed.append((file['path'],sha(data),file['beforeSHA256']));atomic_file(file['path'],data,file['beforeSHA256'])
            record['status']='PERSISTENT_SOURCES_WRITTEN';save()
            generated=backup/'grub.cfg.generated'
            output=run(['grub-mkconfig','-o',str(generated)],timeout=120)
            (backup/'grub-mkconfig.stdout.txt').write_text(output,encoding='utf-8')
            run(['grub-script-check',str(generated)])
            data=generated.read_bytes();text=data.decode('utf-8')
            for ident,path in (('triboot-windows','/EFI/Microsoft/Boot/bootmgfw.efi'),('triboot-macos','/EFI/OC/OpenCore.efi')):
                stanza=re.search(r'^menuentry[^\n]*--id '+ident+r' \{\n(.*?)^\}',text,re.M|re.S)
                require(stanza is not None and '--set=root '+ESP_UUID in stanza[1] and 'chainloader '+path in stanza[1] and '($esp)' not in stanza[1],'Generated EFI root-context stanza differs: '+ident)
            for setting in ('set default="triboot-windows"','set timeout_style=menu','set timeout=15','terminal_output gfxterm','/boot/grub/themes/triboot/theme.txt'):
                require(setting in text,'Generated graphical/timeout/default setting differs: '+setting)
            require(not re.search(r'^\s*set timeout=(8|30)\s*$',text,re.M),'Generated normal or failure timeout is still obsolete')
            require(ROOT_UUID in text and '/boot/vmlinuz-' in text and '/boot/initrd.img-' in text,'Generated existing Ubuntu entry is missing')
            original=next(file for file in cfg['files'] if file['path']=='/boot/grub/grub.cfg')
            validate_mount('/',ROOT_UUID,ROOT_PART)
            changed.append((original['path'],sha(data),original['beforeSHA256']));atomic_file(original['path'],data,original['beforeSHA256'])
            after={path:sha(Path(path).read_bytes()) for path in protected}
            require(after==protected,'Protected EFI changed during native source repair')
            record.update(status='NATIVE_SOURCE_AND_GENERATED_READBACK_PASSED_NOT_BOOT_VERIFIED',finishedAt=now(),nativeApplied=True,generatedSHA256=sha(data),protectedEFIUnchanged=True,default='Windows 11',timeoutSeconds=15,recordfailTimeoutSeconds=15)
            save()
        except BaseException as error:
            record.update(status='FAILED_ATTEMPTING_OWN_FILE_ROLLBACK',error=type(error).__name__+': '+str(error))
            try:save()
            except Exception as receipt_error:record.setdefault('recoveryReceiptErrors',[]).append(str(receipt_error))
            rollback=[]
            for path,current_sha,original_sha in reversed(changed):
                try:
                    if sha(Path(path).read_bytes())==original_sha:
                        rollback.append({'path':path,'restored':True,'alreadyOriginal':True});continue
                    old=(backup/name(path)).read_bytes();atomic_file(path,old,current_sha)
                    require(sha(Path(path).read_bytes())==original_sha,'Rollback digest differs')
                    rollback.append({'path':path,'restored':True})
                except Exception as rollback_error:rollback.append({'path':path,'restored':False,'error':str(rollback_error)})
            record.update(status='FAILED_WITH_ROLLBACK_REPORT',rollback=rollback,finishedAt=now())
            try:save()
            except Exception as receipt_error:record.setdefault('recoveryReceiptErrors',[]).append(str(receipt_error))
            if record.get('recoveryReceiptErrors'):print(json.dumps(record,ensure_ascii=False,indent=2),file=sys.stderr)
            raise
        # Source files and their durable backup receipt are committed above.
        # Optional marker/output failures must not roll back an already committed repair.
        try:
            marker_data=(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
            publish_commit_marker(marker,marker_data)
            record['commitMarkerWritten']=True
        except OSError as marker_error:
            record['commitMarkerWritten']=False;record['commitMarkerError']=str(marker_error)
        # Keep the fsynced success receipt intact; optional marker status is output only.
        try:print(json.dumps(record,ensure_ascii=False,indent=2))
        except BrokenPipeError:pass
    finally:
        fcntl.flock(lockfd,fcntl.LOCK_UN);os.close(lockfd)

def main():
    parser=argparse.ArgumentParser();group=parser.add_mutually_exclusive_group()
    group.add_argument('--check-package',action='store_true');group.add_argument('--apply',action='store_true')
    args=parser.parse_args();cfg=validate_package()
    if args.check_package:
        print(json.dumps({'status':'PACKAGE_HASHES_VERIFIED_NOT_APPLIED','nativeApplied':False,'firmwareOrderChanged':False},indent=2));return
    if args.apply:apply(cfg)
    else:
        native_state(cfg)
        print(json.dumps({'status':'NATIVE_PRECHECK_PASSED_NOT_APPLIED','USBPhysicalAcceptancePresent':(BASE/'USB-PHYSICAL-ACCEPTANCE.json').is_file(),'nativeApplied':False,'firmwareOrderChanged':False},indent=2))
if __name__=='__main__':main()
