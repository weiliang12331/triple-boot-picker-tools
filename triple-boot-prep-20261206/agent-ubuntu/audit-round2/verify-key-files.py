"""Round-2 fresh USB key-file reread only. Writes only alongside this script."""
import ctypes as C
from ctypes import wintypes as W
import hashlib,json,struct
from pathlib import Path
from datetime import datetime
OUT=Path(__file__).resolve().parent
BASE=OUT.parent
USB=Path('G:/')
def now(): return datetime.now().astimezone().isoformat()
def digest(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
identity=json.loads((OUT/'current-usb-identity.json').read_text('utf-8-sig'))
assert identity['IdentityMatches']
previous=json.loads((BASE/'media-audit.json').read_text('utf-8-sig'))
previous_rows=[json.loads(x) for x in (BASE/'usb-file-hashes.jsonl').read_text('utf-8-sig').splitlines()]
manifest_path=Path(previous['manifest_path'])
manifest=json.loads(manifest_path.read_text('utf-8-sig'))
source={x['path']:x for x in manifest['files']}
K=C.WinDLL('kernel32',use_last_error=True)
K.CreateFileW.argtypes=[W.LPCWSTR,W.DWORD,W.DWORD,C.c_void_p,W.DWORD,W.DWORD,W.HANDLE];K.CreateFileW.restype=W.HANDLE
K.ReadFile.argtypes=[W.HANDLE,C.c_void_p,W.DWORD,C.POINTER(W.DWORD),C.c_void_p];K.ReadFile.restype=W.BOOL
K.CloseHandle.argtypes=[W.HANDLE]
K.VirtualAlloc.argtypes=[C.c_void_p,C.c_size_t,W.DWORD,W.DWORD];K.VirtualAlloc.restype=C.c_void_p
K.VirtualFree.argtypes=[C.c_void_p,C.c_size_t,W.DWORD]
CHUNK=4*1024*1024
buf=K.VirtualAlloc(None,CHUNK,0x3000,0x04)
assert buf

def fresh_hash(path):
    size=path.stat().st_size; h=hashlib.sha256(); n=0
    handle=K.CreateFileW(str(path),0x80000000,7,None,3,0x20000000|0x08000000,None)
    if handle==C.c_void_p(-1).value: raise C.WinError(C.get_last_error())
    try:
        while n<size:
            want=min(CHUNK,((size-n+511)//512)*512);got=W.DWORD()
            if not K.ReadFile(handle,buf,want,C.byref(got),None): raise C.WinError(C.get_last_error())
            take=min(got.value,size-n)
            if not take: raise IOError('unexpected EOF')
            h.update(C.string_at(buf,take));n+=take
        return n,h.hexdigest()
    finally:K.CloseHandle(handle)
result={'started_at':now(),'read_only':True,'scope':'Fresh key-file no-buffering reread; full 951 audit below is inherited evidence from 18:05:55–18:07:07, not rerun',
        'method':'CreateFileW GENERIC_READ, OPEN_EXISTING, FILE_FLAG_NO_BUFFERING|FILE_FLAG_SEQUENTIAL_SCAN, aligned 4MiB buffer and 512-byte reads',
        'identity_timestamp':identity['Timestamp'],
        'prior_full_audit':{'started_at':previous['started_at'],'completed_at':previous['completed_at'],'all_951_match':previous['all_951_match'],
             'log_rows':len(previous_rows),'log_all_match':all(x.get('match') is True for x in previous_rows),'log_bytes':sum(x.get('bytes',0) for x in previous_rows),
             'log_paths_equal_manifest':{x['path'] for x in previous_rows}==set(source),'manifest_sha256_now':digest(manifest_path),
             'audit_json_sha256':digest(BASE/'media-audit.json'),'hash_log_sha256':digest(BASE/'usb-file-hashes.jsonl')},'files':[]}
paths=['.disk/info','boot/grub/grub.cfg','boot/grub/loopback.cfg','EFI/boot/bootx64.efi','EFI/boot/grubx64.efi','EFI/boot/mmx64.efi','casper/vmlinuz','casper/initrd','casper/minimal.standard.live.manifest.full']
try:
    for rel in paths:
        p=USB/rel;n,h=fresh_hash(p);e=source[rel]
        row={'path':rel,'bytes':n,'sha256':h,'expected_bytes':e['bytes'],'expected_sha256':e['sha256'],'match':n==e['bytes'] and h==e['sha256']}
        if rel.endswith('.efi'):
            b=p.read_bytes();off=struct.unpack_from('<I',b,0x3c)[0]
            row['pe']={'dos_magic':b[:2].decode(),'signature_hex':b[off:off+4].hex(),'machine_hex':f'{struct.unpack_from("<H",b,off+4)[0]:04x}'}
        result['files'].append(row)
    # Volume boot sector opened with GENERIC_READ only. Never write/lock/mount.
    h=K.CreateFileW('\\\\.\\G:',0x80000000,7,None,3,0,None)
    if h==C.c_void_p(-1).value: raise C.WinError(C.get_last_error())
    try:
        got=W.DWORD()
        if not K.ReadFile(h,buf,512,C.byref(got),None): raise C.WinError(C.get_last_error())
        sector=C.string_at(buf,got.value)
        result['fat_boot_sector']={'bytes_read':len(sector),'boot_signature_hex':sector[510:512].hex(),'fat_type':sector[82:90].decode().strip(),
            'volume_serial_hex':f'{struct.unpack_from("<I",sector,67)[0]:08X}'}
    finally:K.CloseHandle(h)
    result['grub_cfg']=(USB/'boot/grub/grub.cfg').read_text('utf-8-sig')
    result['disk_info']=(USB/'.disk/info').read_text('utf-8-sig').strip()
    result['all_fresh_key_files_match']=all(x['match'] for x in result['files'])
finally:
    K.VirtualFree(buf,0,0x8000)
    result['completed_at']=now()
    (OUT/'current-key-files.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
