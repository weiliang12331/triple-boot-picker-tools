"""从只读稳定基线生成 TBUI0001 素材，仅替换 id13..16 的 raw RGBA。

用法（必须使用 -B -X utf8）：
  python -B -X utf8 pack_assets.py --source-zip PATH_TO_USER_ZIP
  python -B -X utf8 pack_assets.py --check
输入/输出默认相对本脚本。PNG 只读取，不绘制、不缩放、不转换颜色模式。
--source-zip 可额外验证原 ZIP 与拷入 PNG 逐字节相同；不解包或复制 ZIP。
--check 仅重建并核对已有素材及报告，不修改任何文件。
"""
from __future__ import annotations

import sys
sys.dont_write_bytecode = True

import argparse
from dataclasses import dataclass
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import struct
import zipfile

from PIL import Image, __version__ as pillow_version

ROOT = Path(__file__).resolve().parent
MAGIC = b'TBUI0001'
RECORD_COUNT = 10
TABLE_END = 16 + RECORD_COUNT * 20
ASSET_LIMIT = 16 * 1024 * 1024
BASELINE_SHA256 = '87ee4c5a69d2eeb578fc5bf62fd84afe3cea16eb9c90b50b83a414c21b5734f0'
ARCHIVE_SHA256 = '7adb04ffbe58d353015c7fa1e912e47b93202a1ab3ffca172637ec006e75a6d0'
EXPECTED_IDS = (1, 2, 3, 10, 11, 12, 13, 14, 15, 16)
DIMENSIONS = {1: (1280, 800), 2: (360, 512), 3: (768, 128),
              **{ident: (384, 448) for ident in range(10, 17)}}
REPLACEMENTS = {
    13: {'file': 'tools_id13.png',
         'pngSHA256': '9703fd07c8a11e7e00181f9c7caf106ba428f02590dcd5aaa6c0738c06a24fea',
         'pixelSHA256': '5edb74b433b0c83b7e56ddae0e221bd9b7aa051c42a825c999cc29269d182983'},
    14: {'file': 'install_id14.png',
         'pngSHA256': '891c973b4f4c9b44342989ffbb7059136b81961162c200064203bcd697e36639',
         'pixelSHA256': '253fc177d3102ccda4c00dc8cbb3c464cca4a04e944a7736f9564b371062e5f2'},
    15: {'file': 'safe_id15.png',
         'pngSHA256': '329be5caf0955977e69813da621c7511a6677ee3f17b538860a84e0b434bdb56',
         'pixelSHA256': '90f7ce7092c9e6d1ce249d661d72b372a003a139e1cd0fe444cae23d16742e79'},
    16: {'file': 'firpe_id16.png',
         'pngSHA256': 'aeb25cadc4c74c5a8ea3b508e2942508082ae7a50bb4efc5a4f8491211f1089c',
         'pixelSHA256': '17b0487d74f5056d1b691d9d0882b905bb4a06680e2810d18e0fdb631cca8602'},
}


@dataclass(frozen=True)
class Record:
    ident: int
    width: int
    height: int
    offset: int
    length: int

    def payload(self, data):
        return data[self.offset:self.offset + self.length]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rooted(path):
    return (ROOT / path).resolve() if not path.is_absolute() else path.resolve()


def relative(path):
    return Path(os.path.relpath(path, ROOT)).as_posix()


def output_path(path):
    result = rooted(path)
    if not result.is_relative_to(ROOT):
        raise ValueError(f'输出必须位于当前候选目录：{result}')
    return result


