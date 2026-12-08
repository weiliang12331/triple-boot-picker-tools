"""Synthetic workspace tests for the draft publisher. Never access E/G/H."""
from __future__ import annotations
from contextlib import redirect_stdout
import copy
import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
R = HERE.parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


review = load('deployment_review_fixtures', HERE / 'deployment_review.py')


class PublicationReview(unittest.TestCase):
    def setUp(self):
        self.fixture = review.DeploymentReview('test_safe_relative_rejects_windows_aliases_and_traversal')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.h = self.fixture.m
        self.root = self.fixture.root
        self.p = load('liquid_publication_reviewed', R / 'publish-usb-liquid-handoff-20261207.py')
        site = self.root / 'synthetic-site'
        site.mkdir()
        mapping = {'BASE': self.root, 'L': self.h.L, 'B': self.h.B, 'SITE_ANCHOR': site,
                   'SITE': site, 'DEST': site / self.h.L.name,
                   'DEPLOYMENT': self.h.RECEIPT, 'DEPLOY_SOURCE': self.root / 'deploy-usb-liquid-ui-20261207.py',
                   'RECEIPT': self.h.B / 'publication.json', 'BACKUP': self.h.B / 'notes-before',
                   'README': self.h.L / 'README-已写入待实机.md'}
        for key, value in mapping.items():
            setattr(self.p, key, value)
        self.p.helpers = lambda: self.h
        self.ctx = self.fixture.apply_fixture()
        # Fixture predecessor is intentionally synthetic, never the physical USB.
        self.h.PRIOR_CFG_SHA256 = self.h.sha(self.ctx['oldCFG'])
        self.h.PRIOR_MD5_SHA256 = self.h.sha(self.ctx['oldMD5'])
        build = {'binarySHA256': self.h.sha(self.ctx['staged'][self.h.RELEASE_PATHS[0]]),
                 'sourcesSHA256': {'picker.c': self.h.sha(b'synthetic source')}}
        self.fixture.put(self.h.L / 'src/picker.c', b'synthetic source')
        self.fixture.put(self.h.L / 'build-report.json', self.h.encoded(build))
        validation = json.loads(self.h.VALIDATION.read_bytes())
        validation['tests']['productionPE']['evidence'].append('build-report.json')
        self.case_rel = 'test-results/bound-run/report.json'
        self.case_dir = self.h.L / 'test-results/bound-run'
        self.screenshot = self.case_dir / 'frame.png'
        self.fixture.put(self.screenshot, b'SYNTHETIC-CASE-SCREENSHOT')
        self.fixture.put(self.case_dir / 'unlisted.png', b'not declared by report')
        self.fixture.put(self.case_dir / 'serial.log', b'SYNTHETIC-SERIAL-TELEMETRY')
        self.fixture.put(self.case_dir / 'instrumented-grub.cfg', b'synthetic supporting config')
        case = {'case': 'performance', 'status': 'LIQUID_UEFI_CASE_PASSED',
                'pickerSHA256': build['binarySHA256'],
                'assetSHA256': self.h.sha(self.ctx['staged'][self.h.RELEASE_PATHS[1]]),
                'screenshotsSHA256': {'frame.png': self.h.sha(self.screenshot.read_bytes())}}
        self.fixture.put(self.h.L / self.case_rel, self.h.encoded(case))
        analysis = {'sourceReport': self.case_rel,
                    'sourceReportSHA256': self.h.sha((self.h.L / self.case_rel).read_bytes()),
                    'sourceSerialSHA256': self.h.sha((self.case_dir / 'serial.log').read_bytes())}
        self.fixture.put(self.h.L / 'performance-analysis.json', self.h.encoded(analysis))
        validation['tests']['keyboardNavigation']['evidence'].append(self.case_rel)
        validation['tests']['measuredFrameBudget'] = {
            'passed': True, 'evidence': ['performance-analysis.json', self.case_rel]}
        self.fixture.put(self.h.VALIDATION, self.h.encoded(validation))
        inputs = {'inputSHA256': {}}
        self.h.load_release(inputs)
        self.ctx.update(inputs)
        with redirect_stdout(io.StringIO()):
            assert self.h.apply() == 0
        self.dep_bytes = self.h.RECEIPT.read_bytes()
        self.dep = json.loads(self.dep_bytes)
        self.v = {'status': 'LIQUID_POSTFLUSH_READBACK_PASSED_NOT_BOOT_VERIFIED',
                  'mode': '--verify-after-flush', 'readOnly': True, 'USBWrittenByThisRun': False,
                  'receipt': str(self.p.DEPLOYMENT), 'receiptSHA256': self.h.sha(self.dep_bytes),
                  'releaseFiles': self.dep['releaseFiles'], 'releaseFilesVerified': 4,
                  'USBVolume': self.h.EXPECTED_VOLUME, 'releaseManifestSHA256': self.dep['releaseManifestSHA256'],
                  'validationSummarySHA256': self.dep['validationSummarySHA256'],
                  'validatedInputSHA256': self.dep['validatedInputSHA256'],
                  'runtimeEvidenceSHA256': self.dep['runtimeEvidenceSHA256'],
                  'newMenuSHA256': self.dep['newMenuSHA256'], 'newManifestSHA256': self.dep['newManifestSHA256'],
                  'protectedObserved': self.dep['protectedBefore'], 'observedAt': self.p.now(),
                  'originalManifestEntries': 948, 'onlyOriginalChecksumChange': self.h.CFG_REL,
                  'requiredGRUBModulesVerified': 20, 'oldBackupGenerationsVerified': 4,
                  'preservedV2ThemesVerified': 32, 'preservedOriginalThemesVerified': 17,
                  'liquidBackupSetsVerified': True, 'oldMotionChoiceSnapshotVerified': True,
                  'oldMotionDirectoryPreserved': True, **self.h.nonphysical_flags()}
        self.postflush = self.h.B / 'usb-liquid-postflush-unit.json'
        self.fixture.put(self.postflush, self.h.encoded(self.v))
        asset = self.ctx['staged'][self.h.RELEASE_PATHS[1]]
        png = b'SYNTHETIC-CONFIRMED-RENDER-NOT-A-SCREENSHOT'
        self.fixture.put(self.h.L / 'concept-dark-20261207/Liquid-Glass-Dark-Logos-v2-2560x1600.png', png)
        self.fixture.put(self.h.L / 'concept-dark-20261207/render-review-v2.json', b'{"synthetic":true}')
        self.fixture.put(self.h.L / 'concept-dark-20261207/render-review.json', b'{"synthetic":true}')
        self.fixture.put(self.h.L / 'concept-dark-20261207/macos-source.jpg', b'synthetic source jpg')
        self.fixture.put(self.h.L / 'artwork/tile.png', b'rejected initial draft tile')
        self.fixture.put(self.h.L / 'artwork-approved-v2/tile.png', b'synthetic approved asset source')
        self.fixture.put(self.h.L / 'artwork-approved-v2/assets.bin', asset)
        approved = {'assetSHA256': self.h.sha(asset), 'assetBytes': len(asset),
                    'userAuthorization': 'synthetic fixture', 'confirmedRenderSHA256': self.h.sha(png)}
        self.fixture.put(self.h.L / 'artwork-approved-staging.json', self.h.encoded(approved))
        names = ('deploy-usb-liquid-ui-20261207.py', 'publish-usb-liquid-handoff-20261207.py',
                 'finalize-liquid-release-20261207.py', 'build-liquid-ui-20261207.py',
                 'build-liquid-approved-assets-20261207.py', 'render-liquid-concept-v2-20261207.py',
                 'render-liquid-concept-20261207.py')
        for name in names:
            self.fixture.put(self.root / name, b'# synthetic support source\n')
        for name in ('fat_image.py', 'qemu_picker_test.py'):
            self.fixture.put(self.root / 'usb-motion-ui-20261207/tests' / name,
                             ('# synthetic imported dependency ' + name + '\n').encode())
        self.fixture.put(self.h.L / 'tests/deployment_review.py', b'# synthetic review source\n')
        result = {'status': 'DEPLOYMENT_WORKSPACE_TESTS_PASSED',
                  'deploymentScriptSHA256': self.h.sha(self.p.DEPLOY_SOURCE.read_bytes())}
        self.fixture.put(self.h.L / 'tests/deployment-review-results.json', self.h.encoded(result))
        self.fixture.put(self.root / 'BOOT-FINAL-HANDOFF-20261207.md', '# old handoff\n\nold\n'.encode())
        for name in ('三系统引导设置-20261207.md', '实际进度与现场验收-20261207.md'):
            for parent in (self.root, site):
                self.fixture.put(parent / name, '# old\n\n## 当前版本：逐次按键动效版已写入并刷盘读回，待实机\n'.encode())
        self.fixture.put(self.h.L / 'history/initial-artwork/rejected.png', b'rejected history')
        self.fixture.put(self.h.L / 'artwork-staging.json', b'rejected history staging')
        self.fixture.put(self.h.L / 'test-results/unbound/isolated-fat32.img', b'never copy')

    def refresh_synthetic_evidence_binding(self):
        # Rebind deliberate analysis-content fixtures so plan must inspect semantics,
        # rather than failing on a stale synthetic validation/receipt hash first.
        current = {'inputSHA256': {}}
        self.h.load_release(current)
        self.ctx.update(current)
        for field in ('runtimeEvidenceSHA256',):
            self.dep[field] = current[field]
            self.v[field] = current[field]
        self.dep['validatedInputSHA256'] = current['inputSHA256']
        self.v['validatedInputSHA256'] = current['inputSHA256']
        for field, path in (('releaseManifestSHA256', self.h.RELEASE),
                            ('validationSummarySHA256', self.h.VALIDATION)):
            self.dep[field] = current['inputSHA256'][str(path)]
            self.v[field] = self.dep[field]
        self.dep_bytes = self.h.encoded(self.dep)
        self.fixture.put(self.h.RECEIPT, self.dep_bytes)
        self.v['receiptSHA256'] = self.h.sha(self.dep_bytes)
        self.fixture.put(self.postflush, self.h.encoded(self.v))

    def test_declared_screenshot_tamper_blocks_before_publication(self):
        self.fixture.put(self.screenshot, b'changed screenshot after report')
        with self.assertRaisesRegex(RuntimeError, 'source binding differs'):
            self.p.plan(self.postflush)
        self.assertFalse(self.p.RECEIPT.exists())
        self.assertFalse(self.p.DEST.exists())

    def test_declared_screenshot_missing_blocks_before_publication(self):
        assert self.screenshot.parent == self.case_dir and self.screenshot.is_relative_to(self.root)
        self.screenshot.unlink()
        with self.assertRaises((FileNotFoundError, RuntimeError)):
            self.p.plan(self.postflush)
        self.assertFalse(self.p.RECEIPT.exists())
        self.assertFalse(self.p.DEST.exists())

    def test_only_declared_screenshots_and_imported_source_dependencies_are_collected(self):
        prepared = self.p.plan(self.postflush)
        rows = {row['path']: row for row in prepared['files']}
        shot = self.screenshot.relative_to(self.h.L).as_posix()
        self.assertIn(shot, rows)
        self.assertEqual(rows[shot]['role'], 'screenshot_bound_by_release_case_report')
        self.assertNotIn('test-results/bound-run/unlisted.png', rows)
        self.assertEqual(rows['test-results/bound-run/serial.log']['role'], 'serial_bound_by_release_analysis')
        self.assertIn('observed_at_publication_only', rows['test-results/bound-run/instrumented-grub.cfg']['role'])
        for name in ('fat_image.py', 'qemu_picker_test.py'):
            row = rows['support-sources/motion-tests/' + name]
            original = self.root / 'usb-motion-ui-20261207/tests' / name
            self.assertEqual(row['sourcePath'], str(original))
            self.assertEqual(row['SHA256'], self.h.sha(original.read_bytes()))

    def test_analysis_source_report_digest_tamper_blocks(self):
        path = self.h.L / 'performance-analysis.json'
        analysis = json.loads(path.read_bytes())
        analysis['sourceReportSHA256'] = '0' * 64
        self.fixture.put(path, self.h.encoded(analysis))
        self.refresh_synthetic_evidence_binding()
        with self.assertRaisesRegex(RuntimeError, 'source binding differs'):
            self.p.plan(self.postflush)

    def test_analysis_serial_tamper_blocks(self):
        self.fixture.put(self.case_dir / 'serial.log', b'changed serial after analysis')
        with self.assertRaisesRegex(RuntimeError, 'source binding differs'):
            self.p.plan(self.postflush)
        self.assertFalse(self.p.RECEIPT.exists())

    def test_analysis_source_report_escape_blocks(self):
        path = self.h.L / 'performance-analysis.json'
        analysis = json.loads(path.read_bytes())
        analysis['sourceReport'] = '../outside/report.json'
        self.fixture.put(path, self.h.encoded(analysis))
        self.refresh_synthetic_evidence_binding()
        with self.assertRaisesRegex(RuntimeError, 'Unsafe relative path'):
            self.p.plan(self.postflush)

    def test_receipt_hash_and_release_flags_are_strict(self):
        self.p.validate_binding(self.h, self.ctx, self.dep, self.v, self.dep_bytes)
        for field, value in (('receiptSHA256', '0' * 64), ('physicalUEFITest', True),
                             ('actualOSBootTested', True), ('releaseFilesVerified', 3)):
            changed = copy.deepcopy(self.v)
            changed[field] = value
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                self.p.validate_binding(self.h, self.ctx, self.dep, changed, self.dep_bytes)

    def test_runtime_evidence_and_protected_snapshot_cannot_be_swapped(self):
        for field, value in (('runtimeEvidenceSHA256', {}), ('protectedObserved', {'unknown': True}),
                             ('newMenuSHA256', '0' * 64)):
            changed = copy.deepcopy(self.v)
            changed[field] = value
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                self.p.validate_binding(self.h, self.ctx, self.dep, changed, self.dep_bytes)

    def test_plan_is_readonly_and_excludes_history_tools_and_disk_images(self):
        before = {str(p): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        prepared = self.p.plan(self.postflush)
        after = {str(p): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual(before, after)
        names = {row['path'] for row in prepared['files']}
        self.assertIn('concept-dark-20261207/Liquid-Glass-Dark-Logos-v2-2560x1600.png', names)
        self.assertIn('publication-manifest.json', names)
        self.assertNotIn('artwork-staging.json', names)
        self.assertNotIn('artwork/tile.png', names)
        self.assertIn('artwork-approved-v2/tile.png', names)
        self.assertFalse(any('initial-artwork' in name or name.endswith('.img') for name in names))
        self.assertFalse(self.p.DEST.exists())
        self.assertFalse(self.p.RECEIPT.exists())
        text = prepared['readme'].decode()
        self.assertIn('actualOSBootTested=false', text)
        self.assertIn('不能作为新 Liquid 通过证据', text)

    def test_source_changed_before_apply_reserves_local_journal_without_site_write(self):
        prepared = self.p.plan(self.postflush)
        self.fixture.put(self.h.L / 'src/picker.c', b'changed source')
        with redirect_stdout(io.StringIO()):
            self.assertEqual(self.p.apply(prepared), 1)
        self.assertTrue(self.p.RECEIPT.exists())
        self.assertFalse(self.p.DEST.exists())
        self.assertFalse(self.p.README.exists())
        self.assertEqual(json.loads(self.p.RECEIPT.read_bytes())['status'],
                         'LIQUID_PUBLICATION_FAILED_OR_INTERRUPTED')

    def test_fixture_publication_reads_back_five_notes_and_is_one_shot(self):
        prepared = self.p.plan(self.postflush)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(self.p.apply(prepared), 0)
        record = json.loads(self.p.RECEIPT.read_bytes())
        self.assertEqual(record['status'], 'LIQUID_EVIDENCE_AND_NOTES_PUBLISHED_NOT_PHYSICAL_ACCEPTANCE')
        self.assertEqual(record['notesUpdated'], 5)
        self.assertFalse(record['publicationMayBePartial'])
        self.assertTrue(record['doNotReplay'])
        self.assertFalse(record['actualOSBootTested'])
        for row in prepared['files']:
            self.assertEqual(self.h.sha((self.p.DEST / row['path']).read_bytes()), row['SHA256'])
        with self.assertRaises(RuntimeError):
            self.p.plan(self.postflush)

    def test_note_replace_after_effect_interruption_keeps_partial_result(self):
        prepared = self.p.plan(self.postflush)
        target, unused, before, after = prepared['notes'][0]
        original = self.h.atomic_replace
        def interrupted(path, *args, **kwargs):
            original(path, *args, **kwargs)
            if path == target:
                raise KeyboardInterrupt('injected after note replacement')
        with patch.object(self.h, 'atomic_replace', interrupted), redirect_stdout(io.StringIO()):
            self.assertEqual(self.p.apply(prepared), 1)
        self.assertEqual(target.read_bytes(), after)
        record = json.loads(self.p.RECEIPT.read_bytes())
        self.assertTrue(record['publicationMayBePartial'])
        self.assertFalse(record['automaticReplay'])
        self.assertFalse(record['automaticRestore'])
        self.assertEqual(record['operations'][-1]['state'], 'STARTED')

    def test_existing_publication_receipt_is_not_owned_or_changed(self):
        self.fixture.put(self.p.RECEIPT, b'unknown receipt')
        journal = self.p.Journal(self.h, {'operations': []})
        with self.assertRaises(FileExistsError):
            journal.reserve()
        self.assertFalse(journal.owned)
        self.assertEqual(self.p.RECEIPT.read_bytes(), b'unknown receipt')


if __name__ == '__main__':
    unittest.main(verbosity=2)
