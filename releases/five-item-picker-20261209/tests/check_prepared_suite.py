"""Validate the prepared menu suite with no QEMU, EFI, GRUB, USB or host-device I/O.

The launcher command is inspected with subprocess.Popen and QMP fully mocked.
Suite report remains below tests/runs; mocked QEMU output uses the approved ASCII test-output root. Existing dependencies are read-only.
"""
from __future__ import annotations

import ast
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
import unittest.mock as mock
import uuid

sys.dont_write_bytecode = True
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import candidate_qemu as q
import capture_continuous as c
import isolated_default_test as h


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def suite_cases(path):
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'main')
    assignment = next(node for node in main.body if isinstance(node, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id == 'cases' for target in node.targets))
    return ast.literal_eval(assignment.value)


def main():
    h.check_location()
    assert h.TEST_OUTPUT_ROOT == Path(r'C:\Users\Administrator\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\LocalLow\DSH-Triboot-Menu-20261209')
    try:
        h.safe_path(Path(r'C:\Users\Administrator\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\LocalLow\DSH-Triboot-Menu-20261209-neighbor\outside.img'),
                    output=True, must_exist=False)
    except ValueError:
        pass
    else:
        raise AssertionError('Output policy widened beyond the exact Low-integrity test root')
    q.ensure_dependencies()  # stat/hash local files only, no process execution
    before_inputs = {str(path): sha(path) for path in (q.STAGED_EFI, q.STAGED_ASSETS, q.STAGED_ENV,
                                                     q.QEMU, q.OVMF_CODE, q.OVMF_VARS, h.HELPER)}
    scripts = sorted(TESTS.glob('*.py'))
    for path in scripts:
        compile(path.read_bytes(), str(path), 'exec')
    assert q.CHOICES == h.OS_CHOICES == c.CHOICES == ('windows', 'macos', 'ubuntu')
    assert q.MAIN_CHOICES == h.MAIN_CHOICES == c.MAIN_CHOICES == ('windows', 'macos', 'ubuntu', 'firpe', 'gear')
    assert q.TOOLS_CHOICES == h.TOOLS_CHOICES == c.TOOLS_CHOICES == ('install', 'safe', 'firpe')
    cases = suite_cases(TESTS / 'run_candidate_suite.py')
    assert cases == suite_cases(TESTS / 'run_revision_suite.py'), 'Candidate and revision matrices differ'
    assert len(cases) == 24 and len(set(cases)) == 24
    for choice in q.CHOICES:
        for ctrl in ('left', 'right'):
            assert ('ctrl-enter', choice, ctrl, 'legacy') in cases
        assert q.parse_env(q.env_block(default=choice))['strictShape']
    for tool in q.TOOLS_CHOICES:
        assert any(case[0] == 'tools-enter' and case[3] == tool for case in cases)
        assert any(case[0] == 'tools-ctrl-enter' and case[3] == tool for case in cases)
    assert {case[3] for case in cases if case[0] == 'main-ctrl-enter'} == {'firpe', 'gear'}
    for non_os in q.TOOLS_CHOICES + ('gear',):
        try:
            q.env_block(default=non_os)
        except ValueError:
            pass
        else:
            raise AssertionError('Non-OS default accepted: ' + non_os)
    assert c.TRANSITIONS == ('right',) * 5 + ('left',) * 5
    for start in range(3):
        selection = start
        wraps = []
        for direction in c.TRANSITIONS:
            previous = selection
            selection = (selection + (1 if direction == 'right' else -1)) % len(c.MAIN_CHOICES)
            if (previous, selection) in ((4, 0), (0, 4)):
                wraps.append(direction)
        assert selection == start and wraps == ['right', 'left']
    report_run = h.new_run('prepared-suite-no-qemu')
    qemu_root = h.safe_path(h.TEST_OUTPUT_ROOT / ('prepared-suite-no-qemu-' + uuid.uuid4().hex[:8]), output=True, directory=True, must_exist=False)
    qemu_root.mkdir(parents=True, exist_ok=False)
    image = h.write_new(qemu_root / 'mock-only-not-bootable.img', b'No QEMU or EFI is executed by this check.\n')
    commands = []
    for readonly in (False, True):
        fake_process = mock.MagicMock()
        fake_process.poll.return_value = 0
        fake_qmp = mock.MagicMock()
        with mock.patch.object(q.subprocess, 'Popen', return_value=fake_process) as popen, \
             mock.patch.object(q, 'QMP', return_value=fake_qmp):
            process, qmp, variables, command = q.launch_machine(qemu_root / ('readonly' if readonly else 'writable'), image, readonly)
            popen.assert_called_once()
            assert all(ord(character) < 128 for item in command for character in item), command
            assert all(ord(character) < 128 for character in popen.call_args.kwargs['cwd'])
            child_env = popen.call_args.kwargs['env']
            assert child_env['TEMP'] == str(h.TEST_OUTPUT_ROOT / 'tmp')
            assert child_env['TMP'] == str(h.TEST_OUTPUT_ROOT / 'tmp')
            assert all(ord(character) < 128 for character in child_env['TEMP'])
            assert command[0] == str(q.QEMU)
            assert command[command.index('-net') + 1] == 'none'
            assert '-nodefaults' in command and '-no-reboot' in command
            assert command[command.index('-qmp') + 1].startswith('tcp:127.0.0.1:')
            drives = [command[index + 1] for index, value in enumerate(command) if value == '-drive']
            assert len(drives) == 3
            assert drives[0] == f'if=pflash,format=raw,unit=0,readonly=on,file={q.OVMF_CODE}'
            assert drives[1] == f'if=pflash,format=raw,unit=1,file={variables}'
            assert drives[2] == f'if=none,id=stick,format=raw,file={image}' + (',readonly=on' if readonly else '')
            assert variables.is_relative_to(h.TEST_OUTPUT_ROOT)
            assert not any(item.startswith(('usb-host', 'host_device')) for item in command)
            q.stop_machine(process, qmp)
        commands.append({'readOnlyImage': readonly, 'command': command, 'PopenMocked': True, 'QMPMocked': True})
    # Exercise the explicit ASCII cwd used by continuous raw screendumps.
    fake_process = mock.MagicMock()
    fake_process.poll.return_value = 0
    with mock.patch.object(q.subprocess, 'Popen', return_value=fake_process) as popen, \
         mock.patch.object(q, 'QMP', return_value=mock.MagicMock()):
        process, qmp, variables, command = q.launch_machine(qemu_root / 'continuous', image, qemu_cwd=qemu_root)
        assert popen.call_args.kwargs['cwd'] == str(qemu_root)
        q.stop_machine(process, qmp)
    assert c.RESULTS == h.TEST_OUTPUT_ROOT / 'continuous-smooth'
    # An ASCII-root image is an output, never an arbitrary new input root.
    real_image = qemu_root / 'fat-readback.img'
    q.build_fat_image(real_image, {'EFI/TribootSnap/choice.env': q.env_block(default='ubuntu')})
    assert q.parse_env(q.read_fat_file(real_image, 'EFI/TribootSnap/choice.env'))['default'] == 'ubuntu'
    offline_probe = report_run / 'offline-before-stop'
    offline_probe.mkdir()
    h.write_new(offline_probe / 'capture.json', b'{"qemuStoppedBeforeOfflineAnalysis": false}\n')
    try:
        c.offline_analysis(offline_probe, 1280)
    except c.CaptureFailure as exc:
        assert 'QEMU has stopped' in str(exc)
    else:
        raise AssertionError('Offline pixel analysis accepted a capture without confirmed QEMU exit')
    after_inputs = {path: sha(Path(path)) for path in before_inputs}
    assert before_inputs == after_inputs, 'A read-only dependency changed'
    report = {'status': 'PREPARED_SUITE_STATIC_AND_MOCK_CHECKS_PASSED',
              'finishedAt': datetime.now().astimezone().isoformat(), 'python': sys.executable,
              'compiledScripts': {path.name: sha(path) for path in scripts},
              'mainChoiceByIndex': dict(enumerate(q.MAIN_CHOICES)),
              'toolChoiceByIndex': dict(enumerate(q.TOOLS_CHOICES)), 'persistentDefaultAllowlist': q.CHOICES,
              'matrixCaseCount': len(cases), 'matrix': cases, 'inputHashes': before_inputs,
              'sourceInputsUnchanged': True, 'commands': commands,
              'QEMUExecuted': False, 'candidateEFIExecuted': False, 'GRUBExecuted': False,
              'physicalUEFITest': False, 'hostDrivesExposed': False, 'usbDeviceAccessed': False,
              'outputsOnlyInApprovedTestRoots': True, 'qemuOutputRoot': str(h.TEST_OUTPUT_ROOT)}
    target = report_run / 'report.json'
    h.write_new(target, (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(json.dumps({'status': report['status'], 'matrixCaseCount': len(cases), 'report': str(target)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
