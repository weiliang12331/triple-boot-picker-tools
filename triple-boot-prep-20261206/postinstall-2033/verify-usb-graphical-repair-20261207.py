"""Verify the graphical repair after a real USB volume-cache flush."""
from pathlib import Path
from datetime import datetime
import hashlib,json,re,runpy,uuid
BASE=Path(__file__).resolve().parent
OUT=BASE/'boot-final-20261207'
PKG=BASE/'usb-graphical-repair-20261207'
USB=Path('G:/')
helpers=runpy.run_path(str(BASE/'deploy-usb-triboot-menu-20261207.py'),run_name='usb_guard_helpers_only')
def sha(data):return hashlib.sha256(data).hexdigest()
def require(ok,message):
    if not ok:raise RuntimeError(message)
def md5rows(data):
    rows={}
    for line in data.decode('utf-8-sig').splitlines():
        match=re.fullmatch(r'([0-9a-f]{32}) [ *](.+)',line)
        require(match is not None,'Malformed USB checksum manifest')
        name=match[2].removeprefix('./');require(name not in rows,'Duplicate USB manifest path');rows[name]=match[1]
    return rows
def main():
    helpers['identity']()
    deployed=json.loads((OUT/'usb-graphical-repair-deployment-20261207.json').read_text('utf-8-sig'))
    require(deployed['status']=='GRAPHICAL_REPAIR_WRITTEN_READBACK_PASSED_NOT_BOOT_VERIFIED','Graphical deployment is incomplete; inspect before any retry')
    manifest=json.loads((PKG/'manifest.json').read_text('utf-8-sig'))
    checked=[]
    for file in manifest['files']:
        data=(USB/file['path']).read_bytes()
        require(len(data)==file['bytes'] and sha(data)==file['SHA256'],'Postflush graphical file mismatch: '+file['path'])
        require(data==(PKG/'files'/file['path']).read_bytes(),'USB differs from staged graphical asset')
        checked.append(file['path'])
    cfg=(USB/'boot/grub/grub.cfg').read_bytes();text=cfg.decode('utf-8-sig')
    require(sha(cfg)==deployed['newMenuSHA256'],'Deployed graphical menu SHA differs')
    for line in ('set default=triboot-usb-windows','set timeout_style=menu','set timeout=15','terminal_output gfxterm'):
        require(text.splitlines().count(line)==1,'Required graphical setting differs: '+line)
    require('terminal_output console' not in text,'Unexpected console override')
    for entry,path in (('windows','/EFI/Microsoft/Boot/bootmgfw.efi'),('macos','/EFI/OC/OpenCore.efi')):
        body=re.search(r'^menuentry [^\n]*--id triboot-usb-'+entry+r' \{\n(.*?)^\}',text,re.M|re.S)
        require(body is not None and 'search --no-floppy --fs-uuid --set=root 48D3-39D7' in body[1] and 'chainloader '+path in body[1],'Wrong EFI root context in '+entry)
    theme=(USB/'boot/grub/themes/triboot/theme.txt').read_text('utf-8-sig')
    require('id = "__timeout__"' in theme and '%d 秒后自动启动 Windows' in theme,'Graphical countdown hook is missing')
    original=json.loads((OUT/'usb-triboot-deployment-20261207.json').read_text('utf-8-sig'))
    sourcebackup=Path(original['backupDirectory'])
    originalmd5=(sourcebackup/'md5sum.txt.original').read_bytes()
    currentmd5=(USB/'md5sum.txt').read_bytes()
    require(sha(currentmd5)==deployed['newManifestSHA256'],'Graphical manifest hash differs')
    before=md5rows(originalmd5);after=md5rows(currentmd5)
    require(before.keys()==after.keys() and len(after)==948,'Original media file set changed')
    require([name for name in before if before[name]!=after[name]]==['boot/grub/grub.cfg'],'Unexpected original checksum changes')
    require(after['boot/grub/grub.cfg']==hashlib.md5(cfg).hexdigest(),'Graphical menu MD5 entry differs')
    for directory in (Path(deployed['backupDirectory']),Path(deployed['USBBackupDirectory'])):
        require(sha((directory/'grub.cfg.failed-console-version').read_bytes())==deployed['priorMenuSHA256'],'Failed-version menu backup differs')
        require((directory/'md5sum.txt.before-graphical-repair').read_bytes()==(sourcebackup/'md5sum.txt.deployed').read_bytes(),'Failed-version manifest backup differs')
    require((USB/'triboot-backup-20261207/grub.cfg.original').read_bytes()==(sourcebackup/'grub.cfg.original').read_bytes(),'Original media menu backup changed')
    require((USB/'triboot-backup-20261207/md5sum.txt.original').read_bytes()==originalmd5,'Original media manifest backup changed')
    for relative,digest in deployed['USBLoadersAfter'].items():require(sha((USB/relative).read_bytes())==digest,'USB EFI loader differs')
    for path,digest in deployed['internalProtectedAfter'].items():require(sha(Path(path).read_bytes())==digest,'Protected internal EFI differs')
    helpers['identity']()
    report={'observedAt':datetime.now().astimezone().isoformat(),'status':'GRAPHICAL_REPAIR_POSTFLUSH_READBACK_PASSED',
            'checkedGraphicalRepairFiles':checked,'originalManifestEntries':948,'onlyOriginalManifestChange':'boot/grub/grub.cfg',
            'allOriginalAndFailedVersionBackupsVerified':True,'USBLoadersUnchanged':True,'internalProtectedEFIUnchanged':True,
            'liveBCDFilePresent':Path('H:/EFI/Microsoft/Boot/BCD').is_file(),'BCDDirectHashNotPerformed':True,
            'default':'Windows 11','timeoutSeconds':15,'graphicalOutput':'gfxterm','EFIChainloaderRootContext':'48D3-39D7',
            'graphicalCountdownConfigurationVerified':True,'physicalGraphicalMenuSeen':False,'physicalWindowsBootPassed':False,
            'physicalMacOSBootPassed':False,'wholeThreeSystemAcceptancePassed':False,'rebootRequested':False}
    path=OUT/('usb-graphical-postflush-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex+'.json')
    with path.open('x',encoding='utf-8') as handle:json.dump(report,handle,ensure_ascii=False,indent=2);handle.write('\n')
    print(json.dumps({'report':str(path),'status':report['status'],'graphicalFilesVerified':len(checked),'themeAssets':17,'default':'Windows 11','timeoutSeconds':15,'physicalBootVerified':False},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
