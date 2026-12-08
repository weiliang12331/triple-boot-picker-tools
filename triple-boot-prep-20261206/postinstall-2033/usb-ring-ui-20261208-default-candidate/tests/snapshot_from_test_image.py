"""Extract only GRUB/shim/static-theme fixtures from an existing local FAT test image.

No USB volumes, raw disks, OS payloads or original scripts are used. Source image
is opened read-only. All extracted outputs stay inside this candidate's tests.
"""
from __future__ import annotations
import argparse
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import re
import struct
import sys
sys.dont_write_bytecode = True
TESTS = Path(__file__).absolute().parent
spec = importlib.util.spec_from_file_location('isolated_fixture_helper', TESTS / 'isolated_default_test.py')
h = importlib.util.module_from_spec(spec)
exec(compile((TESTS / 'isolated_default_test.py').read_bytes(), str(TESTS / 'isolated_default_test.py'), 'exec'), h.__dict__)
LOADER_HASHES = {
    'EFI/boot/bootx64.efi': '4c89145e958cf592a6f16552eadf112ef2c1c525e2435c2761e6a99fa88188b3',
    'EFI/boot/grubx64.efi': 'dc505a15c1bd97878eede212a052a1bfb2f610176a5401a3679877c536fdcd62',
    'EFI/boot/mmx64.efi': '5f9fc41db3dfe3b581fc20cae696af82c5ca21e96071ec9c4c28ee4a15f989d8',
}

