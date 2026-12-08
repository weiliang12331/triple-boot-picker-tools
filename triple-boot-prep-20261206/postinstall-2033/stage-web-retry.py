"""Stage a reviewed cookie-aware web probe and a separate target-only repair chain."""
from pathlib import Path
import ast, hashlib, json, tarfile

ROOT = Path(__file__).resolve().parent
OLD = ROOT / 'app-retry-20261206'
WORK = ROOT / 'app-web-retry-20261207'
SOURCE = OLD / 'apps-patched-review.tar'
EXPECTED_SOURCE = '27511e2f3739f8147b37a0fdb9c9a8809e18e81ecac6b257ac339ed2fc187560'
PREFIX = 'Ubuntu三件套离线安装包-20261206/三件套离线安装包/'
assert not (WORK / 'staging.json').exists(), 'Staging report already exists; inspect rather than overwrite'
with SOURCE.open('rb') as stream:
    assert hashlib.file_digest(stream, 'sha256').hexdigest() == EXPECTED_SOURCE
(WORK / 'original').mkdir(parents=True, exist_ok=True)
(WORK / 'corrected').mkdir(parents=True, exist_ok=True)
with tarfile.open(SOURCE, 'r:') as archive:
    for name in ['installer.py', 'manifest.json']:
        target = WORK / 'original' / name
        data = archive.extractfile(PREFIX + name).read()
        if target.exists():
            assert target.read_bytes() == data, f'Existing staged input changed: {name}'
        else:
            target.write_bytes(data)

before = (WORK / 'original/installer.py').read_text('utf-8')
assert hashlib.sha256(before.encode()).hexdigest() == '493f77880fd928957547eda2bf80702cef2ed464f47310bb8bec48694a744472'
old_import = 'import argparse,copy,hashlib,json,os,platform,re,shlex,shutil,signal,subprocess,sys,tarfile,time,urllib.request,uuid'
new_import = old_import.replace('hashlib,json,', 'hashlib,http.cookiejar,json,').replace('urllib.request,', 'urllib.parse,urllib.request,')
assert before.count(old_import) == 1
corrected = before.replace(old_import, new_import)
needle = 'with urllib.request.urlopen(url,timeout=5) as response:'
at = corrected.index(needle)
start = corrected.rfind('\n', 0, at) + 1
end_at = corrected.index('if proc.poll() is not None:', at)
end = corrected.rfind('\n', 0, end_at) + 1
block = [
    "     # Exchange the printed launch token for the browser-session cookie.",
    "     jar=http.cookiejar.CookieJar()",
    "     opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(jar))",
    "     origin=urllib.parse.urlsplit(url)",
    "     if origin.scheme!='http' or origin.hostname!='127.0.0.1' or not origin.port:raise Failure('Web 启动地址不是预期回环服务。')",
    "     with opener.open(url,timeout=5) as response:",
    "      body=response.read();final=urllib.parse.urlsplit(response.geturl())",
    "      if (final.scheme,final.netloc)!=(origin.scheme,origin.netloc):raise Failure('Web 首页跳转离开临时回环服务。')",
    "      if response.status!=200 or response.headers.get_content_type()!='text/html' or b'<html' not in body.lower():raise Failure('Web 返回内容不是 HTML 首页。')",
    "     page=body.decode('utf8')",
    "     if '<title>DeepSeek Harness</title>' not in page or 'id=\"root\"' not in page:raise Failure('DSH 首页缺少预期标题或应用根节点。')",
    "     refs=re.findall(r'(?:src|href)=\"([^\"]+\\.(?:js|css)(?:\\?[^\"]*)?)\"',page)",
    "     if not refs:raise Failure('Web 首页未引用本地 JS/CSS 资源。')",
    "     for ref in dict.fromkeys(refs):",
    "      asset=urllib.parse.urljoin(url,ref);parts=urllib.parse.urlsplit(asset)",
    "      if (parts.scheme,parts.netloc)!=(origin.scheme,origin.netloc):raise Failure('Web 资源指向临时服务之外。')",
    "      with opener.open(asset,timeout=10) as response:",
    "       data=response.read();final=urllib.parse.urlsplit(response.geturl())",
    "       if (final.scheme,final.netloc)!=(origin.scheme,origin.netloc) or response.status!=200 or not data or response.headers.get_content_type()=='text/html':raise Failure('Web 本地资源未正常返回。')",
    "     say('DSH 首页及本地 JS/CSS 均返回200；仅使用临时浏览器会话，未登录模型账户。')",
    "     return {'ok':True,'http_status':200,'html_bytes':len(body),'frontend_assets':len(set(refs)),'browser_cookie_flow':True,'model_account_login':False,'log':str(log)}",
]
corrected = corrected[:start] + '\n'.join(block) + '\n' + corrected[end:]
ast.parse(corrected)
installer_target = WORK / 'corrected/installer.py'
if installer_target.exists():
    assert installer_target.read_bytes() == corrected.encode('utf-8'), 'Existing corrected installer differs'
