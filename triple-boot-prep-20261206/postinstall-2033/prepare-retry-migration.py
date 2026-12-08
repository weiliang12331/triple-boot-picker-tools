"""Preflight and explicitly arm a reviewed pre-copy migration retry.

Default mode is read-only. --arm makes local evidence copies, atomically creates
ARMED on the reviewed ESP, and removes only this job's exact RUNNING marker.
The caller remains responsible for advancing state and scheduling a restart.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UPDATE_SCRIPT = ROOT / 'update-retry-maintenance.py'
BACKUP_DIR = ROOT / 'migration-backup'
EXPECTED_BACKUPS = {
    'installed-ubuntu-before-migration': {
        'sourceDevice': r'\\.\PhysicalDrive1', 'sourceOffset': 941429358592,
        'sourceBytes': 82778783744, 'physicalDiskGUID': None,
    },
    'reserved-150GiB-before-migration': {
        'sourceDevice': r'\\.\PhysicalDrive1', 'sourceOffset': 755774070784,
        'sourceBytes': 161061273600, 'physicalDiskGUID': None,
    },
    'shared-esp-before-migration': {
        'sourceDevice': r'\\.\PhysicalDrive0', 'sourceOffset': 20480,
        'sourceBytes': 4089446400, 'physicalDiskGUID': 'YMTC_DISK_GUID',
    },
    'new-ubuntu-esp-before-migration': {
        'sourceDevice': r'\\.\PhysicalDrive1', 'sourceOffset': 940302139392,
        'sourceBytes': 1127219200, 'physicalDiskGUID': 'HYV_DISK_GUID',
    },
    'F-before-space-restoration': {
        'sourceDevice': r'\\.\PhysicalDrive1', 'sourceOffset': 916835344384,
        'sourceBytes': 23466082304, 'physicalDiskGUID': 'HYV_DISK_GUID',
    },
}
FAILURE_MARKER = 'Requested utility `sha256sum` does not match executable name'
COPY_MARKER = 'Copying the complete installed Ubuntu'
ARMED_TEMP_PREFIX = 'ARMED.retry-arm-'


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def read_json(path: Path) -> dict:
    require(path.is_file(), f'Required proof file is missing: {path.name}')
    with path.open('r', encoding='utf-8-sig') as stream:
        value = json.load(stream)
    require(isinstance(value, dict), f'Expected a JSON object: {path.name}')
    return value


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def valid_sha256(value: object) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def load_update_module():
    spec = importlib.util.spec_from_file_location('update_retry_maintenance', UPDATE_SCRIPT)
    require(spec is not None and spec.loader is not None, 'Unable to load update-retry-maintenance.py')
    module = importlib.util.module_from_spec(spec)
    old_bytecode_setting = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = old_bytecode_setting
    return module


def compare_backup_proofs(update, hash_archives: bool) -> dict:
    retry_path = ROOT / 'retry-backup-content-verification.json'
    # Do not hash multi-gigabyte archives until a complete, five-record retry
    # verification report has been read and its shape and metadata checked.
    retry = read_json(retry_path)
    require(retry.get('allBackupsReadbackVerified') is True, 'Retry backup report lacks full readback verification')
    require(retry.get('allCompressedArchivesRehashed') is True, 'Retry backup report lacks full archive rehash verification')
    records = retry.get('records')
    require(isinstance(records, list) and len(records) == 5, 'Retry backup report must contain exactly five records')
    retry_by_name = {}
    for row in records:
        require(isinstance(row, dict), 'Retry backup report contains a malformed record')
        name = row.get('name')
        require(name in EXPECTED_BACKUPS and name not in retry_by_name, 'Retry backup report has an unexpected or duplicate backup name')
        retry_by_name[name] = row
    require(set(retry_by_name) == set(EXPECTED_BACKUPS), 'Retry backup report does not cover the exact five reviewed backups')

    original_by_name = {}
    primary = read_json(BACKUP_DIR / 'backup-verification.json')
    extra = read_json(BACKUP_DIR / 'extra-backup-verification.json')
    require(primary.get('allBackupsReadbackVerified') is True, 'Primary backup proof is incomplete')
    require(primary.get('physicalDiskGuid') == update.CFG['HYV_DISK_GUID'], 'Primary backup disk identity differs from migration config')
    require(extra.get('allBackupsReadbackVerified') is True, 'Extra backup proof is incomplete')
    for proof in (primary, extra):
        rows = proof.get('records')
        require(isinstance(rows, list), 'Original backup proof has no records list')
        for row in rows:
            require(isinstance(row, dict), 'Original backup proof contains a malformed record')
            name = row.get('name')
            require(name in EXPECTED_BACKUPS and name not in original_by_name, 'Original backup proofs have an unexpected or duplicate name')
            expected = EXPECTED_BACKUPS[name]
            require(row.get('sourceDevice') == expected['sourceDevice'], f'Backup source device mismatch: {name}')
            require(row.get('sourceOffset') == expected['sourceOffset'], f'Backup source offset mismatch: {name}')
            require(row.get('sourceBytes') == expected['sourceBytes'], f'Backup source size mismatch: {name}')
            require(row.get('decompressedReadbackVerified') is True and row.get('sourceReadOnly') is True, f'Original backup proof is incomplete: {name}')
            disk_key = expected['physicalDiskGUID']
            if disk_key is not None:
                require(row.get('physicalDiskGUID') == update.CFG[disk_key], f'Backup disk GUID mismatch: {name}')
            original_by_name[name] = row
    require(set(original_by_name) == set(EXPECTED_BACKUPS), 'Original backup proofs do not cover the exact five reviewed backups')

    for name, original in original_by_name.items():
        row = retry_by_name[name]
        expected = EXPECTED_BACKUPS[name]
        for key in ('sourceDevice', 'sourceOffset', 'sourceBytes', 'archiveBytes', 'rawSHA256', 'decompressedReadbackVerified'):
            require(row.get(key) == original.get(key), f'Retry backup metadata differs from original proof: {name} ({key})')
        require(row.get('sourceDevice') == expected['sourceDevice'] and row.get('sourceOffset') == expected['sourceOffset'] and row.get('sourceBytes') == expected['sourceBytes'], f'Retry backup identity mismatch: {name}')
        if expected['physicalDiskGUID'] is not None:
            require(row.get('physicalDiskGUID') == original.get('physicalDiskGUID') == update.CFG[expected['physicalDiskGUID']], f'Retry backup disk GUID mismatch: {name}')
        require(row.get('decompressedReadbackVerified') is True and row.get('sourceReadOnly') is True, f'Retry backup was not readback verified read-only: {name}')
        require(valid_sha256(row.get('rawSHA256')), f'Original raw backup SHA256 is invalid: {name}')
        if name == 'installed-ubuntu-before-migration':
            require(row['rawSHA256'] == update.CFG['SOURCE_RAW_SHA256'], 'Ubuntu backup raw SHA256 differs from migration config')
        require(valid_sha256(row.get('archiveSHA256')), f'Retry backup report has no valid archive SHA256: {name}')
        require(isinstance(row.get('archiveMtimeNs'), int), f'Retry backup report lacks archive timestamp metadata: {name}')
        require(isinstance(row.get('reverifiedAt'), str) and row['reverifiedAt'], f'Retry backup report lacks reverify time: {name}')
        expected_path = (BACKUP_DIR / f'{name}.img.zst').resolve()
        require(Path(original['path']).resolve() == expected_path, f'Original backup path mismatch: {name}')
        require(Path(row.get('path', '')).resolve() == expected_path, f'Retry backup path mismatch: {name}')
        require(isinstance(original.get('archiveBytes'), int) and original['archiveBytes'] > 0, f'Original backup size is invalid: {name}')
        require(row.get('archiveBytes') == original['archiveBytes'], f'Retry archive size differs from original proof: {name}')
        archive = expected_path
        require(archive.is_file(), f'Backup archive is missing: {name}')
        before = archive.stat()
        require(before.st_size == row['archiveBytes'] == original['archiveBytes'], f'Backup archive size changed: {name}')
        require(before.st_mtime_ns == row['archiveMtimeNs'], f'Backup archive timestamp changed since reverify: {name}')
        if hash_archives:
            actual = sha256_file(archive)
            after = archive.stat()
            require((before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns), f'Backup archive changed while hashing: {name}')
            require(actual.lower() == row['archiveSHA256'].lower(), f'Backup archive SHA256 changed: {name}')
    return retry


def check_state_and_log(update) -> tuple[bytes, bytes, bytes]:
    auto = update.AUTO
    armed = auto / 'ARMED'
    require(not armed.exists(), 'ARMED already exists; inspect current retry state')
    require(not list(auto.glob(ARMED_TEMP_PREFIX + '*.tmp')), 'An interrupted ARMED temporary file exists; inspect it before retrying')

    state_path = auto / 'state.json'
    log_path = auto / 'migration.log'
    running_path = auto / 'RUNNING'
    state_bytes = state_path.read_bytes()
    state = json.loads(state_bytes.decode('utf-8-sig'))
    require(state.get('token') == update.CFG['TOKEN'] and state.get('rootUUID') == update.CFG['TARGET_FS_UUID'], 'Old state token or target UUID mismatch')
    require(state.get('phase') == 'FAILED', 'Only the exact failed pre-copy state may be retried')
    log_bytes = log_path.read_bytes()
    log = log_bytes.decode('utf-8')
    require(FAILURE_MARKER in log, 'Migration log lacks the known sha256sum pre-copy failure')
    require(COPY_MARKER not in log, 'Migration log shows copying began; retry arming is forbidden')
    running_bytes = running_path.read_bytes()
    expected_running = (update.CFG['TOKEN'] + '\n').encode('ascii')
    require(running_bytes == expected_running, 'RUNNING marker is not the exact migration token')
    require(running_path.is_file(), 'RUNNING marker is not a regular file')
    return state_bytes, log_bytes, running_bytes


def check_grub_hook(update) -> str:
    path = update.ESP / 'EFI/ubuntu/grub.cfg'
    text = path.read_text('utf-8-sig')
    lines = text.replace('\r\n', '\n').replace('\r', '\n').splitlines()
    expected = [
        '# One-time automatic migration; unarmed jobs fall through to the original menu.',
        f"search --no-floppy --fs-uuid --set=triboot_auto_esp {update.CFG['ESP_UUID']}",
        'if [ -f ($triboot_auto_esp)/EFI/triboot-auto/ARMED ]; then',
        '    configfile ($triboot_auto_esp)/EFI/triboot-auto/maintenance.cfg',
        'fi',
    ]
    require(lines[:len(expected)] == expected, 'Required parent action: shared EFI grub.cfg must retain the exact ARMED hook and configured ESP UUID')
    return sha256_file(path)


def check_protected_efi(update) -> None:
    rows = json.loads((ROOT / 'protected-before.json').read_text('utf-8-sig'))
    require(isinstance(rows, list), 'Protected EFI baseline is malformed')
    for relative in ('EFI/Microsoft/Boot/bootmgfw.efi', 'EFI/OC/OpenCore.efi', 'EFI/OC/config.plist'):
        matches = [row for row in rows if row.get('Path', '').replace('\\', '/').lower() == ('H:/' + relative).lower()]
        require(len(matches) == 1 and matches[0].get('Algorithm', '').upper() == 'SHA256', f'Protected EFI baseline is missing or ambiguous: {relative}')
        require(sha256_file(update.ESP / relative).lower() == matches[0]['Hash'].lower(), f'Protected EFI hash changed: {relative}')


def check_deployment(update) -> tuple[dict, dict, list[tuple[str, str]], dict]:
    initial = read_json(ROOT / 'automatic-payload-deployment.json')
    deployed = read_json(ROOT / 'retry-maintenance-deployment.json')
    require(initial.get('autoDirectory', '').replace('/', '\\').rstrip('\\').casefold() == r'h:\efi\triboot-auto', 'Initial payload deployment report targets an unexpected directory')
    require(initial.get('allStagedFilesReadbackVerified') is True, 'Initial payload deployment was not fully readback verified')
    require(initial.get('partitionDataModified') is False and initial.get('bootSequenceChanged') is False and initial.get('nativeMigrationExecuted') is False, 'Initial deployment report does not prove a safe staged deployment')
    require(deployed.get('deployed') is True, 'Reviewed retry maintenance update has not been deployed')
    require(deployed.get('partitionsUnchanged') is True and deployed.get('allLiveManifestHashesReadbackVerified') is True, 'Retry deployment report lacks readback proof')
    require(deployed.get('armed') is False and deployed.get('restartRequested') is False, 'Retry deployment report records arming or a restart')

    build, script_sha = update.validate_embedded_script()
    require(build.get('targetFSUUID') == update.CFG['TARGET_FS_UUID'], 'Build validation target UUID differs from migration config')
    require(deployed.get('newMaintenanceImageSHA256', '').lower() == build.get('maintenanceInitrdSHA256', '').lower(), 'Retry deployment report image hash differs from the validated build')
    require(deployed.get('embeddedMigrationScriptSHA256', '').lower() == script_sha.lower(), 'Retry deployment report script hash differs from the validated embedded script')

    live_rows = update.manifest_entries()
    live = {}
    for expected_hash, relative in live_rows:
        require(valid_sha256(expected_hash), f'Payload manifest contains an invalid SHA256: {relative}')
        require(relative not in live, f'Payload manifest contains a duplicate path: {relative}')
        live[relative] = expected_hash.lower()
    replacements = {'initrd-auto.img': update.STAGE / 'initrd-auto.img', 'maintenance.cfg': update.STAGE / 'maintenance.cfg'}
    replacements.update({'payload/' + path.relative_to(update.STAGE / 'payload').as_posix(): path for path in (update.STAGE / 'payload').rglob('*') if path.is_file()})
    require(set(live).issuperset(replacements), 'Live payload manifest omits a staged replacement')
    pending = []
    for relative, source in replacements.items():
        require(relative in live, f'Staged replacement is not manifested: {relative}')
        expected_hash = sha256_file(source)
        if sha256_file(update.AUTO / relative) != expected_hash:
            pending.append(relative)
    require(not pending, 'Pending retry deployment changes remain: ' + ', '.join(sorted(pending)))
    require(live.get('initrd-auto.img') == build['maintenanceInitrdSHA256'].lower(), 'Live payload manifest does not name the validated new image hash')

    baseline_rows = initial.get('files')
    require(isinstance(baseline_rows, list) and baseline_rows, 'Initial deployment report has no file hash rows')
    baseline = {}
    for row in baseline_rows:
        require(isinstance(row, dict), 'Initial deployment report contains a malformed file row')
        relative = row.get('path')
        require(isinstance(relative, str) and relative and relative not in baseline, 'Initial deployment report has an invalid or duplicate path')
        require(valid_sha256(row.get('sha256')) and isinstance(row.get('bytes'), int), f'Initial deployment report has invalid file metadata: {relative}')
        baseline[relative] = row
    require(set(baseline) == set(live), 'Initial deployment and live manifest file sets differ')
    actual_changes = set()
    for relative, row in baseline.items():
        path = update.AUTO / relative
        info = path.stat()
        if info.st_size != row['bytes'] or live[relative] != row['sha256'].lower():
            actual_changes.add(relative)
    reported_changes = deployed.get('changes')
    require(isinstance(reported_changes, list) and all(isinstance(x, str) for x in reported_changes), 'Retry deployment report has a malformed changes list')
    require(len(reported_changes) == len(set(reported_changes)), 'Retry deployment report repeats a changed path')
    require(set(reported_changes) == actual_changes, 'Retry deployment report does not exactly match the files changed since initial deployment')
    require('initrd-auto.img' in actual_changes, 'Validated new maintenance image was not part of the deployed retry update')
    return initial, deployed, live_rows, build


def preflight(hash_archives: bool) -> dict:
    update = load_update_module()
    update.validate_unchanged_partitions()
    state_bytes, log_bytes, running_bytes = check_state_and_log(update)
    backups = compare_backup_proofs(update, hash_archives)
    check_protected_efi(update)
    grub_sha = check_grub_hook(update)
    initial, deployed, live_rows, build = check_deployment(update)

    guarded_paths = [
        ROOT / 'automatic-payload-deployment.json', ROOT / 'retry-maintenance-deployment.json',
        ROOT / 'automatic-migration-build-validation.json', ROOT / 'retry-backup-content-verification.json',
        ROOT / 'migration-backup' / 'backup-verification.json', ROOT / 'migration-backup' / 'extra-backup-verification.json',
        ROOT / 'protected-before.json', update.AUTO / 'payload.sha256', update.AUTO / 'state.json',
        update.AUTO / 'migration.log', update.AUTO / 'RUNNING', update.ESP / 'EFI/ubuntu/grub.cfg',
    ]
    guard = {str(path): sha256_file(path) for path in guarded_paths}
    guard['state-bytes'] = sha256_bytes(state_bytes)
    guard['log-bytes'] = sha256_bytes(log_bytes)
    guard['running-bytes'] = sha256_bytes(running_bytes)
    guard['grub-sha256'] = grub_sha
    return {
        'update': update, 'guard': guard, 'backupReport': backups,
        'initialDeployment': initial, 'retryDeployment': deployed,
        'manifestEntries': live_rows, 'build': build,
    }


def create_local_backup(update, state_bytes: bytes, log_bytes: bytes, running_bytes: bytes) -> Path:
    while True:
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        destination = ROOT / f'retry-arm-backup-{stamp}-{uuid.uuid4().hex[:8]}'
        try:
            destination.mkdir()
            break
        except FileExistsError:
            continue
    sources = {
        'state.json': (update.AUTO / 'state.json', state_bytes),
        'migration.log': (update.AUTO / 'migration.log', log_bytes),
        'RUNNING': (update.AUTO / 'RUNNING', running_bytes),
    }
    records = []
    for name, (source, expected_bytes) in sources.items():
        target = destination / name
        shutil.copy2(source, target)
        copied = target.read_bytes()
        require(copied == expected_bytes, f'Retry arm backup copy differs from source: {name}')
        records.append({'name': name, 'bytes': len(copied), 'sha256': sha256_bytes(copied)})
    (destination / 'backup-verification.json').write_text(
        json.dumps({'createdAt': datetime.now().astimezone().isoformat(), 'files': records}, indent=2),
        encoding='utf-8', newline='\n',
    )
    return destination


def atomically_create_armed(update, running_sha: str) -> None:
    armed = update.AUTO / 'ARMED'
    running = update.AUTO / 'RUNNING'
    token_bytes = (update.CFG['TOKEN'] + '\n').encode('ascii')
    temporary = update.AUTO / (ARMED_TEMP_PREFIX + uuid.uuid4().hex + '.tmp')
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(token_bytes)
            stream.flush()
            os.fsync(stream.fileno())
        require(not armed.exists(), 'ARMED appeared after preflight; refusing to overwrite it')
        # Same-directory rename is atomic on the Windows ESP and refuses an existing destination.
        os.rename(temporary, armed)
    except Exception:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    armed_created = True
    try:
        require(armed.read_bytes() == token_bytes, 'New ARMED token failed readback')
        require(running.is_file() and sha256_file(running) == running_sha, 'RUNNING changed after preflight; refusing to remove it')
        running.unlink()
        require(not running.exists(), 'Exact RUNNING marker could not be removed')
    except Exception:
        if armed_created and armed.is_file() and armed.read_bytes() == token_bytes:
            armed.unlink()
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description='Read-only preflight or explicit retry arming for the reviewed pre-copy failure')
    parser.add_argument('--arm', action='store_true', help='after every preflight passes, back up old state/log/RUNNING, create ARMED, and remove RUNNING')
    args = parser.parse_args()
    try:
        first = preflight(hash_archives=True)
        update = first['update']
        if not args.arm:
            print(json.dumps({'ok': True, 'armed': False, 'restartRequested': False, 'message': 'Retry preflight passed; no files were changed.'}, indent=2))
            return 0
        require(os.name == 'nt', '--arm is supported only on Windows')
        state_bytes, log_bytes, running_bytes = check_state_and_log(update)
        backup = create_local_backup(update, state_bytes, log_bytes, running_bytes)
        # Recheck every precondition and all ordinary hashes after making the local evidence copy.
        # Archive SHA256s were already checked above; their size/time metadata is checked again.
        second = preflight(hash_archives=False)
        require(first['guard'] == second['guard'], 'Preflight inputs changed while preparing the retry arm; refusing to arm')
        require(sha256_bytes(state_bytes) == first['guard']['state-bytes'], 'Failed state changed during retry arm backup')
        require(sha256_bytes(log_bytes) == first['guard']['log-bytes'], 'Failure log changed during retry arm backup')
        require(sha256_bytes(running_bytes) == first['guard']['running-bytes'], 'RUNNING marker changed during retry arm backup')
        atomically_create_armed(update, first['guard'][str(update.AUTO / 'RUNNING')])
        print(json.dumps({
            'ok': True, 'armed': True, 'restartRequested': False,
            'backupDirectory': str(backup),
            'statePhaseLeftUnchanged': 'FAILED',
            'nextAction': 'Caller must Save-State START_REQUESTED, set the reviewed Ubuntu boot sequence, enable the continuation task, and request the authorized restart.',
        }, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({'ok': False, 'armed': False, 'error': str(exc)}, indent=2), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
