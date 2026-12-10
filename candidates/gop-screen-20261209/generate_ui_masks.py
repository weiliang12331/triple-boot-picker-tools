"""从微软雅黑生成 EFI 菜单中文状态、卡片标签和诊断字模。"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import hashlib
import itertools
import json

ROOT = Path(__file__).resolve().parent
FONT_PATH = Path(r'C:\Windows\Fonts\msyh.ttc')
OUTPUT = ROOT / 'src/ui_zh.h'
PREVIEW = ROOT / 'design-review/中文界面字模.png'
FONT_SHA256 = hashlib.sha256(FONT_PATH.read_bytes()).hexdigest()

STATUS = [
    '默认启动 · Windows', '默认启动 · macOS', '默认启动 · Ubuntu',
    '已设为默认 · Windows', '已设为默认 · macOS', '已设为默认 · Ubuntu',
    '保存失败，请重试', '仅可将系统设为默认', '当前固件不支持组合键',
]
# 系统产品名称保留官方写法，操作说明和工具标签使用中文。
LABELS = ['Windows', 'macOS', 'Ubuntu', 'FirPE', '工具', '安装/修复', '安全图形', '秒', '秒后自动启动']
ICON_LABEL = ['救援']
COUNTER = list('0123456789')
DEBUG = [
    '屏幕诊断 第一版', '按F2或Esc返回，倒计时已取消', '实际使用的图形接口',
    '关联方式：相同接口', '关联方式：设备路径控制器', '关联方式：同帧缓存接口',
    '关联方式：未知', '图形设备编号：', '类别与版本：', '设备地址：',
    '模式 宽/高/序号：', '像素格式/步长：', '显示器识别数据 宽/高：',
    '动画帧数：', '绘制耗时 最近/平均/最大：', '传送耗时 最近/平均/最大：',
    '提交区域 最近/最大：', '提交像素：', '单帧预算 16667 微秒·不支持同步',
    '未访问显卡寄存器', '未测量扫描线/面板刷新率', '左右切换后按F2记录耗时',
    '处理器计时不代表屏幕刷新率', '设备号未确认', '未知',
]


def encoded_masks(name, texts, font_size):
    font = ImageFont.truetype(str(FONT_PATH), font_size)
    result = [f'/* {name}: antialiased grayscale masks generated from Microsoft YaHei. */']
    metas = []
    samples = []
    for index, text in enumerate(texts):
        left, top, right, bottom = font.getbbox(text)
        width = max(2, ((right-left+3)//2)*2)
        height = 48 if font_size >= 40 else 40
        image = Image.new('L', (width, height))
        ImageDraw.Draw(image).text((1-left, (height-(bottom-top))//2-top), text, font=font, fill=255)
        runs = []
        for value, group in itertools.groupby(image.tobytes()):
            count = sum(1 for _ in group)
            while count:
                amount = min(count, 255)
                runs.extend((amount, value))
                count -= amount
        result.append(f'static const UINT8 {name.lower()}_runs_{index}[]={{'+','.join(map(str, runs))+'};')
        metas.append((width, height, index))
        samples.append((text, image.copy()))
    table = ','.join(f'{{{w},{h},sizeof({name.lower()}_runs_{i}),{name.lower()}_runs_{i}}}' for w,h,i in metas)
    result.append(f'static const TBUI_STATUS_MASK tbui_{name.lower()}[]={{'+table+'};')
    result.append(f'#define TBUI_{name}_COUNT {len(texts)}U')
    return result, samples


lines = [
    '/* Generated file; run generate_ui_masks.py to refresh the Chinese masks. */',
    '#ifndef TBUI_UI_ZH_H', '#define TBUI_UI_ZH_H', '#include "efi_min.h"',
    'typedef struct { UINT32 Width, Height, RunBytes; const UINT8 *Runs; } TBUI_STATUS_MASK;',
]
preview_rows = []
for name, texts, size in [('STATUS', STATUS, 32), ('LABEL', LABELS, 32), ('ICON_LABEL', ICON_LABEL, 28), ('COUNTER', COUNTER, 48), ('DEBUG', DEBUG, 32)]:
    block, images = encoded_masks(name, texts, size)
    lines.extend(block)
    preview_rows.extend((name, text, image) for text, image in images)
lines.append('#define tbui_status_masks tbui_status')
lines.append('#endif')
OUTPUT.write_text('\n'.join(lines)+'\n', encoding='utf-8', newline='\n')
PREVIEW.parent.mkdir(exist_ok=True)
canvas = Image.new('RGB', (1050, len(preview_rows)*42), (26, 31, 40))
draw = ImageDraw.Draw(canvas)
small = ImageFont.truetype(str(FONT_PATH), 18)
for i,(group,text,mask) in enumerate(preview_rows):
    y=i*42+2
    draw.text((8,y+8), f'{group}:', font=small, fill=(145,159,179))
    canvas.paste((220,227,237),(170,y+4,170+mask.width,y+4+mask.height),mask)
canvas.save(PREVIEW)
(ROOT/'design-review').mkdir(exist_ok=True)
report = {'font':'Microsoft YaHei','fontSHA256':FONT_SHA256,'statusTexts':STATUS,'carouselLabels':LABELS,'iconLabels':ICON_LABEL,'diagnosticLabels':DEBUG,'physicalUEFITest':False}
(ROOT/'design-review/ui-mask-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'结果':'已生成中文菜单/诊断字模','fontSHA256':FONT_SHA256,'status':len(STATUS),'labels':len(LABELS),'debugLabels':len(DEBUG),'preview':str(PREVIEW)},ensure_ascii=False))
