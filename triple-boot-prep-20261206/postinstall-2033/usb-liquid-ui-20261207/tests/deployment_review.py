"""Workspace-only deployment fault tests. Optional --read-only-baseline reads G/H.

All mutation tests bind every deployment path to a disposable directory below
this tests directory. Hardware identity is mocked there. No apply/preflight is
run against host drives; fixtures are synthetic and never release evidence.
"""
from __future__ import annotations
import argparse
from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
TESTS = Path(__file__).resolve().parent
R = TESTS.parents[1]
SOURCE = R / 'deploy-usb-liquid-ui-20261207.py'


def module():
    spec = importlib.util.spec_from_file_location('liquid_deployment_reviewed', SOURCE)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def env(value='none'):
    data = b'# GRUB Environment Block\ntriboot_choice=' + value.encode() + b'\n'
    return data + b'#' * (1024 - len(data))


def manifest(cfg, ending=b'\r\n', bom=True):
    lines = [hashlib.md5(('fixture-' + str(i)).encode()).hexdigest().encode()
             + b'  ./fixture/f' + str(i).encode() for i in range(947)]
    lines.insert(18, hashlib.md5(cfg).hexdigest().encode() + b'  ./boot/grub/grub.cfg')
    return (b'\xef\xbb\xbf' if bom else b'') + ending.join(lines)


