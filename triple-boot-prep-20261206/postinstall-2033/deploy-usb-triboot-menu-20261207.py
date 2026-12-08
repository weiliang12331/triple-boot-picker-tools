"""Deploy only the already-reviewed USB menu and its checksum entry, once."""
from pathlib import Path
from datetime import datetime
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
import re
import sys
from uuid import uuid4
from ext4ro import Ext4RO

BASE = Path(__file__).resolve().parent
USB = Path('G:/')
OUT = BASE / 'boot-final-20261207'
RECEIPT = OUT / 'usb-triboot-deployment-20261207.json'
RUN = OUT / 'usb-triboot-deployment-20261207'
STAGED = BASE / 'usb-triboot-menu-20261207.cfg'
EXPECTED_VOLUME = chr(92)*2+'?'+chr(92)+'Volume{530ffed3-2e7b-4792-af0b-d793b147776c}'+chr(92)
PROTECTED = {
    Path('H:/EFI/Microsoft/Boot/bootmgfw.efi'): '4bb32c300df0815d8b6c54a0d3793ae1d78fcdc07f8e2b9f831289b2eb109092',
    Path('H:/EFI/OC/OpenCore.efi'): '298be0bf72b6a97900c18334f2fe17f454409aff240ecbd6d0bb6710a5923f74',
    Path('H:/EFI/OC/config.plist'): 'c145ff43c580e320d9b9b48852022829b906c8251327ebbf8695fb53ca8cc7db',
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def now():
    return datetime.now().astimezone().isoformat()

def identity():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    fn = kernel.GetVolumeNameForVolumeMountPointW
    fn.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
    fn.restype = wintypes.BOOL
    value = ctypes.create_unicode_buffer(256)
    if not fn('G:\\', value, len(value)):
        raise ctypes.WinError(ctypes.get_last_error())
    if value.value.casefold() != EXPECTED_VOLUME.casefold():
        raise RuntimeError('USB volume identity changed')
    label = ctypes.create_unicode_buffer(256)
    fs = ctypes.create_unicode_buffer(256)
    serial = wintypes.DWORD()
    maxlen = wintypes.DWORD()
    flags = wintypes.DWORD()
    vi = kernel.GetVolumeInformationW
    vi.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR, wintypes.DWORD]
    vi.restype = wintypes.BOOL
    if not vi('G:\\', label, len(label), ctypes.byref(serial), ctypes.byref(maxlen), ctypes.byref(flags), fs, len(fs)):
        raise ctypes.WinError(ctypes.get_last_error())
    if serial.value != 0x111F3A1C or fs.value != 'FAT32':
        raise RuntimeError('USB FAT filesystem identity differs')

def save_receipt(record):
    with RECEIPT.open('w', encoding='utf-8') as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())

