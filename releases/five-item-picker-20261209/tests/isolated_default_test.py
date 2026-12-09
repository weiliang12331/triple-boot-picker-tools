"""Candidate-only Ctrl+Enter tests. Never opens physical disks or host USB volumes.

All writes, private OVMF variables, FAT images, screenshots and logs stay below
this script's candidate/tests directory. Existing runners are evidence, not imports.
The one imported helper is pinned to the fully reviewed fat_image.py SHA256.
Use --preflight without executing EFI; actual execution requires --ready and an
explicit candidate binary SHA256 supplied after the lead finishes the build.
"""
from __future__ import annotations
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import stat
import struct
import subprocess
import sys
import time
import types
import uuid

sys.dont_write_bytecode = True
EXPECTED = Path(__file__).resolve().parents[1]
TESTS = Path(__file__).absolute().parent
# QEMU's Win32 argv uses the active ANSI code page. Keep every path passed to
# QEMU/screendump under this explicit ASCII-only test-output root.
TEST_OUTPUT_ROOT = Path(r'C:\Users\Administrator\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\LocalLow\DSH-Triboot-Menu-20261209')
# Original QEMU/OVMF/FAT helper resources remain read-only external inputs.
PROJECT = Path(r'D:\Administrator\MyDocuments\deepseek-harness\default-workspace\triple-boot-prep-20261206\postinstall-2033')
MOTION = PROJECT / 'usb-motion-ui-20261207'
HELPER = MOTION / 'tests/fat_image.py'
INPUT_ROOTS = (EXPECTED, PROJECT)
HELPER_SHA256 = 'ada9cdec8ba97ac354afc9b950cdf75a82cfed12b071e88d552ba4a35d58cf28'
ENV_REL = 'EFI/TribootSnap/choice.env'
START = '# BEGIN TRIBOOT MOTION LAUNCH WRAPPER'
END = '# END TRIBOOT MOTION LAUNCH WRAPPER'
# Contract under test: five main indices (Windows/macOS/Ubuntu/FirPE/gear),
# legacy GRUB-compatible tools entries, and only three OS defaults.
OS_CHOICES = ('windows', 'macos', 'ubuntu')
TOOLS_CHOICES = ('install', 'safe', 'firpe')
MAIN_CHOICES = OS_CHOICES + ('firpe', 'gear')
CHOICES = OS_CHOICES + TOOLS_CHOICES
CASES = (
    'persist-macos', 'persist-restart-enter', 'persist-restart-timeout',
    'enter-preserves-default', 'tools-install-default-rejected',
    'tools-safe-default-rejected', 'tools-firpe-default-rejected',
    'readonly-default-rejected', 'corrupt-env-rejected',
    'missing-env-rejected', 'legacy-env-windows', 'escape-preserves-default',
    'grub-fallback-macos',
)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def now():
    return datetime.now().astimezone().isoformat()

def safe_path(value, *, output=False, directory=False, must_exist=True):
    """Permit project-local regular paths, reject devices, G:, UNC and reparse points."""
    text = str(value)
    if text.startswith(('\\\\', '//')) or '\x00' in text or ',' in text:
        raise ValueError('UNC, device, NUL or comma paths are not test inputs')
    p = Path(value).absolute()
    boundaries = (TESTS, TEST_OUTPUT_ROOT) if output else INPUT_ROOTS
    if not any(p.is_relative_to(boundary) for boundary in boundaries):
        raise ValueError('Path is outside candidate tests/output and approved local input roots: ' + text)
    for part in (p, *p.parents):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('Reparse points are not accepted: ' + str(part))
    resolved = p.resolve()
    if resolved != p or not any(resolved.is_relative_to(boundary.resolve()) for boundary in boundaries):
        raise ValueError('Resolved path differs or escapes boundary: ' + text)
    if must_exist and (not p.is_dir() if directory else not p.is_file()):
        raise ValueError('Missing local test input: ' + str(p))
    if p.exists() and not directory and not stat.S_ISREG(p.stat().st_mode):
        raise ValueError('Input/output must be a regular file: ' + str(p))
    return p

def check_location():
    if TESTS != EXPECTED / 'tests':
        raise RuntimeError('This harness runs only from the exact candidate/tests directory')
    safe_path(TESTS, output=True, directory=True)

