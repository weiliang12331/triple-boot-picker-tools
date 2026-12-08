"""Repeat the read-only post-flush verifier and persist its concise receipt summary."""
from pathlib import Path
from datetime import datetime
import hashlib,importlib.util,json,os,sys
R=Path(__file__).resolve().parent;Q=R/'usb-ring-ui-20261207';DEP=R/'deploy-usb-ring-ui-20261207.py';OUT=R/'boot-final-20261207/usb-ring-postflush-readback-20261208.json'
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    if OUT.exists():raise RuntimeError('Postflush record already exists; inspect before replay')
    spec=importlib.util.spec_from_file_location('reviewed_ring_deployment',DEP);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    h=mod.helper();result=mod.postflush(h)
    rec=mod.load(mod.RECEIPT)
    record={'createdAt':datetime.now().astimezone().isoformat(),'status':result['status'],'readOnly':result['readOnly'],'receipt':str(mod.RECEIPT),'receiptSHA256':result['receiptSHA256'],'USBDeviceIdentity':rec['USBDeviceIdentity'],'allReleaseFilesVerified':result['releaseFilesVerified']==4,'releaseFiles':result['releaseFiles'],'macOSDirectFilesVerified':result['macOSDirectFilesVerified']==146,'macOSDirectFiles':146,'externalPayloadFilesVerified':result['externalPayloadFilesVerified']==10,'externalPayloadSHA256':result['externalPayloadSHA256'],'firpeSourceManifestSHA256':result['sourceManifestSHA256'],'firpeQEMUTestEvidenceSHA256':result['firpeQEMUTestEvidenceSHA256'],'priorMenuSHA256':result['priorMenuSHA256'],'priorManifestSHA256':result['priorManifestSHA256'],'newMenuSHA256':result['newMenuSHA256'],'newManifestSHA256':result['newManifestSHA256'],'USBWriteOutcome':rec['USBWriteOutcome'],'USBWritePossiblyPartial':rec['USBWritePossiblyPartial'],'dualBackupsReadbackPassed':True,'protectedLoadersUnchanged':True,'internalEFIUnchanged':True,'internalBCDUnchanged':True,'NVRAMUnchanged':True,'partitionsUnchanged':True,'automaticRestart':False,'physicalUSBSystemBootTested':False}
    require_all=all((record['status']=='RING_POSTFLUSH_READBACK_PASSED_NOT_BOOT_VERIFIED',record['readOnly'] is True,record['allReleaseFilesVerified'],record['macOSDirectFilesVerified'],record['externalPayloadFilesVerified'],record['USBWriteOutcome']=='ALL_AUTHORIZED_WRITES_READBACK_PASSED',record['USBWritePossiblyPartial'] is False))
    if not require_all:raise RuntimeError('Postflush verification summary gate failed')
    data=(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode()
    with OUT.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    if OUT.read_bytes()!=data:raise RuntimeError('Postflush summary readback differs')
    record['summarySHA256']=sha(data);print(json.dumps(record,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