else:
    installer_target.write_text(corrected, encoding='utf-8', newline='\n')
manifest = json.loads((WORK / 'original/manifest.json').read_text('utf-8'))
old_row = next(row for row in manifest['files'] if row['path'] == 'installer.py')
assert old_row['sha256'] == hashlib.sha256(before.encode()).hexdigest()
old_row.update(bytes=len(corrected.encode()), sha256=hashlib.sha256(corrected.encode()).hexdigest())
assert next(row for row in manifest['files'] if row['path'] == 'diagnose-native.mjs')['sha256'] == '91d51f17b8e8cfd0726b1e09e7fa167e48bca1f4ab1424a0e7d826a542475b8b'
manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
manifest_target = WORK / 'corrected/manifest.json'
if manifest_target.exists():
    assert manifest_target.read_bytes() == manifest_bytes, 'Existing corrected manifest differs'
else:
    manifest_target.write_bytes(manifest_bytes)

helper = (OLD / 'rebuild-apps-archive.py').read_text('utf-8')
assert helper.count("('diagnose-native.mjs', 'manifest.json')") == 1
helper = helper.replace("('diagnose-native.mjs', 'manifest.json')", "('installer.py', 'manifest.json')")
assert helper.count("'diagnosticSHA256': next(r['sha256'] for r in meta['replacements'] if r['file'] == 'diagnose-native.mjs')") == 1
helper = helper.replace("'diagnosticSHA256': next(r['sha256'] for r in meta['replacements'] if r['file'] == 'diagnose-native.mjs')", "'installerSHA256': next(r['sha256'] for r in meta['replacements'] if r['file'] == 'installer.py')")
ast.parse(helper)
helper_target = WORK / 'rebuild-apps-archive.py'
if helper_target.exists():
    assert helper_target.read_text('utf-8') == helper, 'Existing staged archive helper differs'
else:
    helper_target.write_text(helper, encoding='utf-8', newline='\n')

repair = (OLD / 'repair-applications.sh').read_text('utf-8')
for old, new in [
    ('AP=$AUTO_DIR/app-retry', 'AP=$AUTO_DIR/app-web-retry'),
    ('rebuild-apps-archive.py patch.json diagnose-native.mjs manifest.json', 'rebuild-apps-archive.py patch.json installer.py manifest.json'),
    ('only the reviewed diagnostic and checksum changes', 'only the reviewed browser-cookie probe and checksum changes'),
    ('"onlyDiagnosticAndManifestChanged":true', '"onlyInstallerAndManifestChanged":true,"landlockCorrectionRetained":true'),
]:
    assert repair.count(old) == 1, old
    repair = repair.replace(old, new)
old_path = 'triboot-app-retry-20261206'
assert repair.count(old_path) == 5
repair = repair.replace(old_path, 'triboot-app-web-retry-20261207')
repair_target = WORK / 'repair-applications.sh'
if repair_target.exists():
    assert repair_target.read_text('utf-8') == repair, 'Existing staged maintenance script differs'
else:
    repair_target.write_text(repair, encoding='utf-8', newline='\n')

