"""Guarded target-only application correction; --arm never reboots or changes partitions."""
from pathlib import Path
from datetime import datetime
from compression import zstd
import argparse, hashlib, importlib.util, json, os, shutil, struct, subprocess, sys, time
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
WORK = ROOT / 'app-web-retry-20261207'
PAYLOAD = WORK / 'payload'
STAGE = ROOT / 'maintenance-stage'
KIT = WORK / 'corrected'
INPUT_TAR = ROOT / 'app-retry-20261206/apps-patched-review.tar'
CFG = json.loads((ROOT / 'migration-config.json').read_text('utf-8'))
ESP = Path('\\\\?\\Volume{' + CFG['ESP_PARTUUID'] + '}\\')
AUTO = ESP / 'EFI/triboot-auto'
LIVE = AUTO / 'app-web-retry'
REPAIR_ID = 'web-cookie-20261207-01'
ORIGINAL_TAR_SHA = '27511e2f3739f8147b37a0fdb9c9a8809e18e81ecac6b257ac339ed2fc187560'
BASH = r'D:\Hermes\runtime\git-2.56.1+1-win32-x64\usr\bin\bash.exe'
spec = importlib.util.spec_from_file_location('retry_base_readonly', ROOT / 'update-retry-maintenance.py')
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
from ext4ro import Ext4RO

def sha(path):
    return base.digest(Path(path))

def normal_stub():
    return ('search.fs_uuid ' + CFG['TARGET_FS_UUID'] + ' root\n'
            'set prefix=($root)/boot/grub\nconfigfile $prefix/grub.cfg\n').encode('ascii')

def hooked_stub():
    return ('search --no-floppy --fs-uuid --set=esp ' + CFG['ESP_UUID'] + '\n'
            'if [ -f ($esp)/EFI/triboot-auto/APPS_RETRY_ARMED ]; then\n'
            '    configfile ($esp)/EFI/triboot-auto/app-web-retry/maintenance.cfg\n'
            'fi\n').encode('ascii') + normal_stub()

def protected():
    rows = json.loads((ROOT / 'protected-before.json').read_text('utf-8-sig'))
    for rel in ['EFI/Microsoft/Boot/bootmgfw.efi', 'EFI/OC/OpenCore.efi', 'EFI/OC/config.plist']:
        matches = [r for r in rows if r['Path'].replace('\\', '/').lower() == ('H:/' + rel).lower()]
        assert len(matches) == 1 and sha(ESP / rel) == matches[0]['Hash'].lower(), rel


def hash_ext4_file(fs, name):
    inode = fs.inode(fs.resolve(name))
    mode = struct.unpack_from('<H', inode, 0)[0]
    flags = struct.unpack_from('<I', inode, 32)[0]
    assert mode & 0xf000 == 0x8000 and flags & 0x80000
    size = struct.unpack_from('<I', inode, 4)[0] | (struct.unpack_from('<I', inode, 108)[0] << 32)
    assert size == 1012664320, 'Unexpected target archive length'
    digest = hashlib.sha256(); position = 0
    for logical, length, physical, unwritten in sorted(fs.extent_list(inode[40:100])):
        start = logical * fs.bs
        assert start == position and not unwritten, 'Unexpected sparse archive extent'
        remaining = min(length * fs.bs, size - position)
        source = physical * fs.bs
        while remaining > 0:
            count = min(remaining, 8 * 1024**2)
            digest.update(fs.read(source, count))
            position += count; source += count; remaining -= count
    assert position == size
    return digest.hexdigest()

