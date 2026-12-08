from pathlib import Path
from datetime import datetime
import hashlib,json,os,subprocess
BASE=Path(__file__).resolve().parents[1]
env=os.environ.copy();env['ZIG_GLOBAL_CACHE_DIR']=str(BASE/'tools/zig-global-cache');env['ZIG_LOCAL_CACHE_DIR']=str(BASE/'tools/zig-local-cache')
temporary=BASE/'tools/compiler-tmp';temporary.mkdir(exist_ok=True);env['TEMP']=str(temporary);env['TMP']=str(temporary)
zig=BASE/'tools/zig-x86_64-windows-0.14.1/zig.exe';binary=BASE/'tests/motion_check.exe'
command=[str(zig),'cc','-target','x86_64-windows-gnu','-O2','-Wall','-Wextra','-Werror',str(BASE/'tests/motion_check.c'),'-o',str(binary)]
subprocess.run(command,check=True,env=env)
result=subprocess.run([str(binary)],check=True)
report={'observedAt':datetime.now().astimezone().isoformat(),'status':'COMPILED_Q16_CUBIC_AND_RETARGET_ASSERTIONS_PASSED','cases':8,'sourceSHA256':hashlib.sha256((BASE/'src/motion.h').read_bytes()).hexdigest(),'compiledNativeTestExit':result.returncode,'physicalUEFITest':False}
(BASE/'tests/motion-math-result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print(json.dumps(report,indent=2))
