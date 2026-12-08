"""Run all workspace-only deployment/publication checks and persist review evidence.

Does not run a real preflight, deploy/publish main, or read/write E/G/H.
Synthetic fixture apply calls are rebound to disposable directories in tests.
"""
from __future__ import annotations
from datetime import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
R = HERE.parents[1]
RESULT = HERE / 'deployment-review-results.json'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class EvidenceResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cases = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.cases.append({'test': test.id(), 'passed': True})

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.cases.append({'test': test.id(), 'passed': False, 'kind': 'failure', 'detail': str(err[1])})

    def addError(self, test, err):
        super().addError(test, err)
        self.cases.append({'test': test.id(), 'passed': False, 'kind': 'error', 'detail': str(err[1])})


def main():
    own_sources = [R / 'deploy-usb-liquid-ui-20261207.py', R / 'publish-usb-liquid-handoff-20261207.py',
                   HERE / 'deployment_review.py', HERE / 'deployment_publication.py', Path(__file__).resolve()]
    before = {str(p): digest(p) for p in own_sources}
    syntax = []
    for path in own_sources:
        compile(path.read_bytes(), str(path), 'exec')
        syntax.append({'path': str(path), 'passed': True, 'noBytecodeWritten': True})
    review = load('reviewed_deployment_tests', HERE / 'deployment_review.py')
    publication = load('reviewed_publication_tests', HERE / 'deployment_publication.py')
    suite = unittest.TestSuite([
        unittest.defaultTestLoader.loadTestsFromTestCase(review.DeploymentReview),
        unittest.defaultTestLoader.loadTestsFromTestCase(publication.PublicationReview)])
    result = unittest.TextTestRunner(verbosity=2, resultclass=EvidenceResult).run(suite)
    after = {str(p): digest(p) for p in own_sources}
    unchanged = before == after
    fixtures = sorted(str(p) for p in HERE.glob('deployment-fixture-*'))
    passed = result.wasSuccessful() and unchanged and not fixtures
    record = {
        'createdAt': datetime.now().astimezone().isoformat(),
        'status': 'DEPLOYMENT_WORKSPACE_TESTS_PASSED' if passed else 'DEPLOYMENT_WORKSPACE_TESTS_FAILED',
        'testsRun': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
        'cases': result.cases, 'syntaxChecks': syntax,
        'deploymentScriptSHA256': after[str(own_sources[0])],
        'publicationScriptSHA256': after[str(own_sources[1])],
        'sourceFilesSHA256': after, 'sourceFilesUnchangedDuringChecks': unchanged,
        'reviewedInitialDeploymentLines': 1166,
        'reviewedInitialDeploymentSHA256': 'bd44e5f214ba30af8f90727d8b68a50ef063feac6d3b82ffbd79ac8c1f99b8fb',
        'readOnlyReviewInputsSHA256': {str(p): digest(p) for p in (
            R / 'deploy-usb-motion-ui-20261207.py', R / 'publish-usb-motion-handoff-20261207.py',
            R / 'deploy-usb-triboot-menu-20261207.py', R / 'finalize-liquid-release-20261207.py')},
        'repairs': [
            {'id': 'NEW_CHOICE_PRISTINE', 'finding': 'New release choice accepted stale but syntactically valid selections.',
             'repair': 'Require exact 1024-byte triboot_choice=none for the new release; old Motion runtime remains legal and byte-preserved.'},
            {'id': 'EMPTY_EVIDENCE', 'finding': 'The draft accepted empty evidence files.',
             'repair': 'Require nonempty evidence before accepting its SHA256.'},
            {'id': 'EXTRA_TEST_BINDING', 'finding': 'Additional tests such as performance were accepted but not checked or hashed.',
             'repair': 'Require every listed test passed and bind every referenced evidence file.'},
            {'id': 'WINDOWS_PATH_ALIASES', 'finding': 'Relative path validation allowed Win32 trailing dots/spaces, DOS devices and control characters.',
             'repair': 'Reject ambiguous or reserved Win32 path components.'},
            {'id': 'DURABLE_UNKNOWN_WRITE', 'finding': 'Started USB operations lacked an explicit durable partial flag/per-operation outcome; USBWritten may describe previous completed writes.',
             'repair': 'Persist possiblyPartial and current operation unknown before action, clear only after full final readback.'},
            {'id': 'POSTFLUSH_RECEIPT_BINDING', 'finding': 'Postflush omitted receipt/release/validation digest binding needed for safe publication.',
             'repair': 'Hash exact unchanged receipt bytes and include validated input map; reject partial/incomplete receipt.'},
            {'id': 'PHYSICAL_SCOPE', 'finding': 'Physical FPS and actual OS boot scope were implicit.',
             'repair': 'Explicit false scope fields in deployment/postflush and future publication; old black-block feedback is historical only.'},
            {'id': 'PUBLICATION_REPLACEMENT', 'finding': 'Old publication broadly copied unbound files and journaled only after writes.',
             'repair': 'New read-only default draft validates exact new receipt/postflush/release, bounded evidence provenance, approved-only artwork, and journals before every mutation.'},
            {'id': 'PUBLICATION_IMPORTED_SOURCES', 'finding': 'Published test sources omitted their two small Motion Python dependencies.',
             'repair': 'Include fat_image.py and qemu_picker_test.py under support-sources/motion-tests with original source paths and observed digests; no tools or images.'},
            {'id': 'PUBLICATION_SCREENSHOT_DIGESTS', 'finding': 'Same-directory PNG files were collected without checking the case report screenshot digests.',
             'repair': 'Collect only declared screenshotsSHA256 entries and require exact hashes; missing/tampered images block before publication.'},
            {'id': 'PUBLICATION_DERIVED_EVIDENCE', 'finding': 'Derived analysis sourceReport/sourceSerial digests were not followed by publication.',
             'repair': 'Constrain sourceReport below package, check its declared SHA256 when present and sourceSerialSHA256, and distinguish unbound log/cfg support observed at publication.'}],
        'retainedProtections': ['sameSanDiskSerialVolumeAndGeometry', 'fourReleaseFilesOnly',
                                'cfgAndMD5AndOldRuntimeDualBackup', 'oldMotionPickerAssetsAndDirectory',
                                'allFourOldBackupGenerations', 'oldThemesAnd20Modules',
                                'originalUSBLoadersAndInternalProtectedEFI', '948ManifestOnly32CfgDigestBytes',
                                'exclusiveReceiptNoReplayNoRestore', 'noFormatPartitionNVRAMRebootBCDInternalEFI'],
        'actualUSBApplyExecuted': False, 'actualPublicationExecuted': False,
        'fullPreflightExecuted': False, 'actualTargetDriveReadByThisCheck': False,
        'actualTargetDriveWriteByThisCheck': False, 'readOnlyPhysicalBaselinePerformedByThisAgent': False,
        'readOnlyPhysicalBaselineNote': 'Lead reported actual identity check already performed; not claimed by this workspace test report.',
        'syntheticFixtureCallsIncludeApply': True, 'testFixturesAreReleaseEvidence': False,
        'remainingFixturePaths': fixtures, 'physicalUEFITest': False,
        'physicalHardwareFPSMeasured': False, 'actualOSBootTested': False,
        'productionPrerequisitesObserved': {name: (R / 'usb-liquid-ui-20261207' / name).is_file() for name in (
            'stage/EFI/TribootLiquid/Picker.efi', 'release-manifest.json', 'validation-summary.json')},
        'requiresLeadReviewBeforeRealExecution': True,
        'publicationIsDraftOnly': True, 'restartRequested': False,
    }
    # Exactly this authorized workspace evidence file is replaced; never a release/receipt.
    assert RESULT.parent == HERE and RESULT.name == 'deployment-review-results.json'
    if RESULT.exists():
        previous = RESULT.read_bytes()
        json.loads(previous.decode('utf-8-sig'))
        previous_sha = hashlib.sha256(previous).hexdigest()
        archive = HERE / ('deployment-review-results-' + previous_sha + '.json')
        assert archive.parent == HERE
        if archive.exists():
            assert archive.read_bytes() == previous, 'Existing review archive differs'
        else:
            with archive.open('xb') as handle:
                assert handle.write(previous) == len(previous)
                handle.flush()
                os.fsync(handle.fileno())
            assert archive.read_bytes() == previous
        record['previousReviewArchive'] = {'path': str(archive), 'SHA256': previous_sha}
    data = (json.dumps(record, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    RESULT.write_bytes(data)
    assert RESULT.read_bytes() == data
    print(json.dumps({'status': record['status'], 'testsRun': result.testsRun,
                      'deploymentScriptSHA256': record['deploymentScriptSHA256'],
                      'publicationScriptSHA256': record['publicationScriptSHA256'],
                      'reviewReport': str(RESULT), 'reviewReportSHA256': digest(RESULT),
                      'actualTargetDriveReadOrWrite': False}, ensure_ascii=False, indent=2))
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
