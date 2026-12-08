from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import hashlib, json, math, re, shutil, struct, zipfile
from datetime import datetime

root = Path(r'H:\EFI\ubuntu')
assets = root / 'theme'
config_path = root / 'grub.cfg'
helper_path = root / 'apply-triboot-order.sh'
config = config_path.read_text('utf-8')
helper = helper_path.read_text('utf-8')
regular = r'C:\Windows\Fonts\msyh.ttc'
bold = r'C:\Windows\Fonts\msyhbd.ttc'
font = lambda size: ImageFont.truetype(regular, size)
font_bold = lambda size: ImageFont.truetype(bold, size)
protected = [Path(r'H:\EFI\Microsoft\Boot\bootmgfw.efi'), Path(r'H:\EFI\OC\OpenCore.efi'), Path(r'H:\EFI\OC\config.plist')]
original_hashes = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in protected}
backup = Path('boot-menu-backups') / ('before-chinese-macos-' + datetime.now().strftime('%Y%m%d-%H%M%S') + '.zip')
backup.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(backup, 'w', zipfile.ZIP_DEFLATED) as z:
    for p in [config_path, helper_path] + sorted(assets.rglob('*')):
        if p.is_file():
            z.write(p, p.relative_to(root).as_posix())

labels = [
    ('1. Windows 11（默认）', 'windows'),
    ('2. macOS（黑苹果）', 'macos'),
    ('3. Ubuntu（安装 / 启动）', 'ubuntu'),
    ('4. 固件设置（UEFI）', 'firmware'),
]
translations = {
    '1. Windows 11': labels[0][0],
    '2. macOS (OpenCore)': labels[1][0],
    '3. Ubuntu Linux': labels[2][0],
    '4. UEFI Settings': labels[3][0],
}
for a, b in translations.items():
    config = config.replace('menuentry "' + a + '"', 'menuentry "' + b + '"')
    helper = helper.replace('menuentry "' + a + '"', 'menuentry "' + b + '"')

countdown = '%d 秒后自动启动 Windows'
text_samples = [x[0] for x in labels] + [countdown, config, 'Ubuntu 尚未安装，请插入安装 U 盘后重试。', '按方向键选择，按回车确认。↑↓', '启动系统 中文菜单 错误 默认 秒后自动启动 固件 设置 返回 取消']
codepoints = sorted(set(range(32, 127)) | {ord(c) for s in text_samples for c in s if ord(c) > 127})

