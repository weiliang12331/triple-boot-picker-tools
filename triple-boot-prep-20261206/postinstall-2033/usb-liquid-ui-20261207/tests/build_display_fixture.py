"""Compile two isolated synthetic-EDID EFI fixtures; never launch or access a disk.

Outputs are test inputs only, under fixture-build. The harness must place the
fixture at EFI/BOOT/BOOTX64.EFI and the original shim at ORIGINALX64.EFI with its
original grubx64.efi/mmx64.efi siblings in a disposable FAT image. No production
source or stage file is changed. No QEMU, NVRAM, or device access occurs here.
"""
from __future__ import annotations
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

sys.dont_write_bytecode = True
L = Path(__file__).resolve().parents[1]
R = L.parent
SOURCE = L / 'tests/display_fixture.c'
HEADER = L / 'src/efi_min.h'
ZIG = R / 'usb-motion-ui-20261207/tools/zig-x86_64-windows-0.14.1/zig.exe'
OUT = L / 'fixture-build'
PROFILES = ((1280, 800), (1920, 1080))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def put(path, data):
    require(path.is_relative_to(OUT) and path.resolve().is_relative_to(OUT.resolve()), 'Output path escaped fixture-build')
    with path.open('xb') as handle:
        require(handle.write(data) == len(data), 'Short fixture output write')
        handle.flush()
        os.fsync(handle.fileno())
    require(path.read_bytes() == data, 'Fixture output readback differs')


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def make_edid(w, h):
    if (w, h) == (1280, 800):
        hb, vb, hf, hs, vf, vs, clock, mmw, mmh = 400, 31, 72, 128, 3, 6, 8350, 340, 210
    else:
        require((w, h) == (1920, 1080), 'Unsupported profile')
        hb, vb, hf, hs, vf, vs, clock, mmw, mmh = 280, 45, 88, 44, 4, 5, 14850, 510, 287
    e = bytearray(128)
    e[:8] = bytes((0, 255, 255, 255, 255, 255, 255, 0))
    e[8:12] = bytes((0x52, 0x74, w & 255, w >> 8))
    e[12] = 1
    e[16:25] = bytes((1, 36, 1, 4, 0x80, (mmw + 5) // 10, (mmh + 5) // 10, 120, 0x0a))
    e[25:35] = bytes.fromhex('ee91a3544c99260f5054')
    e[38:54] = bytes((1,)) * 16
    d = bytearray(18)
    d[0:2] = struct.pack('<H', clock)
    d[2:8] = bytes((w & 255, hb & 255, (w >> 8) << 4 | hb >> 8,
                    h & 255, vb & 255, (h >> 8) << 4 | vb >> 8))
    d[8:12] = bytes((hf & 255, hs & 255, vf << 4 | vs,
                     (hf >> 8) << 6 | (hs >> 8) << 4 | (vf >> 4) << 2 | vs >> 4))
    d[12:15] = bytes((mmw & 255, mmh & 255, (mmw >> 8) << 4 | mmh >> 8))
    d[17] = 0x1a if w == 1280 else 0x1e
    e[54:72] = d
    e[75] = 0xfc
    e[77:90] = b'TBUI FIXTURE\n'
    e[93] = e[111] = 0x10
    e[127] = -sum(e[:127]) & 255
    actual_w = e[56] + ((e[58] & 0xf0) << 4)
    actual_h = e[59] + ((e[61] & 0xf0) << 4)
    require(len(e) == 128 and sum(e) % 256 == 0 and (actual_w, actual_h) == (w, h),
            'Generated EDID checksum/DTD dimensions differ')
    require(struct.unpack_from('<H', e, 54)[0] > 0 and e[24] & 2, 'Preferred DTD/pixel clock absent')
    return bytes(e)


def pe_details(data):
    require(data[:2] == b'MZ' and len(data) >= 256, 'Not an EFI PE')
    pe = struct.unpack_from('<I', data, 0x3c)[0]
    require(pe + 24 + 128 <= len(data), 'Truncated PE header')
    optional = pe + 24
    require(data[pe:pe + 4] == b'PE\0\0' and struct.unpack_from('<H', data, pe + 4)[0] == 0x8664,
            'Unexpected PE signature/machine')
    require(struct.unpack_from('<H', data, optional)[0] == 0x20b, 'Expected PE32+')
    subsystem = struct.unpack_from('<H', data, optional + 68)[0]
    imports = struct.unpack_from('<II', data, optional + 120)
    require(subsystem == 10 and imports == (0, 0), 'Expected standalone EFI application without external imports')
    return {'machine': 'AMD64', 'optionalHeader': 'PE32+', 'subsystem': subsystem, 'externalImports': False}


def main():
    require(SOURCE.is_file() and HEADER.is_file() and ZIG.is_file(), 'Fixture source/header/compiler missing')
    require(not OUT.is_symlink() and not (OUT.exists() and OUT.is_junction()), 'Reparse fixture output rejected')
    OUT.mkdir(exist_ok=True)
    # Refuse replay or partially populated variant directories; inspect before rebuilding.
    for w, h in PROFILES:
        require(not (OUT / f'{w}x{h}').exists(), 'Fixture profile already attempted; inspect rather than replay')
    source_sha, header_sha = sha(SOURCE.read_bytes()), sha(HEADER.read_bytes())
    builder_sha = sha(Path(__file__).read_bytes())
    env = os.environ.copy()
    for key, folder in (('ZIG_GLOBAL_CACHE_DIR', 'zig-global-cache'),
                         ('ZIG_LOCAL_CACHE_DIR', 'zig-local-cache'), ('TEMP', 'compiler-tmp'), ('TMP', 'compiler-tmp')):
        directory = OUT / folder
        directory.mkdir(exist_ok=True)
        env[key] = str(directory)
    reports = []
    for w, h in PROFILES:
        folder = OUT / f'{w}x{h}'
        folder.mkdir()
        edid = make_edid(w, h)
        put(folder / 'synthetic-edid.bin', edid)
        binary = folder / 'BOOTX64.EFI'
        cmd = [str(ZIG), 'cc', '-target', 'x86_64-uefi', '-std=c11', '-ffreestanding',
               '-fno-builtin', '-fno-stack-protector', '-mno-red-zone', '-fshort-wchar',
               '-mno-stack-arg-probe', '-O2', '-Wall', '-Wextra', '-Werror', '-nostdlib',
               '-Wl,--entry,efi_main', f'-DFIXTURE_WIDTH={w}', f'-DFIXTURE_HEIGHT={h}', str(SOURCE), '-o', str(binary)]
        subprocess.run(cmd, check=True, env=env)
        require(sha(SOURCE.read_bytes()) == source_sha and sha(HEADER.read_bytes()) == header_sha
                and sha(Path(__file__).read_bytes()) == builder_sha, 'Fixture compile inputs changed')
        data = binary.read_bytes()
        details = pe_details(data)
        record = {'builtAt': datetime.now().astimezone().isoformat(),
                  'status': 'SYNTHETIC_EDID_FIXTURE_COMPILED_NOT_EXECUTED',
                  'syntheticEDID': True, 'requestedResolution': [w, h], 'compileCommand': cmd,
                  'source': str(SOURCE), 'sourceSHA256': source_sha,
                  'header': str(HEADER), 'headerSHA256': header_sha,
                  'builder': str(Path(__file__).resolve()), 'builderSHA256': builder_sha,
                  'binary': str(binary), 'binaryBytes': len(data), 'binarySHA256': sha(data),
                  'edidInput': str(folder / 'synthetic-edid.bin'), 'edidBytes': len(edid), 'edidSHA256': sha(edid),
                  'edidOrigin': 'Synthetic EDID 1.4 preferred DTD generated from compile profile; not physical EDID',
                  'edidRuntimeReadbackNotYetObserved': True, 'EDIDChecksumPassed': True,
                  'warningsAsErrors': True, 'optimization': 'O2', **details,
                  'installedProtocol': 'EFI_EDID_ACTIVE_PROTOCOL', 'existingActiveBehavior': 'refuse_without_override',
                  'GOPModeEnumerationOrMethodsModified': False, 'targetModeMustReallyExist': True,
                  'childPathOnOwnDevice': '\\EFI\\BOOT\\ORIGINALX64.EFI',
                  'requiredImageLayout': 'Fixture BOOTX64.EFI; original shim ORIGINALX64.EFI with original grubx64.efi/mmx64.efi siblings',
                  'executionPerformed': False, 'QEMULaunched': False, 'physicalUEFITest': False,
                  'physicalEDIDObserved': False, 'USBWritten': False, 'productionStageModified': False,
                  'NVRAMModified': False, 'restartRequested': False}
        put(folder / 'fixture-build-report.json', encoded(record))
        reports.append(record)
    combined = {'createdAt': datetime.now().astimezone().isoformat(),
                'status': 'TWO_SYNTHETIC_EDID_FIXTURES_COMPILED_NOT_EXECUTED',
                'syntheticEDID': True, 'variants': reports, 'physicalUEFITest': False,
                'executionPerformed': False, 'productionStageModified': False}
    put(OUT / 'fixture-build-report.json', encoded(combined))
    print(json.dumps(combined, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
