"""Build only local files in this new release; no disk/firmware operations."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,struct,subprocess
ROOT=Path(__file__).resolve().parent
BASE=Path(r'D:\Administrator\MyDocuments\deepseek-harness\default-workspace\triple-boot-prep-20261206\postinstall-2033')
COMPILER=BASE/'usb-motion-ui-20261207/tools/zig-x86_64-windows-0.14.1/zig.exe'
def sha(b):return hashlib.sha256(b).hexdigest()
def inputs():return {p.name:sha(p.read_bytes()) for p in sorted((ROOT/'src').iterdir()) if p.is_file()}
original=json.loads((ROOT/'baseline-inputs.json').read_text(encoding='utf-8'))
for name,digest in original.items():assert sha(Path(name).read_bytes())==digest,'Protected original changed: '+name
source=inputs()
env=os.environ.copy()
for key in ('CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH','OBJC_INCLUDE_PATH','INCLUDE','LIB','LIBPATH','CL','_CL_','LINK','ZIG_LIB_DIR'):env.pop(key,None)
# Zig's Windows cache is staged in an ASCII-only private build directory.
# The reviewed source snapshot is copied byte-for-byte; output returns here.
COMPILE=Path(r'D:\DSH\triboot-menu-build-20261209')
COMPILE.mkdir(exist_ok=True)
compiler_copy=COMPILE/'zig.exe'
if not compiler_copy.exists():compiler_copy.write_bytes(COMPILER.read_bytes())
assert sha(compiler_copy.read_bytes())==sha(COMPILER.read_bytes()),'Compiler copy differs'
env['ZIG_LIB_DIR']=str(COMPILER.parent/'lib')
for p in (ROOT/'src').iterdir():
    if p.is_file():(COMPILE/p.name).write_bytes(p.read_bytes())
for key,folder in (('ZIG_GLOBAL_CACHE_DIR','global'),('ZIG_LOCAL_CACHE_DIR','local'),('TEMP','tmp'),('TMP','tmp')):
    d=COMPILE/folder;d.mkdir(parents=True,exist_ok=True);env[key]=str(d)
out=COMPILE/'Picker.efi'
cmd=[str(compiler_copy),'cc','-target','x86_64-uefi','-std=c11','-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-red-zone','-fshort-wchar','-mno-stack-arg-probe','-O2','-Wall','-Wextra','-Werror','-nostdlib','-Wl,--entry,efi_main',str(COMPILE/'picker.c'),'-o',str(out)]
subprocess.run(cmd,check=True,env=env,cwd=COMPILE)
assert inputs()==source,'Sources changed during build'
b=out.read_bytes();assert b[:2]==b'MZ';pe=struct.unpack_from('<I',b,60)[0];opt=pe+24
assert b[pe:pe+4]==b'PE\0\0' and struct.unpack_from('<H',b,pe+4)[0]==0x8664
assert struct.unpack_from('<H',b,opt+68)[0]==10
assert struct.unpack_from('<II',b,opt+120)==(0,0)
assert struct.unpack_from('<II',b,opt+216)==(0,0)
stage=ROOT/'stage/EFI/TribootSnap/Picker.efi';stage.write_bytes(b);assert stage.read_bytes()==b
report={'builtAt':datetime.now().astimezone().isoformat(),'status':'COMPILED','sourcesSHA256':source,'binarySHA256':sha(b),'binaryBytes':len(b),'command':cmd,'originalInputsUnchanged':True,'usbWritten':False,'physicalUEFITest':False}
(ROOT/'build-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
