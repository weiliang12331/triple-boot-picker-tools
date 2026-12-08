"""Compile and run only the native RAM checks in a unique in-ROOT snapshot.

No EFI entry point is called. No QEMU, removable-drive script or physical disk
access is used. Existing sources and the default test's outputs are untouched.
"""
from pathlib import Path
from datetime import datetime
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TEST = ROOT / 'native-tests/motion_check.c'
ZIG = ROOT.parent / 'usb-motion-ui-20261207/tools/zig-x86_64-windows-0.14.1/zig.exe'
RUN = ROOT / 'build-tools/motion-native-runs' / (
    datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '-' + str(os.getpid()))
RUN.mkdir(parents=True, exist_ok=False)
SOURCE = RUN / 'src'
NATIVE = RUN / 'native-tests'
GENERATED = RUN / 'generated'
CACHE = RUN / 'cache'
for directory in (SOURCE, NATIVE, GENERATED, CACHE / 'tmp'):
    directory.mkdir(parents=True, exist_ok=True)


def sha(data):
    return hashlib.sha256(data).hexdigest()


# Consistent immutable inputs, even while the parent edits live source files.
for attempt in range(3):
    files = sorted(p for p in (ROOT / 'src').glob('*') if p.is_file())
    contents = {p.name: p.read_bytes() for p in files}
    if all(p.read_bytes() == contents[p.name] for p in files):
        break
else:
    raise RuntimeError('Source files changed during every snapshot attempt')
for name, data in contents.items():
    (SOURCE / name).write_bytes(data)
test_bytes = TEST.read_bytes()
snapshot_test = NATIVE / TEST.name
snapshot_test.write_bytes(test_bytes)
picker = contents['picker.c'].decode('utf-8')
# Exercise the exact production dirty predicates without running the EFI loop.
start = picker.index('if(((was_moving || moving(a))')
end = picker.index('if(a->NeedsRedraw) { dirty_add', start)
dirty_fragment = picker[start:end]
assert 'dirty_add(a,&dirty,a->MiniRect)' in dirty_fragment
probe = '''/* Verbatim dirty statements from this run's immutable picker.c. */
static BOOLEAN tbui_probe_mini_dirty(APP *a, BOOLEAN was_moving,
    BOOLEAN was_tool_moving, INT64 old_tool_weight, UINT64 now)
{
    DIRTY dirty={0}; UINT32 i;
    BOOLEAN was_tool_weight_moving=was_tool_moving;
    INT64 previous_tool_weight=old_tool_weight;
    (void)was_tool_moving; (void)old_tool_weight;
    (void)was_tool_weight_moving; (void)previous_tool_weight;
''' + dirty_fragment + '''
    for(i=0;i<dirty.Count;++i)
        if(nonempty(intersection(dirty.R[i],a->MiniRect))) return EFI_TRUE;
    return EFI_FALSE;
}
'''
(GENERATED / 'motion_dirty_probe.h').write_text(probe, encoding='utf-8')

env = os.environ.copy()
for key in ('CPATH', 'C_INCLUDE_PATH', 'CPLUS_INCLUDE_PATH', 'OBJC_INCLUDE_PATH',
            'INCLUDE', 'LIB', 'LIBPATH', 'CL', '_CL_', 'LINK', 'ZIG_LIB_DIR',
            'SDKROOT', 'CFLAGS', 'CPPFLAGS', 'LDFLAGS', 'CC', 'CXX'):
    env.pop(key, None)
env['ZIG_GLOBAL_CACHE_DIR'] = str(CACHE / 'global')
env['ZIG_LOCAL_CACHE_DIR'] = str(CACHE / 'local')
env['TEMP'] = env['TMP'] = str(CACHE / 'tmp')
env['PYTHONDONTWRITEBYTECODE'] = '1'
command = [str(ZIG), 'cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
           '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections',
           '-I', str(GENERATED), str(snapshot_test), '-o', str(RUN / 'motion_check.exe')]
report = {
    'observedAt': datetime.now().astimezone().isoformat(),
    'sourcesSHA256': {name: sha(data) for name, data in contents.items()},
    'testSHA256': sha(test_bytes),
    'runnerSHA256': sha(Path(__file__).read_bytes()),
    'dirtyProbeSHA256': sha(probe.encode('utf-8')),
    'snapshotDirectory': str(RUN),
    'command': command,
    'cacheDirectory': str(CACHE),
    'physicalUEFITest': False,
    'QEMUUsed': False,
    'physicalDiskAccess': False,
}
print('compile:', subprocess.list2cmdline(command), flush=True)
compiled = subprocess.run(command, cwd=RUN, env=env, capture_output=True, text=True)
report['compilerReturnCode'] = compiled.returncode
report['compilerStdout'] = compiled.stdout
report['compilerStderr'] = compiled.stderr
if compiled.stdout:
    print(compiled.stdout, end='')
if compiled.stderr:
    print(compiled.stderr, end='', file=sys.stderr)
if compiled.returncode == 0:
    result = subprocess.run([str(RUN / 'motion_check.exe')], cwd=RUN, env=env,
                            capture_output=True, text=True)
    print(result.stdout, end='')
    print(result.stderr, end='', file=sys.stderr)
    report.update(returnCode=result.returncode, stdout=result.stdout, stderr=result.stderr)
    match = re.search(r'RESULT cases=(\d+) passed=(\d+) failed=(\d+) checks=(\d+) failed_checks=(\d+)',
                      result.stdout)
    if match:
        report.update(zip(('cases', 'passedCases', 'failedCases', 'checks', 'failedChecks'),
                          map(int, match.groups())))
    report['status'] = 'PASSED' if result.returncode == 0 and match else 'FAILED'
else:
    report['status'] = 'COMPILE_FAILED'
report['liveSourceChangedSinceSnapshot'] = [
    name for name, data in contents.items() if (ROOT / 'src' / name).read_bytes() != data]
report_path = RUN / 'motion-report.json'
report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print('REPORT', report_path)
for name in ('motion.h', 'picker.c', 'ui_zh.h'):
    print('SOURCE_SHA256', name, report['sourcesSHA256'].get(name))
sys.exit(0 if report['status'] == 'PASSED' else 1)
