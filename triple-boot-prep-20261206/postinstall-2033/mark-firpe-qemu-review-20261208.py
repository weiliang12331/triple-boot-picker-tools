"""Record explicit root visual review of an isolated FirPE WinPE desktop.
No USB, EFI, BCD, or host configuration is touched.
"""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,shutil
R=Path(__file__).resolve().parent;Q=R/'usb-ring-ui-20261207';RUN=Q/'firpe-addition/test-results/20261208-013212-isolated-ac6e21';REPORT=RUN/'report.json';SCREEN=RUN/'firpe-140.png';MANIFEST=Q/'firpe-addition/manifest.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    report=json.loads(REPORT.read_text('utf-8-sig'));man=json.loads(MANIFEST.read_text('utf-8-sig'))
    if report.get('status')!='FIRPE_ISOLATED_CAPTURE_PENDING_VISUAL_REVIEW' or report.get('case')!='firpe':raise RuntimeError('Unexpected FirPE run report status/case')
    if not SCREEN.is_file() or sha(SCREEN)!=report.get('screenshotsSHA256',{}).get(SCREEN.name):raise RuntimeError('Reviewed desktop screenshot is missing or changed')
    if report.get('hostDrivesExposed') is not False or report.get('networkExposed') is not False or report.get('physicalUEFITest') is not False:raise RuntimeError('QEMU isolation assertions missing')
    if report.get('sourcePackageSHA256')!=man.get('sourcePackageSHA256') or report.get('sourceISOSHA256')!=man.get('sourceISOSHA256') or report.get('deployedPayloadSHA256')!=man.get('deployedPayloadSHA256'):raise RuntimeError('FirPE input manifest bindings differ')
    if report.get('ringConfigSHA256')!=sha(Q/'stage/boot/grub/grub.cfg') or report.get('ringPickerSHA256')!=sha(Q/'stage/EFI/TribootRing/Picker.efi'):raise RuntimeError('Current Ring release binding differs')
    archive=RUN/'report-pre-visual-review.json'
    if archive.exists():raise RuntimeError('Report archive exists; do not replay')
    shutil.copyfile(REPORT,archive)
    if archive.read_bytes()!=REPORT.read_bytes():raise RuntimeError('Original report archive readback differs')
    report.update(status='FIRPE_QEMU_BOOT_PASSED_NOT_PHYSICAL',desktopVisible=True,desktopScreenshot=SCREEN.name,desktopScreenshotSHA256=sha(SCREEN),desktopVisibleAtSeconds=140,visualReview={'passed':True,'reviewedBy':'lead','reviewedAt':datetime.now().astimezone().isoformat(),'finding':'Visible WinPE desktop wallpaper, desktop shortcuts/icons, Windows taskbar, tray and clock in the exact screenshot.'},physicalFirPEBootVerified=False,physicalUEFITest=False,previousUnreviewedReportSHA256=sha(archive),originalPendingReportArchived=archive.name)
    data=(json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8');tmp=RUN/'report.visual-review.pending.json'
    with tmp.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    if REPORT.read_bytes()!=archive.read_bytes():raise RuntimeError('Report changed during visual review')
    os.replace(tmp,REPORT)
    if REPORT.read_bytes()!=data:raise RuntimeError('Final FirPE report readback differs')
    print(json.dumps({'status':report['status'],'run':str(RUN),'reportSHA256':sha(REPORT),'screenshotSHA256':report['desktopScreenshotSHA256'],'priorReportSHA256':sha(archive),'physicalUEFITest':False,'USBWritten':False},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
