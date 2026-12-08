"""Draft one-shot Liquid handoff publisher. Default is a strictly read-only plan.

Future usage after reviewed deployment, external flush, and saved read-only verify:
  python -B publish-usb-liquid-handoff-20261207.py --postflush <report-in-boot-final>
  python -B publish-usb-liquid-handoff-20261207.py --postflush <same-report> --apply

No G/H access, USB deployment, format, firmware change, reboot, or worklog edits.
Only --apply publishes to E and advances the five specified local/site notes.
Failed or interrupted publication must be inspected; it is never replayed/restored.
"""
from __future__ import annotations
import argparse
from datetime import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import uuid

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parent
L = BASE / 'usb-liquid-ui-20261207'
B = BASE / 'boot-final-20261207'
SITE_ANCHOR = Path('E:/')
SITE = SITE_ANCHOR / '三系统安装介质-20261206/现场验收-20261207'
DEST = SITE / L.name
DEPLOY_SOURCE = BASE / 'deploy-usb-liquid-ui-20261207.py'
DEPLOYMENT = B / 'usb-liquid-deployment-20261207.json'
RECEIPT = B / 'usb-liquid-publication-20261207.json'
BACKUP = B / 'usb-liquid-notes-before-20261207'
README = L / 'README-已写入待实机.md'
MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_TOTAL_BYTES = 512 * 1024 * 1024
MAX_FILES = 1500


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def now():
    return datetime.now().astimezone().isoformat()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def helpers():
    # The reviewed deployment has no import-time effects or hardware calls.
    spec = importlib.util.spec_from_file_location('reviewed_liquid_deployment', DEPLOY_SOURCE)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def validate_binding(h, ctx, dep, verification, receipt_bytes):
    rows = ctx['release']['files']
    require(dep.get('status') == h.SUCCESS and dep.get('doNotReplay') is True
            and dep.get('USBWriteOutcome') == 'ALL_AUTHORIZED_WRITES_READBACK_PASSED'
            and dep.get('USBWritePossiblyPartial') is False
            and dep.get('all4ReleaseFilesReadbackMatched') is True
            and dep.get('activeOperation') is None,
            'Liquid deployment is not a complete one-shot success')
    require(verification.get('status') == 'LIQUID_POSTFLUSH_READBACK_PASSED_NOT_BOOT_VERIFIED'
            and verification.get('readOnly') is True
            and verification.get('USBWrittenByThisRun') is False
            and verification.get('mode') == '--verify-after-flush'
            and verification.get('receipt') == str(DEPLOYMENT)
            and verification.get('receiptSHA256') == sha(receipt_bytes),
            'Postflush report is not bound to these exact deployment receipt bytes')
    require(dep.get('releaseFiles') == rows == verification.get('releaseFiles')
            and verification.get('releaseFilesVerified') == 4,
            'Deployment/postflush/release four-file rows differ')
    for field, path in (('releaseManifestSHA256', L / 'release-manifest.json'),
                        ('validationSummarySHA256', L / 'validation-summary.json')):
        expected = ctx['inputSHA256'][str(path)]
        require(dep.get(field) == expected == verification.get(field),
                'Release or validation digest binding differs: ' + field)
    require(dep.get('validatedInputSHA256') == verification.get('validatedInputSHA256')
            and isinstance(dep.get('validatedInputSHA256'), dict)
            and all(dep['validatedInputSHA256'].get(name) == digest
                    for name, digest in ctx['inputSHA256'].items()),
            'Postflush/deployment validated input map differs from current release evidence')
    require(dep.get('runtimeEvidenceSHA256') == ctx['runtimeEvidenceSHA256']
            == verification.get('runtimeEvidenceSHA256'), 'Runtime evidence binding differs')
    require(dep.get('USBVolume') == h.EXPECTED_VOLUME == verification.get('USBVolume')
            and dep.get('priorMenuSHA256') == h.PRIOR_CFG_SHA256
            and dep.get('priorManifestSHA256') == h.PRIOR_MD5_SHA256,
            'Predecessor or same-SanDisk volume binding differs')
    cfg = next(r for r in rows if r['path'] == h.CFG_REL)
    require(dep.get('newMenuSHA256') == cfg['SHA256'] == verification.get('newMenuSHA256')
            and dep.get('newManifestSHA256') == verification.get('newManifestSHA256'),
            'Menu/checksum report digests differ')
    for record in (dep, verification):
        for field, expected in h.nonphysical_flags().items():
            require(field in record and record[field] is expected,
                    'Nonphysical/protection flag differs: ' + field)
    for field, expected in (('originalManifestEntries', 948),
                            ('onlyOriginalChecksumChange', h.CFG_REL),
                            ('requiredGRUBModulesVerified', 20),
                            ('oldBackupGenerationsVerified', 4),
                            ('preservedV2ThemesVerified', 32),
                            ('preservedOriginalThemesVerified', 17),
                            ('liquidBackupSetsVerified', True),
                            ('oldMotionChoiceSnapshotVerified', True),
                            ('oldMotionDirectoryPreserved', True)):
        require(verification.get(field) == expected, 'Incomplete postflush protection check: ' + field)
    require(dep.get('protectedBefore') == dep.get('protectedAfter')
            == verification.get('protectedObserved')
            and isinstance(dep.get('protectedBefore'), dict), 'Protected snapshots differ')
    require(datetime.fromisoformat(verification['observedAt']) >= datetime.fromisoformat(dep['finishedAt']),
            'Postflush observation predates completed deployment')


