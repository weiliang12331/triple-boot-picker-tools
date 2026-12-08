"""Read-only, targeted verification of the completed USB deployment."""
from pathlib import Path
from datetime import datetime
import hashlib, json, re, uuid

BASE=Path(__file__).resolve().parent
OUT=BASE/'boot-final-20261207'
USB=Path('G:/')
def sha(data): return hashlib.sha256(data).hexdigest()
def md5(data): return hashlib.md5(data).hexdigest()
def require(condition, message):
    if not condition: raise RuntimeError(message)
def manifest(data):
    rows={}
    for line in data.decode('utf-8-sig').splitlines():
        match=re.fullmatch(r'([0-9a-f]{32}) [ *](.+)', line)
        require(match is not None, 'Malformed checksum line')
        path=match[2].removeprefix('./')
        require(path not in rows and '..' not in Path(path).parts, 'Duplicate or unsafe manifest path')
        rows[path]=match[1]
    return rows

def main():
    started=datetime.now().astimezone().isoformat()
    receipt=json.loads((OUT/'usb-triboot-deployment-20261207.json').read_text('utf-8-sig'))
    require(receipt['status']=='DEPLOYED_READBACK_PASSED', 'Deployment receipt incomplete')
    baseline=json.loads((OUT/'usb-manifest-verification-20261207-120453-a623ce33b98143eb9abfc81bf666b572.json').read_text('utf-8-sig'))
    require(baseline['allManifestFilesMatched'] and baseline['failedCount']==0, 'Original integrity baseline failed')
    backup=Path(receipt['backupDirectory'])
    original_cfg=(backup/'grub.cfg.original').read_bytes()
    original_md5=(backup/'md5sum.txt.original').read_bytes()
    deployed_cfg=(USB/'boot/grub/grub.cfg').read_bytes()
    deployed_md5=(USB/'md5sum.txt').read_bytes()
    require(sha(original_cfg)==receipt['originalMenuSHA256'], 'Original menu backup mismatch')
    require(sha(original_md5)==baseline['manifestSHA256']==receipt['originalManifestSHA256'], 'Original manifest backup mismatch')
    require((USB/'triboot-backup-20261207/grub.cfg.original').read_bytes()==original_cfg, 'USB original menu backup mismatch')
    require((USB/'triboot-backup-20261207/md5sum.txt.original').read_bytes()==original_md5, 'USB original manifest backup mismatch')
    require(deployed_cfg==(BASE/'usb-triboot-menu-20261207.cfg').read_bytes()==(backup/'grub.cfg.deployed').read_bytes(), 'Deployed menu differs from staged/backup bytes')
    require(sha(deployed_cfg)==receipt['deployedMenuSHA256'], 'Deployed menu digest mismatch')
    require(deployed_md5==(backup/'md5sum.txt.deployed').read_bytes() and sha(deployed_md5)==receipt['deployedManifestSHA256'], 'Deployed manifest mismatch')
    before=manifest(original_md5);after=manifest(deployed_md5)
    require(before.keys()==after.keys() and len(after)==948, 'Manifest file set changed')
    changes=[key for key in after if before[key]!=after[key]]
    require(changes==['boot/grub/grub.cfg'], 'Unexpected checksum changes')
    require(after['boot/grub/grub.cfg']==md5(deployed_cfg), 'Updated menu checksum invalid')
    text=deployed_cfg.decode('utf-8-sig')
    for line in ('set default=triboot-usb-windows','set timeout_style=menu','set timeout=15','terminal_output console'):
        require(text.splitlines().count(line)==1, 'Missing or duplicate required menu setting: '+line)
    entries=re.findall(r"^\s*menuentry '([^']+)'[^\n]*--id ([\w-]+) \{", text, re.M)
    require(len(entries)==6 and len({entry[1] for entry in entries})==6, 'Unexpected menu entries')
    dependencies=[]
    for name in ('chain','part_gpt','fat','ext2','gzio','search','search_fs_uuid','linux','sleep','test','normal','terminal','echo','configfile'):
        relative='boot/grub/x86_64-efi/'+name+'.mod'
        path=USB/relative
        require(path.is_file() and relative in after, 'Missing GRUB dependency: '+relative)
        require(md5(path.read_bytes())==after[relative], 'GRUB dependency checksum mismatch: '+relative)
        dependencies.append(relative)
    for relative,expected in receipt['USBLoaderHashesAfter'].items():
        require(sha((USB/relative).read_bytes())==expected, 'USB EFI loader changed: '+relative)
    for path,expected in receipt['internalProtectedAfter'].items():
        require(sha(Path(path).read_bytes())==expected, 'Internal protected EFI file changed: '+path)
    report={'startedAt':started,'finishedAt':datetime.now().astimezone().isoformat(),
            'status':'TARGETED_POSTWRITE_READBACK_PASSED','sourceSystemModified':False,
            'originalManifestBaselineFiles':948,'originalManifestBaselineBytes':baseline['bytesRead'],
            'originalFullReadFinishedAt':baseline['finishedAt'],'full948FilesRehashedAfterWrite':False,
            'postwriteScope':'Menu/manifest/staging and both backup copies, required GRUB modules, USB EFI and protected internal EFI hashes.',
            'expectedModifiedOriginalFiles':changes,'onlyExpectedManifestEntryChanged':True,
            'allBackupsAndDeployedBytesMatch':True,'requiredModulesVerified':dependencies,
            'USBLoadersUnchanged':True,'internalProtectedEFIUnchanged':True,
            'default':'Windows 11','timeoutSeconds':15,'timeoutStyle':'menu','terminal':'console',
            'entries':[entry[0] for entry in entries],
            'configurationForVisibleCountdownPresent':True,'physicalCountdownObserved':False,
            'physicalUSBUEFIBootVerified':False,'wholeThreeSystemAcceptancePassed':False}
    path=OUT/('usb-triboot-postwrite-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex+'.json')
    with path.open('x',encoding='utf-8') as f: json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({'report':str(path),'status':report['status'],'modifiedOriginalFiles':changes,'requiredModulesVerified':len(dependencies),'default':'Windows 11','timeoutSeconds':15,'physicalBootVerified':False},ensure_ascii=False,indent=2))

if __name__=='__main__': main()
