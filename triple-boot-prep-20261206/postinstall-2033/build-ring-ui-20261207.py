"""Build only the undeployed Ring picker. Debug symbols remain outside stage."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,struct,subprocess
R=Path(__file__).resolve().parent;Q=R/'usb-ring-ui-20261207';M=R/'usb-motion-ui-20261207'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    if (R/'boot-final-20261207/usb-ring-deployment-20261207.json').exists():raise RuntimeError('Deployed release is immutable')
    dst=Q/'stage/EFI/TribootRing/Picker.efi';out=Q/'build/Picker.efi';src=Q/'src/picker.c';out.parent.mkdir(parents=True,exist_ok=True)
    sources={p.name:sha(p) for p in (Q/'src').glob('*') if p.is_file()}
    env=os.environ.copy()
    for key,name in (('ZIG_GLOBAL_CACHE_DIR','zig-global-cache'),('ZIG_LOCAL_CACHE_DIR','zig-local-cache'),('TEMP','compiler-tmp'),('TMP','compiler-tmp')):
        d=Q/'build-tools'/name;d.mkdir(parents=True,exist_ok=True);env[key]=str(d)
    cmd=[str(M/'tools/zig-x86_64-windows-0.14.1/zig.exe'),'cc','-target','x86_64-uefi','-std=c11','-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-red-zone','-fshort-wchar','-mno-stack-arg-probe','-O2','-Wall','-Wextra','-Werror','-nostdlib','-Wl,--entry,efi_main',str(src),'-o',str(out)]
    subprocess.run(cmd,check=True,env=env)
    if sources!={p.name:sha(p) for p in (Q/'src').glob('*') if p.is_file()}:raise RuntimeError('Source changed during compile')
    data=out.read_bytes();pe=struct.unpack_from('<I',data,0x3c)[0];opt=pe+24
    machine=struct.unpack_from('<H',data,pe+4)[0];subsystem=struct.unpack_from('<H',data,opt+68)[0];imports=struct.unpack_from('<II',data,opt+120)
    if data[pe:pe+4]!=b'PE\0\0' or machine!=0x8664 or subsystem!=10 or imports!=(0,0):raise RuntimeError('Unexpected EFI PE')
    dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(data)
    if dst.read_bytes()!=data:raise RuntimeError('Staged binary readback differs')
    p=Q/'build-report.json'
    if p.exists():
        old=Q/('build-report-superseded-'+sha(p)[:16]+'.json')
        if not old.exists():old.write_bytes(p.read_bytes())
    report={'compiledAt':datetime.now().astimezone().isoformat(),'status':'RING_EFI_COMPILED_NOT_RUNTIME_VERIFIED','sourcesSHA256':sources,'binarySHA256':hashlib.sha256(data).hexdigest(),'binaryBytes':len(data),'subsystem':subsystem,'externalImports':False,'warningsAsErrors':True,'optimization':'O2','command':cmd,'physicalUEFITest':False}
    p.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