def note_text(dep, v, published):
    menu = dep['newMenuSHA256']
    picker = next(r['SHA256'] for r in dep['releaseFiles'] if r['path'].endswith('/Picker.efi'))
    return f'''# U盘深色液态玻璃版：已写入读回，待实机验收

写入完成 {dep['finishedAt']}；外部刷盘后的只读验证 {v['observedAt']}；证据发布 {published}。
菜单 SHA256 `{menu}`；生产 Picker SHA256 `{picker}`。

用户已确认带系统 logo 的深色液态玻璃确认稿，并明确授权按稿制作。确认图是设计渲染，不能冒充固件截图。`artwork-approved-staging.json` 将确认图和实际发布资产绑定；旧 `artwork-staging.json` 与 initial-artwork 是已拒绝的初稿历史，未列为本版发布素材证据。确认图旧 render-review-v2 中 awaiting 状态是当时记录，后续授权见 approved-artwork 记录。

通过范围：validation-summary 中列明的同一四文件发布测试及其 SHA256 证据；生产 EFI、模拟输出模式与缩放、键盘/救援/15秒倒计时、GRUB 返回分派、Esc 和资源/环境异常回退。附加性能测试若存在，只按报告所列模拟环境与测量口径解释。集成测试的系统入口使用记录端点，没有实际启动操作系统。

四个发布文件已写入并定向刷盘读回；原948条清单只改 grub.cfg 唯一一行，没有重新全读6GB安装内容。旧 Motion 的 Picker/assets 与完整目录保留，旧运行态 choice.env 原样在工作区和 USB 双备份；合法运行态变化不要求等于旧 release 的 none 摘要。四代旧备份、两代主题、20个模块及受保护 EFI 已按本版 receipt/postflush 核对。活动 BCD 只检查存在，没有直接摘要验收。

物理 UEFI 显示比例、动画流畅度、实际 FPS/掉帧、屏幕15秒和 Windows/Ubuntu/OpenCore/macOS实际启动均未验收。用户报告旧 Motion 黑块消失只是历史反馈，不能作为新 Liquid 通过证据。没有通过模拟器帧推断物理240Hz或无掉帧；physicalUEFITest=false，physicalHardwareFPSMeasured=false，actualOSBootTested=false，wholeAcceptance=false。

后续由现场从固件一次性菜单选择 UEFI SanDisk/USB，观察连续按键、快速反向与救援进入/返回；单独观察无操作15秒默认 Windows，再分别验证已有 Ubuntu 和 macOS。文件读回和回到 Windows 都不证明经过本版菜单。没有改分区、内置 EFI、BCD、NVRAM 或自动重启。

publication-manifest.json 逐项记录来源路径、复制字节数、摘要和用途。设计素材、源码、workspace故障测试与运行证据按用途标记；不把确认图或workspace测试当物理通过。未复制编译器、QEMU运行时或 FAT 大镜像。

部署与发布均 doNotReplay。发生中断先检查本次 receipt 和已落盘文件，不自动恢复、不重放。整个三系统现场验收目标仍待完成。
'''


