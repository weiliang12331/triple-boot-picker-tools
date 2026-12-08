"""Deploy a reviewed maintenance update after the pre-copy failure; never writes disk partitions."""
from pathlib import Path
from datetime import datetime
from compression import zstd
import argparse, hashlib, json, os, shutil, struct, uuid, zlib

ROOT = Path(__file__).resolve().parent
STAGE = ROOT / 'maintenance-stage'
CFG = json.loads((ROOT / 'migration-config.json').read_text('utf-8'))
ESP = Path('\\\\?\\Volume{' + CFG['ESP_PARTUUID'] + '}\\')
AUTO = ESP / 'EFI/triboot-auto'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read_gpt(device, expected_guid):
    with open(device, 'rb', buffering=0) as stream:
        stream.seek(512)
        header = stream.read(512)
        assert header[:8] == b'EFI PART'
        header_bytes, saved_crc = struct.unpack_from('<II', header, 12)
        check = bytearray(header[:header_bytes]); check[16:20] = b'\0' * 4
        assert zlib.crc32(check) == saved_crc
        assert str(uuid.UUID(bytes_le=header[56:72])) == expected_guid
        assert (struct.unpack_from('<Q', header, 32)[0] + 1) * 512 == 1024209543168
        table_lba, count, entry_bytes, table_crc = struct.unpack_from('<QIII', header, 72)
        assert count <= 4096 and 128 <= entry_bytes <= 4096
        stream.seek(table_lba * 512)
        table = stream.read(count * entry_bytes)
        assert zlib.crc32(table) == table_crc
        parts = {}
        for at in range(0, len(table), entry_bytes):
            entry = table[at:at + entry_bytes]
            if entry[:16] == b'\0' * 16:
                continue
            guid = str(uuid.UUID(bytes_le=entry[16:32]))
            first, last = struct.unpack_from('<QQ', entry, 32)
            parts[guid] = ((first * 512), ((last - first + 1) * 512), str(uuid.UUID(bytes_le=entry[:16])))
        return parts


def validate_unchanged_partitions():
    parts = read_gpt(r'\\.\PhysicalDrive1', CFG['HYV_DISK_GUID'])
    ntfs_type = 'ebd0a0a2-b9e5-4433-87c0-68b6b72699c7'
    assert parts[CFG['TARGET_PARTUUID']] == (755774070784, 161061273600, ntfs_type)
    assert parts[CFG['SOURCE_PARTUUID']] == (941429358592, 82778783744, '0fc63daf-8483-4772-8e79-3d69d8477de4')
    assert parts[CFG['OLD_ESP_PARTUUID']] == (940302139392, 1127219200, 'c12a7328-f81f-11d2-ba4b-00a0c93ec93b')
    assert parts[CFG['F_PARTUUID']] == (916835344384, 23466082304, ntfs_type)
    shared = read_gpt(r'\\.\PhysicalDrive0', CFG['YMTC_DISK_GUID'])
    assert shared[CFG['ESP_PARTUUID']] == (20480, 4089446400, 'c12a7328-f81f-11d2-ba4b-00a0c93ec93b')
    with open(r'\\.\PhysicalDrive1', 'rb', buffering=0) as stream:
        stream.seek(755774070784)
        assert stream.read(512)[3:11] == b'NTFS    ', 'Target has already changed; do not retry'
        stream.seek(941429358592 + 1024)
        source_super = stream.read(1024)
        assert source_super[56:58] == b'\x53\xef'
        assert str(uuid.UUID(bytes=source_super[104:120])) == CFG['SOURCE_FS_UUID']


def check_backups():
    original = {}
    for name in ['backup-verification.json', 'extra-backup-verification.json']:
        proof = json.loads((ROOT / 'migration-backup' / name).read_text('utf-8'))
        assert proof['allBackupsReadbackVerified']
        for record in proof['records']:
            assert record['decompressedReadbackVerified']
            assert Path(record['path']).stat().st_size == record['archiveBytes']
            original[record['name']] = record
    fresh = json.loads((ROOT / 'retry-backup-content-verification.json').read_text('utf-8'))
    assert fresh['allBackupsReadbackVerified'] and fresh['allCompressedArchivesRehashed']
    assert {row['name'] for row in fresh['records']} == set(original) and len(original) == 5
    for row in fresh['records']:
        previous = original[row['name']]
        assert row['sourceDevice'] == previous['sourceDevice'] and row['sourceOffset'] == previous['sourceOffset'] and row['sourceBytes'] == previous['sourceBytes']
        assert row['rawSHA256'] == previous['rawSHA256'] and row['archiveBytes'] == previous['archiveBytes']
        archive = Path(row['path'])
        assert archive.stat().st_size == row['archiveBytes'] and digest(archive) == row['archiveSHA256']


def manifest_entries(allow_staged=None):
    rows = []
    for line in (AUTO / 'payload.sha256').read_text('utf-8').splitlines():
        expected, relative = line.split('  ', 1)
        assert not relative.startswith(('/', '\\')) and '..' not in Path(relative).parts
        live = digest(AUTO / relative)
        if live != expected:
            assert allow_staged is not None and relative in allow_staged and live == digest(allow_staged[relative]), 'Live payload drift: ' + relative
        rows.append((expected, relative))
    return rows