def new_run(label, *, qemu_safe=False):
    root = TEST_OUTPUT_ROOT if qemu_safe else TESTS / 'runs'
    root = safe_path(root, output=True, directory=True, must_exist=False)
    root.mkdir(parents=True, exist_ok=True)
    p = safe_path(root / (datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + label + '-' + uuid.uuid4().hex[:8]), output=True, directory=True, must_exist=False)
    p.mkdir()
    return p

def write_new(path, data):
    path = safe_path(path, output=True, must_exist=False)
    with path.open('xb') as stream:
        stream.write(data)
    return path

def load_fat_helper():
    path = safe_path(HELPER)
    data = path.read_bytes()
    if sha(data) != HELPER_SHA256:
        raise RuntimeError('Reviewed FAT helper changed; inspect it again before changing its pin')
    module = types.ModuleType('reviewed_fat_image_no_bytecode')
    module.__file__ = str(path)
    exec(compile(data, str(path), 'exec'), module.__dict__)
    return module

def make_env(choice='none', default='windows', *, legacy=False):
    if choice not in CHOICES + ('none',) or default not in CHOICES[:3]:
        raise ValueError('Non-whitelisted environment value')
    data = b'# GRUB Environment Block\ntriboot_choice=' + choice.encode('ascii') + b'\n'
    if not legacy:
        data += b'triboot_default=' + default.encode('ascii') + b'\n'
    return data + b'#' * (1024 - len(data))

def parse_env(data):
    """Independent strict oracle, not a claim about the candidate's C parser."""
    header = b'# GRUB Environment Block\n'
    if len(data) != 1024 or not data.startswith(header):
        raise ValueError('Bad environment size/header')
    body, separator, padding = data[len(header):].partition(b'#')
    if separator and any(c != 35 for c in padding):
        raise ValueError('Environment padding differs')
    if not body.endswith(b'\n'):
        raise ValueError('Unterminated environment line')
    result = {}
    for line in body.splitlines():
        key, sep, value = line.partition(b'=')
        if not sep or key not in (b'triboot_choice', b'triboot_default') or key in result:
            raise ValueError('Unknown/duplicate environment key')
        permitted = CHOICES[:3] if key == b'triboot_default' else CHOICES + ('none',)
        text = value.decode('ascii')
        if text not in permitted:
            raise ValueError('Non-whitelisted environment value')
        result[key] = text
    if b'triboot_choice' not in result:
        raise ValueError('Choice is absent')
    return {'choice': result[b'triboot_choice'], 'default': result.get(b'triboot_default', 'windows'), 'hasDefault': b'triboot_default' in result}

def instrument_grub(source):
    """Preserve the exact production launch block; override dispatch before it runs."""
    if source.count(START) != 1 or source.count(END) != 1:
        raise ValueError('Expected exactly one production launch block')
    prefix, rest = source.split(START, 1)
    block, _tail = rest.split(END, 1)
    block = START + block + END + '\n'
    if 'triboot_apply_default' not in prefix or 'triboot_default' not in block:
        raise ValueError('Persistent-default GRUB contract is not present yet')
    stubs = '\n# TEST ONLY: replace every production dispatch with serial markers.\n'
    # Stub every production GRUB dispatch while the EFI menu contract itself
    # remains five main entries plus three tools-page entries.
    grub_dispatch_choices = OS_CHOICES + TOOLS_CHOICES + ('firmware',)
    for choice in grub_dispatch_choices:
        stubs += ('function triboot_dispatch_' + choice + ' {\n'
                  ' terminal_output console serial\n echo TEST_DISPATCH=' + choice + '\n}\n')
    result = ('set prefix=($root)/boot/grub\ninsmod serial\nserial --unit=0 --speed=115200\n'
              'terminal_output console serial\necho TEST_CONFIG_STARTED\n' + prefix + stubs +
              'set triboot_choice=firmware\n' + block +
              '\nterminal_output console serial\necho TEST_AFTER_WRAPPER\n'
              'echo TEST_READY=$triboot_dispatch_ready\necho TEST_CHOICE=$triboot_choice\n'
              'echo TEST_DEFAULT=$triboot_default\necho TEST_MENU_DEFAULT=$default\n'
              'if [ "$root" = "$triboot_saved_root" ]; then\n echo TEST_ROOT_RESTORED=yes\n'
              'else\n echo TEST_ROOT_RESTORED=no\nfi\nset timeout=-1\n'
              '# No production fallback entries or operating system payloads are exposed.\n'
              'menuentry "Isolated test complete" { echo TEST_NO_OS_PAYLOAD; sleep 3600; }\n')
    return result, sha(block.encode('utf-8'))

