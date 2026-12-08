"""Verify all published checksums in the final archive and image source bytes."""
from pathlib import Path
from compression import zstd
import ast, hashlib, json, tarfile
ROOT = Path(__file__).resolve().parent
archive_path = ROOT / 'apps-patched-review.tar'
build = json.loads((ROOT / 'build.json').read_text('utf-8'))
patch = json.loads((ROOT / 'payload/patch.json').read_text('utf-8'))
assert patch['repairID'] == 'web-cookie-20261207-01'
assert {row['file'] for row in patch['replacements']} == {'installer.py', 'manifest.json', 'SHA256SUMS'}
with archive_path.open('rb') as stream:
    assert hashlib.file_digest(stream, 'sha256').hexdigest() == patch['patchedArchiveSHA256'] == build['patchedArchiveSHA256']
prefix = 'Ubuntu三件套离线安装包-20261206/三件套离线安装包/'
with tarfile.open(archive_path, 'r:') as archive:
    members = archive.getmembers()
    assert len(members) == len({member.name for member in members}) == patch['originalMemberCount']
    manifest_bytes = archive.extractfile(prefix + 'manifest.json').read()
    manifest = json.loads(manifest_bytes)
    checksums = archive.extractfile(prefix + 'SHA256SUMS').read().decode('utf-8')
    expected = {row['path']: row['sha256'] for row in manifest['files']}
    for row in manifest['files']:
        member = archive.getmember(prefix + row['path'])
        assert member.isfile() and member.size == row['bytes']
        with archive.extractfile(member) as stream:
            assert hashlib.file_digest(stream, 'sha256').hexdigest() == row['sha256'], row['path']
    expected['manifest.json'] = hashlib.sha256(manifest_bytes).hexdigest()
    actual = dict((name, digest) for digest, name in (line.split('  ', 1) for line in checksums.splitlines()))
    assert actual == expected and len(checksums.splitlines()) == len(actual) == 42
    installer = archive.extractfile(prefix + 'installer.py').read()
    assert installer == (ROOT / 'corrected/installer.py').read_bytes()
    ast.parse(installer)
    assert hashlib.sha256(archive.extractfile(prefix + 'diagnose-native.mjs').read()).hexdigest() == '91d51f17b8e8cfd0726b1e09e7fa167e48bca1f4ab1424a0e7d826a542475b8b'

original = (ROOT.parent / 'maintenance-stage/initrd-original.img').read_bytes()
image = (ROOT / 'payload/initrd-app-repair.img').read_bytes()
assert image.startswith(original) and len(image) == build['imageBytes']
assert hashlib.sha256(image).hexdigest() == build['imageSHA256']
offset = (len(original) + 511) // 512 * 512
cpio = zstd.decompress(image[offset:]); at = 0; embedded = {}
while cpio[at:at + 6] == b'070701':
    fields = [int(cpio[at + 6 + i*8:at + 14 + i*8], 16) for i in range(13)]
    name = cpio[at + 110:at + 110 + fields[11] - 1].decode()
    start = (at + 110 + fields[11] + 3) // 4 * 4
    if name == 'TRAILER!!!':
        break
    embedded[name] = bytes(cpio[start:start + fields[6]])
    at = (start + fields[6] + 3) // 4 * 4
assert embedded['auto/migrate.sh'] == (ROOT / 'repair-applications.sh').read_bytes()
assert b"APP_REPAIR_ID='web-cookie-20261207-01'" in embedded['auto/config.env']
assert ("PATCHED_APPS_SHA256='" + patch['patchedArchiveSHA256'] + "'").encode() in embedded['auto/config.env']
result = {'archiveSHA256': patch['patchedArchiveSHA256'], 'manifestFilesVerified': len(manifest['files']), 'textChecksumEntriesVerified': len(actual), 'allReplacementMembersPinned': True, 'landlockCorrectionRetained': True, 'installerSyntaxPassed': True, 'maintenanceImageOriginalPrefixVerified': True, 'embeddedScriptAndAuthorizationConfigMatch': True, 'imageSHA256': build['imageSHA256'], 'realUbuntuAcceptanceStillRequired': True}
report = ROOT / 'final-archive-verification.json'
assert not report.exists()
report.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
