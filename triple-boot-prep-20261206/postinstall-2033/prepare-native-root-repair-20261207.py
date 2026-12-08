"""Read native Ubuntu boot sources and prepare a guarded repair; no native writes."""
from pathlib import Path
from datetime import datetime
import hashlib,json
from ext4ro import Ext4RO
BASE=Path(__file__).resolve().parent
OUT=BASE/'native-graphical-root-repair-20261207'
def sha(data):return hashlib.sha256(data).hexdigest()
def require(ok,message):
    if not ok:raise RuntimeError(message)
def main():
    require(not OUT.exists(),'Native repair package already exists; inspect it before restaging')
    fs=Ext4RO(r'\\.\PhysicalDrive1',755774070784,161061273600)
    try:
        require(fs.fs_uuid=='bd9d6bb5-d821-4b1b-bd57-11da8e6ea6b6','Native Ubuntu UUID differs')
        originals={path:fs.file(path) for path in ('/etc/grub.d/06_triboot','/etc/default/grub.d/99-triboot.cfg','/boot/grub/grub.cfg')}
    finally:fs.handle.close()
    entry=originals['/etc/grub.d/06_triboot'].decode('utf-8')
    require(entry.count('search --no-floppy --fs-uuid --set=esp 48D3-39D7')==2,'Native chainloader baseline differs')
    fixed=entry.replace('search --no-floppy --fs-uuid --set=esp 48D3-39D7','search --no-floppy --fs-uuid --set=root 48D3-39D7').replace('chainloader ($esp)/EFI/','chainloader /EFI/')
    require('($esp)' not in fixed and fixed.count('--set=root 48D3-39D7')==2,'Native root fix is incomplete')
    defaults=originals['/etc/default/grub.d/99-triboot.cfg'].decode('utf-8')
    require(defaults.splitlines().count('GRUB_TIMEOUT=8')==1 and 'GRUB_TERMINAL_OUTPUT=gfxterm' in defaults,'Native graphical timeout baseline differs')
    fixed_defaults=defaults.replace('GRUB_TIMEOUT=8','GRUB_TIMEOUT=15')
    require('GRUB_RECORDFAIL_TIMEOUT=' not in fixed_defaults,'Existing recordfail timeout must be reviewed')
    fixed_defaults+='GRUB_RECORDFAIL_TIMEOUT=15\n'
    require('GRUB_DEFAULT=triboot-windows' in fixed_defaults and 'GRUB_THEME=/boot/grub/themes/triboot/theme.txt' in fixed_defaults,'Native graphical/default settings differ')
    protected=json.loads((BASE/'boot-final-20261207/usb-graphical-repair-deployment-20261207.json').read_text('utf-8-sig'))['internalProtectedAfter']
    OUT.mkdir();(OUT/'before').mkdir();(OUT/'after').mkdir()
    records=[]
    for path,data in originals.items():
        name=path.strip('/').replace('/','__')
        (OUT/'before'/name).write_bytes(data)
        records.append({'path':path,'beforeSHA256':sha(data),'beforeBytes':len(data)})
    (OUT/'after/etc__grub.d__06_triboot').write_bytes(fixed.encode('utf-8'))
    (OUT/'after/etc__default__grub.d__99-triboot.cfg').write_bytes(fixed_defaults.encode('utf-8'))
    for record in records:
        candidate=OUT/'after'/record['path'].strip('/').replace('/','__')
        if candidate.is_file():record['afterSHA256']=sha(candidate.read_bytes())
    theme_manifest=(BASE/'maintenance-stage/payload/boot-theme.sha256').read_bytes()
    (OUT/'native-theme.sha256').write_bytes(theme_manifest)
    config={'preparedAt':datetime.now().astimezone().isoformat(),'status':'PREPARED_NOT_APPLIED','nativeSourcesReadOnly':True,
            'rootFSUUID':'bd9d6bb5-d821-4b1b-bd57-11da8e6ea6b6','rootPARTUUID':'d3029082-0e07-4125-ad27-d8df9e35579a',
            'espFSUUID':'48D3-39D7','espPARTUUID':'41da0cd0-3d14-4b4a-b951-ad0241214134',
            'protectedEFI':{('/boot/efi/'+path.split('H:\\',1)[1].replace('\\','/')):digest for path,digest in protected.items()},
            'files':records,'default':'Windows 11','timeoutSeconds':15,'recordfailTimeoutSeconds':15,
            'graphicalOutput':'gfxterm','originalThemePreserved':True,'firmwareOrderChanged':False,'restartRequested':False,
            'nativeApplied':False,'physicalNativeBootVerified':False,'wholeAcceptancePassed':False,
            'remaining':'Run guarded apply script only in the existing native Ubuntu after USB boot validation; no EFI/NVRAM or partition writes.'}
    (OUT/'repair-config.json').write_text(json.dumps(config,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'package':str(OUT),'status':config['status'],'actualNativeSourceSnapshot':True,'nativeSourceFiles':3,'rootContextCorrections':2,'normalAndFailureTimeoutSeconds':15,'nativeApplied':False,'firmwareOrderChanged':False},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