class DeploymentReview(unittest.TestCase):
    def setUp(self):
        self.m = module()
        self.temp = tempfile.TemporaryDirectory(prefix='deployment-fixture-', dir=TESTS)
        self.root = Path(self.temp.name).resolve()
        self.addCleanup(self.cleanup_fixture)
        self.usb = self.root / 'synthetic-usb'
        self.usb.mkdir()
        self.b = self.root / 'out'
        self.b.mkdir()
        mapping = {
            'BASE': self.root, 'B': self.b, 'USB': self.usb,
            'L': self.root / 'package', 'STAGE': self.root / 'package/stage',
            'RELEASE': self.root / 'package/release-manifest.json',
            'VALIDATION': self.root / 'package/validation-summary.json',
            'RECEIPT': self.b / 'receipt.json', 'BACKUP': self.b / 'backup',
            'USB_BACKUP': self.usb / 'liquid-backup',
            'LIQUID_DIR': self.usb / 'EFI/TribootLiquid',
            'MOTION_DIR': self.usb / 'EFI/TribootMotion',
            'NOTE': self.usb / 'liquid-note.txt',
            'CFG': self.usb / 'boot/grub/grub.cfg', 'MD5': self.usb / 'md5sum.txt',
        }
        for name, value in mapping.items():
            setattr(self.m, name, value)
        self.m.identity = lambda: {'fixture': True}

    def cleanup_fixture(self):
        # Check the exact absolute deletion target before TemporaryDirectory removes it.
        assert self.root.parent == TESTS and self.root.name.startswith('deployment-fixture-')
        assert not self.root.is_symlink()
        self.temp.cleanup()

    def put(self, path, data):
        assert path.is_relative_to(self.root)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def minimal_record(self):
        return {'status': 'PREPARED', 'phase': 'RESERVE', 'operations': [],
                'activeOperation': None, 'USBWriteAttempted': False,
                'USBWritten': False, 'USBWriteOutcome': 'NOT_ATTEMPTED',
                'USBWritePossiblyPartial': False}

    def release_fixture(self):
        m = self.m
        staged = dict(zip(m.RELEASE_PATHS, (b'SYNTHETIC-PE', b'SYNTHETIC-ASSETS',
                                          env(), b'SYNTHETIC-NEW-CFG')))
        rows = []
        for rel, data in staged.items():
            self.put(m.STAGE / rel, data)
            rows.append({'path': rel, 'bytes': len(data), 'SHA256': m.sha(data)})
        self.put(m.L / 'unit-evidence.txt', b'Synthetic unit fixture; not runtime proof.')
        release = {'files': rows}
        validation = {'status': 'LIQUID_RELEASE_VALIDATION_PASSED', 'releaseFiles': rows,
                      'physicalUEFITest': False,
                      'tests': {n: {'passed': True, 'evidence': ['unit-evidence.txt']}
                                for n in m.REQUIRED_TESTS}}
        self.put(m.RELEASE, m.encoded(release))
        self.put(m.VALIDATION, m.encoded(validation))
        return release, validation

    def apply_fixture(self):
        m = self.m
        release, validation = self.release_fixture()
        old_cfg = b'SYNTHETIC-OLD-CFG'
        old_md5 = manifest(old_cfg)
        self.put(m.CFG, old_cfg)
        self.put(m.MD5, old_md5)
        self.put(m.MOTION_DIR / 'choice.env', env('windows'))
        protected = {'internalProtected': {'fixture': 'unchanged'},
                     'USBLoaders': {'fixture': 'unchanged'}}
        ctx = {'inputSHA256': {str(m.RELEASE): m.sha(m.RELEASE.read_bytes()),
                               str(m.VALIDATION): m.sha(m.VALIDATION.read_bytes())},
               'release': release, 'validation': validation,
               'runtimeEvidenceSHA256': {}, 'identityHelperSHA256': 'fixture',
               'staged': {rel: (m.STAGE / rel).read_bytes() for rel in m.RELEASE_PATHS},
               'oldCFG': old_cfg, 'oldMD5': old_md5, 'originalMD5': manifest(b'ORIGINAL'),
               'oldChoice': env('windows'), 'protectedBefore': protected}
        ctx['newMD5'] = m.rewrite_cfg_md5(old_md5, ctx['staged'][m.CFG_REL])
        m.preflight = lambda: ctx
        m.protected_snapshot = lambda unused: protected.copy()
        m.unchanged_inputs = lambda unused: None
        return ctx

    def test_safe_relative_rejects_windows_aliases_and_traversal(self):
        bad = ('../x', 'x/../y', '/x', 'G:/x', 'x\\y', 'x//y', './x',
               'x/', 'x.', 'x ', 'x/NUL.txt', 'con', 'com1', 'LPT9.cfg',
               'x\x00y', 'x\ny', 'x?y', 'x|y', 'x<y', 'AUX', 'COM¹')
        for value in bad:
            with self.subTest(value=repr(value)), self.assertRaises(RuntimeError):
                self.m.safe_relative(value)
        self.assertEqual(self.m.safe_relative('tests/中文.json'), 'tests/中文.json')

    def test_guarded_path_rejects_escape_and_noncanonical(self):
        with self.assertRaises(RuntimeError):
            self.m.guarded_path(self.root.parent / 'outside', self.root)
        with self.assertRaises(RuntimeError):
            self.m.guarded_path(Path('relative'), self.root)
        with self.assertRaises(RuntimeError):
            self.m.guarded_path(self.root / 'x/../y', self.root)
        self.assertEqual(self.m.guarded_path(self.usb / 'new', self.usb), self.usb / 'new')

    def test_guarded_path_rejects_reparse_attribute(self):
        self.put(self.root / 'file', b'known')
        original = Path.lstat
        target = self.root / 'file'
        def marked(path):
            info = original(path)
            if path == target:
                class Reparse:
                    st_mode = info.st_mode
                    st_file_attributes = 0x400
                return Reparse()
            return info
        with patch.object(Path, 'lstat', marked), self.assertRaises(RuntimeError):
            self.m.guarded_path(target, self.root)

    def test_manifest_preserves_exactly_all_but_32_cfg_digest_bytes(self):
        for ending in (b'\n', b'\r\n'):
            before = manifest(b'old', ending)
            after = self.m.rewrite_cfg_md5(before, b'new')
            old = hashlib.md5(b'old').hexdigest().encode()
            new = hashlib.md5(b'new').hexdigest().encode()
            self.assertEqual(after, before.replace(old, new, 1))
            self.assertEqual(len(self.m.md5_rows(after)), 948)
            self.m.check_original_manifest({'originalMD5': before}, after, b'new')

    def test_manifest_rejects_duplicate_or_missing_cfg(self):
        before = manifest(b'old')
        with self.assertRaises(RuntimeError):
            self.m.rewrite_cfg_md5(before + b'\n' + before.splitlines()[18], b'new')
        with self.assertRaises(RuntimeError):
            self.m.rewrite_cfg_md5(before.replace(b'boot/grub/grub.cfg', b'boot/grub/other.cfg'), b'new')

    def test_old_runtime_choice_accepts_legitimate_changes(self):
        for value in ('none', 'windows', 'macos', 'ubuntu', 'install', 'safe', 'firmware'):
            self.assertEqual(self.m.valid_choice_env(env(value)), {'triboot_choice': value})
        self.assertEqual(self.m.sha(env('windows')),
                         '28ab034cd8bcb40dbcebeb6916fe0964221345e61e2c4f4f5acc4c5682dd58c3')
        for bad in (env()[:-1], env().replace(b'####', b'###x', 1),
                    env().replace(b'triboot_choice=none\n', b'triboot_choice=none\ntriboot_choice=x\n')[:1024]):
            with self.assertRaises(RuntimeError):
                self.m.valid_choice_env(bad)

    def test_release_rejects_nonpristine_new_choice(self):
        release, validation = self.release_fixture()
        changed = env('windows')
        self.put(self.m.STAGE / self.m.RELEASE_PATHS[2], changed)
        release['files'][2]['SHA256'] = self.m.sha(changed)
        validation['releaseFiles'] = release['files']
        self.put(self.m.RELEASE, self.m.encoded(release))
        self.put(self.m.VALIDATION, self.m.encoded(validation))
        with self.assertRaisesRegex(RuntimeError, 'pristine'):
            self.m.load_release({'inputSHA256': {}})

    def test_release_rejects_empty_evidence_and_failed_extra_test(self):
        release, validation = self.release_fixture()
        self.put(self.m.L / 'unit-evidence.txt', b'')
        with self.assertRaisesRegex(RuntimeError, 'Empty runtime evidence'):
            self.m.load_release({'inputSHA256': {}})
        self.put(self.m.L / 'unit-evidence.txt', b'unit-only')
        validation['tests']['perf'] = {'passed': False, 'evidence': ['unit-evidence.txt']}
        self.put(self.m.VALIDATION, self.m.encoded(validation))
        with self.assertRaisesRegex(RuntimeError, 'perf'):
            self.m.load_release({'inputSHA256': {}})

    def test_passing_extra_test_is_hashed_and_changes_blocked(self):
        unused, validation = self.release_fixture()
        self.put(self.m.L / 'perf-unit.json', b'{"synthetic":true}')
        validation['tests']['perf'] = {'passed': True, 'evidence': ['perf-unit.json']}
        self.put(self.m.VALIDATION, self.m.encoded(validation))
        ctx = {'inputSHA256': {}}
        self.m.load_release(ctx)
        self.assertIn('perf-unit.json', ctx['runtimeEvidenceSHA256'])
        self.put(self.m.L / 'perf-unit.json', b'changed')
        with self.assertRaisesRegex(RuntimeError, 'changed'):
            self.m.unchanged_inputs(ctx)

    def test_write_new_does_not_overwrite_and_fsync_failure_leaves_observation(self):
        path = self.root / 'file'
        self.put(path, b'unknown')
        with self.assertRaises(RuntimeError):
            self.m.write_new(path, b'new', self.root)
        self.assertEqual(path.read_bytes(), b'unknown')
        other = self.root / 'partial'
        with patch.object(self.m.os, 'fsync', side_effect=OSError('injected fsync failure')):
            with self.assertRaises(OSError):
                self.m.write_new(other, b'new', self.root)
        self.assertTrue(other.exists())

    def test_short_write_is_unknown_partial_and_never_claimed_success(self):
        path = self.root / 'short'
        original = Path.open
        class ShortHandle:
            def __init__(self, handle):
                self.handle = handle
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.handle.close()
            def write(self, data):
                return self.handle.write(data[:-1])
            def flush(self):
                self.handle.flush()
            def fileno(self):
                return self.handle.fileno()
        def short_open(candidate, *args, **kwargs):
            handle = original(candidate, *args, **kwargs)
            return ShortHandle(handle) if candidate == path and args and args[0] == 'xb' else handle
        with patch.object(Path, 'open', short_open), self.assertRaisesRegex(RuntimeError, 'Short write'):
            self.m.write_new(path, b'new-bytes', self.root)
        self.assertEqual(path.read_bytes(), b'new-byte')

    def test_postflush_binds_exact_receipt_and_rejects_partial_success(self):
        ctx = self.apply_fixture()
        self.m.PRIOR_CFG_SHA256 = self.m.sha(ctx['oldCFG'])
        self.m.PRIOR_MD5_SHA256 = self.m.sha(ctx['oldMD5'])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(self.m.apply(), 0)
        self.m.load_context = lambda: ctx
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(self.m.verify_after_flush(), 0)
        record = self.m.RECEIPT.read_bytes()
        report = json.loads(output.getvalue())
        self.assertEqual(report['receiptSHA256'], self.m.sha(record))
        self.assertEqual(report['validatedInputSHA256'], ctx['inputSHA256'])
        self.assertEqual(self.m.RECEIPT.read_bytes(), record)
        changed = json.loads(record)
        changed['USBWritePossiblyPartial'] = True
        self.put(self.m.RECEIPT, self.m.encoded(changed))
        with self.assertRaisesRegex(RuntimeError, 'incomplete or failed'):
            self.m.verify_after_flush()

    def test_atomic_concurrent_source_is_kept_and_temp_not_cleaned(self):
        path, tmp = self.root / 'target', self.root / 'temporary'
        self.put(path, b'old')
        original = self.m.write_new
        def concurrent(*args, **kwargs):
            original(*args, **kwargs)
            self.put(path, b'unknown-concurrent')
        with patch.object(self.m, 'write_new', concurrent):
            with self.assertRaisesRegex(RuntimeError, 'Source changed'):
                self.m.atomic_replace(path, b'old', b'new', self.root, temporary=tmp)
        self.assertEqual(path.read_bytes(), b'unknown-concurrent')
        self.assertEqual(tmp.read_bytes(), b'new')

    def test_atomic_replace_after_effect_interrupt_has_no_restore(self):
        path, tmp = self.root / 'target', self.root / 'temporary'
        self.put(path, b'old')
        replace = self.m.os.replace
        def interrupted(*args):
            replace(*args)
            raise KeyboardInterrupt('injected after replacement took effect')
        with patch.object(self.m.os, 'replace', interrupted), self.assertRaises(KeyboardInterrupt):
            self.m.atomic_replace(path, b'old', b'new', self.root, temporary=tmp)
        self.assertEqual(path.read_bytes(), b'new')
        self.assertFalse(tmp.exists())

    def test_existing_receipt_is_never_owned_or_rewritten(self):
        self.put(self.m.RECEIPT, b'unknown receipt')
        j = self.m.Journal(self.minimal_record())
        with self.assertRaises(FileExistsError):
            j.reserve()
        self.assertFalse(j.owned)
        self.assertEqual(self.m.RECEIPT.read_bytes(), b'unknown receipt')

    def test_reserve_fsync_failure_uses_separate_local_record(self):
        j = self.m.Journal(self.minimal_record())
        with patch.object(self.m.os, 'fsync', side_effect=OSError('injected reserve failure')):
            with self.assertRaises(OSError):
                j.reserve()
        original = self.m.RECEIPT.read_bytes()
        self.assertTrue(j.owned)
        self.assertIsNone(j.last_bytes)
        j.fail(OSError('injected reserve failure'))
        self.assertEqual(self.m.RECEIPT.read_bytes(), original)
        fallback = Path(j.record['separateFailureRecord'])
        self.assertTrue(fallback.is_relative_to(self.b))
        self.assertEqual(json.loads(fallback.read_bytes())['status'], 'LIQUID_APPLY_FAILED_OR_INTERRUPTED')
        self.assertEqual(list(self.usb.iterdir()), [])

    def test_journal_persists_unknown_before_each_usb_mutation(self):
        j = self.m.Journal(self.minimal_record())
        j.reserve()
        j.run('FIRST', self.usb / 'first', lambda: self.m.write_new(self.usb / 'first', b'1', self.usb), True)
        def interrupted():
            durable = json.loads(self.m.RECEIPT.read_bytes())
            self.assertIs(durable['USBWritten'], True)  # Earlier operation is observed.
            self.assertIs(durable['USBWritePossiblyPartial'], True)
            self.assertEqual(durable['USBWriteOutcome'], 'MAY_HAVE_PARTIALLY_OCCURRED')
            self.assertEqual(durable['operations'][-1]['writeOutcome'], 'MAY_HAVE_PARTIALLY_OCCURRED')
            raise KeyboardInterrupt('injected second operation')
        with self.assertRaises(KeyboardInterrupt):
            j.run('SECOND', self.usb / 'second', interrupted, True)
        j.fail(KeyboardInterrupt('injected second operation'))
        record = json.loads(self.m.RECEIPT.read_bytes())
        self.assertEqual(record['operations'][-1]['state'], 'FAILED_OR_INTERRUPTED_INSPECT_OBSERVED_BYTES')
        self.assertFalse(record['automaticRestore'])
        self.assertFalse(record['automaticReplay'])

    def test_changed_receipt_is_never_overwritten_by_failure_handler(self):
        j = self.m.Journal(self.minimal_record())
        j.reserve()
        self.put(self.m.RECEIPT, b'unknown concurrent receipt')
        j.fail(KeyboardInterrupt('injected'))
        self.assertEqual(self.m.RECEIPT.read_bytes(), b'unknown concurrent receipt')
        self.assertIn('separateFailureRecord', j.record)

    def test_fixture_apply_success_preserves_old_runtime_and_both_backup_sets(self):
        ctx = self.apply_fixture()
        with redirect_stdout(io.StringIO()):
            self.assertEqual(self.m.apply(), 0)
        record = json.loads(self.m.RECEIPT.read_bytes())
        self.assertEqual(record['status'], self.m.SUCCESS)
        self.assertFalse(record['USBWritePossiblyPartial'])
        self.assertEqual((self.m.MOTION_DIR / 'choice.env').read_bytes(), env('windows'))
        for folder in (self.m.BACKUP, self.m.USB_BACKUP):
            self.assertEqual((folder / self.m.BACKUP_ENV_NAME).read_bytes(), env('windows'))
            self.assertEqual((folder / self.m.BACKUP_CFG_NAME).read_bytes(), ctx['oldCFG'])
            self.assertEqual((folder / self.m.BACKUP_MD5_NAME).read_bytes(), ctx['oldMD5'])
        self.assertEqual(self.m.MD5.read_bytes(), ctx['newMD5'])
        self.assertFalse(record['physicalUEFITest'])
        self.assertFalse(record['actualOSBootTested'])

    def test_bad_backup_prevents_menu_switch_without_automatic_restore(self):
        ctx = self.apply_fixture()
        with patch.object(self.m, 'verify_liquid_backups', side_effect=RuntimeError('injected bad backup')):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(self.m.apply(), 1)
        self.assertEqual(self.m.CFG.read_bytes(), ctx['oldCFG'])
        self.assertEqual(self.m.MD5.read_bytes(), ctx['oldMD5'])
        record = json.loads(self.m.RECEIPT.read_bytes())
        self.assertEqual(record['status'], 'LIQUID_APPLY_FAILED_OR_INTERRUPTED')
        self.assertFalse(record['automaticRestore'])


