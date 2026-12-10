"""核验R3隔离证据并生成本地交付包；绝不访问实体磁盘或U盘。"""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import zipfile

ROOT = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def source_hashes():
    return {p.name: sha(p) for p in sorted((ROOT / 'src').iterdir()) if p.is_file()}


def copy_checked(source, destination, expected=None):
    source, destination = Path(source), Path(destination)
    if expected is not None:
        require(sha(source) == expected, f'SHA256 mismatch: {source}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    require(sha(destination) == sha(source), f'Copy mismatch: {destination}')
    return sha(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-report', type=Path, required=True)
    parser.add_argument('--native-report', type=Path, required=True)
    parser.add_argument('--qemu-report', type=Path, required=True)
    parser.add_argument('--grub-report', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=Path(r'D:\DSH\project\三系统\gop-screen-R3-20261210'))
    args = parser.parse_args()

    build, native = load(args.build_report), load(args.native_report)
    qemu, grub = load(args.qemu_report), load(args.grub_report)
    current = source_hashes()
    binary = Path(build['binaries']['diagnostic']['path'])
    digest = sha(binary)
    require(build['status'] == 'EFI_R3_COMPILED_AND_PE_CHECKED' and build.get('liveSourcesMatchSnapshot') is True,
            'R3隔离EFI编译或源码快照核验未通过')
    require(build['sourcesSHA256'] == current, '当前源码与隔离构建快照不一致')
    require(build['binaries']['diagnostic'].get('passed') is True, '诊断EFI未通过PE检查')
    require(build['binaries']['disabled'].get('passed') is True, '关闭诊断EFI未通过PE检查')
    for info in build['binaries'].values():
        require(sha(info['path']) == info['sha256'], '构建EFI文件与报告哈希不匹配')
    for report in (build, native):
        for name, expected in report['snapshotSHA256'].items():
            require(sha(Path(report['runDirectory']) / 'snapshot' / name) == expected,
                    f'构建或测试快照发生变化：{name}')
    require(digest == build['binaries']['diagnostic']['sha256'], '诊断EFI哈希不匹配')
    require(native['status'] == 'NATIVE_R3_CHECKS_PASSED' and native.get('liveSourcesMatchSnapshot') is True,
            'R3原生回归或源码快照核验未通过')
    require(native['sourcesSHA256'] == current and native.get('baselineUnchanged') is True and native.get('assetUnchanged') is True,
            '原生测试源码、基线或素材核验不一致')
    require(len(native['tests']) == 5 and all(t.get('passed') for t in native['tests']), 'R3原生测试不完整或失败')
    for test in native['tests']:
        require(sha(test['maintenanceSource']) == test['testSHA256'],
                f'当前测试与已通过快照不一致：{test["name"]}')
        for phase in ('compile', 'execute'):
            for stream in ('stdout', 'stderr'):
                require(sha(test[phase][stream]) == test[phase][stream + 'SHA256'],
                        f'原生测试日志发生变化：{test["name"]}/{phase}/{stream}')
    require(native.get('screenshotMatrixComplete') is True and len(native.get('screenshots', [])) == 20,
            '需要四分辨率各15/10/9/1/取消倒计时的20张实际C渲染截图')
    require(qemu.get('status') == 'QEMU_DIAGNOSTIC_AND_SAVE_PASSED' and qemu.get('binarySHA256') == digest,
            '隔离QEMU状态或EFI哈希不匹配')
    require(all(qemu.get(k) is False for k in ('physicalUEFITest', 'hostDrivesExposed', 'networkExposed', 'usbWritten')),
            'QEMU隔离边界标志异常')
    require(grub.get('status') == 'PASSED' and grub.get('pickerSHA256') == digest,
            '隔离GRUB状态或EFI哈希不匹配')
    require(grub.get('caseCount') == grub.get('passedCases') == len(grub.get('cases', [])) == 5,
            'GRUB五项用例不完整')
    require({c['case'] for c in grub['cases']} ==
            {'save-escape', 'enter-windows', 'timeout-ubuntu', 'tools-firpe', 'main-firpe'},
            'GRUB用例集合不符')
    require(grub.get('candidateSourceSHA256') == current and
            grub.get('sourceConfigSHA256') == sha(ROOT / 'stage/boot/grub/grub.cfg'),
            'GRUB源码或配套配置与当前候选不一致')
    require(sha(ROOT / 'stage/EFI/TribootSnap/Picker.efi') == digest,
            '本地stage程序与通过验证的EFI不一致')
    require(grub.get('OSDispatchUsesStubs') is True and all(grub.get(k) is False for k in
            ('hostDisksExposed', 'rawDisksExposed', 'usbDeviceAccessed', 'networkExposed', 'physicalUEFITest')),
            'GRUB隔离边界标志异常')
    require(all(c.get('status') == 'PASSED' and c.get('qemuStopped') is True for c in grub['cases']),
            'GRUB子用例未全部通过或QEMU未停止')
    require(not args.output.exists(), f'拒绝覆盖既有交付目录：{args.output}')
    archive = args.output.with_suffix('.zip')
    require(not archive.exists(), f'拒绝覆盖既有交付归档：{archive}')
    args.output.mkdir(parents=True)

    verification = {
        'status': 'R3_ISOLATED_CANDIDATE_VERIFIED_NOT_PHYSICAL_UEFI_TESTED',
        'sourcesSHA256': current,
        'diagnosticBinarySHA256': digest,
        'diagnosticBinaryBytes': binary.stat().st_size,
        'disabledBinarySHA256': build['binaries']['disabled']['sha256'],
        'disabledBinaryBytes': build['binaries']['disabled']['bytes'],
        'buildStatus': build['status'],
        'nativeStatus': native['status'],
        'nativeTests': [{'name': t['name'], 'passed': t['passed'], 'testSHA256': t['testSHA256'],
                         'stdout': t.get('execute', {}).get('stdout')}
                        for t in native['tests']],
        'nativeScreenshotCount': len(native['screenshots']),
        'nativeScreenshotSHA256': {Path(s['png']).name: s['pngSHA256'] for s in native['screenshots']},
        'qemuStatus': qemu['status'],
        'qemuBinarySHA256': qemu['binarySHA256'],
        'grubStatus': grub['status'],
        'grubCases': [{'case': c['case'], 'status': c['status']} for c in grub['cases']],
        'evidenceFileSHA256': {
            'build-report.json': sha(args.build_report),
            'native-report.json': sha(args.native_report),
            'qemu-report.json': sha(args.qemu_report),
            'grub-report.json': sha(args.grub_report),
        },
        'usbWritten': False,
        'physicalUEFITest': False,
        'vsyncImplemented': False,
        'gpuRegistersAccessed': False,
        'internalDiskWritten': False,
        'BCDChanged': False,
        'NVRAMChanged': False,
        'bootOrderChanged': False,
        'limitations': [
            '本报告只证明RAM原生回归与隔离QEMU/GRUB行为，不证明本机实体UEFI画面或面板刷新行为。',
            'GOP Blt不提供垂直同步保证；未访问GPU寄存器或测量扫描线。',
            '没有写入实体U盘；任何实体部署或启动仍须遵循有效授权及保留回滚的操作流程。',
        ],
    }

    copy_checked(binary, args.output / 'Picker-R3.efi', digest)
    copy_checked(args.build_report, args.output / 'evidence/build-report.json')
    copy_checked(args.native_report, args.output / 'evidence/native-report.json')
    copy_checked(args.qemu_report, args.output / 'evidence/qemu-report.json')
    copy_checked(args.grub_report, args.output / 'evidence/grub-report.json')
    for test in native['tests']:
        for phase in ('compile', 'execute'):
            for stream in ('stdout', 'stderr'):
                item = test[phase]
                src = Path(item[stream])
                copy_checked(src, args.output / 'evidence/native-logs' / src.name,
                             item[stream + 'SHA256'])
    for case in grub['cases']:
        for name, expected in case.get('screenshotsSHA256', {}).items():
            src = args.grub_report.parent / case['case'] / name
            if src.name in ('main-firpe-focus.png', 'tools-firpe-index-2.png', 'after-save.png'):
                copy_checked(src, args.output / 'screenshots' / src.name, expected)
    for shot in native['screenshots']:
        src = Path(shot['png'])
        copy_checked(src, args.output / 'screenshots' / src.name, shot['pngSHA256'])
    qemu_shot = Path(qemu.get('run', '')) / 'diagnostic.png'
    if qemu_shot.is_file():
        copy_checked(qemu_shot, args.output / 'screenshots/qemu-diagnostic.png')
    for name in ('README.md',):
        if (ROOT / name).is_file():
            copy_checked(ROOT / name, args.output / name)
    verification['deliverableFilesSHA256'] = {
        p.relative_to(args.output).as_posix(): sha(p)
        for p in sorted(args.output.rglob('*')) if p.is_file()
    }
    encoded = json.dumps(verification, ensure_ascii=False, indent=2) + '\n'
    (args.output / 'verification-r3.json').write_text(encoded, encoding='utf-8')
    (ROOT / 'verification-r3.json').write_text(encoded, encoding='utf-8')
    # Keep compact raw evidence in Git; large images and guest disks stay outside it.
    for name in ('build-report.json', 'native-report.json', 'qemu-report.json', 'grub-report.json'):
        copy_checked(args.output / 'evidence' / name, ROOT / 'evidence-r3' / name)
    for name in ('countdown_15_1280x800.png', 'countdown_9_1280x800.png',
                 'countdown_cancelled_1280x800.png', 'qemu-diagnostic.png',
                 'main-firpe-focus.png', 'tools-firpe-index-2.png'):
        src = args.output / 'screenshots' / name
        if src.is_file():
            copy_checked(src, ROOT / 'design-review' / name)
    sums = sorted(p for p in args.output.rglob('*') if p.is_file() and p.name != 'SHA256SUMS.txt')
    (args.output / 'SHA256SUMS.txt').write_text(
        ''.join(f'{sha(p)}  {p.relative_to(args.output).as_posix()}\n' for p in sums), encoding='utf-8')
    with zipfile.ZipFile(archive.with_suffix('.zip.tmp'), 'x', zipfile.ZIP_DEFLATED) as package:
        for path in sorted(p for p in args.output.rglob('*') if p.is_file()):
            package.write(path, path.relative_to(args.output).as_posix())
    temporary = archive.with_suffix('.zip.tmp')
    with zipfile.ZipFile(temporary) as package:
        require(package.testzip() is None, '交付ZIP CRC核验失败')
        members = {p.relative_to(args.output).as_posix() for p in args.output.rglob('*') if p.is_file()}
        require(set(package.namelist()) == members, '交付ZIP文件集合不匹配')
        for name in members:
            require(hashlib.sha256(package.read(name)).hexdigest() == sha(args.output / name),
                    f'交付ZIP回读哈希不匹配：{name}')
    temporary.replace(archive)
    print(json.dumps({'status': verification['status'], 'binarySHA256': digest,
                      'deliverable': str(args.output), 'archive': str(archive),
                      'archiveSHA256': sha(archive), 'screenshots': len(native['screenshots']),
                      'usbWritten': False, 'physicalUEFITest': False}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
