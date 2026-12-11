"""只读复核已完成的 ALIGN 部署；仅写本机结果，不修改实体 U 盘。"""
from pathlib import Path
import json
import runpy

ROOT = Path(__file__).resolve().parents[1]
d = runpy.run_path(str(ROOT / 'deploy-align-usb.py'))
load, check = d['load'], d['check']
plan, receipt = load(d['PLAN']), load(d['RECEIPT'])
check(receipt['status'] == 'ALIGN_USB_WRITTEN_UNBUFFERED_READBACK_VERIFIED', '部署回执状态不符')
check(receipt['usbWritten'] is True and receipt['physicalUEFITest'] is False, '部署回执边界状态不符')
check(receipt['target'] == d['TARGET'] and receipt['newSHA256'] == d['NEW_SHA'], '目标或新程序哈希不符')
check(receipt['oldSHA256'] == d['OLD_SHA'] and receipt['newBytes'] == d['NEW_BYTES'], '版本或大小不符')
check(receipt['localRollbackBackup'] == str(d['BACKUP'] / d['TARGET']), '回滚路径不符')
old = (d['BACKUP'] / d['TARGET']).read_bytes()
check(len(old) == d['OLD_BYTES'] and d['sha'](old) == d['OLD_SHA'] == receipt['localRollbackSHA256'], 'R3 回滚副本不符')
check(plan['status'] == 'ALIGN_LOCAL_BACKUP_READY_USB_UNCHANGED', '准备计划状态不符')
r3_inventory, _ = d['expected_r3_inventory']()
check(plan['protected'] == r3_inventory, '本次起点不等于已部署 R3 的完整清单')
check(d['validate_source']() == plan['validation'] == receipt['validation'], '源程序和验证记录变化')
info = d['identity'](receipt['identityBefore'])
check(all(info[k] == receipt['identityAfter'][k] for k in d['IDENTITY_KEYS']), '写后设备身份不符')
actual_target = d['read_uncached'](d['usbpath'](d['TARGET']))
check(len(actual_target) == d['NEW_BYTES'] and d['sha'](actual_target) == d['NEW_SHA'], '当前 U 盘菜单不符')
expected = dict(plan['protected'])
expected[d['TARGET']] = {'type': 'file', 'bytes': d['NEW_BYTES'], 'sha256': d['NEW_SHA']}
actual_inventory = d['inventory']()
check(actual_inventory == expected, '受保护目录或清单与预期不符')
env = d['read_uncached'](d['usbpath'](d['ENV']))
check(env == (d['BACKUP'] / d['ENV']).read_bytes() and d['sha'](env) == receipt['choiceEnvSHA256'], '默认环境块变化')
fields = dict(line.split(b'=', 1) for line in env.splitlines() if b'=' in line and not line.startswith(b'#'))
check(fields.get(b'triboot_choice') == b'none' and fields.get(b'triboot_default') == b'windows', '默认系统或一次性选择变化')
check(not d['usbpath'](d['TEMP']).exists(), '本次临时替换文件仍存在')
readbacks = {}
for name in (d['TARGET'], d['ASSETS'], d['ENV'], d['GRUB']):
    raw = d['read_uncached'](d['usbpath'](name))
    check(raw == (d['READBACK'] / name).read_bytes(), '本机读回副本不符：' + name)
    readbacks[name] = {'bytes': len(raw), 'sha256': d['sha'](raw)}
files = sum(item['type'] == 'file' for item in actual_inventory.values())
check(len(actual_inventory) == receipt['protectedEntryCount'] and files == receipt['protectedFileCount'], '清单数量不符')
check(receipt['protectedFilesUnchangedExceptPicker'] == files - 1, '未变化文件数不符')
check(all(receipt.get(k) is False for k in ('internalDiskWritten', 'BCDChanged', 'NVRAMChanged', 'bootOrderChanged', 'hostRebooted')), '操作边界回执异常')
summary = {'status': 'ALIGN_USB_POSTWRITE_INDEPENDENT_REVIEW_PASSED', 'reviewedAt': d['now'](),
           'finishedAt': receipt['finishedAt'], 'target': d['TARGET'], 'oldSHA256': d['OLD_SHA'],
           'newSHA256': d['NEW_SHA'], 'newBytes': len(actual_target),
           'protectedEntryCount': len(actual_inventory), 'protectedFileCount': files,
           'protectedFilesUnchangedExceptPicker': files - 1, 'inventoryScope': ['EFI/**', 'boot/**', 'md5sum.txt'],
           'choiceEnvSHA256': d['sha'](env), 'defaultSetting': fields[b'triboot_default'].decode('ascii'),
           'localRollbackSHA256': d['sha'](old), 'readbackFiles': readbacks,
           'currentIdentityMatches': True, 'r3BaselineMatches': True, 'temporaryFileAbsent': True,
           'physicalUEFITest': False, 'rollbackBackupLocalOnly': True, 'usbWritten': True,
           'unbufferedReadback': True, 'nvrambcdBootOrderChanged': False, 'hostRebooted': False}
output = d['STATE'] / 'align-handoff-check.json'
d['write_new'](output, (json.dumps(summary, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
