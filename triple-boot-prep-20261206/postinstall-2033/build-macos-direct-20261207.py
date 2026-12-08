"""Build workspace-only, full OpenCore MacDirect candidate. Never deploy or touch NVRAM.
The fixed source and validation tool are read-only. All writes are confined to
usb-ring-ui-20261207/macos-direct. Refuses an existing payload, hash drift, links,
non-whitelisted config changes, incomplete copies or validation failures.
"""
from pathlib import Path
import copy
import hashlib
import json
import plistlib
import re
import shutil
import subprocess
from datetime import datetime, timezone

R = Path(__file__).resolve().parent
OUT = R / 'usb-ring-ui-20261207' / 'macos-direct'
DEST = OUT / 'EFI' / 'OC-MacDirect'
SOURCE = Path('H:/EFI/OC')
VALIDATOR = Path('D:/Administrator/MyDocuments/ChatGPT/黑苹果/检查备份-20261129-150330/校验工具/ocvalidate-1.0.9-matched.exe')
EXPECTED_CONFIG = 'c145ff43c580e320d9b9b48852022829b906c8251327ebbf8695fb53ca8cc7db'
EXPECTED_OC = '298be0bf72b6a97900c18334f2fe17f454409aff240ecbd6d0bb6710a5923f74'
EXPECTED_VALIDATOR = 'a7cc577a8a83d5cee05071925d89897a3cf6a17e477caa8d49d2f1ca5f1a7b98'
SOURCE_COMMIT = '1a97812d7572739c64f9b0fb0c09763ce3d50746'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dump(name, value):
    path = OUT / name
    assert path.is_relative_to(OUT)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def inventory(root):
    files, directories = [], []
    for path in sorted(root.rglob('*'), key=lambda p: p.relative_to(root).as_posix().casefold()):
        if path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
            raise RuntimeError('Refusing source/destination link: ' + str(path))
        rel = path.relative_to(root).as_posix()
        if path.is_dir():
            directories.append(rel)
        elif path.is_file():
            data = path.read_bytes()
            files.append({'path': rel, 'bytes': len(data), 'SHA256': sha(data)})
        else:
            raise RuntimeError('Unexpected filesystem object')
    canonical = json.dumps({'files': files, 'directories': directories}, separators=(',', ':'), ensure_ascii=True).encode('ascii')
    return {'rootSHA256': sha(canonical), 'fileCount': len(files), 'totalBytes': sum(f['bytes'] for f in files), 'directories': directories, 'files': files}


def replace_key(data, key, old, new):
    pat = rb'(<key>' + key.encode('ascii') + rb'</key>\s*)' + re.escape(old)
    out, count = re.subn(pat, lambda m: m.group(1) + new, data)
    if count != 1:
        raise RuntimeError('Expected unique original value for ' + key)
    return out


def diff(a, b, path=()):
    if type(a) is not type(b):
        return [{'path': '/'.join(map(str, path)), 'before': a, 'after': b}]
    if isinstance(a, dict):
        if list(a) != list(b):
            raise RuntimeError('Configuration keys/order changed')
        return [d for key in a for d in diff(a[key], b[key], path + (key,))]
    if isinstance(a, list):
        if len(a) != len(b):
            raise RuntimeError('Configuration array length changed')
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in diff(x, y, path + (i,))]
    return [] if a == b else [{'path': '/'.join(map(str, path)), 'before': a, 'after': b}]


