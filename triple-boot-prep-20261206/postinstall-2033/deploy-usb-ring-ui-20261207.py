"""Guarded one-shot Ring + macOS-direct USB update. Default is read-only.
Reuses the reviewed immutable Liquid helper for identity, old backups and atomic I/O.
No internal EFI, BCD, NVRAM, partition, original loader or restart changes.
"""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,importlib.util,json,os,plistlib,sys,uuid
sys.dont_write_bytecode=True
HELPER_SHA='e9df943c6964eeb94652a64641b9aa024acc1720aec6bef6c469e4101aae769c'
R=Path(__file__).resolve().parent;Q=R/'usb-ring-ui-20261207';L=R/'usb-liquid-ui-20261207';B=R/'boot-final-20261207';USB=Path('G:/')
RECEIPT=B/'usb-ring-deployment-20261207.json';BACKUP=B/'usb-ring-backup-20261207';UB=USB/'triboot-backup-ring-20261207';NOTE=USB/'TRIBOOT-RING-20261207.txt'
PRIOR_CFG='9a58c352e396522b5df3b3a507e6d781c39f58b9f841a0bdec0f40b7f64401c8';PRIOR_MD5='9551186f31eb2049cd307049d0772355751f36a29665fa708d6d79a78ceb9bc6'
PATHS=('EFI/TribootRing/Picker.efi','EFI/TribootRing/assets.bin','EFI/TribootRing/choice.env','boot/grub/grub.cfg')
SUCCESS='RING_WRITTEN_READBACK_PASSED_NOT_BOOT_VERIFIED'
EXECUTION={'receiptCreatedByThisRun':False,'USBWriteAttempted':False,'USBWriteOutcome':'NOT_ATTEMPTED'}
REQUIRED_TESTS=('productionPE','carouselMotion','fixedRing','measuredFrameBudget','nativeModeAndScaling','grubReturnDispatch','keyboardNavigation','rescueNavigation','timeout15s','escapeFallback','assetFallback','environmentFallback','staleChoiceReset','macOSDirectStatic','firpeBoot')
MAC_EVIDENCE=('macos-direct/manifest.json','macos-direct/final-readback.json','macos-direct/config-whitelist-diff.json','macos-direct/ocvalidate-candidate.txt')
FIRPE_SOURCE='firpe-source/payload-manifest.json'
FIRPE_ADD='firpe-addition/manifest.json'
FIRPE_DOWNLOAD='firpe-source/download-status.json'
FIRPE_EXCLUDED=('EFI/MICROSOFT/BOOT/BCD.LOG1','EFI/MICROSOFT/BOOT/BCD.LOG2')
FIRPE_OFFICIAL_HASHES={'MD5':'1b887083efc8bbfb916487c7e5185ce2','SHA1':'859d9aa51766e9b399b1244b44d3c6b3573f9afb','CRC32':'50275eb3'}
FIRPE_DEPLOY_PATHS=('BOOT/DRIVERS/NETWORK.7Z','BOOT/DRIVERS/NETWORK.INDEX','EFI/FirPE/BCD','EFI/FirPE/bootx64.efi','EFI/Microsoft/Boot/BCD','EFI/Microsoft/Boot/BCD.LOG','EFI/Microsoft/Boot/Fonts/CHS_BOOT.TTF','EFI/Microsoft/Boot/Fonts/WGL4_BOOT.TTF','FirPE/boot/11pex64.wim','FirPE/boot/boot.sdi')
NOTE_DATA='''三系统中央圆环轮转版及FirPE 2.0.2，2026-12-08
中央圆环固定，左右键轮转3系统，Down/Tab工具，Enter启动，Esc返回；救援工具中新增FirPE 2.0.2。
默认Windows15秒，任意按键取消。macOS使用USB独立OC-MacDirect副本跳过菜单；原内置OC保留。
FirPE文件按官方公开MD5/SHA1/CRC32对照包提取，隔离QEMU链式启动进入WinPE桌面；不代表物理UEFI或实机启动验收。
原948条md5清单仅修改grub.cfg唯一一行。Ring cfg/md5与Liquid运行态choice双备份；OC与FirPE新增路径均独立核验。
原Liquid/Motion/主题/旧备份/USB EFI启动器保持。内置EFI、BCD、NVRAM、分区和硬盘未改；没有自动重启。
物理FirPE/三系统启动、Ring动画FPS/零掉帧、整体验收仍待现场确认。中断检查回执，不重放。
'''.encode('utf-8-sig')
def sha(b):return hashlib.sha256(b).hexdigest()
def now():return datetime.now().astimezone().isoformat()
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def encoded(v):return (json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
def load(p):return json.loads(p.read_text('utf-8-sig'))
def helper():
    source=R/'deploy-usb-liquid-ui-20261207.py'
    data=source.read_bytes();require(sha(data)==HELPER_SHA,'Reviewed helper hash differs')
    spec=importlib.util.spec_from_file_location('ring_reviewed_io',source);h=importlib.util.module_from_spec(spec)
    exec(compile(data,str(source),'exec'),h.__dict__)  # Execute only the bytes whose SHA was checked; no second loader read or pycache.
    h.guarded_path(source,R);require(h.read_regular(source,R)==data,'Helper source changed while loading');return h

def _strict_mac_rows(h,rows):
    require(isinstance(rows,list) and rows, 'Missing full macOS direct package')
    seen=set()
    for row in rows:
        require(isinstance(row,dict) and set(row)=={'path','bytes','SHA256'}, 'Malformed macOS manifest row')
        rel=row['path'];require(isinstance(rel,str) and rel.startswith('EFI/OC-MacDirect/'), 'macOS path outside OC-MacDirect')
        h.safe_relative(rel)
        require(rel.casefold() not in seen, 'Duplicate macOS package path: '+rel);seen.add(rel.casefold())
        require(type(row['bytes']) is int and row['bytes']>0 and row['bytes']<=64*1024*1024, 'Invalid macOS byte count')
        require(isinstance(row['SHA256'],str) and len(row['SHA256'])==64 and all(c in '0123456789abcdef' for c in row['SHA256']), 'Invalid macOS SHA256')
    return rows


def _mac_inventory(h):
    root=Q/'macos-direct'/'EFI'/'OC-MacDirect';h.guarded_path(root,Q/'macos-direct')
    files=[];dirs=[]
    require(root.is_dir(),'macOS package root missing')
    for p in sorted(root.rglob('*'),key=lambda x:x.relative_to(root).as_posix().casefold()):
        h.guarded_path(p,Q/'macos-direct');rel=p.relative_to(root).as_posix()
        require(p.is_file() or p.is_dir(),'Non-regular macOS package entry: '+rel)
        if p.is_dir():dirs.append(rel)
        else:
            b=h.read_regular(p,Q/'macos-direct');files.append({'path':'EFI/OC-MacDirect/'+rel,'bytes':len(b),'SHA256':sha(b)})
    relative_rows=[dict(row,path=row['path'].removeprefix('EFI/OC-MacDirect/')) for row in files]
    canonical=json.dumps({'files':relative_rows,'directories':dirs},separators=(',',':'),ensure_ascii=True).encode('ascii')
    return {'files':files,'directories':['EFI/OC-MacDirect/'+d for d in dirs], 'rootSHA256':sha(canonical), 'fileCount':len(files), 'totalBytes':sum(x['bytes'] for x in files)}


def _canonical_rows_sha(rows):
    ordered=sorted(rows,key=lambda r:r['path'])
    return sha(json.dumps(ordered,ensure_ascii=True,separators=(',',':')).encode('utf-8'))


def _firpe_payload(h,ctx,tests):
    source=h.json_input(ctx,Q/FIRPE_SOURCE);addition=h.json_input(ctx,Q/FIRPE_ADD);download=h.json_input(ctx,Q/FIRPE_DOWNLOAD)
    require(source.get('status')=='OFFICIAL_CHECKSUM_MATCHED_PACKAGE_ISO_EXTRACTED_WORKSPACE_ONLY' and source.get('FirPEVersion')=='2.0.2','FirPE source manifest state/version differs')
    require(download.get('acceptedAsOfficialIdenticalPackage') is True and download.get('completed') is True and download.get('sourceRepositoryOfficial') is False and download.get('actual',{}).get('SHA256')==source.get('sourcePackageSHA256')=='5fbfd0c581d1ebeb9de4970bcaa7248dae1c4ddc524092f6706c1ca862281bff' and download.get('actual',{}).get('MD5')==download.get('expected',{}).get('MD5')==FIRPE_OFFICIAL_HASHES['MD5'] and download.get('actual',{}).get('SHA1')==download.get('expected',{}).get('SHA1')==FIRPE_OFFICIAL_HASHES['SHA1'] and download.get('actual',{}).get('CRC32')==download.get('expected',{}).get('CRC32')==FIRPE_OFFICIAL_HASHES['CRC32'],'FirPE package does not match recorded published checksums')
    require(source.get('sourcePackageSHA256')==download.get('actual',{}).get('SHA256') and source.get('sourceISOSHA256')=='5911073ba3ddd2332d9963f3771879e1f6a283c140fa1b5b9d86e9004aa8b365','FirPE package/ISO source binding differs')
    srcrows=source.get('files');require(isinstance(srcrows,list) and len(srcrows)==50,'FirPE source manifest rows differ')
    srcmap={}
    for row in srcrows:
        require(isinstance(row,dict) and set(row)=={'path','bytes','SHA256'},'Malformed FirPE source row')
        rel=row['path'];h.safe_relative(rel);require(rel.casefold() not in srcmap,'Duplicate source FirPE path')
        require(type(row['bytes']) is int and row['bytes']>0 and len(row['SHA256'])==64,'Invalid FirPE source row')
        srcmap[rel.casefold()]=row
    rows=addition.get('files');require(isinstance(rows,list) and len(rows)==12,'FirPE transfer manifest must include the exact 12 selected source rows')
    rowmap={}
    source_alias={'efi/firpe/bootx64.efi':'efi/boot/bootx64.efi','firpe/boot/11pex64.wim':'boot/11pex64.wim','firpe/boot/boot.sdi':'boot/boot.sdi','efi/firpe/bcd':'efi/microsoft/boot/bcd','efi/microsoft/boot/bcd.log':None}
    derived_paths={'efi/firpe/bcd','efi/microsoft/boot/bcd','efi/microsoft/boot/bcd.log','efi/microsoft/boot/bcd.log1','efi/microsoft/boot/bcd.log2'}
    for row in rows:
        require(isinstance(row,dict) and set(row)=={'path','bytes','SHA256'},'Malformed FirPE transfer row')
        rel=row['path'];h.safe_relative(rel);key=rel.casefold();require(key not in rowmap,'Duplicate FirPE transfer path')
        require(type(row['bytes']) is int and row['bytes']>=0 and isinstance(row['SHA256'],str) and len(row['SHA256'])==64 and all(c in '0123456789abcdef' for c in row['SHA256']),'Invalid FirPE transfer bytes/hash')
        source_key=source_alias.get(key,key);source_row=srcmap.get(source_key) if source_key is not None else None
        if key not in derived_paths:
            require(source_row is not None and row['bytes']==source_row['bytes'] and row['SHA256']==source_row['SHA256'],'FirPE transfer bytes differ from accepted extracted payload: '+rel)
        elif key=='efi/microsoft/boot/bcd.log':
            require(row['bytes']>0,'Generated FirPE BCD.LOG must be nonempty')
        elif key in {p.casefold() for p in FIRPE_EXCLUDED}:
            require(row['bytes']==0 and row['SHA256']==hashlib.sha256(b'').hexdigest(),'Excluded transaction logs must be zero bytes')
        rowmap[key]=row
    require(set(rowmap)=={p.casefold() for p in ('BOOT/DRIVERS/NETWORK.7Z','BOOT/DRIVERS/NETWORK.INDEX','EFI/FirPE/BCD','EFI/FirPE/bootx64.efi','EFI/Microsoft/Boot/BCD','EFI/Microsoft/Boot/BCD.LOG','EFI/Microsoft/Boot/BCD.LOG1','EFI/Microsoft/Boot/BCD.LOG2','EFI/Microsoft/Boot/Fonts/CHS_BOOT.TTF','EFI/Microsoft/Boot/Fonts/WGL4_BOOT.TTF','FirPE/boot/11pex64.wim','FirPE/boot/boot.sdi')},'FirPE transfer scope differs; ElTorito or extra files forbidden')
    require(addition.get('officialPublishedChecksumsMatched') is True and addition.get('untrustedTransportMatchedOfficialBytes') is True and addition.get('sourcePackageSHA256')==source.get('sourcePackageSHA256') and addition.get('sourceISOSHA256')==source.get('sourceISOSHA256') and addition.get('sourceBootWimSHA256')==rowmap['firpe/boot/11pex64.wim']['SHA256'] and addition.get('sourceBootManagerSHA256')==rowmap['efi/firpe/bootx64.efi']['SHA256'],'FirPE extraction/source provenance differs')
    commands=addition.get('offlineBCDCommands');require(isinstance(commands,list) and commands and all(isinstance(c,dict) and c.get('exitCode')==0 for c in commands) and addition.get('offlineBCDOnly') is True and addition.get('activeSystemBCDChanged') is False,'FirPE BCD staging was not offline-only/successful')
    bcd_stage=(Q/'firpe-addition/stage/EFI/Microsoft/Boot/BCD').resolve();require(bcd_stage.is_relative_to((Q/'firpe-addition/stage').resolve()),'Unsafe FirPE BCD stage path')
    for item in commands:
        command=item.get('command');require(isinstance(command,list) and command and Path(command[0]).name.casefold()=='bcdedit.exe' and '/store' in command,'FirPE offline BCD command is not explicit')
        store=Path(command[command.index('/store')+1]).resolve();require(store==bcd_stage,'FirPE BCD command targets outside its staged USB BCD copy')
    for rel in FIRPE_EXCLUDED:
        require(rowmap[rel.casefold()]['bytes']==0 and rowmap[rel.casefold()]['SHA256']==hashlib.sha256(b'').hexdigest(),'Only zero-byte BCD.LOG1/BCD.LOG2 may be excluded')
    firpe_stage=Q/'firpe-addition/stage';h.guarded_path(firpe_stage,R);require(firpe_stage.is_dir(),'FirPE stage missing')
    actual=set()
    for p in firpe_stage.rglob('*'):
        h.guarded_path(p,firpe_stage);require(p.is_file() or p.is_dir(),'Non-regular FirPE stage object')
        if p.is_file():actual.add(p.relative_to(firpe_stage).as_posix().casefold())
    require(actual==set(rowmap),'FirPE stage must contain exactly twelve manifest files')
    deployed={};all_source={}
    for key,row in rowmap.items():
        rel=row['path'];data=h.read_input(ctx,firpe_stage/rel)
        require(len(data)==row['bytes'] and sha(data)==row['SHA256'],'FirPE staged file hash differs: '+rel)
        all_source[rel]=data
        if key not in {p.casefold() for p in FIRPE_EXCLUDED}:
            require(rel in FIRPE_DEPLOY_PATHS,'Unexpected FirPE destination');deployed[rel]=data
    require(set(deployed)==set(FIRPE_DEPLOY_PATHS),'FirPE deployment rows differ from approved ten-file scope')
    bcds=[deployed['EFI/FirPE/BCD'],deployed['EFI/Microsoft/Boot/BCD']]
    require(bcds[0]==bcds[1] and len(bcds[0])==28672,'FirPE BCD copies must be identical reviewed offline stores')
    wim=next(r for r in rows if r['path']=='FirPE/boot/11pex64.wim')
    require(source.get('knownImportantPaths',{}).get('BOOT/11PEX64.WIM',{}).get('SHA256')==wim['SHA256'],'FirPE WIM differs from extracted source WIM')
    official=FIRPE_OFFICIAL_HASHES
    test=tests.get('firpeBoot');require(isinstance(test,dict) and test.get('passed') is True and isinstance(test.get('evidence'),list) and test['evidence'],'FirPE QEMU boot test evidence missing/failed')
    ext=h.json_input(ctx,Q/'validation-summary.json').get('externalPayload')
    required_keys={'name','status','sourcePackageSHA256','sourceISOSHA256','sourceManifestSHA256','sourceOfficialHashes','transportRepositoryOfficial','transportContentMatchedOfficialHashes','deployedFiles','testEvidence','testEvidenceSHA256'}
    require(isinstance(ext,dict) and set(ext)==required_keys,'FirPE externalPayload schema differs')
    manifest_sha=ctx['inputSHA256'][str(Q/FIRPE_SOURCE)]
    expected_rows=sorted(({'path':p,'bytes':len(b),'SHA256':sha(b)} for p,b in deployed.items()),key=lambda r:r['path'])
    require(ext.get('name')=='FirPE 2.0.2' and ext.get('status')=='FIRPE_QEMU_BOOT_PASSED_NOT_PHYSICAL' and ext.get('sourcePackageSHA256')==source['sourcePackageSHA256'] and ext.get('sourceISOSHA256')==source['sourceISOSHA256'] and ext.get('sourceManifestSHA256')==manifest_sha and ext.get('sourceOfficialHashes')==official and ext.get('transportRepositoryOfficial') is False and ext.get('transportContentMatchedOfficialHashes') is True and ext.get('deployedFiles')==expected_rows,'FirPE externalPayload does not bind exact official source and ten deployed files')
    test_evidence=ext.get('testEvidence');h.safe_relative(test_evidence)
    require(test_evidence.startswith('firpe-addition/test-results/') and test_evidence.endswith('/report.json') and test_evidence in test['evidence'],'FirPE QEMU testEvidence reference differs')
    report_bytes=h.read_input(ctx,Q/test_evidence);report=json.loads(report_bytes.decode('utf-8-sig'))
    require(sha(report_bytes)==ext.get('testEvidenceSHA256') and report.get('status')=='FIRPE_QEMU_BOOT_PASSED_NOT_PHYSICAL' and report.get('case')=='firpe' and report.get('physicalUEFITest') is False and report.get('hostDrivesExposed') is False and report.get('networkExposed') is False and report.get('sourcePackageSHA256')==source['sourcePackageSHA256'] and report.get('sourceISOSHA256')==source['sourceISOSHA256'] and report.get('sourcePayloadManifestSHA256')==manifest_sha,'FirPE QEMU report source/safety/status binding differs')
    report_evidence=set(test['evidence']);require(test_evidence in report_evidence,'FirPE QEMU report is not release validation evidence')
    require(report.get('ringConfigSHA256')==sha(ctx['staged'][PATHS[3]]) and report.get('ringPickerSHA256')==sha(ctx['staged'][PATHS[0]]),'FirPE QEMU report is not bound to current Ring cfg/Picker')
    dispatch_rel=report.get('ringFirPEDispatchReport');dispatch_digest=report.get('ringFirPEDispatchReportSHA256')
    require(isinstance(dispatch_rel,str) and isinstance(dispatch_digest,str) and len(dispatch_digest)==64 and dispatch_rel in report_evidence,'Ring FirPE dispatcher run binding missing')
    h.safe_relative(dispatch_rel);dispatch_bytes=h.read_input(ctx,Q/dispatch_rel);dispatch=json.loads(dispatch_bytes.decode('utf-8-sig'))
    require(sha(dispatch_bytes)==dispatch_digest and dispatch.get('status')=='RING_UEFI_CASE_PASSED' and dispatch.get('case')=='firpe' and dispatch.get('pickerSHA256')==report['ringPickerSHA256'] and dispatch.get('productionConfigSHA256')==report['ringConfigSHA256'] and dispatch.get('observedDispatch')==['firpe'] and dispatch.get('physicalUEFITest') is False and dispatch.get('hostDrivesExposed') is False and dispatch.get('networkExposed') is False,'Ring FirPE dispatcher test report invalid')
    measured=tests.get('measuredFrameBudget',{});perf_hash=report.get('ringPerformanceCaseSHA256')
    require(isinstance(perf_hash,str) and len(perf_hash)==64 and isinstance(measured.get('evidence'),list),'Ring performance evidence binding missing')
    perf_found=False
    for rel in measured['evidence']:
        if rel.endswith('/report.json'):
            raw=h.read_input(ctx,Q/rel);item=json.loads(raw.decode('utf-8-sig'))
            if sha(raw)==perf_hash and item.get('case')=='performance' and item.get('status')=='RING_UEFI_CASE_PASSED' and item.get('pickerSHA256')==report['ringPickerSHA256'] and item.get('productionConfigSHA256')==report['ringConfigSHA256']:
                perf_found=True
    require(perf_found,'FirPE QEMU report references missing/different Ring performance run')
    deploy_fingerprint={r['path']:r['SHA256'] for r in expected_rows}
    report_rows=report.get('deployedFiles');require(report_rows==expected_rows,'FirPE QEMU report deployed file rows differ')
    canonical=json.dumps(expected_rows,ensure_ascii=True,separators=(',',':')).encode('utf-8')
    require(report.get('deployedPayloadSHA256')==sha(canonical),'FirPE QEMU report deployedPayloadSHA256 differs')
    screenshots=report.get('screenshotsSHA256');require(isinstance(screenshots,dict) and screenshots,'FirPE WinPE screenshots are missing')
    review=report.get('visualReview',{});desktop=report.get('desktopScreenshot')
    require(report.get('desktopVisible') is True and isinstance(desktop,str) and report.get('desktopVisibleAtSeconds',0)>=140 and review.get('passed') is True and isinstance(review.get('reviewedBy'),str) and review.get('reviewedBy') and 'WinPE desktop' in review.get('finding','') and screenshots.get(desktop)==report.get('desktopScreenshotSHA256'),'FirPE WinPE visual-review attestation missing or not bound to screenshot')
    for name,digest in screenshots.items():
        require(isinstance(name,str) and '/' not in name and '\\' not in name and name.lower().endswith('.png') and isinstance(digest,str) and len(digest)==64,'Invalid FirPE screenshot record')
        image=Q/test_evidence
        shot=image.parent/name;raw=h.read_input(ctx,shot);require(sha(raw)==digest,'FirPE screenshot hash differs: '+name)
        evidence_path=shot.relative_to(Q).as_posix();require(evidence_path in test['evidence'],'FirPE screenshot is not validation evidence: '+name)
    return {'source':source,'sourceManifestSHA256':manifest_sha,'additionManifestSHA256':ctx['inputSHA256'][str(Q/FIRPE_ADD)],'downloadStatusSHA256':ctx['inputSHA256'][str(Q/FIRPE_DOWNLOAD)],'transferRows':rows,'deployedRows':expected_rows,'payload':deployed,'sourceFiles':all_source,'externalPayload':ext,'testReport':report,'sourceOfficialHashes':official,'testEvidence':test_evidence}


def _usb_target_path(h,rel):
    h.safe_relative(rel);current=USB
    for part in rel.split('/'):
        h.guarded_path(current,USB)
        if h.exists(current):
            require(current.is_dir(),'USB payload parent is not a directory: '+str(current))
            matches=[p for p in current.iterdir() if p.name.casefold()==part.casefold()]
            require(len(matches)<=1,'Ambiguous case-folded USB path component: '+part)
            current=matches[0] if matches else current/part
        else:current=current/part
    h.guarded_path(current,USB);return current


def _tree_snapshot(h,root,exclude=()):
    h.guarded_path(root,USB)
    if not h.exists(root):return {'exists':False,'directories':[],'files':{}}
    require(root.is_dir(),'Protected tree root is not a directory: '+str(root))
    dirs=[];files={};ex={p.casefold() for p in exclude}
    for p in sorted(root.rglob('*'),key=lambda x:x.relative_to(root).as_posix().casefold()):
        h.guarded_path(p,USB);rel=p.relative_to(root).as_posix();key=rel.casefold()
        if key in ex:continue
        require(p.is_file() or p.is_dir(),'Non-regular protected-tree entry: '+str(p))
        if p.is_dir():dirs.append(key)
        else:
            data=h.read_regular(p,USB);files[key]={'bytes':len(data),'SHA256':sha(data)}
    return {'exists':True,'directories':sorted(dirs),'files':files}


def _external_targets(h,payload):
    targets={rel:rel for rel in payload['payload']}
    require(len(targets)==10 and set(targets)==set(FIRPE_DEPLOY_PATHS),'FirPE external target contract changed')
    roots={'EFI/BOOT':(),'boot':('grub/grub.cfg',),'EFI/Microsoft':(), 'EFI/FirPE':(), 'FirPE':()}
    snapshots={root:_tree_snapshot(h,USB/root,exclude=ex) for root,ex in roots.items()}
    for rel in targets:
        h.safe_relative(rel)
        key=rel.casefold()
        require(not key.startswith('efi/boot/') and key!='efi/boot' and not key.startswith('boot/grub/'),'FirPE cannot target root EFI/BOOT or existing GRUB tree')
        path=_usb_target_path(h,rel);require(not h.exists(path),'FirPE target exists; refuse to overwrite: '+str(path))
    require(snapshots['EFI/BOOT']['exists'] and snapshots['boot']['exists'],'Existing EFI/BOOT and boot trees must be present and protected')
    require('drivers' not in snapshots['boot']['directories'] and not snapshots['EFI/Microsoft']['exists'] and not snapshots['EFI/FirPE']['exists'] and not snapshots['FirPE']['exists'],'FirPE destination directories already exist; inspect instead of merging')
    for rel in FIRPE_DEPLOY_PATHS:
        require(not h.exists(_usb_target_path(h,rel)),'FirPE destination file already exists: '+rel)
    return snapshots


def _verify_external_targets(h,before,payload):
    rows=payload['deployedRows'];roots={'EFI/BOOT':(),'boot':('grub/grub.cfg',),'EFI/Microsoft':(), 'EFI/FirPE':(), 'FirPE':()}
    for name,excluded in roots.items():
        root=USB/name;prior=before[name];current=_tree_snapshot(h,root,exclude=excluded)
        if name in ('EFI/BOOT','boot/grub'):
            require(current==prior,'Protected root loader/GRUB bytes changed: '+name);continue
        expected_dirs=set(prior['directories']);expected_files=dict(prior['files']);prefix=name.casefold()+'/'
        for row in rows:
            rel=row['path'];key=rel.casefold()
            if not key.startswith(prefix):continue
            sub=rel[len(name)+1:];skey=sub.casefold()
            require(skey not in expected_files,'External target collided with preserved file: '+rel)
            expected_files[skey]={'bytes':row['bytes'],'SHA256':row['SHA256']}
            parent=Path(sub).parent
            while str(parent)!='.':
                expected_dirs.add(parent.as_posix().casefold());parent=parent.parent
        expected={'exists':prior['exists'] or bool(expected_dirs) or bool(expected_files),
                  'directories':sorted(expected_dirs),'files':expected_files}
        require(current==expected,'External FirPE target tree differs: '+name)


def inputs(h):
    ctx={'inputSHA256':{}}
    h.load_baselines(ctx)
    source=Path(__file__).resolve();h.read_input(ctx,source)
    release=h.json_input(ctx,Q/'release-manifest.json');rows=h.checked_rows(release.get('files'),PATHS,4)
    require(release.get('priorMenuSHA256',PRIOR_CFG)==PRIOR_CFG and release.get('priorManifestSHA256',PRIOR_MD5)==PRIOR_MD5,'Ring predecessor manifest differs')
    valid=h.json_input(ctx,Q/'validation-summary.json')
    require(valid.get('status')=='RING_RELEASE_VALIDATION_PASSED' and valid.get('releaseFiles')==rows and valid.get('physicalUEFITest') is False and valid.get('physicalFirPEBootVerified') is False,'Ring exact-release validation missing')
    tests=valid.get('tests')
    require(isinstance(tests,dict) and set(tests)==set(REQUIRED_TESTS),'Required exact 15-case validation contract differs')
    mac_evidence=set(tests['macOSDirectStatic'].get('evidence',[])) if isinstance(tests.get('macOSDirectStatic'),dict) else set()
    require(set(MAC_EVIDENCE).issubset(mac_evidence),'macOS static evidence must bind manifest/readback/config diff/ocvalidate')
    evidence={}
    for name,test in tests.items():
        require(isinstance(name,str) and isinstance(test,dict) and test.get('passed') is True and isinstance(test.get('evidence'),list) and test['evidence'],'Failed/empty evidence '+name)
        require(len(test['evidence'])==len(set(test['evidence'])),'Duplicate evidence '+name)
        for rel in test['evidence']:
            h.safe_relative(rel);b=h.read_input(ctx,Q/rel);require(bool(b),'Empty evidence');evidence[rel]=sha(b)
    h.guarded_path(Q/'stage',R);require((Q/'stage').is_dir(),'Ring stage directory missing');actual=set()
    for p in (Q/'stage').rglob('*'):
        h.guarded_path(p,Q/'stage');require(p.is_file() or p.is_dir(),'Non-regular stage entry')
        if p.is_file():actual.add(p.relative_to(Q/'stage').as_posix())
    require(actual==set(PATHS),'Stage must contain exact4 picker/config files')
    staged={}
    for row in rows:
        b=h.read_input(ctx,Q/'stage'/row['path']);require(len(b)==row['bytes'] and sha(b)==row['SHA256'],'Release file mismatch');staged[row['path']]=b
    expected=b'# GRUB Environment Block\ntriboot_choice=none\n';expected+=b'#'*(1024-len(expected))
    require(staged[PATHS[2]]==expected and sha(staged[PATHS[3]])!=PRIOR_CFG,'New release choice/menu differs')
    mac_manifest=h.json_input(ctx,Q/'macos-direct/manifest.json');macrows=_strict_mac_rows(h,mac_manifest.get('files'))
    require(mac_manifest.get('workspacePayloadRoot')=='EFI/OC-MacDirect' and mac_manifest.get('intendedUSBPath')=='EFI/OC-MacDirect','macOS payload scope differs')
    require(mac_manifest.get('ocvalidatepassed') is True and mac_manifest.get('ocvalidate',{}).get('candidate',{}).get('passed') is True,'Matching OpenCore validation missing')
    inv=_mac_inventory(h);declared={r['path'].casefold():r for r in macrows};actual_files={r['path'].casefold():r for r in inv['files']}
    require(set(declared)==set(actual_files) and all(declared[k]['bytes']==actual_files[k]['bytes'] and declared[k]['SHA256']==actual_files[k]['SHA256'] for k in declared),'Full macOS package inventory differs')
    require(mac_manifest.get('fileCount')==inv['fileCount'] and mac_manifest.get('totalBytes')==inv['totalBytes'] and mac_manifest.get('directories')==inv['directories'] and mac_manifest.get('payloadRootSHA256')==inv['rootSHA256'],'macOS manifest inventory summary differs')
    mac={}
    for row in macrows:
        rel=row['path'];b=h.read_input(ctx,Q/'macos-direct'/rel);require(len(b)==row['bytes'] and sha(b)==row['SHA256'],'macOS payload changed after inventory: '+rel);mac[rel]=b
    require('EFI/OC-MacDirect/config.plist' in mac and 'EFI/OC-MacDirect/OpenCore.efi' in mac,'Incomplete macOS package')
    config=plistlib.loads(mac['EFI/OC-MacDirect/config.plist'])
    require(config['Misc']['Boot']['ShowPicker'] is False and config['Misc']['Boot']['HideAuxiliary'] is True and config['Misc']['Boot']['Timeout']==0 and config['Misc']['Boot']['LauncherOption']=='Disabled' and config['Misc']['Security']['AllowSetDefault'] is False and config['Misc']['Security']['ScanPolicy']==524547 and not config['Misc']['Entries'] and not config['Misc']['BlessOverride'] and all(t['Enabled'] is False for t in config['Misc']['Tools']),'macOS-only scan/hidden menu gate differs')
    require(mac_manifest.get('OpenCoreSHA256')==sha(mac['EFI/OC-MacDirect/OpenCore.efi']) and mac_manifest.get('configSHA256')==sha(mac['EFI/OC-MacDirect/config.plist']),'macOS config/OC binding differs')
    final=h.json_input(ctx,Q/'macos-direct/final-readback.json');diff=h.json_input(ctx,Q/'macos-direct/config-whitelist-diff.json')
    source_protection=mac_manifest.get('sourceProtectedBeforeAfter',{});copy_report=mac_manifest.get('copyReadback',{});unchanged=mac_manifest.get('unchanged',{})
    require(source_protection.get('passed') is True and source_protection.get('before')==source_protection.get('after') and source_protection.get('protectedConfigBeforeAfter')==h.INTERNAL_PROTECTED['H:\\EFI\\OC\\config.plist'] and source_protection.get('protectedOpenCoreBeforeAfter')==h.INTERNAL_PROTECTED['H:\\EFI\\OC\\OpenCore.efi'] and source_protection.get('fileCount')==146 and copy_report.get('passed') is True and copy_report.get('onlyDifferentPayloadFileAfterEdits')=='config.plist' and unchanged.get('allOriginalFilesCopied') is True,'macOS protected-source/copy evidence differs')
    protected_sections=['ACPI','Booter','DeviceProperties','Kernel','NVRAM','PlatformInfo','UEFI']
    require(final.get('passed') is True and final.get('manifestSHA256')==ctx['inputSHA256'][str(Q/'macos-direct/manifest.json')] and final.get('manifestFileCount')==len(mac) and final.get('failures')==[] and final.get('runtimeMacBootVerified') is False and diff.get('passed') is True and diff.get('candidateSHA256')==sha(mac['EFI/OC-MacDirect/config.plist']) and diff.get('exactSemanticChangeCount')==7 and diff.get('protectedSectionsIdentical')==protected_sections and diff.get('identityValuesIncludedInReport') is False,'macOS static reports differ')
    scan=mac_manifest.get('scanverification',{});require(scan.get('ScanPolicy')==524547 and scan.get('predefinedDiskBootOptionsFiltered') is True and scan.get('hiddenPickerLazyScanFiltered') is True and scan.get('physicalUSBScanVerified') is False,'macOS APFS+NVMe-only static scope differs')
    oc=mac_manifest['ocvalidate']['candidate'];require(oc.get('returnCode')==0 and oc.get('version')=='1.0.9' and oc.get('outputFile')=='ocvalidate-candidate.txt' and oc.get('outputSHA256')==sha(h.read_input(ctx,Q/'macos-direct/ocvalidate-candidate.txt')),'ocvalidate report digest differs')
    require(sum(len(b) for b in mac.values())<=256*1024*1024,'macOS package cap')
    prev=h.json_input(ctx,B/'usb-liquid-deployment-20261207.json');pm=h.json_input(ctx,L/'release-manifest.json');liquid_rows=h.checked_rows(pm.get('files'),h.RELEASE_PATHS,4)
    require(prev.get('status')=='LIQUID_WRITTEN_READBACK_PASSED_NOT_BOOT_VERIFIED' and prev.get('doNotReplay') is True and prev.get('USBWriteOutcome')=='ALL_AUTHORIZED_WRITES_READBACK_PASSED' and prev.get('USBWritePossiblyPartial') is False and prev.get('activeOperation') is None and prev.get('all4ReleaseFilesReadbackMatched') is True and prev.get('releaseFiles')==liquid_rows and prev.get('newMenuSHA256')==PRIOR_CFG and prev.get('newManifestSHA256')==PRIOR_MD5 and prev.get('releaseManifestSHA256')==ctx['inputSHA256'][str(L/'release-manifest.json')] and prev.get('USBVolume')==h.EXPECTED_VOLUME and prev.get('protectedBefore')==prev.get('protectedAfter') and Path(prev.get('backupDirectory'))==B/'usb-liquid-backup-20261207' and Path(prev.get('USBBackupDirectory'))==USB/'triboot-backup-liquid-20261207','Liquid predecessor receipt differs')
    ctx['staged']=staged
    firpe=_firpe_payload(h,ctx,tests)
    ctx.update(release=release,validation=valid,staged=staged,mac=mac,macManifest=mac_manifest,macRows=macrows,runtimeEvidenceSHA256=evidence,liquidReceipt=prev,liquidRows=liquid_rows,macInventory=inv,firpe=firpe)
    return ctx

def snapshot(h,ctx):
    before_identity=h.identity();protected=h.protected_snapshot(ctx)
    old={};liquid_dir=USB/'EFI/TribootLiquid';h.guarded_path(liquid_dir,USB);require(liquid_dir.is_dir(),'Existing Liquid directory missing')
    directory={};liquid_dirs=[]
    for p in sorted(liquid_dir.rglob('*'),key=lambda x:x.relative_to(USB).as_posix().casefold()):
        h.guarded_path(p,USB);require(p.is_file() or p.is_dir(),'Non-regular Liquid entry')
        if p.is_dir():liquid_dirs.append(p.relative_to(USB).as_posix().casefold())
        else:
            b=h.read_regular(p,USB);directory[p.relative_to(USB).as_posix()]={'bytes':len(b),'SHA256':sha(b)}
    liquid_map={r['path']:r for r in ctx['liquidRows']}
    for rel in ('EFI/TribootLiquid/Picker.efi','EFI/TribootLiquid/assets.bin'):
        row=liquid_map[rel];require(directory.get(rel)=={'bytes':row['bytes'],'SHA256':row['SHA256']},'Preserved Liquid release changed')
    envpath=USB/'EFI/TribootLiquid/choice.env';b=h.read_regular(envpath,USB);h.valid_choice_env(b);require(directory.get('EFI/TribootLiquid/choice.env')=={'bytes':len(b),'SHA256':sha(b)},'Liquid runtime choice changed while snapshotting')
    old['liquidDirectory']={'directories':liquid_dirs,'files':directory}
    local=Path(ctx['liquidReceipt']['backupDirectory']);remote=Path(ctx['liquidReceipt']['USBBackupDirectory'])
    require(local==B/'usb-liquid-backup-20261207' and remote==USB/'triboot-backup-liquid-20261207','Liquid fifth backup paths differ')
    pairs=(('grub.cfg.before-liquid',ctx['liquidReceipt']['priorMenuSHA256']),('md5sum.txt.before-liquid',ctx['liquidReceipt']['priorManifestSHA256']),('TribootMotion.choice.env.before-liquid',ctx['liquidReceipt']['oldMotionChoiceSnapshot']['SHA256']))
    for name,digest in pairs:
        x=h.read_regular(local/name,R);y=h.read_regular(remote/name,USB);require(x==y and sha(x)==digest,'Fifth backup generation differs')
    after_identity=h.identity();require(before_identity==after_identity==protected.get('USBDeviceIdentity'),'USB identity changed during protected snapshot')
    return {'protected':protected,'preservedLiquid':old,'liquidBackupFiles':{name:digest for name,digest in pairs},'liquidChoiceSHA256':sha(b)}

def preflight(h):
    h.guarded_path(B,R);require(B.is_dir(),'Ring output directory missing')
    for p in (RECEIPT,BACKUP):
        h.guarded_path(p,R);require(not h.exists(p),'Existing local attempt; inspect do not replay: '+str(p))
    ctx=inputs(h)  # Source/package/receipt regular-file gates finish before any target-drive query.
    identity=h.identity()
    for p in (UB,USB/'EFI/TribootRing',USB/'EFI/OC-MacDirect',NOTE):
        h.guarded_path(p,USB);require(not h.exists(p),'Existing USB target; inspect do not replay: '+str(p))
    ctx['externalProtectedBefore']=_external_targets(h,ctx['firpe']);require(h.identity()==identity,'USB identity changed during external target checks')
    cfg=h.read_regular(USB/'boot/grub/grub.cfg',USB);md5=h.read_regular(USB/'md5sum.txt',USB);choice=h.read_regular(USB/'EFI/TribootLiquid/choice.env',USB)
    require(sha(cfg)==PRIOR_CFG and sha(md5)==PRIOR_MD5,'Unexpected active Liquid cfg/md5')
    h.valid_choice_env(choice);h.check_original_manifest(ctx,md5,cfg);newmd5=h.rewrite_cfg_md5(md5,ctx['staged'][PATHS[3]]);h.check_original_manifest(ctx,newmd5,ctx['staged'][PATHS[3]])
    protected=snapshot(h,ctx);h.unchanged_inputs(ctx)
    require(protected['liquidChoiceSHA256']==sha(choice),'Liquid runtime choice changed after initial capture')
    ctx.update(oldCFG=cfg,oldMD5=md5,oldChoice=choice,newMD5=newmd5,protectedBefore=protected)
    return ctx

class Journal:
    def __init__(self,h,record):self.h=h;self.record=record;self.last=None;self.owned=False;self.active=None
    def reserve(self):
        data=encoded(self.record);parent=self.h.same_parent_token(RECEIPT,R)
        with RECEIPT.open('xb') as f:
            self.owned=True;EXECUTION['receiptCreatedByThisRun']=True;require(f.write(data)==len(data),'Short receipt');f.flush();os.fsync(f.fileno())
        require(self.h.same_parent_token(RECEIPT,R)==parent and self.h.read_regular(RECEIPT,R)==data,'Receipt readback/parent differs');self.last=data
    def save(self):
        require(self.owned and self.last is not None,'Receipt not owned');data=encoded(self.record);self.h.atomic_replace(RECEIPT,self.last,data,R);self.last=data
    def run(self,name,path,action,on_usb=False,**details):
        operation={'index':len(self.record['operations'])+1,'phase':name,'path':str(path),'onUSB':on_usb,'startedAt':now(),'state':'STARTED',**details}
        self.record['operations'].append(operation);self.active=operation;self.record.update(phase=name,activeOperation=operation['index'])
        if on_usb:
            EXECUTION['USBWriteAttempted']=True;EXECUTION['USBWriteOutcome']='MAY_HAVE_PARTIALLY_OCCURRED'
            self.record.update(USBWriteAttempted=True,USBWritePossiblyPartial=True,USBWriteOutcome='MAY_HAVE_PARTIALLY_OCCURRED');operation['writeOutcome']='MAY_HAVE_PARTIALLY_OCCURRED'
        self.save();action();operation.update(state='READBACK_PASSED',finishedAt=now());
        if on_usb:
            operation['writeOutcome']='OBSERVED_WRITE_AND_READBACK_PASSED';EXECUTION['USBWriteOutcome']='OBSERVED_WRITE_AND_READBACK_PASSED'
        self.record.update(activeOperation=None,lastSuccessfulStage=name);self.save();self.active=None
    def fail(self,error):
        self.record.update(status='RING_APPLY_FAILED_OR_INTERRUPTED',failedAt=now(),error={'type':type(error).__name__,'message':str(error)},automaticReplay=False,automaticRestore=False,USBWriteOutcome=EXECUTION['USBWriteOutcome'],USBWritePossiblyPartial=bool(self.record.get('USBWriteAttempted')))
        if self.active is not None and self.active.get('state')!='READBACK_PASSED':self.active.update(state='FAILED_OR_INTERRUPTED_INSPECT_OBSERVED_BYTES',errorAt=now())
        try:
            self.h.identity();observed={}
            paths=[USB/'boot/grub/grub.cfg',USB/'md5sum.txt',NOTE,USB/'EFI/TribootLiquid/choice.env',*(USB/rel for rel in PATHS[:3]),*(USB/rel for rel in FIRPE_DEPLOY_PATHS),UB/'grub.cfg.before-ring',UB/'md5sum.txt.before-ring',UB/'TribootLiquid.choice.env.before-ring']
            paths.extend(Path(op['temporaryPath']) for op in self.record['operations'] if op.get('temporaryPath'))
            unique={str(p):p for p in paths}
            for p in unique.values():
                self.h.guarded_path(p,USB)
                observed[str(p)]={'bytes':p.stat().st_size,'SHA256':sha(self.h.read_regular(p,USB))} if p.is_file() else {'exists':self.h.exists(p)}
            self.record['failureReadOnlyObservation']={'observedAt':now(),'files':observed}
        except BaseException as observe:self.record['failureReadOnlyObservation']={'errorType':type(observe).__name__,'message':str(observe)}
        try:self.save()
        except BaseException as persistence:
            self.record['receiptPersistenceError']=repr(persistence);fallback=B/('usb-ring-failure-'+uuid.uuid4().hex+'.json');self.record['separateFailureRecord']=str(fallback);self.h.write_new(fallback,encoded(self.record),R)

def _usb_inventory(h,root,expected,expected_dirs=()):
    h.guarded_path(root,USB);require(root.is_dir(),'Expected deployed package directory missing')
    actual={};dirs=[]
    for p in sorted(root.rglob('*'),key=lambda x:x.relative_to(USB).as_posix().casefold()):
        h.guarded_path(p,USB);require(p.is_file() or p.is_dir(),'Unexpected deployed package entry')
        if p.is_dir():dirs.append(p.relative_to(USB).as_posix())
        else:
            rel=p.relative_to(USB).as_posix();b=h.read_regular(p,USB);actual[rel.casefold()]={'path':rel,'bytes':len(b),'SHA256':sha(b)}
    want={rel.casefold():{'path':rel,'bytes':len(data),'SHA256':sha(data)} for rel,data in expected.items()}
    require(actual==want and {x.casefold() for x in dirs}=={x.casefold() for x in expected_dirs},'Deployed package file/directory inventory differs')
    return actual


def verify(h,ctx):
    h.identity()
    for rel,data in {**ctx['staged'],**ctx['mac']}.items():require(h.read_regular(USB/rel,USB)==data,'New release readback differs: '+rel)
    _usb_inventory(h,USB/'EFI/TribootRing',{k:v for k,v in ctx['staged'].items() if k.startswith('EFI/TribootRing/')})
    _usb_inventory(h,USB/'EFI/OC-MacDirect',ctx['mac'],ctx['macInventory']['directories'])
    require(h.read_regular(USB/'md5sum.txt',USB)==ctx['newMD5'],'md5 differs');h.check_original_manifest(ctx,ctx['newMD5'],ctx['staged'][PATHS[3]])
    for local,anchor in ((BACKUP,R),(UB,USB)):
        for name,data in (('grub.cfg.before-ring',ctx['oldCFG']),('md5sum.txt.before-ring',ctx['oldMD5']),('TribootLiquid.choice.env.before-ring',ctx['oldChoice'])):require(h.read_regular(local/name,anchor)==data,'Double backup differs')
    require(h.read_regular(NOTE,USB)==NOTE_DATA,'Usage note differs')
    protected=snapshot(h,ctx);require(protected==ctx['protectedBefore'],'Protected files changed');_verify_external_targets(h,ctx['externalProtectedBefore'],ctx['firpe']);h.unchanged_inputs(ctx);return protected

def flags():return {'physicalUEFITest':False,'physicalRingUIVerified':False,'physicalHardwareFPSMeasured':False,'physicalZeroDroppedFramesVerified':False,'actualOSBootTested':False,'macOSDirectPhysicallyVerified':False,'physicalFirPEBootVerified':False,'internalEFIModified':False,'NVRAMModified':False,'BCDModified':False,'partitionModified':False,'restartRequested':False,'wholeAcceptancePassed':False}
def apply(h):
    EXECUTION.update(receiptCreatedByThisRun=False,USBWriteAttempted=False,USBWriteOutcome='NOT_ATTEMPTED')
    ctx=preflight(h)
    identity=h.identity();require(identity==ctx['protectedBefore']['protected']['USBDeviceIdentity'],'USB identity changed after preflight')
    rec={'status':'PREPARED_NO_USB_WRITE','startedAt':now(),'doNotReplay':True,'automaticReplay':False,'automaticRestore':False,'userAuthorization':'Explicitly requested fixed Ring UI, FirPE 2.0.2 USB entry and USB OC-MacDirect copy on the same SanDisk; no hard disk migration, internal EFI/NVRAM/BCD change, or restart.' ,'sourcePackage':str(Q),'sourceStage':str(Q/'stage'),'releaseManifest':str(Q/'release-manifest.json'),'validationSummary':str(Q/'validation-summary.json'),'releaseManifestSHA256':ctx['inputSHA256'][str(Q/'release-manifest.json')],'validationSummarySHA256':ctx['inputSHA256'][str(Q/'validation-summary.json')],'releaseFiles':ctx['release']['files'],'externalPayload':ctx['firpe']['externalPayload'],'externalSourceManifestSHA256':ctx['firpe']['sourceManifestSHA256'],'externalAdditionManifestSHA256':ctx['firpe']['additionManifestSHA256'],'externalPayloadFiles':ctx['firpe']['deployedRows'],'externalPayloadSHA256':_canonical_rows_sha(ctx['firpe']['deployedRows']),'externalProtectedBefore':ctx['externalProtectedBefore'],'externalPayloadFilesMatched':False,'firpeSourcePackageSHA256':ctx['firpe']['source']['sourcePackageSHA256'],'firpeSourceISOSHA256':ctx['firpe']['source']['sourceISOSHA256'],'macOSDirectFiles':ctx['macRows'],'macOSDirectManifestSHA256':ctx['inputSHA256'][str(Q/'macos-direct/manifest.json')],'runtimeEvidenceSHA256':ctx['runtimeEvidenceSHA256'],'validatedInputSHA256':ctx['inputSHA256'],'helperSHA256':HELPER_SHA,'USBDeviceIdentity':identity,'priorMenuSHA256':PRIOR_CFG,'priorManifestSHA256':PRIOR_MD5,'newMenuSHA256':sha(ctx['staged'][PATHS[3]]),'newManifestSHA256':sha(ctx['newMD5']),'backupDirectory':str(BACKUP),'USBBackupDirectory':str(UB),'backupFiles':['grub.cfg.before-ring','md5sum.txt.before-ring','TribootLiquid.choice.env.before-ring'],'oldLiquidChoiceSHA256':sha(ctx['oldChoice']),'protectedBefore':ctx['protectedBefore'],'writesAllowed':[*(str(USB/p) for p in PATHS),*(str(USB/p) for p in ctx['mac']),*(str(USB/r['path']) for r in ctx['firpe']['deployedRows']),str(USB/'md5sum.txt'),str(UB),'Ring/FirPE usage note'],'operations':[],'activeOperation':None,'USBWriteAttempted':False,'USBWritePossiblyPartial':False,'USBWriteOutcome':'NOT_ATTEMPTED','allReleaseFilesMatched':False,**flags()}
    journal=Journal(h,rec)
    try:
        journal.reserve();journal.run('CREATE_LOCAL_BACKUP',BACKUP,lambda:h.mkdir_new(BACKUP,R))
        pairs=(('grub.cfg.before-ring',ctx['oldCFG']),('md5sum.txt.before-ring',ctx['oldMD5']),('TribootLiquid.choice.env.before-ring',ctx['oldChoice']))
        for name,data in pairs:journal.run('BACKUP_LOCAL',BACKUP/name,lambda p=BACKUP/name,b=data:h.write_new(p,b,R))
        h.identity();h.unchanged_inputs(ctx);require(snapshot(h,ctx)==ctx['protectedBefore'],'Protected changed before USB write');require(_external_targets(h,ctx['firpe'])==ctx['externalProtectedBefore'],'FirPE targets/protected directories changed before first USB write');require(h.read_regular(USB/'boot/grub/grub.cfg',USB)==ctx['oldCFG'] and h.read_regular(USB/'md5sum.txt',USB)==ctx['oldMD5'],'Concurrent cfg/md5')
        journal.run('CREATE_USB_BACKUP',UB,lambda:h.mkdir_new(UB,USB,True),True)
        for name,data in pairs:journal.run('BACKUP_USB',UB/name,lambda p=UB/name,b=data:h.write_new(p,b,USB,True),True)
        for name,data in pairs:require(h.read_regular(BACKUP/name,R)==data and h.read_regular(UB/name,USB)==data,'Backups not read back')
        for folder in (USB/'EFI/TribootRing',USB/'EFI/OC-MacDirect'):journal.run('CREATE_NEW_EFI_DIRECTORY',folder,lambda p=folder:h.mkdir_new(p,USB,True),True)
        for rel in sorted(ctx['macInventory']['directories'],key=lambda x:(x.count('/'),x.casefold())):
            h.safe_relative(rel);folder=USB/rel
            journal.run('CREATE_MAC_PACKAGE_DIRECTORY',folder,lambda p=folder:h.mkdir_new(p,USB,True),True)
        ext_dirs=set()
        for rel in ctx['firpe']['payload']:
            parent=Path(rel).parent
            while str(parent)!='.':ext_dirs.add(parent.as_posix());parent=parent.parent
        for rel in sorted(ext_dirs,key=lambda x:(x.count('/'),x.casefold())):
            h.safe_relative(rel);folder=_usb_target_path(h,rel)
            if h.exists(folder):
                h.guarded_path(folder,USB);require(folder.is_dir(),'FirPE parent is not directory: '+rel)
            else:journal.run('CREATE_FIRPE_DIRECTORY',folder,lambda p=folder:h.mkdir_new(p,USB,True),True)
        added={**{k:v for k,v in ctx['staged'].items() if k!=PATHS[3]},**ctx['mac'],**ctx['firpe']['payload']}
        for rel,data in sorted(added.items()):
            path=_usb_target_path(h,rel)
            for parent in reversed(tuple(p for p in path.parents if p!=USB and p.is_relative_to(USB))):
                if not h.exists(parent):journal.run('CREATE_PACKAGE_DIRECTORY',parent,lambda p=parent:h.mkdir_new(p,USB,True),True)
                else:h.guarded_path(parent,USB);require(parent.is_dir(),'Non-directory parent')
            journal.run('COPY_NEW_RELEASE_FILE',path,lambda p=path,b=data:h.write_new(p,b,USB,True),True)
        for rel,data in added.items():require(h.read_regular(_usb_target_path(h,rel),USB)==data,'Pre-menu package readback')
        _verify_external_targets(h,ctx['externalProtectedBefore'],ctx['firpe'])
        for name,data in pairs:require(h.read_regular(BACKUP/name,R)==data and h.read_regular(UB/name,USB)==data,'Backup changed before menu switch')
        require(h.read_regular(USB/'md5sum.txt',USB)==ctx['oldMD5'],'Manifest changed before menu switch')
        h.unchanged_inputs(ctx);require(snapshot(h,ctx)==ctx['protectedBefore'],'Protected changed before switch')
        cfg_tmp=(USB/PATHS[3]).with_name('grub.cfg.ring-'+uuid.uuid4().hex+'.tmp')
        journal.run('ATOMIC_MENU_SWITCH',USB/PATHS[3],lambda:h.atomic_replace(USB/PATHS[3],ctx['oldCFG'],ctx['staged'][PATHS[3]],USB,True,cfg_tmp),True,temporaryPath=str(cfg_tmp))
        require(h.read_regular(USB/PATHS[3],USB)==ctx['staged'][PATHS[3]],'Ring menu changed before checksum update')
        md5_tmp=(USB/'md5sum.txt').with_name('md5sum.txt.ring-'+uuid.uuid4().hex+'.tmp')
        journal.run('ATOMIC_SINGLE_MD5_ROW',USB/'md5sum.txt',lambda:h.atomic_replace(USB/'md5sum.txt',ctx['oldMD5'],ctx['newMD5'],USB,True,md5_tmp),True,temporaryPath=str(md5_tmp))
        journal.run('WRITE_USAGE_NOTE',NOTE,lambda:h.write_new(NOTE,NOTE_DATA,USB,True),True)
        observed=verify(h,ctx);rec.update(status=SUCCESS,finishedAt=now(),USBWritePossiblyPartial=False,USBWriteOutcome='ALL_AUTHORIZED_WRITES_READBACK_PASSED',allReleaseFilesMatched=True,externalPayloadFilesMatched=True,protectedAfter=observed);journal.save()
    except BaseException as error:
        if journal.owned:
            journal.fail(error)
        raise
    print(json.dumps({'status':SUCCESS,'receipt':str(RECEIPT),'pickerFiles':4,'macOSFiles':len(ctx['mac']),'allReleaseFilesMatched':True,**flags()},ensure_ascii=False,indent=2))

def postflush(h):
    recbytes=h.read_regular(RECEIPT,R);rec=json.loads(recbytes.decode('utf-8'))
    require(rec.get('status')==SUCCESS and rec.get('doNotReplay') is True and rec.get('USBWriteOutcome')=='ALL_AUTHORIZED_WRITES_READBACK_PASSED' and rec.get('USBWritePossiblyPartial') is False and rec.get('activeOperation') is None and rec.get('allReleaseFilesMatched') is True and rec.get('externalPayloadFilesMatched') is True,'Incomplete receipt; no replay')
    receipt_sha=sha(recbytes)
    ctx=inputs(h);require(ctx['inputSHA256']==rec.get('validatedInputSHA256') and rec.get('helperSHA256')==HELPER_SHA and rec.get('releaseFiles')==ctx['release']['files'] and rec.get('macOSDirectFiles')==ctx['macRows'] and rec.get('macOSDirectManifestSHA256')==ctx['inputSHA256'][str(Q/'macos-direct/manifest.json')] and rec.get('externalPayload')==ctx['firpe']['externalPayload'] and rec.get('externalSourceManifestSHA256')==ctx['firpe']['sourceManifestSHA256'] and rec.get('externalAdditionManifestSHA256')==ctx['firpe']['additionManifestSHA256'] and rec.get('externalPayloadFiles')==ctx['firpe']['deployedRows'] and rec.get('externalPayloadSHA256')==_canonical_rows_sha(ctx['firpe']['deployedRows']),'Validated release/external payload changed')
    ctx['externalProtectedBefore']=rec.get('externalProtectedBefore');require(isinstance(ctx['externalProtectedBefore'],dict),'External target protection snapshot missing')
    ctx.update(oldCFG=h.read_regular(BACKUP/'grub.cfg.before-ring',R),oldMD5=h.read_regular(BACKUP/'md5sum.txt.before-ring',R),oldChoice=h.read_regular(BACKUP/'TribootLiquid.choice.env.before-ring',R),protectedBefore=rec['protectedBefore'])
    h.valid_choice_env(ctx['oldChoice']);require(Path(rec.get('backupDirectory'))==BACKUP and Path(rec.get('USBBackupDirectory'))==UB and sha(ctx['oldCFG'])==PRIOR_CFG and sha(ctx['oldMD5'])==PRIOR_MD5 and sha(ctx['oldChoice'])==rec['oldLiquidChoiceSHA256'],'Backup predecessor changed')
    current_identity=h.identity();require(current_identity==rec.get('USBDeviceIdentity'),'USB identity differs from deployment receipt');ctx['newMD5']=h.rewrite_cfg_md5(ctx['oldMD5'],ctx['staged'][PATHS[3]])
    require(rec.get('priorMenuSHA256')==PRIOR_CFG and rec.get('priorManifestSHA256')==PRIOR_MD5 and rec.get('newMenuSHA256')==sha(ctx['staged'][PATHS[3]]) and rec.get('newManifestSHA256')==sha(ctx['newMD5']),'Receipt menu/manifest digests differ')
    for name,value in flags().items():require(rec.get(name) is value,'Receipt scope flag differs: '+name)
    observed=verify(h,ctx);require(observed==rec.get('protectedAfter') and h.read_regular(RECEIPT,R)==recbytes,'Receipt/protected state changed')
    return {'status':'RING_POSTFLUSH_READBACK_PASSED_NOT_BOOT_VERIFIED','observedAt':now(),'readOnly':True,'USBWrittenByThisRun':False,'flushExecutedByThisScript':False,'receipt':str(RECEIPT),'receiptSHA256':receipt_sha,'releaseFiles':ctx['release']['files'],'releaseFilesVerified':4,'macOSDirectFiles':ctx['macRows'],'macOSDirectFilesVerified':len(ctx['mac']),'validatedInputSHA256':ctx['inputSHA256'],'runtimeEvidenceSHA256':ctx['runtimeEvidenceSHA256'],'newMenuSHA256':rec['newMenuSHA256'],'newManifestSHA256':rec['newManifestSHA256'],'priorMenuSHA256':PRIOR_CFG,'priorManifestSHA256':PRIOR_MD5,'protectedObserved':observed,'externalPayload':ctx['firpe']['externalPayload'],'externalPayloadFilesVerified':len(ctx['firpe']['payload']),'externalPayloadSHA256':_canonical_rows_sha(ctx['firpe']['deployedRows']),'sourceManifestSHA256':ctx['firpe']['sourceManifestSHA256'],'firpeQEMUTestEvidenceSHA256':ctx['firpe']['externalPayload']['testEvidenceSHA256'],**flags()}
def main():
    p=argparse.ArgumentParser();group=p.add_mutually_exclusive_group();group.add_argument('--apply',action='store_true');group.add_argument('--verify-after-flush',action='store_true');a=p.parse_args();h=helper()
    try:
        if a.apply:apply(h)
        elif a.verify_after_flush:print(json.dumps(postflush(h),ensure_ascii=False,indent=2))
        else:
            ctx=preflight(h);print(json.dumps({'status':'RING_PREFLIGHT_PASSED_NOT_APPLIED','readOnly':True,'releaseFiles':ctx['release']['files'],'macOSFiles':len(ctx['mac']),**flags()},ensure_ascii=False,indent=2))
        return 0
    except BaseException as exc:print(json.dumps({'status':'RING_OPERATION_FAILED_INSPECT_STATE','mode':'apply' if a.apply else 'verify' if a.verify_after_flush else 'preflight','error':repr(exc),'receiptExists':RECEIPT.exists(),'doNotReplay':True,**flags()},ensure_ascii=False,indent=2));return 1
if __name__=='__main__':sys.exit(main())
