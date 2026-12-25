"""Run isolated RAM-only ALIGN tests and export actual C-compositor screenshots."""
from pathlib import Path
import argparse
import json
import shutil
import struct
import sys
import traceback
import zlib
from align_support import (ROOT, BASE, TOOLS, new_run, snapshot_sources, compiler_environment,
                        command, sha, hashes, utc_now, write_report)

DEFAULT_ASSETS = ROOT / 'artifacts/assets.bin'


def ppm_to_png(ppm):
    data = ppm.read_bytes()
    magic, dimensions, maximum, pixels = data.split(b'\n', 3)
    if magic != b'P6' or maximum != b'255':
        raise ValueError(f'Unexpected C snapshot format: {ppm.name}')
    width, height = map(int, dimensions.split())
    if len(pixels) != width * height * 3:
        raise ValueError(f'Incomplete C snapshot: {ppm.name}')
    def chunk(kind, payload):
        return struct.pack('>I', len(payload)) + kind + payload + struct.pack('>I', zlib.crc32(kind + payload))
    rows = b''.join(b'\0' + pixels[y * width * 3:(y + 1) * width * 3] for y in range(height))
    png = ppm.with_suffix('.png')
    png.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)) +
                    chunk(b'IDAT', zlib.compress(rows, 6)) + chunk(b'IEND', b''))
    return {'ppm': str(ppm), 'ppmSHA256': sha(ppm), 'png': str(png), 'pngSHA256': sha(png),
            'width': width, 'height': height, 'source': 'actual-C-compositor-GOP-RAM-upload',
            'imageProcessing': 'lossless RGB format conversion only'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id')
    parser.add_argument('--assets', type=Path, default=DEFAULT_ASSETS)
    parser.add_argument('--tools', type=Path, default=TOOLS)
    args = parser.parse_args()
    out = new_run('native', args.run_id)
    report = {'status': 'NATIVE_ALIGN_INCOMPLETE', 'startedAt': utc_now(), 'runDirectory': str(out),
              'tests': [], 'screenshots': [], 'physicalUEFITest': False, 'gpuRegistersAccessed': False,
              'usbWritten': False, 'baselineModified': False}
    code = 1
    try:
        report['sourcesSHA256'] = snapshot_sources(out)
        report['baselineSHA256'] = {name: sha(BASE / 'native-tests' / name)
                                    for name in ('render_check.c', 'motion_check.c', 'default_check.c')}
        shutil.copyfile(BASE / 'native-tests/render_check.c', out / 'snapshot/tests/baseline_render_check.c')
        for name in ('align_support.py', 'run_native_align.py', 'invoke_align.ps1'):
            shutil.copyfile(ROOT / 'tests' / name, out / 'snapshot/tests' / name)
        compiler, env = compiler_environment(out, args.tools)
        report.update(compiler=str(compiler), compilerSHA256=sha(compiler), python=sys.executable,
                      pythonVersion=sys.version, utf8Mode=sys.flags.utf8_mode)
        if not args.assets.is_file():
            raise FileNotFoundError(f'Read-only asset fixture missing: {args.assets}')
        fixture = out / 'assets.bin'
        report['assetOriginalPath'] = str(args.assets)
        report['assetSHA256'] = sha(args.assets)
        shutil.copyfile(args.assets, fixture)
        if sha(fixture) != report['assetSHA256']:
            raise RuntimeError('Asset changed during read-only snapshot')
        snapshots = out / 'screenshots'
        snapshots.mkdir()
        specs = [('screen_check', ROOT / 'tests/screen_check.c'),
                 ('default_check', BASE / 'native-tests/default_check.c'),
                 ('motion_check', ROOT / 'tests/motion_check.c'),
                 ('framebuffer_check', ROOT / 'tests/framebuffer_check.c'),
                 ('render_check', ROOT / 'tests/render_check.c'),
                 ('transition_check', ROOT / 'tests/transition_check.c'),
                 ('alignment_check', ROOT / 'tests/alignment_check.c')]
        flags = ['-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-DTRIBOOT_SCREEN_DIAGNOSTICS=1',
                 '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections']
        for name, source in specs:
            test = out / 'snapshot/tests' / (name + '.c')
            shutil.copyfile(source, test)
            binary = out / (name + '.exe')
            item = {'name': name, 'maintenanceSource': str(source), 'testSHA256': sha(test)}
            report['tests'].append(item)
            item['compile'] = command(out, name + '.compile', [compiler, 'cc', *flags, test, '-o', binary], env)
            if item['compile']['passed']:
                arguments = [binary]
                if name == 'render_check':
                    arguments += [fixture, snapshots]
                elif name == 'alignment_check':
                    arguments += [fixture]
                item['execute'] = command(out, name + '.execute', arguments, env)
                item['binarySHA256'] = sha(binary)
            item['passed'] = item['compile']['passed'] and item.get('execute', {}).get('passed', False)
            write_report(out, 'report.json', report)
        # Conversion runs even when the C process failed after exporting earlier snapshots.
        for ppm in sorted(snapshots.glob('*.ppm')):
            report['screenshots'].append(ppm_to_png(ppm))
        report['expectedScreenshotCount'] = 28
        report['screenshotMatrixComplete'] = len(report['screenshots']) == 28
        report['snapshotSHA256'] = hashes(out / 'snapshot')
        report['liveSourcesSHA256After'] = hashes(ROOT / 'src')
        report['liveSourcesMatchSnapshot'] = report['liveSourcesSHA256After'] == report['sourcesSHA256']
        baseline_after = {name: sha(BASE / 'native-tests' / name) for name in report['baselineSHA256']}
        report['baselineUnchanged'] = baseline_after == report['baselineSHA256']
        report['assetUnchanged'] = sha(args.assets) == report['assetSHA256']
        passed = (all(item['passed'] for item in report['tests']) and report['screenshotMatrixComplete'] and
                  report['baselineUnchanged'] and report['assetUnchanged'] and report['liveSourcesMatchSnapshot'])
        report['status'] = 'NATIVE_ALIGN_CHECKS_PASSED' if passed else 'NATIVE_ALIGN_CHECKS_FAILED'
        code = 0 if passed else 1
    except Exception as error:
        report.update(status='NATIVE_ALIGN_RUNNER_ERROR', error=repr(error), traceback=traceback.format_exc())
        print(report['traceback'], flush=True)
    finally:
        report['finishedAt'] = utc_now()
        write_report(out, 'report.json', report)
    return code


if __name__ == '__main__':
    sys.exit(main())