preparer = (ROOT / 'prepare-application-retry.py').read_text('utf-8')
replacements = [
    ("WORK = ROOT / 'app-retry-20261206'", "WORK = ROOT / 'app-web-retry-20261207'"),
    ("KIT = Path(r'D:\\Administrator\\Desktop\\三系统安装准备-2026-12-06\\03-Ubuntu软件\\三件套离线安装包')", "KIT = WORK / 'corrected'\nINPUT_TAR = ROOT / 'app-retry-20261206/apps-patched-review.tar'"),
    ("LIVE = AUTO / 'app-retry'", "LIVE = AUTO / 'app-web-retry'"),
    ("REPAIR_ID = 'applications-20261206-01'", "REPAIR_ID = 'web-cookie-20261207-01'"),
    ("ORIGINAL_TAR_SHA = '14b71c4cf0a8343d6788cea3790d9f2aefe11a429c05b457a25de2ffb31c7448'", "ORIGINAL_TAR_SHA = '27511e2f3739f8147b37a0fdb9c9a8809e18e81ecac6b257ac339ed2fc187560'"),
    ("native['applicationInstallExit'] == 1", "native['applicationInstallExit'] == 0"),
    ("assert 'FAIL Linux Landlock launcher functional probe' in log and 'Cannot find module' in log", "fresh = log.rsplit('Native Ubuntu migration boot verification:', 1)[1]\n    assert 'PASS Linux Landlock launcher functional probe' in fresh and 'HTTP Error 401: Unauthorized' in fresh\n    assert '\"linuxNativeChecks\":true,\"failures\":0' in fresh\n    previous = json.loads((AUTO / 'app-repair-result.json').read_text('utf-8'))\n    assert previous['repairID'] == 'applications-20261206-01' and previous['patchedArchiveSHA256'] == ORIGINAL_TAR_SHA\n    assert previous['finalReadOnlyFsckExit'] == 0 and previous['targetWasUnmountedForFinalCheck'] is True\n    assert native['verifiedAt'].startswith('2026-12-06T23:46:14')"),
    ("assert sha(AUTO / 'apps.tar') == ORIGINAL_TAR_SHA", "assert sha(AUTO / 'apps.tar') == '14b71c4cf0a8343d6788cea3790d9f2aefe11a429c05b457a25de2ffb31c7448'\n    assert sha(INPUT_TAR) == ORIGINAL_TAR_SHA"),
    ("assert fs.fs_uuid == CFG['TARGET_FS_UUID']", "assert fs.fs_uuid == CFG['TARGET_FS_UUID']\n    assert hash_ext4_file(fs, '/opt/triboot-auto/apps.tar') == ORIGINAL_TAR_SHA\n    kitroot = '/opt/triboot-auto/apps/Ubuntu三件套离线安装包-20261206/三件套离线安装包/'\n    assert fs.file(kitroot + 'installer.py') == (WORK / 'original/installer.py').read_bytes()\n    assert fs.file(kitroot + 'manifest.json') == (WORK / 'original/manifest.json').read_bytes()\n    assert hashlib.sha256(fs.file(kitroot + 'diagnose-native.mjs')).hexdigest() == '91d51f17b8e8cfd0726b1e09e7fa167e48bca1f4ab1424a0e7d826a542475b8b'"),
    ("{'diagnose-native.mjs', 'manifest.json', 'patch.json', 'rebuild-apps-archive.py', 'normal-grub.cfg'}", "{'installer.py', 'manifest.json', 'patch.json', 'rebuild-apps-archive.py', 'normal-grub.cfg'}"),
    ("tarfile.open(AUTO / 'apps.tar', 'r:')", "tarfile.open(INPUT_TAR, 'r:')"),
    ("['diagnose-native.mjs', 'manifest.json']", "['installer.py', 'manifest.json']"),
    ("previous['diagnosticSHA256']", "previous['installerSHA256']"),
    ("r['file'] == 'diagnose-native.mjs'", "r['file'] == 'installer.py'"),
    ("'--source', str(AUTO / 'apps.tar')", "'--source', str(INPUT_TAR)"),
    ("['state.json', 'migration.log', 'firstboot.log', 'native-boot-verification.json', 'target-configuration.json']", "['state.json', 'migration.log', 'firstboot.log', 'native-boot-verification.json', 'target-configuration.json', 'app-repair-result.json', 'app-repair-archive.json', 'app-repair.log']"),
]
for old, new in replacements:
    assert preparer.count(old) == 1, old
    preparer = preparer.replace(old, new, 1)
streaming_hash = '''
def hash_ext4_file(fs, name):
    inode = fs.inode(fs.resolve(name))
    mode = struct.unpack_from('<H', inode, 0)[0]
    flags = struct.unpack_from('<I', inode, 32)[0]
    assert mode & 0xf000 == 0x8000 and flags & 0x80000
    size = struct.unpack_from('<I', inode, 4)[0] | (struct.unpack_from('<I', inode, 108)[0] << 32)
    assert size == 1012664320, 'Unexpected target archive length'
    digest = hashlib.sha256(); position = 0
    for logical, length, physical, unwritten in sorted(fs.extent_list(inode[40:100])):
        start = logical * fs.bs
        assert start == position and not unwritten, 'Unexpected sparse archive extent'
        remaining = min(length * fs.bs, size - position)
        source = physical * fs.bs
        while remaining > 0:
            count = min(remaining, 8 * 1024**2)
            digest.update(fs.read(source, count))
            position += count; source += count; remaining -= count
    assert position == size
    return digest.hexdigest()

'''
assert preparer.count('def preflight():') == 1
preparer = preparer.replace('def preflight():', streaming_hash + 'def preflight():')
ast.parse(preparer)
preparer_target = ROOT / 'prepare-web-retry.py'
if preparer_target.exists():
    assert preparer_target.read_text('utf-8') == preparer, 'Existing staged preflight differs'
else:
    preparer_target.write_text(preparer, encoding='utf-8', newline='\n')
summary = {'inputArchiveSHA256': EXPECTED_SOURCE, 'changedKitMembers': ['installer.py', 'manifest.json'], 'installerSHA256': hashlib.sha256(corrected.encode()).hexdigest(), 'installerBytes': len(corrected.encode()), 'landlockCorrectionRetained': True, 'stagedOnly': True}
(WORK / 'staging.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
print(json.dumps(summary, indent=2))
