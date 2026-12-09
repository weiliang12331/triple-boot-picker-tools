"""仅更新已授权 SanDisk 上的 G1 菜单程序；先 --prepare，再 --apply。"""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import argparse
import ctypes
import hashlib
import json
import os
import subprocess
import sys

if sys.flags.optimize or not __debug__:
    raise RuntimeError('禁止优化模式跳过 U 盘身份和验证条件')
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
USB = Path('G:/')
PWSH = Path(r'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\powershell\pwsh.exe')
TARGET = 'EFI/TribootSnap/Picker.efi'
ENV = 'EFI/TribootSnap/choice.env'
OLD_SHA = 'daa163d317903cf406620c96f7d02cca9e9fc496548139b983dfa5b94990bd50'
NEW_SHA = 'b40d3a082b56cce37b2ebc40b78ddecfce66ca12458eeecf974195a1299c176d'
FIXED = {'EFI/TribootSnap/assets.bin': '87ee4c5a69d2eeb578fc5bf62fd84afe3cea16eb9c90b50b83a414c21b5734f0', 'boot/grub/grub.cfg': 'e42cb8a44a1b3cdde121a041335bbe0af138f7786ae669597aa0c5d7c1a66cda', 'md5sum.txt': '5449ff3db0d286161e0c35d897b2c5cf932c59b72718108658dc62f251655f7b'}
PLAN = ROOT / 'usb-g1-plan.json'
JOURNAL = ROOT / 'usb-g1-journal.jsonl'
RECEIPT = ROOT / 'usb-g1-receipt.json'
BACKUP = ROOT / 'usb-g1-backup'
USB_BACKUP = 'triboot-backup-g1-20261210/Picker.efi.before-G1'
USB_NOTE = 'triboot-backup-g1-20261210/README.txt'
TEMP = 'EFI/TribootSnap/Picker.G1-20261210.tmp'
IDENTITY_KEYS = ('DiskNumber', 'SerialNumber', 'BusType', 'Size', 'PartitionStyle', 'PartitionNumber', 'PartitionGuid', 'PartitionOffset', 'PartitionSize', 'VolumePath', 'VolumeSerial')


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def now():
    return datetime.now(timezone(timedelta(hours=8))).isoformat()


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_new(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    check(path.read_bytes() == data, '新增文件回读不一致：' + str(path))


def usbpath(relative):
    destination = USB / relative
    check(destination.resolve().is_relative_to(USB.resolve()), '路径超出授权 U 盘')
    for part in (destination, *destination.parents):
        if part == USB.parent:
            break
        if part.exists():
            check(not (part.lstat().st_file_attributes & 0x400), '拒绝重解析点：' + str(part))
    return destination


def identity(before=None):
    script = '''$ErrorActionPreference='Stop'
if ($PSVersionTable.PSVersion.Major -lt 7) { throw '要求 PowerShell 7' }
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$p=Get-Partition -DriveLetter G
$d=Get-Disk -Number $p.DiskNumber
$v=Get-Volume -DriveLetter G
$l=Get-CimInstance Win32_LogicalDisk | Where-Object DeviceID -eq 'G:'
[pscustomobject]@{PowerShell=$PSVersionTable.PSVersion.ToString();DiskNumber=$d.Number;SerialNumber=$d.SerialNumber;BusType=[string]$d.BusType;Size=$d.Size;IsBoot=$d.IsBoot;IsSystem=$d.IsSystem;IsReadOnly=$d.IsReadOnly;IsOffline=$d.IsOffline;PartitionStyle=[string]$d.PartitionStyle;PartitionNumber=$p.PartitionNumber;PartitionGuid=$p.Guid;PartitionOffset=$p.Offset;PartitionSize=$p.Size;VolumePath=$v.Path;FileSystem=$v.FileSystem;Remaining=$v.SizeRemaining;VolumeSerial=$l.VolumeSerialNumber} | ConvertTo-Json -Compress
'''
    result = subprocess.run([str(PWSH), '-NoLogo', '-NoProfile', '-NonInteractive', '-Command', script], capture_output=True, text=True, encoding='utf-8', check=True)
    data = json.loads(result.stdout.strip().lstrip('\ufeff'))
    check(data['DiskNumber'] == 2 and data['SerialNumber'].strip() == '01014653488660cbf4f4', 'U 盘磁盘编号或序列号不符')
    check(data['BusType'] == 'USB' and data['Size'] == 61530439680 and data['PartitionStyle'] == 'GPT', 'U 盘设备参数不符')
    check(data['PartitionNumber'] == 1 and data['PartitionGuid'].lower() == '{530ffed3-2e7b-4792-af0b-d793b147776c}', '分区身份不符')
    check(data['PartitionOffset'] == 1048576 and data['PartitionSize'] == 61529325568, '分区范围不符')
    check(data['VolumePath'].lower() == '\\\\?\\volume{530ffed3-2e7b-4792-af0b-d793b147776c}\\' and data['VolumeSerial'] == '111F3A1C', '卷身份不符')
    check(data['FileSystem'] == 'FAT32' and data['Remaining'] > 512 * 1024 * 1024, '文件系统或剩余空间不符')
    check(not any(data[k] for k in ('IsBoot', 'IsSystem', 'IsReadOnly', 'IsOffline')), '拒绝系统盘、启动盘、只读盘或离线盘')
    if before:
        check(all(data[k] == before[k] for k in IDENTITY_KEYS), '准备后 U 盘身份发生变化')
    return data


def read_uncached(path):
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    k.CreateFileW.restype = ctypes.c_void_p
    k.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32]
    k.VirtualAlloc.restype = ctypes.c_void_p
    k.ReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    k.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
    handle = k.CreateFileW(str(path), 0x80000000, 7, None, 3, 0x20000000 | 0x08000000, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    size = 1024 * 1024
    buffer = k.VirtualAlloc(None, size, 0x3000, 4)
    if not buffer:
        k.CloseHandle(handle)
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        chunks = []
        while True:
            amount = ctypes.c_uint32()
            if not k.ReadFile(handle, buffer, size, ctypes.byref(amount), None):
                raise ctypes.WinError(ctypes.get_last_error())
            if not amount.value:
                break
            chunks.append(ctypes.string_at(buffer, amount.value))
            if amount.value < size:
                break
        return b''.join(chunks)
    finally:
        k.VirtualFree(buffer, 0, 0x8000)
        k.CloseHandle(handle)


def inventory():
    files = {}
    for directory in ('EFI', 'boot/grub'):
        for path in sorted(usbpath(directory).rglob('*')):
            if path.is_file():
                relative = path.relative_to(USB).as_posix()
                data = read_uncached(usbpath(relative))
                files[relative] = {'bytes': len(data), 'sha256': sha(data)}
    data = read_uncached(usbpath('md5sum.txt'))
    files['md5sum.txt'] = {'bytes': len(data), 'sha256': sha(data)}
    return files


def validation():
    record = load(ROOT / 'verification.json')
    current = {p.name: sha(p.read_bytes()) for p in sorted((ROOT / 'src').iterdir()) if p.is_file()}
    check(record['status'] == 'DIAGNOSTIC_CANDIDATE_VERIFIED_NOT_FLICKER_FIXED', '候选验证状态不符')
    check(record['sourcesSHA256'] == current and record['binarySHA256'] == NEW_SHA, '当前源码或二进制证据不符')
    check(all(t['passed'] for t in record['nativeTests']) and record['isolatedQemu']['status'] == 'QEMU_DIAGNOSTIC_AND_SAVE_PASSED', '原生或 EFI 验证不符')
    grub = record['isolatedGrub']
    check(grub['status'] == 'PASSED' and grub['caseCount'] == grub['passedCases'] == 5, 'GRUB 五项验证未通过')
    check({c['case'] for c in grub['cases']} == {'save-escape', 'enter-windows', 'timeout-ubuntu', 'tools-firpe', 'main-firpe'} and all(c['status'] == 'PASSED' for c in grub['cases']), 'GRUB 用例不完整')
    check(record['vsyncImplemented'] is False and record['physicalUEFITest'] is False, '不能把诊断候选当作实机同步修复')
    check(sha((ROOT / 'stage' / TARGET).read_bytes()) == NEW_SHA, '待写入 EFI 与验证版本不一致')
    for name, digest in FIXED.items():
        if name != 'md5sum.txt':
            check(sha((ROOT / 'stage' / name).read_bytes()) == digest, '本地配套文件与验证版本不符')
    return {'verificationSHA256': sha((ROOT / 'verification.json').read_bytes()), 'sourcesSHA256': current, 'newPickerSHA256': NEW_SHA, 'grubReportSHA256': record['evidenceFileSHA256']['grub-report.json']}


def log(step, **data):
    with JOURNAL.open('ab') as stream:
        stream.write((json.dumps({'at': now(), 'step': step, **data}, ensure_ascii=False) + '\n').encode('utf-8'))
        stream.flush()
        os.fsync(stream.fileno())
    print(step, flush=True)


def replace(info, content, expected):
    check(sha(content) in (OLD_SHA, NEW_SHA) and expected in (OLD_SHA, NEW_SHA), '替换内容超出限定版本')
    identity(info)
    destination, temporary = usbpath(TARGET), usbpath(TEMP)
    check(destination.resolve() == Path('G:/' + TARGET).resolve() and temporary.resolve() == Path('G:/' + TEMP).resolve(), '替换目标解析路径不符')
    check(not temporary.exists() and sha(read_uncached(destination)) == expected, '临时文件已存在或替换前内容变化')
    write_new(temporary, content)
    check(read_uncached(temporary) == content, '临时程序无缓冲回读不符')
    identity(info)
    check(sha(read_uncached(destination)) == expected, '提交前目标内容发生变化')
    os.replace(temporary, destination)
    identity(info)
    check(read_uncached(destination) == content, '已更新程序无缓冲回读不符')


def prepare():
    check(not any(p.exists() for p in (PLAN, BACKUP, JOURNAL, RECEIPT)), '已有准备或执行记录，请先检查，禁止重放')
    proof = validation()
    info = identity()
    protected = inventory()
    check(protected[TARGET]['sha256'] == OLD_SHA, 'U 盘当前程序不是预期旧版')
    check(all(protected[name]['sha256'] == digest for name, digest in FIXED.items()), 'U 盘配套文件与验证版本不符')
    env = read_uncached(usbpath(ENV))
    check(len(env) == 1024 and env.startswith(b'# GRUB Environment Block\n') and b'triboot_choice=none\n' in env, '当前默认项环境块不符')
    check(any(('triboot_default=' + name + '\n').encode() in env for name in ('windows', 'macos', 'ubuntu')), '保存的默认系统无效')
    check(b'tribootsnap/picker.efi' not in read_uncached(usbpath('md5sum.txt')).lower(), '校验清单包含程序项，需要另行审查')
    check(not any(usbpath(name).exists() for name in (USB_BACKUP, USB_NOTE, TEMP)), '存在同名备份或临时文件')
    for name in (TARGET, ENV):
        write_new(BACKUP / name, read_uncached(usbpath(name)))
    identity(info)
    plan = {'status': 'G1_LOCAL_BACKUP_READY_USB_UNCHANGED', 'preparedAt': now(), 'identity': info, 'validation': proof, 'oldSHA256': OLD_SHA, 'newSHA256': NEW_SHA, 'protected': protected, 'choiceEnvSHA256': sha(env), 'usbWritten': False}
    write_new(PLAN, (json.dumps(plan, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(json.dumps({'结果': '已核对 U 盘身份和全部受保护文件，仅建立本地备份', 'protectedCount': len(protected), 'plan': str(PLAN), 'usbWritten': False}, ensure_ascii=False), flush=True)


def apply():
    check(not JOURNAL.exists() and not RECEIPT.exists(), '已开始执行更新，请检查回执，禁止重放')
    plan = load(PLAN)
    check(plan['status'] == 'G1_LOCAL_BACKUP_READY_USB_UNCHANGED' and plan['oldSHA256'] == OLD_SHA and plan['newSHA256'] == NEW_SHA, '准备记录不符')
    check(validation() == plan['validation'], '准备后源码或验证记录发生变化')
    info = identity(plan['identity'])
    check(inventory() == plan['protected'], '准备后受保护文件发生变化')
    check(not any(usbpath(name).exists() for name in (USB_BACKUP, USB_NOTE, TEMP)), '更新文件或备份已存在')
    old, new = (BACKUP / TARGET).read_bytes(), (ROOT / 'stage' / TARGET).read_bytes()
    check(sha(old) == OLD_SHA and sha(new) == NEW_SHA, '备份或新程序内容不符')
    check(sha((BACKUP / ENV).read_bytes()) == plan['choiceEnvSHA256'], '默认环境块备份不符')
    note = ('G1 屏幕取证候选更新：' + now() + '\r\n旧程序 SHA256：' + OLD_SHA + '\r\n新程序 SHA256：' + NEW_SHA + '\r\n备份保留用于回滚。只替换 Picker.efi；F2 显示只读诊断页。实机闪动尚未确认修复，不自动重启宿主。\r\n').encode('utf-8')
    log('开始更新', target=TARGET, oldSHA256=OLD_SHA, newSHA256=NEW_SHA)
    attempted = False
    try:
        for name, data in ((USB_BACKUP, old), (USB_NOTE, note)):
            identity(info)
            write_new(usbpath(name), data)
            check(read_uncached(usbpath(name)) == data, 'U 盘备份无缓冲回读不符')
        log('旧程序备份已核对')
        attempted = True
        replace(info, new, OLD_SHA)
        log('G1程序已写入并无缓冲读回')
        expected = dict(plan['protected'])
        expected[TARGET] = {'bytes': len(new), 'sha256': NEW_SHA}
        check(inventory() == expected, '受保护文件出现计划以外变化')
        check(read_uncached(usbpath(ENV)) == (BACKUP / ENV).read_bytes(), '默认值环境块发生变化')
        readback = ROOT / 'usb-readback'
        check(not readback.exists(), '存在未确认的读回副本')
        for name in (TARGET, 'EFI/TribootSnap/assets.bin', ENV, 'boot/grub/grub.cfg'):
            write_new(readback / name, read_uncached(usbpath(name)))
        after = identity(info)
        receipt = {'status': 'G1_USB_WRITTEN_UNBUFFERED_READBACK_VERIFIED', 'finishedAt': now(), 'target': TARGET, 'oldSHA256': OLD_SHA, 'newSHA256': NEW_SHA, 'newBytes': len(new), 'protectedCount': len(expected), 'protectedFilesUnchangedExceptPicker': len(expected) - 1, 'choiceEnvSHA256': plan['choiceEnvSHA256'], 'USBBackup': USB_BACKUP, 'localBackup': str(BACKUP), 'readbackStage': str(readback), 'validation': plan['validation'], 'identityBefore': info, 'identityAfter': after, 'unbufferedReadback': True, 'usbWritten': True, 'physicalUEFITest': False, 'vsyncImplemented': False, 'internalDiskWritten': False, 'BCDChanged': False, 'NVRAMChanged': False, 'bootOrderChanged': False, 'hostRebooted': False}
    except BaseException as exc:
        log('更新未通过', error=repr(exc), replaceAttempted=attempted)
        if attempted:
            identity(info)
            actual = read_uncached(usbpath(TARGET))
            if actual == new:
                replace(info, old, NEW_SHA)
                log('已回滚旧程序')
            elif actual != old:
                log('拒绝覆盖来源未知的当前程序', sha256=sha(actual))
        raise
    write_new(RECEIPT, (json.dumps(receipt, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    try:
        log('更新核验完成', receipt=str(RECEIPT))
    except OSError as exc:
        print('更新回执已保存；最后一条日志写入失败：' + repr(exc), file=sys.stderr)
    print(json.dumps({'结果': 'G1 已写入授权 U 盘并通过无缓冲回读，其他受保护文件和默认项保持一致', 'receipt': str(RECEIPT), 'protectedCount': len(expected), 'usbWritten': True, 'physicalUEFITest': False}, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare', action='store_true')
    mode.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    prepare() if args.prepare else apply()


if __name__ == '__main__':
    main()
