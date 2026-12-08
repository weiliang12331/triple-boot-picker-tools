"""Read-only boot preparation evidence collector. Writes only next to this script.
No firmware/system/ESP writes and no EFI or package binary execution.
Run using Python 3: python audit_readonly.py
"""
import hashlib, json, pathlib, plistlib, re, struct, tarfile, datetime
OUT = pathlib.Path(__file__).resolve().parent
BACKUP = pathlib.Path(r'D:\Administrator\Desktop\2026-12-5黑苹果备份')
ROOT = pathlib.Path('H:/')

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''): h.update(b)
    return h.hexdigest()

def clean(x):
    if isinstance(x,bytes):return {'hex':x.hex(),'little_endian':int.from_bytes(x,'little') if len(x)<=8 else None}
    if isinstance(x,dict):return {k:('[redacted]' if k.lower() in ('password','ssid') else clean(v)) for k,v in x.items()}
    if isinstance(x,(tuple,list)):return [clean(v) for v in x]
    return x

def pe(p):
    b=p.read_bytes()
    if b[:2]!=b'MZ':return {'format':'not PE','size':len(b)}
    ptr=struct.unpack_from('<I',b,0x3c)[0]
    if b[ptr:ptr+4]!=b'PE\0\0':return {'format':'bad PE'}
    machine=struct.unpack_from('<H',b,ptr+4)[0]
    subsystem=struct.unpack_from('<H',b,ptr+24+68)[0]
    return {'format':'PE','machine':hex(machine),'arch':{0x8664:'x86_64',0x14c:'IA32',0xaa64:'ARM64'}.get(machine),'subsystem':subsystem,'size':len(b),'sha256':sha(p)}

def macho(p):
    with p.open('rb') as f:b=f.read(4096)
    if b[:4] in (b'\xcf\xfa\xed\xfe',b'\xce\xfa\xed\xfe'):
        cpu=struct.unpack_from('<I',b,4)[0];return {'format':'MachO','cpu':hex(cpu),'x86_64':cpu==0x1000007}
    if b[:4]==b'\xca\xfe\xba\xbe':
        n=struct.unpack_from('>I',b,4)[0];cpus=[struct.unpack_from('>I',b,8+i*20)[0] for i in range(n)]
        return {'format':'FAT','cpu':[hex(c) for c in cpus],'x86_64':0x1000007 in cpus}
    return {'format':'other','magic':b[:4].hex()}