def parse_assets(data):
    """严格实现 picker.c 的 magic/count/尺寸/长度/去重/不重叠契约。"""
    if not TABLE_END <= len(data) <= ASSET_LIMIT or data[:8] != MAGIC:
        raise ValueError('TBUI0001 magic/总长度无效')
    count, length = struct.unpack_from('<II', data, 8)
    if count != RECORD_COUNT or length != len(data):
        raise ValueError('TBUI0001 必须恰好 10 record 且总长度字段准确')
    records = []
    seen = set()
    for index in range(count):
        record = Record(*struct.unpack_from('<5I', data, 16 + index * 20))
        if record.ident not in DIMENSIONS or record.ident in seen:
            raise ValueError(f'record id 非法或重复：{record.ident}')
        if (record.width, record.height) != DIMENSIONS[record.ident]:
            raise ValueError(f'record 尺寸非法：{record.ident}')
        if record.length != record.width * record.height * 4:
            raise ValueError(f'record 非 rawRGBA：{record.ident}')
        if record.offset < TABLE_END or record.offset > len(data) or record.length > len(data) - record.offset:
            raise ValueError(f'record offset/length 越界：{record.ident}')
        for prior in records:
            if record.offset < prior.offset + prior.length and prior.offset < record.offset + record.length:
                raise ValueError(f'record payload 重叠：{record.ident}/{prior.ident}')
        records.append(record)
        seen.add(record.ident)
    if seen != set(EXPECTED_IDS):
        raise ValueError('record id 集合不完整')
    return records


def read_png(path, expected):
    data = path.read_bytes()
    actual_sha = sha(data)
    if actual_sha != expected['pngSHA256']:
        raise ValueError(f'输入 PNG SHA256 不符：{path.name} / {actual_sha}')
    with Image.open(BytesIO(data)) as image:
        if image.format != 'PNG' or image.mode != 'RGBA' or image.size != (384, 448):
            raise ValueError(f'输入必须为原 RGBA 384×448 PNG：{path.name}')
        if getattr(image, 'n_frames', 1) != 1:
            raise ValueError(f'输入不可为动态 PNG：{path.name}')
        image.load()
        bbox = image.getchannel('A').getbbox()
        if bbox != (64, 40, 320, 296):
            raise ValueError(f'输入 PNG alpha bbox 不符：{path.name} / {bbox}')
        pixels = image.tobytes()
        if len(pixels) != 384 * 448 * 4 or sha(pixels) != expected['pixelSHA256']:
            raise ValueError(f'输入 PNG 原始像素 SHA256 不符：{path.name}')
    return data, pixels, bbox


