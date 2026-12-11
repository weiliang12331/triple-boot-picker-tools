"""已授权 SanDisk 的 ALIGN Picker.efi 单文件部署；先 --prepare，再 --apply。"""
from __future__ import annotations
from datetime import datetime, timezone, timedelta
from pathlib import Path
import argparse
import ctypes
import hashlib
import json
import os
import stat
import subprocess
import sys

if sys.flags.optimize or not __debug__:
    raise RuntimeError('禁止优化模式跳过 U 盘身份和验证条件')
sys.dont_write_bytecode = True

# 通过已核对的卷 GUID 访问文件；G: 只用于重复核验挂载身份。
USB = Path(os.environ['TRIBOOT_USB_VOLUME_PATH'])
TARGET = 'EFI/TribootSnap/Picker.efi'
ENV = 'EFI/TribootSnap/choice.env'
ASSETS = 'EFI/TribootSnap/assets.bin'
GRUB = 'boot/grub/grub.cfg'
MD5 = 'md5sum.txt'
OLD_SHA = '7e4bb9366079a79a8f52f4e58839b68d33786841147a2add58d4c0411c562532'
NEW_SHA = 'fbd237aa39eba2ea3401924222858a34bc7d9f97262a88634927cd8bebe2e07f'
OLD_BYTES = 570880
NEW_BYTES = 570880
ASSETS_SHA = '87ee4c5a69d2eeb578fc5bf62fd84afe3cea16eb9c90b50b83a414c21b5734f0'
GRUB_SHA = 'e42cb8a44a1b3cdde121a041335bbe0af138f7786ae669597aa0c5d7c1a66cda'
MD5_SHA = '5449ff3db0d286161e0c35d897b2c5cf932c59b72718108658dc62f251655f7b'
ENV_SHA = 'debdcd240dec3bde2ae825518de88cefed80f43b10c27fe8be0507ece5f56a34'
ROOT = Path(__file__).resolve().parent
SOURCE = Path(r'D:\DSH\gear-align-build-20261211\efi\align-final-20261211\diagnostic\Picker.efi')
VERIFICATION = ROOT / 'integration-summary.json'
PREVIEW = ROOT / 'preview-summary.json'
BUILD_REPORT = ROOT / 'evidence/build-report.json'
STATE = ROOT / 'deployment-local'
PLAN = STATE / 'align-plan.json'
JOURNAL = STATE / 'align-journal.jsonl'
RECEIPT = STATE / 'align-receipt.json'
BACKUP = STATE / 'align-local-backup'
READBACK = STATE / 'align-readback'
TEMP = 'EFI/TribootSnap/Picker.ALIGN-20261211.tmp'
PWSH = Path(r'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\powershell\pwsh.exe')
IDENTITY_KEYS = ('DiskNumber', 'SerialNumber', 'BusType', 'Size', 'PartitionStyle', 'PartitionNumber', 'PartitionGuid', 'PartitionOffset', 'PartitionSize', 'VolumePath', 'VolumeSerial', 'LogicalSectorSize', 'PhysicalSectorSize')
CHUNK = 1024 * 1024
REPARSE = 0x400
R3_STATE = Path(r'D:\DSH\project\三系统\gop-screen-R3-20261210-final\r3-usb-deployment')
R3_PLAN = R3_STATE / 'r3-plan.json'
R3_RECEIPT = R3_STATE / 'r3-receipt.json'
R3_PLAN_SHA = '3a098a292df44ee5eede4eaba3edd7b98b24febf051c5b9f32b928f0332d102b'
R3_RECEIPT_SHA = '0bc7fca36ca079ea9369751ad18bef2bc47eadd03cf22dbc0f85729825b64293'