def read_only_baseline():
    m = module()
    ctx = {'inputSHA256': {}}
    m.load_baselines(ctx)
    identity = m.identity()
    cfg, checksums = m.read_regular(m.CFG, m.USB), m.read_regular(m.MD5, m.USB)
    m.require(m.sha(cfg) == m.PRIOR_CFG_SHA256, 'Active predecessor cfg changed')
    m.require(m.sha(checksums) == m.PRIOR_MD5_SHA256, 'Active predecessor md5 changed')
    m.check_original_manifest(ctx, checksums, cfg)
    protected = m.protected_snapshot(ctx)
    m.unchanged_inputs(ctx)
    choice = m.read_regular(m.MOTION_DIR / 'choice.env', m.USB)
    return {'mode': 'READ_ONLY_BASELINE_ONLY_NOT_PREFLIGHT', 'USBWritten': False,
            'receiptCreated': False, 'sameSanDiskIdentity': identity,
            'priorMenuSHA256': m.sha(cfg), 'priorManifestSHA256': m.sha(checksums),
            'oldRuntimeChoice': m.valid_choice_env(choice), 'oldRuntimeChoiceSHA256': m.sha(choice),
            'protectedSnapshot': protected, 'validatedWorkspaceInputs': len(ctx['inputSHA256'])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--read-only-baseline', action='store_true')
    args = parser.parse_args()
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(DeploymentReview))
    report = {'status': 'DEPLOYMENT_WORKSPACE_TESTS_PASSED' if result.wasSuccessful() else 'DEPLOYMENT_WORKSPACE_TESTS_FAILED',
              'testsRun': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
              'deploymentScriptSHA256': hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
              'actualUSBApplyExecuted': False, 'fullPreflightExecuted': False,
              'testFixturesAreReleaseEvidence': False}
    if result.wasSuccessful() and args.read_only_baseline:
        report['readOnlyBaseline'] = read_only_baseline()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main())