def make_report(args, baseline, output, records, source_images, archive_provenance):
    reports = []
    preserved = []
    changed_bytes = 0
    for record in records:
        original = record.payload(baseline)
        replacement = record.payload(output)
        replaced = record.ident in REPLACEMENTS
        equal = original == replacement
        if not replaced and (not equal or sha(original) != sha(replacement)):
            raise ValueError(f'未替换 payload 改动：id{record.ident}')
        if not replaced:
            preserved.append(record.ident)
        item = {
            'id': record.ident, 'width': record.width, 'height': record.height,
            'offset': record.offset, 'bytes': record.length, 'replaced': replaced,
            'baselinePayloadSHA256': sha(original), 'payloadSHA256': sha(replacement),
            'byteForByteEqualToBaseline': equal,
            'dimensionsAndOffsetUnchanged': True,
        }
        if replaced:
            png_data, pixels, bbox = source_images[record.ident]
            if replacement != pixels:
                raise ValueError(f'输出 payload 与输入 PNG 原始像素不一致：id{record.ident}')
            item.update(inputPNG=relative(args.artwork_dir / REPLACEMENTS[record.ident]['file']),
                        inputPNGSHA256=sha(png_data), inputPNGBytes=len(png_data),
                        inputPixelSHA256=sha(pixels), alphaBBox=list(bbox),
                        byteForByteEqualToInputPixels=True)
        changed = sum(left != right for left, right in zip(original, replacement))
        item['changedBytesFromBaseline'] = changed
        changed_bytes += changed
        reports.append(item)
    # 除四个替换区外，连同可能存在的 padding/trailing bytes 一起逐字节核对。
    ranges = sorted((record.offset, record.offset + record.length)
                    for record in records if record.ident in REPLACEMENTS)
    cursor = 0
    outside_bytes = 0
    for begin, end in ranges + [(len(output), len(output))]:
        if baseline[cursor:begin] != output[cursor:begin]:
            raise ValueError('替换区以外存在字节变化')
        outside_bytes += begin - cursor
        cursor = end
    if baseline[:TABLE_END] != output[:TABLE_END] or parse_assets(output) != records:
        raise ValueError('表头或 record 元数据被改动')
    if sha(args.baseline.read_bytes()) != args.baseline_sha256:
        raise ValueError('只读基线在生成过程中发生变化')
    for ident, (data, pixels, bbox) in source_images.items():
        if (args.artwork_dir / REPLACEMENTS[ident]['file']).read_bytes() != data:
            raise ValueError('只读输入 PNG 在生成过程中发生变化')
    return {
        'status': 'TBUI0001_PACKED_AND_VERIFIED', 'generator': 'pack_assets.py',
        'generatorSHA256': sha(Path(__file__).read_bytes()),
        'runtime': {'python': sys.version.split()[0], 'pillow': pillow_version,
                    'dontWriteBytecode': bool(sys.flags.dont_write_bytecode), 'utf8Mode': sys.flags.utf8_mode},
        'baseline': relative(args.baseline), 'baselineSHA256': sha(baseline),
        'baselineBytes': len(baseline), 'sourceArchive': archive_provenance,
        'output': relative(args.output), 'assetSHA256': sha(output), 'assetBytes': len(output),
        'protocol': 'TBUI0001', 'recordCount': len(records), 'tableEnd': TABLE_END,
        'assetLimitBytes': ASSET_LIMIT, 'replacedRecordIds': sorted(REPLACEMENTS),
        'preservedRecordIds': preserved, 'records': reports,
        'checks': {'exactly10Records': True, 'magicAndLengthValid': True,
                   'allDimensionsValid': True, 'allOffsetsAndLengthsValid': True,
                   'allRecordsNonOverlapping': True, 'recordTableByteForByteUnchanged': True,
                   'allUnreplacedPayloadsByteForByteEqual': True,
                   'allUnreplacedPayloadsSHA256Equal': True,
                   'allReplacedPayloadsEqualToInputRGBA': True,
                   'allInputPNGsHashAndPixelHashMatched': True,
                   'allInputPNGsRGBA384x448WithExpectedAlphaBBox': True,
                   'baselineUnchanged': True, 'inputPNGsUnchanged': True,
                   'outsideReplacementRangesByteForByteEqual': True,
                   'outsideReplacementRangesBytes': outside_bytes,
                   'changedByteCount': changed_bytes, 'assetBytesWithin16MiB': True,
                   'outputReadbackByteForByteEqual': True},
        'pngOperations': {'redrawn': False, 'resized': False, 'colorConverted': False,
                          'decodedDirectlyToRawRGBA8': True},
        'cleanup': {'deletedFiles': 0, 'freedBytes': 0,
                    'note': '检查后无可删除项；原 ZIP、四张输入 PNG、稳定基线只读保留，成品仅一份。'},
        'git': '按委派要求未提交/推送；由主代理统一集成。',
        'usbWritten': False, 'compiled': False, 'qemuRun': False, 'physicalUEFITest': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--baseline', type=Path, default=Path(
        '../gear-align-20261211/deployment-local/align-readback/EFI/TribootSnap/assets.bin'))
    parser.add_argument('--baseline-sha256', default=BASELINE_SHA256)
    parser.add_argument('--artwork-dir', type=Path, default=Path('artwork'))
    parser.add_argument('--source-zip', type=Path)
    parser.add_argument('--source-zip-sha256', default=ARCHIVE_SHA256)
    parser.add_argument('--output', type=Path, default=Path('artifacts/assets.bin'))
    parser.add_argument('--report', type=Path, default=Path('assets-report.json'))
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    if not sys.flags.dont_write_bytecode or not sys.flags.utf8_mode:
        parser.error('请使用 python -B -X utf8 运行，避免缓存并固定 UTF-8 模式')
    args.baseline = rooted(args.baseline)
    args.artwork_dir = rooted(args.artwork_dir)
    args.output = output_path(args.output)
    args.report = output_path(args.report)
    args.baseline_sha256 = args.baseline_sha256.lower()
    if args.output == args.baseline or args.report == args.baseline or args.output == args.report:
        parser.error('基线、成品和报告路径必须分离')
    protected = [(args.artwork_dir / entry['file']).resolve() for entry in REPLACEMENTS.values()]
    if args.output in protected or args.report in protected:
        parser.error('输出不能覆盖只读输入 PNG')
    baseline = args.baseline.read_bytes()
    if sha(baseline) != args.baseline_sha256:
        raise ValueError(f'稳定基线 SHA256 不符：{sha(baseline)}')
    records = parse_assets(baseline)
    source_images = {ident: read_png(args.artwork_dir / expected['file'], expected)
                     for ident, expected in REPLACEMENTS.items()}
    archive_provenance = {'fileName': 'triboot_4_icons_384x448.zip',
                          'expectedSHA256': args.source_zip_sha256.lower(),
                          'archiveAndEntriesVerified': False, 'extracted': False}
    if args.source_zip:
        args.source_zip = rooted(args.source_zip)
        archive = args.source_zip.read_bytes()
        if sha(archive) != args.source_zip_sha256.lower():
            raise ValueError(f'用户 ZIP SHA256 不符：{sha(archive)}')
        with zipfile.ZipFile(BytesIO(archive)) as source_zip:
            names = [info.filename for info in source_zip.infolist() if not info.is_dir()]
            expected_names = {entry['file'] for entry in REPLACEMENTS.values()}
            if len(names) != 4 or set(names) != expected_names:
                raise ValueError('原 ZIP 必须恰好包含指定四张 PNG')
            for ident, expected in REPLACEMENTS.items():
                if source_zip.read(expected['file']) != source_images[ident][0]:
                    raise ValueError(f'原 ZIP entry 与输入 PNG 不同：{expected["file"]}')
        archive_provenance.update(fileName=args.source_zip.name, sha256=sha(archive),
                                  bytes=len(archive), archiveAndEntriesVerified=True)
    elif args.check and args.report.is_file():
        # --check 无需重找用户 ZIP；原生成报告保留独立来源核验事实。
        saved = json.loads(args.report.read_text(encoding='utf-8'))
        provenance = saved.get('sourceArchive', {})
        if (provenance.get('expectedSHA256') != args.source_zip_sha256.lower()
                or provenance.get('sha256', args.source_zip_sha256.lower()) != args.source_zip_sha256.lower()):
            raise ValueError('已有报告的 ZIP 来源 SHA256 不符')
        archive_provenance = provenance
    packed = bytearray(baseline)
    for record in records:
        if record.ident in source_images:
            pixels = source_images[record.ident][1]
            if len(pixels) != record.length:
                raise ValueError('PNG rawRGBA 与原 payload 长度不同')
            packed[record.offset:record.offset + record.length] = pixels
    output = bytes(packed)
    report = make_report(args, baseline, output, records, source_images, archive_provenance)
    report_bytes = (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    if args.check:
        if not args.output.is_file() or args.output.read_bytes() != output:
            raise ValueError('assets.bin 缺失或与从基线重建结果不同')
        if not args.report.is_file() or args.report.read_bytes() != report_bytes:
            raise ValueError('assets-report.json 缺失或与核验结果不同')
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(output)
        if args.output.read_bytes() != output:
            raise ValueError('assets.bin 完整读回不符')
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_bytes(report_bytes)
        if args.report.read_bytes() != report_bytes:
            raise ValueError('assets-report.json 完整读回不符')
    print(json.dumps({'结果': '素材重建核验通过' if args.check else '素材已生成并读回核验',
                      'baselineSHA256': sha(baseline), 'assetSHA256': sha(output),
                      'assetBytes': len(output), 'recordCount': len(records),
                      'preservedIds': report['preservedRecordIds'],
                      'replacedIds': report['replacedRecordIds'], 'report': relative(args.report)},
                     ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