def input_data(path):
    p = safe_path(path)
    data = p.read_bytes()
    return data, {'path': str(p), 'bytes': len(data), 'sha256': sha(data)}

def collect_sources(args):
    records = {}
    data = {}
    for key in ('picker', 'assets', 'env', 'qemu', 'ovmf_code', 'ovmf_vars'):
        data[key], records[key] = input_data(getattr(args, key))
    if not data['picker'].startswith(b'MZ'):
        raise ValueError('Picker input does not have a PE header')
    parse_env(data['env'])
    if args.mode == 'grub':
        data['grub'], records['grub'] = input_data(args.grub)
        config, block_sha = instrument_grub(data['grub'].decode('utf-8'))
        data['instrumented_grub'] = config.encode('utf-8')
        records['productionLaunchBlockSHA256'] = block_sha
        root = safe_path(args.loader_root, directory=True)
        loaders = {}
        for name in ('bootx64.efi', 'grubx64.efi', 'mmx64.efi'):
            relative = 'EFI/boot/' + name
            payload, record = input_data(root / relative)
            loaders[relative] = payload
            records[relative] = record
        modules = safe_path(root / 'boot/grub/x86_64-efi', directory=True)
        count = 0
        for path in sorted(modules.iterdir()):
            if path.is_file() and path.suffix.lower() in ('.mod', '.lst'):
                payload, record = input_data(path)
                relative = 'boot/grub/x86_64-efi/' + path.name
                loaders[relative] = payload
                records[relative] = record
                count += 1
        if count == 0:
            raise ValueError('No GRUB modules in explicit local snapshot')
        themes = safe_path(root / 'boot/grub/themes', directory=True, must_exist=False)
        if themes.is_dir():
            for path in sorted(themes.rglob('*')):
                if path.is_file():
                    payload, record = input_data(path)
                    relative = path.relative_to(root).as_posix()
                    loaders[relative] = payload
                    records[relative] = record
        data['loaders'] = loaders
    return data, records

def ensure_unchanged(records):
    for record in records.values():
        if isinstance(record, dict) and 'path' in record:
            if sha(safe_path(record['path']).read_bytes()) != record['sha256']:
                raise RuntimeError('Source input changed during this test: ' + record['path'])

class QMP:
    def __init__(self, port, process):
        deadline = time.monotonic() + 20
        while True:
            if process.poll() is not None:
                raise RuntimeError('QEMU exited before QMP connected')
            try:
                self.sock = socket.create_connection(('127.0.0.1', port), timeout=1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.1)
        self.sock.settimeout(20)
        self.stream = self.sock.makefile('rwb', buffering=0)
        if 'QMP' not in json.loads(self.stream.readline()):
            raise RuntimeError('Missing QMP greeting')
        self.call('qmp_capabilities')
    def call(self, command, arguments=None):
        ident = uuid.uuid4().hex
        request = {'execute': command, 'id': ident}
        if arguments is not None:
            request['arguments'] = arguments
        self.stream.write((json.dumps(request) + '\n').encode('utf-8'))
        while True:
            line = self.stream.readline()
            if not line:
                raise RuntimeError('QMP connection closed')
            response = json.loads(line)
            if response.get('id') != ident:
                continue
            if 'error' in response:
                raise RuntimeError('QMP error: ' + repr(response['error']))
            return response.get('return')
    def keys(self, *qcodes):
        self.call('send-key', {'keys': [{'type': 'qcode', 'data': q} for q in qcodes], 'hold-time': 70})
        time.sleep(.24)
    def shot(self, path):
        from PIL import Image
        path = safe_path(path, output=True, must_exist=False)
        ppm = safe_path(path.with_suffix('.ppm'), output=True, must_exist=False)
        self.call('screendump', {'filename': str(ppm)})
        with Image.open(ppm) as im:
            im.save(path)
        return path
    def close(self):
        self.stream.close()
        self.sock.close()

