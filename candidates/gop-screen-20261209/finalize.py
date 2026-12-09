"""核对已有验证记录并生成 G1 交付包；不读取或写入实体 U 盘。"""
from pathlib import Path
import hashlib
import json
import os
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
BUILD = Path(r'D:\DSH\gop-screen-build-20261209')
TEST_ROOT = Path(r'C:\Users\Administrator\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\LocalLow\DSH-Gop-Screen-20261209')
QEMU = TEST_ROOT / '20261210-002436-dfc495'
GRUB = TEST_ROOT / 'grub-004324-c6e957'
DELIVER = Path(r'D:\DSH\project\三系统\gop-diagnostic-G1-20261209')
BINARY_SHA256 = 'b40d3a082b56cce37b2ebc40b78ddecfce66ca12458eeecf974195a1299c176d'
GRUB_SHA256 = '5de66cd25c24bb5bcf31b7736d56d28b8ad24f82ea19a3833ba954ef156d8bdc'
GRUB_CASES = {'save-escape', 'enter-windows', 'timeout-ubuntu', 'tools-firpe', 'main-firpe'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def source_hashes(folder):
    return {p.name: sha(p) for p in sorted(folder.iterdir()) if p.is_file()}


def main():
    require(not sys.flags.optimize, '禁止使用优化模式跳过部署前的验证条件')
    build = read_json(BUILD / 'build-report.json')
    native = read_json(BUILD / 'native/report.json')
    qemu = read_json(QEMU / 'report.json')
    grub = read_json(GRUB / 'report.json')
    current = source_hashes(ROOT / 'src')
    binary = BUILD / 'diagnostic/Picker.efi'
    digest = sha(binary)
    require(build['status'] == 'COMPILED_ISOLATED' and build['sourcesSHA256'] == current, '构建源码与当前候选不一致')
    require(native['status'] == 'NATIVE_CANDIDATE_CHECKS_PASSED' and native['sourcesSHA256'] == current, '原生验证源码与当前候选不一致')
    require(source_hashes(BUILD / 'native/src') == current, '原生测试源码快照发生变化')
    require({name: sha(BUILD / 'diagnostic' / name) for name in current} == current, '诊断构建源码快照发生变化')
    require(all(t['passed'] and sha(BUILD / 'native/tests' / (t['name'] + '.c')) == t['testSHA256'] for t in native['tests']), '原生测试未通过或测试快照发生变化')
    require(qemu['status'] == 'QEMU_DIAGNOSTIC_AND_SAVE_PASSED', 'EFI 隔离验证未通过')
    require(digest == qemu['binarySHA256'] == build['binaries']['diagnostic']['sha256'] == BINARY_SHA256, 'EFI 二进制与通过测试的版本不一致')
    require(sha(ROOT / 'stage/EFI/TribootSnap/Picker.efi') == digest, '待交付 stage 的 EFI 不一致')
    require(sha(GRUB / 'report.json') == GRUB_SHA256, '最终 GRUB 原始证据发生变化')
    require(grub['status'] == 'PASSED' and grub['caseCount'] == grub['passedCases'] == len(grub['cases']) == 5, '最终 GRUB 验证未通过全部五项')
    require({c['case'] for c in grub['cases']} == GRUB_CASES, 'GRUB 验证用例集合不完整')
    require(grub['candidateSourceSHA256'] == current and grub['pickerSHA256'] == digest, 'GRUB 验证版本与当前源码不一致')
    require(grub['sourceConfigSHA256'] == sha(ROOT / 'stage/boot/grub/grub.cfg'), 'GRUB 配置与通过测试的版本不一致')
    require(grub['OSDispatchUsesStubs'] is True, '本证据必须明确使用系统分派桩')
    require(all(grub[k] is False for k in ('hostDisksExposed', 'rawDisksExposed', 'usbDeviceAccessed', 'networkExposed', 'physicalUEFITest')), 'GRUB 隔离条件不符')
    require(all(c['status'] == 'PASSED' and c['qemuStopped'] and c['envAfter']['choice'] == 'none' for c in grub['cases']), 'GRUB 子用例状态或环境块不符')
    require(build['disabledExecutableMatchesBaseline'] is True, '关闭诊断的可执行内容与基线不同')
    reports = {
        'build-report.json': BUILD / 'build-report.json',
        'native-report.json': BUILD / 'native/report.json',
        'qemu-report.json': QEMU / 'report.json',
        'grub-report.json': GRUB / 'report.json',
    }
    evidence = {
        'status': 'DIAGNOSTIC_CANDIDATE_VERIFIED_NOT_FLICKER_FIXED',
        'sourcesSHA256': current, 'binarySHA256': digest, 'binaryBytes': binary.stat().st_size,
        'disabledExecutableMatchesBaseline': True,
        'normalizedExecutableSHA256': build['executableSHA256WithoutLinkDebugMetadata'],
        'nativeTests': native['tests'],
        'isolatedQemu': {k: qemu[k] for k in ('status', 'binarySHA256', 'screen', 'default', 'animationObserved', 'diagnosticHeldSeconds', 'diagnosticIgnoresLaunchAndSaveKeys', 'envSHA256')},
        'isolatedGrub': {
            'status': grub['status'], 'caseCount': 5, 'passedCases': 5,
            'pickerSHA256': digest, 'sourceConfigSHA256': grub['sourceConfigSHA256'],
            'OSDispatchUsesStubs': True, 'physicalUEFITest': False,
            'cases': [{k: c[k] for k in ('case', 'status', 'inputDefault', 'envAfter', 'qemuStopped')} for c in grub['cases']],
        },
        'evidenceFileSHA256': {**{name: sha(p) for name, p in reports.items()}, 'diagnostic.png': sha(QEMU / 'diagnostic.png')},
        'physicalUEFITest': False, 'vsyncImplemented': False,
        'gpuRegistersAccessed': False, 'usbWritten': False,
    }
    encoded = json.dumps(evidence, ensure_ascii=False, indent=2) + '\n'
    (ROOT / 'verification.json').write_text(encoded, encoding='utf-8')
    DELIVER.mkdir(exist_ok=True)
    for name, source in [('Picker-G1.efi', binary), ('diagnostic-example.png', QEMU / 'diagnostic.png'), ('README.md', ROOT / 'README.md'), ('verification.json', ROOT / 'verification.json')]:
        shutil.copyfile(source, DELIVER / name)
    (DELIVER / 'evidence').mkdir(exist_ok=True)
    for name, source in reports.items():
        shutil.copyfile(source, DELIVER / 'evidence' / name)
    files = sorted(p for p in DELIVER.rglob('*') if p.is_file() and p.name != 'SHA256SUMS.txt')
    (DELIVER / 'SHA256SUMS.txt').write_text(''.join(sha(p) + '  ' + p.relative_to(DELIVER).as_posix() + '\n' for p in files), encoding='utf-8')
    files.append(DELIVER / 'SHA256SUMS.txt')
    archive = DELIVER.with_suffix('.zip')
    temporary = archive.with_suffix('.zip.tmp')
    require(not temporary.exists(), '存在未确认的临时交付归档，请先核对')
    with zipfile.ZipFile(temporary, 'x', zipfile.ZIP_DEFLATED) as package:
        for p in sorted(files):
            package.write(p, p.relative_to(DELIVER).as_posix())
    with zipfile.ZipFile(temporary) as package:
        require(package.testzip() is None, '交付归档 CRC 校验失败')
        require(set(package.namelist()) == {p.relative_to(DELIVER).as_posix() for p in files}, '交付归档文件集合不一致')
        for p in files:
            require(hashlib.sha256(package.read(p.relative_to(DELIVER).as_posix())).hexdigest() == sha(p), '交付归档内容与源文件不一致')
    require(archive.resolve().parent == DELIVER.resolve().parent and temporary.resolve().parent == archive.resolve().parent, '交付归档替换路径异常')
    os.replace(temporary, archive)
    print(json.dumps({'结果': '已核对构建、原生、QEMU 和 GRUB 五项证据并完成交付归档逐文件回读', 'status': evidence['status'], 'deliverable': str(archive), 'sha256': sha(archive), 'binarySHA256': digest, 'grubCasesPassed': 5, 'usbWritten': False}, ensure_ascii=False))


if __name__ == '__main__':
    main()
