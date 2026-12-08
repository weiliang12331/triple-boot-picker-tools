"""Round 3 independent semantic comparison and offline recovery-only candidate.
Only OUT is writable. Does not execute EFI or installers. The pinned Windows
ocvalidate is executed only after archive/executable hash and byte comparison.
"""
from pathlib import Path
import base64, copy, datetime, hashlib, html, json, plistlib, re, subprocess, zipfile
OUT = Path(__file__).resolve().parent
assert OUT.name == 'audit-round3'
PREV = OUT.parent / 'agent-efi'
SOURCE = Path('H:/EFI/OC/config.plist')
MINIMAL = PREV / 'config-bootargs-candidate.plist'
GUID = '7C436110-AB2A-4BBB-A880-FE41995C9F82'
EXPECTED_SOURCE = '17de5a5f57d0b1c66511a9f8d88433c855637e1105975affd16f6aed7b3682b3'
EXPECTED_MINIMAL = 'c145ff43c580e320d9b9b48852022829b906c8251327ebbf8695fb53ca8cc7db'
VALIDATOR = Path(r'D:\Administrator\MyDocuments\ChatGPT\黑苹果\检查备份-20261129-150330\校验工具\ocvalidate-1.0.9-matched.exe')
EXPECTED_VALIDATOR = 'a7cc577a8a83d5cee05071925d89897a3cf6a17e477caa8d49d2f1ca5f1a7b98'
EXPECTED_ARCHIVE = '67c6e84c9a548718830a728b96e5bd5f9f83a6c67251783220707a34812f7cfa'
sha = lambda b: hashlib.sha256(b).hexdigest()

def save(name, data):
    p = OUT / name
    assert p.parent == OUT
    if p.exists():
        previous = p.read_bytes()
        if previous != data:
            raise RuntimeError('Existing output differs; preserve for review: ' + str(p))
    else:
        p.write_bytes(data)
    return p

def diff(a, b, path=''):
    if type(a) is not type(b): return [{'path': path, 'kind': 'type'}]
    if isinstance(a, dict):
        if a.keys() != b.keys(): return [{'path': path, 'kind': 'keys'}]
        return [row for k in a for row in diff(a[k], b[k], path + '/' + k)]
    if isinstance(a, list):
        if len(a) != len(b): return [{'path': path, 'kind': 'length'}]
        return [row for i,(x,y) in enumerate(zip(a,b)) for row in diff(x,y,path + '/' + str(i))]
    return [] if a == b else [{'path': path, 'before': a, 'after': b}]

original = SOURCE.read_bytes(); minimal_bytes = MINIMAL.read_bytes()
assert sha(original) == EXPECTED_SOURCE, 'Live source changed; stop without generating candidate'
assert sha(minimal_bytes) == EXPECTED_MINIMAL, 'Existing minimal candidate changed'
a = plistlib.loads(original); b = plistlib.loads(minimal_bytes)
minimal_diff = diff(a,b)
assert [d['path'] for d in minimal_diff] == ['/NVRAM/Add/' + GUID + '/boot-args']
old = a['NVRAM']['Add'][GUID]['boot-args']; encoded, sep, tail = old.partition(' ')
assert sep and isinstance(old,str)
decoded = base64.b64decode(encoded,validate=True).decode('ascii')
assert re.fullmatch(r'[A-Za-z0-9_ =,./:\-]+',decoded)
argkey = lambda x: x.split('=',1)[0]
tail_tokens = tail.split(); decoded_tokens = decoded.split()
assert len({argkey(t) for t in tail_tokens}) == len(tail_tokens)
tail_keys = {argkey(t):t for t in tail_tokens}
assert all(argkey(t) not in tail_keys or tail_keys[argkey(t)] == t for t in decoded_tokens)
added = [t for t in decoded_tokens if argkey(t) not in tail_keys]
assert added == ['-v','debug=0x100','keepsyms=1','-vi2c-force-polling','ctrsmt=full','itlwm_he=1']
expected_args = ' '.join(added + tail_tokens)
assert b['NVRAM']['Add'][GUID]['boot-args'] == expected_args
old_xml = '<string>' + html.escape(old,quote=False) + '</string>'
new_xml = '<string>' + html.escape(expected_args,quote=False) + '</string>'
text = original.decode('utf8'); assert text.count(old_xml) == 1
assert text.replace(old_xml,new_xml,1).encode('utf8') == minimal_bytes, 'Minimal XML changed elsewhere'
assert a['Booter']['Quirks']['ResizeAppleGpuBars'] == 0, 'Unreviewed installer BAR value'
assert a['UEFI']['Quirks']['ResizeGpuBars'] == -1, 'Unreviewed firmware BAR value'
blocks = b['Kernel']['Block']
indices = [i for i,x in enumerate(blocks) if x['Identifier'] == 'com.apple.iokit.IONDRVSupport']
assert len(indices) == 1
index = indices[0]
assert blocks[index]['Enabled'] is True and blocks[index]['Strategy'] == 'Exclude'
assert blocks[index]['MinKernel'] == '' and blocks[index]['MaxKernel'] == ''
# Change the existing Block dictionary in its exact XML location, without reserialization.
mt = minimal_bytes.decode('utf8')
arrays = list(re.finditer(r'<key>Block</key>\s*<array>(.*?)</array>',mt,re.S))
assert len(arrays) == 1
array = arrays[0]
entries = list(re.finditer(r'<dict>(?:(?!</dict>).)*</dict>',array.group(1),re.S))
identified = [m for m in entries if re.search(r'<key>Identifier</key>\s*<string>com\.apple\.iokit\.IONDRVSupport</string>',m.group())]
assert len(identified) == 1
entry = identified[0]
changed_entry, count = re.subn(r'(<key>Enabled</key>\s*)<true/>',r'\1<false/>',entry.group())
assert count == 1
start = array.start(1) + entry.start(); end = array.start(1) + entry.end()
recovery_bytes = (mt[:start] + changed_entry + mt[end:]).encode('utf8')
r = plistlib.loads(recovery_bytes); expected = copy.deepcopy(b)
expected['Kernel']['Block'][index]['Enabled'] = False
assert r == expected
recovery_vs_minimal = diff(b,r); recovery_vs_source = diff(a,r)
assert [d['path'] for d in recovery_vs_minimal] == ['/Kernel/Block/' + str(index) + '/Enabled']
assert len(recovery_vs_source) == 2
# Nothing here edits the live config or deployment files.
snapshot = save('config-current-readonly-snapshot.plist',original)
recovery = save('config-recovery-bootargs-candidate.plist',recovery_bytes)
archive = PREV / 'OpenCore-1.0.9-DEBUG.zip'
assert sha(archive.read_bytes()) == EXPECTED_ARCHIVE
validator_bytes = VALIDATOR.read_bytes(); assert sha(validator_bytes) == EXPECTED_VALIDATOR
with zipfile.ZipFile(archive) as z:
    members = [n for n in z.namelist() if n.endswith('/ocvalidate.exe')]
    assert len(members) == 1
    assert z.read(members[0]) == validator_bytes