# GRUB PFF2 bitmap fonts, with every Chinese glyph used by menu/timeout/error text.
def make_pff2(size):
    f = font(size)
    ascent, descent = f.getmetrics()
    records = []
    max_w = max_h = 0
    for cp in codepoints:
        c = chr(cp)
        x0, y0, x1, y1 = f.getbbox(c, anchor='ls')
        w, h = max(0, x1-x0), max(0, y1-y0)
        max_w, max_h = max(max_w, w), max(max_h, h)
        glyph = Image.new('1', (max(1,w), max(1,h)))
        ImageDraw.Draw(glyph).text((-x0, -y0), c, font=f, fill=1, anchor='ls')
        packed = bytearray((w*h+7)//8)
        for y in range(h):
            for x in range(w):
                if glyph.getpixel((x,y)):
                    n = y*w+x
                    packed[n//8] |= 1 << (7-n%8)
        records.append((cp, struct.pack('>HHhhh', w, h, x0, -y1, round(f.getlength(c))) + packed))
    def section(tag, payload):
        return tag.encode('ascii') + struct.pack('>I', len(payload)) + payload
    def string(tag, value):
        return section(tag, value.encode('ascii') + b'\0')
    header = section('FILE', b'PFF2') + string('NAME', f'TriBootZH Regular {size}')
    header += string('FAMI','TriBootZH') + string('WEIG','normal') + string('SLAN','normal')
    for tag, value in [('PTSZ',size),('MAXW',max_w),('MAXH',max_h),('ASCE',ascent),('DESC',descent)]:
        header += section(tag, struct.pack('>H',value))
    offset = len(header) + 8 + len(records)*9 + 8
    indices, data = bytearray(), bytearray()
    for cp, record in records:
        indices.extend(struct.pack('>IBI',cp,0,offset))
        data.extend(record)
        offset += len(record)
    binary = header + section('CHIX',indices) + b'DATA\xff\xff\xff\xff' + data
    pos = binary.index(b'CHIX')
    verified = set()
    for i in range(len(records)):
        cp, flags, start = struct.unpack('>IBI',binary[pos+8+i*9:pos+17+i*9])
        w,h,ox,oy,advance = struct.unpack('>HHhhh',binary[start:start+10])
        assert start+10+(w*h+7)//8 <= len(binary)
        verified.add(cp)
    assert set(codepoints) == verified
    (assets / f'triboot{size}.pf2').write_bytes(binary)
for size in [28,36]:
    make_pff2(size)

# Soft macOS-style wallpaper with a frosted menu panel, rendered to the actual GRUB asset.
W,H = 1920,1200
bg = Image.new('RGB',(W,H),'#e8effa')
cloud = Image.new('RGBA',(W,H))
c = ImageDraw.Draw(cloud)
c.ellipse((-550,-420,1020,1040), fill=(123,176,255,200))
c.ellipse((780,-450,2310,1120), fill=(177,157,249,186))
c.ellipse((420,540,2340,1890), fill=(251,197,227,190))
c.ellipse((-120,660,1100,1600), fill=(204,236,255,180))
bg = Image.alpha_composite(bg.convert('RGBA'),cloud.filter(ImageFilter.GaussianBlur(130)))
shadow = Image.new('RGBA',(W,H))
ImageDraw.Draw(shadow).rounded_rectangle((980,190,1800,1050),radius=42,fill=(53,64,112,48))
bg = Image.alpha_composite(bg,shadow.filter(ImageFilter.GaussianBlur(28)))
panel = Image.new('RGBA',(W,H))
p = ImageDraw.Draw(panel)
p.rounded_rectangle((970,175,1790,1035),radius=40,fill=(255,255,255,190),outline=(255,255,255,230),width=2)
bg = Image.alpha_composite(bg,panel).convert('RGB')
d = ImageDraw.Draw(bg)
d.text((144,123),'机械革命 · 耀世',font=font_bold(27),fill='#4a6389')
d.text((144,309),'选择启动系统',font=font_bold(69),fill='#203353')
d.text((148,420),'Windows  /  macOS  /  Ubuntu',font=font(29),fill='#566985')
d.rounded_rectangle((149,503,229,509),radius=3,fill='#087eff')
d.text((148,558),'默认进入 Windows',font=font_bold(29),fill='#344d70')
d.text((148,617),'按 ↑ ↓ 方向键选择，回车键确认。',font=font(25),fill='#5d7090')
d.text((148,663),'不操作时，倒计时结束后自动启动。',font=font(25),fill='#5d7090')
d.text((148,917),'macOS 通过 OpenCore 引导。',font=font(24),fill='#647a99')
d.text((148,959),'Ubuntu 未安装时，请插入安装 U 盘。',font=font(24),fill='#647a99')
d.text((1045,246),'启动菜单',font=font_bold(31),fill='#3a526f')
d.text((148,1100),'三个系统 · 独立引导 · 自由选择',font=font(24),fill='#637b9c')
bg.save(assets/'background.png')

# Squircle icons; keep original class filenames so selection logic is unchanged.
for name, color in [('windows','#1489ef'),('macos','#5ba9f6'),('ubuntu','#ee713f'),('firmware','#8e90a6')]:
    im = Image.new('RGBA',(72,72))
    q = ImageDraw.Draw(im)
    q.rounded_rectangle((2,2,70,70),radius=17,fill=color,outline=(255,255,255,170),width=1)
    if name == 'windows':
        for x in [17,38]:
            for y in [17,38]:q.rectangle((x,y,x+17,y+17),fill='white')
    elif name == 'macos':
        q.rounded_rectangle((8,8,64,64),radius=13,fill='#e9f5ff')
        q.rectangle((8,22,35,51),fill='#78c7ff')
        q.line((36,13,30,44,39,44,39,59),fill='#254663',width=3)
        q.ellipse((20,25,23,31),fill='#254663');q.ellipse((49,25,52,31),fill='#254663')
        q.arc((19,33,54,53),0,180,fill='#254663',width=3)
    elif name == 'ubuntu':
        q.ellipse((17,17,55,55),outline='white',width=5)
        for x,y in [(56,36),(25,17),(25,55)]:
            q.ellipse((x-7,y-7,x+7,y+7),fill=color)
            q.ellipse((x-4,y-4,x+4,y+4),fill='white')
    else:
        q.rounded_rectangle((17,17,55,55),radius=7,outline='white',width=3)
        for n in [24,36,48]:
            q.line((n,10,n,17),fill='white',width=3);q.line((n,55,n,62),fill='white',width=3)
            q.line((10,n,17,n),fill='white',width=3);q.line((55,n,62,n),fill='white',width=3)
    im.save(assets/'icons'/f'{name}.png')

# Nine-slice highlight: transparent rounded corners, solid macOS blue interior.
selected = Image.new('RGBA',(96,96))
ImageDraw.Draw(selected).rounded_rectangle((0,0,95,95),radius=16,fill='#087eff')
for name, box in {
    'nw':(0,0,20,20),'n':(20,0,76,20),'ne':(76,0,96,20),
    'w':(0,20,20,76),'c':(20,20,76,76),'e':(76,20,96,76),
    'sw':(0,76,20,96),'s':(20,76,76,96),'se':(76,76,96,96)
}.items():selected.crop(box).save(assets/f'select_{name}.png')

theme = '''desktop-image: "background.png"
desktop-image-scale-method: "stretch"
title-text: ""
message-font: "TriBootZH Regular 28"
terminal-font: "TriBootZH Regular 28"
+ boot_menu {
 left = 53%
 top = 30%
 width = 38%
 height = 45%
 item_font = "TriBootZH Regular 36"
 item_color = "#344d70"
 selected_item_color = "#ffffff"
 icon_width = 72
 icon_height = 72
 item_icon_space = 24
 item_height = 100
 item_padding = 14
 item_spacing = 20
 selected_item_pixmap_style = "select_*.png"
}
+ label {
 left = 55%
 top = 78%
 width = 36%
 height = 44
 id = "__timeout__"
 text = "%d 秒后自动启动 Windows"
 color = "#087eff"
 font = "TriBootZH Regular 28"
}
'''
assert 'set default=0' in config and 'set timeout=8' in config
assert config.count('{')==config.count('}')
assert all('menuentry "'+s+'"' in config for s,_ in labels)
(assets/'theme.txt').write_text(theme,encoding='utf-8',newline='\n')
config_path.write_text(config,encoding='utf-8',newline='\n')
helper_path.write_text(helper,encoding='utf-8',newline='\n')
assert original_hashes == {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in protected}
assert config_path.read_text('utf-8')==config
assert (assets/'theme.txt').read_text('utf-8')==theme

preview=bg.copy();v=ImageDraw.Draw(preview)
for i,(label,name) in enumerate(labels):
    y=360+i*128
    if i==0:v.rounded_rectangle((1017,y,1747,y+120),radius=16,fill='#087eff')
    icon=Image.open(assets/'icons'/f'{name}.png').convert('RGBA')
    preview.paste(icon,(1031,y+24),icon)
    assert v.textlength(label,font=font(36))<620
    v.text((1127,y+34),label,font=font(36),fill='#ffffff' if i==0 else '#344d70')
v.text((1056,936),'8 秒后自动启动 Windows',font=font(28),fill='#087eff')
v.text((1030,1087),'中文界面效果示意，尚未重启验证。',font=font(22),fill='#627b9b')
preview_path=Path('Graphical_Boot_Menu_Preview_ZH.png')
preview.save(preview_path)
report={'menu_language':'简体中文','style':'macOS 浅色渐变与圆角卡片','default':'Windows 11','order':[s for s,_ in labels],'timeout_seconds':8,'font_glyphs_verified':len(codepoints),'firmware_modified':False,'windows_and_opencore_unchanged':True,'boot_tested':False,'backup':str(backup.resolve()),'preview':str(preview_path.resolve())}
Path('graphical-boot-zh-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