def picker_visible(path):
    """Same colored-tile/logo evidence as reviewed Ring test; no OCR assertions."""
    from PIL import Image
    with Image.open(path) as source:
        im = source.convert('RGB')
        w, h = im.size
        scale = min(w / 1280, h / 800)
        ox, oy = w / 2 - 640 * scale, h / 2 - 400 * scale
        counts = []
        for center in (160, 400, 640, 880, 1120):
            x, y, radius = int(ox + center * scale), int(oy + 360 * scale), max(1, int(63 * scale))
            crop = im.crop((x-radius, y-radius, x+radius, y+radius))
            counts.append(sum(max(p) - min(p) > 12 and max(p) > 25 for p in crop.getdata()))
        x, y, radius = int(ox + 640 * scale), int(oy + 360 * scale), max(1, int(44 * scale))
        white = sum(min(p) > 165 and max(p)-min(p) < 65 for p in im.crop((x-radius, y-radius, x+radius, y+radius)).getdata())
    return {'width': w, 'height': h, 'coloredTilePixels': counts, 'centerLogoPixels': white,
            'rendered': min(counts) > 150 * scale * scale and white > 100 * scale * scale}

def serial_text(path):
    return path.read_text('utf-8', errors='replace') if path.exists() else ''

def command_line(args, phase, image, variables, port, readonly):
    # Every attached writable object is created below candidate/tests.
    image = safe_path(image, output=True)
    variables = safe_path(variables, output=True)
    code = safe_path(args.ovmf_code)
    return [str(safe_path(args.qemu)), '-machine', 'q35,accel=tcg', '-m', '512', '-smp', '1',
            '-nodefaults', '-device', 'qemu-xhci', '-device', 'usb-kbd',
            '-device', 'VGA,xres=1280,yres=800,vgamem_mb=64',
            '-drive', 'if=pflash,format=raw,unit=0,readonly=on,file=' + str(code),
            '-drive', 'if=pflash,format=raw,unit=1,file=' + str(variables),
            '-drive', 'if=none,id=stick,format=raw' + (',readonly=on' if readonly else '') + ',file=' + str(image),
            '-device', 'usb-storage,drive=stick,removable=true', '-display', 'none',
            '-qmp', 'tcp:127.0.0.1:' + str(port) + ',server=on,wait=off',
            '-net', 'none', '-no-reboot', '-serial', 'file:' + str(safe_path(phase / 'serial.log', output=True, must_exist=False))]