validators = []
for label,path in [('live-original',SOURCE),('existing-minimal',MINIMAL),('recovery-candidate',recovery)]:
    log = OUT / ('ocvalidate-' + label + '.txt')
    assert not log.exists(), 'Preserve prior validator log'
    with log.open('wb') as output:
        proc = subprocess.run([str(VALIDATOR),str(path)],stdout=output,stderr=subprocess.STDOUT,check=False)
    output_text = log.read_text('utf8',errors='replace')
    validators.append({'label':label,'config':str(path),'returncode':proc.returncode,'output':output_text,'log':str(log)})
    assert proc.returncode == 0 and 'No issues found' in output_text
assert SOURCE.read_bytes() == original, 'Live source changed during verification'
summary = {
    'time':datetime.datetime.now().astimezone().isoformat(),
    'scope':'Read-only live sources; new outputs under audit-round3; no deployment, EFI execution, installer execution or reboot',
    'source':{'path':str(SOURCE),'sha256':sha(original),'bytes':len(original),'snapshot':str(snapshot)},
    'existing_minimal':{'path':str(MINIMAL),'sha256':sha(minimal_bytes),'bytes':len(minimal_bytes),'changed_leaf_paths':[d['path'] for d in minimal_diff], 'added_literal_parameters':added,'literal_tail_order_preserved':True,'strict_base64_decoding':True,'xml_changes_only_boot_args_string':True},
    'recovery_candidate':{'path':str(recovery),'sha256':sha(recovery_bytes),'bytes':len(recovery_bytes),'versus_minimal':recovery_vs_minimal,'versus_live_leaf_paths':[d['path'] for d in recovery_vs_source],'xml_changes_only_existing_block_enabled_boolean_and_prior_boot_args':True,'purpose':'ONLY an installer/recovery framebuffer experiment; not a replacement default for the installed NullMoth system; no deployment'},
    'recovery_related_settings':{'ResizeAppleGpuBars':r['Booter']['Quirks']['ResizeAppleGpuBars'],'ResizeGpuBars':r['UEFI']['Quirks']['ResizeGpuBars'],'SecureBootModel':r['Misc']['Security']['SecureBootModel'],'IONDRVSupport_block_index':index,'IONDRVSupport_original':blocks[index],'IONDRVSupport_candidate':r['Kernel']['Block'][index],'NVRAM_Delete_boot_args':('boot-args' in r['NVRAM']['Delete'].get(GUID,[]))},
    'validator':{'path':str(VALIDATOR),'sha256':sha(validator_bytes),'archive':str(archive),'archive_sha256':EXPECTED_ARCHIVE,'byte_equal_to_pinned_archive':True,'is_windows_executable_not_efi':True},
    'validation':validators,'live_source_unchanged_at_end':True,
    'limits':['ocvalidate verifies OpenCore configuration schema, not macOS display/network success','Existing BIOS Above4G/CSM/ReBAR settings were not independently measured by this config check','Existing installed APFS NullMoth drivers must be tested with their installed-system configuration separately']
}
# Deliberately omit the opaque malformed token, full boot-args and platform serial identities.
json_bytes = json.dumps(summary,ensure_ascii=False,indent=2).encode('utf8')
save('config-round3-verification.json',json_bytes)
print(json.dumps(summary,ensure_ascii=True,indent=2))
