"""Archive a minimal public summary after private USB write and independent readback."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / 'deployment-local'


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    output = ROOT / 'deployment-summary.json'
    check(not output.exists(), 'Refuse to overwrite deployment summary')
    receipt = load(STATE / 'align-receipt.json')
    review = load(STATE / 'align-handoff-check.json')
    integration = load(ROOT / 'integration-summary.json')
    preview = load(ROOT / 'preview-summary.json')
    check(receipt['status'] == 'ALIGN_USB_WRITTEN_UNBUFFERED_READBACK_VERIFIED', 'No successful deployment')
    check(review['status'] == 'ALIGN_USB_POSTWRITE_INDEPENDENT_REVIEW_PASSED', 'No independent review')
    check(integration['status'] == 'ALIGN_ISOLATED_INTEGRATION_PASSED', 'No integration validation')
    check(receipt['newSHA256'] == review['newSHA256'] == integration['binarySHA256'] ==
          preview['efi']['diagnostic']['sha256'], 'Version evidence differs')
    check(receipt['newBytes'] == review['newBytes'] == integration['binaryBytes'], 'Size evidence differs')
    check(sha(STATE / 'align-local-backup' / receipt['target']) == receipt['oldSHA256'] ==
          review['localRollbackSHA256'], 'R3 rollback backup changed')
    check(sha(STATE / 'align-readback' / receipt['target']) == receipt['newSHA256'], 'Readback changed')
    for archived, live in [('deploy-align-usb.py', ROOT / 'deploy-align-usb.py'),
                           ('invoke_usb_align.ps1', ROOT / 'tests/invoke_usb_align.ps1')]:
        check(sha(STATE / archived) == sha(live), 'Executed deployment scripts changed')
    check(all(receipt[k] is False for k in ('physicalUEFITest', 'internalDiskWritten', 'BCDChanged',
                                           'NVRAMChanged', 'bootOrderChanged', 'hostRebooted')), 'Operation scope differs')
    check(receipt['unbufferedReadback'] and review['unbufferedReadback'] and
          review['currentIdentityMatches'] and review['r3BaselineMatches'] and review['temporaryFileAbsent'], 'Readback contract')
    public_keys = ('target', 'oldSHA256', 'newSHA256', 'newBytes', 'protectedEntryCount', 'protectedFileCount',
                   'protectedFilesUnchangedExceptPicker', 'inventoryScope', 'choiceEnvSHA256')
    for key in public_keys:
        check(receipt[key] == review[key], 'Write and independent review differ: ' + key)
    summary = {key: receipt[key] for key in public_keys}
    summary.update(status='ALIGN_DEPLOYED_AND_INDEPENDENTLY_VERIFIED',
                   finishedAt=receipt['finishedAt'], independentlyReviewedAt=review['reviewedAt'],
                   defaultSetting=review['defaultSetting'], readbackFiles=review['readbackFiles'],
                   usbWritten=True, unbufferedReadback=True, deviceIdentityVerified=True,
                   previousR3InventoryMatched=True, temporaryFileAbsent=True, rollbackBackupLocalOnly=True,
                   rollbackVersion='R3', physicalUEFITest=False, vsyncImplemented=False,
                   internalDiskWritten=False, BCDChanged=False, NVRAMChanged=False,
                   bootOrderChanged=False, hostRebooted=False,
                   integrationSummarySHA256=sha(ROOT / 'integration-summary.json'),
                   previewSummarySHA256=sha(ROOT / 'preview-summary.json'),
                   privateReceiptSHA256=sha(STATE / 'align-receipt.json'),
                   privateIndependentReviewSHA256=sha(STATE / 'align-handoff-check.json'),
                   deployedSourceCommit='21be7a4a40a849916aae50c7809aaebb94eaa203',
                   note='Physical display alignment and flicker acceptance require an actual UEFI boot; deployment and readback do not replace it.')
    output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
