from pathlib import Path
from datetime import datetime
import hashlib,json,os,subprocess
ROOT=Path(__file__).resolve().parents[1]
COMP=Path(r'D:\DSH\triboot-snap-build-20261208')
RUN=COMP/('native-'+datetime.now().strftime('%H%M%S'));RUN.mkdir()
(RUN/'src').mkdir();(RUN/'native-tests').mkdir()
for p in (ROOT/'src').iterdir():
    if p.is_file():(RUN/'src'/p.name).write_bytes(p.read_bytes())
env=os.environ.copy()
for key in ('CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH','OBJC_INCLUDE_PATH','INCLUDE','LIB','LIBPATH','CL','_CL_','LINK'):env.pop(key,None)
env['ZIG_LIB_DIR']=r'D:\Administrator\MyDocuments\deepseek-harness\default-workspace\triple-boot-prep-20261206\postinstall-2033\usb-motion-ui-20261207\tools\zig-x86_64-windows-0.14.1\lib'
for key,name in (('ZIG_GLOBAL_CACHE_DIR','global'),('ZIG_LOCAL_CACHE_DIR','local'),('TEMP','tmp'),('TMP','tmp')):
    d=RUN/name;d.mkdir(exist_ok=True);env[key]=str(d)
report={'status':'RUNNING','cases':[],'physicalDiskAccess':False}
for name in ('default_check','snap_check','motion_check'):
    src=ROOT/'native-tests'/(name+'.c');dst=RUN/'native-tests'/src.name;dst.write_bytes(src.read_bytes())
    exe=RUN/(name+'.exe')
    command=[str(COMP/'zig.exe'),'cc','-target','x86_64-windows-gnu','-std=c11','-O2','-Wall','-Wextra','-Werror','-ffunction-sections','-fdata-sections','-Wl,--gc-sections',str(dst),'-o',str(exe)]
    subprocess.run(command,check=True,env=env,cwd=RUN)
    result=subprocess.run([str(exe)],env=env,cwd=RUN,capture_output=True,text=True)
    print(result.stdout,end='');print(result.stderr,end='');assert result.returncode==0
    report['cases'].append({'test':name,'stdout':result.stdout,'returnCode':result.returncode})
report.update(status='PASSED',sourcesSHA256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'src').iterdir() if p.is_file()})
(ROOT/'native-tests/current-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':report['status'],'tests':len(report['cases'])}))
