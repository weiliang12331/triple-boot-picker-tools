"""重新生成中文/RLE 字模；默认路径相对本脚本，不复制或分发字体文件。

用法（Python 3 + Pillow；必须使用 -B -X utf8）：
  python -B -X utf8 generate_ui_masks.py
  python -B -X utf8 generate_ui_masks.py --check
所有输出均限制在当前候选目录。--check 在内存重建并核对成品，不写文件。
"""
from __future__ import annotations

import sys
sys.dont_write_bytecode = True

import argparse
from dataclasses import dataclass
import hashlib
from io import BytesIO
import itertools
import json
import math
import os
from pathlib import Path
import re

from PIL import Image, ImageDraw, ImageFont, __version__ as pillow_version

ROOT = Path(__file__).resolve().parent
FONT_SHA256 = 'd79c55e68b1131eea0cc1c47be4f572d964f28c682e143db2ad09c1e4cb07a3f'
STATUS = [
    '默认启动 · Windows', '默认启动 · macOS', '默认启动 · Ubuntu',
    '已设为默认 · Windows', '已设为默认 · macOS', '已设为默认 · Ubuntu',
    '保存失败，请重试', '仅可将系统设为默认', '当前固件不支持组合键',
]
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
GROUPS = [('status', STATUS), ('label', LABELS), ('icon_label', ICON_LABEL),
          ('counter', COUNTER), ('debug', DEBUG)]


@dataclass
class Mask:
    group: str
    index: int
    text: str
    font_size: int
    baseline: int
    image: Image.Image
    runs: bytes
    font_bbox: tuple[int, int, int, int]
    advance: float

    @property
    def symbol(self):
        return f'{self.group}_runs_{self.index}'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rooted(path):
    return (ROOT / path).resolve() if not path.is_absolute() else path.resolve()


def output_path(path):
    result = rooted(path)
    if not result.is_relative_to(ROOT):
        raise ValueError(f'输出必须位于当前候选目录：{result}')
    return result


def relative(path):
    return Path(os.path.relpath(path, ROOT)).as_posix()


def encode_rle(raw):
    runs = bytearray()
    for value, group in itertools.groupby(raw):
        remaining = sum(1 for _ in group)
        while remaining:
            count = min(255, remaining)
            runs.extend((count, value))
            remaining -= count
    return bytes(runs)


def decode_rle(runs, pixels):
    if len(runs) % 2:
        raise ValueError('RLE 包含未配对的 count/alpha')
    decoded = bytearray()
    for i in range(0, len(runs), 2):
        count, alpha = runs[i:i + 2]
        if not count or count > pixels - len(decoded):
            raise ValueError('RLE count 为零或超过目标像素数')
        decoded.extend(bytes((alpha,)) * count)
    if len(decoded) != pixels:
        raise ValueError('RLE 解码长度与 width*height 不符')
    return bytes(decoded)


def parse_header(header):
    """独立读取写入 C 头文件的全部数组和元数据，并严格解码。"""
    arrays = {}
    pattern = r'static const UINT8 (\w+)\[\]\s*=\s*\{([^}]+)\};'
    for name, body in re.findall(pattern, header, flags=re.S):
        values = [int(value) for value in body.split(',') if value.strip()]
        if name in arrays or any(not 0 <= value <= 255 for value in values):
            raise ValueError(f'重复数组或非 UINT8 数值：{name}')
        arrays[name] = bytes(values)
    result = {}
    metadata = r'\{(\d+),(\d+),sizeof\((\w+)\),(\w+)\}'
    for w, h, sizeof_name, name in re.findall(metadata, header):
        if sizeof_name != name or name not in arrays or name in result:
            raise ValueError(f'C 元数据引用无效：{name}')
        width, height = int(w), int(h)
        result[name] = (width, height, decode_rle(arrays[name], width * height))
    if set(arrays) != set(result):
        raise ValueError('并非所有 C 数组都具有唯一有效的元数据')
    return result