def validate_embedded_script():
    report = json.loads((ROOT / 'automatic-migration-build-validation.json').read_text('utf-8'))
    image = (STAGE / 'initrd-auto.img').read_bytes()
    original = (STAGE / 'initrd-original.img').read_bytes()
    assert len(image) == report['maintenanceInitrdBytes']
    assert hashlib.sha256(image).hexdigest() == report['maintenanceInitrdSHA256']
    assert image.startswith(original)
    offset = (len(original) + 511) // 512 * 512
    data = zstd.decompress(image[offset:])
    members = {}; at = 0
    while data[at:at + 6] == b'070701':
        fields = [int(data[at + 6 + i * 8:at + 14 + i * 8], 16) for i in range(13)]
        name = data[at + 110:at + 110 + fields[11] - 1].decode()
        begin = (at + 110 + fields[11] + 3) // 4 * 4
        end = begin + fields[6]
        if name == 'TRAILER!!!':
            break
        members[name] = data[begin:end]
        at = (end + 3) // 4 * 4
    script = (STAGE / 'migrate.sh').read_bytes()
    assert members['auto/migrate.sh'] == script
    assert b'sha256sum|head|dd) "$BB" "$cmd" "$@" ;;' in script
    assert members['auto/config.env'] == (STAGE / 'config.env').read_bytes()
    assert members['auto/busybox'] == (STAGE / 'busybox').read_bytes()
    for path in (STAGE / 'payload').rglob('*'):
        if path.is_file():
            assert members['auto/payload/' + path.relative_to(STAGE / 'payload').as_posix()] == path.read_bytes()
    return report, hashlib.sha256(script).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--deploy', action='store_true')
    args = parser.parse_args()
    validate_unchanged_partitions()
    check_backups()
    state = json.loads((AUTO / 'state.json').read_text('utf-8-sig'))
    assert state['token'] == CFG['TOKEN'] and state['rootUUID'] == CFG['TARGET_FS_UUID']
    assert state['phase'] == 'FAILED', 'Only the inspected pre-copy failure may be retried'
    assert not (AUTO / 'ARMED').exists()
    assert (AUTO / 'RUNNING').read_text('ascii').strip() == CFG['TOKEN']
    log = (AUTO / 'migration.log').read_text('utf-8')
    assert 'Requested utility `sha256sum` does not match executable name' in log
    assert 'Copying the complete installed Ubuntu' not in log
    rows = manifest_entries()
    build, script_sha = validate_embedded_script()
    protected = json.loads((ROOT / 'protected-before.json').read_text('utf-8-sig'))
    for relative in ['EFI/Microsoft/Boot/bootmgfw.efi', 'EFI/OC/OpenCore.efi', 'EFI/OC/config.plist']:
        baseline = next(x for x in protected if x['Path'].replace('\\', '/').lower() == ('H:/' + relative).lower())
        assert digest(ESP / relative) == baseline['Hash'].lower()
    replacements = {'initrd-auto.img': STAGE / 'initrd-auto.img', 'maintenance.cfg': STAGE / 'maintenance.cfg'}
    replacements.update({'payload/' + p.relative_to(STAGE / 'payload').as_posix(): p for p in (STAGE / 'payload').rglob('*') if p.is_file()})
    assert {p for _, p in rows}.issuperset(replacements)
    changes = [relative for relative, source in replacements.items() if digest(AUTO / relative) != digest(source)]
    result = {'checkedAt': datetime.now().astimezone().isoformat(), 'partitionsUnchanged': True, 'allFiveBackupFilesPresentAndPreviouslyReadbackVerified': True, 'embeddedMigrationScriptMatchesSource': True, 'embeddedMigrationScriptSHA256': script_sha, 'newMaintenanceImageSHA256': build['maintenanceInitrdSHA256'], 'changes': changes, 'deployed': False, 'armed': False, 'restartRequested': False}
    if args.deploy:
        assert changes, 'There is no reviewed update to deploy'
        backup = ROOT / ('retry-backup-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
        backup.mkdir()
        for relative in changes + ['payload.sha256', 'state.json', 'RUNNING', 'migration.log']:
            target = backup / relative; target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(AUTO / relative, target)
            assert digest(target) == digest(AUTO / relative)
        shutil.copy2(ESP / 'EFI/ubuntu/grub.cfg', backup / 'shared-grub.cfg')
        assert shutil.disk_usage(ESP).free > 150 * 1024**2
        for relative in changes:
            source = replacements[relative]; target = AUTO / relative
            temporary = target.with_name(target.name + '.retry-new')
            assert not temporary.exists()
            shutil.copy2(source, temporary)
            assert digest(temporary) == digest(source)
            os.replace(temporary, target)
            assert digest(target) == digest(source)
        updated = ''.join(digest(AUTO / relative) + '  ' + relative + '\n' for _, relative in rows)
        pending = AUTO / 'payload.sha256.retry-new'
        pending.write_text(updated, encoding='utf-8', newline='\n')
        os.replace(pending, AUTO / 'payload.sha256')
        manifest_entries()
        assert digest(AUTO / 'initrd-auto.img') == build['maintenanceInitrdSHA256']
        validate_unchanged_partitions()
        result.update({'deployed': True, 'backupDirectory': str(backup), 'allLiveManifestHashesReadbackVerified': True})
        (ROOT / 'retry-maintenance-deployment.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
