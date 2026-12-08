from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import struct, shutil, hashlib, json

root=Path(r'H:\EFI\ubuntu')
cfg=root/'grub.cfg'
old=cfg.read_text('utf-8')
backup=Path('boot-menu-backup-before-graphics')
backup.mkdir(exist_ok=True)
shutil.copy2(cfg,backup/'grub.cfg')
assets=root/'theme'
assets.mkdir(exist_ok=True)
(assets/'icons').mkdir(exist_ok=True)
fontpath=r'C:\Windows\Fonts\segoeui.ttf'
boldpath=r'C:\Windows\Fonts\segoeuib.ttf'

def pff2(size):
    f=ImageFont.truetype(fontpath,size)
    asc,desc=f.getmetrics()
    glyphs=[]
    maxw=0;maxh=0
    for cp in range(32,127):
        c=chr(cp)
        x0,y0,x1,y1=f.getbbox(c,anchor='ls')
        w=max(0,x1-x0); h=max(0,y1-y0)
        maxw=max(maxw,w);maxh=max(maxh,h)
        im=Image.new('1',(max(1,w),max(1,h)))
        ImageDraw.Draw(im).text((-x0,-y0),c,font=f,fill=1,anchor='ls')
        bits=bytearray((w*h+7)//8)
        for y in range(h):
            for x in range(w):
                if im.getpixel((x,y)):
                    k=y*w+x;bits[k//8]|=1<<(7-k%8)
        data=struct.pack('>HHhhh',w,h,x0,-y1,round(f.getlength(c)))+bits
        glyphs.append((cp,data))
    def sec(tag,b):return tag.encode()+struct.pack('>I',len(b))+b
    def st(tag,s):return sec(tag,s.encode()+b'\0')
    header=sec('FILE',b'PFF2')+st('NAME',f'TriBoot Regular {size}')+st('FAMI','TriBoot')+st('WEIG','normal')+st('SLAN','normal')
    for tag,v in [('PTSZ',size),('MAXW',maxw),('MAXH',maxh),('ASCE',asc),('DESC',desc)]:
        header+=sec(tag,struct.pack('>H',v))
    off=len(header)+8+len(glyphs)*9+8
    index=b'';payload=b''
    for cp,data in glyphs:
        index+=struct.pack('>IBI',cp,0,off)
        payload+=data;off+=len(data)
    out=header+sec('CHIX',index)+b'DATA'+b'\xff'*4+payload
    dest=assets/f'triboot{size}.pf2'
    dest.write_bytes(out)
    # Verify absolute offsets and each glyph record stays inside the file.
    pos=out.index(b'CHIX');length=struct.unpack('>I',out[pos+4:pos+8])[0]
    assert length==95*9
    for i in range(95):
        cp,flags,start=struct.unpack('>IBI',out[pos+8+i*9:pos+17+i*9])
        w,h,ox,oy,advance=struct.unpack('>HHhhh',out[start:start+10])
        assert start+10+(w*h+7)//8<=len(out)
    return dest
for size in [28,36]:pff2(size)

W,H=1920,1200
bg=Image.new('RGB',(W,H),(12,18,30));d=ImageDraw.Draw(bg)
for x in range(0,W,80):d.line((x,0,x,H),fill=(17,25,40))
for y in range(0,H,80):d.line((0,y,W,y),fill=(17,25,40))
d.rounded_rectangle((76,86,1844,1110),radius=38,fill=(17,26,43),outline=(41,57,78),width=2)
F=lambda s:ImageFont.truetype(fontpath,s)
B=lambda s:ImageFont.truetype(boldpath,s)
d.text((140,145),'MECHREVO  /  YAOSHI',font=B(28),fill='#55c5ff')
d.text((140,294),'CHOOSE YOUR',font=B(57),fill='#f0f5ff')
d.text((140,364),'SYSTEM',font=B(75),fill='#f0f5ff')
d.rounded_rectangle((144,478,225,484),radius=3,fill='#55c5ff')
d.text((144,535),'Windows  /  macOS  /  Ubuntu',font=F(30),fill='#a4b4cb')
d.text((144,600),'Windows starts automatically in 8 seconds.',font=F(25),fill='#a4b4cb')
d.text((144,646),'Use arrow keys, then press Enter.',font=F(25),fill='#a4b4cb')
d.text((144,925),'macOS launches through OpenCore.',font=F(23),fill='#7d91ac')
d.text((144,961),'Ubuntu: USB installer until installed.',font=F(23),fill='#7d91ac')
d.line((944,250,944,1000),fill='#29394e',width=2)
d.text((1020,308),'BOOT OPTIONS',font=B(26),fill='#7d91ac')
d.text((144,1050),'UEFI  /  Native Windows and Linux boot paths',font=F(22),fill='#697c96')
bg.save(assets/'background.png')

def icon(name,kind,color):
    im=Image.new('RGBA',(72,72));q=ImageDraw.Draw(im)
    if kind=='windows':
        for x in [10,39]:
            for y in [10,39]:q.rectangle((x,y,x+23,y+23),fill=color)
    elif kind=='mac':
        q.rounded_rectangle((7,8,65,64),radius=14,fill=color)
        q.line((37,12,33,47,43,47,43,60),fill='#152236',width=3)
        q.ellipse((20,26,24,32),fill='#152236');q.ellipse((49,26,53,32),fill='#152236')
        q.arc((18,34,55,53),0,180,fill='#152236',width=3)
    elif kind=='ubuntu':
        q.ellipse((8,8,64,64),outline=color,width=8)
        for x,y in [(61,36),(22,10),(22,62)]:
            q.ellipse((x-9,y-9,x+9,y+9),fill='#111a2b')
            q.ellipse((x-5,y-5,x+5,y+5),fill=color)
    else:
        q.rounded_rectangle((9,12,63,59),radius=5,outline=color,width=4)
        q.line((20,27,30,35,20,43),fill=color,width=4);q.line((37,44,51,44),fill=color,width=4)
    im.save(assets/'icons'/f'{name}.png')
icon('windows','windows','#55c5ff');icon('macos','mac','#d5e0ee');icon('ubuntu','ubuntu','#f47745');icon('firmware','fw','#ad96ed')
# A scalable nine-part highlight pixmap.
for suffix,sz in [('c',(64,64)),('n',(64,8)),('s',(64,8)),('e',(8,64)),('w',(8,64)),('nw',(8,8)),('ne',(8,8)),('sw',(8,8)),('se',(8,8))]:
    Image.new('RGB',sz,'#233b58').save(assets/f'select_{suffix}.png')
theme='''desktop-image: "background.png"
desktop-image-scale-method: "stretch"
title-text: ""
message-font: "TriBoot Regular 28"
terminal-font: "TriBoot Regular 28"
+ boot_menu {
 left = 52%
 top = 34%
 width = 42%
 height = 46%
 item_font = "TriBoot Regular 36"
 item_color = "#b6c6db"
 selected_item_color = "#ffffff"
 icon_width = 72
 icon_height = 72
 item_icon_space = 24
 item_height = 100
 item_padding = 14
 item_spacing = 12
 selected_item_pixmap_style = "select_*.png"
}
+ label {
 left = 53%
 top = 83%
 width = 40%
 height = 38
 id = "__timeout__"
 text = "Windows starts in %d seconds"
 color = "#55c5ff"
 font = "TriBoot Regular 28"
}
'''
(assets/'theme.txt').write_text(theme,encoding='utf-8',newline='\n')
start=old.index('if loadfont ');end=old.index('set menu_color_normal',start)
new=old[:start]+'''# Graphical theme; falls back to the ordinary menu if loading fails.
search --no-floppy --fs-uuid --set=esp 48D3-39D7
set root=$esp
set gfxmode=1920x1200,1280x800,auto
insmod all_video
insmod gfxterm
insmod gfxmenu
insmod png
if loadfont ($esp)/EFI/ubuntu/unicode.pf2 ; then
    loadfont ($esp)/EFI/ubuntu/theme/triboot28.pf2
    loadfont ($esp)/EFI/ubuntu/theme/triboot36.pf2
    terminal_output gfxterm
    set theme=($esp)/EFI/ubuntu/theme/theme.txt
    export theme
fi

'''+old[end:]
new=new.replace('menuentry "1. Windows 11" {','menuentry "1. Windows 11" --class windows {')
new=new.replace('menuentry "2. macOS (OpenCore)" {','menuentry "2. macOS (OpenCore)" --class macos {')
new=new.replace('menuentry "3. Ubuntu Linux (Installed / USB Installer)" {','menuentry "3. Ubuntu Linux" --class ubuntu {')
new=new.replace('menuentry "4. UEFI BIOS 固件设置" {','menuentry "4. UEFI Settings" --class firmware {')
assert 'set default=0' in new and 'set timeout=8' in new
assert new.count('{')==new.count('}')
cfg.write_text(new,encoding='utf-8',newline='\n')
# Conceptual preview, clearly labelled; this is not a captured firmware screen.
preview=bg.copy();v=ImageDraw.Draw(preview)
for idx,(label,ico) in enumerate([('1. Windows 11','windows'),('2. macOS (OpenCore)','macos'),('3. Ubuntu Linux','ubuntu'),('4. UEFI Settings','firmware')]):
    yy=408+idx*126
    if idx==0:v.rounded_rectangle((999,yy,1804,yy+118),radius=12,fill='#233b58')
    ii=Image.open(assets/'icons'/f'{ico}.png').convert('RGBA');preview.paste(ii,(1020,yy+23),ii)
    v.text((1125,yy+33),label,font=F(36),fill='#ffffff' if idx==0 else '#b6c6db')
v.text((1020,996),'Windows starts in 8 seconds',font=F(28),fill='#55c5ff')
v.text((140,1140),'DESIGN PREVIEW - boot appearance has not been tested on this PC',font=F(22),fill='#a4b4cb')
preview.save('Graphical_Boot_Menu_Preview.png')
report={'default':'Windows 11','order':['Windows 11','macOS via OpenCore','Ubuntu'], 'timeout':8,'theme':str(assets/'theme.txt'),'font_glyphs_verified':95,'boot_tested':False,'firmware_order_changed_this_step':False,'backup':str(backup.resolve())}
Path('graphical-boot-result.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report,indent=2))
