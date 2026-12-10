"""Shared R3 evidence helpers. Only new, unique ASCII run directories are written."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT.parents[1] / 'releases/five-item-picker-20261209'
OUTPUT = Path(r'D:\DSH\r3-picker-build-20261210')
TOOLS = Path(r'D:\Administrator\MyDocuments\deepseek-harness\default-workspace\triple-boot-prep-20261206\postinstall-2033\usb-motion-ui-20261207\tools')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def hashes(directory):
    directory = Path(directory)
    return {p.relative_to(directory).as_posix(): sha(p)
            for p in sorted(directory.rglob('*')) if p.is_file() and '__pycache__' not in p.parts}


def new_run(kind, run_id=None):
    run_id = run_id or datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}', run_id) or run_id in ('.', '..'):
        raise ValueError('run-id must be a single ASCII filename component')
    out = OUTPUT / kind / run_id
    if not str(out).isascii():
        raise ValueError('Run output must have an ASCII path')
    out.mkdir(parents=True, exist_ok=False)
    for folder in ('snapshot/src', 'snapshot/tests', 'logs', 'global', 'local', 'tmp'):
        (out / folder).mkdir(parents=True)
    return out


def snapshot_sources(out):
    before = hashes(ROOT / 'src')
    shutil.copytree(ROOT / 'src', out / 'snapshot/src', dirs_exist_ok=True)
    copied = hashes(out / 'snapshot/src')
    after = hashes(ROOT / 'src')
    if before != copied or before != after:
        raise RuntimeError('Source changed during snapshot; retained incomplete snapshot, start a new run')
    return copied


def compiler_environment(out, tools=TOOLS):
    original = Path(tools) / 'zig-x86_64-windows-0.14.1/zig.exe'
    if not original.is_file() or not (original.parent / 'lib').is_dir():
        raise FileNotFoundError(f'Existing local compiler is missing: {original}')
    compiler = out / 'zig.exe'
    shutil.copyfile(original, compiler)
    if sha(compiler) != sha(original):
        raise RuntimeError('Isolated compiler copy does not match the existing local compiler')
    env = os.environ.copy()
    for key in ('CPATH', 'C_INCLUDE_PATH', 'CPLUS_INCLUDE_PATH', 'OBJC_INCLUDE_PATH',
                'INCLUDE', 'LIB', 'LIBPATH', 'CL', '_CL_', 'LINK', 'ZIG_LIB_DIR'):
        env.pop(key, None)
    env.update(ZIG_LIB_DIR=str(original.parent / 'lib'),
               ZIG_GLOBAL_CACHE_DIR=str(out / 'global'), ZIG_LOCAL_CACHE_DIR=str(out / 'local'),
               TEMP=str(out / 'tmp'), TMP=str(out / 'tmp'), TMPDIR=str(out / 'tmp'),
               PYTHONUTF8='1', PYTHONIOENCODING='utf-8', LANG='C.UTF-8', LC_ALL='C.UTF-8')
    return compiler, env


def command(out, label, args, env, timeout=600):
    args = [str(arg) for arg in args]
    logs = out / 'logs'
    record = {'command': args, 'cwd': str(out), 'startedAt': utc_now(),
              'stdout': str(logs / f'{label}.stdout.txt'), 'stderr': str(logs / f'{label}.stderr.txt')}
    (logs / f'{label}.command.json').write_text(json.dumps(record, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')
    started = time.monotonic()
    try:
        result = subprocess.run(args, cwd=out, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, check=False, timeout=timeout)
        stdout, stderr, code = result.stdout, result.stderr, result.returncode
    except subprocess.TimeoutExpired as error:
        stdout, stderr, code = error.stdout or b'', error.stderr or b'', None
        record['exception'] = f'TimeoutExpired after {timeout}s'
    except OSError as error:
        stdout, stderr, code = b'', str(error).encode('utf-8'), None
        record['exception'] = type(error).__name__
    Path(record['stdout']).write_bytes(stdout)
    Path(record['stderr']).write_bytes(stderr)
    record.update(returncode=code, passed=code == 0, seconds=round(time.monotonic() - started, 3),
                  stdoutSHA256=sha(record['stdout']), stderrSHA256=sha(record['stderr']))
    (logs / f'{label}.result.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(f'{label}: returncode={code} seconds={record["seconds"]}', flush=True)
    if stdout:
        print(stdout.decode('utf-8', errors='replace'), flush=True)
    if stderr:
        print(stderr.decode('utf-8', errors='replace'), flush=True)
    return record


def write_report(out, name, report):
    path = out / name
    path.write_text(json.dumps(report, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')
    print(f'REPORT {path}', flush=True)
    return path
