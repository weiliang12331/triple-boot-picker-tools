"""Read-only ISO/USB content audit; output confined to this script's directory.
USB files use Win32 FILE_FLAG_NO_BUFFERING with aligned buffers. No device writes.
"""
import ctypes as C
from ctypes import wintypes as W
import hashlib, json, os, struct, time
from pathlib import Path
from datetime import datetime

OUT = Path(__file__).resolve().parent
OLD = Path(r'D:\Administrator\Desktop\Ubuntu写盘验证-2026-12-6')
ISO = Path(r'E:\ubuntu-26.04.1-desktop-amd64.iso')
USB = Path('G:/')
EXPECTED_ISO = '601e30fbf5d97759367c632e2c33630665039b7e2158fd068403da3ccf1bda1f'
K = C.WinDLL('kernel32', use_last_error=True)
K.CreateFileW.argtypes = [W.LPCWSTR,W.DWORD,W.DWORD,C.c_void_p,W.DWORD,W.DWORD,W.HANDLE]
K.CreateFileW.restype = W.HANDLE
K.ReadFile.argtypes = [W.HANDLE,C.c_void_p,W.DWORD,C.POINTER(W.DWORD),C.c_void_p]
K.ReadFile.restype = W.BOOL
K.CloseHandle.argtypes = [W.HANDLE]
K.VirtualAlloc.argtypes = [C.c_void_p,C.c_size_t,W.DWORD,W.DWORD]
K.VirtualAlloc.restype = C.c_void_p
K.VirtualFree.argtypes = [C.c_void_p,C.c_size_t,W.DWORD]
K.GetDiskFreeSpaceW.argtypes = [W.LPCWSTR,C.POINTER(W.DWORD),C.POINTER(W.DWORD),C.POINTER(W.DWORD),C.POINTER(W.DWORD)]
spc,bps,free,total = W.DWORD(),W.DWORD(),W.DWORD(),W.DWORD()
if not K.GetDiskFreeSpaceW(str(USB),C.byref(spc),C.byref(bps),C.byref(free),C.byref(total)):
    raise C.WinError(C.get_last_error())
CHUNK = 4*1024*1024
buf = K.VirtualAlloc(None,CHUNK,0x3000,0x04)
if not buf: raise C.WinError(C.get_last_error())

def usb_hash(p):
    size = p.stat().st_size
    h = hashlib.sha256()
    if not size: return h.hexdigest(), 0
    handle = K.CreateFileW(str(p),0x80000000,0x7,None,3,0x20000000|0x08000000,None)
    if handle == C.c_void_p(-1).value: raise C.WinError(C.get_last_error())
    done = 0
    try:
        while done < size:
            want = min(CHUNK, ((size-done+bps.value-1)//bps.value)*bps.value)
            got = W.DWORD()
            if not K.ReadFile(handle,buf,want,C.byref(got),None): raise C.WinError(C.get_last_error())
            n = min(got.value,size-done)
            if not n: raise IOError(f'unexpected EOF: {p}')
            h.update(C.string_at(buf,n)); done += n
        return h.hexdigest(), done
    finally:
        K.CloseHandle(handle)

def file_hash(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for part in iter(lambda:f.read(8*1024*1024),b''): h.update(part)
    return h.hexdigest()

def now(): return datetime.now().astimezone().isoformat()

started = now()
manifest_path = OLD/'iso-source-manifest.json'
manifest = json.loads(manifest_path.read_text(encoding='utf-8-sig'))
result = {'started_at':started,'read_only':True,'usb_root':str(USB),'iso_path':str(ISO),
          'manifest_path':str(manifest_path),'manifest_sha256':file_hash(manifest_path),
          'usb_read_method':'CreateFileW GENERIC_READ FILE_SHARE_READ|WRITE|DELETE, OPEN_EXISTING, FILE_FLAG_NO_BUFFERING|FILE_FLAG_SEQUENTIAL_SCAN; aligned VirtualAlloc and sector-multiple ReadFile',
          'bytes_per_sector':bps.value,'source_manifest_count':len(manifest['files']),
          'source_manifest_bytes':sum(x['bytes'] for x in manifest['files'])}
print('Computing whole ISO SHA256...',flush=True)
result['iso_size_bytes'] = ISO.stat().st_size
result['iso_sha256'] = file_hash(ISO)
result['expected_iso_sha256'] = EXPECTED_ISO
result['iso_sha256_match'] = result['iso_sha256']==EXPECTED_ISO
print('ISO SHA256: '+result['iso_sha256'],flush=True)
matched=0; byte_count=0; missing=[]; diffs=[]; errors=[]; checks=[]
try:
    with (OUT/'usb-file-hashes.jsonl').open('w',encoding='utf-8') as log:
        for i,entry in enumerate(manifest['files'],1):
            rel = entry['path']; p = USB/rel
            row = {'path':rel,'expected_bytes':entry['bytes'],'expected_sha256':entry['sha256']}
            if not p.is_file():
                missing.append(rel); row['missing']=True
            else:
                try:
                    actual_hash,n = usb_hash(p)
                    row.update(bytes=n,sha256=actual_hash,match=(n==entry['bytes'] and actual_hash.lower()==entry['sha256'].lower()))
                    byte_count+=n
                    if row['match']: matched+=1
                    else: diffs.append(row)
                except Exception as e:
                    row['error']=repr(e); errors.append(row)
            log.write(json.dumps(row,ensure_ascii=False)+'\n')
            if rel in {'.disk/info','boot/grub/grub.cfg','casper/vmlinuz','casper/initrd','EFI/boot/bootx64.efi','EFI/boot/grubx64.efi','EFI/boot/mmx64.efi'}: checks.append(row)
            if i%100==0: print(f'USB {i}/{len(manifest["files"])}; matched={matched}; bytes={byte_count}',flush=True)
    expected_paths={x['path'].lower() for x in manifest['files']}
    found=[]; walk_errors=[]
    def walk_error(e): walk_errors.append(str(e))
    for root,dirs,files in os.walk(USB,onerror=walk_error):
        for name in files:
            found.append((Path(root)/name).relative_to(USB).as_posix())
    result.update(matched_file_count=matched,usb_bytes_hashed=byte_count,missing_files=missing,differences=diffs,read_errors=errors,
                  key_file_checks=checks,usb_enumerated_file_count=len(found),extra_usb_files=[p for p in found if p.lower() not in expected_paths],enumeration_errors=walk_errors,
                  disk_info=(USB/'.disk/info').read_text(encoding='utf-8-sig').strip(),grub_cfg=(USB/'boot/grub/grub.cfg').read_text(encoding='utf-8-sig'))
    v = (USB/'casper/vmlinuz').read_bytes()
    ver_off=0x200+struct.unpack_from('<H',v,0x20e)[0]
    result['linux_boot_header']={'boot_signature':v[0x1fe:0x200].hex(),'header_signature':v[0x202:0x206].decode('ascii','replace'),
        'kernel_version':v[ver_off:ver_off+512].split(b'\0',1)[0].decode('ascii','replace')}
    with (USB/'casper/initrd').open('rb') as f: initrd_head=f.read(128)
    result['initrd_header_hex']=initrd_head.hex()
    result['all_951_match']=len(manifest['files'])==951 and matched==951 and not missing and not diffs and not errors
finally:
    K.VirtualFree(buf,0,0x8000)
    result['completed_at']=now()
    (OUT/'media-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