class Guest:
    def __init__(self, args, run, image, variables, label, readonly=False):
        self.phase = safe_path(run / label, output=True, directory=True, must_exist=False)
        self.phase.mkdir()
        self.serial = self.phase / 'serial.log'
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        self.command = command_line(args, self.phase, image, variables, port, readonly)
        self.out = write_new(self.phase / 'stdout.log', b'').open('ab')
        self.err = write_new(self.phase / 'stderr.log', b'').open('ab')
        self.process = None
        self.qmp = None
        try:
            self.process = subprocess.Popen(self.command, cwd=self.phase, stdin=subprocess.DEVNULL,
                                            stdout=self.out, stderr=self.err, shell=False)
            self.qmp = QMP(port, self.process)
        except BaseException:
            self.close()
            raise
    def close(self):
        if self.process and self.process.poll() is None:
            try:
                if self.qmp:
                    self.qmp.call('quit')
                self.process.wait(timeout=8)
            except Exception:
                self.process.kill()
                self.process.wait(timeout=8)
        if self.qmp:
            self.qmp.close()
            self.qmp = None
        self.out.close()
        self.err.close()
    def wait_picker(self, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if 'TEST_AFTER_WRAPPER' in serial_text(self.serial):
                return False
            self.qmp.shot(self.phase / 'latest.png')
            info = picker_visible(self.phase / 'latest.png')
            if info['rendered']:
                self.qmp.shot(self.phase / 'picker.png')
                return info
            if self.process.poll() is not None:
                return False
            time.sleep(.15)
        return False
    def wait_return(self, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            text = serial_text(self.serial)
            if 'TEST_AFTER_WRAPPER' in text:
                return text
            if self.process.poll() is not None:
                break
            time.sleep(.05)
        raise AssertionError('GRUB return sentinel was not observed')

def assert_env(fat, image, choice, default):
    data = fat.read_file(safe_path(image, output=True), ENV_REL)
    result = parse_env(data)
    if (result['choice'], result['default']) != (choice, default):
        raise AssertionError('Unexpected image env: ' + repr(result))
    return result

def check_serial(text, expected_dispatch, default=None):
    # OVMF's console and serial terminal may mirror the same GRUB echo twice.
    # Compare the ordered unique dispatch names, as the reviewed original did.
    selected = list(dict.fromkeys(re.findall(r'TEST_DISPATCH=([a-z]+)', text)))
    if selected != ([] if expected_dispatch is None else [expected_dispatch]):
        raise AssertionError('Unexpected stub dispatch: ' + repr(selected))
    if not all(marker in text for marker in ('TEST_AFTER_WRAPPER', 'TEST_ROOT_RESTORED=yes')):
        raise AssertionError('GRUB return/root restoration missing')
    if 'TEST_ROOT_RESTORED=no' in text or 'syntax error' in text or 'Incorrect command' in text:
        raise AssertionError('GRUB root/parser error')
    if default and not all(marker in text for marker in ('TEST_DEFAULT=' + default, 'TEST_MENU_DEFAULT=triboot-usb-' + default)):
        raise AssertionError('GRUB persistent/static default differs')
    return selected

def run_case(args, data, records):
    fat = load_fat_helper()
    run = new_run(args.mode + '-' + args.case, qemu_safe=True)
    report = {'case': args.case, 'mode': args.mode, 'startedAt': now(), 'run': str(run),
              'inputs': records, 'fatHelperSHA256': HELPER_SHA256, 'physicalUEFITest': False,
              'physicalBootOutcomeClaimed': False, 'hostDrivesExposed': False,
              'networkExposed': False, 'OSDispatchUsesStubs': args.mode == 'grub',
              'sourceOrStageWrites': False, 'phases': [], 'status': 'STARTED'}
    default = 'windows' if args.case.startswith('persist-') or args.case == 'legacy-env-windows' else 'macos'
    initial = make_env(default=default, legacy=args.case == 'legacy-env-windows')
    if args.case == 'corrupt-env-rejected':
        initial = initial.replace(b'triboot_default=macos', b'triboot_default=tools')
    files = {'EFI/TribootSnap/Picker.efi': data['picker'], 'EFI/TribootSnap/assets.bin': data['assets'], ENV_REL: initial}
    if args.case == 'missing-env-rejected':
        files.pop(ENV_REL)
    if args.mode == 'direct':
        files['EFI/BOOT/BOOTX64.EFI'] = data['picker']
    else:
        files.update(data['loaders'])
        files['boot/grub/grub.cfg'] = data['instrumented_grub']
        files['EFI/boot/grub.cfg'] = b'configfile /boot/grub/grub.cfg\n'
        write_new(run / 'instrumented-grub.cfg', data['instrumented_grub'])
    if args.case == 'grub-fallback-macos':
        files.pop('EFI/TribootSnap/assets.bin')
    image = run / 'isolated-fat32.img'
    variables = run / 'private-OVMF-vars.fd'
    guest = None
    try:
        report['image'] = fat.build(safe_path(image, output=True, must_exist=False), files)
        # Production GRUB searches this image's synthetic FAT volume UUID.
        with safe_path(image, output=True).open('r+b') as stream:
            for offset in (67, 6 * 512 + 67):
                stream.seek(offset)
                stream.write(struct.pack('<I', 0x111f3a1c))
            stream.flush()
            os.fsync(stream.fileno())
        write_new(variables, data['ovmf_vars'])
        readonly = args.case == 'readonly-default-rejected'
        guest = Guest(args, run, image, variables, 'phase-1', readonly=readonly)
        phase = {'label': 'phase-1', 'command': guest.command}
        report['phases'].append(phase)
        visible = guest.wait_picker(args.boot_timeout)
        phase['picker'] = visible
        invalid = args.case in ('corrupt-env-rejected', 'missing-env-rejected', 'grub-fallback-macos')
        if invalid or readonly and args.mode == 'grub':
            if visible:
                raise AssertionError('Invalid/read-only launch prerequisite unexpectedly rendered the picker')
            if args.mode == 'grub':
                text = guest.wait_return(12)
                phase['serial'] = text
                check_serial(text, None, 'macos' if args.case in ('grub-fallback-macos', 'readonly-default-rejected') else None)
            guest.qmp.shot(guest.phase / 'rejected-prerequisite.png')
            report['confirmationVisualReviewRequired'] = args.case != 'grub-fallback-macos'
        else:
            if not visible:
                raise AssertionError('Candidate picker did not render')
            keys = guest.qmp.keys
            if args.case.startswith('persist-'):
                keys('right')
                keys('ctrl', 'ret')
                time.sleep(1)
                phase['envAfterControlEnter'] = assert_env(fat, image, 'none', 'macos')
                guest.qmp.shot(guest.phase / 'after-save-default.png')
                if not picker_visible(guest.phase / 'after-save-default.png')['rendered']:
                    raise AssertionError('Ctrl+Enter left the picker')
                if 'TEST_AFTER_WRAPPER' in serial_text(guest.serial) or 'TEST_DISPATCH=' in serial_text(guest.serial):
                    raise AssertionError('Ctrl+Enter returned/launched instead of staying in picker')
                phase['noLaunchAfterCtrlEnter'] = True
                if args.case != 'persist-macos':
                    guest.close()
                    guest = Guest(args, run, image, variables, 'phase-2-restart')
                    phase = {'label': 'phase-2-restart', 'command': guest.command}
                    report['phases'].append(phase)
                    if not guest.wait_picker(args.boot_timeout):
                        raise AssertionError('Picker missing after restart on the same FAT image')
                    guest.qmp.shot(guest.phase / 'persisted-selection.png')
                    if args.case == 'persist-restart-enter':
                        guest.qmp.keys('ret')
                    else:
                        time.sleep(args.countdown_seconds + 2)
                    if args.mode == 'grub':
                        text = guest.wait_return(12)
                        phase['serial'] = text
                        check_serial(text, 'macos', 'macos')
                    phase['envAfterRestart'] = assert_env(fat, image, 'macos', 'macos')
            elif args.case == 'enter-preserves-default':
                keys('left')  # Initial macOS -> Windows: explicit one-shot choice.
                keys('ret')
                if args.mode == 'grub':
                    text = guest.wait_return(12)
                    phase['serial'] = text
                    check_serial(text, 'windows', 'macos')
                time.sleep(.4)
                phase['envAfterEnter'] = assert_env(fat, image, 'windows', 'macos')
            elif args.case.startswith('tools-'):
                target = args.case.split('-')[1]
                if target not in TOOLS_CHOICES:
                    raise AssertionError('Unknown target tools-page value: ' + target)
                keys('down')
                keys('ret')
                for _ in range(TOOLS_CHOICES.index(target)):
                    keys('right')
                keys('ctrl', 'ret')
                time.sleep(.6)
                phase['envAfterRejectedDefault'] = assert_env(fat, image, 'none', 'macos')
                guest.qmp.shot(guest.phase / 'tools-default-rejected.png')
                if 'TEST_DISPATCH=' in serial_text(guest.serial) or 'TEST_AFTER_WRAPPER' in serial_text(guest.serial):
                    raise AssertionError('Tool Ctrl+Enter returned or dispatched')
                report['confirmationVisualReviewRequired'] = True
            elif readonly:
                keys('left')
                keys('ctrl', 'ret')
                time.sleep(.8)
                guest.qmp.shot(guest.phase / 'readonly-save-rejected.png')
                if fat.read_file(image, ENV_REL) != initial:
                    raise AssertionError('Read-only image environment changed')
                report['confirmationVisualReviewRequired'] = True
            elif args.case == 'legacy-env-windows':
                keys('ret')
                if args.mode == 'grub':
                    text = guest.wait_return(12)
                    phase['serial'] = text
                    check_serial(text, 'windows', 'windows')
                time.sleep(.4)
                phase['envAfterEnter'] = assert_env(fat, image, 'windows', 'windows')
            elif args.case == 'escape-preserves-default':
                keys('esc')
                if args.mode == 'grub':
                    text = guest.wait_return(12)
                    phase['serial'] = text
                    check_serial(text, None, 'macos')
                phase['envAfterEscape'] = assert_env(fat, image, 'none', 'macos')
            guest.qmp.shot(guest.phase / 'final.png')
        guest.close()
        guest = None
        if args.case in ('corrupt-env-rejected', 'readonly-default-rejected'):
            if fat.read_file(image, ENV_REL) != initial:
                raise AssertionError('Rejected environment bytes changed')
        ensure_unchanged(records)
        report['status'] = 'ISOLATED_MECHANICAL_ASSERTIONS_PASSED'
        report['falseConfirmationFullyVerified'] = not report.get('confirmationVisualReviewRequired', False)
        report['limitations'] = ['Emulator only; no physical boot outcome can be claimed.',
                                 'Visual success/error wording needs screenshot review where flagged.',
                                 'Ctrl modifier validity and write/flush/close/reopen failures require host mocks.']
    except BaseException as error:
        report['status'] = 'ISOLATED_CASE_FAILED'
        report['error'] = repr(error)
        raise
    finally:
        if guest:
            guest.close()
        report['finishedAt'] = now()
        report['screenshotsSHA256'] = {str(p.relative_to(run)): sha(p.read_bytes()) for p in run.rglob('*.png')}
        write_new(run / 'report.json', (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
        print(json.dumps({'status': report['status'], 'report': str(run / 'report.json'), 'physicalUEFITest': False}), flush=True)
    return report

def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode', choices=('direct', 'grub'), default='direct')
    p.add_argument('--case', choices=CASES, default='persist-macos')
    p.add_argument('--preflight', action='store_true', help='Read/hash dependencies only; do not execute QEMU/EFI')
    p.add_argument('--ready', action='store_true', help='Lead explicitly confirmed final candidate source/build readiness')
    p.add_argument('--expected-picker-sha256', help='Required for execution; pin the lead-approved binary')
    p.add_argument('--picker', type=Path, default=EXPECTED / 'stage/EFI/TribootSnap/Picker.efi')
    p.add_argument('--assets', type=Path, default=EXPECTED / 'stage/EFI/TribootSnap/assets.bin')
    p.add_argument('--env', type=Path, default=EXPECTED / 'stage/EFI/TribootSnap/choice.env', help='Validate/hash the candidate env; scenarios generate explicit isolated seed blocks')
    p.add_argument('--grub', type=Path, default=EXPECTED / 'stage/boot/grub/grub.cfg')
    p.add_argument('--loader-root', type=Path, help='Explicit project-local snapshot containing EFI/boot and boot/grub/x86_64-efi; never G:/')
    p.add_argument('--qemu', type=Path, default=MOTION / 'tools/qemu-portable/qemu-system-x86_64.exe')
    p.add_argument('--ovmf-code', type=Path, default=MOTION / 'tools/emulator-runtime-extra/OVMF_CODE_4M.fd')
    p.add_argument('--ovmf-vars', type=Path, default=MOTION / 'tools/emulator-runtime-extra/OVMF_VARS_4M.fd')
    p.add_argument('--boot-timeout', type=float, default=70)
    p.add_argument('--countdown-seconds', type=float, default=15)
    return p

def main():
    check_location()
    args = parser().parse_args()
    if args.mode == 'grub' and args.loader_root is None:
        raise ValueError('GRUB mode requires --loader-root pointing to an existing local snapshot')
    if args.case == 'grub-fallback-macos' and args.mode != 'grub':
        raise ValueError('grub-fallback-macos requires --mode grub')
    if not 1 <= args.boot_timeout <= 120 or not 1 <= args.countdown_seconds <= 99:
        raise ValueError('Test deadlines/countdown are outside safe limits')
    # This check occurs before even importing Pillow or creating output files.
    if not args.preflight and (not args.ready or not args.expected_picker_sha256):
        raise ValueError('Execution is gated: wait for lead readiness, then pass --ready --expected-picker-sha256 HASH')
    data, records = collect_sources(args)
    if args.expected_picker_sha256 and records['picker']['sha256'] != args.expected_picker_sha256.lower():
        raise ValueError('Candidate EFI differs from approved SHA256')
    helper = load_fat_helper()
    if args.preflight:
        report = {'status': 'PREFLIGHT_ONLY_NO_EFI_EXECUTED', 'inputs': records,
                  'fatHelperSHA256': HELPER_SHA256, 'case': args.case, 'mode': args.mode,
                  'physicalUEFITest': False, 'writesOutsideCandidateTests': False}
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    from PIL import Image  # Dependency check before allocating a FAT image.
    run_case(args, data, records)

if __name__ == '__main__':
    main()