def config(p,oc_root=None):
    c=plistlib.loads(p.read_bytes()); oc=oc_root or p.parent; deps=[]; identifiers={}; errors=[]
    for item in c['ACPI']['Add']:
        if item.get('Enabled'):
            q=oc/'ACPI'/item['Path']; deps.append({'kind':'ACPI','path':str(q),'exists':q.is_file()})
            if q.is_file():
                b=q.read_bytes();deps[-1]['checksum_ok']=sum(b)%256==0;deps[-1]['declared_size_ok']=struct.unpack_from('<I',b,4)[0]==len(b)
    for kind,key,folder in [('driver','Drivers','Drivers')]:
        for item in c['UEFI'][key]:
            if isinstance(item,str):item={'Path':item,'Enabled':True}
            if item.get('Enabled'):
                q=oc/folder/item['Path'];deps.append({'kind':kind,'path':str(q),'exists':q.is_file()})
                if q.is_file():deps[-1]['pe']=pe(q)
    for item in c['Misc']['Tools']:
        if item.get('Enabled'):
            q=oc/'Tools'/item['Path'];deps.append({'kind':'tool','path':str(q),'exists':q.is_file(),'arguments':item.get('Arguments')})
            if q.is_file():deps[-1]['pe']=pe(q)
    adds=c['Kernel']['Add']
    for index,item in enumerate(adds):
        bundle=oc/'Kexts'/item['BundlePath']; q=bundle/item['PlistPath']
        d={'kind':'kext','index':index,'enabled':item['Enabled'],'bundle':item['BundlePath'],'plist_exists':q.is_file(),'min':item['MinKernel'],'max':item['MaxKernel']}
        if q.is_file():
            info=plistlib.loads(q.read_bytes());d.update(id=info.get('CFBundleIdentifier'),version=info.get('CFBundleVersion'),libraries=info.get('OSBundleLibraries',{}),personalities={name:{k:v for k,v in personality.items() if k in ('IOPCIMatch','IOPCIPrimaryMatch','IOProviderClass','IOClass','IONameMatch')} for name,personality in info.get('IOKitPersonalities',{}).items()})
            if item['Enabled']:identifiers.setdefault(d['id'],[]).append(index)
        if item.get('ExecutablePath'):
            q=bundle/item['ExecutablePath'];d['executable_exists']=q.is_file()
            if q.is_file():d['macho']=macho(q)
        deps.append(d)
    for d in deps:
        if d['kind']=='kext' and d['enabled']:
            for lib,version in d.get('libraries',{}).items():
                if lib in identifiers and min(identifiers[lib])>d['index']:errors.append({'kind':'dependency_order','kext':d['bundle'],'requires':lib,'provider_index':identifiers[lib]})
    props=clean(c.get('DeviceProperties',{}))
    nv=clean(c['NVRAM'])
    # Do not copy machine identity secrets into the report.
    for entry in nv.get('Add',{}).values():
        for key in list(entry):
            if key in ('MLB','ROM','system-id'):entry[key]='[redacted]'
    return {'path':str(p),'sha256':sha(p),'dependencies':clean(deps),'dependency_errors':errors,'duplicate_enabled_bundle_ids':{k:v for k,v in identifiers.items() if len(v)>1},'settings':{'ACPI_Delete':clean(c['ACPI']['Delete']),'Booter_Quirks':c['Booter']['Quirks'],'Kernel_Emulate':clean(c['Kernel']['Emulate']),'Kernel_Quirks':c['Kernel']['Quirks'],'Kernel_Block':clean(c['Kernel']['Block']),'Kernel_Patch':clean(c['Kernel']['Patch']),'Misc':clean(c['Misc']),'NVRAM':nv,'UEFI':clean(c['UEFI']),'DeviceProperties':props,'SystemProductName':c['PlatformInfo']['Generic'].get('SystemProductName')},'efi_binaries':{str(q.relative_to(oc.parent)):pe(q) for q in oc.parent.rglob('*.efi') if 'Microsoft' not in q.parts}}

def chunklist(dmg,chunk):
    b=chunk.read_bytes()
    magic,hdr,vers,method,sigmethod,reserved,count,offset,sigoffset=struct.unpack_from('<4sIBBBBQQQ',b)
    result={'magic':magic.decode('ascii',errors='replace'),'header_size':hdr,'version':vers,'chunk_method':method,'signature_method':sigmethod,'chunk_count':count,'chunk_offset':offset,'signature_offset':sigoffset,'signature_validated':False,'sha256':sha(dmg),'dmg_size':dmg.stat().st_size,'bad_chunks':[]}
    if magic!=b'CNKL' or count>1000000:return result
    total=0
    with dmg.open('rb') as f:
        for i in range(count):
            length=struct.unpack_from('<I',b,offset+i*36)[0];want=b[offset+i*36+4:offset+i*36+36];data=f.read(length);total+=length
            if len(data)!=length or hashlib.sha256(data).digest()!=want:result['bad_chunks'].append(i)
        result['chunk_total_matches_file']=total==dmg.stat().st_size
        f.seek(-512,2);trailer=f.read()
        result['udif_footer']=trailer[:4].decode('ascii',errors='replace')
        if trailer[:4]==b'koly':
            xo,xl=struct.unpack_from('>QQ',trailer,216);result.update(udif_xml_offset=xo,udif_xml_length=xl)
            f.seek(xo);xml=f.read(xl)
            try:result['udif_plist_keys']=list(plistlib.loads(xml).keys())
            except Exception as e:result['udif_xml_error']=str(e)
    return result

