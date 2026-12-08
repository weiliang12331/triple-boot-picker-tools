"""Build the isolated Liquid picker; never overwrite an already-deployed binary."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,struct,subprocess
R=Path(__file__).resolve().parent;L=R/'usb-liquid-ui-20261207';M=R/'usb-motion-ui-20261207'
def main():
 if (R/'boot-final-20261207/usb-liquid-deployment-20261207.json').exists():raise RuntimeError('Deployed release is immutable')
 out=L/'stage/EFI/TribootLiquid/Picker.efi';src=L/'src/picker.c';zig=M/'tools/zig-x86_64-windows-0.14.1/zig.exe'
 sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (L/'src').glob('*') if p.is_file()}
 env=os.environ.copy()
 for key,name in (('ZIG_GLOBAL_CACHE_DIR','zig-global-cache'),('ZIG_LOCAL_CACHE_DIR','liquid-zig-cache'),('TEMP','compiler-tmp'),('TMP','compiler-tmp')):
  d=L/'build-tools'/name;d.mkdir(parents=True,exist_ok=True);env[key]=str(d)
 cmd=[str(zig),'cc','-target','x86_64-uefi','-std=c11','-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-red-zone','-fshort-wchar','-mno-stack-arg-probe','-O2','-Wall','-Wextra','-Werror','-nostdlib','-Wl,--entry,efi_main',str(src),'-o',str(out)]
 subprocess.run(cmd,check=True,env=env)
 if sources!={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (L/'src').glob('*') if p.is_file()}:raise RuntimeError('Compile source changed')
 data=out.read_bytes();pe=struct.unpack_from('<I',data,0x3c)[0];opt=pe+24
 machine=struct.unpack_from('<H',data,pe+4)[0];subsystem=struct.unpack_from('<H',data,opt+68)[0];imports=struct.unpack_from('<II',data,opt+120)
 if data[pe:pe+4]!=b'PE\0\0' or machine!=0x8664 or subsystem!=10 or imports!=(0,0):raise RuntimeError('Unexpected EFI PE')
 report={'compiledAt':datetime.now().astimezone().isoformat(),'status':'LIQUID_EFI_COMPILED_NOT_RUNTIME_VERIFIED','sourcesSHA256':sources,'binarySHA256':hashlib.sha256(data).hexdigest(),'binaryBytes':len(data),'subsystem':subsystem,'externalImports':False,'warningsAsErrors':True,'optimization':'O2','command':cmd,'physicalUEFITest':False}
 p=L/'build-report.json'
 if p.exists():
  backup=L/('build-report-superseded-'+hashlib.sha256(p.read_bytes()).hexdigest()[:16]+'.json')
  if not backup.exists():backup.write_bytes(p.read_bytes())
 p.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
