"""Check the isolated runner's safety/oracles without executing any EFI or QEMU."""
from __future__ import annotations
from datetime import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest
sys.dont_write_bytecode = True
TESTS = Path(__file__).absolute().parent
SOURCE = TESTS / 'isolated_default_test.py'
spec = importlib.util.spec_from_file_location('isolated_default_test_no_bytecode', SOURCE)
h = importlib.util.module_from_spec(spec)
exec(compile(SOURCE.read_bytes(), str(SOURCE), 'exec'), h.__dict__)

class IsolationChecks(unittest.TestCase):
    def test_exact_candidate_location(self):
        h.check_location()
    def test_real_usb_input_rejected_before_read(self):
        with self.assertRaises(ValueError):
            h.safe_path(Path('G:/EFI/BOOT/BOOTX64.EFI'))
    def test_raw_device_input_rejected(self):
        with self.assertRaises(ValueError):
            h.safe_path(r'\\.\PhysicalDrive0')
    def test_unc_input_rejected(self):
        with self.assertRaises(ValueError):
            h.safe_path(r'\\server\share\boot.efi')
    def test_stage_output_rejected(self):
        with self.assertRaises(ValueError):
            h.safe_path(h.EXPECTED / 'stage/test-output.env', output=True, must_exist=False)
    def test_released_original_output_rejected(self):
        with self.assertRaises(ValueError):
            h.safe_path(h.PROJECT / 'usb-ring-ui-20261207/tests/should-not-exist', output=True, must_exist=False)
    def test_directory_traversal_rejected(self):
        with self.assertRaises(ValueError):
            h.safe_path(TESTS / '../stage/should-not-exist', output=True, must_exist=False)
    def test_qemu_option_injection_path_rejected(self):
        with self.assertRaises(ValueError):
            h.safe_path(TESTS / 'injected,readonly=off', output=True, must_exist=False)
    def test_original_resource_is_read_only_input_not_output(self):
        self.assertEqual(h.safe_path(h.HELPER), h.HELPER)
        with self.assertRaises(ValueError):
            h.safe_path(h.HELPER, output=True, must_exist=False)
    def test_ascii_qemu_output_root_is_explicitly_allowed(self):
        target = h.safe_path(h.TEST_OUTPUT_ROOT / 'sample' / 'guest.img', output=True, must_exist=False)
        self.assertEqual(target, h.TEST_OUTPUT_ROOT / 'sample' / 'guest.img')
        with self.assertRaises(ValueError):
            h.safe_path(h.TEST_OUTPUT_ROOT.parent / 'unapproved' / 'x', output=True, must_exist=False)
    def test_default_roundtrips(self):
        for default in ('windows', 'macos', 'ubuntu'):
            for choice in h.CHOICES + ('none',):
                with self.subTest(default=default, choice=choice):
                    env = h.make_env(choice, default)
                    self.assertEqual(len(env), 1024)
                    self.assertEqual(h.parse_env(env), {'choice': choice, 'default': default, 'hasDefault': True})
    def test_legacy_windows_fallback(self):
        self.assertEqual(h.parse_env(h.make_env('none', legacy=True)), {'choice': 'none', 'default': 'windows', 'hasDefault': False})
    def test_only_three_os_defaults_are_accepted(self):
        self.assertEqual(h.OS_CHOICES, ('windows', 'macos', 'ubuntu'))
        self.assertEqual(h.TOOLS_CHOICES, ('install', 'safe', 'firpe'))
        self.assertEqual(h.MAIN_CHOICES, ('windows', 'macos', 'ubuntu', 'firpe', 'gear'))
        for tool in h.TOOLS_CHOICES + ('gear', 'install', 'safe', 'firmware'):
            with self.assertRaises(ValueError):
                h.make_env(default=tool)
    def test_corrupt_env_rejected_by_oracle(self):
        valid = h.make_env()
        for data in (valid[:-1], b'INVALID' + valid[7:], valid.replace(b'windows', b'tools!!'),
                     valid[:100] + b'\x00' + valid[101:]):
            with self.assertRaises(ValueError):
                h.parse_env(data)
    def test_duplicate_key_rejected_by_oracle(self):
        raw = b'# GRUB Environment Block\ntriboot_choice=none\ntriboot_default=macos\ntriboot_default=windows\n'
        with self.assertRaises(ValueError):
            h.parse_env(raw + b'#' * (1024-len(raw)))
    def test_grub_block_stays_exact_and_dispatches_stubbed(self):
        source = ('function triboot_apply_default { set default=triboot-usb-windows; }\n'
                  'function triboot_dispatch_macos { echo PRODUCTION_ENDPOINT; }\n'
                  + h.START + '\nset triboot_default=windows\n# exact launch bytes\n' + h.END + '\n'
                  'menuentry "PRODUCTION_FALLBACK" { boot; }\n')
        config, digest = h.instrument_grub(source)
        block = h.START + '\nset triboot_default=windows\n# exact launch bytes\n' + h.END + '\n'
        self.assertIn(block, config)
        self.assertEqual(digest, hashlib.sha256(block.encode()).hexdigest())
        self.assertNotIn('menuentry "PRODUCTION_FALLBACK"', config)
        self.assertLess(config.index('echo TEST_DISPATCH=macos'), config.index(h.START))
    def test_grub_missing_marker_refused(self):
        with self.assertRaises(ValueError):
            h.instrument_grub('set triboot_default=windows\n')
    def test_serial_oracle_rejects_unexpected_launch(self):
        text = 'TEST_AFTER_WRAPPER\nTEST_ROOT_RESTORED=yes\nTEST_DISPATCH=macos\n'
        with self.assertRaises(AssertionError):
            h.check_serial(text, None)
    def test_serial_oracle_rejects_wrong_default(self):
        text = ('TEST_AFTER_WRAPPER\nTEST_ROOT_RESTORED=yes\nTEST_DEFAULT=windows\n'
                'TEST_MENU_DEFAULT=triboot-usb-windows\n')
        with self.assertRaises(AssertionError):
            h.check_serial(text, None, 'macos')
    def test_reviewed_helper_only_and_isolated_fat_roundtrip(self):
        helper = h.load_fat_helper()
        run = h.new_run('selfcheck-fat-only')
        image = run / 'isolated-fat32.img'
        expected = h.make_env(default='macos')
        receipt = helper.build(h.safe_path(image, output=True, must_exist=False), {h.ENV_REL: expected, 'EFI/BOOT/TEST.TXT': b'not executable'})
        self.assertEqual(receipt['bytes'], 128 * 1024 * 1024)
        self.assertEqual(helper.read_file(image, h.ENV_REL), expected)
        with self.assertRaises(RuntimeError):
            helper.build(image, {'new.txt': b'no overwrite'})

if __name__ == '__main__':
    h.check_location()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(IsolationChecks)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = {'status': 'HARNESS_SELF_CHECKS_PASSED' if result.wasSuccessful() else 'HARNESS_SELF_CHECKS_FAILED',
              'testsRun': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
              'runnerSHA256': h.sha(SOURCE.read_bytes()), 'fatHelperSHA256': h.HELPER_SHA256,
              'python': sys.executable, 'pythonVersion': sys.version, 'finishedAt': datetime.now().astimezone().isoformat(),
              'QEMUExecuted': False, 'candidateEFIExecuted': False, 'physicalUEFITest': False,
              'outputsOnlyBelowCandidateTests': True}
    run = h.new_run('selfcheck-report')
    h.write_new(run / 'report.json', (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode())
    print(json.dumps({'status': report['status'], 'report': str(run / 'report.json')}))
    sys.exit(0 if result.wasSuccessful() else 1)
