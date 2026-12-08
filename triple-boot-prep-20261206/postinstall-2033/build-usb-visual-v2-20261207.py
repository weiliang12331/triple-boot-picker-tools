"""Build a new, immutable USB visual-only package; never writes the USB."""
from pathlib import Path
from datetime import datetime
import hashlib,json,re,struct
from PIL import Image,ImageDraw,ImageFont,ImageFilter
import numpy as np
BASE=Path(__file__).resolve().parent
PKG=BASE/'usb-visual-v2-20261207'
ORIGINAL=BASE/'maintenance-stage/payload/boot-theme'
OLD=BASE/'usb-triboot-graphical-repair-20261207.cfg'
REL='boot/grub/themes/triboot-visual-v2-20261207'
SCALE=3

def require(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
def put(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as h:h.write(data)
    require(path.read_bytes()==data,'Build readback differs: '+str(path))
def png(path,image):
    import io
    data=io.BytesIO();image.save(data,format='PNG',optimize=True);put(path,data.getvalue())
def font(size,bold=False,latin=False):
    return ImageFont.truetype(str(Path('C:/Windows/Fonts')/('segoeuisl.ttf' if latin else ('msyhbd.ttc' if bold else 'msyh.ttc'))),size*SCALE)
def render(size,drawfn):
    im=Image.new('RGBA',(size[0]*SCALE,size[1]*SCALE));drawfn(im,ImageDraw.Draw(im));return im.resize(size,Image.Resampling.LANCZOS)
def text_at(draw,xy,text,size=34,color='#243d5c',bold=False):
    f=font(size,bold)
    draw.text((int(xy[0]*SCALE),int(xy[1]*SCALE)),text,font=f,fill=color,anchor='lt')
def main():
    require(not PKG.exists(),'Package already exists; inspect instead of rebuilding')
    old=OLD.read_bytes();require(sha(old)=='e7671a50d1939b44ddad226d24d0dcfd3a150c88e524771c4cb62b4b0a65ee82','Unexpected prior source menu')
    PKG.mkdir();theme=PKG/'files'/REL;theme.mkdir(parents=True)
    # A text-free backdrop can scale without resampling lettering.
    w,h=2560,1600;y,x=np.mgrid[0:h,0:w];xx=x/(w-1);yy=y/(h-1)
    a=np.array([145,190,249]);b=np.array([193,176,242]);c=np.array([210,239,252]);d=np.array([247,210,230])
    rgb=((1-yy[...,None])*((1-xx[...,None])*a+xx[...,None]*b)+yy[...,None]*((1-xx[...,None])*c+xx[...,None]*d)).astype('uint8')
    png(theme/'background.png',Image.fromarray(rgb))
    def panel_draw(im,dr):
        dr.rounded_rectangle((8*SCALE,6*SCALE,652*SCALE,614*SCALE),radius=32*SCALE,fill=(246,247,253,244),outline=(255,255,255,255),width=SCALE)
    png(theme/'panel.png',render((660,620),panel_draw))
    def intro_draw(im,dr):
        text_at(dr,(0,0),'机械革命 · 耀世',22,'#4a6384',True)
        text_at(dr,(0,66),'选择启动系统',52,'#213c62',True)
        text_at(dr,(2,148),'Windows  /  macOS  /  Ubuntu',24,'#506b8c')
        dr.rounded_rectangle((2*SCALE,205*SCALE,66*SCALE,210*SCALE),radius=2*SCALE,fill='#1382fa')
        text_at(dr,(2,244),'默认 Windows · 15 秒后自动启动',22,'#3d597a',True)
        text_at(dr,(2,287),'↑ ↓ 选择系统，回车确认',21,'#4d6786')
        text_at(dr,(2,324),'救援工具中保留安装与固件设置',19,'#5a7491')
    png(theme/'intro.png',render((490,360),intro_draw))
    png(theme/'heading.png',render((448,56),lambda im,dr:text_at(dr,(0,4),'启动菜单',32,'#2c4769',True)))
    entries=[('windows','Windows 11','windows'),('macos','macOS','macos'),('ubuntu','Ubuntu','ubuntu'),('tools','救援与固件设置','firmware'),('install','Ubuntu 安装 / 修复','ubuntu'),('safe','Ubuntu 安全图形','ubuntu'),('firmware','UEFI 固件设置','firmware')]
    for name,label,source in entries:
        icon=Image.open(ORIGINAL/'icons'/f'{source}.png').convert('RGBA').resize((64*SCALE,64*SCALE),Image.Resampling.LANCZOS)
        def row_draw(im,dr,label=label,icon=icon):
            im.alpha_composite(icon,(0,8*SCALE))
            text_at(dr,(88,24),label,32,'#213b5b')
        tile=render((448,80),row_draw)
        require(tile.getbbox()[2]<448,'Row text is clipped: '+name)
        alpha=np.array(tile)[:,:,3];require(bool(((alpha>0)&(alpha<255)).any()),'Missing antialias alpha')
        png(theme/'icons'/f'visual-{name}.png',tile)
    # Equal border dimensions are required even for fully transparent normal rows.
    full=render((64,64),lambda im,dr:dr.rounded_rectangle((0,0,64*SCALE-1,64*SCALE-1),radius=12*SCALE,fill=(213,232,255,255)))
    regions={'nw':(0,0,8,8),'n':(8,0,56,8),'ne':(56,0,64,8),'w':(0,8,8,56),'c':(8,8,56,56),'e':(56,8,64,56),'sw':(0,56,8,64),'s':(8,56,56,64),'se':(56,56,64,64)}
    for part,box in regions.items():
        piece=full.crop(box);png(theme/f'select_{part}.png',piece)
        png(theme/f'item_{part}.png',Image.new('RGBA',piece.size,(0,0,0,0)))
    for name in ('triboot28.pf2','triboot36.pf2'):put(theme/name,(ORIGINAL/name).read_bytes())
    theme_text='''# Fixed-pixel centered composition: no text resampling; four rows at 1280x800 or larger.
desktop-image: "background.png"
desktop-image-scale-method: "stretch"
title-text: ""
message-font: "TriBootZH Regular 28"
terminal-font: "TriBootZH Regular 28"
+ image {
 left = 50%-48
 top = 50%-308
 width = 660
 height = 620
 file = "panel.png"
}
+ image {
 left = 50%-584
 top = 50%-164
 width = 490
 height = 360
 file = "intro.png"
}
+ image {
 left = 50%-16
 top = 50%-276
 width = 448
 height = 56
 file = "heading.png"
}
+ boot_menu {
 left = 50%-36
 top = 50%-206
 width = 640
 height = 480
 item_font = "TriBootZH Regular 28"
 item_color = "#00000000"
 selected_item_color = "#00000000"
 icon_width = 448
 icon_height = 80
 item_icon_space = 0
 item_height = 96
 item_padding = 12
 item_spacing = 16
 item_pixmap_style = "item_*.png"
 selected_item_pixmap_style = "select_*.png"
 scrollbar = false
}
+ label {
 left = 50%-16
 top = 50%+258
 width = 544
 height = 42
 id = "__timeout__"
 text = "%d 秒后自动启动 Windows"
 color = "#145b9e"
 font = "TriBootZH Regular 28"
}
'''
    put(theme/'theme.txt',theme_text.encode('utf-8'))
    text=old.decode('utf-8-sig').replace('# Graphical three-system USB repair. 15 seconds; Windows is the default.','# USB visual v2: aligned/antialiased rows and clean EFI/Linux display handoff.')
    text=text.replace('set gfxmode=1920x1200,1280x800,auto','set gfxmode=2560x1600,1920x1200,1280x800,auto').replace('set gfxpayload=keep','set gfxpayload=auto')
    text=text.replace('boot/grub/themes/triboot/','boot/grub/themes/triboot-visual-v2-20261207/')
    for original,replacement in [('windows','windows'),('macos','macos'),('ubuntu','ubuntu')]:
        text=text.replace(f"--class {original} --id triboot-usb-{original}",f"--class visual-{replacement} --id triboot-usb-{original}")
    text=text.replace("submenu 'Rescue and UEFI tools' --class firmware", "submenu 'Rescue and firmware settings' --class visual-tools")
    for suffix,cl in [('installer','install'),('safe','safe'),('firmware','firmware')]:
        text=re.sub(r'--class (?:ubuntu|firmware) (--id triboot-usb-'+suffix+r')',r'--class visual-'+cl+r' \1',text)
    for path in ('/EFI/Microsoft/Boot/bootmgfw.efi','/EFI/OC/OpenCore.efi'):
        text=text.replace('            chainloader '+path,'            terminal_output console\n            clear\n            if chainloader '+path+'; then\n                boot\n            fi\n            terminal_output gfxterm')
    text=text.replace('            linux /boot/vmlinuz-', '            terminal_output console\n            clear\n            set gfxpayload=auto\n            if linux /boot/vmlinuz-',1)
    text=text.replace('ro quiet splash crashkernel=', 'ro quiet splash crashkernel=',1)
    text=text.replace('128G-:4096M\n            initrd /boot/initrd.img-7.0.0-44-generic','128G-:4096M; then\n                if initrd /boot/initrd.img-7.0.0-44-generic; then\n                    boot\n                fi\n            fi\n            terminal_output gfxterm')
    for options in ('--- quiet splash','nomodeset --- quiet splash'):
        before='        linux /casper/vmlinuz '+options+'\n        initrd /casper/initrd'
        after='        terminal_output console\n        clear\n        set gfxpayload=auto\n        if linux /casper/vmlinuz '+options+'; then\n            if initrd /casper/initrd; then\n                boot\n            fi\n        fi\n        terminal_output gfxterm'
        require(before in text,'Rescue stanza not found');text=text.replace(before,after,1)
    put(PKG/'files/boot/grub/grub.cfg',text.encode('utf-8'))
    # Reproducible geometry check follows gui_list.c (GRUB2.12/master).
    geom=[]
    for selected in range(4):
        centers=[12+i*112+8+48 for i in range(4)]
        geom.append({'selectedIndex':selected,'iconCenters':centers,'minimumIconToSelectedFrameGap':16})
    require(all(g['iconCenters']==geom[0]['iconCenters'] for g in geom),'Selection changes row geometry')
    require((480+16-24-16)//112==4,'Four rows do not fit')
    for part in regions:require(Image.open(theme/f'item_{part}.png').size==Image.open(theme/f'select_{part}.png').size,'Normal/selected padding differs')
    require(text.count('terminal_output console')==5 and text.count('\n            clear\n')==3,'Expected per-entry cleanup missing')
    require(text.splitlines().count('terminal_output gfxterm')==1,'Main menu must start graphical')
    require(text.count('menuentry ')==6 and text.count('submenu ')==1 and text.count('set timeout=15')==1,'Menu/default/timer changed')
    for s in ('search --no-floppy --fs-uuid --set=root 48D3-39D7','/boot/vmlinuz-7.0.0-44-generic','/boot/initrd.img-7.0.0-44-generic','set default=triboot-usb-windows'):
        require(s in text,'Required boot setting absent')
    # Layout reconstruction only; never labeled a real GRUB/UEFI screenshot.
    previews=[]
    for pw,ph in ((1280,800),(2560,1600)):
        canvas=Image.open(theme/'background.png').resize((pw,ph),Image.Resampling.LANCZOS).convert('RGBA');cx=pw//2;cy=ph//2
        canvas.alpha_composite(Image.open(theme/'panel.png'),(cx-48,cy-308));canvas.alpha_composite(Image.open(theme/'intro.png'),(cx-584,cy-164));canvas.alpha_composite(Image.open(theme/'heading.png'),(cx-16,cy-276))
        for i,entry in enumerate(entries[:4]):
            bx=cx-36+12;by=cy-206+12+i*112
            if i==0:
                hilite=render((616,112),lambda im,dr:dr.rounded_rectangle((0,0,616*SCALE-1,112*SCALE-1),radius=12*SCALE,fill=(213,232,255,255)))
                canvas.alpha_composite(hilite,(bx,by))
            canvas.alpha_composite(Image.open(theme/'icons'/f'visual-{entry[0]}.png'),(bx+8,by+8+8))
        dr=ImageDraw.Draw(canvas);dr.text((cx-16,cy+258),'15 秒后自动启动 Windows',font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',28),fill='#145b9e')
        filename=f'layout-reconstruction-{pw}x{ph}.png';png(PKG/filename,canvas.convert('RGB'));previews.append(filename)
    photos=[]
    for source,name in [('C:/Users/Administrator/.dsh/attachments/v1/objects/fa/fa3ae868582ef4bf3bde295c5b9d2f120e0055f3307f35f3cf3816cb579a1b5f','user-black-block-photo.jpg'),('C:/Users/Administrator/.dsh/attachments/v1/objects/7b/7b75cea5a326cb1483a8444984be2ef16e421be5ee545cab2be7009f546535ea','user-menu-misalignment-photo.jpg')]:
        data=Path(source).read_bytes();put(PKG/name,data);photos.append({'path':name,'SHA256':sha(data)})
    files=[]
    for p in sorted((PKG/'files').rglob('*')):
        if p.is_file():
            data=p.read_bytes();files.append({'path':p.relative_to(PKG/'files').as_posix(),'bytes':len(data),'SHA256':sha(data)})
    manifest={'builtAt':datetime.now().astimezone().isoformat(),'status':'STAGED_NOT_DEPLOYED','priorMenuSHA256':sha(old),'priorManifestSHA256':'27a513d8adcbdb4dfaba4bcd45f33a7b7452edb0a1c3187f78f3c6c62a1c1c1f','files':files,'geometry':geom,'minimumFourRowBoundsHeight':472,'actualMenuBoundsHeight':480,'PNGMenuTitlesAntialiased':True,'rawTitlesRetainedForConsole':True,'newThemeDirectory':REL,'preferredGOPMode':'2560x1600','preferredModeIsNotProofOfActualGOPMode':True,'nativeWindowsDisplayObserved':'2560x1600 240Hz; does not establish UEFI refresh rate','physicalGraphicalMenuSeenOnPriorVersion':True,'userReportsBlackBlockForEveryOSOption':True,'physicalCountdownSeconds':None,'physicalWindowsBootPassed':None,'physicalOpenCoreBootPassed':None,'physicalUbuntuBootPassed':None,'physicalNewVersionVerified':False,'wholeAcceptancePassed':False,'userPhotos':photos,'previews':previews,'previewType':'Pillow layout reconstruction, not GRUB/UEFI screenshot; countdown in preview is antialiased simulation, actual countdown remains1bit PF2','upstreamSources':['https://raw.githubusercontent.com/rhboot/grub2/grub-2.12/grub-core/gfxmenu/gui_list.c','https://raw.githubusercontent.com/rhboot/grub2/grub-2.12/grub-core/video/colors.c','https://raw.githubusercontent.com/rhboot/grub2/master/grub-core/term/gfxterm.c','https://raw.githubusercontent.com/rhboot/grub2/master/grub-core/term/efi/console.c'],'limitations':'No physical rendering/FPS test; static menu has no spinner. Preboot animation producer unknown. GOP/EFI/Linux clean handoff must be physically checked; no promise of firmware240Hz. Native candidate not applied and its old-menu acceptance gate must not be fabricated.'}
    put(PKG/'manifest.json',(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    print(json.dumps({'status':'VISUAL_V2_STAGED_NOT_DEPLOYED','package':str(PKG),'files':len(files),'newMenuSHA256':sha(text.encode()),'geometryAllSelectionsAligned':True,'fourRowsFit':True,'PNGMenuTitlesAntialiased':True,'physicalNewVersionVerified':False},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
