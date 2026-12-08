from pathlib import Path
import ctypes,json,os,subprocess
BASE=Path(__file__).resolve().parents[1]
qemu=BASE/'tools/qemu-portable'
result=subprocess.run([str(qemu/'qemu-system-x86_64.exe'),'--version'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
print(json.dumps({'qemuExitCode':result.returncode,'exitHex':hex(result.returncode&0xffffffff),'stdout':result.stdout.decode(errors='replace'),'stderr':result.stderr.decode(errors='replace')},indent=2))
# Exact DLL loader diagnostics, no filesystem or ACL mutation.
with os.add_dll_directory(str(qemu)):
 for n in ('libcrypto-3-x64.dll','libssl-3-x64.dll','libu2f-emu-0.dll','libspice-server-1.dll','libglib-2.0-0.dll'):
  try:
   lib=ctypes.WinDLL(str(qemu/n));print(n,'LOADED')
  except OSError as e:print(n,repr(e))
zig=BASE/'tools/zig-x86_64-windows-0.14.1/zig.exe'
env=os.environ.copy();env['ZIG_GLOBAL_CACHE_DIR']=str(BASE/'tools/zig-global-cache');env['ZIG_LOCAL_CACHE_DIR']=str(BASE/'tools/zig-local-cache')
command=[str(zig),'cc','-target','x86_64-windows-msvc','-O2','-Wall','-Wextra','-Werror',str(BASE/'tests/motion_check.c'),'-o',str(BASE/'tests/motion_check.exe')]
build=subprocess.run(command,env=env)
if build.returncode==0:
 test=subprocess.run([str(BASE/'tests/motion_check.exe')]);print(json.dumps({'motionAssertionsExit':test.returncode,'cases':8}));
 if test.returncode:raise RuntimeError('Motion assertions failed')
else:raise RuntimeError('Motion check build failed')
