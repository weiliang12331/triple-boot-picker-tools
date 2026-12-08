"""Publish only the validated kit fixes with exact prior-state checks and backups."""
from pathlib import Path
import hashlib, json, shutil
ROOT = Path(__file__).resolve().parent
HOST = ROOT.parent
DESKTOP = Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件\三件套离线安装包')
BUNDLE = HOST.parent / 'continuation-1850/software/bundle'
report = json.loads((ROOT / 'final-archive-verification.json').read_text('utf-8'))
assert report['manifestFilesVerified'] == 41 and report['textChecksumEntriesVerified'] == 42
backup = ROOT / 'delivery-before-fixes'
assert not backup.exists()
backup.mkdir()
results = []
for label, folder in [('desktop', DESKTOP), ('workspace-source', BUNDLE)]:
    assert folder.is_dir() and not folder.is_symlink()
    prior = json.loads((folder / 'manifest.json').read_text('utf-8'))
    assert next(row for row in prior['files'] if row['path'] == 'installer.py')['sha256'] == '493f77880fd928957547eda2bf80702cef2ed464f47310bb8bec48694a744472'
    assert hashlib.sha256((folder / 'installer.py').read_bytes()).hexdigest() == '493f77880fd928957547eda2bf80702cef2ed464f47310bb8bec48694a744472'
    original_dir = backup / label
    original_dir.mkdir()
    for name in ['installer.py', 'manifest.json', 'SHA256SUMS', 'diagnose-native.mjs']:
        target = folder / name
        assert target.is_file() and not target.is_symlink()
        shutil.copy2(target, original_dir / name)
    replacements = {name: ROOT / 'corrected' / name for name in ['installer.py', 'manifest.json', 'SHA256SUMS']}
    replacements['diagnose-native.mjs'] = HOST / 'app-retry-20261206/payload/diagnose-native.mjs'
    for name, source in replacements.items():
        (folder / name).write_bytes(source.read_bytes())
        assert (folder / name).read_bytes() == source.read_bytes()
    manifest = json.loads((folder / 'manifest.json').read_text('utf-8'))
    for row in manifest['files']:
        path = folder / row['path']
        with path.open('rb') as stream:
            assert path.stat().st_size == row['bytes'] and hashlib.file_digest(stream, 'sha256').hexdigest() == row['sha256'], row['path']
    for line in (folder / 'SHA256SUMS').read_text('utf-8').splitlines():
        expected, name = line.split('  ', 1)
        with (folder / name).open('rb') as stream:
            assert hashlib.file_digest(stream, 'sha256').hexdigest() == expected
    results.append({'kit': label, 'filesReadbackVerified': 41, 'textChecksumsVerified': 42})
output = ROOT / 'delivery-sync.json'
assert not output.exists()
output.write_text(json.dumps({'backupDirectory': str(backup), 'kits': results}, indent=2) + '\n', encoding='utf-8')
print(output.read_text('utf-8'))
