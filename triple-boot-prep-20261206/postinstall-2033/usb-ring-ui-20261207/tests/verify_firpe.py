"""Boot the exact FirPE addition behind the original USB GRUB in an isolated guest.
Only a disposable FAT image and private OVMF vars; no host disks or network.
Captures require visual review and do not prove physical PC boot.
"""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,socket,subprocess,sys,time,uuid
Q=Path(__file__).resolve().parents[1];R=Q.parent;M=R/'usb-motion-ui-20261207'
sys.path.insert(0,str(M/'tests'))
import fat_image
from qemu_picker_test import QMP
from PIL import Image

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    run=Q/'firpe-addition/test-results'/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-isolated-'+uuid.uuid4().hex[:6]);run.mkdir(parents=True)
    manifest=json.loads((Q/'firpe-addition/manifest.json').read_text('utf-8-sig'))
    files={};hashes={}
    for row in manifest['deployedFiles']:
        p=Q/'firpe-addition/stage'/row['path']
        if not p.is_file() or p.stat().st_size!=row['bytes'] or sha(p)!=row['SHA256']:raise RuntimeError('FirPE staging changed: '+row['path'])
        files[row['path']]=p.read_bytes();hashes[row['path']]=row['SHA256']
    canonical=json.dumps(sorted(manifest['deployedFiles'],key=lambda r:r['path']),ensure_ascii=True,separators=(',',':')).encode('utf-8')
    deployed_payload_sha=hashlib.sha256(canonical).hexdigest()
    if deployed_payload_sha!=manifest['deployedPayloadSHA256']:raise RuntimeError('FirPE deployed payload manifest digest differs')
    for name in ('bootx64.efi','grubx64.efi','mmx64.efi'):files['EFI/boot/'+name]=(Path('G:/EFI/boot')/name).read_bytes()
    for name in ('boot','normal','part_gpt','fat','chain','test','sleep','serial','terminal'):
        files['boot/grub/x86_64-efi/'+name+'.mod']=(Path('G:/boot/grub/x86_64-efi')/(name+'.mod')).read_bytes()
    cfg=b'''set prefix=($root)/boot/grub
insmod serial
serial --unit=0 --speed=115200
terminal_output console serial
insmod part_gpt
insmod fat
insmod chain
insmod boot
echo FIRPE_TEST_CHAINLOAD_BEGIN
terminal_output console
if chainloader /EFI/FirPE/bootx64.efi; then
 boot
fi
terminal_output console serial
echo FIRPE_TEST_RETURNED
set timeout=-1
menuentry 'FirPE retry' { chainloader /EFI/FirPE/bootx64.efi; boot; }
'''
    files['boot/grub/grub.cfg']=cfg;files['EFI/boot/grub.cfg']=b'configfile /boot/grub/grub.cfg\n'
    fat_image.TOTAL=4194304;fat_image.FAT_SECTORS=32768;fat_image.DATA_START=fat_image.RESERVED+2*fat_image.FAT_SECTORS
    print(json.dumps({'status':'FIRPE_DISPOSABLE_IMAGE_BUILDING','run':str(run),'payloadBytes':sum(map(len,files.values()))}),flush=True)
    image=run/'firpe-isolated-fat32.img';image_info=fat_image.build(image,files);files.clear()
    tools=M/'tools';variables=run/'vars.fd';variables.write_bytes((tools/'emulator-runtime-extra/OVMF_VARS_4M.fd').read_bytes())
    with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
    cmd=[str(tools/'qemu-portable/qemu-system-x86_64.exe'),'-machine','q35,accel=tcg','-cpu','max','-m','4096','-smp','2','-nodefaults','-device','qemu-xhci','-device','usb-kbd','-device','usb-tablet','-device','VGA,xres=1280,yres=800,vgamem_mb=64','-drive','if=pflash,format=raw,unit=0,readonly=on,file='+str(tools/'emulator-runtime-extra/OVMF_CODE_4M.fd'),'-drive','if=pflash,format=raw,unit=1,file='+str(variables),'-drive','if=none,id=stick,format=raw,file='+str(image),'-device','usb-storage,drive=stick,removable=true','-display','none','-qmp',f'tcp:127.0.0.1:{port},server=on,wait=off','-net','none','-serial','file:'+str(run/'serial.log'),'-d','guest_errors,cpu_reset','-D',str(run/'qemu-debug.log')]
    source_manifest=Q/'firpe-source/payload-manifest.json';download=Q/'firpe-source/download-status.json'
    src=json.loads(source_manifest.read_text('utf-8-sig'));dl=json.loads(download.read_text('utf-8-sig'))
    ring_report=Q/'test-results/20261208-004056-performance-2560x1600-5bfa11/report.json'
    ring_cfg=Q/'stage/boot/grub/grub.cfg';ring_picker=Q/'stage/EFI/TribootRing/Picker.efi'
    ring_dispatch=Q/'test-results/20261208-011042-firpe-2560x1600-87a00c/report.json'
    dispatch=json.loads(ring_dispatch.read_text('utf-8-sig'))
    if dispatch.get('status')!='RING_UEFI_CASE_PASSED' or dispatch.get('pickerSHA256')!=sha(ring_picker) or dispatch.get('productionConfigSHA256')!=sha(ring_cfg) or dispatch.get('observedDispatch')!=['firpe']:raise RuntimeError('Current Ring menu FirPE choice dispatch case missing')
    official=json.loads((Q/'firpe-research/official-followup/official-package-checksum-proof.json').read_text('utf-8-sig'))['officialPublishedChecksums']
    report={'status':'FIRPE_ISOLATED_CAPTURE_PENDING_VISUAL_REVIEW','case':'firpe','startedAt':datetime.now().astimezone().isoformat(),'run':str(run),'image':image_info,'command':cmd,'sourceManifestSHA256':sha(source_manifest),'sourcePayloadManifestSHA256':sha(source_manifest),'sourcePackageSHA256':src['sourcePackageSHA256'],'sourceISOSHA256':src['sourceISOSHA256'],'sourceOfficialHashes':official,'transportRepositoryOfficial':False,'transportContentMatchedOfficialHashes':True,'deployedFiles':sorted(manifest['deployedFiles'],key=lambda r:r['path']),'deployedPayloadSHA256':deployed_payload_sha,'firpeAdditionManifestSHA256':sha(Q/'firpe-addition/manifest.json'),'ringConfigSHA256':sha(ring_cfg),'ringPickerSHA256':sha(ring_picker),'ringFirPEDispatchReport':ring_dispatch.relative_to(Q).as_posix(),'ringFirPEDispatchReportSHA256':sha(ring_dispatch),'ringPerformanceCaseSHA256':sha(ring_report),'hostDrivesExposed':False,'networkExposed':False,'physicalUEFITest':False,'physicalFirPEBootVerified':False,'sourcePackageOfficialChecksumMatched':dl['acceptedAsOfficialIdenticalPackage'] is True}
    proc=None;q=None;out=(run/'stdout.log').open('wb');err=(run/'stderr.log').open('wb')
    try:
        proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=err);q=QMP(port,proc)
        print(json.dumps({'status':'FIRPE_ISOLATED_GUEST_RUNNING','pid':proc.pid,'run':str(run)}),flush=True)
        started=time.monotonic()
        for seconds in (5,15,30,50,75,105,140,180):
            while time.monotonic()-started<seconds:time.sleep(min(5,max(.05,seconds-(time.monotonic()-started))))
            q.shot(run/f'firpe-{seconds:03}.png');print(json.dumps({'status':'FIRPE_CAPTURE','seconds':seconds,'path':str(run/f'firpe-{seconds:03}.png')}),flush=True)
        q.call('quit');proc.wait(timeout=10)
    except BaseException as e:report['status']='FIRPE_ISOLATED_TEST_FAILED';report['error']=repr(e);raise
    finally:
        if proc and proc.poll() is None:
            try:
                if q:q.call('quit')
                proc.wait(timeout=5)
            except Exception:proc.kill();proc.wait()
        if q:
            try:q.close()
            except Exception:pass
        out.close();err.close();report['finishedAt']=datetime.now().astimezone().isoformat();report['screenshotsSHA256']={p.name:sha(p) for p in run.glob('*.png')};(run/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({'status':report['status'],'report':str(run/'report.json')}),flush=True)
if __name__=='__main__':main()
