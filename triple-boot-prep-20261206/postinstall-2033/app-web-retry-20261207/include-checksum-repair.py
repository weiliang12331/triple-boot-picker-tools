"""Keep the kit's manual checksum list consistent with its runtime manifest."""
from pathlib import Path
import ast, hashlib, json, shutil, tarfile
ROOT = Path(__file__).resolve().parent
HOST = ROOT.parent
SOURCE = HOST / 'app-retry-20261206/apps-patched-review.tar'
PREFIX = 'Ubuntu三件套离线安装包-20261206/三件套离线安装包/'
assert ROOT == (HOST / 'app-web-retry-20261207').resolve()
assert not (ROOT / 'build-before-checksums').exists()
assert not Path('H:/EFI/triboot-auto/app-web-retry').exists(), 'Already deployed; inspect instead'
with SOURCE.open('rb') as f:
    assert hashlib.file_digest(f, 'sha256').hexdigest() == '27511e2f3739f8147b37a0fdb9c9a8809e18e81ecac6b257ac339ed2fc187560'
with tarfile.open(SOURCE, 'r:') as archive:
    old_sums = archive.extractfile(PREFIX + 'SHA256SUMS').read()
assert not (ROOT / 'original/SHA256SUMS').exists()
(ROOT / 'original/SHA256SUMS').write_bytes(old_sums)
manifest = json.loads((ROOT / 'corrected/manifest.json').read_text('utf-8'))
expected = {row['path']: row['sha256'] for row in manifest['files']}
expected['manifest.json'] = hashlib.sha256((ROOT / 'corrected/manifest.json').read_bytes()).hexdigest()
seen = []
for line in old_sums.decode('utf-8').splitlines():
    _before, name = line.split('  ', 1)
    assert name in expected and name not in seen
    seen.append(name)
assert set(seen) == set(expected)
new_sums = ''.join(expected[name] + '  ' + name + '\n' for name in seen).encode('utf-8')
assert new_sums != old_sums
(ROOT / 'corrected/SHA256SUMS').write_bytes(new_sums)

# Preserve every prior local review output rather than overwrite its evidence.
retired = ROOT / 'build-before-checksums'
retired.mkdir()
for name in ['payload', 'build.json', 'archive-build-review.json', 'apps-patched-review.tar']:
    source = (ROOT / name).resolve()
    target = (retired / name).resolve()
    assert source.parent == ROOT and target.parent == retired and source.exists() and not target.exists()
    shutil.move(str(source), str(target))

helper_path = ROOT / 'rebuild-apps-archive.py'
helper = helper_path.read_text('utf-8')
assert helper.count("('installer.py', 'manifest.json')") == 1
helper = helper.replace("('installer.py', 'manifest.json')", "('installer.py', 'manifest.json', 'SHA256SUMS')")
assert helper.count('assert len(replacements) == 2') == 1
helper = helper.replace('assert len(replacements) == 2', 'assert len(replacements) == 3')
helper = helper.replace('changing only two pinned kit members', 'changing only three pinned kit members')
ast.parse(helper)
(retired / 'rebuild-apps-archive.py').write_bytes(helper_path.read_bytes())
helper_path.write_text(helper, encoding='utf-8', newline='\n')

repair_path = ROOT / 'repair-applications.sh'
repair = repair_path.read_text('utf-8')
assert repair.count('patch.json installer.py manifest.json;') == 1
repair = repair.replace('patch.json installer.py manifest.json;', 'patch.json installer.py manifest.json SHA256SUMS;')
assert repair.count('"onlyInstallerAndManifestChanged":true') == 1
repair = repair.replace('"onlyInstallerAndManifestChanged":true', '"onlyInstallerManifestAndChecksumsChanged":true')
(retired / 'repair-applications.sh').write_bytes(repair_path.read_bytes())
repair_path.write_text(repair, encoding='utf-8', newline='\n')

preparer_path = HOST / 'prepare-web-retry.py'
preparer = preparer_path.read_text('utf-8')
for old, new in [
    ("{'installer.py', 'manifest.json', 'patch.json', 'rebuild-apps-archive.py', 'normal-grub.cfg'}", "{'installer.py', 'manifest.json', 'SHA256SUMS', 'patch.json', 'rebuild-apps-archive.py', 'normal-grub.cfg'}"),
    ("for name in ['installer.py', 'manifest.json']:", "for name in ['installer.py', 'manifest.json', 'SHA256SUMS']:"),
]:
    assert preparer.count(old) == 1
    preparer = preparer.replace(old, new)
ast.parse(preparer)
(retired / 'prepare-web-retry.py').write_bytes(preparer_path.read_bytes())
preparer_path.write_text(preparer, encoding='utf-8', newline='\n')

continuation_path = HOST / 'Continue-AutoMigration.ps1'
continuation = continuation_path.read_text('utf-8-sig')
assert continuation.count('$proof.onlyInstallerAndManifestChanged') == 1
continuation = continuation.replace('$proof.onlyInstallerAndManifestChanged', '$proof.onlyInstallerManifestAndChecksumsChanged')
(retired / 'Continue-AutoMigration.ps1').write_bytes(continuation_path.read_bytes())
continuation_path.write_text(continuation, encoding='utf-8', newline='\n')
result = {'checksumEntries': len(seen), 'stagedChecksumListConsistent': True, 'changedMembers': ['installer.py', 'manifest.json', 'SHA256SUMS'], 'previousBuildPreservedAt': str(retired), 'deployed': False, 'armed': False}
(ROOT / 'checksum-consistency.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
