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
USB_GRUB_SHA256 = '4702cad7e95b6f73098d99030c113a70bd8bd3fb693fc1752381ff7d42e5200d'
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
    receipt_path = ROOT / 'usb-g1-receipt.json'
    usb_grub_path = ROOT / 'usb-readback-grub-report.json'
    if receipt_path.exists() or usb_grub_path.exists():
        require(receipt_path.is_file() and usb_grub_path.is_file(), 'U 盘部署证据不完整，不能生成已部署交付包')
        receipt, usb_grub = read_json(receipt_path), read_json(usb_grub_path)
        original = json.dumps(evidence, ensure_ascii=False, indent=2) + '\n'
        original_bytes = original.replace('\n', '\r\n').encode('utf-8')
        predeploy_sha256 = hashlib.sha256(original_bytes).hexdigest()
        require(receipt['status'] == 'G1_USB_WRITTEN_UNBUFFERED_READBACK_VERIFIED', 'U 盘部署未通过核验')
        require(receipt['newSHA256'] == digest and receipt['newBytes'] == binary.stat().st_size, '部署程序与候选不一致')
        require(receipt['validation']['verificationSHA256'] == predeploy_sha256, '部署前验证记录不匹配')
        require(sha(usb_grub_path) == USB_GRUB_SHA256, 'U 盘读回 GRUB 原始证据发生变化')
        require(receipt['validation']['sourcesSHA256'] == current and receipt['validation']['grubReportSHA256'] == GRUB_SHA256, '部署验证源码或 GRUB 证据不匹配')
        require(receipt['usbWritten'] is True and receipt['unbufferedReadback'] is True and receipt['protectedCount'] == 831 and receipt['protectedFilesUnchangedExceptPicker'] == 830, 'U 盘读回或保护范围不符')
        require(all(receipt[k] is False for k in ('physicalUEFITest', 'vsyncImplemented', 'internalDiskWritten', 'BCDChanged', 'NVRAMChanged', 'bootOrderChanged', 'hostRebooted')), '部署超出限定范围')
        readback = ROOT / 'usb-readback'
        require(usb_grub['status'] == 'PASSED' and usb_grub['caseCount'] == usb_grub['passedCases'] == len(usb_grub['cases']) == 5, 'U 盘读回副本未通过 GRUB 五项验证')
        require({c['case'] for c in usb_grub['cases']} == GRUB_CASES and all(c['status'] == 'PASSED' and c['qemuStopped'] and c['envAfter']['choice'] == 'none' for c in usb_grub['cases']), 'U 盘读回 GRUB 用例不完整')
        require(Path(usb_grub['sourceRoot']).resolve() == readback.resolve() and usb_grub['pickerSHA256'] == digest and usb_grub['candidateSourceSHA256'] == current, 'GRUB 未验证本次读回副本')
        require(usb_grub['OSDispatchUsesStubs'] is True and all(usb_grub[k] is False for k in ('hostDisksExposed', 'rawDisksExposed', 'usbDeviceAccessed', 'networkExposed', 'physicalUEFITest')), '读回 GRUB 隔离条件不符')
        require(sha(readback / 'EFI/TribootSnap/Picker.efi') == digest and sha(readback / 'boot/grub/grub.cfg') == usb_grub['sourceConfigSHA256'] == grub['sourceConfigSHA256'], '读回程序或配置发生变化')
        require(sha(readback / 'EFI/TribootSnap/assets.bin') == sha(ROOT / 'stage/EFI/TribootSnap/assets.bin'), '读回素材不一致')
        require(sha(readback / 'EFI/TribootSnap/choice.env') == receipt['choiceEnvSHA256'], '读回默认项环境块不一致')
        require(b'triboot_default=windows\n' in (readback / 'EFI/TribootSnap/choice.env').read_bytes(), '本次部署记录的 Windows 默认项不符')
        reports.update({'usb-deployment-receipt.json': receipt_path, 'usb-readback-grub-report.json': usb_grub_path})
        evidence['usbWritten'] = True
        evidence['usbDeployment'] = {
            'status': receipt['status'], 'finishedAt': receipt['finishedAt'],
            'preDeploymentVerificationSHA256': predeploy_sha256,
            'binarySHA256': digest, 'binaryBytes': receipt['newBytes'],
            'protectedCount': 831, 'protectedFilesUnchangedExceptPicker': 830,
            'choiceEnvSHA256': receipt['choiceEnvSHA256'], 'savedDefault': 'windows',
            'unbufferedReadback': True, 'oldPickerSHA256': receipt['oldSHA256'],
            'USBBackup': receipt['USBBackup'], 'hostRebooted': False,
            'internalDiskWritten': False, 'BCDChanged': False, 'NVRAMChanged': False,
            'bootOrderChanged': False, 'physicalUEFITest': False, 'vsyncImplemented': False,
            'readbackGrub': {'status': 'PASSED', 'caseCount': 5, 'passedCases': 5,
                             'OSDispatchUsesStubs': True, 'physicalUEFITest': False},
        }
        evidence['evidenceFileSHA256'].update({name: sha(p) for name, p in reports.items()})
    encoded = json.dumps(evidence, ensure_ascii=False, indent=2) + '\n'
    (ROOT / 'verification.json').write_text(encoded, encoding='utf-8')
    DELIVER.mkdir(exist_ok=True)
    for name, source in [('Picker-G1.efi', binary), ('diagnostic-example.png', QEMU / 'diagnostic.png'), ('README.md', ROOT / 'README.md'), ('verification.json', ROOT / 'verification.json')]:
        shutil.copyfile(source, DELIVER / name)
    (DELIVER / 'evidence').mkdir(exist_ok=True)
    allowed = {'Picker-G1.efi', 'diagnostic-example.png', 'README.md', 'verification.json', 'SHA256SUMS.txt'} | {'evidence/' + name for name in reports}
    actual = {p.relative_to(DELIVER).as_posix() for p in DELIVER.rglob('*') if p.is_file()}
    require(actual.issubset(allowed), '交付目录含非本阶段文件，拒绝打包')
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
    print(json.dumps({'结果': '已核对构建、原生、QEMU 和 GRUB 五项证据并完成交付归档逐文件回读', 'status': evidence['status'], 'deliverable': str(archive), 'sha256': sha(archive), 'binarySHA256': digest, 'grubCasesPassed': 5, 'usbWritten': evidence['usbWritten']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