def even(value):
    return max(2, (int(math.ceil(value)) + 1) // 2 * 2)


def legacy_mask(font, text, height=40):
    """沿用旧版非倒计时字模的精确像素布局及字号。"""
    left, top, right, bottom = font.getbbox(text)
    width = max(2, ((right - left + 3) // 2) * 2)
    image = Image.new('L', (width, height))
    y = (height - (bottom - top)) // 2 - top
    ImageDraw.Draw(image).text((1 - left, y), text, font=font, fill=255)
    return image, y + font.getmetrics()[0]


def baseline_mask(font, text, height, baseline, cell_width=None):
    """固定 baseline，仅水平按实际墨迹居中；不逐字符串上下居中。"""
    left, top, right, bottom = font.getbbox(text, anchor='ls')
    if baseline + top < 0 or baseline + bottom > height:
        raise ValueError(f'字模会被垂直裁切：{text!r}, baseline={baseline}, bbox={(left, top, right, bottom)}')
    pad = 8
    scratch = Image.new('L', (max(2, right - left) + pad * 2, height + pad * 2))
    ImageDraw.Draw(scratch).text((pad - left, pad + baseline), text,
                                 font=font, fill=255, anchor='ls')
    bbox = scratch.getbbox()
    if bbox is None:
        raise ValueError(f'没有墨迹的字模：{text!r}')
    ink = scratch.crop(bbox)
    width = cell_width if cell_width is not None else even(ink.width + 2)
    if ink.width > width:
        raise ValueError(f'字模超过固定 cell 宽：{text!r}, ink={ink.width}, cell={width}')
    image = Image.new('L', (width, height))
    image.paste(ink, ((width - ink.width) // 2, bbox[1] - pad))
    result_bbox = image.getbbox()
    if not result_bbox or abs(result_bbox[0] - (width - result_bbox[2])) > 1:
        raise ValueError(f'字模未在 cell 中居中：{text!r}')
    return image


def generate_masks(args):
    fonts = {}
    masks = []
    for group, texts in GROUPS:
        for index, text in enumerate(texts):
            countdown = group == 'counter' or (group == 'label' and index == 8)
            size = args.countdown_font_size if countdown else {
                'status': args.status_font_size, 'label': args.label_font_size,
                'icon_label': args.icon_font_size, 'debug': args.debug_font_size,
            }.get(group, args.countdown_font_size)
            if size not in fonts:
                fonts[size] = ImageFont.truetype(str(args.font), size, index=args.font_index)
            font = fonts[size]
            if countdown:
                image = baseline_mask(font, text, args.countdown_height,
                                      args.countdown_baseline,
                                      args.digit_cell_width if group == 'counter' else None)
                baseline = args.countdown_baseline
            else:
                image, baseline = legacy_mask(font, text)
            runs = encode_rle(image.tobytes())
            if decode_rle(runs, image.width * image.height) != image.tobytes():
                raise ValueError(f'RLE 往返不一致：{group}[{index}]')
            masks.append(Mask(group, index, text, size, baseline, image, runs,
                              font.getbbox(text, anchor='ls'), float(font.getlength(text))))
    return masks, fonts


def c_header(masks, args, font_sha):
    lines = [
        '/* Generated by generate_ui_masks.py; do not hand-edit mask arrays. */',
        '/* Countdown: raw dimensions / 2 logical, then multiplied by display scale. */',
        '#ifndef TBUI_UI_ZH_H', '#define TBUI_UI_ZH_H', '#include "efi_min.h"',
        'typedef struct { UINT32 Width, Height, RunBytes; const UINT8 *Runs; } TBUI_STATUS_MASK;',
        f'#define TBUI_FONT_SHA256 "{font_sha}"',
        f'#define TBUI_COUNTDOWN_RAW_FONT_PX {args.countdown_font_size}U',
        f'#define TBUI_COUNTDOWN_RAW_HEIGHT {args.countdown_height}U',
        f'#define TBUI_COUNTDOWN_RAW_BASELINE {args.countdown_baseline}U',
        f'#define TBUI_COUNTER_RAW_CELL_WIDTH {args.digit_cell_width}U',
        f'#define TBUI_COUNTER_PREFIX_DIGITS {args.prefix_digits}U',
        f'#define TBUI_COUNTER_RAW_PREFIX_WIDTH {args.digit_cell_width * args.prefix_digits}U',
        f'#define TBUI_STATUS_RAW_FONT_PX {args.status_font_size}U',
        f'#define TBUI_LABEL_RAW_FONT_PX {args.label_font_size}U',
        f'#define TBUI_DEBUG_RAW_FONT_PX {args.debug_font_size}U',
    ]
    for group, texts in GROUPS:
        group_masks = [mask for mask in masks if mask.group == group]
        lines.append(f'/* {group.upper()}: antialiased Microsoft YaHei masks. */')
        for mask in group_masks:
            lines.append(f'/* [{mask.index}] {mask.text}; raw font={mask.font_size}px, baseline={mask.baseline}. */')
            lines.append(f'static const UINT8 {mask.symbol}[]={{')
            for start in range(0, len(mask.runs), args.numbers_per_line):
                lines.append('    ' + ','.join(map(str, mask.runs[start:start + args.numbers_per_line])) + ',')
            lines.append('};')
        lines.append(f'static const TBUI_STATUS_MASK tbui_{group}[]={{')
        for mask in group_masks:
            lines.append(f'    {{{mask.image.width},{mask.image.height},sizeof({mask.symbol}),{mask.symbol}}},')
        lines.append('};')
        lines.append(f'#define TBUI_{group.upper()}_COUNT {len(texts)}U')
    lines.extend(('#define tbui_status_masks tbui_status', '#endif', ''))
    return '\n'.join(lines)


def png(image):
    buffer = BytesIO()
    image.save(buffer, format='PNG')
    return buffer.getvalue()


def previews(masks, args):
    small = ImageFont.truetype(str(args.font), 16, index=args.font_index)
    width = max(1050, max(mask.image.width for mask in masks) + 245)
    row_height = 46
    overview = Image.new('RGB', (width, row_height * (len(masks) + 2)), (26, 31, 40))
    draw = ImageDraw.Draw(overview)
    draw.text((8, 8), 'SMOOTH UI 字模：RLE 解码原尺寸；非实机截图', font=small, fill=(220, 227, 237))
    draw.text((8, 32), f'倒计时 {args.countdown_font_size}raw px / cell {args.digit_cell_width}raw / '
              f'height {args.countdown_height}raw / baseline {args.countdown_baseline}',
              font=small, fill=(145, 159, 179))
    atlas_width = max(mask.image.width for mask in masks) + 8
    atlas = Image.new('L', (atlas_width, sum(mask.image.height + 8 for mask in masks)))
    atlas_rects = {}
    atlas_y = 4
    for row, mask in enumerate(masks, 2):
        y = row * row_height
        draw.text((8, y + 5), f'{mask.group}[{mask.index}] {mask.font_size}px {mask.image.width}×{mask.image.height}',
                  font=small, fill=(145, 159, 179))
        decoded = Image.frombytes('L', mask.image.size,
                                  decode_rle(mask.runs, mask.image.width * mask.image.height))
        overview.paste((220, 227, 237), (240, y, 240 + decoded.width, y + decoded.height), decoded)
        atlas.paste(decoded, (4, atlas_y))
        atlas_rects[mask.symbol] = [4, atlas_y, decoded.width, decoded.height]
        atlas_y += decoded.height + 8
    counters = [mask.image for mask in masks if mask.group == 'counter']
    strip = Image.new('L', (args.digit_cell_width * 10, args.countdown_height))
    for index, image in enumerate(counters):
        strip.paste(image, (index * args.digit_cell_width, 0))
    suffix = next(mask.image for mask in masks if mask.group == 'label' and mask.index == 8)
    seconds_values = (15, 14, 10, 9, 8, 1)
    countdown_row_height = args.countdown_height * 3 + 16
    countdown_review_width = max(1050, 400 + (args.digit_cell_width * args.prefix_digits + 8 + suffix.width) * 3)
    count_review = Image.new('RGB', (countdown_review_width, 92 + len(seconds_values) * countdown_row_height),
                             (26, 31, 40))
    draw = ImageDraw.Draw(count_review)
    draw.text((10, 10), '倒计时字模：原尺寸对应 2560×1600 scale=2；非实机截图',
              font=small, fill=(220, 227, 237))
    draw.text((10, 36), '数字区固定两个 cell；绿色基线；右侧为 3 倍最近邻审阅图',
              font=small, fill=(145, 159, 179))
    prefix = args.digit_cell_width * args.prefix_digits
    gap_raw = 8
    for row, seconds in enumerate(seconds_values):
        y = 96 + row * countdown_row_height
        line = Image.new('L', (prefix + gap_raw + suffix.width, args.countdown_height))
        digits = str(seconds).rjust(args.prefix_digits)
        for index, digit in enumerate(digits):
            if digit != ' ':
                line.paste(counters[int(digit)], (index * args.digit_cell_width, 0))
        line.paste(suffix, (prefix + gap_raw, 0))
        draw.text((10, y), f'{seconds:02d} / {prefix}raw', font=small, fill=(145, 159, 179))
        for x in (160, 160 + args.digit_cell_width, 160 + prefix):
            draw.line((x, y, x, y + args.countdown_height - 1), fill=(66, 79, 96))
        draw.line((160, y + args.countdown_baseline, 160 + line.width, y + args.countdown_baseline),
                  fill=(61, 130, 105))
        count_review.paste((220, 227, 237), (160, y, 160 + line.width, y + line.height), line)
        enlarged = line.resize((line.width * 3, line.height * 3), Image.Resampling.NEAREST)
        # 审阅图只放大显示；生成的 raw 字模没有缩放或重采样。
        count_review.paste((220, 227, 237), (380, y - 16, 380 + enlarged.width, y - 16 + enlarged.height), enlarged)
    return {
        'ui-mask-overview.png': png(overview), 'ui-mask-atlas.png': png(atlas),
        'ui-mask-counter.png': png(strip), 'ui-mask-suffix.png': png(suffix),
        'ui-mask-countdown.png': png(count_review),
    }, atlas_rects


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--font', type=Path, default=Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts/msyh.ttc')
    parser.add_argument('--font-sha256', default=FONT_SHA256)
    parser.add_argument('--font-index', type=int, default=0)
    parser.add_argument('--reference-header', type=Path, default=Path('../gear-align-20261211/src/ui_zh.h'))
    parser.add_argument('--output', type=Path, default=Path('src/ui_zh.h'))
    parser.add_argument('--review-dir', type=Path, default=Path('design-review'))
    parser.add_argument('--report', type=Path, default=Path('design-review/ui-mask-report.json'))
    parser.add_argument('--countdown-font-size', type=int, default=24)
    parser.add_argument('--countdown-height', type=int, default=32)
    parser.add_argument('--countdown-baseline', type=int, default=25)
    parser.add_argument('--digit-cell-width', type=int, default=16)
    parser.add_argument('--prefix-digits', type=int, choices=(2,), default=2)
    parser.add_argument('--status-font-size', type=int, choices=(32,), default=32)
    parser.add_argument('--label-font-size', type=int, choices=(32,), default=32)
    parser.add_argument('--icon-font-size', type=int, choices=(28,), default=28)
    parser.add_argument('--debug-font-size', type=int, choices=(32,), default=32)
    parser.add_argument('--numbers-per-line', type=int, choices=range(16, 33), default=24)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    if not sys.flags.dont_write_bytecode or not sys.flags.utf8_mode:
        parser.error('请使用 python -B -X utf8 运行，避免缓存并固定 UTF-8 模式')
    if not (1 <= args.countdown_font_size <= 96 and 2 <= args.countdown_height <= 128
            and args.countdown_height % 2 == 0 and 0 <= args.countdown_baseline < args.countdown_height
            and 2 <= args.digit_cell_width <= 128 and args.digit_cell_width % 2 == 0):
        parser.error('倒计时字号/高度/基线/cellWidth 参数不在有效范围')
    args.font = rooted(args.font)
    args.reference_header = rooted(args.reference_header)
    args.output = output_path(args.output)
    args.review_dir = output_path(args.review_dir)
    args.report = output_path(args.report)
    if args.output == args.reference_header or args.output == args.font:
        parser.error('输出不能覆盖只读字体或旧版头文件')
    font_sha = sha(args.font.read_bytes())
    if font_sha != args.font_sha256.lower():
        raise ValueError(f'字体 SHA256 不符：{font_sha}')
    reference_bytes = args.reference_header.read_bytes()
    reference = parse_header(reference_bytes.decode('utf-8'))
    masks, fonts = generate_masks(args)
    header = c_header(masks, args, font_sha)
    decoded_header = parse_header(header)
    if len(decoded_header) != 54 or len(DEBUG) != 25 or '不支持同步' not in DEBUG[18]:
        raise ValueError('状态/标签/诊断数量或同步语义不符')
    unchanged = []
    metadata = []
    for mask in masks:
        expected = (mask.image.width, mask.image.height, mask.image.tobytes())
        if decoded_header.get(mask.symbol) != expected:
            raise ValueError(f'写入头文件后 RLE 往返不符：{mask.symbol}')
        is_countdown = mask.group == 'counter' or (mask.group == 'label' and mask.index == 8)
        matches = reference.get(mask.symbol) == expected
        if not is_countdown:
            if not matches:
                raise ValueError(f'非倒计时字模必须逐像素保留旧版：{mask.symbol}')
            unchanged.append(mask.symbol)
        metadata.append({
            'group': mask.group, 'index': mask.index, 'text': mask.text,
            'fontSizeRawPx': mask.font_size, 'widthRaw': mask.image.width,
            'heightRaw': mask.image.height, 'baselineRawY': mask.baseline,
            'fontBBoxAtBaseline': list(mask.font_bbox), 'advanceRaw': mask.advance,
            'alphaBBox': list(mask.image.getbbox()), 'rleBytes': len(mask.runs),
            'pixelSHA256': sha(mask.image.tobytes()), 'rleSHA256': sha(mask.runs),
            'rleRoundtripPassed': True, 'headerRoundtripPassed': True,
            'pixelsEqualToReference': matches,
        })
    counter = [mask for mask in masks if mask.group == 'counter']
    suffix = next(mask for mask in masks if mask.group == 'label' and mask.index == 8)
    if any(mask.image.size != (args.digit_cell_width, args.countdown_height) for mask in counter):
        raise ValueError('数字的 cellWidth/height 不统一')
    if any(mask.baseline != suffix.baseline or mask.font_size != suffix.font_size for mask in counter):
        raise ValueError('数字与后缀的字号/基线不统一')
    images, atlas_rects = previews(masks, args)
    for item, mask in zip(metadata, masks):
        item['atlasRectXYWH'] = atlas_rects[mask.symbol]
    all_outputs = {args.output: header.encode('utf-8')}
    all_outputs.update((args.review_dir / name, data) for name, data in images.items())
    report = {
        'status': 'UI_MASKS_GENERATED_AND_VERIFIED', 'generator': 'generate_ui_masks.py',
        'generatorSHA256': sha(Path(__file__).read_bytes()),
        'font': 'Microsoft YaHei / 微软雅黑', 'fontFile': args.font.name,
        'fontSHA256': font_sha, 'fontIndex': args.font_index, 'fontFileCopied': False,
        'runtime': {'python': sys.version.split()[0], 'pillow': pillow_version,
                    'dontWriteBytecode': bool(sys.flags.dont_write_bytecode), 'utf8Mode': sys.flags.utf8_mode},
        'referenceHeader': relative(args.reference_header), 'referenceHeaderSHA256': sha(reference_bytes),
        'statusTexts': STATUS, 'carouselLabels': LABELS, 'iconLabels': ICON_LABEL,
        'diagnosticLabels': DEBUG, 'statusCount': len(STATUS), 'labelCount': len(LABELS),
        'counterCount': len(COUNTER), 'debugCount': len(DEBUG),
        'fontSizesRawPx': {'status': args.status_font_size, 'label0Through7': args.label_font_size,
                           'legacyUnusedIconLabel': args.icon_font_size, 'debug': args.debug_font_size,
                           'label8AndCounter': args.countdown_font_size},
        'countdown': {
            'suffixText': LABELS[8], 'fontSizeRawPx': args.countdown_font_size,
            'commonRawHeight': args.countdown_height, 'commonBaselineRawY': args.countdown_baseline,
            'cellWidthRaw': args.digit_cell_width, 'cellCount': args.prefix_digits,
            'fixedPrefixWidthRaw': args.digit_cell_width * args.prefix_digits,
            'allDigitsSameDimensions': True, 'allDigitsInkHorizontallyCentered': True,
            'fontMetrics': dict(zip(('ascent', 'descent'), fonts[args.countdown_font_size].getmetrics())),
            'renderingContract': 'build_mask_surface: scaled(rawWidth / 2), scaled(rawHeight / 2)',
            'display2560x1600Scale2': {'fontPx': args.countdown_font_size,
                                      'cellWidthPx': args.digit_cell_width,
                                      'heightPx': args.countdown_height},
            'integration': '绘制层固定预留两个 digit cell，suffix 同 y；本脚本不修改 picker.c。',
        },
        'checks': {'rleArrayCount': len(masks), 'allRleRoundtripsPassed': True,
                   'allHeaderRoundtripsPassed': True, 'allLegacyMasksDecoded': len(reference) == 54,
                   'unchangedNonCountdownCount': len(unchanged), 'unchangedNonCountdownMasks': unchanged,
                   'allNonCountdownPixelsEqualToReference': True,
                   'debugHas25EntriesAndUnsupportedSyncMeaning': True,
                   'referenceUnchanged': sha(args.reference_header.read_bytes()) == sha(reference_bytes),
                   'fontUnchanged': sha(args.font.read_bytes()) == font_sha},
        'header': {'path': relative(args.output), 'sha256': sha(header.encode('utf-8')),
                   'bytes': len(header.encode('utf-8')), 'numbersPerLine': args.numbers_per_line,
                   'maxLineChars': max(map(len, header.splitlines()))},
        'masks': metadata,
        'outputs': {relative(path): {'sha256': sha(data), 'bytes': len(data)}
                    for path, data in all_outputs.items()},
        'cleanup': {'deletedFiles': 0, 'freedBytes': 0,
                    'note': '检查后无可删除项；仅保留脚本、生成头文件、字模审阅图和核验报告。'},
        'git': '按委派要求未提交/推送；由主代理统一集成。',
        'usbWritten': False, 'compiled': False, 'qemuRun': False, 'physicalUEFITest': False,
    }
    if not report['checks']['referenceUnchanged'] or not report['checks']['fontUnchanged']:
        raise ValueError('只读输入在生成过程中发生变化')
    all_outputs[args.report] = (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    for path, data in all_outputs.items():
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                raise ValueError(f'成品缺失或与重建结果不符：{relative(path)}')
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            if path.read_bytes() != data:
                raise ValueError(f'成品读回不符：{relative(path)}')
    print(json.dumps({'结果': '字模重建核验通过' if args.check else '字模已重新生成并读回核验',
                      'fontSHA256': font_sha, 'headerSHA256': report['header']['sha256'],
                      'rleArrays': len(masks), 'unchangedNonCountdown': len(unchanged),
                      'countdownRawFontPx': args.countdown_font_size, 'cellWidthRaw': args.digit_cell_width,
                      'baselineRawY': args.countdown_baseline, 'report': relative(args.report)}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
