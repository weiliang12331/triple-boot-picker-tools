"""Read-only audit of retained ALIGN evidence; no tests, firmware, or device access."""
from pathlib import Path
import argparse
import ast
import hashlib
import json
import re
import struct
import zlib

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT.parent / 'gop-screen-r3-20261210'


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def verify(path, digest):
    require(sha(path) == digest, f'Hash mismatch: {path}')


def source_hashes(directory):
    return {p.name: sha(p) for p in sorted(directory.iterdir()) if p.is_file()}


def reconstruct_ppm(path):
    """The exporter uses RGB8 PNG with filter=0, allowing exact P6 reconstruction."""
    data = Path(path).read_bytes()
    require(data[:8] == b'\x89PNG\r\n\x1a\n', 'PNG signature')
    offset, compressed, width, height = 8, bytearray(), 0, 0
    while offset < len(data):
        length = struct.unpack_from('>I', data, offset)[0]
        kind = data[offset + 4:offset + 8]
        payload = data[offset + 8:offset + 8 + length]
        crc = struct.unpack_from('>I', data, offset + 8 + length)[0]
        require(zlib.crc32(kind + payload) == crc, 'PNG CRC')
        if kind == b'IHDR':
            width, height, *formats = struct.unpack('>IIBBBBB', payload)
            require(formats == [8, 2, 0, 0, 0], 'Expected non-interlaced RGB8 PNG')
        elif kind == b'IDAT':
            compressed.extend(payload)
        offset += length + 12
    rows = zlib.decompress(compressed)
    stride = width * 3 + 1
    require(len(rows) == stride * height, 'PNG row count')
    require(all(rows[y * stride] == 0 for y in range(height)), 'Expected lossless filter=0')
    pixels = b''.join(rows[y * stride + 1:(y + 1) * stride] for y in range(height))
    return f'P6\n{width} {height}\n255\n'.encode() + pixels


def audit(local_runs=False):
    summary = load(ROOT / 'preview-summary.json')
    require(summary['status'] == 'ALIGNMENT_PREVIEW_VERIFIED', 'Preview status')
    require(source_hashes(ROOT / 'src') == summary['sourcesSHA256'], 'Current production source')
    require(source_hashes(BASE / 'src') == summary['baselineSourcesSHA256'], 'R3 baseline changed')
    changed = [name for name, digest in summary['sourcesSHA256'].items()
               if digest != summary['baselineSourcesSHA256'][name]]
    require(changed == ['picker.c'], 'Unexpected production changes')
    for name, digest in summary['evidenceSHA256'].items():
        verify(ROOT / 'evidence' / name, digest)
    for name, digest in summary['previewsSHA256'].items():
        verify(ROOT / name, digest)
    reports = {label: load(ROOT / 'evidence' / name) for label, name in
               [('before', 'before-report.json'), ('after', 'after-report.json'), ('build', 'build-report.json')]}
    before, after, build = (reports[label] for label in ('before', 'after', 'build'))
    require(before['status'] == 'NATIVE_ALIGN_CHECKS_FAILED', 'Missing before regression')
    require({t['name'] for t in before['tests'] if not t['passed']} ==
            {'alignment_check', 'render_check'}, 'Unexpected before failure')
    require(after['status'] == 'NATIVE_ALIGN_CHECKS_PASSED' and all(t['passed'] for t in after['tests']), 'Native status')
    require(build['status'] == 'EFI_ALIGN_COMPILED_AND_PE_CHECKED', 'EFI status')
    require(after['sourcesSHA256'] == build['sourcesSHA256'] == summary['sourcesSHA256'], 'Test/build source equality')
    require(before['sourcesSHA256'] == summary['baselineSourcesSHA256'], 'Before source equality')
    for report in reports.values():
        require(report['liveSourcesMatchSnapshot'] and not report['usbWritten'] and
                not report['physicalUEFITest'] and not report['gpuRegistersAccessed'], 'Provenance flags')
    for report in (before, after):
        require(report['assetSHA256'] == summary['assetSHA256'] and report['assetUnchanged'] and
                report['baselineUnchanged'] and report['screenshotMatrixComplete'] and
                len(report['screenshots']) == 28, 'Fixture/matrix contract')
    for item in after['tests']:
        verify(item['maintenanceSource'], item['testSHA256'])
    for name, digest in after['snapshotSHA256'].items():
        path = ROOT / name
        if path.is_file():
            verify(path, digest)
    for name, digest in build['snapshotSHA256'].items():
        path = ROOT / name
        if path.is_file():
            verify(path, digest)
    for label, binary in build['binaries'].items():
        require(binary['passed'] and binary['pe']['passed'] and binary['compile']['returncode'] == 0, 'EFI checks')
        require({k: binary[k] for k in ('bytes', 'sha256', 'passed')} == summary['efi'][label], 'EFI summary')
    render_text = (ROOT / 'evidence/after-render_check.execute.stdout.txt').read_text(encoding='utf-8')
    stats = json.loads(re.search(r'RESULT (\{[^\r\n]+\})', render_text)[1])
    require(stats == summary['render'] and stats['failures'] == 0, 'Render summary')
    alignment = (ROOT / 'evidence/after-alignment_check.execute.stdout.txt').read_text(encoding='utf-8')
    require(alignment.count('offset=(0,0)') == 11 and 'alignment_scales=11 failures=0' in alignment, 'Geometry summary')
    for path in ROOT.rglob('*.py'):
        ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    png_count = 0
    if local_runs:
        for report in reports.values():
            run = Path(report['runDirectory'])
            for name, digest in report['snapshotSHA256'].items():
                verify(run / 'snapshot' / name, digest)
            actions = ([t[action] for t in report['tests'] for action in ('compile', 'execute')]
                       if 'tests' in report else [b['compile'] for b in report['binaries'].values()])
            for action in actions:
                for stream in ('stdout', 'stderr'):
                    verify(action[stream], action[stream + 'SHA256'])
            if 'tests' in report:
                verify(report['assetOriginalPath'], report['assetSHA256'])
                for shot in report['screenshots']:
                    verify(shot['png'], shot['pngSHA256'])
                    ppm = reconstruct_ppm(shot['png'])
                    require(hashlib.sha256(ppm).hexdigest() == shot['ppmSHA256'], 'PNG/P6 pixels differ')
                    if Path(shot['ppm']).exists():
                        verify(shot['ppm'], shot['ppmSHA256'])
                    png_count += 1
            else:
                for binary in report['binaries'].values():
                    verify(binary['path'], binary['sha256'])
    return {'status': 'ALIGN_EVIDENCE_AUDIT_PASSED', 'localRunsAudited': local_runs,
            'sourceFiles': len(summary['sourcesSHA256']), 'productionChangedFiles': changed,
            'evidenceFiles': len(summary['evidenceSHA256']), 'previewFiles': 2,
            'pngPixelRoundTrips': png_count, 'auditScriptSHA256': sha(__file__),
            'previewSummarySHA256': sha(ROOT / 'preview-summary.json'),
            'usbAccessed': False, 'physicalUEFITest': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local-runs', action='store_true', help='Also verify existing local logs, snapshots, EFI, and all 56 PNGs')
    args = parser.parse_args()
    print(json.dumps(audit(args.local_runs), indent=2))