def check(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def now() -> str:
    return datetime.now(timezone(timedelta(hours=8))).isoformat()


def load(path: Path):
    return json.loads(path.read_text(encoding='utf-8'))


def usbpath(relative: str) -> Path:
    rel = Path(relative)
    check(not rel.is_absolute() and all(part not in ('..', '') for part in rel.parts), 'U 盘相对路径无效')
    destination = USB / rel
    root = USB.resolve()
    check(destination.resolve().is_relative_to(root), '路径超出授权 U 盘')
    current = USB
    for part in rel.parts:
        current = current / part
        if current.exists():
            check(not (current.lstat().st_file_attributes & REPARSE), '拒绝重解析点：' + str(current))
    return destination


def identity(before=None):
    script = r'''$ErrorActionPreference='Stop'
if ($PSVersionTable.PSVersion.Major -lt 7) { throw '要求 PowerShell 7' }
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$p=Get-Partition -DriveLetter G
$d=Get-Disk -Number $p.DiskNumber
$v=Get-Volume -DriveLetter G
$l=Get-CimInstance Win32_LogicalDisk | Where-Object DeviceID -eq 'G:'
[pscustomobject]@{PowerShell=$PSVersionTable.PSVersion.ToString();DiskNumber=$d.Number;SerialNumber=$d.SerialNumber;BusType=[string]$d.BusType;Size=$d.Size;IsBoot=$d.IsBoot;IsSystem=$d.IsSystem;IsReadOnly=$d.IsReadOnly;IsOffline=$d.IsOffline;PartitionStyle=[string]$d.PartitionStyle;PartitionNumber=$p.PartitionNumber;PartitionGuid=$p.Guid;PartitionOffset=$p.Offset;PartitionSize=$p.Size;VolumePath=$v.Path;FileSystem=$v.FileSystem;Remaining=$v.SizeRemaining;VolumeSerial=$l.VolumeSerialNumber;LogicalSectorSize=$d.LogicalSectorSize;PhysicalSectorSize=$d.PhysicalSectorSize} | ConvertTo-Json -Compress
'''
    result = subprocess.run([str(PWSH), '-NoLogo', '-NoProfile', '-NonInteractive', '-Command', script], capture_output=True, text=True, encoding='utf-8', check=True)
    data = json.loads(result.stdout.strip().lstrip('\ufeff'))
    check(data['DiskNumber'] == 2 and data['SerialNumber'].strip() == os.environ['TRIBOOT_USB_SERIAL'], 'U 盘磁盘编号或序列号不符')
    check(data['BusType'] == 'USB' and data['Size'] == 61530439680 and data['PartitionStyle'] == 'GPT', 'U 盘设备参数不符')
    check(data['PartitionNumber'] == 1 and data['PartitionGuid'].lower() == os.environ['TRIBOOT_USB_PARTITION_GUID'].lower(), '分区身份不符')
    check(data['PartitionOffset'] == 1048576 and data['PartitionSize'] == 61529325568, '分区范围不符')
    check(data['VolumePath'].lower().rstrip('\\') == str(USB).lower().rstrip('\\') and data['VolumeSerial'] == os.environ['TRIBOOT_USB_VOLUME_SERIAL'], '卷身份不符')
    check(data['FileSystem'] == 'FAT32', '文件系统不符')
    check(type(data['Remaining']) is int and data['Remaining'] >= 0, '剩余空间状态未知')
    for key in ('IsBoot', 'IsSystem', 'IsReadOnly', 'IsOffline'):
        check(type(data.get(key)) is bool and data[key] is False, '设备状态未知或不安全：' + key)
    for key in IDENTITY_KEYS:
        check(key in data and data[key] is not None, '设备身份字段缺失或未知：' + key)
    for key in ('DiskNumber', 'Size', 'PartitionNumber', 'PartitionOffset', 'PartitionSize', 'LogicalSectorSize', 'PhysicalSectorSize'):
        check(type(data[key]) is int, '设备身份数值字段类型无效：' + key)
    for key in ('SerialNumber', 'BusType', 'PartitionStyle', 'PartitionGuid', 'VolumePath', 'VolumeSerial'):
        check(type(data[key]) is str, '设备身份文本字段类型无效：' + key)
    check(data['LogicalSectorSize'] in (512, 4096) and 0 < data['PhysicalSectorSize'] <= 4096, '扇区大小不支持安全无缓冲访问')
    check(CHUNK % data['LogicalSectorSize'] == 0 and CHUNK % data['PhysicalSectorSize'] == 0, '无缓冲块大小未对齐设备扇区')
    if before:
        check(all(data[k] == before[k] for k in IDENTITY_KEYS), '准备后 U 盘身份发生变化')
    return data


def read_uncached(path: Path) -> bytes:
    st = path.lstat()
    check(not (st.st_file_attributes & REPARSE) and stat.S_ISREG(st.st_mode), '无缓冲读取目标不是普通文件：' + str(path))
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    k.CreateFileW.restype = ctypes.c_void_p
    k.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32]
    k.VirtualAlloc.restype = ctypes.c_void_p
    k.ReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p]
    k.ReadFile.restype = ctypes.c_int
    k.GetFileSizeEx.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_longlong)]
    k.GetFileSizeEx.restype = ctypes.c_int
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    k.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
    # 只允许其他句柄也读，不允许本次读期间被改写或删除。
    handle = k.CreateFileW(str(path), 0x80000000, 1, None, 3, 0x20000000 | 0x08000000, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    buffer = k.VirtualAlloc(None, CHUNK, 0x3000, 4)
    if not buffer:
        k.CloseHandle(handle)
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        initial = ctypes.c_longlong()
        if not k.GetFileSizeEx(handle, ctypes.byref(initial)):
            raise ctypes.WinError(ctypes.get_last_error())
        expected = initial.value
        check(expected >= 0, '文件长度无效：' + str(path))
        chunks = []
        total = 0
        while total < expected:
            amount = ctypes.c_uint32()
            if not k.ReadFile(handle, buffer, CHUNK, ctypes.byref(amount), None):
                raise ctypes.WinError(ctypes.get_last_error())
            count = amount.value
            check(count > 0, '无缓冲读取提前遇到 EOF：' + str(path))
            check(count <= expected - total, '读取期间文件长度增加：' + str(path))
            if count < CHUNK and total + count < expected:
                raise RuntimeError('文件长度以内出现短读，拒绝按 EOF 处理：' + str(path))
            chunks.append(ctypes.string_at(buffer, count))
            total += count
        final = ctypes.c_longlong()
        if not k.GetFileSizeEx(handle, ctypes.byref(final)):
            raise ctypes.WinError(ctypes.get_last_error())
        check(total == expected and final.value == expected, '无缓冲读取长度与文件长度不符：' + str(path))
        return b''.join(chunks)
    finally:
        k.VirtualFree(buffer, 0, 0x8000)
        k.CloseHandle(handle)


def write_new(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    check(path.read_bytes() == data, '新增文件回读不一致：' + str(path))


def inventory() -> dict:
    files = {}
    for root_name in ('EFI', 'boot'):
        root = usbpath(root_name)
        root_stat = root.lstat()
        check(not (root_stat.st_file_attributes & REPARSE) and stat.S_ISDIR(root_stat.st_mode), '启动目录缺失或不是普通目录：' + root_name)
        files[root_name + '/'] = {'type': 'directory'}
        stack = [(root_name, root)]
        while stack:
            relative_dir, directory = stack.pop()
            with os.scandir(directory) as scan:
                entries = sorted(scan, key=lambda item: item.name.casefold())
            for entry in entries:
                relative = relative_dir + '/' + entry.name
                path = usbpath(relative)
                info = entry.stat(follow_symlinks=False)
                check(not (info.st_file_attributes & REPARSE), '受保护目录中发现重解析点：' + relative)
                if stat.S_ISDIR(info.st_mode):
                    files[relative + '/'] = {'type': 'directory'}
                    stack.append((relative, path))
                elif stat.S_ISREG(info.st_mode):
                    data = read_uncached(path)
                    files[relative] = {'type': 'file', 'bytes': len(data), 'sha256': sha(data)}
                else:
                    raise RuntimeError('受保护目录中发现非普通文件：' + relative)
    data = read_uncached(usbpath(MD5))
    files[MD5] = {'type': 'file', 'bytes': len(data), 'sha256': sha(data)}
    return dict(sorted(files.items(), key=lambda item: item[0].casefold()))


def log(step: str, **data) -> None:
    with JOURNAL.open('ab') as stream:
        stream.write((json.dumps({'at': now(), 'step': step, **data}, ensure_ascii=False) + '\n').encode('utf-8'))
        stream.flush()
        os.fsync(stream.fileno())
    print(step, flush=True)


def safe_log(step: str, **data) -> None:
    try:
        log(step, **data)
    except BaseException as error:
        try:
            print('日志写入失败：' + repr(error), file=sys.stderr, flush=True)
        except BaseException:
            pass


def expected_r3_inventory():
    # Do not silently accept pre-existing changes as a new baseline.
    check(sha(R3_PLAN.read_bytes()) == R3_PLAN_SHA and sha(R3_RECEIPT.read_bytes()) == R3_RECEIPT_SHA,
          '既有 R3 计划或成功回执发生变化')
    plan, receipt = load(R3_PLAN), load(R3_RECEIPT)
    check(plan['status'] == 'R3_LOCAL_BACKUP_READY_USB_UNCHANGED' and
          receipt['status'] == 'R3_USB_WRITTEN_UNBUFFERED_READBACK_VERIFIED', '既有 R3 证据状态不符')
    check(receipt['target'] == TARGET and receipt['newSHA256'] == OLD_SHA and
          receipt['newBytes'] == OLD_BYTES and receipt['unbufferedReadback'] is True,
          '部署前 R3 版本与既有成功回执不符')
    check(receipt['inventoryScope'] == ['EFI/**', 'boot/**', 'md5sum.txt'], 'R3 清单范围不符')
    check(receipt['choiceEnvSHA256'] == plan['choiceEnvSHA256'] == ENV_SHA, 'R3 默认环境块证据不符')
    expected = dict(plan['protected'])
    check(expected[TARGET]['sha256'] == receipt['oldSHA256'], 'R3 原计划菜单条目不符')
    expected[TARGET] = {'type': 'file', 'bytes': OLD_BYTES, 'sha256': OLD_SHA}
    check(len(expected) == receipt['protectedEntryCount'] and
          sum(i['type'] == 'file' for i in expected.values()) == receipt['protectedFileCount'], 'R3 清单数量不符')
    return expected, receipt


def validate_source():
    check(SOURCE.is_file() and VERIFICATION.is_file() and PREVIEW.is_file(), '候选源文件或本次验证记录不存在')
    new = SOURCE.read_bytes()
    check(len(new) == NEW_BYTES and sha(new) == NEW_SHA, '候选源程序哈希或大小不符')
    preview, record, build = load(PREVIEW), load(VERIFICATION), load(BUILD_REPORT)
    check(preview['status'] == 'ALIGNMENT_PREVIEW_VERIFIED', '预览未验证')
    check(record['status'] == 'ALIGN_ISOLATED_INTEGRATION_PASSED', '本次隔离启动验证未通过')
    check(record['binarySHA256'] == NEW_SHA and record['binaryBytes'] == NEW_BYTES, '隔离验证版本不符')
    check(record['qemuPassed'] is True and record['grubPassed'] is True and
          record['grubPassedCases'] == 5 and record['qemuStopped'] is True, '隔离检查不完整或 guest 尚未停止')
    check(all(record[k] is False for k in ('physicalUEFITest', 'usbWritten', 'hostDrivesExposed', 'networkExposed')),
          '不能将隔离验证当作实体运行')
    check(build['status'] == 'EFI_ALIGN_COMPILED_AND_PE_CHECKED' and build['liveSourcesMatchSnapshot'], '构建未验证')
    check(build['binaries']['diagnostic']['sha256'] == NEW_SHA and build['binaries']['diagnostic']['passed'], '构建版本不符')
    check(build['sourcesSHA256'] == preview['sourcesSHA256'], '测试及构建源不一致')
    for name, digest in preview['sourcesSHA256'].items():
        check(sha((ROOT / 'src' / name).read_bytes()) == digest, '生产源已变化：' + name)
    for name, digest in preview['evidenceSHA256'].items():
        check(sha((ROOT / 'evidence' / name).read_bytes()) == digest, '原生验证证据已变化：' + name)
    for name, digest in record['evidenceSHA256'].items():
        relative = Path(name)
        check(not relative.is_absolute() and '..' not in relative.parts, '隔离证据路径无效')
        check(sha((ROOT / relative).read_bytes()) == digest, '隔离验证证据已变化：' + name)
    return {'verificationSHA256': sha(VERIFICATION.read_bytes()), 'previewSHA256': sha(PREVIEW.read_bytes()),
            'buildReportSHA256': sha(BUILD_REPORT.read_bytes()), 'sourceSHA256': NEW_SHA, 'sourceBytes': NEW_BYTES}


def prepare() -> None:
    check(not STATE.exists(), 'ALIGN 状态目录已存在，先检查其内容，禁止重放')
    proof = validate_source()
    expected, r3_receipt = expected_r3_inventory()
    info = identity(r3_receipt['identityAfter'])
    check(info['Remaining'] > 512 * 1024 * 1024, '部署前剩余空间不足')
    protected = inventory()
    check(protected == expected, '当前 EFI、boot 或 md5sum.txt 与已成功部署 R3 的完整预期清单不符')
    check(TARGET in protected and protected[TARGET]['sha256'] == OLD_SHA and protected[TARGET]['bytes'] == OLD_BYTES, 'U 盘当前程序不是预期 R3 版本')
    check(ASSETS in protected and protected[ASSETS]['sha256'] == ASSETS_SHA, 'assets.bin 与授权基线不符')
    check(GRUB in protected and protected[GRUB]['sha256'] == GRUB_SHA, 'grub.cfg 与授权基线不符')
    check(MD5 in protected and protected[MD5]['sha256'] == MD5_SHA, 'md5sum.txt 与授权基线不符')
    env = read_uncached(usbpath(ENV))
    check(sha(env) == ENV_SHA and len(env) == 1024 and env.startswith(b'# GRUB Environment Block\n') and b'triboot_choice=none\n' in env, '当前默认项环境块不符')
    check(any(('triboot_default=' + name + '\n').encode() in env for name in ('windows', 'macos', 'ubuntu')), '保存的默认系统无效')
    check(b'tribootsnap/picker.efi' not in read_uncached(usbpath(MD5)).lower(), '校验清单包含程序项，需要另行审查')
    check(not usbpath(TEMP).exists(), '存在同名临时文件')
    check(identity(info) == info, '建立本地备份前设备身份或状态发生变化')
    STATE.mkdir(parents=True, exist_ok=False)
    old = read_uncached(usbpath(TARGET))
    check(len(old) == OLD_BYTES and sha(old) == OLD_SHA, '备份前菜单程序变化')
    write_new(BACKUP / TARGET, old)
    write_new(BACKUP / ENV, env)
    check((BACKUP / TARGET).read_bytes() == old and (BACKUP / ENV).read_bytes() == env, '本地回滚备份复核失败')
    check(inventory() == protected and read_uncached(usbpath(ENV)) == env, '准备本地回滚副本期间 U 盘内容发生变化')
    identity(info)
    plan = {'status': 'ALIGN_LOCAL_BACKUP_READY_USB_UNCHANGED', 'preparedAt': now(), 'identity': info, 'validation': proof, 'oldSHA256': OLD_SHA, 'newSHA256': NEW_SHA, 'protected': protected, 'choiceEnvSHA256': sha(env), 'usbWritten': False, 'target': TARGET, 'rollbackBackup': str(BACKUP / TARGET), 'inventoryScope': ['EFI/**', 'boot/**', 'md5sum.txt']}
    write_new(PLAN, (json.dumps(plan, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(json.dumps({'结果': 'ALIGN 源程序、U 盘身份与 EFI/boot 全目录已核对；本地回滚备份和计划已建立，U 盘未写入', 'protectedEntryCount': len(protected), 'plan': str(PLAN), 'rollbackBackup': str(BACKUP / TARGET), 'usbWritten': False}, ensure_ascii=False), flush=True)


def remove_our_temp(info, content: bytes, created_id: tuple) -> None:
    temporary = usbpath(TEMP)
    if not temporary.exists():
        return
    identity(info)
    check(sha(read_uncached(usbpath(TARGET))) in (OLD_SHA, NEW_SHA), '目标来源未知，停止清理 U 盘')
    meta = temporary.lstat()
    check((meta.st_dev, meta.st_ino) == created_id and meta.st_ino != 0, '临时文件不是本次创建的对象，拒绝删除')
    raw = temporary.read_bytes()
    check(len(raw) <= len(content) and content.startswith(raw), '临时文件内容来源不明，拒绝删除')
    # usbpath 已检查解析后绝对路径和所有已存在的父目录。
    temporary.unlink()
    check(not temporary.exists(), '临时文件清理失败')


def replace(info, content: bytes, expected: str, transaction=None) -> None:
    check(sha(content) in (OLD_SHA, NEW_SHA) and expected in (OLD_SHA, NEW_SHA), '替换内容超出限定版本')
    identity(info)
    destination, temporary = usbpath(TARGET), usbpath(TEMP)
    check(not temporary.exists() and sha(read_uncached(destination)) == expected, '临时文件已存在或替换前内容变化')
    created_id = None
    try:
        with temporary.open('xb') as stream:
            meta = os.fstat(stream.fileno())
            created_id = (meta.st_dev, meta.st_ino)
            check(meta.st_ino != 0, '文件系统没有提供可靠的临时文件身份')
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        check(read_uncached(temporary) == content, '临时程序无缓冲回读不符')
        identity(info)
        check(sha(read_uncached(destination)) == expected, '提交前目标内容发生变化')
        meta = temporary.lstat()
        check((meta.st_dev, meta.st_ino) == created_id and not (meta.st_file_attributes & REPARSE), '临时文件身份或类型发生变化')
        if transaction is not None:
            transaction['renameAttempted'] = True
        os.replace(temporary, destination)
        identity(info)
        check(read_uncached(destination) == content, '已更新程序无缓冲回读不符')
    except BaseException:
        if created_id is not None and temporary.exists():
            try:
                remove_our_temp(info, content, created_id)
            except BaseException as cleanup_error:
                safe_log('本次临时文件未能清理，保留等待只读核查', error=repr(cleanup_error))
        raise


def write_receipt(payload: bytes) -> None:
    staged = STATE / 'align-receipt.json.tmp'
    check(not RECEIPT.exists() and not staged.exists(), '回执路径已存在，拒绝覆盖')
    write_new(staged, payload)
    os.replace(staged, RECEIPT)


def apply() -> None:
    check(PLAN.exists() and not JOURNAL.exists() and not RECEIPT.exists(), '准备记录不存在或已开始执行，禁止重放')
    plan = load(PLAN)
    check(plan['status'] == 'ALIGN_LOCAL_BACKUP_READY_USB_UNCHANGED' and plan['oldSHA256'] == OLD_SHA and plan['newSHA256'] == NEW_SHA, '准备记录不符')
    check(plan['target'] == TARGET and plan['inventoryScope'] == ['EFI/**', 'boot/**', 'md5sum.txt'], '准备记录中的目标或清点范围不符')
    proof = validate_source()
    check(proof == plan['validation'], '准备后 ALIGN 源程序或验证记录发生变化')
    info = identity(plan['identity'])
    check(info['Remaining'] > 512 * 1024 * 1024, '部署前剩余空间不足')
    check(inventory() == plan['protected'], '准备后 EFI、boot 或 md5sum.txt 中的受保护内容发生变化')
    check(not usbpath(TEMP).exists(), 'U 盘临时路径已存在')
    old, new = (BACKUP / TARGET).read_bytes(), SOURCE.read_bytes()
    check(sha(old) == OLD_SHA and len(old) == OLD_BYTES and sha(new) == NEW_SHA and len(new) == NEW_BYTES, 'R3 回滚备份或 ALIGN 程序内容不符')
    check(sha((BACKUP / ENV).read_bytes()) == plan['choiceEnvSHA256'], '默认环境块备份不符')
    check(read_uncached(usbpath(TARGET)) == old and read_uncached(usbpath(ENV)) == (BACKUP / ENV).read_bytes(), '当前菜单或默认环境块与本地回滚副本不符')
    # 独占创建一次性事务标记；第二个进程即使通过预检，也没有写入或回滚权。
    write_new(JOURNAL, b'')
    log('开始 ALIGN 单文件升级', target=TARGET, oldSHA256=OLD_SHA, newSHA256=NEW_SHA, localRollbackSHA256=sha(old))
    transaction = {'renameAttempted': False}
    try:
        replace(info, new, OLD_SHA, transaction)
        log('ALIGN 程序已写入并无缓冲读回')
        expected = dict(plan['protected'])
        expected[TARGET] = {'type': 'file', 'bytes': len(new), 'sha256': NEW_SHA}
        check(inventory() == expected, 'EFI、boot 或 md5sum.txt 中出现计划以外变化')
        check(read_uncached(usbpath(ENV)) == (BACKUP / ENV).read_bytes(), '默认值环境块发生变化')
        check(not usbpath(TEMP).exists(), '替换后的 U 盘临时文件仍残留')
        for name in (TARGET, ASSETS, ENV, GRUB):
            data = read_uncached(usbpath(name))
            write_new(READBACK / name, data)
            check((READBACK / name).read_bytes() == data, '本地读回副本与 U 盘不符：' + name)
        after = identity(info)
        file_count = sum(item.get('type') == 'file' for item in expected.values())
        receipt = {'status': 'ALIGN_USB_WRITTEN_UNBUFFERED_READBACK_VERIFIED', 'finishedAt': now(), 'target': TARGET, 'oldSHA256': OLD_SHA, 'newSHA256': NEW_SHA, 'newBytes': len(new), 'protectedEntryCount': len(expected), 'protectedFileCount': file_count, 'protectedFilesUnchangedExceptPicker': file_count - 1, 'inventoryScope': ['EFI/**', 'boot/**', 'md5sum.txt'], 'choiceEnvSHA256': plan['choiceEnvSHA256'], 'localRollbackBackup': str(BACKUP / TARGET), 'localRollbackSHA256': sha(old), 'readbackStage': str(READBACK), 'validation': plan['validation'], 'identityBefore': info, 'identityAfter': after, 'unbufferedReadback': True, 'usbWritten': True, 'physicalUEFITest': False, 'vsyncImplemented': False, 'internalDiskWritten': False, 'BCDChanged': False, 'NVRAMChanged': False, 'bootOrderChanged': False, 'hostRebooted': False}
        log('ALIGN 文件和受保护清单复核通过，正在保存回执', receipt=str(RECEIPT))
    except BaseException as exc:
        safe_log('ALIGN 升级未通过', error=repr(exc), **transaction)
        if transaction['renameAttempted']:
            try:
                identity(info)
                actual = read_uncached(usbpath(TARGET))
                if actual == new:
                    replace(info, old, NEW_SHA)
                    safe_log('Picker 已恢复为部署前程序')
                    baseline_restored = inventory() == plan['protected']
                    safe_log('回滚后只读清单复核', baselineRestored=baseline_restored)
                elif actual != old:
                    safe_log('拒绝覆盖来源未知的当前程序', sha256=sha(actual))
            except BaseException as recovery_error:
                safe_log('自动回滚未能确认', error=repr(recovery_error))
        raise
    # USB 核验通过后的本地回执持久化不触发 USB 回滚，避免成功回执与实物矛盾。
    try:
        write_receipt((json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    except BaseException as receipt_error:
        safe_log('USB 已核验为 ALIGN，回执持久化异常；保持 U 盘状态并等待只读核查', error=repr(receipt_error))
        raise
    print(json.dumps({'结果': 'ALIGN 已写入授权 SanDisk；EFI 和 boot 全目录、md5sum.txt 与默认环境块复核通过，并完成无缓冲读回', 'receipt': str(RECEIPT), 'protectedEntryCount': len(expected), 'usbWritten': True, 'physicalUEFITest': False}, ensure_ascii=False), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare', action='store_true')
    mode.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    prepare() if args.prepare else apply()


if __name__ == '__main__':
    main()
