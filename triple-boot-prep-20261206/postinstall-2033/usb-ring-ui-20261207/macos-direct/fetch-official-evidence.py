"""Download only a bounded set of upstream source files for this review."""
from pathlib import Path
import hashlib, json, re, urllib.request

ROOT = Path(__file__).resolve().parent / 'evidence' / 'official'
ROOT.mkdir(parents=True, exist_ok=True)
URL = 'https://github.com/acidanthera/OpenCorePkg/tree/master/Library/OcBootManagementLib'
req = urllib.request.Request(URL, headers={'User-Agent': 'OpenCore-readonly-review/1.0'})
with urllib.request.urlopen(req, timeout=30) as r:
    body = r.read(2_000_001)
if len(body) > 2_000_000:
    raise RuntimeError('Source listing unexpectedly large')
(ROOT / 'tree.html').write_bytes(body)
html = body.decode('utf-8')
commits = re.findall(r'"currentOid":"([0-9a-f]{40})"', html)
if not commits:
    commits = re.findall(r'"commitOid":"([0-9a-f]{40})"', html)
if not commits:
    raise RuntimeError('Could not pin upstream source revision')
commit = commits[0]
paths = sorted(set(re.findall(r'Library/OcBootManagementLib/[A-Za-z0-9_]+\.(?:c|h|inf)', html)))
print(json.dumps({'commit': commit, 'paths': paths}, indent=2))
(ROOT / 'source-listing.json').write_text(json.dumps({'commit': commit, 'paths': paths, 'listingURL': URL}, indent=2), encoding='utf-8')
selected = [
    'Docs/Configuration.tex',
    'Include/Acidanthera/Library/OcBootManagementLib.h',
    'Include/Acidanthera/Library/OcMainLib.h',
    'Library/OcBootManagementLib/BootEntryManagement.c',
    'Library/OcBootManagementLib/DefaultEntryChoice.c',
    'Library/OcBootManagementLib/PolicyManagement.c',
    'Library/OcBootManagementLib/OcBootManagementLib.c',
    'Library/OcBootManagementLib/BootManagementInternal.h',
    'Application/OpenCore/OpenCore.c',
]
records = []
for path in selected:
    url = f'https://raw.githubusercontent.com/acidanthera/OpenCorePkg/{commit}/{path}'
    request = urllib.request.Request(url, headers={'User-Agent': 'OpenCore-readonly-review/1.0'})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = response.read(1_200_001)
    if len(data) > 1_200_000:
        raise RuntimeError(f'Unexpectedly large source: {path}')
    dest = ROOT / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    records.append({'path': path, 'url': url, 'bytes': len(data), 'SHA256': hashlib.sha256(data).hexdigest()})
(ROOT / 'sources.json').write_text(json.dumps({'commit': commit, 'files': records}, indent=2), encoding='utf-8')
print(json.dumps({'commit': commit, 'downloaded': len(records), 'bytes': sum(r['bytes'] for r in records)}, indent=2))
