"""Build only the workspace orbit candidate; no device paths, no deployed inputs."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,struct,subprocess,uuid
R=Path(__file__).resolve().parent;Q=R/'usb-ring-orbit-preview-20261208';M=R/'usb-motion-ui-20261207'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    sources={p.name:sha(p) for p in (Q/'src').glob('*') if p.is_file()}
    tag=datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]
    target=Q/'build'/tag;target.mkdir(parents=True)
    env=os.environ.copy()
    for key,name in (('ZIG_GLOBAL_CACHE_DIR','zig-global-cache'),('ZIG_LOCAL_CACHE_DIR','zig-local-cache'),('TEMP','compiler-tmp'),('TMP','compiler-tmp')):
        d=Q/'build-tools'/name;d.mkdir(parents=True,exist_ok=True);env[key]=str(d)
    out=target/'Picker.efi'
    cmd=[str(M/'tools/zig-x86_64-windows-0.14.1/zig.exe'),'cc','-target','x86_64-uefi','-std=c11','-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-red-zone','-fshort-wchar','-mno-stack-arg-probe','-O2','-Wall','-Wextra','-Werror','-nostdlib','-Wl,--entry,efi_main',str(Q/'src/picker.c'),'-o',str(out)]
    subprocess.run(cmd,check=True,env=env)
    if sources!={p.name:sha(p) for p in (Q/'src').glob('*') if p.is_file()}:raise RuntimeError('Source changed during compile')
    data=out.read_bytes();pe=struct.unpack_from('<I',data,0x3c)[0];opt=pe+24
    machine=struct.unpack_from('<H',data,pe+4)[0];subsystem=struct.unpack_from('<H',data,opt+68)[0];imports=struct.unpack_from('<II',data,opt+120)
    if data[pe:pe+4]!=b'PE\0\0' or machine!=0x8664 or subsystem!=10 or imports!=(0,0):raise RuntimeError('Unexpected EFI PE')
    dst=Q/'stage/EFI/TribootRing/Picker.efi'
    if dst.exists():
        history=Q/'build'/('previous-stage-'+sha(dst)+'.efi')
        if not history.exists():history.write_bytes(dst.read_bytes())
    dst.write_bytes(data)
    record={'compiledAt':datetime.now().astimezone().isoformat(),'status':'ORBIT_CANDIDATE_EFI_COMPILED_NOT_DEPLOYED','sourcesSHA256':sources,'binarySHA256':sha(out),'binaryBytes':len(data),'subsystem':subsystem,'externalImports':False,'warningsAsErrors':True,'command':cmd,'USBWritten':False,'physicalUEFITest':False}
    report=target/'build-report.json';report.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':record['status'],'report':str(report),'binarySHA256':record['binarySHA256']},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
