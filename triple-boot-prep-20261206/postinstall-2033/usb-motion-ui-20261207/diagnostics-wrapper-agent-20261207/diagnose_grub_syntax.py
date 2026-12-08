"""Agent-owned GRUB syntax isolation. Reads only workspace files; creates private FAT/OVMF runs."""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,json,os,re,socket,struct,subprocess,sys,time,uuid
sys.dont_write_bytecode=True
DIAG=Path(__file__).resolve().parent
BASE=DIAG.parent
SOURCE=BASE/'integration-results/20261207-155024-windows-c17ba13f/isolated-fat32.img'
sys.path.insert(0,str(BASE/'tests'))
from fat_image import build
from qemu_picker_test import QMP
from PIL import Image


def extract_files(path):
    raw=path.read_bytes()
    bps=struct.unpack_from('<H',raw,11)[0];spc=raw[13];reserved=struct.unpack_from('<H',raw,14)[0];nfats=raw[16];fatsize=struct.unpack_from('<I',raw,36)[0];root=struct.unpack_from('<I',raw,44)[0]
    assert bps==512 and spc==1
    data_start=reserved+nfats*fatsize
    fat=raw[reserved*512:(reserved+fatsize)*512]
    def chain(c):
        out=[];seen=set()
        while 2<=c<0x0ffffff8:
            assert c not in seen,'FAT cycle'
            seen.add(c);offset=(data_start+c-2)*512;out.append(raw[offset:offset+512]);c=struct.unpack_from('<I',fat,c*4)[0]&0x0fffffff
        return b''.join(out)
    result={}
    def walk(cluster,parts):
        pending={};data=chain(cluster)
        for off in range(0,len(data),32):
            entry=data[off:off+32]
            if entry[0]==0:break
            if entry[0]==0xe5:pending={};continue
            if entry[11]==0x0f:
                pending[entry[0]&31]=struct.unpack('<5H',entry[1:11])+struct.unpack('<6H',entry[14:26])+struct.unpack('<2H',entry[28:32]);continue
            if pending:
                units=[u for k in sorted(pending) for u in pending[k] if u not in (0,0xffff)]
                name=struct.pack('<'+'H'*len(units),*units).decode('utf-16le');pending={}
            else:
                stem=entry[:8].decode('ascii').rstrip();ext=entry[8:11].decode('ascii').rstrip();name=stem+('.'+ext if ext else '')
            if name in ('.','..') or entry[11]&0x08:continue
            c=(struct.unpack_from('<H',entry,20)[0]<<16)|struct.unpack_from('<H',entry,26)[0]
            if entry[11]&0x10:walk(c,parts+[name])
            else:result['/'.join(parts+[name])]=chain(c)[:struct.unpack_from('<I',entry,28)[0]]
    walk(root,[])
    return result


