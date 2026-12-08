"""Build ring/carousel assets in a NEW workspace release; never alter USB/Liquid."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,re,runpy,struct
from PIL import Image
R=Path(__file__).resolve().parent;L=R/'usb-liquid-ui-20261207';Q=R/'usb-ring-ui-20261207';ART=Q/'artwork';ST=Q/'stage'
V=runpy.run_path(str(R/'render-liquid-concept-v3-20261207.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
def put(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f:
        if f.write(data)!=len(data):raise RuntimeError('Short asset write')
        f.flush();os.fsync(f.fileno())
    if path.read_bytes()!=data:raise RuntimeError('Readback differs')
def main():
    if (Q/'artwork-staging.json').exists() or (ST/'EFI/TribootRing/assets.bin').exists():raise RuntimeError('Ring artwork already built; inspect before replay')
    approved=L/'concept-dark-20261207/Liquid-Glass-Ring-Focus-v3-2560x1600.png'
    if sha(approved.read_bytes())!='7940c2686934b27a92ff72143a4cd2f6eccd23d10b27da079be8a9b48efa9f59':raise RuntimeError('Confirmed render changed')
    ART.mkdir(parents=True,exist_ok=False)
    ring=Image.new('RGBA',(360,512));V['liquid_focus_ring'](ring,180,180);V['BASE']['arrow'](ring,180,422)
    images=[]
    names={1:'wallpaper',2:'ring',3:'digits',10:'windows',11:'macos',12:'ubuntu',13:'tools',14:'install',15:'safe',16:'firmware'}
    for ident,name in names.items():
        if ident==2:im=ring
        else:
            with Image.open(L/'artwork-approved-v2'/('glass.png' if name=='ring' else name+'.png')) as src:im=src.convert('RGBA')
        images.append((ident,name,im))
    offset=16+20*len(images);records=[];chunks=[]
    for ident,name,im in images:
        im.save(ART/(name+'.png'));data=im.tobytes();records.append((ident,im.width,im.height,offset,len(data)));chunks.append(data);offset+=len(data)
    payload=b'TBUI0001'+struct.pack('<II',len(records),offset)+b''.join(struct.pack('<IIIII',*x) for x in records)+b''.join(chunks)
    if len(payload)>=16*1024*1024:raise RuntimeError('Asset cap exceeded')
    put(ST/'EFI/TribootRing/assets.bin',payload)
    env=b'# GRUB Environment Block\ntriboot_choice=none\n';put(ST/'EFI/TribootRing/choice.env',env+b'#'*(1024-len(env)))
    source=(L/'stage/boot/grub/grub.cfg').read_bytes()
    if sha(source)!='9a58c352e396522b5df3b3a507e6d781c39f58b9f841a0bdec0f40b7f64401c8':raise RuntimeError('Prior config changed')
    cfg=source.decode('utf-8').replace('TribootLiquid','TribootRing')
    new_mac='''function triboot_dispatch_macos {
    set root=$usb
    if [ -f ($usb)/EFI/OC-MacDirect/OpenCore.efi ]; then
        terminal_output console
        clear
        if chainloader ($usb)/EFI/OC-MacDirect/OpenCore.efi; then
            boot
        fi
        terminal_output console
    else
        echo 'macOS direct launcher was not found on this USB.'
        sleep --interruptible 15
    fi
}'''
    cfg,n=re.subn(r'function triboot_dispatch_macos \{.*?\n\}',lambda m:new_mac,cfg,count=1,flags=re.S)
    if n!=1:raise RuntimeError('macOS function replacement count differs')
    cfg,n=re.subn(r"menuentry 'macOS' --class visual-macos --id triboot-usb-macos \{.*?\n\}","menuentry 'macOS' --class visual-macos --id triboot-usb-macos {\n    triboot_dispatch_macos\n}",cfg,count=1,flags=re.S)
    if n!=1:raise RuntimeError('macOS fallback replacement count differs')
    rescue='''    menuentry 'Original OpenCore menu - recovery' --id triboot-original-opencore {
        if search --no-floppy --fs-uuid --set=root 48D3-39D7; then
            if [ -f /EFI/OC/OpenCore.efi ]; then
                terminal_output console
                clear
                if chainloader /EFI/OC/OpenCore.efi; then
                    boot
                fi
            fi
        fi
    }
'''
    marker="    menuentry 'UEFI firmware settings'"
    if cfg.count(marker)!=1:raise RuntimeError('Rescue insertion marker differs')
    cfg=cfg.replace(marker,rescue+marker)
    data=cfg.encode('utf-8');put(ST/'boot/grub/grub.cfg',data)
    record={'builtAt':datetime.now().astimezone().isoformat(),'status':'RING_ASSETS_STAGED_NOT_RUNTIME_VERIFIED','userAuthorization':['可以，改成选择框不动，引导项左右转','要有动效'],'confirmedRenderSHA256':sha(approved.read_bytes()),'assetSHA256':sha(payload),'assetBytes':len(payload),'assetRecords':[dict(zip(('id','width','height','offset','bytes'),r)) for r in records],'menuSHA256':sha(data),'selectedRingFixedAtLogical':[640,360],'ringLogicalRect':[550,270,180,256],'carouselTileLogicalSize':[192,224],'carouselSpacing':240,'carouselCenterY':360,'initialSelection':'windows','inactiveOpacityTarget':0.34,'macOSDirectCandidateRequired':True,'originalOCRescueInFallback':True,'USBWritten':False,'physicalUEFITest':False}
    put(Q/'artwork-staging.json',(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    put(Q/'confirmed-ring-v3.png',approved.read_bytes())
    print(json.dumps(record,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
