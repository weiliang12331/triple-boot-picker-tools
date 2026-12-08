#!/usr/bin/env python3
"""Rebuild the frozen application tar, changing only three pinned kit members."""
from pathlib import Path, PurePosixPath
import argparse, copy, hashlib, io, json, os, tarfile

def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--source', required=True)
    p.add_argument('--destination', required=True)
    p.add_argument('--patch-directory', required=True)
    p.add_argument('--report', required=True)
    a = p.parse_args()
    source, dest, patch = Path(a.source), Path(a.destination), Path(a.patch_directory)
    meta = json.loads((patch / 'patch.json').read_text('utf-8'))
    assert source.is_file() and not source.is_symlink()
    assert not dest.exists() and source.resolve() != dest.resolve()
    assert dest.parent.resolve() == source.parent.resolve() or os.name == 'nt'
    assert digest(source) == meta['originalArchiveSHA256'], 'Frozen input archive changed'
    replacements = {}
    for r in meta['replacements']:
        data = (patch / r['file']).read_bytes()
        assert len(data) == r['bytes'] and hashlib.sha256(data).hexdigest() == r['sha256']
        assert r['file'] in ('installer.py', 'manifest.json', 'SHA256SUMS')
        assert r['member'] not in replacements
        replacements[r['member']] = (r, data)
    assert len(replacements) == 3
    seen = set()
    changed = []
    count = 0
    with tarfile.open(source, 'r:') as old, tarfile.open(dest, 'w', format=tarfile.PAX_FORMAT) as new:
        for original in old:
            name = original.name
            assert name not in seen, 'Duplicate archive member'
            seen.add(name)
            rel = PurePosixPath(name)
            assert not rel.is_absolute() and '..' not in rel.parts and '\\' not in name
            assert original.isfile() or original.isdir(), 'Unexpected archive member type'
            member = copy.copy(original)
            member.pax_headers = dict(original.pax_headers)
            if name in replacements:
                r, data = replacements[name]
                before = old.extractfile(original).read()
                assert len(before) == r['originalBytes']
                assert hashlib.sha256(before).hexdigest() == r['originalSHA256']
                member.size = len(data)
                member.pax_headers.pop('size', None)
                new.addfile(member, io.BytesIO(data))
                changed.append(name)
            else:
                new.addfile(member, old.extractfile(original) if original.isfile() else None)
            count += 1
    assert set(changed) == set(replacements)
    assert count == meta['originalMemberCount']
    with dest.open('rb+') as f:
        f.flush()
        os.fsync(f.fileno())
    actual = digest(dest)
    expected = meta.get('patchedArchiveSHA256')
    if expected:
        assert actual == expected, 'Rebuilt tar differs from the reviewed complete archive'
    result = {'originalArchiveSHA256': meta['originalArchiveSHA256'],
              'patchedArchiveSHA256': actual, 'patchedArchiveBytes': dest.stat().st_size,
              'memberCount': count, 'onlyChangedMembers': changed,
              'installerSHA256': next(r['sha256'] for r in meta['replacements'] if r['file'] == 'installer.py')}
    report = Path(a.report)
    assert not report.exists()
    report.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result))

if __name__ == '__main__':
    main()
