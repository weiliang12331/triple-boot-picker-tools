"""Update the local worklog from completed, immutable Liquid receipts.
No device write, deployment replay, publication replay or active-time inflation.
"""
from pathlib import Path
from datetime import datetime
import hashlib,json,os
R=Path(__file__).resolve().parent;L=R/'usb-liquid-ui-20261207';B=R/'boot-final-20261207'
def load(p):return json.loads(p.read_text('utf-8-sig'))
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 dep=load(B/'usb-liquid-deployment-20261207.json');post=load(B/'usb-liquid-postflush-20261207.json');pub=load(B/'usb-liquid-publication-20261207.json');validation=load(L/'validation-summary.json')
 if dep['status']!='LIQUID_WRITTEN_READBACK_PASSED_NOT_BOOT_VERIFIED' or post['status']!='LIQUID_POSTFLUSH_READBACK_PASSED_NOT_BOOT_VERIFIED' or pub['status']!='LIQUID_EVIDENCE_AND_NOTES_PUBLISHED_NOT_PHYSICAL_ACCEPTANCE':raise RuntimeError('Completed receipt chain required')
 if post['receiptSHA256']!=sha((B/'usb-liquid-deployment-20261207.json').read_bytes()) or pub['postflushSHA256']!=sha((B/'usb-liquid-postflush-20261207.json').read_bytes()):raise RuntimeError('Receipt binding differs')
 p=R/'WORKLOG-20261207.json';old=p.read_bytes();log=load(p)
 if 'liquidUI' in log:raise RuntimeError('Liquid handoff already recorded; inspect before retry')
 if log['entries'][-1].get('end') is not None:raise RuntimeError('Unexpected worklog interval')
 entry=log['entries'][-1];entry['end']=pub['finishedAt'];entry['state']='closed';entry['kind']='external_dependency_with_intermittent_design_and_host_interruptions'
 entry['detail']='Conservatively excluded from active-seconds total: physical Motion feedback reported old black blocks gone but rejected visuals/performance/ratio; review-only dark logo design confirmed, intermittent implementation/testing, explicit pauses and Host restarts. Completed Liquid backup/deploy and publication times are recorded separately from immutable receipts; no continuous work is claimed across these gaps.'
 log['entries'].append({'activityId':'usb-liquid-release-20261207','kind':'observed_liquid_release_and_verification','start':dep['startedAt'],'end':pub['finishedAt'],'state':'closed','countAsActiveWork':False,'detail':'Exact approved artwork, production EFI and15 integrated isolated UEFI/GRUB cases plus explicit1280x800/1920x1080 synthetic-panel runs validated. Strict no-screendump performance run903frames passed <=16667us work and same-episode gaps. SameSanDisk dual backup and4-file release deployed/read back20:46; external flush and independent postflush20:48;214 evidence files and5notes published/read back20:50. This record is inside the conservatively excluded mixed interval and adds no active seconds. PhysicalUI/FPS/OSboots remain unverified.'})
 log['entries'].append({'kind':'external_dependency','start':pub['finishedAt'],'end':None,'state':'open','countAsActiveWork':False,'detail':'Await one-time UEFI SanDisk boot and physical LiquidUI ratio/motion/countdown, Windows/macOS/Ubuntu boot observations. No automatic restart, running jobs, native repair or firmware mutation.'})
 log['currentStatus']='Liquid dark-logo USB interface deployed, volume cache flushed and exact four-file postflush readback passed;903 measured emulator animation frames passed strict16.667ms work and in-episode cadence.15 integrated cases and3 output modes validated.214 evidence files and5notes published. Physical UI/FPS and realOSboot/whole acceptance remain pending; no restart.'
 log['currentBackgroundJob']=None
 log['liquidUI']={'deploymentReceipt':str(B/'usb-liquid-deployment-20261207.json'),'postflushReport':str(B/'usb-liquid-postflush-20261207.json'),'publicationReceipt':str(B/'usb-liquid-publication-20261207.json'),'evidenceDirectory':pub['destination'],'writtenAt':dep['finishedAt'],'postflushAt':post['observedAt'],'publishedAt':pub['finishedAt'],'newMenuSHA256':dep['newMenuSHA256'],'newManifestSHA256':dep['newManifestSHA256'],'releaseFiles':dep['releaseFiles'],'localBackup':dep['backupDirectory'],'USBBackup':dep['USBBackupDirectory'],'releaseFilesVerified':4,'integratedCases':validation['integratedCases'],'simulatedOutputModes':validation['simulatedNativeOutputModes'],'syntheticPanelScope':'1280x800 and1920x1080 EDID injection on unchanged production binary; not physical panels','performance':validation['performanceSummary'],'physicalUEFITest':False,'physicalHardwareFPSMeasured':False,'physicalZeroDroppedFramesVerified':False,'actualOSBootTested':False,'wholeAcceptancePassed':False,'restartRequested':False}
 log['motionUI']['historicalUserReportedBlackBlocksGone']=True
 log['motionUI']['historicalUserRejectedAppearanceFrameRateAndRatio']=True
 log['nativeCandidate']['compatibleWithCurrentUSBMenu']=False
 data=(json.dumps(log,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
 backup=B/('worklog-before-liquid-'+sha(old)[:16]+'.json')
 if not backup.exists():
  with backup.open('xb') as f:f.write(old);f.flush();os.fsync(f.fileno())
 temp=p.with_name('WORKLOG-20261207.liquid-pending.json')
 with temp.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
 if p.read_bytes()!=old:raise RuntimeError('Worklog changed concurrently')
 os.replace(temp,p)
 if p.read_bytes()!=data:raise RuntimeError('Worklog readback differs')
 print(json.dumps({'status':'LIQUID_LOCAL_HANDOFF_RECORDED','worklog':str(p),'backup':str(backup),'activeSecondsFinalized':log['activeSecondsFinalized'],'physicalAcceptancePending':True,'restartRequested':False},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