def plan(postflush):
    h = helpers()
    for folder, anchor in ((B, BASE), (SITE, SITE_ANCHOR), (L, BASE)):
        h.guarded_path(folder, anchor)
        require(folder.is_dir(), 'Existing publication parent missing: ' + str(folder))
    for path, anchor in ((RECEIPT, BASE), (BACKUP, BASE), (README, BASE), (DEST, SITE_ANCHOR)):
        h.guarded_path(path, anchor)
        require(not h.exists(path), 'Publication was already attempted; inspect, do not replay: ' + str(path))
    postflush = Path(postflush)
    h.guarded_path(postflush, B)
    require(postflush.parent == B and postflush.name.startswith('usb-liquid-postflush-')
            and postflush.suffix == '.json', 'Expected new Liquid postflush JSON directly in boot-final')
    ctx = {'inputSHA256': {}}
    h.load_release(ctx)  # No identity(), baselines(), G/H read, preflight(), or apply().
    dep_bytes = h.read_regular(DEPLOYMENT, BASE)
    dep = json.loads(dep_bytes.decode('utf-8-sig'))
    v_bytes = h.read_regular(postflush, BASE)
    v = json.loads(v_bytes.decode('utf-8-sig'))
    validate_binding(h, ctx, dep, v, dep_bytes)
    h.unchanged_inputs({'inputSHA256': dep['validatedInputSHA256']})
    published = now()
    copied, inputs = {}, {}

    def add(path, role, relative=None, expected=None):
        path = Path(path)
        h.guarded_path(path, BASE)
        require(path.suffix.casefold() not in {'.img', '.fd', '.exe', '.dll', '.zip', '.7z', '.vhd', '.vhdx', '.iso'},
                'Tool/runtime/disk image is outside publication scope: ' + str(path))
        require(path.stat().st_size <= MAX_FILE_BYTES, 'Publication file exceeds size cap: ' + str(path))
        data = h.read_regular(path, BASE)
        digest = sha(data)
        require(expected is None or expected == digest, 'Publication source binding differs: ' + str(path))
        rel = h.safe_relative(relative or path.relative_to(L).as_posix())
        key = rel.casefold()
        require(key not in copied or (copied[key]['path'] == rel and copied[key]['SHA256'] == digest),
                'Publication name collision: ' + rel)
        if key in copied:
            return
        copied[key] = {'path': rel, 'bytes': len(data), 'SHA256': digest,
                       'sourcePath': str(path), 'role': role, 'data': data}
        inputs[str(path)] = digest
        require(len(copied) <= MAX_FILES and sum(r['bytes'] for r in copied.values()) <= MAX_TOTAL_BYTES,
                'Publication file count/total size exceeds bounded evidence scope')

    def valid_sha(value):
        return (isinstance(value, str) and len(value) == 64
                and all(c in '0123456789abcdef' for c in value))

    def add_case_report(rel, expected):
        h.safe_relative(rel)
        require(Path(rel).name == 'report.json' and valid_sha(expected),
                'Invalid/unbound cited case report: ' + repr(rel))
        add(L / rel, 'release_bound_runtime_evidence', expected=expected)
        report = json.loads(copied[rel.casefold()]['data'].decode('utf-8-sig'))
        require(report.get('pickerSHA256') == next(r['SHA256'] for r in ctx['release']['files']
                                                 if r['path'].endswith('/Picker.efi'))
                and report.get('assetSHA256') == next(r['SHA256'] for r in ctx['release']['files']
                                                    if r['path'].endswith('/assets.bin')),
                'Cited case report is not this Picker/assets release')
        screenshots = report.get('screenshotsSHA256')
        require(isinstance(screenshots, dict) and screenshots,
                'Cited case report lacks declared screenshot hashes')
        screenshot_names = set()
        for name, screenshot_sha in screenshots.items():
            h.safe_relative(name)
            require(Path(name).name == name and Path(name).suffix.casefold() == '.png'
                    and name.casefold() not in screenshot_names and valid_sha(screenshot_sha),
                    'Invalid/duplicate declared screenshot: ' + repr(name))
            screenshot_names.add(name.casefold())
            add((L / rel).parent / name, 'screenshot_bound_by_release_case_report',
                expected=screenshot_sha)
        for neighbor in sorted((L / rel).parent.iterdir()):
            if neighbor.is_file() and neighbor.suffix.casefold() in {'.log', '.cfg'}:
                add(neighbor, 'same_run_supporting_log_or_cfg; observed_at_publication_only')

    for rel, data in ctx['staged'].items():
        add(L / 'stage' / rel, 'exact_deployed_release', expected=sha(data))
    for name in ('release-manifest.json', 'validation-summary.json'):
        add(L / name, 'exact_release_contract', expected=ctx['inputSHA256'][str(L / name)])
    for rel, digest in ctx['runtimeEvidenceSHA256'].items():
        add(L / rel, 'release_bound_runtime_evidence', expected=digest)
        if Path(rel).name == 'report.json':
            add_case_report(rel, digest)
        elif Path(rel).suffix.casefold() == '.json':
            analysis = json.loads(copied[rel.casefold()]['data'].decode('utf-8-sig'))
            if isinstance(analysis, dict) and 'sourceReport' in analysis:
                source_rel = h.safe_relative(analysis['sourceReport'])
                report_sha = analysis.get('sourceReportSHA256', ctx['runtimeEvidenceSHA256'].get(source_rel))
                add_case_report(source_rel, report_sha)
                if 'sourceSerialSHA256' in analysis:
                    serial_sha = analysis['sourceSerialSHA256']
                    require(valid_sha(serial_sha), 'Invalid analysis sourceSerialSHA256')
                    serial = (L / source_rel).parent / 'serial.log'
                    add(serial, 'serial_bound_by_release_analysis', expected=serial_sha)
                    copied[serial.relative_to(L).as_posix().casefold()]['role'] = 'serial_bound_by_release_analysis'
    build = json.loads(h.read_regular(L / 'build-report.json', BASE).decode('utf-8-sig'))
    require(build.get('binarySHA256') == next(r['SHA256'] for r in ctx['release']['files']
                                            if r['path'].endswith('/Picker.efi')),
            'Source/production build does not bind to release binary')
    sources = build.get('sourcesSHA256')
    require(isinstance(sources, dict) and sources, 'Build source hash map missing')
    for rel, digest in sources.items():
        add(L / 'src' / h.safe_relative(rel), 'source_bound_by_production_build', expected=digest)
    approved = json.loads(h.read_regular(L / 'artwork-approved-staging.json', BASE).decode('utf-8-sig'))
    asset = next(r for r in ctx['release']['files'] if r['path'].endswith('/assets.bin'))
    require(approved.get('assetSHA256') == asset['SHA256'] and approved.get('assetBytes') == asset['bytes']
            and bool(approved.get('userAuthorization')), 'Approved artwork does not bind to published assets')
    add(L / 'artwork-approved-staging.json', 'confirmed_design_and_release_asset_binding')
    concept = L / 'concept-dark-20261207'
    add(concept / 'Liquid-Glass-Dark-Logos-v2-2560x1600.png', 'user_confirmed_render; not_firmware_screenshot',
        expected=approved['confirmedRenderSHA256'])
    add(concept / 'render-review-v2.json', 'confirmed_render_provenance; historical_status_preserved')
    add(concept / 'render-review.json', 'wallpaper_source_provenance_only; earlier_design_not_release')
    for path in sorted(concept.iterdir()):
        if path.is_file() and path.suffix.casefold() in {'.jpg', '.jpeg', '.svg'}:
            add(path, 'confirmed_design_source_image')
    approved_art = L / 'artwork-approved-v2'
    require(sha(h.read_regular(approved_art / 'assets.bin', BASE)) == asset['SHA256'],
            'Approved source asset bundle differs from release; rejected artwork cannot be substituted')
    add(approved_art / 'assets.bin', 'approved_source_asset_bundle', expected=asset['SHA256'])
    for path in sorted(approved_art.rglob('*')):
        if path.is_file() and path.suffix.casefold() in {'.png', '.svg'}:
            add(path, 'approved_asset_build_source; observed_at_publication')
    for path in sorted((L / 'tests').glob('*')):
        if path.is_file() and path.suffix.casefold() in {'.py', '.c', '.h'}:
            add(path, 'test_source; observed_at_publication')
    review_path = L / 'tests/deployment-review-results.json'
    review = json.loads(h.read_regular(review_path, BASE).decode('utf-8-sig'))
    require(review.get('status') == 'DEPLOYMENT_WORKSPACE_TESTS_PASSED'
            and review.get('deploymentScriptSHA256') == sha(h.read_regular(DEPLOY_SOURCE, BASE)),
            'Deployment workspace review does not bind to reviewed deployment script')
    add(review_path, 'workspace_deployment_fault_review; not_runtime_or_physical_UI_proof')
    for name in ('deploy-usb-liquid-ui-20261207.py', 'publish-usb-liquid-handoff-20261207.py',
                 'finalize-liquid-release-20261207.py', 'build-liquid-ui-20261207.py',
                 'build-liquid-approved-assets-20261207.py', 'render-liquid-concept-v2-20261207.py',
                 'render-liquid-concept-20261207.py'):
        add(BASE / name, 'supporting_source; observed_at_publication', relative='support-sources/' + name)
    for name in ('fat_image.py', 'qemu_picker_test.py'):
        add(BASE / 'usb-motion-ui-20261207/tests' / name,
            'imported_test_dependency_source; observed_at_publication',
            relative='support-sources/motion-tests/' + name)
    for path, data, role in ((DEPLOYMENT, dep_bytes, 'exact_deployment_receipt'),
                             (postflush, v_bytes, 'exact_postflush_report')):
        add(path, role, relative=path.name, expected=sha(data))
    readme = note_text(dep, v, published).encode('utf-8')
    copied['readme-已写入待实机.md'] = {'path': README.name, 'bytes': len(readme),
                                    'SHA256': sha(readme), 'sourcePath': str(README),
                                    'role': 'generated_current_handoff', 'data': readme}
    manifest = {'createdAt': published, 'status': 'LIQUID_EVIDENCE_PACKAGE_NOT_PHYSICAL_ACCEPTANCE',
                'releaseFiles': ctx['release']['files'], 'releaseManifestSHA256': dep['releaseManifestSHA256'],
                'validationSummarySHA256': dep['validationSummarySHA256'], 'deploymentReceiptSHA256': sha(dep_bytes),
                'postflushSHA256': sha(v_bytes), 'initialRejectedArtworkPublished': False,
                'files': [{k: v for k, v in row.items() if k != 'data'} for row in copied.values()],
                **h.nonphysical_flags()}
    manifest_data = encoded(manifest)
    copied['publication-manifest.json'] = {'path': 'publication-manifest.json', 'bytes': len(manifest_data),
                                         'SHA256': sha(manifest_data), 'sourcePath': None,
                                         'role': 'generated_source_and_release_provenance', 'data': manifest_data}
    notes = [BASE / 'BOOT-FINAL-HANDOFF-20261207.md']
    for name in ('三系统引导设置-20261207.md', '实际进度与现场验收-20261207.md'):
        local, site = BASE / name, SITE / name
        require(h.read_regular(local, BASE) == h.read_regular(site, SITE_ANCHOR),
                'Existing paired notes differ; inspect before publication: ' + name)
        notes.extend((local, site))
    block = ('## 当前版本：深色液态玻璃版已写入读回，待实机验收\n\n'
             + '\n\n'.join(readme.decode('utf-8').split('\n\n')[1:])
             + '\n\n[本版来源清单与证据](<' + str(DEST / README.name).replace('\\', '/') + '>)。\n\n---\n\n')
    updates = []
    for path in notes:
        anchor = BASE if path.is_relative_to(BASE) else SITE_ANCHOR
        old = h.read_regular(path, anchor)
        text = old.decode('utf-8-sig')
        require('## 当前版本：深色液态玻璃版' not in text and '\n' in text, 'Note already updated or malformed')
        first, rest = text.split('\n', 1)
        if path.name == 'BOOT-FINAL-HANDOFF-20261207.md':
            first = '# 最新三系统引导交接：USB深色液态玻璃版已部署，待实机'
        rest = rest.replace('## 当前版本：逐次按键动效版已写入并刷盘读回，待实机',
                            '## 历史：Motion逐次按键动效版（已被顶部Liquid替代）')
        new = (first + '\n\n' + block + rest.lstrip('\n')).encode('utf-8')
        updates.append((path, anchor, old, new))
    return {'h': h, 'publishedAt': published, 'files': sorted(copied.values(), key=lambda r: r['path']),
            'inputs': inputs, 'notes': updates, 'readme': readme, 'releaseFiles': dep['releaseFiles'],
            'depSHA256': sha(dep_bytes), 'postflush': str(postflush), 'postflushSHA256': sha(v_bytes)}


