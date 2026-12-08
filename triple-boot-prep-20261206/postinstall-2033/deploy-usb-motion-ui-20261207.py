"""One-shot guarded TriBoot Motion USB deployment, prepared in the workspace only.

No argument: strictly read-only preflight, including release/runtime-evidence gates.
--apply: use the existing authorization for this same USB; never reboot or prompt.
--verify-after-flush: strictly read-only verification; prints its report to stdout.

Only four staged release paths are deployed. The existing EFI/boot loaders are
protected. Backup pairs, one md5sum.txt entry, and a new usage note are the only
additional USB writes. Interrupted attempts must be inspected, never replayed.
This script does not create release-manifest.json or validation-summary.json.
"""
from __future__ import annotations

import argparse
import ast
import ctypes
from ctypes import wintypes
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import uuid

BASE = Path(__file__).resolve().parent
M = BASE / 'usb-motion-ui-20261207'
STAGE = M / 'stage'
B = BASE / 'boot-final-20261207'
USB = Path('G:/')
RELEASE = M / 'release-manifest.json'
VALIDATION = M / 'validation-summary.json'
RECEIPT = B / 'usb-motion-deployment-20261207.json'
BACKUP = B / 'usb-motion-backup-20261207'
USB_BACKUP = USB / 'triboot-backup-motion-20261207'
MOTION_DIR = USB / 'EFI/TribootMotion'
NOTE = USB / 'TRIBOOT-MOTION-20261207.txt'
CFG_REL = 'boot/grub/grub.cfg'
CFG = USB / CFG_REL
MD5 = USB / 'md5sum.txt'
HELPER_SOURCE = BASE / 'deploy-usb-triboot-menu-20261207.py'
V2_RECEIPT = B / 'usb-visual-v2-deployment-20261207.json'
GRAPHICAL_RECEIPT = B / 'usb-graphical-repair-deployment-20261207.json'
ORIGINAL_RECEIPT = B / 'usb-triboot-deployment-20261207.json'
MODULE_BASELINE = B / 'usb-manifest-verification-20261207-120453-a623ce33b98143eb9abfc81bf666b572.json'
V2_MANIFEST = BASE / 'usb-visual-v2-20261207/manifest.json'
OLD_THEME_MANIFEST = BASE / 'usb-graphical-repair-20261207/manifest.json'
EXPECTED_VOLUME = '\\\\?\\Volume{530ffed3-2e7b-4792-af0b-d793b147776c}\\'
PRIOR_CFG_SHA256 = 'cbe8c2de32992e889be703984ae22ea18db02e0a54f85971c5417178b6e3b288'
PRIOR_MD5_SHA256 = 'a913a76c6835484d256830488c5f5d2f1b95c6baadf013981d43e7a6e9a5abd9'
RELEASE_PATHS = (
    'EFI/TribootMotion/Picker.efi',
    'EFI/TribootMotion/assets.bin',
    'EFI/TribootMotion/choice.env',
    CFG_REL,
)
REQUIRED_TESTS = (
    'productionPE', 'timeout15s', 'motionFrames', 'keyboardNavigation',
    'rescueNavigation', 'choicePersistence', 'grubReturnDispatch',
    'escapeFallback', 'missingAssetsFallback', 'malformedAssetsFallback',
    'writeFailureFallback', 'staleChoiceReset',
)
MODULES = (
    'boot', 'terminal', 'normal', 'part_gpt', 'fat', 'search',
    'search_fs_uuid', 'efi_gop', 'gfxterm', 'gfxmenu', 'png', 'font',
    'chain', 'ext2', 'gzio', 'linux', 'sleep', 'test', 'efifwsetup', 'loadenv',
)
INTERNAL_PROTECTED = {
    'H:\\EFI\\Microsoft\\Boot\\bootmgfw.efi': '4bb32c300df0815d8b6c54a0d3793ae1d78fcdc07f8e2b9f831289b2eb109092',
    'H:\\EFI\\OC\\OpenCore.efi': '298be0bf72b6a97900c18334f2fe17f454409aff240ecbd6d0bb6710a5923f74',
    'H:\\EFI\\OC\\config.plist': 'c145ff43c580e320d9b9b48852022829b906c8251327ebbf8695fb53ca8cc7db',
}
USB_LOADERS = {
    'EFI\\boot\\bootx64.efi': '4c89145e958cf592a6f16552eadf112ef2c1c525e2435c2761e6a99fa88188b3',
    'EFI\\boot\\grubx64.efi': 'dc505a15c1bd97878eede212a052a1bfb2f610176a5401a3679877c536fdcd62',
    'EFI\\boot\\mmx64.efi': '5f9fc41db3dfe3b581fc20cae696af82c5ca21e96071ec9c4c28ee4a15f989d8',
}
BACKUP_CFG_NAME = 'grub.cfg.before-motion'
BACKUP_MD5_NAME = 'md5sum.txt.before-motion'
SUCCESS = 'MOTION_WRITTEN_READBACK_PASSED_NOT_BOOT_VERIFIED'
READ_PHASE = 'START'
_IDENTITY = None
EXECUTION = {'receiptCreatedByThisRun': False, 'USBWriteAttempted': False,
             'USBWritten': False, 'USBWriteOutcome': 'NOT_ATTEMPTED'}

NOTE_BYTES = '''三系统原生动画菜单（TriBoot Motion，2026-12-07）

原 USB EFI/boot 启动器保持原样；新界面位于 EFI/TribootMotion。
GRUB 启动原生界面后读取同一 U 盘的 choice.env，只分派既有白名单入口。
默认 Windows 11，生产倒计时为15秒；键盘选择、救援子菜单与 ESC 静态回退已纳入发布运行测试。
运行测试是在本地模拟环境进行，不等于本机物理 UEFI 启动、实际动画流畅性或三系统启动验收。

菜单切换前的 V2 grub.cfg 与 md5sum.txt 备份在 triboot-backup-motion-20261207。
更早的全部主题及三代备份仍保留。新增界面3文件和 GRUB 菜单共4个发布文件；
原948条 md5sum.txt 仅更新 grub.cfg 对应一行，不把新增文件混入原介质清单。
本次没有修改原 USB EFI 启动器、内部 EFI 配置、BCD、NVRAM 或分区，也不会自动重启。
choice.env 是界面运行时的选择状态文件；任何实机运行后的状态变化应先检查，不能盲目重放部署。

文件 fsync 与读回通过不等于物理启动或整体验收通过。
physicalUEFITest=false；wholeAcceptance=false；restart=false。
''' .encode('utf-8-sig')


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def md5(data):
    return hashlib.md5(data).hexdigest()


def now():
    return datetime.now().astimezone().isoformat()


