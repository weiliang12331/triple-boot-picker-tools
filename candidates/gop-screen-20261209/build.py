"""Build isolated candidates only. No USB, firmware or host disk operations."""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,json,os,shutil,struct,subprocess
ROOT=Path(__file__).resolve().parent
BASE=ROOT.parents[1]/'releases/five-item-picker-20261209'
DEFAULT_TOOLS=Path(r'D:\Administrator\MyDocuments\deepseek-harness\default-workspace\triple-boot-prep-20261206\postinstall-2033\usb-motion-ui-20261207\tools')
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def executable_bytes(data):
    b=bytearray(data); pe=struct.unpack_from('<I',b,60)[0]; opt=pe+24
    count=struct.unpack_from('<H',b,pe+6)[0]; optional=struct.unpack_from('<H',b,pe+20)[0]
    sections=[]
    for i in range(count):
        at=opt+optional+i*40; vs,rva,raw,offset=struct.unpack_from('<IIII',b,at+8);sections.append((rva,max(vs,raw),offset))
    def file_offset(rva):
        for start,size,offset in sections:
            if start<=rva<start+size:return offset+rva-start
        raise ValueError('RVA outside sections')
    b[pe+8:pe+12]=bytes(4) # linker timestamp / reproducible-build hash
    rva,size=struct.unpack_from('<II',b,opt+112+6*8)
    if rva and size:
        start=file_offset(rva)
        for at in range(start,start+size,28):
            payload,pointer=struct.unpack_from('<II',b,at+16)[0],struct.unpack_from('<I',b,at+24)[0]
            assert pointer+payload<=len(b)
            b[pointer:pointer+payload]=bytes(payload)
        b[start:start+size]=bytes(size) # PE debug records and CodeView identity only
    return bytes(b)
def build():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tools',type=Path,default=DEFAULT_TOOLS)
    parser.add_argument('--output',type=Path,default=Path(r'D:\DSH\gop-screen-build-20261209'))
    args=parser.parse_args()
    out=args.output.resolve(); out.mkdir(parents=True,exist_ok=True)
    if not str(out).isascii(): raise ValueError('Compiler output directory must be ASCII')
    original_compiler=args.tools/'zig-x86_64-windows-0.14.1/zig.exe'
    compiler=out/'zig.exe'
    if not compiler.exists(): shutil.copyfile(original_compiler,compiler)
    assert sha(compiler)==sha(original_compiler),'Private compiler copy differs'
    env=os.environ.copy()
    for key in ('CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH','OBJC_INCLUDE_PATH','INCLUDE','LIB','LIBPATH','CL','_CL_','LINK','ZIG_LIB_DIR'): env.pop(key,None)
    for key,folder in (('ZIG_GLOBAL_CACHE_DIR','global'),('ZIG_LOCAL_CACHE_DIR','local'),('TEMP','tmp'),('TMP','tmp')):
        d=out/folder;d.mkdir(exist_ok=True);env[key]=str(d)
    env['ZIG_LIB_DIR']=str(original_compiler.parent/'lib')
    before={p.name:sha(p) for p in sorted((ROOT/'src').iterdir()) if p.is_file()}
    flags=['-std=c11','-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-red-zone','-fshort-wchar','-mno-stack-arg-probe','-O2','-Wall','-Wextra','-Werror','-nostdlib','-Wl,--entry,efi_main']
    binaries={}
    for label,source,define in [('baseline',BASE/'src',0),('disabled',ROOT/'src',0),('diagnostic',ROOT/'src',1)]:
        target=out/label;target.mkdir(exist_ok=True)
        for p in source.iterdir():
            if p.is_file(): shutil.copyfile(p,target/p.name)
        cmd=[str(compiler),'cc','-target','x86_64-uefi',*flags,f'-DTRIBOOT_SCREEN_DIAGNOSTICS={define}',str(target/'picker.c'),'-o',str(target/'Picker.efi')]
        print('Compiling '+label,flush=True)
        subprocess.run(cmd,cwd=target,env=env,check=True)
        binary=target/'Picker.efi'; b=binary.read_bytes(); pe=struct.unpack_from('<I',b,60)[0]; opt=pe+24
        assert b[:2]==b'MZ' and b[pe:pe+4]==b'PE\0\0'
        assert struct.unpack_from('<H',b,pe+4)[0]==0x8664
        assert struct.unpack_from('<H',b,opt+68)[0]==10
        assert struct.unpack_from('<II',b,opt+120)==(0,0)
        assert struct.unpack_from('<II',b,opt+216)==(0,0)
        binaries[label]={'sha256':sha(binary),'bytes':len(b),'path':str(binary)}
    assert before=={p.name:sha(p) for p in sorted((ROOT/'src').iterdir()) if p.is_file()}
    normalized={label:hashlib.sha256(executable_bytes(Path(info['path']).read_bytes())).hexdigest() for label,info in binaries.items()}
    # R2 intentionally changes both variants. These identity checks supplement
    # the PE checks; behavioral validation uses tests/run_native_r2.py and the
    # isolated QEMU/GRUB suite. Use build_r2.py for versioned source snapshots.
    assert normalized['baseline']!=normalized['disabled'],'Candidate unexpectedly matches the older baseline'
    assert normalized['disabled']!=normalized['diagnostic'],'Diagnostics build did not include the optional probe'
    report={'status':'COMPILED_ISOLATED','builtAt':datetime.now().astimezone().isoformat(),'sourcesSHA256':before,'compilerSHA256':sha(compiler),'binaries':binaries,'executableSHA256WithoutLinkDebugMetadata':normalized,'baselineDiffersFromUpdatedCandidate':True,'diagnosticBuildDiffersFromDisabledCandidate':True,'usbWritten':False,'physicalUEFITest':False,'gpuRegistersAccessed':False}
    (out/'build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__': build()
