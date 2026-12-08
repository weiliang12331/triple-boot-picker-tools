"""Reconcile the offline-edited FirPE BCD after bcdedit's transactional readback.
Workspace-only; preserves old manifest/adjacent BCD and never touches devices.
"""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,shutil,uuid
R=Path(__file__).resolve().parent;Q=R/'usb-ring-ui-20261207';D=Q/'firpe-addition';ST=D/'stage';MAN=D/'manifest.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(p,data):
    with p.open('xb') as f:
        if f.write(data)!=len(data):raise RuntimeError('Short write '+str(p))
        f.flush();os.fsync(f.fileno())
def main():
    if not MAN.is_file():raise RuntimeError('FirPE manifest missing')
    old=json.loads(MAN.read_text('utf-8-sig'))
    if old.get('status')!='FIRPE_STAGED_PENDING_ISOLATED_BOOT':raise RuntimeError('Unexpected FirPE stage status')
    backup=D/'history/pre-bcd-observation';backup.mkdir(parents=True,exist_ok=False)
    previous=MAN.read_bytes();put(backup/'manifest.json',previous)
    src=ST/'EFI/Microsoft/Boot/BCD';dst=ST/'EFI/FirPE/BCD';log=ST/'EFI/Microsoft/Boot/BCD.LOG'
    old_copy=dst.read_bytes();put(backup/'FirPE-BCD-before-sync.bin',old_copy)
    bcd=src.read_bytes()
    if len(bcd)!=28672:raise RuntimeError('Unexpected FirPE BCD length')
    tmp=D/'EFI-FirPE-BCD.pending'
    put(tmp,bcd);os.replace(tmp,dst)
    if dst.read_bytes()!=src.read_bytes():raise RuntimeError('Adjacent and conventional BCD copies differ')
    expected={r['path']:r for r in old['files']}
    mutable={'EFI/Microsoft/Boot/BCD','EFI/Microsoft/Boot/BCD.LOG','EFI/FirPE/BCD'}
    rows=[]
    for path,row in sorted(expected.items()):
        local=ST/path
        if not local.is_file():raise RuntimeError('Missing package file '+path)
        actual=sha(local)
        if path not in mutable and actual!=row['SHA256']:raise RuntimeError('Unexpected non-BCD FirPE file changed: '+path)
        rows.append({'path':path,'bytes':local.stat().st_size,'SHA256':actual})
    if sha(ST/'EFI/Microsoft/Boot/BCD')!=sha(ST/'EFI/FirPE/BCD'):raise RuntimeError('BCD mirrors do not match')
    deployed=[r for r in rows if r['path'] not in ('EFI/Microsoft/Boot/BCD.LOG1','EFI/Microsoft/Boot/BCD.LOG2')]
    required={'BOOT/DRIVERS/NETWORK.7Z','BOOT/DRIVERS/NETWORK.INDEX','EFI/FirPE/BCD','EFI/FirPE/bootx64.efi','EFI/Microsoft/Boot/BCD','EFI/Microsoft/Boot/BCD.LOG','EFI/Microsoft/Boot/Fonts/CHS_BOOT.TTF','EFI/Microsoft/Boot/Fonts/WGL4_BOOT.TTF','FirPE/boot/11pex64.wim','FirPE/boot/boot.sdi'}
    if {r['path'] for r in deployed}!=required:raise RuntimeError('Deployed FirPE set differs from exact10-file contract')
    updated={**old,'status':'FIRPE_CHECKSUM_MATCHED_PAYLOAD_STAGED_BCD_RECONCILED_PENDING_ISOLATED_BOOT','files':rows,'fileCount':len(rows),'totalBytes':sum(r['bytes'] for r in rows),'deployedFiles':deployed,'deployedFileCount':len(deployed),'deployedTotalBytes':sum(r['bytes'] for r in deployed),'deployedPayloadSHA256':hashlib.sha256(json.dumps(deployed,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest(),'BCDReadbackReconciledAt':datetime.now().astimezone().isoformat(),'microsoftAndAdjacentBcdSameSHA256':sha(dst),'zeroBCDLogsExcludedFromUSB':True,'activeSystemBCDChanged':False,'USBWritten':False,'physicalFirPEBootVerified':False}
    data=(json.dumps(updated,ensure_ascii=False,indent=2)+'\n').encode('utf-8');tmpm=D/'manifest.firpe.pending.json';put(tmpm,data);os.replace(tmpm,MAN)
    if MAN.read_bytes()!=data:raise RuntimeError('FirPE manifest readback differs')
    print(json.dumps({'status':updated['status'],'deployedFileCount':len(deployed),'deployedTotalBytes':updated['deployedTotalBytes'],'deployedPayloadSHA256':updated['deployedPayloadSHA256'],'manifestSHA256':sha(MAN),'backups':str(backup),'USBWritten':False},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
