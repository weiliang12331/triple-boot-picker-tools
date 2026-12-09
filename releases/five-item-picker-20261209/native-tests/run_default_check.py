from pathlib import Path
import os, subprocess, hashlib, json, re
from datetime import datetime
ROOT=Path(__file__).resolve().parents[1]
TEST=ROOT/'native-tests/default_check.c'
BINARY=ROOT/'native-tests/default_check.exe'
TOOLS=Path('D:\\Administrator\\MyDocuments\\deepseek-harness\\default-workspace\\triple-boot-prep-20261206\\postinstall-2033\\usb-motion-ui-20261207\\tools\\zig-x86_64-windows-0.14.1\\zig.exe')
CACHE=ROOT/'build-tools/native-test-cache'
CACHE.mkdir(parents=True,exist_ok=True)
env=os.environ.copy()
for key in ('CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH','OBJC_INCLUDE_PATH','INCLUDE','LIB','LIBPATH','CL','_CL_','LINK','ZIG_LIB_DIR'):
    env.pop(key,None)
env['ZIG_GLOBAL_CACHE_DIR']=str(CACHE/'global')
env['ZIG_LOCAL_CACHE_DIR']=str(CACHE/'local')
env['TEMP']=env['TMP']=str(CACHE/'tmp')
Path(env['TEMP']).mkdir(parents=True,exist_ok=True)
command=[str(TOOLS),'cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-ffunction-sections','-fdata-sections','-Wl,--gc-sections',str(TEST),'-o',str(BINARY)]
print('compile:',subprocess.list2cmdline(command),flush=True)
subprocess.run(command,check=True,cwd=ROOT,env=env)
result=subprocess.run([str(BINARY)],check=True,cwd=ROOT,capture_output=True,text=True)
print(result.stdout,end='')
assert re.search(r'PASS [0-9]+ native behavior and failure cases',result.stdout)
report={'observedAt':datetime.now().astimezone().isoformat(),'status':'NATIVE_BEHAVIOR_AND_FAULT_CASES_PASSED','cases':int(result.stdout.split()[1]),'sourcesSHA256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT/'src').glob('*')) if p.is_file()},'testSHA256':hashlib.sha256(TEST.read_bytes()).hexdigest(),'command':command,'stdout':result.stdout,'physicalUEFITest':False}
(ROOT/'native-tests/report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
