"""Read-only final consistency and released-file check. Writes no files or devices."""
from pathlib import Path
import hashlib,json,zipfile
ROOT=Path(__file__).resolve().parent
assert ROOT.name=='usb-ring-ui-20261208-default-candidate'
OLD=ROOT.parent/'usb-ring-ui-20261207'
def sha(data):return hashlib.sha256(data).hexdigest()
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
receipt=load(ROOT/'package-receipt.json'); manifest=load(ROOT/'candidate-manifest.json')
archive=Path(receipt['archive'])
assert archive.parent==ROOT and archive.is_file()
assert archive.stat().st_size==receipt['bytes'] and sha(archive.read_bytes())==receipt['sha256']
assert sha((ROOT/'candidate-manifest.json').read_bytes())==receipt['manifestSHA256']
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert len(z.namelist())==receipt['files']==len(manifest['files'])+1
    assert z.read('candidate-manifest.json')==(ROOT/'candidate-manifest.json').read_bytes()
    for row in manifest['files']:
        current=(ROOT/row['path']).read_bytes()
        assert len(current)==row['bytes'] and sha(current)==row['sha256'],row['path']
        assert z.read(row['path'])==current,row['path']
release=load(OLD/'release-manifest.json')
for row in release['files']:
    data=(OLD/'stage'/row['path']).read_bytes()
    assert len(data)==row['bytes'] and sha(data)==row['SHA256'],row['path']
old_build=load(OLD/'build-report.json')
for name,digest in old_build['sourcesSHA256'].items():
    assert sha((OLD/'src'/name).read_bytes())==digest,name
build=load(ROOT/'build-report.json'); native=load(ROOT/'native-tests/report.json'); review=load(ROOT/'review/review.json')
sources={p.name:sha(p.read_bytes()) for p in (ROOT/'src').glob('*') if p.is_file()}
assert sources==build['sourcesSHA256']==native['sourcesSHA256']==review['sourcesSHA256']==manifest['sourcesSHA256']
assert sha((ROOT/'stage/EFI/TribootRing/Picker.efi').read_bytes())==build['binarySHA256']==manifest['binarySHA256']
assert (ROOT/'build/Picker.efi').read_bytes()==(ROOT/'stage/EFI/TribootRing/Picker.efi').read_bytes()
assert sha((ROOT/'stage/boot/grub/grub.cfg').read_bytes())==manifest['grubSHA256']==review['grubSHA256']
assert native['cases']==49
print(json.dumps({'status':'FINAL_ARCHIVE_AND_RELEASE_UNCHANGED_VERIFIED','archiveSHA256':receipt['sha256'],'candidateFilesVerified':len(manifest['files']),'releasedStageFilesVerified':len(release['files']),'releasedSourcesVerified':len(old_build['sourcesSHA256']),'candidateBinarySHA256':manifest['binarySHA256'],'sourceBuildNativeTestMatch':True,'USBWritten':False,'physicalUEFITest':False},indent=2))
