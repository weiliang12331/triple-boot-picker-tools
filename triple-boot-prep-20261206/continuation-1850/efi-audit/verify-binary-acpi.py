from pathlib import Path
import json,struct,ctypes,hashlib,plistlib,re
OUT=Path(__file__).resolve().parent;WS=OUT.parents[2]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
# Read-only Win32 firmware API. Never invokes SetFirmwareEnvironmentVariable.
get=ctypes.WinDLL('kernel32',use_last_error=True).GetSystemFirmwareTable
get.argtypes=[ctypes.c_uint,ctypes.c_uint,ctypes.c_void_p,ctypes.c_uint];get.restype=ctypes.c_uint
fw={}
for sig in ['APIC','FACP','DMAR']:
    tid=int.from_bytes(sig.encode(),'little');n=get(0x41435049,tid,None,0)
    r={'read_length':n,'last_error':ctypes.get_last_error() if not n else None}
    if n:
        buf=ctypes.create_string_buffer(n);actual=get(0x41435049,tid,buf,n);b=buf.raw[:actual]
        p=OUT/(sig+'-winapi.aml');p.write_bytes(b);r.update(file=p.name,sha256=sha(p),checksum=sum(b)%256)
        if sig=='APIC':
            entries=[];off=44
            while off+2<=len(b):
                typ,ln=b[off:off+2]
                if ln<2:break
                raw=b[off:off+ln];ent={'type':typ,'length':ln}
                if typ==0 and ln>=8:ent.update(uid=raw[2],apic_id=raw[3],flags=struct.unpack_from('<I',raw,4)[0])
                if typ==9 and ln>=16:ent.update(apic_id=struct.unpack_from('<I',raw,4)[0],flags=struct.unpack_from('<I',raw,8)[0],uid=struct.unpack_from('<I',raw,12)[0])
                if 'flags'in ent:ent['enabled']=bool(ent['flags']&1)
                entries.append(ent);off+=ln
            r.update(entries=entries,enabled_uids=[e['uid'] for e in entries if e.get('enabled')],disabled_uids=[e['uid'] for e in entries if 'uid'in e and not e.get('enabled')])
        if sig=='FACP' and len(b)>=116:r.update(flags=hex(struct.unpack_from('<I',b,112)[0]),low_power_s0_idle_capable=bool(struct.unpack_from('<I',b,112)[0]&(1<<21)))
    fw[sig]=r

def macho_symbols(p):
    b=p.read_bytes();start=0
    if b[:4]==b'\xca\xfe\xba\xbe':
        for i in range(struct.unpack_from('>I',b,4)[0]):
            c,st,off,ln,align=struct.unpack_from('>IIIII',b,8+20*i)
            if c==0x1000007:start=off;break
    assert b[start:start+4]==b'\xcf\xfa\xed\xfe'
    ncmds=struct.unpack_from('<I',b,start+16)[0];pos=start+32;sym=None
    for _ in range(ncmds):
        cmd,ln=struct.unpack_from('<II',b,pos)
        if cmd==2:sym=struct.unpack_from('<IIII',b,pos+8)
        pos+=ln
    names=[]
    if sym:
        so,ns,sto,sts=sym
        for i in range(ns):
            si,typ,sect,desc,val=struct.unpack_from('<IBBHQ',b,start+so+i*16)
            end=b.find(b'\0',start+sto+si,start+sto+sts)
            name=b[start+sto+si:end].decode('ascii','replace')
            if 'VoodooI2CPCI' in name:names.append({'symbol':name,'defined':bool(typ&0x0e),'type':typ,'section':sect})
    return {'file_sha256':sha(p),'class_string_lake':b'VoodooI2CPCILakeController\0' in b,'class_string_plain':b'VoodooI2CPCIController\0' in b,'symbols':names}
bins={}
for label,base in [('live',Path('H:/EFI/OC')),('old_tahoe',WS/'EFI-MECHREVO-255HX-RTX5060-Tahoe26/EFI/OC')]:
    bins[label]=macho_symbols(base/'Kexts/VoodooI2C.kext/Contents/MacOS/VoodooI2C')
# Compare registry-exposed tables to EFI add tables, which can prove this Windows snapshot already sees injected SSDTs.
reg=json.loads((OUT/'acpi-registry-readonly.json').read_text(encoding='utf-8-sig'));comparisons=[]
for t in reg:
    p=OUT/t['File'];matches=[]
    if t['Signature']!='SSDT':continue
    for base in [Path('H:/EFI/OC/ACPI'),WS/'EFI-MECHREVO-255HX-RTX5060-Tahoe26/EFI/OC/ACPI']:
        for src in base.glob('*.aml'):
            if sha(src)==sha(p):matches.append(str(src))
    if matches:comparisons.append({'registry_table':p.name,'efi_byte_identical_matches':matches})
result={'firmware_api':fw,'macho_i2c':bins,'registry_efi_table_matches':comparisons,'evidence_boundary':'Current Windows ACPI tables include OpenCore-added SSDTs; they are the OS-visible tables, not a pristine raw BIOS dump.'}
(OUT/'binary-acpi-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'firmware_tables':{k:{a:v for a,v in x.items() if a!='entries'} for k,x in fw.items()},'i2c_class_presence':{k:{a:v for a,v in x.items() if a!='symbols'} for k,x in bins.items()},'injected_ssdt_matches':len(comparisons)},ensure_ascii=False,indent=2))
