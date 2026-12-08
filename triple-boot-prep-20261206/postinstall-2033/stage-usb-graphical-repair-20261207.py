"""Stage the original graphical theme and root-context chainloading fix."""
from pathlib import Path
from datetime import datetime
import hashlib,json,re,shutil
BASE=Path(__file__).resolve().parent
PACKAGE=BASE/'usb-graphical-repair-20261207'
THEME=BASE/'maintenance-stage/payload/boot-theme'
THEME_MANIFEST=BASE/'maintenance-stage/payload/boot-theme.sha256'
CFG=BASE/'usb-triboot-graphical-repair-20261207.cfg'
def sha(data):return hashlib.sha256(data).hexdigest()
def require(ok,message):
    if not ok:raise RuntimeError(message)
def main():
    require(not PACKAGE.exists(),'Repair package already exists; inspect it instead of restaging')
    cfg=CFG.read_bytes();text=cfg.decode('utf-8-sig')
    for setting in ('set default=triboot-usb-windows','set timeout_style=menu','set timeout=15','terminal_output gfxterm','set prefix=($usb)/boot/grub','set theme=($usb)/boot/grub/themes/triboot/theme.txt'):
        require(text.splitlines().count(setting)==1,'Missing or duplicate graphical menu setting: '+setting)
    require('terminal_output console' not in text,'Console override would hide the graphical menu')
    for entry,path in (('windows','/EFI/Microsoft/Boot/bootmgfw.efi'),('macos','/EFI/OC/OpenCore.efi')):
        stanza=re.search(r"^menuentry [^\n]*--id triboot-usb-"+entry+r" \{\n(.*?)^\}",text,re.M|re.S)
        require(stanza is not None,'Missing chainloading menu entry')
        require('search --no-floppy --fs-uuid --set=root 48D3-39D7' in stanza[1] and 'chainloader '+path in stanza[1] and '($esp)' not in stanza[1], 'EFI device context must use the internal root before chainloader')
    records=[]
    for line in THEME_MANIFEST.read_text('utf-8-sig').splitlines():
        digest,relative=line.split('  ',1)
        data=(THEME/relative).read_bytes()
        require(sha(data)==digest,'Original theme asset differs: '+relative)
        records.append((relative,data,digest))
    require(len(records)==17,'Original graphical theme asset count differs')
    theme=(THEME/'theme.txt').read_text('utf-8-sig')
    require('id = "__timeout__"' in theme and '%d 秒后自动启动 Windows' in theme,'Original visible countdown component is missing')
    PACKAGE.mkdir()
    files=[]
    for relative,data,digest in records:
        target=PACKAGE/'files/boot/grub/themes/triboot'/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open('xb') as handle:handle.write(data)
        require(target.read_bytes()==data,'Theme staged readback mismatch')
        files.append({'path':target.relative_to(PACKAGE/'files').as_posix(),'bytes':len(data),'SHA256':digest})
    target=PACKAGE/'files/boot/grub/grub.cfg'
    with target.open('xb') as handle:handle.write(cfg)
    files.append({'path':'boot/grub/grub.cfg','bytes':len(cfg),'SHA256':sha(cfg)})
    photos=[]
    for source,name in ((Path('C:/Users/Administrator/.dsh/attachments/v1/objects/a5/a571ec2812a2ef0376713a0602ca628862cb00ab3ce51de0f8c7b38b7c908248'),'windows-usb-BCD-0xc000000f.jpg'),(Path('C:/Users/Administrator/.dsh/attachments/v1/objects/c1/c18a9d0831c0af4ffb362d670f62c76d4dcc4bfa8028a6990b45846af6325e05'),'opencore-usb-root-FS-not-found.jpg')):
        data=source.read_bytes();destination=PACKAGE/name
        with destination.open('xb') as handle:handle.write(data)
        photos.append({'file':str(destination),'SHA256':sha(data)})
    manifest={'stagedAt':datetime.now().astimezone().isoformat(),'status':'STAGED_NOT_DEPLOYED','USBWritten':False,'physicalBootVerified':False,
              'supersedesFailedUSBMenuSHA256':'0111a89b10afb490357fc80d585e184958cb63e757d0742c45736399a015304e',
              'originalThemeAssetsVerified':17,'themeUnchangedFromOriginal':True,'default':'Windows 11','timeoutSeconds':15,'graphicalOutput':'gfxterm',
              'EFIRootContextBeforeChainloading':'48D3-39D7','files':files,'userPhysicalFailurePhotos':photos,
              'requiredUSBModules':['part_gpt','fat','search','search_fs_uuid','efi_gop','gfxterm','gfxmenu','png','font','chain','ext2','gzio','linux','sleep','test','normal'],
              'remaining':'Identify the reinserted same SanDisk; back up the failed version and deploy once; physical graphical menu and all actual system boots still require verification.'}
    with (PACKAGE/'manifest.json').open('x',encoding='utf-8') as handle:json.dump(manifest,handle,ensure_ascii=False,indent=2);handle.write('\n')
    print(json.dumps({'package':str(PACKAGE),'status':manifest['status'],'originalThemeAssetsVerified':17,'filesStaged':len(files),'windowsAndOpenCoreRootContextCorrected':True,'default':'Windows 11','timeoutSeconds':15,'USBWritten':False,'physicalBootVerified':False},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
