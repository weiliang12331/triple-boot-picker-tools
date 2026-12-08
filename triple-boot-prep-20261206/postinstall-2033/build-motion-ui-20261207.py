"""Compile the native EFI picker locally and validate its PE image before emulator use."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,struct,subprocess
BASE=Path(__file__).resolve().parent/'usb-motion-ui-20261207'
ZIG=BASE/'tools/zig-x86_64-windows-0.14.1/zig.exe'
OUTPUT=BASE/'stage/EFI/TribootMotion/Picker.efi'
def main():
    command=[str(ZIG),'cc','-target','x86_64-uefi','-std=c11','-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-red-zone','-fshort-wchar','-mno-stack-arg-probe','-Os','-nostdlib','-Wl,--entry,efi_main',str(BASE/'src/picker.c'),'-o',str(OUTPUT)]
    sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (BASE/'src/efi_min.h',BASE/'src/motion.h',BASE/'src/picker.c')}
    env=os.environ.copy()
    for key,name in (('ZIG_GLOBAL_CACHE_DIR','zig-global-cache'),('ZIG_LOCAL_CACHE_DIR','zig-local-cache')):
        directory=BASE/'tools'/name;directory.mkdir(exist_ok=True);env[key]=str(directory)
    subprocess.run(command,check=True,env=env)
    if sources!={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (BASE/'src/efi_min.h',BASE/'src/motion.h',BASE/'src/picker.c')}:raise RuntimeError('Sources changed during compile')
    data=OUTPUT.read_bytes();pe=struct.unpack_from('<I',data,0x3c)[0]
    if data[pe:pe+4]!=b'PE\0\0':raise RuntimeError('Output is not PE')
    machine,sections=struct.unpack_from('<HH',data,pe+4);opt=pe+24
    magic=struct.unpack_from('<H',data,opt)[0];subsys=struct.unpack_from('<H',data,opt+68)[0];imports=struct.unpack_from('<II',data,opt+112+8);reloc=struct.unpack_from('<II',data,opt+112+5*8)
    if machine!=0x8664 or magic!=0x20b or subsys!=10 or imports!=(0,0) or reloc[1]==0:raise RuntimeError('Unexpected EFI PE machine/subsystem/imports/relocations')
    record={'compiledAt':datetime.now().astimezone().isoformat(),'status':'NATIVE_MOTION_EFI_COMPILED_NOT_EMULATOR_VERIFIED','sourcesSHA256':sources,'binarySHA256':hashlib.sha256(data).hexdigest(),'binaryBytes':len(data),'PEMachine':machine,'PEMagic':magic,'subsystem':subsys,'externalImports':False,'relocationBytes':reloc[1],'command':command,'productionTimeoutSeconds':15,'USBWritten':False,'physicalBootVerified':False}
    path=BASE/'build-report.json'
    if path.exists():
        old=BASE/('build-report-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.json')
        with old.open('xb') as f:f.write(path.read_bytes())
    path.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':record['status'],'report':str(path),'binaryBytes':len(data),'binarySHA256':record['binarySHA256']},indent=2))
if __name__=='__main__':main()
