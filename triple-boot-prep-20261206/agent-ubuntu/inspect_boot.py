"""Read USB boot artifacts and source text; write evidence only alongside this script."""
import ctypes as C, hashlib, json, re, struct, sys, importlib.util, io, tarfile, gzip, lzma, zlib
from ctypes import wintypes as W
from pathlib import Path
from datetime import datetime
OUT=Path(__file__).resolve().parent
K=C.WinDLL('kernel32',use_last_error=True)
K.CreateFileW.argtypes=[W.LPCWSTR,W.DWORD,W.DWORD,C.c_void_p,W.DWORD,W.DWORD,W.HANDLE]; K.CreateFileW.restype=W.HANDLE
K.ReadFile.argtypes=[W.HANDLE,C.c_void_p,W.DWORD,C.POINTER(W.DWORD),C.c_void_p]; K.ReadFile.restype=W.BOOL
K.CloseHandle.argtypes=[W.HANDLE]
h=K.CreateFileW('\\\\.\\G:',0x80000000,7,None,3,0,None)
if h==C.c_void_p(-1).value: raise C.WinError(C.get_last_error())
buf=C.create_string_buffer(512); got=W.DWORD()
try:
    if not K.ReadFile(h,buf,512,C.byref(got),None): raise C.WinError(C.get_last_error())
finally: K.CloseHandle(h)
b=buf.raw
serial=struct.unpack_from('<I',b,67)[0]
result={'timestamp':datetime.now().astimezone().isoformat(),'read_only':True,'usb_boot_sector_bytes_read':got.value,
        'fat_boot_signature':b[510:512].hex(),'fat_type':b[82:90].decode('ascii','replace').strip(),
        'fat_volume_label':b[71:82].decode('ascii','replace').strip(),'fat_serial_hex':f'{serial:08X}',
        'linux_fat_uuid':f'{serial>>16:04X}-{serial&65535:04X}','python_version':sys.version,'efi':{}}
for name in ['bootx64.efi','grubx64.efi','mmx64.efi']:
    p=Path('G:/EFI/boot')/name; data=p.read_bytes()
    pe=struct.unpack_from('<I',data,0x3c)[0]
    nsections=struct.unpack_from('<H',data,pe+6)[0]
    optional=struct.unpack_from('<H',data,pe+20)[0]
    sections=[]; cfgs=[]; modules=[]; memdisk_configs=[]
    for i in range(nsections):
        s=pe+24+optional+40*i
        secname=data[s:s+8].rstrip(b'\0').decode('ascii','replace')
        virtual_size,virtual_address,size,offset=struct.unpack_from('<IIII',data,s+8)
        sections.append({'name':secname,'size':size,'offset':offset})
        if secname in ['mods','.mods']:
            # GRUB module headers contain type uint32,size uint32; config records are type 2.
            section=data[offset:offset+size]
            (OUT/(name+'-mods.bin')).write_bytes(section)
            magic,pad,start,end=struct.unpack_from('<IIQQ',section,0)
            pos=start
            while magic==0x676d696d and pos+8<=min(end,len(section)):
                mod_type,mod_size=struct.unpack_from('<II',section,pos)
                if mod_size<8 or pos+mod_size>len(section): break
                body=section[pos+8:pos+mod_size]
                modrow={'type':mod_type,'size':mod_size}
                if mod_type in [2,3]: modrow['text']=body.rstrip(b'\0').decode('ascii','replace')
                if mod_type==1:
                    modrow['header_hex']=body[:96].hex()
                    if body.startswith(b'hsqs'):
                        modrow['format']='SquashFS'
                        for m in re.finditer(re.escape(b'\xfd7zXZ\x00'),body):
                            try:
                                dec=lzma.LZMADecompressor().decompress(body[m.start():],max_length=8*1024*1024)
                                if b'search' in dec and (b'grub.cfg' in dec or b'configfile' in dec):
                                    memdisk_configs.append({'path':'SquashFS decompressed XZ stream','compressed_offset':m.start(),'text':dec.decode('utf-8','replace')})
                            except lzma.LZMAError: pass
                    for tar_data in [body,body.rstrip(b'\0')]:
                        try:
                            with tarfile.open(fileobj=io.BytesIO(tar_data),mode='r:*') as tf:
                                modrow['memdisk_members']=tf.getnames()
                                for member in tf.getmembers():
                                    if member.isfile() and member.name.endswith('.cfg'):
                                        text=tf.extractfile(member).read().decode('utf-8','replace')
                                        memdisk_configs.append({'path':member.name,'text':text})
                            break
                        except tarfile.TarError: pass
                if mod_type!=0: modules.append(modrow)
                pos+=mod_size
            for m in re.finditer(rb'[\x09\x0a\x0d\x20-\x7e]{8,}',section):
                text=m.group().decode('ascii')
                if any(x in text.lower() for x in ['search','prefix','grub.cfg','casper','/.disk','111f']): cfgs.append(text)
    strings=[m.group().decode('ascii') for m in re.finditer(rb'[\x09\x0a\x0d\x20-\x7e]{8,}',data)]
    relevant=[s for s in strings if any(t in s.lower() for t in ['search --','search.file','search.fs_uuid','set prefix','/.disk/info','/boot/grub/grub.cfg','/casper/','111f-3a1c'])]
    result['efi'][name]={'size':len(data),'sha256':hashlib.sha256(data).hexdigest(),'dos_header':data[:2].decode('ascii'),
        'pe_header':data[pe:pe+4].hex(),'machine':f'{struct.unpack_from("<H",data,pe+4)[0]:04x}',
        'sections':sections,'special_modules':modules,'memdisk_configs':memdisk_configs,'embedded_config_candidates':cfgs,'relevant_strings':relevant}
result['grub_cfg']=Path('G:/boot/grub/grub.cfg').read_text(encoding='utf-8-sig')
result['loopback_cfg']=Path('G:/boot/grub/loopback.cfg').read_text(encoding='utf-8-sig')
(OUT/'boot-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
for name in ['official-nvidia-drivers.html','official-nvidia-kernel-modules.html','official-iwlwifi.html']:
    p=OUT/name
    html=p.read_text(encoding='utf-8')
    text=re.sub(r'<(script|style)\b.*?</\1>','',html,flags=re.S|re.I)
    text=re.sub(r'</?(p|h[1-6]|li|div|tr|pre|section|ul|ol|br)\b[^>]*>','\n',text,flags=re.I)
    text=re.sub(r'<[^>]*>','',text)
    import html as htmlmodule
    text=htmlmodule.unescape(text)
    text='\n'.join(line.strip() for line in text.splitlines() if line.strip())
    (OUT/(name+'.txt')).write_text(text,encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
