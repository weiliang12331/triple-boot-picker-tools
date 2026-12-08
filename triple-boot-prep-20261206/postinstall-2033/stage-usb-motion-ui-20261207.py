"""Prepare binary RGBA assets and a GRUB return/dispatch wrapper in workspace only."""
from pathlib import Path
from datetime import datetime
from PIL import Image
import hashlib,json,re,struct
BASE=Path(__file__).resolve().parent
PKG=BASE/'usb-motion-ui-20261207'
OUT=PKG/'stage'
STATIC=BASE/'usb-visual-v2-20261207/files/boot/grub'
THEME=STATIC/'themes/triboot-visual-v2-20261207'

def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def put(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f:f.write(data)
    require(path.read_bytes()==data,'Staging readback differs')
def sha(data):return hashlib.sha256(data).hexdigest()
def build_launch_wrapper():
    launch='''# BEGIN TRIBOOT MOTION LAUNCH WRAPPER
# Native animated UI returns to this same GRUB; only whitelisted choices execute.
# Preserve the entry root even when the initial search already selected USB.
set triboot_saved_root=$root
set triboot_dispatch_ready=no
set triboot_choice=none
# Preload every command needed after the child EFI returns, before any cache wait.
if insmod boot; then
    if insmod test; then
        if insmod loadenv; then
            if insmod sleep; then
                if insmod chain; then
                    if [ -f ($usb)/EFI/TribootMotion/Picker.efi ]; then
                        if [ -f ($usb)/EFI/TribootMotion/choice.env ]; then
                            if save_env -f ($usb)/EFI/TribootMotion/choice.env triboot_choice; then
                                terminal_output console
                                clear
                                set root=$usb
                                if chainloader ($usb)/EFI/TribootMotion/Picker.efi; then
                                    if boot; then
                                        set triboot_choice=none
                                        # Let GRUB's disk cache expire after EFI writes; no I/O before load_env.
                                        if sleep 3; then
                                            if load_env -f ($usb)/EFI/TribootMotion/choice.env triboot_choice; then
                                                set triboot_dispatch_ready=yes
                                            fi
                                        fi
                                    fi
                                fi
                            fi
                        fi
                    fi
                fi
            fi
        fi
    fi
fi

# Every launch path restores the entry root before dispatch or static fallback.
set root=$triboot_saved_root
if [ "$triboot_dispatch_ready" = yes ]; then
'''
    for value in ('windows','macos','ubuntu','install','safe','firmware'):
        launch+='    if [ "$triboot_choice" = '+value+' ]; then\n        triboot_dispatch_'+value+'\n    fi\n'
    launch+='''fi

# ESC/error/unsupported graphics: readable console menu, complete rescue tools.
# A returning dispatch may have changed root; restore it again for the fallback.
set root=$triboot_saved_root
unset theme
terminal_output console
clear
# END TRIBOOT MOTION LAUNCH WRAPPER
'''
    return launch

def main():
    require(not OUT.exists(),'Motion staging already exists; inspect rather than rerun')
    files=[(1,'panel.png'),(2,'intro.png'),(3,'heading.png')]+[(10+i,'icons/visual-'+n+'.png') for i,n in enumerate(('windows','macos','ubuntu','tools','install','safe','firmware'))]
    records=[];chunks=[];offset=16+20*len(files)
    for ident,name in files:
        im=Image.open(THEME/name).convert('RGBA');data=im.tobytes()
        records.append((ident,im.width,im.height,offset,len(data)));chunks.append(data);offset+=len(data)
    binary=b'TBUI0001'+struct.pack('<II',len(files),offset)+b''.join(struct.pack('<IIIII',*r) for r in records)+b''.join(chunks)
    require(len(binary)==offset and offset<16*1024*1024,'Asset contract mismatch')
    put(OUT/'EFI/TribootMotion/assets.bin',binary)
    env=b'# GRUB Environment Block\ntriboot_choice=none\n';env=env+b'#'*(1024-len(env))
    put(OUT/'EFI/TribootMotion/choice.env',env)
    original=(STATIC/'grub.cfg').read_text('utf-8')
    prefix,entries=original.split("menuentry 'Windows 11'",1)
    def body(suffix,nested=False):
        indent='    ' if nested else ''
        match=re.search(r'^'+indent+r'menuentry [^\n]*--id triboot-usb-'+suffix+r' \{\n(.*?)^'+indent+r'\}',original,re.M|re.S)
        require(match is not None,'Missing static dispatch body: '+suffix)
        return match[1]
    funcs='\n# Existing validated loaders remain responsible for actual OS startup.\n'
    for value,suffix,nested in [('windows','windows',False),('macos','macos',False),('ubuntu','ubuntu',False),('install','installer',True),('safe','safe',True),('firmware','firmware',True)]:
        funcs+='function triboot_dispatch_'+value+' {\n'+body(suffix,nested)+'}\n\n'
    launch=build_launch_wrapper()
    # Do not flash the static graphics before launching the native UI.
    prefix=prefix.replace('terminal_output gfxterm\n','')
    wrapper=prefix+funcs+launch+"\nmenuentry 'Windows 11'"+entries
    put(OUT/'boot/grub/grub.cfg',wrapper.encode('utf-8'))
    require(wrapper.count('set timeout=15')==1 and wrapper.count('save_env -f')==1 and wrapper.count('load_env -f')==1,'Unexpected native wrapper count')
    require(re.search(r'(?m)^[ \t]*set root=\$usb\n[ \t]*if chainloader \(\$usb\)/EFI/TribootMotion/Picker\.efi; then$',launch) is not None,'Native childDeviceHandle root guard missing')
    require(re.search(r'(?m)^[ \t]*if sleep 3; then\n[ \t]*if load_env -f \(\$usb\)/EFI/TribootMotion/choice\.env triboot_choice; then$',launch) is not None,'Uninterrupted cache wait / whitelisted load missing')
    require('\n'.join('    '*i+'if insmod '+name+'; then' for i,name in enumerate(('boot','test','loadenv','sleep','chain'))) in launch and '&&' not in launch,'Nested module preload guards missing')
    require(launch.count('set root=$triboot_saved_root')==2 and launch.count('set triboot_dispatch_ready=yes')==1,'Entry-root restore / dispatch guard missing')
    report={'stagedAt':datetime.now().astimezone().isoformat(),'status':'MOTION_ASSETS_AND_WRAPPER_STAGED_NOT_BUILT_NOT_DEPLOYED','assetBytes':len(binary),'assetSHA256':sha(binary),'assetRecords':[{'id':r[0],'width':r[1],'height':r[2],'offset':r[3],'bytes':r[4]} for r in records],'wrapperSHA256':sha(wrapper.encode()),'staticFallbackMenuSHA256':sha(original.encode()),'whitelistedChoices':['windows','macos','ubuntu','install','safe','firmware'],'resetStaleChoiceBeforeLaunch':True,'rootPinnedUSBForNativeDeviceHandle':True,'nativeExecutableBuilt':False,'USBWritten':False,'physicalBootVerified':False,'restartRequested':False}
    put(PKG/'staging.json',(json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    print(json.dumps({'status':report['status'],'assetBytes':len(binary),'wrapperSHA256':report['wrapperSHA256'],'USBWritten':False},indent=2))
if __name__=='__main__':main()