class Journal:
    def __init__(self, h, record):
        self.h, self.record, self.last, self.owned = h, record, None, False

    def reserve(self):
        data = encoded(self.record)
        parent = self.h.same_parent_token(RECEIPT, BASE)
        with RECEIPT.open('xb') as handle:
            self.owned = True
            require(handle.write(data) == len(data), 'Short publication journal write')
            handle.flush()
            os.fsync(handle.fileno())
        require(self.h.same_parent_token(RECEIPT, BASE) == parent
                and self.h.read_regular(RECEIPT, BASE) == data, 'Publication journal readback differs')
        self.last = data

    def save(self):
        require(self.owned and self.last is not None, 'Journal not safely reserved')
        data = encoded(self.record)
        self.h.atomic_replace(RECEIPT, self.last, data, BASE)
        self.last = data

    def run(self, phase, path, action):
        op = {'phase': phase, 'path': str(path), 'state': 'STARTED', 'startedAt': now()}
        self.record['operations'].append(op)
        self.record.update(phase=phase, activeOperation=len(self.record['operations']),
                           publicationMayBePartial=True)
        self.save()  # Durable STARTED precedes each reversible publication operation.
        action()
        op.update(state='READBACK_PASSED', finishedAt=now())
        self.record['activeOperation'] = None
        self.save()

    def fail(self, error):
        self.record.update(status='LIQUID_PUBLICATION_FAILED_OR_INTERRUPTED', failedAt=now(),
                           error={'type': type(error).__name__, 'message': str(error)},
                           automaticReplay=False, automaticRestore=False)
        try:
            self.save()
        except BaseException as persistence:
            self.record['receiptPersistenceError'] = repr(persistence)
            fallback = B / ('usb-liquid-publication-failure-' + uuid.uuid4().hex + '.json')
            self.record['separateFailureRecord'] = str(fallback)
            self.h.write_new(fallback, encoded(self.record), BASE)