def checksums(pkg):
    rows=[]
    for n,line in enumerate((pkg/'SHA256SUMS').read_text('utf8').splitlines(),1):
        m=re.match(r'^([0-9a-fA-F]{64}) [ *](.*)$',line)
        if not m:rows.append({'line':n,'malformed':line});continue
        expected,name=m.groups();q=pkg/name
        rows.append({'path':name,'exists':q.is_file(),'matches':q.is_file() and sha(q)==expected.lower()})
    manifest=[x for x in (pkg/'MANIFEST.txt').read_text('utf8').splitlines() if x]
    return {'sha256sum_entries':len(rows),'hash_failures':[r for r in rows if not r.get('matches')],'manifest_count':len(manifest),'manifest_missing':[x for x in manifest if not (pkg/x).is_file()]}

result={'time':datetime.datetime.now().astimezone().isoformat(),'readonly_sources':[str(ROOT),str(BACKUP)],'configurations':[],'recoveries':{},'nullmoth':{},'logs':{}}
for path in [ROOT/'EFI/OC/config.plist',BACKUP/'EFI/OC/config.plist',BACKUP/'Internal-EFI-H/OC/config.plist']:
    try:result['configurations'].append(config(path))
    except Exception as e:result['configurations'].append({'path':str(path),'error':str(e)})
candidate=OUT/'config-bootargs-candidate.plist'
if candidate.exists():
    try:result['configurations'].append(config(candidate,ROOT/'EFI/OC'))
    except Exception as e:result['configurations'].append({'path':str(candidate),'error':str(e)})
for label,path in [('current',ROOT/'com.apple.recovery.boot'),('backup',BACKUP/'com.apple.recovery.boot')]:
    try:result['recoveries'][label]=chunklist(path/'BaseSystem.dmg',path/'BaseSystem.chunklist')
    except Exception as e:result['recoveries'][label]={'error':str(e)}
for label,path in [('current',ROOT/'NullMoth'),('backup',BACKUP/'NullMoth')]:
    try:
        profile=json.loads((path/'system-profile.json').read_text('utf8'))
        expected=profile.get('efi_sha256',{}); mismatches=[]
        efi=ROOT/'EFI' if label=='current' else BACKUP/'EFI'
        for name,expectedsha in expected.items():
            p=efi/name
            if not p.is_file() or sha(p)!=expectedsha:mismatches.append({'path':name,'exists':p.is_file(),'sha256':sha(p) if p.is_file() else None})
        result['nullmoth'][label]={'checksums':checksums(path/'pkgroot'),'archives':{p.name:sha(p) for p in [path/'nullmoth-nvidia-2.6.5.tar.gz',path/'1401-Mac-2.6.5.zip']},'profile_expected_files':len(expected),'profile_efi_mismatches':mismatches,'app_info':clean(plistlib.loads((path/'1401.app/Contents/Info.plist').read_bytes()))}
    except Exception as e:result['nullmoth'][label]={'error':str(e)}
for path in [*ROOT.glob('opencore-*.txt'),*BACKUP.glob('opencore-*.txt')]:
    text=path.read_bytes().rstrip(b'\0').decode('utf8',errors='replace')
    lines=text.splitlines(); result['logs'][str(path)]={'last_lines':lines[-8:],'version':re.findall(r'OpenCore (?:DBG|REL)-[^\r\n]+',text)[:1],'exit_boot_services':'[EB|LOG:EXITBS:START]' in text,'recovery_1401':'Registering entry 1401 [AppleRecv' in text,'injection_errors':[x for x in lines if 'injection' in x and ('Failed' in x or 'Not Found' in x)],'sha256':sha(path)}
(OUT/'audit-data.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'configurations':[{'path':c['path'],'error':c.get('error'),'deps':len(c.get('dependencies',[])),'missing':[d for d in c.get('dependencies',[]) if d.get('enabled',True) and (d.get('exists') is False or d.get('plist_exists') is False or d.get('executable_exists') is False)],'dependency_errors':c.get('dependency_errors'),'duplicates':c.get('duplicate_enabled_bundle_ids')} for c in result['configurations']],'recoveries':result['recoveries'],'nullmoth':result['nullmoth'],'log_count':len(result['logs']),'output':str(OUT/'audit-data.json')},ensure_ascii=True,indent=2))