def validate(config, log_name):
    result = subprocess.run([str(VALIDATOR), str(config)], capture_output=True, timeout=30)
    output = (result.stdout + result.stderr).decode('utf-8', errors='replace')
    (OUT / log_name).write_text(output, encoding='utf-8')
    if result.returncode != 0 or 'No issues found' not in output or '1.0.9' not in output:
        raise RuntimeError('Matched ocvalidate failed: ' + log_name)
    return {'returnCode': result.returncode, 'passed': True, 'version': '1.0.9', 'outputFile': log_name, 'outputSHA256': sha((OUT / log_name).read_bytes())}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if DEST.exists():
        raise RuntimeError('Refusing to overwrite existing payload; review before rebuilding')
    if SOURCE.resolve().drive.upper() != 'H:':
        raise RuntimeError('Unexpected source')
    if not DEST.resolve().is_relative_to(OUT.resolve()):
        raise RuntimeError('Unsafe output')
    original_bytes = (SOURCE / 'config.plist').read_bytes()
    if sha(original_bytes) != EXPECTED_CONFIG or sha((SOURCE / 'OpenCore.efi').read_bytes()) != EXPECTED_OC:
        raise RuntimeError('Protected source hash drift')
    if sha(VALIDATOR.read_bytes()) != EXPECTED_VALIDATOR:
        raise RuntimeError('Validator hash drift')
    original = plistlib.loads(original_bytes)
    if original['Misc']['Boot']['LauncherOption'] != 'Disabled':
        raise RuntimeError('Launcher must remain Disabled')
    if original['Misc']['Entries'] or original['Misc']['BlessOverride']:
        raise RuntimeError('Unexpected custom OS entry/bless override requires new review')
    expected = copy.deepcopy(original)
    edits = {
        'HideAuxiliary': (b'<false/>', b'<true/>', True),
        'ShowPicker': (b'<true/>', b'<false/>', False),
        'Timeout': (b'<integer>5</integer>', b'<integer>0</integer>', 0),
    }
    candidate_bytes = original_bytes
    for key, (old, new, val) in edits.items():
        candidate_bytes = replace_key(candidate_bytes, key, old, new)
        expected['Misc']['Boot'][key] = val
    candidate_bytes = replace_key(candidate_bytes, 'ScanPolicy', b'<integer>0</integer>', b'<integer>524547</integer>')
    expected['Misc']['Security']['ScanPolicy'] = 524547
    candidate_bytes = replace_key(candidate_bytes, 'AllowSetDefault', b'<true/>', b'<false/>')
    expected['Misc']['Security']['AllowSetDefault'] = False
    tools_pattern = rb'(<key>Tools</key>\s*<array>)(.*?)(</array>)'
    found = list(re.finditer(tools_pattern, candidate_bytes, re.S))
    if len(found) != 1:
        raise RuntimeError('Expected unique Tools array')
    tools = found[0]
    tools_data, disabled = re.subn(rb'(<key>Enabled</key>\s*)<true/>', rb'\g<1><false/>', tools.group(2))
    if disabled != sum(bool(t['Enabled']) for t in original['Misc']['Tools']):
        raise RuntimeError('Tool patch mismatch')
    candidate_bytes = candidate_bytes[:tools.start(2)] + tools_data + candidate_bytes[tools.end(2):]
    for tool in expected['Misc']['Tools']:
        tool['Enabled'] = False
    candidate = plistlib.loads(candidate_bytes)
    if candidate != expected:
        raise RuntimeError('Candidate is not the exact allowlisted semantic result')
    changes = diff(original, candidate)
    allowed = {'Misc/Boot/HideAuxiliary', 'Misc/Boot/ShowPicker', 'Misc/Boot/Timeout', 'Misc/Security/ScanPolicy', 'Misc/Security/AllowSetDefault'}
    allowed.update('Misc/Tools/' + str(i) + '/Enabled' for i, t in enumerate(original['Misc']['Tools']) if t['Enabled'])
    if {d['path'] for d in changes} != allowed:
        raise RuntimeError('Diff does not equal whitelist')
    # The two values below are only written to the full production config, never reports.
    # No original/candidate config or platform identity is printed or included in logs.
    before = inventory(SOURCE)
    dump('source-protected-before.json', before)
    source_validation = validate(SOURCE / 'config.plist', 'ocvalidate-source.txt')
    shutil.copytree(SOURCE, DEST, copy_function=shutil.copy2)
    copied = inventory(DEST)
    if copied != before:
        raise RuntimeError('Full-copy readback failed')
    dump('copy-readback.json', {'passed': True, 'comparedFileCount': before['fileCount'], 'comparedTotalBytes': before['totalBytes'], 'sourceRootSHA256': before['rootSHA256'], 'copyRootSHA256BeforeConfigEdit': copied['rootSHA256'], 'includesEmptyDirectories': True})
    (DEST / 'config.plist').write_bytes(candidate_bytes)
    if (DEST / 'config.plist').read_bytes() != candidate_bytes:
        raise RuntimeError('Candidate config readback failed')
    candidate_validation = validate(DEST / 'config.plist', 'ocvalidate-candidate.txt')
    final = inventory(DEST)
    after = inventory(SOURCE)
    dump('source-protected-after.json', after)
    if before != after:
        raise RuntimeError('Protected source changed during build')
    if before['directories'] != final['directories']:
        raise RuntimeError('Directory copy mismatch')
    bmap = {f['path']: f for f in before['files']}
    fmap = {f['path']: f for f in final['files']}
    if set(bmap) != set(fmap):
        raise RuntimeError('File path copy mismatch')
    changed_files = [p for p in bmap if bmap[p] != fmap[p]]
    if changed_files != ['config.plist']:
        raise RuntimeError('Non-config payload was modified')
    protected = ['ACPI', 'Booter', 'DeviceProperties', 'Kernel', 'NVRAM', 'PlatformInfo', 'UEFI']
    if any(original[k] != candidate[k] for k in protected):
        raise RuntimeError('Compatibility section modified')
    dump('config-whitelist-diff.json', {'passed': True, 'exactSemanticChangeCount': len(changes), 'changes': changes, 'bytePreservation': 'Original XML retained except seven scalar substitutions', 'protectedSectionsIdentical': protected, 'LauncherOption': 'Disabled', 'ToolsDisabledCount': disabled, 'ResetNvramEntryDriverPreserved': True, 'originalSHA256': EXPECTED_CONFIG, 'candidateSHA256': sha(candidate_bytes), 'identityValuesIncludedInReport': False})
    result = {
        'schemaVersion': 1, 'createdAtUTC': datetime.now(timezone.utc).isoformat(),
        'status': 'STATIC_VALIDATED_PENDING_USB_SCAN_AND_MACOS_BOOT',
        'workspacePayloadRoot': 'EFI/OC-MacDirect',
        'intendedUSBPath': 'EFI/OC-MacDirect',
        'OpenCoreVersion': '1.0.9 Debug (DBG-109-2026-10-31 from existing physical log)',
        'OpenCoreSHA256': EXPECTED_OC, 'configSHA': sha(candidate_bytes), 'configSHA256': sha(candidate_bytes),
        'fileCount': final['fileCount'], 'totalBytes': final['totalBytes'],
        'directories': ['EFI/OC-MacDirect/' + d for d in final['directories']],
        'files': [dict(f, path='EFI/OC-MacDirect/' + f['path']) for f in final['files']],
        'payloadRootSHA256': final['rootSHA256'],
        'sourceProtectedBeforeAfter': {'passed': True, 'before': before['rootSHA256'], 'after': after['rootSHA256'], 'protectedConfigBeforeAfter': EXPECTED_CONFIG, 'protectedOpenCoreBeforeAfter': EXPECTED_OC, 'fileCount': before['fileCount'], 'reports': ['source-protected-before.json', 'source-protected-after.json']},
        'copyReadback': {'passed': True, 'allOriginalFilesByteIdenticalBeforeWhitelistedConfigEdits': True, 'onlyDifferentPayloadFileAfterEdits': 'config.plist'},
        'configWhitelistDiff': 'config-whitelist-diff.json',
        'ocvalidatepassed': True,
        'ocvalidate': {'validatorSHA256': EXPECTED_VALIDATOR, 'source': source_validation, 'candidate': candidate_validation},
        'scanverification': {'officialSourceCommit': SOURCE_COMMIT, 'declaredSourceVersion': '1.0.9', 'document': 'SCAN-POLICY-EVIDENCE.md', 'sourceManifest': 'evidence/official/sources.json', 'predefinedDiskBootOptionsFiltered': True, 'hiddenPickerLazyScanFiltered': True, 'ScanPolicy': 524547, 'ScanPolicyHex': '0x00080103', 'restriction': 'Filesystem/device categories: APFS + NVMe, not PARTUUID or a single APFS volume', 'physicalUSBScanVerified': False, 'binarySourceCommitProvenanceProven': False},
        'runtimeMacBootVerified': False,
        'qemuProductionBinaryTest': {'performed': False, 'reason': 'No-host-disk QEMU cannot demonstrate the APFS target; production candidate remains unmodified and physical scan acceptance remains mandatory.'},
        'unchanged': {'compatibilitySections': protected, 'LauncherOption': 'Disabled', 'bootArgsAndVerboseModePreserved': True, 'SecureBootModelPreserved': True, 'allOriginalFilesCopied': True},
        'actions': {'workspaceOnly': True, 'wroteG': False, 'wroteH': False, 'wroteE': False, 'changedBCD': False, 'changedHostNVRAM': False, 'rebooted': False, 'wroteUIOrStage': False},
        'limitations': ['No actual USB scan or macOS boot has been run.', 'APFS+NVMe is not a volume UUID whitelist; additional APFS installations require revalidation.', 'Firmware classification of NVMe/APFS must be verified on hardware.', 'Existing ResetNvramEntry driver remains, but hidden auxiliary entry is not an automatic default.', 'LauncherOption Disabled and AllowSetDefault false reduce picker/launcher writes; this is not a claim that running OpenCore makes zero NVRAM writes, since original NVRAM behavior is preserved.', 'Upstream source declares 1.0.9 but exact compile-commit provenance of the retained physical Debug binary is not established.']
    }
    dump('manifest.json', result)
    print(json.dumps({'status': result['status'], 'payload': str(DEST), 'files': result['fileCount'], 'bytes': result['totalBytes'], 'configSHA256': result['configSHA256'], 'OpenCoreSHA256': EXPECTED_OC, 'ocvalidatepassed': True, 'copyReadbackPassed': True, 'sourceProtectedBeforeAfterPassed': True, 'exactConfigChangeCount': len(changes), 'manifest': str(OUT / 'manifest.json')}, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    main()
