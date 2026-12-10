"""Build diagnostic=1 and =0 R3 UEFI images in a new isolated ASCII run directory."""
from pathlib import Path
import argparse
import hashlib
import shutil
import struct
import sys
import traceback
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent / 'tests'))
from r3_support import (ROOT, TOOLS, new_run, snapshot_sources, compiler_environment,
                        command, sha, hashes, utc_now, write_report)


def inspect_pe(path):
    data = Path(path).read_bytes()
    if len(data) < 0x100 or data[:2] != b'MZ':
        raise ValueError('Missing DOS MZ header')
    pe = struct.unpack_from('<I', data, 0x3C)[0]
    if pe + 24 > len(data) or data[pe:pe + 4] != b'PE\0\0':
        raise ValueError('Missing or truncated PE signature')
    machine, sections = struct.unpack_from('<HH', data, pe + 4)
    optional_size = struct.unpack_from('<H', data, pe + 20)[0]
    opt = pe + 24
    if machine != 0x8664 or not 0 < sections <= 96 or optional_size < 240 or opt + optional_size > len(data):
        raise ValueError('Expected bounded x86_64 PE32+ image')
    magic = struct.unpack_from('<H', data, opt)[0]
    subsystem = struct.unpack_from('<H', data, opt + 68)[0]
    entry = struct.unpack_from('<I', data, opt + 16)[0]
    image_size = struct.unpack_from('<I', data, opt + 56)[0]
    directories = struct.unpack_from('<I', data, opt + 108)[0]
    if magic != 0x20B or subsystem != 10 or not 0 < entry < image_size or directories < 14:
        raise ValueError('Expected PE32+ EFI application with a valid entry point')
    imports = struct.unpack_from('<II', data, opt + 112 + 8)
    delay_imports = struct.unpack_from('<II', data, opt + 112 + 13 * 8)
    if imports != (0, 0) or delay_imports != (0, 0):
        raise ValueError('Freestanding UEFI image must have no normal or delay imports')
    records = []
    entry_executable = False
    for i in range(sections):
        at = opt + optional_size + i * 40
        if at + 40 > len(data):
            raise ValueError('Truncated section table')
        name = data[at:at + 8].rstrip(b'\0').decode('ascii', errors='strict')
        virtual_size, rva, raw_size, raw_at = struct.unpack_from('<IIII', data, at + 8)
        characteristics = struct.unpack_from('<I', data, at + 36)[0]
        if raw_size and (raw_at > len(data) or raw_size > len(data) - raw_at):
            raise ValueError('Section raw data outside image')
        if rva <= entry < rva + max(virtual_size, raw_size) and characteristics & 0x20000000:
            entry_executable = True
        records.append({'name': name, 'rva': rva, 'virtualBytes': virtual_size, 'rawBytes': raw_size,
                        'rawOffset': raw_at, 'characteristics': characteristics})
    if not entry_executable:
        raise ValueError('Entry point is not in an executable section')
    return {'machine': 'x86_64', 'optionalMagic': hex(magic), 'subsystem': 10,
            'entryRVA': entry, 'imageBytes': image_size, 'importDirectory': imports,
            'delayImportDirectory': delay_imports, 'sections': records, 'passed': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id')
    parser.add_argument('--tools', type=Path, default=TOOLS)
    args = parser.parse_args()
    out = new_run('efi', args.run_id)
    report = {'status': 'EFI_R3_INCOMPLETE', 'startedAt': utc_now(), 'runDirectory': str(out),
              'binaries': {}, 'usbWritten': False, 'physicalUEFITest': False, 'gpuRegistersAccessed': False,
              'disabledBaselineEqualityRequired': False,
              'reason': 'Both R3 variants contain functional corrections; old baseline equality is not an R3 contract.'}
    code = 1
    try:
        report['sourcesSHA256'] = snapshot_sources(out)
        shutil.copyfile(Path(__file__), out / 'snapshot/build_r3.py')
        for name in ('r3_support.py', 'invoke_r3.ps1'):
            shutil.copyfile(ROOT / 'tests' / name, out / 'snapshot/tests' / name)
        compiler, env = compiler_environment(out, args.tools)
        report.update(compiler=str(compiler), compilerSHA256=sha(compiler), python=sys.executable,
                      pythonVersion=sys.version, utf8Mode=sys.flags.utf8_mode)
        flags = ['-std=c11', '-ffreestanding', '-fno-builtin', '-fno-stack-protector', '-mno-red-zone',
                 '-fshort-wchar', '-mno-stack-arg-probe', '-O2', '-Wall', '-Wextra', '-Werror',
                 '-nostdlib', '-Wl,--entry,efi_main']
        for label, define in (('diagnostic', 1), ('disabled', 0)):
            target = out / label
            target.mkdir()
            binary = target / 'Picker.efi'
            item = {'diagnostics': define, 'path': str(binary)}
            report['binaries'][label] = item
            item['compile'] = command(out, label + '.compile',
                [compiler, 'cc', '-target', 'x86_64-uefi', *flags,
                 f'-DTRIBOOT_SCREEN_DIAGNOSTICS={define}', out / 'snapshot/src/picker.c', '-o', binary], env)
            if item['compile']['passed']:
                item.update(bytes=binary.stat().st_size, sha256=sha(binary))
                try:
                    item['pe'] = inspect_pe(binary)
                except Exception as error:
                    item['pe'] = {'passed': False, 'error': repr(error)}
            item['passed'] = item['compile']['passed'] and item.get('pe', {}).get('passed', False)
            write_report(out, 'build-report.json', report)
        report['liveSourcesSHA256After'] = hashes(ROOT / 'src')
        report['liveSourcesMatchSnapshot'] = report['liveSourcesSHA256After'] == report['sourcesSHA256']
        report['snapshotSHA256'] = hashes(out / 'snapshot')
        passed = all(b['passed'] for b in report['binaries'].values()) and report['liveSourcesMatchSnapshot']
        report['status'] = 'EFI_R3_COMPILED_AND_PE_CHECKED' if passed else 'EFI_R3_BUILD_FAILED'
        code = 0 if report['status'] == 'EFI_R3_COMPILED_AND_PE_CHECKED' else 1
    except Exception as error:
        report.update(status='EFI_R3_RUNNER_ERROR', error=repr(error), traceback=traceback.format_exc())
        print(report['traceback'], flush=True)
    finally:
        report['finishedAt'] = utc_now()
        write_report(out, 'build-report.json', report)
    return code


if __name__ == '__main__':
    sys.exit(main())