def preflight():
    parts = base.read_gpt(r'\\.\PhysicalDrive1', CFG['HYV_DISK_GUID'])
    linux = '0fc63daf-8483-4772-8e79-3d69d8477de4'
    ntfs = 'ebd0a0a2-b9e5-4433-87c0-68b6b72699c7'
    assert parts[CFG['TARGET_PARTUUID']] == (755774070784, 161061273600, linux)
    assert parts[CFG['SOURCE_PARTUUID']] == (941429358592, 82778783744, linux)
    assert parts[CFG['F_PARTUUID']] == (916835344384, 23466082304, ntfs)
    assert parts[CFG['OLD_ESP_PARTUUID']] == (940302139392, 1127219200, 'c12a7328-f81f-11d2-ba4b-00a0c93ec93b')
    other = base.read_gpt(r'\\.\PhysicalDrive0', CFG['YMTC_DISK_GUID'])
    assert other[CFG['ESP_PARTUUID']] == (20480, 4089446400, 'c12a7328-f81f-11d2-ba4b-00a0c93ec93b')
    state = json.loads((AUTO / 'state.json').read_text('utf-8-sig'))
    assert state['token'] == CFG['TOKEN'] and state['rootUUID'] == CFG['TARGET_FS_UUID'] and state['phase'] == 'FAILED'
    native = json.loads((AUTO / 'native-boot-verification.json').read_text('utf-8'))
    for key, value in [('token', CFG['TOKEN']), ('rootUUID', CFG['TARGET_FS_UUID']), ('rootPARTUUID', CFG['TARGET_PARTUUID']), ('espPARTUUID', CFG['ESP_PARTUUID']), ('kernel', CFG['KERNEL_VERSION'])]:
        assert native[key] == value, key
    assert all(native[k] is True for k in ['rootBootedNatively', 'driverNativeCheckPassed', 'desktopManagerActive'])
    import re
    assert native['driverVersions'] and all(re.fullmatch(r'620\.[0-9.]+', v) for v in native['driverVersions'])
    assert native['applicationInstallExit'] == 0 and native['applicationDiagnoseExit'] == 1
    log = (AUTO / 'firstboot.log').read_text('utf-8')
    fresh = log.rsplit('Native Ubuntu migration boot verification:', 1)[1]
    assert 'PASS Linux Landlock launcher functional probe' in fresh and 'HTTP Error 401: Unauthorized' in fresh
    assert '"linuxNativeChecks":true,"failures":0' in fresh
    previous = json.loads((AUTO / 'app-repair-result.json').read_text('utf-8'))
    assert previous['repairID'] == 'applications-20261206-01' and previous['patchedArchiveSHA256'] == ORIGINAL_TAR_SHA
    assert previous['finalReadOnlyFsckExit'] == 0 and previous['targetWasUnmountedForFinalCheck'] is True
    assert native['verifiedAt'].startswith('2026-12-06T23:46:14')
    assert 'Application verification failed; original Ubuntu partitions will be retained.' in log
    for marker in ['ARMED', 'RUNNING', 'APPS_RETRY_ARMED', 'APPS_RETRY_RUNNING']:
        assert not (AUTO / marker).exists(), 'Unexpected live marker: ' + marker
    assert (ESP / 'EFI/ubuntu/grub.cfg').read_bytes() == normal_stub(), 'Normal target stub changed'
    protected()
    base.check_backups()
    base.manifest_entries()
    assert sha(AUTO / 'apps.tar') == '14b71c4cf0a8343d6788cea3790d9f2aefe11a429c05b457a25de2ffb31c7448'
    assert sha(INPUT_TAR) == ORIGINAL_TAR_SHA
    assert sha(AUTO / 'vmlinuz') == 'c03704b51f9bb8b4803739e4e303db0be18ae545b57e4267e6b6583837fb9dd7'
    source = Ext4RO(r'\\.\PhysicalDrive1', 941429358592, 82778783744)
    assert source.fs_uuid == CFG['SOURCE_FS_UUID']
    fs = Ext4RO(r'\\.\PhysicalDrive1', 755774070784, 161061273600)
    assert fs.fs_uuid == CFG['TARGET_FS_UUID']
    assert hash_ext4_file(fs, '/opt/triboot-auto/apps.tar') == ORIGINAL_TAR_SHA
    kitroot = '/opt/triboot-auto/apps/Ubuntu三件套离线安装包-20261206/三件套离线安装包/'
    assert fs.file(kitroot + 'installer.py') == (WORK / 'original/installer.py').read_bytes()
    assert fs.file(kitroot + 'manifest.json') == (WORK / 'original/manifest.json').read_bytes()
    assert hashlib.sha256(fs.file(kitroot + 'diagnose-native.mjs')).hexdigest() == '91d51f17b8e8cfd0726b1e09e7fa167e48bca1f4ab1424a0e7d826a542475b8b'
    blocks = struct.unpack_from('<I', fs.sb, 4)[0]
    if fs.incompat & 0x80:
        blocks |= struct.unpack_from('<I', fs.sb, 336)[0] << 32
    assert blocks * fs.bs == 161061273600
    assert fs.file('/etc/triboot-auto.enabled').decode().strip() == CFG['TOKEN']
    assert fs.file('/var/lib/triboot-auto/firstboot-attempted').decode().strip() == CFG['TOKEN']
    assert fs.file('/opt/triboot-auto/firstboot.sh') == (STAGE / 'payload/firstboot.sh').read_bytes()
    assert fs.file('/etc/systemd/system/triboot-firstboot.service') == (STAGE / 'payload/triboot-firstboot.service').read_bytes()
    report = json.loads((AUTO / 'target-configuration.json').read_text('utf-8'))
    assert report['targetFSUUID'] == CFG['TARGET_FS_UUID'] and report['targetPARTUUID'] == CFG['TARGET_PARTUUID']
    assert report['sharedESPPARTUUID'] == CFG['ESP_PARTUUID'] and report['kernel'] == CFG['KERNEL_VERSION']
    for row in report['files']:
        data = fs.file(row['path'])
        assert len(data) == row['bytes'] and hashlib.sha256(data).hexdigest() == row['sha256'], row['path']
    for name in ['shimx64.efi', 'grubx64.efi', 'mmx64.efi', 'BOOTX64.CSV']:
        assert (ESP / 'EFI/ubuntu' / name).read_bytes() == (STAGE / 'payload/installed-efi' / name).read_bytes()
    pending = [r for r in fs.file('/boot/grub/grubenv').splitlines() if r.startswith(b'next_entry=')]
    assert pending in ([], [b'next_entry=']), 'Unexpected one-time GRUB target'
    return {'phase': state['phase'], 'nativeRootAlreadyVerified': True,
            'originalUbuntuAndFRetained': True, 'allConfigurationHashesMatch': True,
            'allBackupsRehashed': True, 'protectedEFIUnchanged': True,
            'armed': False, 'restartRequested': False}