def marked_config(empty=False):
    cfg=(BASE/'stage/boot/grub/grub.cfg').read_text('utf-8')
    before=cfg.split('# BEGIN TRIBOOT MOTION LAUNCH WRAPPER',1)[0]
    prefix=before.split('# Existing validated loaders remain responsible for actual OS startup.',1)[0]
    out='set prefix=($root)/boot/grub\ninsmod serial\nserial --unit=0 --speed=115200\nterminal_output serial\necho DIAG_CONFIG_STARTED\n'
    for n,line in enumerate(prefix.splitlines(),1):
        if line.strip() and not line.lstrip().startswith('#'):out+='echo DIAG_PREFIX_LINE_'+str(n)+'\n'
        out+=line+'\n'
    out+='echo DIAG_PREFIX_DONE\n'
    for choice in ('windows','macos','ubuntu','install','safe','firmware'):
        block=re.search(r'^function triboot_dispatch_'+choice+r' \{\n.*?^\}\n',before,re.M|re.S).group()
        if empty:block='function triboot_dispatch_'+choice+' {\n echo DIAG_EMPTY_FUNCTION_'+choice+'\n}\n'
        out+='echo DIAG_FUNCTION_BEGIN_'+choice+'\n'+block+'echo DIAG_FUNCTION_END_'+choice+'\n'
    out+='echo DIAG_STATIC_MENU_BEGIN\nset timeout=-1\n'
    out+=cfg.split('# END TRIBOOT MOTION LAUNCH WRAPPER',1)[1]
    out+='\necho DIAG_STATIC_MENU_END\necho DIAG_ALL_DONE\n'
    return out


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--case',choices=('marked','empty','custom'),default='marked')
    parser.add_argument('--config')
    parser.add_argument('--picker-key',choices=('ret','esc'))
    args=parser.parse_args()
    if args.case=='custom':
        config_path=(DIAG/args.config).resolve()
        assert DIAG in config_path.parents,'Custom cfg must be in this diagnostic directory'
        config=config_path.read_text('utf-8')
    else:config=marked_config(args.case=='empty')
    run=DIAG/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+args.case+'-'+uuid.uuid4().hex[:8]);run.mkdir()
    (run/'grub.cfg').write_text(config,encoding='utf-8',newline='\n')
    files=extract_files(SOURCE)
    assert len(files)==342
    files['boot/grub/grub.cfg']=config.encode()
    files['EFI/boot/grub.cfg']=b'configfile /boot/grub/grub.cfg\n'
    image=run/'isolated-fat32.img';receipt=build(image,files)
    with image.open('r+b') as f:
        for offset in (67,6*512+67):f.seek(offset);f.write(struct.pack('<I',0x111f3a1c))
        f.flush();os.fsync(f.fileno())
    tools=BASE/'tools';code=tools/'emulator-runtime-extra/OVMF_CODE_4M.fd';var=run/'vars.fd';var.write_bytes((tools/'emulator-runtime-extra/OVMF_VARS_4M.fd').read_bytes())
    with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
    cmd=[str(tools/'qemu-portable/qemu-system-x86_64.exe'),'-machine','q35,accel=tcg','-m','256','-smp','1','-nodefaults','-device','qemu-xhci','-device','usb-kbd','-device','VGA,xres=1280,yres=800','-drive','if=pflash,format=raw,unit=0,readonly=on,file='+str(code),'-drive','if=pflash,format=raw,unit=1,file='+str(var),'-drive','if=none,id=stick,format=raw,file='+str(image),'-device','usb-storage,drive=stick,removable=true','-display','none','-qmp',f'tcp:127.0.0.1:{port},server=on,wait=off','-net','none','-no-reboot','-serial','file:'+str(run/'serial.log')]
    report={'case':args.case,'run':str(run),'image':receipt,'command':cmd,'sourceImage':str(SOURCE),'originalSourceFilesReadOnly':True,'hostDisksExposed':False,'networkExposed':False,'configurationSHA256':hashlib.sha256(config.encode()).hexdigest()}
    proc=None;q=None
    out=(run/'qemu.stdout.log').open('wb');err=(run/'qemu.stderr.log').open('wb')
    try:
        proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=err)
        print(json.dumps({'status':'DIAGNOSTIC_STARTED','run':str(run),'pid':proc.pid}),flush=True)
        q=QMP(port,proc)
        deadline=time.monotonic()+18
        log=run/'serial.log'
        while time.monotonic()<deadline:
            text=log.read_text('utf-8',errors='replace') if log.exists() else ''
            if 'DIAG_ALL_DONE' in text:break
            if proc.poll() is not None:break
            time.sleep(.1)
        report['allDone']='DIAG_ALL_DONE' in text
        report['syntaxErrors']=text.count('error: syntax error.')
        report['incorrectCommands']=text.count('error: Incorrect command.')
        report['serialText']=text
        q.shot(run/'screen.png')
        report['status']='DIAGNOSTIC_FINISHED'
    except BaseException as exc:
        report['status']='DIAGNOSTIC_FAILED';report['error']=repr(exc);raise
    finally:
        if proc is not None and proc.poll() is None:
            try:
                if q:q.call('quit')
                proc.wait(timeout=5)
            except Exception:proc.kill();proc.wait()
        if q:q.close()
        out.close();err.close()
        report['finishedAt']=datetime.now().astimezone().isoformat()
        (run/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({'status':report['status'],'report':str(run/'report.json'),'allDone':report.get('allDone'),'syntaxErrors':report.get('syntaxErrors'),'incorrectCommands':report.get('incorrectCommands')}),flush=True)

if __name__=='__main__':main()