def apply(prepared):
    h = prepared['h']
    record = {'status': 'LIQUID_PUBLICATION_STARTED', 'startedAt': now(), 'doNotReplay': True,
              'automaticReplay': False, 'automaticRestore': False, 'destination': str(DEST),
              'deploymentReceiptSHA256': prepared['depSHA256'], 'postflush': prepared['postflush'],
              'postflushSHA256': prepared['postflushSHA256'], 'releaseFiles': prepared['releaseFiles'],
              'files': [{k: v for k, v in row.items() if k != 'data'} for row in prepared['files']],
              'operations': [], 'activeOperation': None, 'publicationMayBePartial': False,
              **h.nonphysical_flags()}
    journal = Journal(h, record)
    try:
        journal.reserve()
        for name, digest in prepared['inputs'].items():
            require(sha(h.read_regular(Path(name), BASE)) == digest, 'Source changed before publication: ' + name)
        for path, anchor, old, unused in prepared['notes']:
            require(h.read_regular(path, anchor) == old, 'Note changed before publication: ' + str(path))
        journal.run('CREATE_NOTE_BACKUP', BACKUP, lambda: h.mkdir_new(BACKUP, BASE))
        for index, (path, anchor, old, new) in enumerate(prepared['notes']):
            backup = BACKUP / (str(index) + '-' + path.name)
            journal.run('BACKUP_NOTE', backup, lambda p=backup, d=old: h.write_new(p, d, BASE))
        journal.run('WRITE_LOCAL_HANDOFF', README, lambda: h.write_new(README, prepared['readme'], BASE))
        journal.run('CREATE_EVIDENCE_DESTINATION', DEST, lambda: h.mkdir_new(DEST, SITE_ANCHOR))
        for row in prepared['files']:
            target = DEST / row['path']
            # Create each missing evidence directory as its own durable operation.
            for parent in reversed(tuple(p for p in target.parents if p != DEST and p.is_relative_to(DEST))):
                if not h.exists(parent):
                    journal.run('CREATE_EVIDENCE_SUBDIRECTORY', parent,
                                lambda p=parent: h.mkdir_new(p, SITE_ANCHOR))
                else:
                    h.guarded_path(parent, SITE_ANCHOR)
                    require(parent.is_dir(), 'Evidence parent is not directory')
            journal.run('COPY_BOUND_EVIDENCE', target,
                        lambda p=target, d=row['data']: h.write_new(p, d, SITE_ANCHOR))
        for path, anchor, old, new in prepared['notes']:
            journal.run('UPDATE_HANDOFF_NOTE', path,
                        lambda p=path, a=anchor, before=old, after=new: h.atomic_replace(p, before, after, a))
        for name in ('三系统引导设置-20261207.md', '实际进度与现场验收-20261207.md'):
            require(h.read_regular(BASE / name, BASE) == h.read_regular(SITE / name, SITE_ANCHOR),
                    'Published note pair differs: ' + name)
        for row in prepared['files']:
            require(sha(h.read_regular(DEST / row['path'], SITE_ANCHOR)) == row['SHA256'],
                    'Final evidence readback differs: ' + row['path'])
        record.update(status='LIQUID_EVIDENCE_AND_NOTES_PUBLISHED_NOT_PHYSICAL_ACCEPTANCE',
                      finishedAt=now(), publicationMayBePartial=False, notePairsMatched=2, notesUpdated=5)
        journal.save()
    except BaseException as error:
        if journal.owned:
            try:
                journal.fail(error)
            except BaseException as persistence:
                print(encoded({'status': 'PUBLICATION_FAILURE_RECORD_UNCERTAIN', 'error': repr(persistence)}).decode())
        print(encoded({'status': 'LIQUID_PUBLICATION_FAILED_OR_INTERRUPTED', 'receipt': str(RECEIPT),
                       'receiptReserved': journal.owned, 'error': repr(error),
                       'automaticReplay': False, 'automaticRestore': False}).decode())
        return 1
    print(encoded({'status': record['status'], 'receipt': str(RECEIPT), 'destination': str(DEST),
                   'filesCopiedAndReadBack': len(prepared['files']), 'notesUpdated': 5,
                   **h.nonphysical_flags()}).decode())
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--postflush', required=True)
    parser.add_argument('--apply', action='store_true', help='Publish reviewed future plan once')
    args = parser.parse_args()
    try:
        prepared = plan(args.postflush)
        if args.apply:
            return apply(prepared)
        print(encoded({'status': 'LIQUID_PUBLICATION_PLAN_READY_NOT_APPLIED', 'readOnly': True,
                       'destination': str(DEST), 'files': [{k: v for k, v in row.items() if k != 'data'}
                                                          for row in prepared['files']],
                       'notesToUpdate': [str(row[0]) for row in prepared['notes']],
                       'plannedAt': prepared['publishedAt'], 'noUSBOrInternalEFIReadOrWrite': True}).decode())
        return 0
    except BaseException as error:
        print(encoded({'status': 'LIQUID_PUBLICATION_PLAN_BLOCKED_NO_WRITES', 'error': repr(error),
                       'automaticReplay': False, 'automaticRestore': False}).decode())
        return 2


if __name__ == '__main__':
    sys.exit(main())