class ImageDirectory:
    """Bounded FAT32 directory enumeration; file payload reads use reviewed helper."""
    def __init__(self, path):
        self.path = h.safe_path(path)
        self.stream = self.path.open('rb')
        boot = self.stream.read(512)
        bps = struct.unpack_from('<H', boot, 11)[0]
        spc = boot[13]
        reserved = struct.unpack_from('<H', boot, 14)[0]
        nfats = boot[16]
        sectors = struct.unpack_from('<I', boot, 32)[0]
        fatsize = struct.unpack_from('<I', boot, 36)[0]
        self.root = struct.unpack_from('<I', boot, 44)[0]
        if bps != 512 or spc != 1 or nfats != 2 or not 32 <= reserved <= 128 or not 1 <= fatsize <= 4096 or sectors * 512 != self.path.stat().st_size:
            raise ValueError('Expected a bounded local test FAT32 image')
        self.data_start = reserved + nfats * fatsize
        self.stream.seek(reserved * 512)
        self.fat = self.stream.read(fatsize * 512)
        self.max_cluster = min(len(self.fat) // 4, sectors-self.data_start+2)
    def close(self):
        self.stream.close()
    def chain(self, cluster):
        data = bytearray()
        seen = set()
        while 2 <= cluster < 0x0ffffff8:
            if cluster in seen or cluster >= self.max_cluster or len(seen) > 8192:
                raise ValueError('Invalid/oversized FAT directory chain')
            seen.add(cluster)
            self.stream.seek((self.data_start + cluster-2) * 512)
            data += self.stream.read(512)
            cluster = struct.unpack_from('<I', self.fat, cluster*4)[0] & 0x0fffffff
        return data
    def entries(self, cluster):
        pending = {}
        result = []
        for offset in range(0, len(raw := self.chain(cluster)), 32):
            e = raw[offset:offset+32]
            if e[0] == 0:
                break
            if e[0] == 0xe5:
                pending = {}
                continue
            if e[11] == 0x0f:
                pending[e[0] & 31] = struct.unpack('<5H', e[1:11]) + struct.unpack('<6H', e[14:26]) + struct.unpack('<2H', e[28:32])
                continue
            if pending:
                units = [u for key in sorted(pending) for u in pending[key] if u not in (0, 0xffff)]
                name = struct.pack('<' + 'H'*len(units), *units).decode('utf-16le')
                pending = {}
            else:
                stem, ext = e[:8].decode('ascii').rstrip(), e[8:11].decode('ascii').rstrip()
                name = stem + ('.' + ext if ext else '')
            if name in ('.', '..') or e[11] & 8:
                continue
            if not re.fullmatch(r'[A-Za-z0-9_+ .-]+', name) or name.startswith('.'):
                raise ValueError('Unsafe test fixture image entry name')
            child = (struct.unpack_from('<H', e, 20)[0] << 16) | struct.unpack_from('<H', e, 26)[0]
            result.append({'name': name, 'cluster': child, 'directory': bool(e[11] & 16), 'size': struct.unpack_from('<I', e, 28)[0]})
        return result
    def directory(self, relative):
        cluster = self.root
        for name in Path(relative).parts:
            matches = [e for e in self.entries(cluster) if e['name'].casefold() == name.casefold() and e['directory']]
            if len(matches) != 1:
                raise FileNotFoundError(relative)
            cluster = matches[0]['cluster']
        return cluster
    def files(self, relative, depth=0):
        if depth > 8:
            raise ValueError('Fixture directory nesting exceeds limit')
        for e in self.entries(self.directory(relative)):
            child = relative + '/' + e['name']
            if e['directory']:
                yield from self.files(child, depth+1)
            else:
                if e['size'] > 8*1024*1024:
                    raise ValueError('Fixture file exceeds expected size')
                yield child

def main():
    h.check_location()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, required=True, help='Existing project-local isolated-fat32.img only, never a drive')
    args = parser.parse_args()
    source = h.safe_path(args.image)
    if source.suffix.lower() != '.img' or source.stat().st_size != 128*1024*1024:
        raise ValueError('Only the existing 128MiB local FAT test-image format is supported')
    before = h.sha(source.read_bytes())
    fat = h.load_fat_helper()
    reader = ImageDirectory(source)
    payload = {}
    try:
        for relative, digest in LOADER_HASHES.items():
            data = fat.read_file(source, relative)
            if h.sha(data) != digest:
                raise ValueError('Snapshot loader does not match the reviewed original report: ' + relative)
            payload[relative] = data
        for relative in reader.files('boot/grub/x86_64-efi'):
            if Path(relative).suffix.lower() in ('.mod', '.lst'):
                payload[relative] = fat.read_file(source, relative)
        try:
            for relative in reader.files('boot/grub/themes'):
                payload[relative] = fat.read_file(source, relative)
        except FileNotFoundError:
            pass
    finally:
        reader.close()
    if len(payload) < 100:
        raise ValueError('Incomplete original GRUB module snapshot')
    run = h.new_run('local-loader-snapshot')
    root = h.safe_path(run / 'loader-root', output=True, directory=True, must_exist=False)
    root.mkdir()
    rows = []
    for relative, data in sorted(payload.items()):
        path = h.safe_path(root / relative, output=True, must_exist=False)
        path.parent.mkdir(parents=True, exist_ok=True)
        h.write_new(path, data)
        rows.append({'path': relative, 'bytes': len(data), 'sha256': h.sha(data)})
    if h.sha(source.read_bytes()) != before:
        raise RuntimeError('Original local image changed while extracting')
    report = {'status': 'LOCAL_GRUB_FIXTURE_EXTRACTED_NO_EFI_EXECUTED', 'sourceImage': str(source),
              'sourceImageSHA256': before, 'loaderRoot': str(root), 'files': rows,
              'sourceReadOnly': True, 'hostDriveReads': False, 'originalModified': False,
              'physicalUEFITest': False, 'QEMUExecuted': False, 'finishedAt': datetime.now().astimezone().isoformat()}
    h.write_new(run / 'report.json', (json.dumps(report, ensure_ascii=False, indent=2)+'\n').encode())
    print(json.dumps({'status': report['status'], 'loaderRoot': str(root), 'files': len(rows), 'report': str(run / 'report.json')}))

if __name__ == '__main__':
    main()