def write_bytes_new(path, data):
    with path.open('xb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())

def replace_guarded(path, old, new):
    identity()
    if path.read_bytes() != old:
        raise RuntimeError(f'Source changed before replacement: {path}')
    tmp = path.with_name(path.name+'.tri-boot-'+uuid4().hex+'.tmp')
    write_bytes_new(tmp, new)
    if tmp.read_bytes() != new:
        raise RuntimeError('Temporary write readback mismatch')
    identity()
    os.replace(tmp, path)
    if path.read_bytes() != new:
        raise RuntimeError('Final write readback mismatch')

def main():
    if RECEIPT.exists() or RUN.exists():
        raise RuntimeError('Deployment already attempted. Read receipt; do not replay.')
    identity()
    baseline_path = OUT / 'usb-manifest-verification-20261207-120453-a623ce33b98143eb9abfc81bf666b572.json'
    baseline = json.loads(baseline_path.read_text(encoding='utf-8-sig'))
    if not (baseline['allManifestFilesMatched'] and baseline['manifestFileCount'] == 948 and baseline['failedCount'] == 0):
        raise RuntimeError('Full original USB integrity baseline did not pass')
    cfg_path = USB / 'boot/grub/grub.cfg'
    md5_path = USB / 'md5sum.txt'
    old_cfg = cfg_path.read_bytes()
    old_md5 = md5_path.read_bytes()
    if sha(old_md5) != baseline['manifestSHA256']:
        raise RuntimeError('USB original manifest changed')
    if hashlib.md5(old_cfg).hexdigest() != '97a2623ea9e9c7df01c4fe36939ab14d':
        raise RuntimeError('USB original GRUB menu changed')
    new_cfg = STAGED.read_bytes()
    text = new_cfg.decode('utf-8-sig')
    required = ['triboot-usb-windows','triboot-usb-macos','triboot-usb-ubuntu','48D3-39D7','111F-3A1C','bd9d6bb5-d821-4b1b-bd57-11da8e6ea6b6','/EFI/Microsoft/Boot/bootmgfw.efi','/EFI/OC/OpenCore.efi','linux /boot/vmlinuz-7.0.0-44-generic','initrd /boot/initrd.img-7.0.0-44-generic','set timeout=15','set timeout_style=menu','terminal_output console','/casper/vmlinuz','/casper/initrd']
    if not all(s in text for s in required) or text.count('menuentry ') != 6 or not re.search(r'^set default=triboot-usb-windows$', text, re.M):
        raise RuntimeError('Staged USB menu does not match reviewed scope')
    for name in ('chain','fat','part_gpt','ext2','gzio','search_fs_uuid','linux','sleep','test','normal'):
        if not (USB / 'boot/grub/x86_64-efi' / (name+'.mod')).is_file():
            raise RuntimeError('USB GRUB module missing: '+name)
    protected_before = {str(p): sha(p.read_bytes()) for p in PROTECTED}
    if any(protected_before[str(p)] != digest for p, digest in PROTECTED.items()):
        raise RuntimeError('Internal EFI protection baseline mismatch')
    loader_before = {str(p.relative_to(USB)): sha(p.read_bytes()) for p in (USB / 'EFI/boot').glob('*.efi')}
    fs = Ext4RO(r'\\.\PhysicalDrive1', 755774070784, 161061273600)
    try:
        if fs.fs_uuid != 'bd9d6bb5-d821-4b1b-bd57-11da8e6ea6b6':
            raise RuntimeError('Ubuntu native filesystem UUID differs')
        native_cfg = fs.file('/boot/grub/grub.cfg').decode('utf-8')
        for native_path in ('/boot/vmlinuz-7.0.0-44-generic', '/boot/initrd.img-7.0.0-44-generic'):
            native_inode = fs.inode(fs.resolve(native_path))
            mode = int.from_bytes(native_inode[0:2], 'little')
            native_size = int.from_bytes(native_inode[4:8], 'little')
            if mode & 0xf000 != 0x8000 or native_size < 1024*1024 or native_path not in native_cfg:
                raise RuntimeError('Ubuntu kernel/initrd differs from validated native configuration: '+native_path)
    finally:
        fs.handle.close()
    new_digest = hashlib.md5(new_cfg).hexdigest().encode('ascii')
    old_line = b'97a2623ea9e9c7df01c4fe36939ab14d  ./boot/grub/grub.cfg'
    if old_md5.count(old_line) != 1:
        raise RuntimeError('Manifest original menu line is not unique')
    new_md5 = old_md5.replace(old_line, new_digest+b'  ./boot/grub/grub.cfg', 1)
    RUN.mkdir()
    write_bytes_new(RUN / 'grub.cfg.original', old_cfg)
    write_bytes_new(RUN / 'md5sum.txt.original', old_md5)
    write_bytes_new(RUN / 'grub.cfg.deployed', new_cfg)
    write_bytes_new(RUN / 'md5sum.txt.deployed', new_md5)
    record = {
        'preparedAt': now(), 'status': 'PREPARED', 'doNotReplay': True,
        'USBVolume': EXPECTED_VOLUME, 'FATUUID': '111F-3A1C',
        'userAuthorization': 'First put three-system boot on the inserted USB, 2026-12-07T12:03:45+08:00',
        'backupDirectory': str(RUN), 'originalMenuSHA256': sha(old_cfg),
        'deployedMenuSHA256': sha(new_cfg), 'originalManifestSHA256': sha(old_md5),
        'deployedManifestSHA256': sha(new_md5), 'originalFilesValidated': 948,
        'USBLoaderHashesBefore': loader_before, 'internalProtectedBefore': protected_before,
        'writesAllowed': ['G:/boot/grub/grub.cfg','G:/md5sum.txt','new USB original-menu backup and usage note'],
        'partitionModified': False, 'internalEFIModified': False, 'BCDModified': False,
        'restartRequested': False, 'physicalUSBBootVerified': False,
    }
    save_receipt(record)
    usb_backup = USB / 'triboot-backup-20261207'
    usb_backup.mkdir()
    write_bytes_new(usb_backup / 'grub.cfg.original', old_cfg)
    write_bytes_new(usb_backup / 'md5sum.txt.original', old_md5)
    record['USBBackupDirectory'] = str(usb_backup)
    record['status'] = 'BACKUPS_VERIFIED'
    if (usb_backup / 'grub.cfg.original').read_bytes() != old_cfg or (usb_backup / 'md5sum.txt.original').read_bytes() != old_md5:
        raise RuntimeError('USB backup readback mismatch')
    save_receipt(record)
    replace_guarded(cfg_path, old_cfg, new_cfg)
    record.update(status='MENU_WRITTEN', menuWrittenAt=now())
    save_receipt(record)
    replace_guarded(md5_path, old_md5, new_md5)
    note = '''三系统 U 盘引导（2026-12-07）\n\n此 U 盘菜单启动这台电脑内置盘上现有的三套系统，不会自动安装或格式化。\n1. Windows 11：默认选项，15秒可见倒计时。\n2. macOS (OpenCore)：加载现有内置共享 EFI 上的 OpenCore，再选已有 macOS。\n3. Ubuntu (installed system, 150 GiB)：启动现有150GiB Ubuntu。\n4/5. 原 Ubuntu26.04.1 安装/救援与安全图形模式保留。不要误选安装覆盖现有系统。\n\n使用：保持U盘插着，重启时打开电脑固件的一次性启动选择菜单，选择 UEFI USB / SanDisk。\n当前 Windows 优先的固件顺序不会自动选择 U 盘。不要选择 Windows Boot Manager 来测试 U 盘。\n原启动菜单及原校验清单备份在 triboot-backup-20261207。\n原948个文件均已实读校验；本次只改变启动菜单和对应校验项，原 EFI 二进制和系统镜像保留。\n文件写入及读回成功不等于已做过物理启动验收；实际菜单和三个系统启动仍需现场验证。\n'''
    write_bytes_new(USB / 'TRIBOOT-README-20261207.txt', note.encode('utf-8-sig'))
    identity()
    protected_after = {str(p): sha(p.read_bytes()) for p in PROTECTED}
    loader_after = {str(p.relative_to(USB)): sha(p.read_bytes()) for p in (USB / 'EFI/boot').glob('*.efi')}
    if protected_before != protected_after or loader_before != loader_after:
        raise RuntimeError('Protected internal or USB EFI loader changed')
    record.update(status='DEPLOYED_READBACK_PASSED', finishedAt=now(),
                  menuReadbackMatched=cfg_path.read_bytes()==new_cfg,
                  manifestReadbackMatched=md5_path.read_bytes()==new_md5,
                  USBLoaderHashesAfter=loader_after, internalProtectedAfter=protected_after,
                  default='Windows 11', timeoutSeconds=15,
                  entries=['Windows 11','macOS (existing internal OpenCore)','Ubuntu (existing 150 GiB system)','Original Ubuntu installer','Original Ubuntu safe graphics','UEFI firmware settings'],
                  installerImagesModified=False, physicalMenuAndSystemsStillRequireAcceptance=True)
    save_receipt(record)
    print(json.dumps({'receipt': str(RECEIPT), 'status': record['status'], 'menu': str(cfg_path), 'backup': str(usb_backup), 'default': record['default'], 'timeoutSeconds': 15, 'internalEFIUnchanged': True, 'USBLoadersUnchanged': True, 'restarted': False, 'physicalBootVerified': False}, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
