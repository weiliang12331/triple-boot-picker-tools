"""Run Ring workspace-only review tests and persist bounded evidence JSON."""
from __future__ import annotations
from datetime import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
R = HERE.parents[1]
RESULT = HERE / 'deployment-ring-review.json'
SOURCE = R / 'deploy-usb-ring-ui-20261207.py'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    spec = importlib.util.spec_from_file_location('ring_review_tests', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Result(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cases = []

    def addSuccess(self, test):
        super().addSuccess(test); self.cases.append({'test': test.id(), 'passed': True})

    def addFailure(self, test, err):
        super().addFailure(test, err); self.cases.append({'test': test.id(), 'passed': False, 'kind': 'failure', 'detail': str(err[1])})

    def addError(self, test, err):
        super().addError(test, err); self.cases.append({'test': test.id(), 'passed': False, 'kind': 'error', 'detail': str(err[1])})


def main():
    own = [SOURCE, HERE / 'deployment_ring_review.py', Path(__file__).resolve()]
    before = {str(p): digest(p) for p in own}
    syntax = []
    for path in own:
        compile(path.read_bytes(), str(path), 'exec')
        syntax.append({'path': str(path), 'passed': True, 'noBytecodeWritten': True})
    tests = load(HERE / 'deployment_ring_review.py')
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(tests.RingReview)
    result = unittest.TextTestRunner(verbosity=2, resultclass=Result).run(suite)
    after = {str(p): digest(p) for p in own}
    workspace_mac_manifest=R/'usb-ring-ui-20261207/macos-direct/manifest.json'
    workspace_firpe_manifest=R/'usb-ring-ui-20261207/firpe-addition/manifest.json'
    firpe_reports=list((R/'usb-ring-ui-20261207/firpe-addition/test-results').glob('*/report.json')) if (R/'usb-ring-ui-20261207/firpe-addition/test-results').exists() else []
    fixture_paths=sorted(str(p) for p in HERE.glob('ring-review-*'))
    record = {
        'createdAt': datetime.now().astimezone().isoformat(),
        'status': 'RING_DEPLOYMENT_WORKSPACE_TESTS_PASSED' if result.wasSuccessful() and before == after and not fixture_paths else 'RING_DEPLOYMENT_WORKSPACE_TESTS_FAILED',
        'testsRun': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
        'cases': result.cases, 'syntaxChecks': syntax, 'sourceFilesSHA256': after,
        'sourceFilesUnchangedDuringChecks': before == after,
        'ringDeploymentScriptSHA256': after[str(SOURCE)],
        'reviewedInitialRingDeploymentSHA256': '6f48f39ac25d1fe561b675278703f434488a5d893cfe67b0a937904de7a0684a',
        'immutableLiquidHelperSHA256': 'e9df943c6964eeb94652a64641b9aa024acc1720aec6bef6c469e4101aae769c',
        'macOSManifestSchema': {'key': 'ocvalidatepassed', 'fileRows': 'path,bytes,SHA256', 'payloadScope': 'EFI/OC-MacDirect', 'fullInventoryHash': True},
        'firpeExternalPayloadContract': {'validationKey':'externalPayload','testId':'firpeBoot','status':'FIRPE_QEMU_BOOT_PASSED_NOT_PHYSICAL','files':10,'sourceManifestRows':12,'excludedOnly':['zero-byte BCD.LOG1','zero-byte BCD.LOG2'],'targetRoots':['BOOT/DRIVERS','EFI/FirPE','EFI/Microsoft/Boot','FirPE/boot'],'canonicalDeployedRowsDigest':'sha256(sorted path rows, compact canonical JSON)','physicalFirPEBootVerified':False},
        'repairs': [
            {'id': 'MAC_MANIFEST_CASE', 'finding': 'Manifest uses lowercase ocvalidatepassed.', 'repair': 'Accept only actual lowercase key and candidate validator passed.'},
            {'id': 'MAC_FULL_INVENTORY', 'finding': 'Rows alone did not prove every payload file/directory was declared.', 'repair': 'Compare full package files, directories, counts, bytes and payloadRootSHA256.'},
            {'id': 'LIQUID_FIFTH_BACKUP_CHAIN', 'finding': 'Previous Liquid receipt and fifth backup paths were not fully bound.', 'repair': 'Require complete Liquid receipt, exact local/USB backup paths and old runtime choice hash.'},
            {'id': 'DURABLE_RING_JOURNAL', 'finding': 'Ring journal lacked robust per-operation unknown and failure observation semantics.', 'repair': 'Persist STARTED/partial before USB mutation, record temp paths, inspect observed bytes, never replay/restore.'},
            {'id': 'TARGET_INVENTORY_READBACK', 'finding': 'Final readback did not reject extra files in new Ring/OC directories.', 'repair': 'Inventory exact target directories and reject extras or missing files.'},
            {'id': 'STATIC_MAC_EVIDENCE_GATE', 'finding': 'macOS static test evidence could omit key package reports.', 'repair': 'Require manifest, final-readback, config-whitelist-diff and ocvalidate-candidate evidence.'},
            {'id': 'FIRPE_EXTERNAL_PAYLOAD', 'finding': 'FirPE files were not included in the one-shot guarded transfer contract.', 'repair': 'Bind source package/ISO/official checksums, full 12-row extraction, exactly 10 deployed rows, QEMU report/screenshots, canonical rows SHA, target absence and protected EFI/BOOT+boot trees.'},
        ],
        'retainedProtections': ['sameSanDiskIdentityViaImmutableHelper', 'LiquidAndMotionPreserved', 'fiveGenerationLiquidBackupChain', 'fourRingReleaseRowsOnly', 'fullOCMacDirectManifestAndEmptyDirectories', 'officialFirPEExternalPayload10Rows', 'excludedOnlyZeroBCDLogs', 'rootEFIBOOTAndGRUBProtected', 'dualRingBackupOfCfgMd5AndLiquidChoice', 'cfgThenSingleMd5RowThenNote', 'exclusiveNoReplayNoRestore', 'noFormatPartitionNVRAMBCDInternalEFIReboot'],
        'immutableLiquidHelperActualSHA256': digest(R/'deploy-usb-liquid-ui-20261207.py'),
        'workspaceMacManifestSHA256': digest(workspace_mac_manifest),
        'workspaceMacManifestFileCount':json.loads(workspace_mac_manifest.read_bytes())['fileCount'],
        'syntheticFixtureCallsIncludeApplyAndPostflush':True, 'syntheticPreflightIsStubbed':True,
        'testFixturesAreReleaseEvidence':False,'remainingFixturePaths':fixture_paths,
        'actualUSBApplyExecuted': False, 'fullPreflightExecuted': False, 'actualTargetDriveReadByThisCheck': False, 'actualTargetDriveWriteByThisCheck': False,
        'physicalUEFITest': False, 'physicalRingUIVerified': False, 'physicalHardwareFPSMeasured': False, 'actualOSBootTested': False, 'macOSDirectPhysicallyVerified': False,
        'workspaceFirPESourceManifestSHA256':digest(R/'usb-ring-ui-20261207/firpe-source/payload-manifest.json'),
        'workspaceFirPETransferManifestSHA256':digest(workspace_firpe_manifest),
        'workspaceFirPEStageRows':len(json.loads((R/'usb-ring-ui-20261207/firpe-addition/manifest.json').read_bytes())['files']),
        'firpeContractReviewedInWorkspace':True, 'realWorkspaceInputsValidatedWithoutHardware':any(c['test'].endswith('test_real_workspace_release_and_firpe_contract_inputs_without_hardware') and c['passed'] for c in result.cases), 'firpePhysicalBootVerified':False,
        'firpeQEMUFinalEvidencePresent':any(json.loads(p.read_bytes()).get('status')=='FIRPE_QEMU_BOOT_PASSED_NOT_PHYSICAL' for p in firpe_reports),
        'firpeQEMUReportsObserved':[{'path':str(p),'SHA256':digest(p),'status':json.loads(p.read_bytes()).get('status')} for p in firpe_reports],
        'supersededFailedRun': {'status':'RING_DEPLOYMENT_WORKSPACE_TESTS_FAILED','testsRun':22,'failures':0,'errors':11,'ringDeploymentScriptSHA256':'5639a8171ae8a086122c33a9282e977e97d5cf659ade1df4203bde5b9192797c','reviewReportSHA256':'8a006fb13c2064932da58344e2e4027a2714b1334778bc0bd2d227a1d45468a7','rootCause':'FirPE QEMU report validation read ctx[staged] before staged release files had been attached to context; fixed by binding staged before validation.'},
        'requiresLeadReviewBeforeRealExecution': True,
    }
    data = (json.dumps(record, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    RESULT.write_bytes(data)
    if RESULT.read_bytes() != data:
        raise RuntimeError('Review report readback differs')
    print(json.dumps({'status': record['status'], 'testsRun': result.testsRun, 'ringDeploymentScriptSHA256': record['ringDeploymentScriptSHA256'], 'reviewReport': str(RESULT), 'reviewReportSHA256': digest(RESULT), 'actualTargetDriveReadOrWrite': False}, ensure_ascii=False, indent=2))
    return 0 if record['status'].endswith('PASSED') else 1


if __name__ == '__main__':
    sys.exit(main())