def build():
    import tarfile
    assert not (WORK / 'build.json').exists(), 'Completed build already exists; inspect instead of overwriting'
    if PAYLOAD.exists():
        assert {p.name for p in PAYLOAD.iterdir()} <= {'installer.py', 'manifest.json', 'SHA256SUMS', 'patch.json', 'rebuild-apps-archive.py', 'normal-grub.cfg'}, 'Unexpected partial build output'
    else:
        PAYLOAD.mkdir()
    replacements = []
    prefix = 'Ubuntu三件套离线安装包-20261206/三件套离线安装包/'
    with tarfile.open(INPUT_TAR, 'r:') as t:
        count = len(t.getmembers())
        for name in ['installer.py', 'manifest.json', 'SHA256SUMS']:
            original = t.extractfile(prefix + name).read()
            assert original == (WORK / 'original' / name).read_bytes()
            corrected = (KIT / name).read_bytes()
            assert original != corrected
            (PAYLOAD / name).write_bytes(corrected)
            replacements.append({'file': name, 'member': prefix + name,
                                 'bytes': len(corrected), 'sha256': hashlib.sha256(corrected).hexdigest(),
                                 'originalBytes': len(original), 'originalSHA256': hashlib.sha256(original).hexdigest()})
    meta = {'repairID': REPAIR_ID, 'originalArchiveSHA256': ORIGINAL_TAR_SHA,
            'originalMemberCount': count, 'replacements': replacements}
    (PAYLOAD / 'patch.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    shutil.copy2(WORK / 'rebuild-apps-archive.py', PAYLOAD / 'rebuild-apps-archive.py')
    review = WORK / 'archive-build-review.json'
    if review.exists():
        previous = json.loads(review.read_text('utf-8'))
        assert previous['originalArchiveSHA256'] == ORIGINAL_TAR_SHA
        assert previous['memberCount'] == count
        assert previous['installerSHA256'] == next(r['sha256'] for r in replacements if r['file'] == 'installer.py')
        assert set(previous['onlyChangedMembers']) == {r['member'] for r in replacements}
        assert sha(WORK / 'apps-patched-review.tar') == previous['patchedArchiveSHA256']
    else:
        subprocess.run([sys.executable, str(WORK / 'rebuild-apps-archive.py'), '--source', str(INPUT_TAR),
                        '--destination', str(WORK / 'apps-patched-review.tar'), '--patch-directory', str(PAYLOAD),
                        '--report', str(review)], check=True)
    archive = json.loads(review.read_text('utf-8'))
    meta['patchedArchiveSHA256'] = archive['patchedArchiveSHA256']
    (PAYLOAD / 'patch.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    (PAYLOAD / 'normal-grub.cfg').write_bytes(normal_stub())
    env = dict(CFG, APP_REPAIR_ID=REPAIR_ID, PATCHED_APPS_SHA256=meta['patchedArchiveSHA256'],
               FIRSTBOOT_SCRIPT_SHA256=sha(STAGE / 'payload/firstboot.sh'))
    envbytes = ''.join(f"{key}='{value}'\n" for key, value in env.items()).encode('utf-8')
    script = (WORK / 'repair-applications.sh').read_bytes()
    subprocess.run([BASH, '--noprofile', '--norc', '-n', str(WORK / 'repair-applications.sh')], check=True)
    files = {}
    for folder, prefix in [(STAGE / 'extra-root', ''), (STAGE / 'tools', 'auto/tools')]:
        for p in folder.rglob('*'):
            if p.is_file():
                name = (Path(prefix) / p.relative_to(folder)).as_posix()
                files[name] = (0o100755 if prefix else 0o100644, p.read_bytes())
    files['auto/config.env'] = (0o100600, envbytes)
    files['auto/migrate.sh'] = (0o100755, script)
    files['auto/busybox'] = (0o100755, (STAGE / 'busybox').read_bytes())
    files['etc/systemd/system/triboot-migrate.service'] = (0o100644, b'[Unit]\nDescription=Check migrated Ubuntu offline and correct its application diagnostic\nDefaultDependencies=no\nRequires=systemd-udevd.service systemd-udev-trigger.service systemd-udev-settle.service\nAfter=systemd-udevd.service systemd-udev-trigger.service systemd-udev-settle.service\nOnFailure=triboot-migrate-failed.service\n\n[Service]\nType=oneshot\nExecStart=/auto/busybox sh /auto/migrate.sh\nTimeoutStartSec=45min\nStandardOutput=journal+console\nStandardError=journal+console\nRemainAfterExit=yes\n')
    files['etc/systemd/system/triboot-migrate-failed.service'] = (0o100644, b'[Unit]\nDescription=Return to Windows after application repair failure\nDefaultDependencies=no\n\n[Service]\nType=oneshot\nExecStart=/usr/bin/systemctl --no-block reboot\n')
    for name in ['sysroot.mount', 'initrd-root-fs.target', 'initrd-switch-root.target', 'initrd-switch-root.service']:
        files['etc/systemd/system/' + name] = (0o120777, b'/dev/null')
    directories = set()
    for name in files:
        p = Path(name).parent
        while str(p) != '.':
            directories.add(p.as_posix()); p = p.parent
    cpio = bytearray()
    ino = 700000
    def emit(name, mode, data):
        nonlocal ino
        encoded = name.encode() + b'\0'
        fields = [ino, mode, 0, 0, 1, 1796569200, len(data), 0, 0, 0, 0, len(encoded), 0]
        ino += 1
        cpio.extend(('070701' + ''.join(f'{n:08x}' for n in fields)).encode())
        cpio.extend(encoded); cpio.extend(b'\0' * ((-len(cpio)) % 4))
        cpio.extend(data); cpio.extend(b'\0' * ((-len(cpio)) % 4))
    for name in sorted(directories, key=lambda s: (s.count('/'), s)):
        emit(name, 0o40755, b'')
    for name, (mode, data) in sorted(files.items()):
        emit(name, mode, data)
    emit('TRAILER!!!', 0, b''); cpio.extend(b'\0' * ((-len(cpio)) % 512))
    at = 0; seen = {}
    while cpio[at:at + 6] == b'070701':
        f = [int(cpio[at + 6 + i * 8:at + 14 + i * 8], 16) for i in range(13)]
        name = cpio[at + 110:at + 110 + f[11] - 1].decode()
        start = (at + 110 + f[11] + 3) // 4 * 4
        if name == 'TRAILER!!!': break
        seen[name] = (f[1], bytes(cpio[start:start + f[6]]))
        at = (start + f[6] + 3) // 4 * 4
    assert set(seen) == set(files) | directories
    assert all(seen.get(name) == entry for name, entry in files.items())
    assert all(seen[name] == (0o40755, b'') for name in directories)
    original = (STAGE / 'initrd-original.img').read_bytes()
    compressed = zstd.compress(bytes(cpio), level=3)
    assert zstd.decompress(compressed) == bytes(cpio)
    image = original + b'\0' * ((-len(original)) % 512) + compressed
    (PAYLOAD / 'initrd-app-repair.img').write_bytes(image)
    menu = f'''set default=triboot-app-repair\nset timeout_style=menu\nset timeout=8\nmenuentry "Check Ubuntu filesystem and correct applications - keep AC connected" --id triboot-app-repair {{\n    search --no-floppy --fs-uuid --set=esp {CFG['ESP_UUID']}\n    linux ($esp)/EFI/triboot-auto/vmlinuz nomodeset rd.systemd.unit=triboot-migrate.target systemd.unit=triboot-migrate.target rd.systemd.gpt_auto=0 systemd.gpt_auto=0 rd.fstab=0 fstab=0 rd.luks=0 rd.lvm=0 rd.md=0 rd.dm=0 rd.auto=0 rd.plymouth=0 plymouth.enable=0 module_blacklist=nouveau,nvidia,nvidia_drm,nvidia_modeset rd.driver.blacklist=nouveau,nvidia,nvidia_drm,nvidia_modeset console=tty0 panic=30 triboot.token={CFG['TOKEN']}\n    initrd ($esp)/EFI/triboot-auto/app-web-retry/initrd-app-repair.img\n}}\nmenuentry "Windows - skip application correction" {{\n    search --no-floppy --fs-uuid --set=esp {CFG['ESP_UUID']}\n    chainloader ($esp)/EFI/Microsoft/Boot/bootmgfw.efi\n}}\n'''
    (PAYLOAD / 'maintenance.cfg').write_text(menu, encoding='utf-8', newline='\n')
    manifest = ''.join(sha(p) + '  ' + p.name + '\n' for p in sorted(PAYLOAD.iterdir()) if p.is_file())
    (PAYLOAD / 'files.sha256').write_text(manifest, encoding='ascii', newline='\n')
    result = {'builtAt': datetime.now().astimezone().isoformat(), 'repairID': REPAIR_ID,
              'imageBytes': len(image), 'imageSHA256': hashlib.sha256(image).hexdigest(),
              'embeddedRepairScriptSHA256': hashlib.sha256(script).hexdigest(), 'newcFilesVerified': len(files),
              'originalInitrdUnchanged': image.startswith(original), 'shellSyntaxPassed': True,
              'patchedArchiveSHA256': meta['patchedArchiveSHA256'], 'archiveChangedMembers': archive['onlyChangedMembers'],
              'filesManifestSHA256': sha(PAYLOAD / 'files.sha256'), 'deployed': False, 'armed': False, 'restartRequested': False}
    (WORK / 'build.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result

def check_payload(folder):
    build = json.loads((WORK / 'build.json').read_text('utf-8'))
    assert sha(folder / 'files.sha256') == build['filesManifestSHA256']
    for row in (folder / 'files.sha256').read_text('ascii').splitlines():
        expected, name = row.split('  ', 1)
        assert name == Path(name).name and '..' not in name
        assert sha(folder / name) == expected, name
    assert sha(folder / 'initrd-app-repair.img') == build['imageSHA256']
    assert sha(WORK / 'repair-applications.sh') == build['embeddedRepairScriptSHA256']
    return build

def atomic(path, data):
    assert path.parent in [AUTO, ESP / 'EFI/ubuntu']
    temporary = path.with_name(path.name + '.application-retry-new')
    assert not temporary.exists() and not path.is_symlink()
    with temporary.open('xb') as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
    os.replace(temporary, path)
    assert path.read_bytes() == data

def deploy():
    build = check_payload(PAYLOAD)
    assert not LIVE.exists(), 'Live application-retry directory already exists; inspect before writing'
    assert shutil.disk_usage(ESP).free > build['imageBytes'] + 150 * 1024**2
    LIVE.mkdir()
    for file in PAYLOAD.iterdir():
        assert file.is_file() and not file.is_symlink()
        shutil.copy2(file, LIVE / file.name)
    check_payload(LIVE)
    result = dict(build, deployed=True, allLiveHashesReadbackVerified=True, deployedAt=datetime.now().astimezone().isoformat())
    (WORK / 'deployment.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result

def arm():
    build = check_payload(LIVE)
    backup = WORK / ('arm-backup-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
    backup.mkdir()
    for name in ['state.json', 'migration.log', 'firstboot.log', 'native-boot-verification.json', 'target-configuration.json', 'app-repair-result.json', 'app-repair-archive.json', 'app-repair.log']:
        shutil.copy2(AUTO / name, backup / name)
        assert sha(AUTO / name) == sha(backup / name)
    old = (ESP / 'EFI/ubuntu/grub.cfg').read_bytes()
    (backup / 'normal-grub.cfg').write_bytes(old)
    assert old == normal_stub()
    state = {'token': CFG['TOKEN'], 'phase': 'APP_REPAIR_REQUESTED', 'rootUUID': CFG['TARGET_FS_UUID'],
             'appsOK': False, 'repairID': REPAIR_ID, 'time': datetime.now().astimezone().isoformat()}
    try:
        atomic(AUTO / 'APPS_RETRY_ARMED', (CFG['TOKEN'] + '\n').encode('ascii'))
        atomic(ESP / 'EFI/ubuntu/grub.cfg', hooked_stub())
        atomic(AUTO / 'state.json', json.dumps(state, indent=2).encode('utf-8'))
    except Exception:
        atomic(ESP / 'EFI/ubuntu/grub.cfg', old)
        atomic(AUTO / 'state.json', (backup / 'state.json').read_bytes())
        marker = AUTO / 'APPS_RETRY_ARMED'
        assert marker.parent == AUTO and marker.name == 'APPS_RETRY_ARMED'
        if marker.exists() and marker.read_text('ascii').strip() == CFG['TOKEN']:
            marker.unlink()
        raise
    result = {'armed': True, 'phase': state['phase'], 'repairID': REPAIR_ID, 'backupDirectory': str(backup),
              'imageSHA256': build['imageSHA256'], 'restartRequested': False}
    (WORK / 'arming.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--action', choices=['check', 'build', 'deploy', 'arm'], default='check')
    args = parser.parse_args()
    result = preflight()
    if args.action == 'build': result.update(build())
    elif args.action == 'deploy': result.update(deploy())
    elif args.action == 'arm': result.update(arm())
    else:
        result.update(check_payload(PAYLOAD))
        if LIVE.exists(): check_payload(LIVE)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
