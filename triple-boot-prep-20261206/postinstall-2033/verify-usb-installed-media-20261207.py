"""Read the inserted Ubuntu USB once; write evidence only to the workspace."""
from __future__ import annotations
import ctypes
from ctypes import wintypes
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
import time
from datetime import datetime
from uuid import uuid4

ROOT = Path('G:/')
EVIDENCE = Path(__file__).resolve().parent / 'boot-final-20261207'
VOLUME_GUID = chr(92) * 2 + '?' + chr(92) + 'Volume{530ffed3-2e7b-4792-af0b-d793b147776c}' + chr(92)

def assert_volume_identity():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    query = kernel.GetVolumeNameForVolumeMountPointW
    query.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
    query.restype = wintypes.BOOL
    buf = ctypes.create_unicode_buffer(256)
    if not query('G:\\', buf, len(buf)):
        raise ctypes.WinError(ctypes.get_last_error())
    if buf.value.casefold() != VOLUME_GUID.casefold():
        raise RuntimeError(f'USB volume identity changed: {buf.value}')


def main():
    assert_volume_identity()
    started = datetime.now().astimezone().isoformat()
    timer = time.monotonic()
    manifest = ROOT / 'md5sum.txt'
    manifest_bytes = manifest.read_bytes()
    rows = []
    seen = set()
    for line_number, line in enumerate(manifest_bytes.decode('utf-8-sig').splitlines(), 1):
        if not line.strip():
            continue
        match = re.fullmatch(r'([0-9a-fA-F]{32}) [ *](.+)', line)
        if not match:
            raise ValueError(f'Unrecognized manifest line {line_number}')
        expected, relative = match.groups()
        rel = PurePosixPath(relative)
        if rel.is_absolute() or '..' in rel.parts or ':' in relative or '\\' in relative:
            raise ValueError(f'Unsafe manifest path at {line_number}')
        normalized = rel.as_posix()
        if normalized.casefold() in seen:
            raise ValueError(f'Duplicate manifest path: {relative}')
        seen.add(normalized.casefold())
        rows.append((normalized, expected.lower()))
    results = []
    byte_count = 0
    for relative, expected in rows:
        path = ROOT.joinpath(*PurePosixPath(relative).parts)
        row = {'path': relative, 'expectedMD5': expected, 'matched': False}
        try:
            with path.open('rb') as stream:
                size = path.stat().st_size
                digest = hashlib.file_digest(stream, 'md5').hexdigest()
            byte_count += size
            row.update(size=size, actualMD5=digest, matched=digest == expected)
        except OSError as exc:
            row['error'] = str(exc)
        results.append(row)
        if len(results) % 100 == 0 or len(results) == len(rows):
            print(json.dumps({'checked': len(results), 'total': len(rows), 'bytesRead': byte_count}, ensure_ascii=False), flush=True)
    assert_volume_identity()
    if manifest.read_bytes() != manifest_bytes:
        raise RuntimeError('Manifest changed during read verification')
    critical = []
    for relative in ('EFI/boot/bootx64.efi', 'EFI/boot/grubx64.efi', 'EFI/boot/mmx64.efi', 'casper/vmlinuz', 'casper/initrd'):
        path = ROOT / relative
        with path.open('rb') as stream:
            header = stream.read(4096)
        row = {'path': relative, 'size': path.stat().st_size, 'headerHex': header[:16].hex()}
        if relative.endswith('.efi'):
            if len(header) < 64 or header[:2] != b'MZ':
                raise RuntimeError(f'Invalid PE loader {relative}')
            pe_offset = int.from_bytes(header[60:64], 'little')
            with path.open('rb') as stream:
                stream.seek(pe_offset)
                pe = stream.read(96)
            if pe[:4] != b'PE\0\0' or int.from_bytes(pe[4:6], 'little') != 0x8664:
                raise RuntimeError(f'Not an x64 PE loader: {relative}')
            row['x64PE'] = True
        critical.append(row)
    failures = [r for r in results if not r['matched']]
    report = {
        'startedAt': started,
        'finishedAt': datetime.now().astimezone().isoformat(),
        'elapsedSeconds': round(time.monotonic() - timer, 3),
        'volumeGuid': VOLUME_GUID,
        'mediaInfo': (ROOT / '.disk/info').read_text(encoding='utf-8').strip(),
        'sourceSystemModified': False,
        'USBWritten': False,
        'manifestSHA256': hashlib.sha256(manifest_bytes).hexdigest(),
        'manifestFileCount': len(rows),
        'bytesRead': byte_count,
        'matchedCount': len(rows) - len(failures),
        'failedCount': len(failures),
        'allManifestFilesMatched': not failures,
        'criticalLoaderStructure': critical,
        'physicalUSBUEFIBootVerified': False,
        'threeSystemMenuPresentOnUSB': False,
        'wholeAcceptancePassed': False,
        'scope': 'Integrity against the manifest already on this USB; this does not establish independent source authenticity or physical UEFI boot.',
        'failures': failures,
        'files': results,
    }
    output = EVIDENCE / f'usb-manifest-verification-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex}.json'
    with output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps({'report': str(output), 'filesChecked': len(rows), 'bytesRead': byte_count, 'matched': len(rows) - len(failures), 'failed': len(failures), 'elapsedSeconds': report['elapsedSeconds'], 'USBWritten': False, 'physicalBootVerified': False}, ensure_ascii=False), flush=True)
    return int(bool(failures))

if __name__ == '__main__':
    sys.exit(main())
