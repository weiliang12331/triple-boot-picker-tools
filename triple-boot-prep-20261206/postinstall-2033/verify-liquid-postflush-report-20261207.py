"""Persist the reviewed deployer's read-only postflush report exclusively.
The caller must flush G: first. This helper never flushes, deploys, or reboots.
"""
from pathlib import Path
from contextlib import redirect_stdout
from datetime import datetime
import hashlib,importlib.util,io,json,os
R=Path(__file__).resolve().parent
OUT=R/'boot-final-20261207/usb-liquid-postflush-20261207.json'
def main():
    if OUT.exists():
        raise RuntimeError('Postflush report exists; inspect it, do not overwrite')
    source=R/'deploy-usb-liquid-ui-20261207.py'
    spec=importlib.util.spec_from_file_location('liquid_postflush_verifier',source)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    buffer=io.StringIO()
    with redirect_stdout(buffer):
        result=module.verify_after_flush()
    record=json.loads(buffer.getvalue())
    if result!=0 or record.get('status')!='LIQUID_POSTFLUSH_READBACK_PASSED_NOT_BOOT_VERIFIED':
        raise RuntimeError('Postflush verification did not pass')
    data=(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    with OUT.open('xb') as f:
        if f.write(data)!=len(data):raise RuntimeError('Short postflush report write')
        f.flush();os.fsync(f.fileno())
    if OUT.read_bytes()!=data:raise RuntimeError('Postflush report readback differs')
    print(json.dumps({'status':record['status'],'observedAt':record['observedAt'],'report':str(OUT),'SHA256':hashlib.sha256(data).hexdigest(),'releaseFilesVerified':record['releaseFilesVerified'],'physicalUEFITest':False,'physicalHardwareFPSMeasured':False,'restartRequested':False},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
