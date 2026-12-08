"""Read-only recovery audit; never invokes apply, firmware tools or a volume flush."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,subprocess,sys
sys.dont_write_bytecode=True
R=Path(__file__).resolve().parent
Q=R/'usb-ring-ui-20261207'
OUT=R/'boot-final-20261207/resume-side-effects-20261208.json'
RECEIPT=R/'boot-final-20261207/usb-ring-deployment-20261207.json'
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(4*1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def main():
    if OUT.exists():raise RuntimeError('Audit already recorded; inspect instead of overwrite')
    rec=json.loads(RECEIPT.read_text('utf-8-sig'))
    result={'createdAt':datetime.now().astimezone().isoformat(),'status':'AUDIT_IN_PROGRESS','readOnlyOnUSBAndSystem':True,'applyReplayed':False,'volumeFlushPerformed':False,'receiptSHA256':digest(RECEIPT),'receiptStatus':rec.get('status'),'receiptPartial':rec.get('USBWritePossiblyPartial'),'activeOperation':rec.get('activeOperation'),'checks':[],'unknowns':[],'discrepancies':[]}
    def checked(path,expected,label,expected_bytes=None):
        p=Path(path)
        row={'label':label,'path':str(p),'exists':p.is_file(),'expectedSHA256':expected}
        if p.is_file():row.update(bytes=p.stat().st_size,SHA256=digest(p))
        row['matched']=row.get('SHA256')==expected and (expected_bytes is None or row.get('bytes')==expected_bytes)
        result['checks'].append(row)
        if not row['matched']:result['discrepancies'].append(row)
    checked(RECEIPT,'7a56e4a918ab6a99312ed3a970bb6c346f50dc9ea4a44aa6ffad7b83a5a4ad80','frozen receipt')
    checked(R/'deploy-usb-ring-ui-20261207.py','5c97bab1132a9d306a14bc36b0dd23f0ba1ea2b56532cc734efa72886e00be87','frozen deployer')
    checked(Q/'src/picker.c','e42fb01a84ccea8f288cabd784bd3388a57bbba3d56700acfd2707a64ee02224','deployed renderer source')
    checked(R/'boot-final-20261207/usb-ring-postflush-readback-20261208.json','9451a5f1825407ee98f0d14dc1634ae318c443464e5c293e960aa12230896e4f','historical readback')
    if rec.get('USBWritePossiblyPartial') is not False or rec.get('activeOperation') is not None or rec.get('doNotReplay') is not True:
        raise RuntimeError('Receipt has ambiguous operation state; stop without replay')
    for path,want in rec['validatedInputSHA256'].items():checked(path,want,'receipt-bound workspace input')
    command="$p=Get-Partition -DriveLetter G -ErrorAction Stop; $d=Get-Disk -Number $p.DiskNumber -ErrorAction Stop; [pscustomobject]@{diskNumber=$d.Number;serialNumber=([string]$d.SerialNumber).Trim();busType=[string]$d.BusType;diskBytes=$d.Size;partitionGUID=[string]$p.Guid;partitionOffset=$p.Offset;partitionBytes=$p.Size}|ConvertTo-Json -Compress"
    proc=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',command],stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
    device=json.loads(proc.stdout.decode('utf-8-sig'))
    result['observedUSBIdentity']=device
    expected=rec['USBDeviceIdentity']
    stable=('serialNumber','busType','diskBytes','partitionOffset','partitionBytes')
    if any(str(device.get(k)).casefold()!=str(expected.get(k)).casefold() for k in stable) or str(device.get('partitionGUID','')).strip('{}').casefold()!=expected['partitionGUID'].strip('{}').casefold():
        raise RuntimeError('USB identity changed; do not read candidate device')
    for rows,label in ((rec['releaseFiles'],'Ring USB'),(rec['macOSDirectFiles'],'macOS USB'),(rec['externalPayloadFiles'],'FirPE USB')):
        for row in rows:
            p=Path('G:/')/row['path']
            if row['path'].casefold()=='efi/tribootring/choice.env':
                data=p.read_bytes()
                valid=len(data)==1024 and data.startswith(b'# GRUB Environment Block\n')
                result['runtimeChoice']={'bytes':len(data),'validHeaderAndLength':valid,'SHA256':hashlib.sha256(data).hexdigest(),'initialSHA256':row['SHA256'],'initialStateUnchanged':hashlib.sha256(data).hexdigest()==row['SHA256'],'prefix':data[:100].decode('ascii',errors='replace').rstrip('#')}
                if not valid:result['discrepancies'].append({'path':str(p),'error':'Invalid runtime environment'})
            else:checked(p,row['SHA256'],label,row['bytes'])
    checked('G:/md5sum.txt',rec['newManifestSHA256'],'USB manifest')
    for root in (Path(rec['backupDirectory']),Path(rec['USBBackupDirectory'])):
        for name,key in (('grub.cfg.before-ring','priorMenuSHA256'),('md5sum.txt.before-ring','priorManifestSHA256'),('TribootLiquid.choice.env.before-ring','oldLiquidChoiceSHA256')):checked(root/name,rec[key],'dual backup')
    protected={'G:/EFI/boot/bootx64.efi':'4c89145e958cf592a6f16552eadf112ef2c1c525e2435c2761e6a99fa88188b3','G:/EFI/boot/grubx64.efi':'dc505a15c1bd97878eede212a052a1bfb2f610176a5401a3679877c536fdcd62','G:/EFI/boot/mmx64.efi':'5f9fc41db3dfe3b581fc20cae696af82c5ca21e96071ec9c4c28ee4a15f989d8','H:/EFI/Microsoft/Boot/bootmgfw.efi':'4bb32c300df0815d8b6c54a0d3793ae1d78fcdc07f8e2b9f831289b2eb109092','H:/EFI/OC/OpenCore.efi':'298be0bf72b6a97900c18334f2fe17f454409aff240ecbd6d0bb6710a5923f74','H:/EFI/OC/config.plist':'c145ff43c580e320d9b9b48852022829b906c8251327ebbf8695fb53ca8cc7db'}
    for path,want in protected.items():checked(path,want,'protected boot file')
    pending=[str(p) for folder in (Path('G:/boot/grub'),Path('G:/')) for p in folder.glob('*.ring-*.tmp')]
    result['pendingAtomicTemporaryFiles']=pending
    if pending:result['unknowns'].append('Atomic temporary files found; not removed')
    result['unattributedPreview']={'path':str(Q/'preview/ring-carousel-motion-preview.gif'),'SHA256':digest(Q/'preview/ring-carousel-motion-preview.gif'),'bytes':(Q/'preview/ring-carousel-motion-preview.gif').stat().st_size,'provenanceRecordPresent':False,'treatedAsFixedVersion':False}
    result['unknowns'].extend(['Historical --verify-after-flush was read-only and explicitly did not flush the volume; no independent whole-volume flush evidence asserted.','Active BCD, complete NVRAM, physical OS boot and panel scanout were not independently measured.'])
    result['status']='RESUME_AUDIT_MATCHED_NO_AMBIGUOUS_WRITE' if not result['discrepancies'] and not pending else 'RESUME_AUDIT_REQUIRES_REVIEW_NO_REPLAY'
    data=(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()
    with OUT.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    print(json.dumps({'status':result['status'],'report':str(OUT),'checks':len(result['checks']),'discrepancies':result['discrepancies'],'runtimeChoice':result.get('runtimeChoice'),'identity':device,'unknowns':result['unknowns']},ensure_ascii=False),flush=True)
    return 0 if not result['discrepancies'] and not pending else 1
if __name__=='__main__':sys.exit(main())
