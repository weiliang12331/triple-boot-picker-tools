"""Independent readback; prints hashes/statuses only, never platform identity."""
from pathlib import Path
import hashlib, json, plistlib, re

ROOT=Path(__file__).resolve().parent
PAYLOAD=ROOT/'EFI'/'OC-MacDirect'
SOURCE=Path('H:/EFI/OC')
sha=lambda data: hashlib.sha256(data).hexdigest()
manifest=json.loads((ROOT/'manifest.json').read_text(encoding='utf-8'))
original=plistlib.loads((SOURCE/'config.plist').read_bytes())
candidate=plistlib.loads((PAYLOAD/'config.plist').read_bytes())
fail=[]
for file in manifest['files']:
    path=ROOT/file['path']
    if not path.is_file() or path.stat().st_size != file['bytes'] or sha(path.read_bytes()) != file['SHA256']:
        fail.append('manifest-file:'+file['path'])
expected=set(f['path'] for f in manifest['files'])
actual=set(p.relative_to(ROOT).as_posix() for p in PAYLOAD.rglob('*') if p.is_file())
if expected != actual: fail.append('manifest-exact-file-set')
refs=[]
for entry in candidate['ACPI']['Add']:
    if entry['Enabled']: refs.append(('ACPI',entry['Path']))
for entry in candidate['UEFI']['Drivers']:
    if entry['Enabled']: refs.append(('Drivers',entry['Path']))
for entry in candidate['Kernel']['Add']:
    if entry['Enabled']:
        bundle='Kexts/'+entry['BundlePath']
        for key in ('PlistPath','ExecutablePath'):
            if entry[key]: refs.append((bundle,entry[key]))
for folder,name in refs:
    path=PAYLOAD/folder/Path(name.replace('\\','/'))
    if not path.is_file(): fail.append('missing-enabled-reference:'+folder+'/'+name)
protected=['ACPI','Booter','DeviceProperties','Kernel','NVRAM','PlatformInfo','UEFI']
if not all(original[s]==candidate[s] for s in protected): fail.append('protected-sections')
if candidate['Misc']['Boot']['LauncherOption'] != 'Disabled': fail.append('LauncherOption')
if any(t['Enabled'] for t in candidate['Misc']['Tools']): fail.append('enabled-tool')
if candidate['Misc']['Entries'] or candidate['Misc']['BlessOverride']: fail.append('custom-os-entry')
before=json.loads((ROOT/'source-protected-before.json').read_text(encoding='utf-8'))
after=json.loads((ROOT/'source-protected-after.json').read_text(encoding='utf-8'))
if before != after: fail.append('source-before-after')
for file in before['files']:
    path=SOURCE/file['path']
    if not path.is_file() or path.stat().st_size != file['bytes'] or sha(path.read_bytes()) != file['SHA256']:
        fail.append('source-live-recheck:'+file['path'])
# Ensure sensitive platform identifiers have not leaked into machine-generated reports.
identities=[]
for subsection in original['PlatformInfo'].values():
    if isinstance(subsection,dict):
        for key,value in subsection.items():
            if any(t in key.lower() for t in ('serial','mlb','systemuuid')) and isinstance(value,str) and value:
                identities.append(value)
report_files=['manifest.json','config-whitelist-diff.json','copy-readback.json','source-protected-before.json','source-protected-after.json','SCAN-POLICY-EVIDENCE.md','ocvalidate-source.txt','ocvalidate-candidate.txt']
for name in report_files:
    text=(ROOT/name).read_text(encoding='utf-8')
    if any(value in text for value in identities): fail.append('identity-leak-in-report:'+name)
result={'passed':not fail,'manifestFileCount':len(manifest['files']),'allManifestHashesRechecked':not any(x.startswith('manifest') for x in fail),'allEnabledConfigurationFileReferencesPresent':not any(x.startswith('missing-enabled') for x in fail),'enabledFileReferencesChecked':len(refs),'protectedSectionsStillIdentical':not any(x.startswith('protected') for x in fail),'sourceProtectedLiveRecheckPassed':not any(x.startswith('source') for x in fail),'reportsNoPlatformIdentityLeak':not any(x.startswith('identity-leak') for x in fail),'evidenceDocumentSHA256':sha((ROOT/'SCAN-POLICY-EVIDENCE.md').read_bytes()),'manifestSHA256':sha((ROOT/'manifest.json').read_bytes()),'failures':fail,'runtimeMacBootVerified':False}
(ROOT/'final-readback.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
if fail: raise SystemExit(1)
