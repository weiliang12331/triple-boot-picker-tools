"""Ring deployment fault tests: every write is rebound below workspace tests.
Real immutable helper I/O is used, with identity/protected hardware reads mocked.
Synthetic apply/postflush calls never access G/H/E or invoke real preflight.
"""
from __future__ import annotations
from contextlib import redirect_stdout
import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import plistlib
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.dont_write_bytecode=True
TESTS=Path(__file__).resolve().parent;R=TESTS.parents[1]
SOURCE=R/'deploy-usb-ring-ui-20261207.py';HELPER=R/'deploy-usb-liquid-ui-20261207.py'

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec)
    exec(compile(path.read_bytes(),str(path),'exec'),m.__dict__);return m

def env(value='none'):
    b=b'# GRUB Environment Block\ntriboot_choice='+value.encode()+b'\n'
    return b+b'#'*(1024-len(b))

def md5manifest(cfg):
    rows=[hashlib.md5(cfg).hexdigest()+'  ./boot/grub/grub.cfg']
    rows += [hashlib.md5(str(i).encode()).hexdigest()+'  ./files/f'+str(i) for i in range(947)]
    return ('\r\n'.join(rows)+'\r\n').encode()

class RingReview(unittest.TestCase):
    def setUp(self):
        self.r=load('ring_fixture',SOURCE);self.h=load('immutable_liquid_fixture',HELPER)
        self.assertEqual(self.r.sha(HELPER.read_bytes()),self.r.HELPER_SHA)
        self.tmp=tempfile.TemporaryDirectory(prefix='ring-review-',dir=TESTS);self.root=Path(self.tmp.name).resolve();self.addCleanup(self.cleanup)
        r,h=self.r,self.h;r.R=self.root;r.Q=self.root/'ring';r.L=self.root/'liquid';r.B=self.root/'out';r.USB=self.root/'usb'
        for p in (r.Q,r.L,r.B,r.USB/'EFI',r.USB/'EFI/BOOT',r.USB/'boot/grub'):p.mkdir(parents=True,exist_ok=True)
        self.put(r.USB/'EFI/BOOT/BOOTX64.EFI',b'unchanged-root-loader')
        self.put(r.USB/'boot/grub/normal.mod',b'unchanged-grub-module')
        r.RECEIPT=r.B/'ring-receipt.json';r.BACKUP=r.B/'ring-backup';r.UB=r.USB/'ring-backup';r.NOTE=r.USB/'ring-note.txt'
        h.BASE=self.root;h.USB=r.USB;h.identity=lambda:{'fixture':True}
        h.INTERNAL_PROTECTED={'H:\\EFI\\OC\\config.plist':'protected-config','H:\\EFI\\OC\\OpenCore.efi':'protected-oc'}
        self.protected={'USBDeviceIdentity':{'fixture':True},'internalProtected':{'fixture':'unchanged'},'USBLoaders':{'fixture':'unchanged'}}
        h.protected_snapshot=lambda ctx:copy.deepcopy(self.protected)
        r.__file__=str(self.root/SOURCE.name);self.put(Path(r.__file__),SOURCE.read_bytes())
        self.oldcfg=b'SYNTHETIC-LIQUID-CFG';self.oldmd5=md5manifest(self.oldcfg)
        r.PRIOR_CFG=r.sha(self.oldcfg);r.PRIOR_MD5=r.sha(self.oldmd5)
        original=md5manifest(b'SYNTHETIC-ORIGINAL-CFG')
        h.load_baselines=lambda ctx:ctx.update(originalMD5=original)
        self.put(r.USB/'boot/grub/grub.cfg',self.oldcfg);self.put(r.USB/'md5sum.txt',self.oldmd5)
        oldfiles={'EFI/TribootLiquid/Picker.efi':b'old-picker','EFI/TribootLiquid/assets.bin':b'old-assets','EFI/TribootLiquid/choice.env':env('safe'),'boot/grub/grub.cfg':self.oldcfg}
        self.oldrows=self.rows(oldfiles)
        for p,b in oldfiles.items():self.put(r.USB/p,b)
        self.put(r.L/'release-manifest.json',r.encoded({'files':self.oldrows}))
        local=r.B/'usb-liquid-backup-20261207';remote=r.USB/'triboot-backup-liquid-20261207'
        backups={'grub.cfg.before-liquid':b'motion-cfg','md5sum.txt.before-liquid':b'motion-md5','TribootMotion.choice.env.before-liquid':env('windows')}
        for name,b in backups.items():self.put(local/name,b);self.put(remote/name,b)
        prev={'status':'LIQUID_WRITTEN_READBACK_PASSED_NOT_BOOT_VERIFIED','doNotReplay':True,'USBWriteOutcome':'ALL_AUTHORIZED_WRITES_READBACK_PASSED','USBWritePossiblyPartial':False,'activeOperation':None,'all4ReleaseFilesReadbackMatched':True,'releaseFiles':self.oldrows,'newMenuSHA256':r.PRIOR_CFG,'newManifestSHA256':r.PRIOR_MD5,'releaseManifestSHA256':r.sha((r.L/'release-manifest.json').read_bytes()),'USBVolume':h.EXPECTED_VOLUME,'protectedBefore':self.protected,'protectedAfter':self.protected,'backupDirectory':str(local),'USBBackupDirectory':str(remote),'priorMenuSHA256':r.sha(backups['grub.cfg.before-liquid']),'priorManifestSHA256':r.sha(backups['md5sum.txt.before-liquid']),'oldMotionChoiceSnapshot':{'SHA256':r.sha(env('windows'))}}
        self.put(r.B/'usb-liquid-deployment-20261207.json',r.encoded(prev))
        staged=dict(zip(r.PATHS,(b'SYNTHETIC-PE',b'SYNTHETIC-ASSETS',env(),b'SYNTHETIC-RING-CFG')))
        for p,b in staged.items():self.put(r.Q/'stage'/p,b)
        self.put(r.Q/'release-manifest.json',r.encoded({'files':self.rows(staged)}))
        cfg={'Misc':{'Boot':{'ShowPicker':False,'HideAuxiliary':True,'Timeout':0,'LauncherOption':'Disabled'},'Security':{'AllowSetDefault':False,'ScanPolicy':524547},'Entries':[],'BlessOverride':[],'Tools':[]}}
        mac={'EFI/OC-MacDirect/config.plist':plistlib.dumps(cfg),'EFI/OC-MacDirect/OpenCore.efi':b'SYNTHETIC-OC','EFI/OC-MacDirect/Drivers/OpenRuntime.efi':b'SYNTHETIC-DRIVER'}
        for p,b in mac.items():self.put(r.Q/'macos-direct'/p,b)
        (r.Q/'macos-direct/EFI/OC-MacDirect/Empty').mkdir()
        inv=r._mac_inventory(h);validate=b'OpenCore 1.0.9 No issues found'
        manifest={'files':self.rows(mac),'directories':inv['directories'],'fileCount':inv['fileCount'],'totalBytes':inv['totalBytes'],'payloadRootSHA256':inv['rootSHA256'],'workspacePayloadRoot':'EFI/OC-MacDirect','intendedUSBPath':'EFI/OC-MacDirect','ocvalidatepassed':True,'OpenCoreSHA256':r.sha(mac['EFI/OC-MacDirect/OpenCore.efi']),'configSHA256':r.sha(mac['EFI/OC-MacDirect/config.plist']),'ocvalidate':{'candidate':{'passed':True,'returnCode':0,'version':'1.0.9','outputFile':'ocvalidate-candidate.txt','outputSHA256':r.sha(validate)}},'sourceProtectedBeforeAfter':{'passed':True,'before':'same','after':'same','protectedConfigBeforeAfter':'protected-config','protectedOpenCoreBeforeAfter':'protected-oc','fileCount':146},'copyReadback':{'passed':True,'onlyDifferentPayloadFileAfterEdits':'config.plist'},'unchanged':{'allOriginalFilesCopied':True}}
        manifest['scanverification']={'ScanPolicy':524547,'predefinedDiskBootOptionsFiltered':True,'hiddenPickerLazyScanFiltered':True,'physicalUSBScanVerified':False}
        self.put(r.Q/'macos-direct/manifest.json',r.encoded(manifest))
        self.put(r.Q/'macos-direct/ocvalidate-candidate.txt',validate)
        self.put(r.Q/'macos-direct/final-readback.json',r.encoded({'passed':True,'manifestSHA256':r.sha(r.encoded(manifest)),'manifestFileCount':len(mac),'failures':[],'runtimeMacBootVerified':False}))
        self.put(r.Q/'macos-direct/config-whitelist-diff.json',r.encoded({'passed':True,'candidateSHA256':manifest['configSHA256'],'exactSemanticChangeCount':7,'protectedSectionsIdentical':['ACPI','Booter','DeviceProperties','Kernel','NVRAM','PlatformInfo','UEFI'],'identityValuesIncludedInReport':False}))
        self.put(r.Q/'unit-evidence.txt',b'Unit fixture; not runtime evidence')
        firpe={
            'BOOT/DRIVERS/NETWORK.7Z':b'network archive fixture',
            'BOOT/DRIVERS/NETWORK.INDEX':b'network index fixture',
            'EFI/FirPE/BCD':b'B'*28672,
            'EFI/FirPE/bootx64.efi':b'firpe boot manager fixture',
            'EFI/Microsoft/Boot/BCD':b'B'*28672,
            'EFI/Microsoft/Boot/BCD.LOG':b'offline generated BCD transaction log',
            'EFI/Microsoft/Boot/BCD.LOG1':b'',
            'EFI/Microsoft/Boot/BCD.LOG2':b'',
            'EFI/Microsoft/Boot/Fonts/CHS_BOOT.TTF':b'chinese font fixture',
            'EFI/Microsoft/Boot/Fonts/WGL4_BOOT.TTF':b'font fixture',
            'FirPE/boot/11pex64.wim':b'WIM fixture bytes',
            'FirPE/boot/boot.sdi':b'SDI fixture bytes'}
        for rel,data in firpe.items():self.put(r.Q/'firpe-addition/stage'/rel,data)
        firpe['EFI/Microsoft/Boot/BCD.LOG1']=b'';firpe['EFI/Microsoft/Boot/BCD.LOG2']=b''
        deployed={p:firpe[p] for p in r.FIRPE_DEPLOY_PATHS};deployed_rows=sorted(self.rows(deployed),key=lambda x:x['path'])
        source_files={
            'BOOT/DRIVERS/NETWORK.7Z':firpe['BOOT/DRIVERS/NETWORK.7Z'],
            'BOOT/DRIVERS/NETWORK.INDEX':firpe['BOOT/DRIVERS/NETWORK.INDEX'],
            'EFI/BOOT/BOOTX64.EFI':firpe['EFI/FirPE/bootx64.efi'],
            'BOOT/11PEX64.WIM':firpe['FirPE/boot/11pex64.wim'],
            'BOOT/BOOT.SDI':firpe['FirPE/boot/boot.sdi'],
            'EFI/MICROSOFT/BOOT/BCD':b'original source bcd',
            'EFI/MICROSOFT/BOOT/FONTS/CHS_BOOT.TTF':firpe['EFI/Microsoft/Boot/Fonts/CHS_BOOT.TTF'],
            'EFI/MICROSOFT/BOOT/FONTS/WGL4_BOOT.TTF':firpe['EFI/Microsoft/Boot/Fonts/WGL4_BOOT.TTF']}
        source_rows=[{'path':p,'bytes':len(b),'SHA256':r.sha(b)} for p,b in source_files.items()]
        while len(source_rows)<50:
            i=len(source_rows);source_rows.append({'path':f'Fixture/extra-{i}.bin','bytes':1,'SHA256':hashlib.sha256(str(i).encode()).hexdigest()})
        source_manifest={'status':'OFFICIAL_CHECKSUM_MATCHED_PACKAGE_ISO_EXTRACTED_WORKSPACE_ONLY','FirPEVersion':'2.0.2','sourcePackageSHA256':'5fbfd0c581d1ebeb9de4970bcaa7248dae1c4ddc524092f6706c1ca862281bff','sourceISOSHA256':'5911073ba3ddd2332d9963f3771879e1f6a283c140fa1b5b9d86e9004aa8b365','sourceBootWimSHA256':r.sha(firpe['FirPE/boot/11pex64.wim']),'knownImportantPaths':{'BOOT/11PEX64.WIM':{'SHA256':r.sha(firpe['FirPE/boot/11pex64.wim'])}},'files':source_rows}
        self.put(r.Q/'firpe-source/payload-manifest.json',r.encoded(source_manifest))
        official={'MD5':'1b887083efc8bbfb916487c7e5185ce2','SHA1':'859d9aa51766e9b399b1244b44d3c6b3573f9afb','CRC32':'50275eb3'}
        self.put(r.Q/'firpe-source/download-status.json',r.encoded({'completed':True,'acceptedAsOfficialIdenticalPackage':True,'sourceRepositoryOfficial':False,'expected':official,'actual':{**official,'SHA256':source_manifest['sourcePackageSHA256']}}))
        addition={'files':self.rows(firpe),'sourcePackageSHA256':source_manifest['sourcePackageSHA256'],'sourceISOSHA256':source_manifest['sourceISOSHA256'],'sourceBootWimSHA256':source_manifest['sourceBootWimSHA256'],'sourceBootManagerSHA256':r.sha(firpe['EFI/FirPE/bootx64.efi']),'officialPublishedChecksumsMatched':True,'untrustedTransportMatchedOfficialBytes':True,'offlineBCDCommands':[{'exitCode':0,'command':['bcdedit.exe','/store',str((r.Q/'firpe-addition/stage/EFI/Microsoft/Boot/BCD').resolve()),'/timeout','0']}],'offlineBCDOnly':True,'activeSystemBCDChanged':False}
        self.put(r.Q/'firpe-addition/manifest.json',r.encoded(addition))
        dispatch_path='test-results/firpe-dispatch/report.json';dispatch={'status':'RING_UEFI_CASE_PASSED','case':'firpe','pickerSHA256':r.sha(staged[r.PATHS[0]]),'productionConfigSHA256':r.sha(staged[r.PATHS[3]]),'observedDispatch':['firpe'],'physicalUEFITest':False,'hostDrivesExposed':False,'networkExposed':False};dispatch_bytes=r.encoded(dispatch);self.put(r.Q/dispatch_path,dispatch_bytes)
        perf_path='test-results/performance/report.json';perf={'case':'performance','status':'RING_UEFI_CASE_PASSED','pickerSHA256':r.sha(staged[r.PATHS[0]]),'productionConfigSHA256':r.sha(staged[r.PATHS[3]])};perf_bytes=r.encoded(perf);self.put(r.Q/perf_path,perf_bytes)
        report_path='firpe-addition/test-results/synthetic/report.json';shot_path='firpe-addition/test-results/synthetic/winpe.png';shot=b'fake-png-screenshot-fixture'
        self.put(r.Q/shot_path,shot)
        report={'status':'FIRPE_QEMU_BOOT_PASSED_NOT_PHYSICAL','case':'firpe','physicalUEFITest':False,'hostDrivesExposed':False,'networkExposed':False,'sourcePackageSHA256':source_manifest['sourcePackageSHA256'],'sourceISOSHA256':source_manifest['sourceISOSHA256'],'sourcePayloadManifestSHA256':r.sha((r.Q/'firpe-source/payload-manifest.json').read_bytes()),'deployedFiles':deployed_rows,'deployedPayloadSHA256':r._canonical_rows_sha(deployed_rows),'ringConfigSHA256':r.sha(staged[r.PATHS[3]]),'ringPickerSHA256':r.sha(staged[r.PATHS[0]]),'ringFirPEDispatchReport':dispatch_path,'ringFirPEDispatchReportSHA256':r.sha(dispatch_bytes),'ringPerformanceCaseSHA256':r.sha(perf_bytes),'screenshotsSHA256':{'winpe.png':r.sha(shot)},'desktopVisible':True,'desktopScreenshot':'winpe.png','desktopScreenshotSHA256':r.sha(shot),'desktopVisibleAtSeconds':140,'visualReview':{'passed':True,'reviewedBy':'fixture','finding':'Visible WinPE desktop fixture'}}
        report_bytes=r.encoded(report);self.put(r.Q/report_path,report_bytes)
        ext={'name':'FirPE 2.0.2','status':'FIRPE_QEMU_BOOT_PASSED_NOT_PHYSICAL','sourcePackageSHA256':source_manifest['sourcePackageSHA256'],'sourceISOSHA256':source_manifest['sourceISOSHA256'],'sourceManifestSHA256':report['sourcePayloadManifestSHA256'],'sourceOfficialHashes':official,'transportRepositoryOfficial':False,'transportContentMatchedOfficialHashes':True,'deployedFiles':deployed_rows,'testEvidence':report_path,'testEvidenceSHA256':r.sha(report_bytes)}
        tests={name:{'passed':True,'evidence':['unit-evidence.txt']} for name in r.REQUIRED_TESTS}
        tests['macOSDirectStatic']['evidence']=list(r.MAC_EVIDENCE)
        tests['measuredFrameBudget']['evidence']=['unit-evidence.txt',perf_path]
        tests['firpeBoot']['evidence']=['unit-evidence.txt',report_path,shot_path,dispatch_path]
        self.put(r.Q/'validation-summary.json',r.encoded({'status':'RING_RELEASE_VALIDATION_PASSED','releaseFiles':self.rows(staged),'physicalUEFITest':False,'physicalFirPEBootVerified':False,'externalPayload':ext,'tests':tests}))

    def cleanup(self):
        assert self.root.parent==TESTS and self.root.name.startswith('ring-review-') and not self.root.is_symlink()
        self.tmp.cleanup()
    def put(self,p,data):
        assert p.is_relative_to(self.root);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    def rows(self,files):return [{'path':p,'bytes':len(b),'SHA256':self.r.sha(b)} for p,b in files.items()]
    def ctx(self):
        r,h=self.r,self.h;ctx=r.inputs(h);ctx['externalProtectedBefore']=r._external_targets(h,ctx['firpe']);ctx.update(oldCFG=self.oldcfg,oldMD5=self.oldmd5,oldChoice=env('safe'),newMD5=h.rewrite_cfg_md5(self.oldmd5,ctx['staged'][r.PATHS[3]]),protectedBefore=r.snapshot(h,ctx));return ctx
    def run_fixture(self):
        ctx=self.ctx();self.r.preflight=lambda h:ctx
        with redirect_stdout(io.StringIO()):self.r.apply(self.h)
        return ctx
    def minimal_record(self):return {'status':'PREPARED','operations':[],'activeOperation':None,'USBWriteAttempted':False,'USBWritePossiblyPartial':False,'USBWriteOutcome':'NOT_ATTEMPTED'}

    def test_contract_has_four_release_rows_and_fifteen_required_tests(self):
        ctx=self.ctx();self.assertEqual(len(ctx['release']['files']),4);self.assertEqual(len(self.r.REQUIRED_TESTS),15)
    def test_static_inputs_accept_actual_lowercase_ocvalidate_schema(self):self.assertTrue(self.ctx()['macManifest']['ocvalidatepassed'])
    def test_extra_failed_test_blocks(self):
        p=self.r.Q/'validation-summary.json';v=json.loads(p.read_bytes());v['tests']['extra']={'passed':False,'evidence':['unit-evidence.txt']};self.put(p,self.r.encoded(v))
        with self.assertRaises(RuntimeError):self.r.inputs(self.h)
    def test_empty_evidence_blocks(self):
        self.put(self.r.Q/'unit-evidence.txt',b'')
        with self.assertRaises(RuntimeError):self.r.inputs(self.h)
    def test_mac_missing_inventory_file_blocks(self):
        self.put(self.r.Q/'macos-direct/EFI/OC-MacDirect/extra.efi',b'unknown')
        with self.assertRaisesRegex(RuntimeError,'inventory'):self.r.inputs(self.h)
    def test_mac_report_binding_blocks_tamper(self):
        p=self.r.Q/'macos-direct/final-readback.json';v=json.loads(p.read_bytes());v['manifestSHA256']='0'*64;self.put(p,self.r.encoded(v))
        with self.assertRaisesRegex(RuntimeError,'static reports'):self.r.inputs(self.h)
    def test_firpe_exact_external_contract_and_deployment_digest(self):
        ctx=self.ctx();rows=ctx['firpe']['deployedRows'];self.assertEqual(len(rows),10)
        self.assertEqual(self.r._canonical_rows_sha(rows),ctx['firpe']['testReport']['deployedPayloadSHA256'])
        self.assertNotIn('EFI/BOOT/BOOTX64.EFI',[r['path'] for r in rows])
        self.assertIn('EFI/Microsoft/Boot/BCD.LOG',[r['path'] for r in rows])
        self.assertNotIn('EFI/Microsoft/Boot/BCD.LOG1',[r['path'] for r in rows])
        self.assertIn('BOOT/DRIVERS/NETWORK.7Z',[r['path'] for r in rows])

    def test_firpe_source_official_checksum_spoof_blocks(self):
        p=self.r.Q/'firpe-source/download-status.json';v=json.loads(p.read_bytes());v['actual']['MD5']='0'*32;self.put(p,self.r.encoded(v))
        with self.assertRaisesRegex(RuntimeError,'published checksums'):self.r.inputs(self.h)

    def test_existing_firpe_target_is_refused_before_apply(self):
        ctx=self.ctx();self.put(self.r.USB/'boot/DRIVERS/NETWORK.7Z',b'preexisting user data')
        with self.assertRaises(RuntimeError):
            self.r._external_targets(self.h,ctx['firpe'])
        self.assertEqual((self.r.USB/'boot/DRIVERS/NETWORK.7Z').read_bytes(),b'preexisting user data')

    def test_firpe_validation_schema_and_qemu_status_are_mandatory(self):
        vp=self.r.Q/'validation-summary.json';orig=json.loads(vp.read_bytes())
        changed=copy.deepcopy(orig);changed['tests']['firpeBoot']['passed']=False;self.put(vp,self.r.encoded(changed))
        with self.assertRaises(RuntimeError):self.r.inputs(self.h)
        self.put(vp,self.r.encoded(orig))
        ext=copy.deepcopy(orig);ext['externalPayload']['unexpected']=True;self.put(vp,self.r.encoded(ext))
        with self.assertRaises(RuntimeError):self.r.inputs(self.h)
        self.put(vp,self.r.encoded(orig))
        report_path=Path(orig['externalPayload']['testEvidence']);rp=self.r.Q/report_path;val=json.loads(rp.read_bytes());val['deployedPayloadSHA256']='0'*64;self.put(rp,self.r.encoded(val))
        with self.assertRaises(RuntimeError):self.r.inputs(self.h)

    def test_mac_unsafe_duplicate_or_boolean_rows_rejected(self):
        for row in ({'path':'EFI/OC-MacDirect/../x','bytes':1,'SHA256':'a'*64},{'path':'EFI/OC-MacDirect/a','bytes':True,'SHA256':'a'*64}):
            with self.assertRaises(RuntimeError):self.r._strict_mac_rows(self.h,[row])
        with self.assertRaises(RuntimeError):self.r._strict_mac_rows(self.h,[{'path':'EFI/OC-MacDirect/a','bytes':1,'SHA256':'a'*64},{'path':'EFI/OC-MacDirect/A','bytes':1,'SHA256':'a'*64}])
    def test_old_liquid_safe_runtime_and_extra_file_preserved(self):
        self.put(self.r.USB/'EFI/TribootLiquid/runtime.log',b'preserved')
        ctx=self.run_fixture();self.assertEqual(ctx['oldChoice'],env('safe'));self.assertEqual((self.r.USB/'EFI/TribootLiquid/runtime.log').read_bytes(),b'preserved')
    def test_success_copies_full_packages_empty_dirs_and_dual_backups(self):
        ctx=self.run_fixture();record=json.loads(self.r.RECEIPT.read_bytes());self.assertEqual(record['status'],self.r.SUCCESS)
        self.assertTrue((self.r.USB/'EFI/OC-MacDirect/Empty').is_dir());self.assertEqual((self.r.USB/'md5sum.txt').read_bytes(),ctx['newMD5'])
        self.assertTrue((self.r.USB/'boot/DRIVERS').is_dir());self.assertTrue((self.r.USB/'EFI/Microsoft/Boot').is_dir());self.assertTrue((self.r.USB/'EFI/FirPE').is_dir());self.assertTrue((self.r.USB/'FirPE/boot').is_dir())
        self.assertEqual((self.r.USB/'BOOT/DRIVERS/NETWORK.7Z').read_bytes(),self.r.inputs(self.h)['firpe']['payload']['BOOT/DRIVERS/NETWORK.7Z'])
        self.assertEqual((self.r.USB/'EFI/FirPE/BCD').read_bytes(),(self.r.USB/'EFI/Microsoft/Boot/BCD').read_bytes())
        self.assertEqual((self.r.USB/'EFI/BOOT/BOOTX64.EFI').read_bytes(),b'unchanged-root-loader');self.assertEqual((self.r.USB/'boot/grub/normal.mod').read_bytes(),b'unchanged-grub-module')
        self.assertFalse((self.r.USB/'EFI/Microsoft/Boot/BCD.LOG1').exists())
        self.assertTrue(record['externalPayloadFilesMatched']);self.assertFalse(record['physicalFirPEBootVerified'])
        for folder in (self.r.BACKUP,self.r.UB):
            self.assertEqual((folder/'TribootLiquid.choice.env.before-ring').read_bytes(),env('safe'))
            self.assertEqual((folder/'grub.cfg.before-ring').read_bytes(),self.oldcfg)
        self.assertFalse(record['USBWritePossiblyPartial']);self.assertFalse(record['physicalUEFITest'])
    def test_package_failure_never_switches_cfg_or_restores(self):
        ctx=self.ctx();self.r.preflight=lambda h:ctx;original=self.h.write_new
        def fail(path,*args,**kwargs):
            if path==self.r.USB/'EFI/OC-MacDirect/OpenCore.efi':raise OSError('injected copy failure')
            return original(path,*args,**kwargs)
        with patch.object(self.h,'write_new',fail),redirect_stdout(io.StringIO()),self.assertRaises(OSError):self.r.apply(self.h)
        self.assertEqual((self.r.USB/'boot/grub/grub.cfg').read_bytes(),self.oldcfg);rec=json.loads(self.r.RECEIPT.read_bytes());self.assertFalse(rec['automaticRestore']);self.assertTrue(rec['USBWritePossiblyPartial'])
    def test_unknown_concurrent_cfg_not_overwritten(self):
        ctx=self.ctx();self.r.preflight=lambda h:ctx;original=self.h.atomic_replace
        def concurrent(path,*args,**kwargs):
            if path==self.r.USB/'boot/grub/grub.cfg':self.put(path,b'unknown-concurrent')
            return original(path,*args,**kwargs)
        with patch.object(self.h,'atomic_replace',concurrent),redirect_stdout(io.StringIO()),self.assertRaises(RuntimeError):self.r.apply(self.h)
        self.assertEqual((self.r.USB/'boot/grub/grub.cfg').read_bytes(),b'unknown-concurrent');self.assertEqual((self.r.USB/'md5sum.txt').read_bytes(),self.oldmd5)
    def test_cfg_replace_after_effect_interrupt_is_journaled_without_restore(self):
        ctx=self.ctx();self.r.preflight=lambda h:ctx;original=self.h.os.replace
        def interrupt(src,dst):
            original(src,dst)
            if Path(dst)==self.r.USB/'boot/grub/grub.cfg':raise KeyboardInterrupt('after cfg replacement')
        with patch.object(self.h.os,'replace',interrupt),redirect_stdout(io.StringIO()),self.assertRaises(KeyboardInterrupt):self.r.apply(self.h)
        self.assertEqual((self.r.USB/'boot/grub/grub.cfg').read_bytes(),ctx['staged'][self.r.PATHS[3]]);self.assertEqual((self.r.USB/'md5sum.txt').read_bytes(),self.oldmd5)
        rec=json.loads(self.r.RECEIPT.read_bytes());self.assertIn('temporaryPath',rec['operations'][-1]);self.assertTrue(rec['USBWritePossiblyPartial'])
    def test_existing_receipt_not_owned_or_overwritten(self):
        self.put(self.r.RECEIPT,b'unknown');j=self.r.Journal(self.h,self.minimal_record())
        with self.assertRaises(FileExistsError):j.reserve()
        self.assertFalse(j.owned);self.assertEqual(self.r.RECEIPT.read_bytes(),b'unknown')
    def test_receipt_fsync_failure_creates_only_local_fallback(self):
        j=self.r.Journal(self.h,self.minimal_record())
        with patch.object(self.r.os,'fsync',side_effect=OSError('fsync failure')),self.assertRaises(OSError):j.reserve()
        old=self.r.RECEIPT.read_bytes();j.fail(OSError('fsync failure'));self.assertEqual(self.r.RECEIPT.read_bytes(),old);self.assertTrue(Path(j.record['separateFailureRecord']).is_relative_to(self.r.B))
    def test_durable_started_precedes_action(self):
        j=self.r.Journal(self.h,self.minimal_record());j.reserve()
        def fail():
            rec=json.loads(self.r.RECEIPT.read_bytes());self.assertEqual(rec['operations'][-1]['writeOutcome'],'MAY_HAVE_PARTIALLY_OCCURRED');self.assertTrue(rec['USBWritePossiblyPartial']);raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):j.run('WRITE',self.r.USB/'new',fail,True)
    def test_postflush_is_readonly_and_binds_exact_receipt(self):
        ctx=self.run_fixture();before={str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()};report=self.r.postflush(self.h)
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()});self.assertEqual(report['receiptSHA256'],self.r.sha(self.r.RECEIPT.read_bytes()));self.assertFalse(report['USBWrittenByThisRun'])
    def test_partial_receipt_cannot_postflush(self):
        self.run_fixture();p=self.r.RECEIPT;rec=json.loads(p.read_bytes());rec['USBWritePossiblyPartial']=True;self.put(p,self.r.encoded(rec))
        with self.assertRaises(RuntimeError):self.r.postflush(self.h)
    def test_real_workspace_release_and_firpe_contract_inputs_without_hardware(self):
        r=load('ring_actual_workspace_inputs',SOURCE);h=load('liquid_actual_workspace_inputs',HELPER)
        with patch.object(h,'identity',side_effect=AssertionError('identity must not be queried by workspace inputs')):
            ctx=r.inputs(h)
        self.assertEqual(len(ctx['release']['files']),4);self.assertEqual(len(ctx['firpe']['deployedRows']),10)
        self.assertEqual(ctx['firpe']['externalPayload']['status'],'FIRPE_QEMU_BOOT_PASSED_NOT_PHYSICAL')
        self.assertEqual(ctx['firpe']['testReport']['desktopScreenshotSHA256'],ctx['firpe']['testReport']['screenshotsSHA256']['firpe-140.png'])

    def test_real_workspace_mac_inventory_matches_final_manifest_without_hardware_access(self):
        # Workspace-only read, intentionally no old baselines/identity/preflight.
        r=load('ring_real_inventory',SOURCE);h=load('liquid_real_inventory',HELPER);m=json.loads((r.Q/'macos-direct/manifest.json').read_bytes());inv=r._mac_inventory(h)
        self.assertEqual(inv['fileCount'],146);self.assertEqual(inv['files'],m['files']);self.assertEqual(inv['directories'],m['directories']);self.assertEqual(inv['rootSHA256'],m['payloadRootSHA256'])

if __name__=='__main__':unittest.main(verbosity=2)
