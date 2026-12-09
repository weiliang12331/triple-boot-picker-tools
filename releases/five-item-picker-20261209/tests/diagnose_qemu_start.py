"""Bounded paused-QEMU file-open diagnostic; disposable regular test files only."""
from __future__ import annotations
import json, socket, subprocess, sys
from pathlib import Path
sys.dont_write_bytecode = True
import candidate_qemu as q

q.ensure_dependencies()
run = q.make_run('startup-diagnostic', '', None)
report = {'run': str(run), 'status': 'RUNNING', 'EFIExecuted': False,
          'hostDrivesExposed': False, 'rawDisksExposed': False,
          'physicalUEFITest': False, 'networkExposed': False, 'attempts': []}
try:
    # Keep the CPUs stopped. This tests opening private files/QMP, not EFI.
    for variant in ('relative', 'forward-slashes', 'locking-off', 'snapshot'):
        folder = run / variant
        folder.mkdir()
        variables = folder / 'vars.fd'
        variables.write_bytes(q.OVMF_VARS.read_bytes())
        image, receipt = q.make_image(folder, q.staged_baseline())
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        if variant == 'relative':
            varpath, imgpath = variables.name, image.name
        else:
            varpath, imgpath = variables.as_posix(), image.as_posix()
        drive_vars = 'if=pflash,format=raw,unit=1,file=' + varpath
        drive_img = 'if=none,id=stick,format=raw,file=' + imgpath
        if variant == 'locking-off':
            drive_vars += ',file.locking=off'
            drive_img += ',file.locking=off'
        if variant == 'snapshot':
            drive_vars += ',snapshot=on'
            drive_img += ',snapshot=on'
        command = [str(q.QEMU), '-S', '-machine', 'q35,accel=tcg', '-m', '512', '-smp', '1',
                   '-nodefaults', '-device', 'qemu-xhci', '-device', 'usb-kbd',
                   '-device', 'VGA,xres=1280,yres=800,vgamem_mb=64',
                   '-drive', 'if=pflash,format=raw,unit=0,readonly=on,file=' + q.OVMF_CODE.as_posix(),
                   '-drive', drive_vars, '-drive', drive_img, '-device', 'usb-storage,drive=stick,removable=true',
                   '-display', 'none', '-qmp', f'tcp:127.0.0.1:{port},server=on,wait=off',
                   '-net', 'none', '-no-reboot', '-serial', 'file:serial.log']
        entry = {'variant': variant, 'command': command, 'cwd': str(folder), 'image': receipt}
        process = qmp = None
        with (folder / 'stdout.log').open('xb') as out, (folder / 'stderr.log').open('xb') as err:
            try:
                process = subprocess.Popen(command, cwd=folder, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
                qmp = q.QMP(port, process, timeout=8)
                entry['qmpStatus'] = qmp.call('query-status')
                entry['status'] = 'QMP_CONNECTED_CPUS_PAUSED'
            except Exception as exc:
                entry.update(status='FAILED', error=repr(exc))
            finally:
                q.stop_machine(process, qmp)
                entry['returncode'] = process.poll() if process else None
        entry['stderr'] = (folder / 'stderr.log').read_text('utf-8', errors='replace')
        report['attempts'].append(entry)
        print(json.dumps({'variant': variant, 'status': entry['status'], 'stderr': entry['stderr']}, ensure_ascii=False), flush=True)
        if entry['status'] == 'QMP_CONNECTED_CPUS_PAUSED':
            report['status'] = 'QMP_FILE_OPEN_DIAGNOSTIC_PASSED'
            break
    if report['status'] == 'RUNNING':
        report['status'] = 'QMP_FILE_OPEN_DIAGNOSTIC_FAILED'
finally:
    (run / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': report['status'], 'report': str(run / 'report.json')}, ensure_ascii=False), flush=True)
raise SystemExit(0 if report['status'].endswith('_PASSED') else 1)
