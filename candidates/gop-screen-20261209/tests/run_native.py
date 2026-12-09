"""Run RAM-only candidate tests using independent mocks and compositor oracle."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,re,shutil,subprocess
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT.parents[1]/'releases/five-item-picker-20261209'
OUT=Path(r'D:\DSH\gop-screen-build-20261209\native')
ORIGINAL=Path(r'D:\Administrator\MyDocuments\deepseek-harness\default-workspace\triple-boot-prep-20261206\postinstall-2033\usb-motion-ui-20261207\tools\zig-x86_64-windows-0.14.1')
ASSETS=Path(r'D:\DSH\project\三系统\usb-snap-menu-20261209\stage\EFI\TribootSnap\assets.bin')
def main():
    for folder in ('src','tests','global','local','tmp'):(OUT/folder).mkdir(parents=True,exist_ok=True)
    compiler=OUT/'zig.exe'
    if not compiler.exists():shutil.copyfile(ORIGINAL/'zig.exe',compiler)
    assert hashlib.sha256(compiler.read_bytes()).digest()==hashlib.sha256((ORIGINAL/'zig.exe').read_bytes()).digest()
    for p in (ROOT/'src').iterdir():shutil.copyfile(p,OUT/'src'/p.name)
    env=os.environ.copy()
    for key in ('CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH','OBJC_INCLUDE_PATH','INCLUDE','LIB','LIBPATH','CL','_CL_','LINK','ZIG_LIB_DIR'):env.pop(key,None)
    env.update(ZIG_LIB_DIR=str(ORIGINAL/'lib'),ZIG_GLOBAL_CACHE_DIR=str(OUT/'global'),ZIG_LOCAL_CACHE_DIR=str(OUT/'local'),TEMP=str(OUT/'tmp'),TMP=str(OUT/'tmp'))
    results=[]
    for name,source in [('screen_check',ROOT/'tests/screen_check.c'),('default_check',BASE/'native-tests/default_check.c'),('motion_check',BASE/'native-tests/motion_check.c'),('render_check',BASE/'native-tests/render_check.c')]:
        text=source.read_text(encoding='utf-8')
        if name=='render_check':
            needle='draw_region(&oracle,full); draw_counter(&oracle,seconds,full); draw_status(&oracle,full);'
            assert text.count(needle)==1
            text=text.replace(needle,needle+' debug_text(&oracle,full,56,774,"F2: DISPLAY DIAGNOSTIC / G1");')
        test=OUT/'tests'/(name+'.c');test.write_text(text,encoding='utf-8');binary=OUT/(name+'.exe')
        cmd=[str(compiler),'cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-DTRIBOOT_SCREEN_DIAGNOSTICS=1','-ffunction-sections','-fdata-sections','-Wl,--gc-sections',str(test),'-o',str(binary)]
        print('Compile '+name,flush=True);subprocess.run(cmd,cwd=OUT,env=env,check=True)
        args=[str(binary)]+([str(ASSETS)] if name=='render_check' else [])
        run=subprocess.run(args,cwd=OUT,env=env,check=True,capture_output=True,text=True)
        print(run.stdout,flush=True);(OUT/(name+'.stdout.txt')).write_text(run.stdout,encoding='utf-8')
        results.append({'name':name,'stdout':run.stdout,'testSHA256':hashlib.sha256(test.read_bytes()).hexdigest(),'passed':True})
    report={'status':'NATIVE_CANDIDATE_CHECKS_PASSED','testedAt':datetime.now().astimezone().isoformat(),'tests':results,'sourcesSHA256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT/'src').iterdir()) if p.is_file()},'physicalUEFITest':False,'gpuRegistersAccessed':False,'usbWritten':False}
    (OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
