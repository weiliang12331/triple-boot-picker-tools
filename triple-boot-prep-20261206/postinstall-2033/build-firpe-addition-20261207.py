"""Stage an independently bootable FirPE Win11PE x64 addition, workspace only.
All bcdedit calls name the copied offline store. Never runs the FirPE installer.
"""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,shutil,subprocess
R=Path(__file__).resolve().parent;Q=R/'usb-ring-ui-20261207';SOURCE=Q/'firpe-source';P=SOURCE/'payload';D=Q/'firpe-addition';ST=D/'stage'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def copy(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    if dst.exists():raise RuntimeError('Refuse overwrite '+str(dst))
    shutil.copyfile(src,dst)
    if sha(src)!=sha(dst):raise RuntimeError('Copy readback differs')
def main():
    if D.exists():raise RuntimeError('FirPE addition already attempted; inspect before replay')
    provenance=json.loads((SOURCE/'download-status.json').read_text('utf-8-sig'))
    source_exe=SOURCE/'FirPE-V2.0.2.exe'
    if sha(source_exe)!='5fbfd0c581d1ebeb9de4970bcaa7248dae1c4ddc524092f6706c1ca862281bff':raise RuntimeError('Source package digest differs')
    package=source_exe.read_bytes()
    if hashlib.md5(package).hexdigest()!='1b887083efc8bbfb916487c7e5185ce2' or hashlib.sha1(package).hexdigest()!='859d9aa51766e9b399b1244b44d3c6b3573f9afb':raise RuntimeError('Official package checksum mismatch')
    D.mkdir()
    for rel,name in [('EFI/BOOT/BOOTX64.EFI','EFI/FirPE/bootx64.efi'),('BOOT/11PEX64.WIM','FirPE/boot/11pex64.wim'),('BOOT/BOOT.SDI','FirPE/boot/boot.sdi')]:copy(P/rel,ST/name)
    for p in sorted((P/'EFI/MICROSOFT/BOOT/FONTS').glob('*')):
        if p.is_file():copy(p,ST/'EFI/Microsoft/Boot/Fonts'/p.name)
    for p in sorted((P/'BOOT/DRIVERS').glob('*')):
        if p.is_file():copy(p,ST/'BOOT/DRIVERS'/p.name)
    original=P/'EFI/MICROSOFT/BOOT/BCD';store=ST/'EFI/Microsoft/Boot/BCD';copy(original,store)
    os.chmod(store,0o666)
    command_log=[]
    def bcd(*args):
        cmd=['bcdedit.exe','/store',str(store),*args]
        result=subprocess.run(cmd,check=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        command_log.append({'command':cmd,'exitCode':result.returncode,'output':result.stdout.decode('utf-8',errors='replace')})
    regular='{e18240f9-a649-4cfb-9f1d-8e8c6e9e345b}';fallback='{7619dcc9-fafe-11d9-b411-000476eba25f}'
    for ident,ramdisk in ((regular,'{ae5534e0-a924-466c-b836-758539a3ee3a}'),(fallback,'{7619dcc8-fafe-11d9-b411-000476eba25f}')):
        device='ramdisk=[boot]\\FirPE\\boot\\11pex64.wim,'+ramdisk
        bcd('/set',ident,'device',device);bcd('/set',ident,'osdevice',device)
        bcd('/set',ramdisk,'ramdisksdipath','\\FirPE\\boot\\boot.sdi')
    bcd('/timeout','0')
    bcd('/set',regular,'description','FirPE 2.0.2 - Windows 11 PE x64')
    bcd('/enum','all','/v')
    copy(store,ST/'EFI/FirPE/BCD')
    rows=[]
    for p in sorted(ST.rglob('*')):
        if p.is_file():rows.append({'path':p.relative_to(ST).as_posix(),'bytes':p.stat().st_size,'SHA256':sha(p)})
    record={'builtAt':datetime.now().astimezone().isoformat(),'status':'FIRPE_STAGED_PENDING_ISOLATED_BOOT','sourceVersion':'2.0.2','sourcePackageSHA256':sha(source_exe),'officialPublishedChecksumsMatched':True,'untrustedTransportMatchedOfficialBytes':True,'sourceISOSHA256':sha(SOURCE/'FirPE-V2.0.2.embedded.iso'),'sourceBootWimSHA256':sha(P/'BOOT/11PEX64.WIM'),'sourceBootManagerSHA256':sha(P/'EFI/BOOT/BOOTX64.EFI'),'files':rows,'offlineBCDCommands':command_log,'offlineBCDOnly':True,'activeSystemBCDChanged':False,'originalUSBLoaderOverwritten':False,'USBWritten':False,'physicalFirPEBootVerified':False,'externalNetworkDriverPathPreserved':'BOOT/DRIVERS','note':'Independent UEFI FirPE entry and new USB Microsoft boot BCD store, no root EFI/BOOT replacement. Must test exact paths in isolated guest before deployment.'}
    (D/'manifest.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in record.items() if k!='offlineBCDCommands'},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