def encoded(record):
    return (json.dumps(record, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def phase(name):
    global READ_PHASE
    READ_PHASE = name


def exists(path):
    return os.path.lexists(path)


def safe_relative(value):
    require(isinstance(value, str) and value, 'Empty/non-string relative path')
    parts = PurePosixPath(value).parts
    require('\\' not in value and ':' not in value and not value.startswith('/')
            and all(p not in ('', '.', '..') for p in value.split('/'))
            and PurePosixPath(value).as_posix() == value and bool(parts),
            'Unsafe relative path: ' + repr(value))
    return value


def guarded_path(path, anchor):
    """Reject traversal, symlinks, junctions, and changed resolved parents."""
    path, anchor = Path(path), Path(anchor)
    lexical = Path(os.path.abspath(path))
    root = Path(os.path.abspath(anchor))
    require(lexical == path and root == anchor, 'Non-absolute/non-canonical guarded path')
    require(lexical.is_relative_to(root), 'Path escaped its allowed root: ' + str(path))
    require(path.resolve(strict=False) == lexical, 'Resolved path differs: ' + str(path))
    for candidate in (path, *path.parents):
        if exists(candidate):
            info = candidate.lstat()
            require(not stat.S_ISLNK(info.st_mode)
                    and not (getattr(info, 'st_file_attributes', 0) & 0x400),
                    'Reparse/symlink path rejected: ' + str(candidate))
    return path


def read_regular(path, anchor):
    guarded_path(path, anchor)
    require(path.is_file(), 'Required regular file missing: ' + str(path))
    return path.read_bytes()


def read_input(ctx, path):
    data = read_regular(path, BASE)
    name = str(path)
    digest = sha(data)
    old = ctx['inputSHA256'].get(name)
    require(old is None or old == digest, 'Input changed while loading: ' + name)
    ctx['inputSHA256'][name] = digest
    return data


def json_input(ctx, path):
    value = json.loads(read_input(ctx, path).decode('utf-8-sig'))
    require(isinstance(value, dict), 'JSON object required: ' + str(path))
    return value


def unchanged_inputs(ctx):
    for name, digest in ctx['inputSHA256'].items():
        require(sha(read_regular(Path(name), BASE)) == digest,
                'Validated input changed since preflight: ' + name)


def load_identity(ctx):
    """Compile only the existing identity function; never import a deployment main."""
    global _IDENTITY
    source = read_input(ctx, HELPER_SOURCE).decode('utf-8-sig')
    tree = ast.parse(source, filename=str(HELPER_SOURCE))
    functions = [node for node in tree.body
                 if isinstance(node, ast.FunctionDef) and node.name == 'identity']
    require(len(functions) == 1 and not functions[0].decorator_list,
            'Existing identity helper missing or decorated')
    function = functions[0]
    require(not function.args.args and not function.args.defaults,
            'Unexpected identity helper signature')
    namespace = {'ctypes': ctypes, 'wintypes': wintypes, 'EXPECTED_VOLUME': EXPECTED_VOLUME}
    isolated = ast.fix_missing_locations(ast.Module(body=[function], type_ignores=[]))
    exec(compile(isolated, str(HELPER_SOURCE) + ':identity_only', 'exec'), namespace)
    _IDENTITY = namespace['identity']
    ctx['identityHelperSHA256'] = sha(ast.get_source_segment(source, function).encode('utf-8'))


def identity():
    require(_IDENTITY is not None, 'Existing identity helper was not loaded')
    _IDENTITY()


def checked_rows(rows, allowed, expected_count):
    require(isinstance(rows, list) and len(rows) == expected_count,
            'Unexpected manifest row count')
    seen = set()
    for row in rows:
        require(isinstance(row, dict) and set(row) == {'path', 'bytes', 'SHA256'},
                'Manifest rows must have exactly path, bytes, SHA256')
        rel = safe_relative(row['path'])
        require(rel in allowed and rel not in seen, 'Unexpected/duplicate manifest target: ' + rel)
        require(type(row['bytes']) is int and row['bytes'] > 0,
                'Invalid manifest byte count: ' + rel)
        require(isinstance(row['SHA256'], str)
                and re.fullmatch('[0-9a-f]{64}', row['SHA256']) is not None,
                'Invalid manifest SHA256: ' + rel)
        seen.add(rel)
    require(seen == set(allowed), 'Manifest target set differs')
    return rows


def load_release(ctx):
    phase('LOAD_RELEASE_MANIFEST')
    manifest = json_input(ctx, RELEASE)
    rows = checked_rows(manifest.get('files'), RELEASE_PATHS, 4)
    phase('LOAD_RUNTIME_VALIDATION')
    validation = json_input(ctx, VALIDATION)
    require(validation.get('status') == 'MOTION_RELEASE_VALIDATION_PASSED',
            'Motion release validation has not passed')
    require(validation.get('releaseFiles') == rows,
            'Validation releaseFiles must exactly equal release manifest files')
    require(validation.get('physicalUEFITest') is False,
            'Validation must explicitly record physicalUEFITest=false (emulator/runtime tests only)')
    tests = validation.get('tests')
    require(isinstance(tests, dict) and set(tests) == set(REQUIRED_TESTS),
            'Incomplete/unexpected runtime tests; required IDs: ' + ', '.join(REQUIRED_TESTS))
    evidence_digests = {}
    for name in REQUIRED_TESTS:
        test = tests[name]
        require(isinstance(test, dict) and test.get('passed') is True,
                'Runtime test did not pass: ' + name)
        evidence = test.get('evidence')
        require(isinstance(evidence, list) and evidence
                and all(isinstance(item, str) for item in evidence),
                'Runtime evidence list missing: ' + name)
        require(len(evidence) == len(set(evidence)), 'Duplicate evidence path in test: ' + name)
        for rel in evidence:
            safe_relative(rel)
            target = M / rel
            guarded_path(target, M)
            data = read_input(ctx, target)
            require(bool(data), 'Empty runtime evidence: ' + rel)
            evidence_digests[rel] = sha(data)
    for field, expected in (('priorMenuSHA256', PRIOR_CFG_SHA256),
                            ('priorManifestSHA256', PRIOR_MD5_SHA256)):
        require(field not in manifest or manifest[field] == expected,
                'Release predecessor differs: ' + field)
    phase('VALIDATE_FOUR_STAGED_FILES')
    require(STAGE.is_dir(), 'Release staging directory missing')
    guarded_path(STAGE, BASE)
    actual = set()
    for path in STAGE.rglob('*'):
        guarded_path(path, STAGE)
        require(path.is_dir() or path.is_file(), 'Non-regular staged entry: ' + str(path))
        if path.is_file():
            actual.add(path.relative_to(STAGE).as_posix())
    require(actual == set(RELEASE_PATHS), 'Staging must contain exactly the four release files')
    staged = {}
    for row in rows:
        data = read_input(ctx, STAGE / row['path'])
        require(len(data) == row['bytes'] and sha(data) == row['SHA256'],
                'Staged release digest/length mismatch: ' + row['path'])
        staged[row['path']] = data
    pristine_env = b'# GRUB Environment Block\ntriboot_choice=none\n'
    pristine_env += b'#' * (1024 - len(pristine_env))
    require(staged['EFI/TribootMotion/choice.env'] == pristine_env,
            'Release choice.env is not the pristine 1024-byte none state')
    require(sha(staged[CFG_REL]) != PRIOR_CFG_SHA256, 'Motion wrapper equals the prior V2 menu')
    ctx.update(release=manifest, validation=validation, staged=staged,
               runtimeEvidenceSHA256=evidence_digests)


def load_baselines(ctx):
    phase('LOAD_EXISTING_IDENTITY_AND_BASELINES')
    load_identity(ctx)
    v2 = json_input(ctx, V2_RECEIPT)
    graphical = json_input(ctx, GRAPHICAL_RECEIPT)
    original = json_input(ctx, ORIGINAL_RECEIPT)
    baseline = json_input(ctx, MODULE_BASELINE)
    require(v2.get('status') == 'VISUAL_V2_WRITTEN_READBACK_PASSED_NOT_BOOT_VERIFIED'
            and v2.get('all33PackageFilesReadbackMatched') is True,
            'Prior V2 deployment did not complete readback')
    require(v2.get('newMenuSHA256') == PRIOR_CFG_SHA256
            and v2.get('newManifestSHA256') == PRIOR_MD5_SHA256,
            'Prior V2 fixed digests differ')
    for prior in (v2, graphical, original):
        require(prior.get('USBVolume') == EXPECTED_VOLUME, 'Prior USB volume differs')
        require(prior.get('internalProtectedBefore') == INTERNAL_PROTECTED
                and prior.get('internalProtectedAfter') == INTERNAL_PROTECTED,
                'Prior internal protected baseline differs')
    for prior in (v2, graphical):
        require(prior.get('USBLoadersBefore') == USB_LOADERS
                and prior.get('USBLoadersAfter') == USB_LOADERS,
                'Prior original USB loader baseline differs')
    require(original.get('USBLoaderHashesBefore') == USB_LOADERS
            and original.get('USBLoaderHashesAfter') == USB_LOADERS,
            'Original USB loader baseline differs')
    require(baseline.get('allManifestFilesMatched') is True
            and baseline.get('manifestFileCount') == 948
            and baseline.get('matchedCount') == 948 and baseline.get('failedCount') == 0
            and baseline.get('volumeGuid') == EXPECTED_VOLUME
            and baseline.get('manifestSHA256') == original['originalManifestSHA256'],
            'Original 948-file baseline was not successful')
    baseline_rows = baseline.get('files')
    require(isinstance(baseline_rows, list) and len(baseline_rows) == 948,
            'Original module baseline file count differs')
    rowmap = {row['path']: row for row in baseline_rows}
    require(len(rowmap) == 948, 'Duplicate original baseline path')
    for name in MODULES:
        rel = 'boot/grub/x86_64-efi/' + name + '.mod'
        row = rowmap.get(rel, {})
        require(row.get('matched') is True and row.get('actualMD5') == row.get('expectedMD5')
                and isinstance(row.get('size'), int) and row['size'] > 0,
                'Required module lacks a successful original baseline: ' + name)
    v2_manifest = json_input(ctx, V2_MANIFEST)
    v2_rows = v2_manifest.get('files')
    require(v2_rows == v2.get('packageFiles') and isinstance(v2_rows, list)
            and len(v2_rows) == 33 and len({r['path'] for r in v2_rows}) == 33,
            'V2 manifest and deployed 33-file receipt differ')
    v2_themes = [row for row in v2_rows if row['path'] != CFG_REL]
    require(len(v2_themes) == 32
            and all(safe_relative(r['path']).startswith('boot/grub/themes/triboot-visual-v2-20261207/')
                    for r in v2_themes), 'V2 theme target scope differs')
    cfg_rows = [r for r in v2_rows if r['path'] == CFG_REL]
    require(len(cfg_rows) == 1 and cfg_rows[0]['SHA256'] == PRIOR_CFG_SHA256,
            'V2 manifest menu baseline differs')
    old_theme = json_input(ctx, OLD_THEME_MANIFEST)
    old_themes = [r for r in old_theme['files'] if r['path'] != CFG_REL]
    require(len(old_themes) == 17 and len({r['path'] for r in old_themes}) == 17
            and all(safe_relative(r['path']).startswith('boot/grub/themes/triboot/')
                    for r in old_themes), 'Original theme target scope differs')
    generations = [
        (original, B / 'usb-triboot-deployment-20261207', USB / 'triboot-backup-20261207',
         [('grub.cfg.original', original['originalMenuSHA256']),
          ('md5sum.txt.original', original['originalManifestSHA256'])]),
        (graphical, B / 'usb-graphical-repair-backup-20261207', USB / 'triboot-backup-graphical-repair-20261207',
         [('grub.cfg.failed-console-version', original['deployedMenuSHA256']),
          ('md5sum.txt.before-graphical-repair', original['deployedManifestSHA256'])]),
        (v2, B / 'usb-visual-v2-backup-20261207', USB / 'triboot-backup-visual-v2-20261207',
         [('grub.cfg.before-visual-v2', v2['priorMenuSHA256']),
          ('md5sum.txt.before-visual-v2', v2['priorManifestSHA256'])]),
    ]
    require(v2['priorMenuSHA256'] == graphical['newMenuSHA256']
            and v2['priorManifestSHA256'] == graphical['newManifestSHA256'],
            'Prior backup chain differs')
    for prior, local, usb, pairs in generations:
        require(Path(prior['backupDirectory']) == local
                and Path(prior['USBBackupDirectory']) == usb,
                'Unexpected old backup directory in receipt')
        for name, digest in pairs:
            data = read_input(ctx, local / name)
            require(sha(data) == digest, 'Existing local backup differs: ' + str(local / name))
    for name, digest in (('grub.cfg.deployed', original['deployedMenuSHA256']),
                         ('md5sum.txt.deployed', original['deployedManifestSHA256'])):
        require(sha(read_input(ctx, generations[0][1] / name)) == digest,
                'Original local deployed snapshot differs: ' + name)
    original_md5 = read_input(ctx, generations[0][1] / 'md5sum.txt.original')
    ctx.update(v2=v2, graphical=graphical, original=original, moduleRows=rowmap,
               v2Themes=v2_themes, oldThemes=old_themes, generations=generations,
               originalMD5=original_md5)


def md5_rows(data):
    require(isinstance(data, bytes), 'md5sum.txt must be bytes')
    rows = {}
    for line in data.decode('utf-8-sig').splitlines():
        match = re.fullmatch(r'([0-9a-f]{32}) [ *](.+)', line)
        require(match is not None, 'Malformed md5sum.txt row')
        rel = match[2].removeprefix('./')
        safe_relative(rel)
        require(rel not in rows, 'Duplicate md5sum.txt path: ' + rel)
        rows[rel] = match[1]
    require(len(rows) == 948, 'md5sum.txt must retain all original 948 entries')
    return rows


def rewrite_cfg_md5(before, new_cfg):
    """Replace only the 32 digest bytes of the unique cfg row, preserving all else."""
    md5_rows(before)
    lines = before.splitlines(keepends=True)
    changed = 0
    for i, raw in enumerate(lines):
        bom = b'\xef\xbb\xbf' if i == 0 and raw.startswith(b'\xef\xbb\xbf') else b''
        body = raw[len(bom):]
        match = re.fullmatch(rb'([0-9a-f]{32}) [ *](?:\./)?boot/grub/grub\.cfg(?:\r?\n)?', body)
        if match:
            lines[i] = bom + md5(new_cfg).encode('ascii') + body[32:]
            changed += 1
    require(changed == 1, 'grub.cfg checksum row is not unique')
    after = b''.join(lines)
    before_rows, after_rows = md5_rows(before), md5_rows(after)
    require(before_rows.keys() == after_rows.keys()
            and all(before_rows[k] == after_rows[k] for k in before_rows if k != CFG_REL)
            and after_rows[CFG_REL] == md5(new_cfg), 'Unexpected checksum row change')
    return after


def check_original_manifest(ctx, current, cfg):
    before = md5_rows(ctx['originalMD5'])
    after = md5_rows(current)
    require(before.keys() == after.keys()
            and [name for name in before if before[name] != after[name]] == [CFG_REL],
            'Original 948-entry checksum set changed beyond grub.cfg')
    require(after[CFG_REL] == md5(cfg), 'Current grub.cfg checksum differs')
    require(current == rewrite_cfg_md5(ctx['originalMD5'], cfg),
            'Manifest bytes differ beyond the original cfg digest')


def protected_snapshot(ctx):
    identity()
    internal = {name: sha(read_regular(Path(name), Path('H:/')))
                for name in INTERNAL_PROTECTED}
    loaders = {name: sha(read_regular(USB / name, USB)) for name in USB_LOADERS}
    require(internal == INTERNAL_PROTECTED, 'Protected internal EFI SHA256 changed')
    require(loaders == USB_LOADERS, 'Original USB EFI loader SHA256 changed')
    bcd = Path('H:/EFI/Microsoft/Boot/BCD')
    guarded_path(bcd, Path('H:/'))
    require(bcd.is_file(), 'Live Windows BCD missing (existence check only; no direct hash)')
    themes = {}
    for row in ctx['oldThemes'] + ctx['v2Themes']:
        data = read_regular(USB / row['path'], USB)
        require(len(data) == row['bytes'] and sha(data) == row['SHA256'],
                'Preserved theme changed: ' + row['path'])
        themes[row['path']] = sha(data)
    backups = {}
    for prior, local, usb, pairs in ctx['generations']:
        for name, digest in pairs:
            local_data = read_regular(local / name, BASE)
            usb_data = read_regular(usb / name, USB)
            require(sha(local_data) == digest and usb_data == local_data,
                    'Preserved backup changed: ' + str(usb / name))
            backups[str(local / name)] = digest
            backups[str(usb / name)] = digest
    modules = {}
    for name in MODULES:
        rel = 'boot/grub/x86_64-efi/' + name + '.mod'
        data = read_regular(USB / rel, USB)
        row = ctx['moduleRows'][rel]
        require(len(data) == row['size'] and md5(data) == row['actualMD5'],
                'Original required GRUB module changed: ' + name)
        modules[rel] = {'bytes': len(data), 'MD5': md5(data), 'SHA256': sha(data)}
    identity()
    return {'internalProtected': internal, 'USBLoaders': loaders,
            'preservedThemeFiles': themes, 'preservedBackupFiles': backups,
            'requiredGRUBModules': modules, 'liveBCDFilePresent': True,
            'BCDDirectHashNotPerformed': True}


def load_context():
    ctx = {'inputSHA256': {}}
    load_release(ctx)
    load_baselines(ctx)
    return ctx


def preflight():
    phase('CHECK_ONE_SHOT_WORKSPACE_PATHS')
    require(B.is_dir(), 'Existing boot-final output directory missing')
    guarded_path(B, BASE)
    require(not exists(RECEIPT), 'Deployment receipt exists: inspect it; do not replay')
    require(not exists(BACKUP), 'New local backup already exists: inspect; do not replay')
    ctx = load_context()
    phase('CHECK_SAME_USB_IDENTITY')
    identity()
    phase('CHECK_NEW_USB_PATHS_ABSENT')
    for path in (USB_BACKUP, MOTION_DIR, NOTE):
        guarded_path(path, USB)
        require(not exists(path), 'New USB target already exists; do not replay: ' + str(path))
    for folder in (USB, USB / 'EFI', CFG.parent):
        guarded_path(folder, USB)
        require(folder.is_dir(), 'Existing USB parent directory missing: ' + str(folder))
    phase('CHECK_FIXED_ACTIVE_CFG_AND_MANIFEST')
    old_cfg, old_md5 = read_regular(CFG, USB), read_regular(MD5, USB)
    require(sha(old_cfg) == PRIOR_CFG_SHA256, 'Active menu is not the fixed V2 predecessor')
    require(sha(old_md5) == PRIOR_MD5_SHA256, 'Active md5sum.txt is not the fixed V2 predecessor')
    check_original_manifest(ctx, old_md5, old_cfg)
    new_md5 = rewrite_cfg_md5(old_md5, ctx['staged'][CFG_REL])
    check_original_manifest(ctx, new_md5, ctx['staged'][CFG_REL])
    phase('CHECK_PROTECTED_EFI_THEMES_BACKUPS_AND_20_MODULES')
    protected = protected_snapshot(ctx)
    phase('RECHECK_VALIDATED_INPUTS')
    unchanged_inputs(ctx)
    ctx.update(oldCFG=old_cfg, oldMD5=old_md5, newMD5=new_md5, protectedBefore=protected)
    phase('READ_ONLY_PREFLIGHT_PASSED')
    return ctx


def same_parent_token(path, anchor):
    guarded_path(path, anchor)
    require(path.parent.is_dir(), 'Atomic/write parent missing: ' + str(path.parent))
    info = path.parent.stat()
    return str(path.parent.resolve(strict=True)), info.st_dev, info.st_ino


def file_token(path):
    info = path.stat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def write_new(path, data, anchor, on_usb=False):
    guarded_path(path, anchor)
    require(path.parent.is_dir(), 'New file parent missing: ' + str(path.parent))
    require(not exists(path), 'Refuse to overwrite an existing path: ' + str(path))
    parent = same_parent_token(path, anchor)
    if on_usb:
        identity()
    with path.open('xb') as handle:
        require(handle.write(data) == len(data), 'Short write: ' + str(path))
        handle.flush()
        os.fsync(handle.fileno())
    require(same_parent_token(path, anchor) == parent, 'Parent changed during new file write')
    require(read_regular(path, anchor) == data, 'New file fsync/readback differs: ' + str(path))


def mkdir_new(path, anchor, on_usb=False):
    guarded_path(path, anchor)
    require(not exists(path) and path.parent.is_dir(), 'New directory already exists/parent missing')
    parent = same_parent_token(path, anchor)
    if on_usb:
        identity()
    path.mkdir()
    require(path.is_dir() and same_parent_token(path, anchor) == parent,
            'New directory parent/readback differs')
    guarded_path(path, anchor)


def atomic_replace(path, old, new, anchor, on_usb=False, temporary=None, progress=None):
    """Compare twice, check parent identity, then replace in that same parent.

    No unknown observed contents are overwritten. No restore/cleanup is attempted
    on failure; a started replace may have taken effect and requires inspection.
    """
    step = progress if progress is not None else lambda value: None
    tmp = temporary or path.with_name(path.name + '.motion-' + uuid.uuid4().hex + '.tmp')
    require(tmp.parent == path.parent, 'Atomic temporary file is outside target parent')
    step('CHECK_EXPECTED_SOURCE')
    parent = same_parent_token(path, anchor)
    require(read_regular(path, anchor) == old, 'Concurrent source modification: ' + str(path))
    token = file_token(path)
    step('WRITE_AND_FSYNC_TEMPORARY')
    write_new(tmp, new, anchor, on_usb)
    tmp_token = file_token(tmp)
    step('RECHECK_SOURCE_PARENT_AND_REPLACE')
    if on_usb:
        identity()
    require(same_parent_token(path, anchor) == parent
            and same_parent_token(tmp, anchor) == parent,
            'Atomic target/temporary parent changed')
    require(file_token(path) == token and read_regular(path, anchor) == old,
            'Source changed during temporary preparation: ' + str(path))
    require(file_token(tmp) == tmp_token and read_regular(tmp, anchor) == new,
            'Atomic temporary file changed: ' + str(tmp))
    if on_usb:
        identity()
    require(file_token(path) == token and read_regular(path, anchor) == old,
            'Concurrent contents immediately before atomic replacement: ' + str(path))
    require(same_parent_token(path, anchor) == parent,
            'Atomic parent changed immediately before replacement')
    os.replace(tmp, path)
    step('REPLACED_CHECKING_READBACK')
    require(same_parent_token(path, anchor) == parent and read_regular(path, anchor) == new,
            'Atomic replacement readback differs: ' + str(path))
    step('REPLACEMENT_READBACK_PASSED')


class Journal:
    """Only this process's exclusively reserved receipt may be advanced."""
    def __init__(self, record):
        self.record = record
        self.last_bytes = None
        self.owned = False
        self.active = None

    def reserve(self):
        data = encoded(self.record)
        # Ownership starts after exclusive creation, even if fsync/readback fails.
        guarded_path(RECEIPT, BASE)
        with RECEIPT.open('xb') as handle:
            self.owned = True
            EXECUTION['receiptCreatedByThisRun'] = True
            require(handle.write(data) == len(data), 'Short initial receipt write')
            handle.flush()
            os.fsync(handle.fileno())
        require(read_regular(RECEIPT, BASE) == data, 'Initial receipt readback differs')
        self.last_bytes = data

    def save(self):
        require(self.owned and self.last_bytes is not None, 'Receipt is not safely reserved')
        data = encoded(self.record)
        atomic_replace(RECEIPT, self.last_bytes, data, BASE)
        self.last_bytes = data

    def stage(self, name):
        EXECUTION['phase'] = name
        self.record.update(status='APPLYING', phase=name, phaseStartedAt=now())
        self.save()

    def substep(self, name):
        require(self.active is not None, 'No active operation for journal substep')
        self.active['substep'] = name
        self.active['substepAt'] = now()
        self.save()

    def run(self, name, path, action, on_usb=False, **details):
        self.stage(name)
        operation = {'index': len(self.record['operations']) + 1, 'phase': name,
                     'path': str(path), 'onUSB': on_usb, 'state': 'STARTED',
                     'startedAt': now(), **details}
        self.active = operation
        self.record['operations'].append(operation)
        self.record['activeOperation'] = operation['index']
        if on_usb:
            self.record['USBWriteAttempted'] = True
            EXECUTION['USBWriteAttempted'] = True
            if EXECUTION['USBWritten'] is False:
                EXECUTION['USBWritten'] = None  # A started mutation may fail after changing bytes.
                self.record['USBWritten'] = None
            EXECUTION['USBWriteOutcome'] = 'MAY_HAVE_PARTIALLY_OCCURRED'
            self.record['USBWriteOutcome'] = EXECUTION['USBWriteOutcome']
        self.save()
        action()
        operation.update(state='READBACK_PASSED', finishedAt=now())
        if on_usb:
            self.record['USBWritten'] = True
            EXECUTION['USBWritten'] = True
            EXECUTION['USBWriteOutcome'] = 'OBSERVED_WRITE_AND_READBACK_PASSED'
            self.record['USBWriteOutcome'] = EXECUTION['USBWriteOutcome']
        self.record.update(lastSuccessfulStage=name, activeOperation=None)
        self.save()
        self.active = None

    def fail(self, error):
        self.record.update(status='MOTION_APPLY_FAILED_OR_INTERRUPTED', failedAt=now(),
                           failedPhase=self.record.get('phase'),
                           error={'type': type(error).__name__, 'message': str(error)},
                           USBWriteOutcome=EXECUTION['USBWriteOutcome'],
                           USBWritePossiblyPartial=(EXECUTION['USBWriteAttempted']
                               and EXECUTION['USBWriteOutcome'] != 'ALL_AUTHORIZED_WRITES_READBACK_PASSED'),
                           automaticReplay=False, automaticRestore=False)
        if self.active is not None:
            if self.active['state'] != 'READBACK_PASSED':
                self.active['state'] = 'FAILED_OR_INTERRUPTED_INSPECT_OBSERVED_BYTES'
            self.active['errorAt'] = now()
        try:
            identity()
            observed = {}
            for path in (CFG, MD5, NOTE, *(USB / rel for rel in RELEASE_PATHS[:3])):
                guarded_path(path, USB)
                if path.is_file():
                    data = path.read_bytes()
                    observed[str(path)] = {'bytes': len(data), 'SHA256': sha(data)}
                else:
                    observed[str(path)] = {'exists': exists(path)}
            self.record['failureReadOnlyObservation'] = {'observedAt': now(), 'files': observed}
        except BaseException as observation_error:
            self.record['failureReadOnlyObservation'] = {
                'errorType': type(observation_error).__name__, 'message': str(observation_error)}
        # These are local writes only. Never overwrite changed/unknown receipt bytes.
        try:
            self.save()
        except BaseException as receipt_error:
            self.record['failureReceiptPersistenceError'] = {
                'type': type(receipt_error).__name__, 'message': str(receipt_error)}
            fallback = B / ('usb-motion-failure-' + uuid.uuid4().hex + '.json')
            try:
                write_new(fallback, encoded(self.record), BASE)
                self.record['separateFailureRecord'] = str(fallback)
            except BaseException as fallback_error:
                self.record['separateFailureRecordError'] = {
                    'type': type(fallback_error).__name__, 'message': str(fallback_error)}


def verify_motion_backups(ctx):
    for folder, anchor in ((BACKUP, BASE), (USB_BACKUP, USB)):
        require(read_regular(folder / BACKUP_CFG_NAME, anchor) == ctx['oldCFG'],
                'Motion pre-deployment cfg backup differs: ' + str(folder))
        require(read_regular(folder / BACKUP_MD5_NAME, anchor) == ctx['oldMD5'],
                'Motion pre-deployment manifest backup differs: ' + str(folder))


def verify_current(ctx):
    identity()
    for rel in RELEASE_PATHS:
        require(read_regular(USB / rel, USB) == ctx['staged'][rel],
                'Release file readback differs: ' + rel)
    cfg, current_md5 = read_regular(CFG, USB), read_regular(MD5, USB)
    require(current_md5 == ctx['newMD5'], 'Deployed md5sum.txt differs')
    check_original_manifest(ctx, current_md5, cfg)
    verify_motion_backups(ctx)
    require(read_regular(NOTE, USB) == NOTE_BYTES, 'Motion USB usage note differs')
    protected = protected_snapshot(ctx)
    require(protected == ctx['protectedBefore'], 'Protected snapshot changed across deployment')
    unchanged_inputs(ctx)
    identity()
    return protected


def nonphysical_flags():
    return {'physicalUEFITest': False, 'physicalMotionUIVerified': False,
            'physicalNewVersionVerified': False, 'physicalCountdownSeconds': None,
            'WindowsBootPassed': None, 'OpenCoreBootPassed': None, 'UbuntuBootPassed': None,
            'wholeAcceptance': False, 'wholeAcceptancePassed': False,
            'restart': False, 'restartRequested': False,
            'BCDModified': False, 'BCDDirectHashNotPerformed': True,
            'NVRAMModified': False, 'partitionModified': False,
            'internalEFIModified': False, 'originalUSBLoadersOverwritten': False,
            'nativeRepairApplied': False}


def apply():
    ctx = preflight()  # No receipt or USB write is permitted before every gate passes.
    record = {
        'startedAt': now(), 'status': 'PREPARED_NO_USB_WRITE_YET',
        'phase': 'RESERVE_ONE_SHOT_RECEIPT', 'lastSuccessfulStage': 'READ_ONLY_PREFLIGHT_PASSED',
        'doNotReplay': True, 'automaticReplay': False, 'automaticRestore': False,
        'USBVolume': EXPECTED_VOLUME, 'FATUUID': '111F-3A1C',
        'userAuthorization': 'Previously authorized reversible deployment to this same SanDisk; no new prompt, no restart.',
        'sourcePackage': str(M), 'sourceStage': str(STAGE),
        'releaseManifest': str(RELEASE), 'validationSummary': str(VALIDATION),
        'releaseManifestSHA256': ctx['inputSHA256'][str(RELEASE)],
        'validationSummarySHA256': ctx['inputSHA256'][str(VALIDATION)],
        'releaseFiles': ctx['release']['files'], 'requiredRuntimeTests': list(REQUIRED_TESTS),
        'runtimeEvidenceSHA256': ctx['runtimeEvidenceSHA256'],
        'validatedInputSHA256': ctx['inputSHA256'],
        'identityHelperSHA256': ctx['identityHelperSHA256'],
        'priorMenuSHA256': sha(ctx['oldCFG']), 'newMenuSHA256': sha(ctx['staged'][CFG_REL]),
        'priorManifestSHA256': sha(ctx['oldMD5']), 'newManifestSHA256': sha(ctx['newMD5']),
        'backupDirectory': str(BACKUP), 'USBBackupDirectory': str(USB_BACKUP),
        'backupFiles': [BACKUP_CFG_NAME, BACKUP_MD5_NAME],
        'newMotionDirectory': 'EFI/TribootMotion', 'newMotionDirectoryPreexisted': False,
        'usageNote': str(NOTE), 'usageNoteSHA256': sha(NOTE_BYTES),
        'originalManifestEntries': 948, 'onlyOriginalChecksumChange': CFG_REL,
        'V2ThemeFileCount': 32, 'originalThemeFileCount': 17,
        'requiredGRUBModules': list(MODULES), 'requiredGRUBModuleCount': 20,
        'protectedBefore': ctx['protectedBefore'],
        'internalProtectedBefore': ctx['protectedBefore']['internalProtected'],
        'USBLoadersBefore': ctx['protectedBefore']['USBLoaders'],
        'liveBCDFilePresent': True, 'USBWriteAttempted': False, 'USBWritten': False,
        'USBWriteOutcome': 'NOT_ATTEMPTED',
        'writesAllowed': [*(str(USB / rel) for rel in RELEASE_PATHS), str(MD5),
                          str(USB_BACKUP), str(NOTE)],
        'operations': [], 'activeOperation': None,
        'default': 'Windows 11', 'timeoutSeconds': 15,
        'runtimeTestsArePhysicalUEFITests': False,
        **nonphysical_flags(),
    }
    journal = Journal(record)
    failed = None
    try:
        journal.reserve()
        journal.run('CREATE_LOCAL_BACKUP_DIRECTORY', BACKUP,
                    lambda: mkdir_new(BACKUP, BASE))
        for name, data in ((BACKUP_CFG_NAME, ctx['oldCFG']), (BACKUP_MD5_NAME, ctx['oldMD5'])):
            path = BACKUP / name
            journal.run('BACKUP_LOCAL_' + name, path,
                        lambda p=path, d=data: write_new(p, d, BASE), SHA256=sha(data))
        journal.stage('RECHECK_BEFORE_FIRST_USB_WRITE')
        identity()
        unchanged_inputs(ctx)
        require(read_regular(CFG, USB) == ctx['oldCFG']
                and read_regular(MD5, USB) == ctx['oldMD5'],
                'Active cfg/manifest changed after preflight')
        require(protected_snapshot(ctx) == ctx['protectedBefore'],
                'Protected files changed before USB backup')
        journal.run('CREATE_USB_BACKUP_DIRECTORY', USB_BACKUP,
                    lambda: mkdir_new(USB_BACKUP, USB, True), True)
        for name, data in ((BACKUP_CFG_NAME, ctx['oldCFG']), (BACKUP_MD5_NAME, ctx['oldMD5'])):
            path = USB_BACKUP / name
            journal.run('BACKUP_USB_' + name, path,
                        lambda p=path, d=data: write_new(p, d, USB, True), True, SHA256=sha(data))
        journal.stage('VERIFY_BOTH_FSYNC_BACKUP_PAIRS')
        verify_motion_backups(ctx)
        record.update(backupsVerifiedAt=now(), backupsFsyncAndReadbackPassed=True)
        journal.save()
        journal.run('CREATE_NEW_MOTION_DIRECTORY', MOTION_DIR,
                    lambda: mkdir_new(MOTION_DIR, USB, True), True)
        for rel in RELEASE_PATHS[:3]:
            data, path = ctx['staged'][rel], USB / rel
            journal.run('COPY_NEW_' + Path(rel).name, path,
                        lambda p=path, d=data: write_new(p, d, USB, True), True, SHA256=sha(data))
        journal.stage('VERIFY_THREE_NEW_FILES_BEFORE_MENU_SWITCH')
        for rel in RELEASE_PATHS[:3]:
            require(read_regular(USB / rel, USB) == ctx['staged'][rel],
                    'New motion file changed before menu switch: ' + rel)
        verify_motion_backups(ctx)
        unchanged_inputs(ctx)
        require(read_regular(MD5, USB) == ctx['oldMD5'], 'Manifest changed before menu switch')
        tmp = CFG.with_name(CFG.name + '.motion-' + uuid.uuid4().hex + '.tmp')
        journal.run('ATOMIC_SWITCH_GRUB_CFG', CFG,
                    lambda: atomic_replace(CFG, ctx['oldCFG'], ctx['staged'][CFG_REL],
                                           USB, True, tmp, journal.substep), True,
                    temporaryPath=str(tmp), priorSHA256=sha(ctx['oldCFG']),
                    newSHA256=sha(ctx['staged'][CFG_REL]))
        record['menuWrittenAt'] = now()
        journal.save()
        journal.stage('CHECK_BEFORE_SINGLE_MANIFEST_ROW_UPDATE')
        require(read_regular(CFG, USB) == ctx['staged'][CFG_REL],
                'New menu changed before manifest switch')
        unchanged_inputs(ctx)
        tmp = MD5.with_name(MD5.name + '.motion-' + uuid.uuid4().hex + '.tmp')
        journal.run('ATOMIC_UPDATE_ONLY_CFG_MD5_ROW', MD5,
                    lambda: atomic_replace(MD5, ctx['oldMD5'], ctx['newMD5'],
                                           USB, True, tmp, journal.substep), True,
                    temporaryPath=str(tmp), priorSHA256=sha(ctx['oldMD5']),
                    newSHA256=sha(ctx['newMD5']))
        record['manifestWrittenAt'] = now()
        journal.save()
        journal.run('WRITE_NEW_USB_USAGE_NOTE', NOTE,
                    lambda: write_new(NOTE, NOTE_BYTES, USB, True), True, SHA256=sha(NOTE_BYTES))
        journal.stage('FINAL_FOUR_FILE_PROTECTION_BACKUP_AND_MANIFEST_READBACK')
        protected = verify_current(ctx)
        EXECUTION['USBWriteOutcome'] = 'ALL_AUTHORIZED_WRITES_READBACK_PASSED'
        record.update(status=SUCCESS, phase='COMPLETE_READBACK_NOT_BOOT_VERIFIED',
                      USBWriteOutcome=EXECUTION['USBWriteOutcome'],
                      USBWritePossiblyPartial=False,
                      finishedAt=now(), all4ReleaseFilesReadbackMatched=True,
                      original948ManifestOnlyCfgChanged=True, preservedV2ThemesVerified=32,
                      preservedOriginalThemesVerified=17, oldBackupGenerationsVerified=3,
                      motionBackupPairsVerified=True, requiredGRUBModulesVerified=20,
                      protectedAfter=protected,
                      internalProtectedAfter=protected['internalProtected'],
                      USBLoadersAfter=protected['USBLoaders'])
        journal.save()
    except BaseException as error:
        failed = error
    finally:
        # Failure recording is local only; no USB repair, cleanup, replay or reboot.
        if failed is not None and journal.owned:
            journal.fail(failed)
    if failed is not None:
        print(json.dumps({'status': 'MOTION_APPLY_FAILED_OR_INTERRUPTED',
                          'receipt': str(RECEIPT), 'receiptReserved': journal.owned,
                          'failedPhase': record.get('failedPhase', record.get('phase')),
                          'activeOperation': record.get('activeOperation'),
                          'errorType': type(failed).__name__, 'message': str(failed),
                          'USBWriteAttempted': record['USBWriteAttempted'],
                          'USBWritten': record['USBWritten'],
                          'USBWriteOutcome': EXECUTION['USBWriteOutcome'],
                          'USBWritePossiblyPartial': record.get('USBWritePossiblyPartial', False),
                          'separateFailureRecord': record.get('separateFailureRecord'),
                          'automaticReplay': False, 'automaticRestore': False,
                          **nonphysical_flags()}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({'status': SUCCESS, 'receipt': str(RECEIPT),
                      'releaseFilesReadBack': 4, 'requiredGRUBModulesVerified': 20,
                      'originalManifestEntries': 948, 'onlyOriginalChecksumChange': CFG_REL,
                      'newMenuSHA256': record['newMenuSHA256'],
                      'newManifestSHA256': record['newManifestSHA256'],
                      'USBWritten': True, **nonphysical_flags()}, ensure_ascii=False, indent=2))
    return 0


def verify_after_flush():
    phase('LOAD_RELEASE_AND_RUNTIME_GATES_FOR_READ_ONLY_VERIFY')
    ctx = load_context()
    phase('LOAD_EXISTING_ONE_SHOT_RECEIPT')
    record = json.loads(read_regular(RECEIPT, BASE).decode('utf-8-sig'))
    require(record.get('status') == SUCCESS and record.get('doNotReplay') is True,
            'Deployment is incomplete or failed: inspect; do not replay')
    require(record.get('releaseFiles') == ctx['release']['files']
            and record.get('releaseManifestSHA256') == ctx['inputSHA256'][str(RELEASE)]
            and record.get('validationSummarySHA256') == ctx['inputSHA256'][str(VALIDATION)]
            and record.get('validatedInputSHA256') == ctx['inputSHA256'],
            'Deployed release/runtime-evidence binding differs')
    require(record.get('priorMenuSHA256') == PRIOR_CFG_SHA256
            and record.get('priorManifestSHA256') == PRIOR_MD5_SHA256
            and record.get('USBVolume') == EXPECTED_VOLUME
            and record.get('backupDirectory') == str(BACKUP)
            and record.get('USBBackupDirectory') == str(USB_BACKUP),
            'Receipt predecessor, identity, or backup paths differ')
    for name, expected in nonphysical_flags().items():
        require(record.get(name) is expected if expected is None or isinstance(expected, bool)
                else record.get(name) == expected, 'Receipt nonphysical/scope flag differs: ' + name)
    phase('READ_SAME_USB_AND_PREDEPLOYMENT_BACKUPS')
    identity()
    ctx['oldCFG'] = read_regular(BACKUP / BACKUP_CFG_NAME, BASE)
    ctx['oldMD5'] = read_regular(BACKUP / BACKUP_MD5_NAME, BASE)
    require(sha(ctx['oldCFG']) == PRIOR_CFG_SHA256 and sha(ctx['oldMD5']) == PRIOR_MD5_SHA256,
            'Motion pre-deployment backup fixed hashes differ')
    ctx['newMD5'] = rewrite_cfg_md5(ctx['oldMD5'], ctx['staged'][CFG_REL])
    require(record.get('newMenuSHA256') == sha(ctx['staged'][CFG_REL])
            and record.get('newManifestSHA256') == sha(ctx['newMD5']),
            'Receipt new menu/manifest hashes differ')
    ctx['protectedBefore'] = record['protectedBefore']
    require(record.get('protectedAfter') == ctx['protectedBefore'],
            'Receipt before/after protected snapshots differ')
    phase('READ_ONLY_POSTFLUSH_FOUR_FILE_PROTECTION_AND_948_ROW_VERIFY')
    protected = verify_current(ctx)
    require(record['internalProtectedBefore'] == protected['internalProtected']
            and record['internalProtectedAfter'] == protected['internalProtected']
            and record['USBLoadersBefore'] == protected['USBLoaders']
            and record['USBLoadersAfter'] == protected['USBLoaders'],
            'Receipt protected summaries differ from actual readback')
    report = {'observedAt': now(), 'status': 'MOTION_POSTFLUSH_READBACK_PASSED_NOT_BOOT_VERIFIED',
              'mode': '--verify-after-flush', 'readOnly': True, 'USBWrittenByThisRun': False,
              'flushExecutedByThisScript': False, 'receipt': str(RECEIPT),
              'releaseFiles': ctx['release']['files'], 'releaseFilesVerified': 4,
              'newMenuSHA256': sha(ctx['staged'][CFG_REL]), 'newManifestSHA256': sha(ctx['newMD5']),
              'originalManifestEntries': 948, 'onlyOriginalChecksumChange': CFG_REL,
              'preservedV2ThemesVerified': 32, 'preservedOriginalThemesVerified': 17,
              'oldBackupGenerationsVerified': 3, 'motionBackupPairsVerified': True,
              'requiredGRUBModulesVerified': 20, 'USBLoadersUnchanged': True,
              'internalProtectedEFIUnchanged': True, 'liveBCDFilePresent': True,
              'runtimeEvidenceSHA256': ctx['runtimeEvidenceSHA256'],
              'protectedObserved': protected, **nonphysical_flags()}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--apply', action='store_true', help='One guarded deployment, existing authorization only')
    mode.add_argument('--verify-after-flush', action='store_true', help='Read-only post-flush readback; no flush/reboot')
    args = parser.parse_args()
    selected = '--apply' if args.apply else '--verify-after-flush' if args.verify_after_flush else 'preflight'
    try:
        if args.apply:
            return apply()
        if args.verify_after_flush:
            return verify_after_flush()
        ctx = preflight()
        print(json.dumps({'status': 'MOTION_PREFLIGHT_PASSED_NOT_APPLIED', 'readOnly': True,
                          'releaseFiles': ctx['release']['files'],
                          'requiredRuntimeTests': list(REQUIRED_TESTS),
                          'requiredGRUBModulesVerified': 20, 'V2ThemeFilesVerified': 32,
                          'originalManifestEntries': 948, 'USBWritten': False,
                          'receiptCreated': False, **nonphysical_flags()}, ensure_ascii=False, indent=2))
        return 0
    except BaseException as error:
        apply_started = args.apply and EXECUTION['receiptCreatedByThisRun']
        status = ('MOTION_APPLY_UNHANDLED_FAILURE_INSPECT_RECEIPT' if apply_started
                  else 'MOTION_APPLY_PREFLIGHT_BLOCKED_NO_WRITES' if args.apply
                  else 'MOTION_POSTFLUSH_VERIFY_FAILED' if args.verify_after_flush
                  else 'MOTION_PREFLIGHT_BLOCKED')
        print(json.dumps({'observedAt': now(), 'status': status, 'mode': selected,
                          'failedPhase': EXECUTION.get('phase', READ_PHASE),
                          'errorType': type(error).__name__, 'message': str(error),
                          'USBWriteAttempted': EXECUTION['USBWriteAttempted'],
                          'USBWrittenByThisRun': EXECUTION['USBWritten'],
                          'USBWriteOutcome': EXECUTION['USBWriteOutcome'],
                          'receiptCreatedByThisRun': EXECUTION['receiptCreatedByThisRun'],
                          'receipt': str(RECEIPT) if apply_started else None,
                          'automaticReplay': False, 'automaticRestore': False,
                          **nonphysical_flags()}, ensure_ascii=False, indent=2))
        return 1 if apply_started else 2


if __name__ == '__main__':
    sys.exit(main())
