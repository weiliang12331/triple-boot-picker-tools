from pathlib import Path
import json, plistlib, hashlib, struct, re, datetime
OUT=Path(__file__).resolve().parent
WS=OUT.parents[2]
SOURCES={'live':Path('H:/EFI'),'old_tahoe':WS/'EFI-MECHREVO-255HX-RTX5060-Tahoe26'/'EFI'}
SCAN=Path('D:/刷机/黑苹果/1401-3.2.0/扫描/Report.json')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def jsonable(x):
    if isinstance(x,bytes):return {'data_hex':x.hex()}
    if isinstance(x,dict):return {k:jsonable(v) for k,v in x.items()}
    if isinstance(x,(tuple,list)):return [jsonable(v) for v in x]
    return x
def emit(name,data): (OUT/name).write_text(json.dumps(jsonable(data),ensure_ascii=False,indent=2),encoding='utf-8')
def macho(p):
    b=p.read_bytes();arch=[]
    if b[:4]==b'\xcf\xfa\xed\xfe':arch=['x86_64' if struct.unpack_from('<I',b,4)[0]==0x1000007 else 'other64']
    elif b[:4]==b'\xce\xfa\xed\xfe':arch=['i386']
    elif b[:4] in [b'\xca\xfe\xba\xbe',b'\xca\xfe\xba\xbf']:
        stride=20 if b[:4]==b'\xca\xfe\xba\xbe' else 32
        arch=[hex(struct.unpack_from('>I',b,8+i*stride)[0]) for i in range(struct.unpack_from('>I',b,4)[0])]
    return {'architectures':arch,'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b),'class_name_strings':sorted(set(re.findall(rb'VoodooI2C[A-Za-z0-9_]*(?:Controller|Services)',b)) and {s.decode() for s in re.findall(rb'VoodooI2C[A-Za-z0-9_]*(?:Controller|Services)',b)})}
def kernel_allowed(entry,major):
    target=(major,0,0)
    low=tuple(int(x) for x in entry.get('MinKernel','').split('.')) if entry.get('MinKernel') else (0,0,0)
    high=tuple(int(x) for x in entry.get('MaxKernel','').split('.')) if entry.get('MaxKernel') else (999,999,999)
    return bool(entry.get('Enabled') and low<=target<=high)
MATCH_KEYS=['IOClass','IOProviderClass','CFBundleIdentifier','IOPCIMatch','IOPCIPrimaryMatch','IOPCISecondaryMatch','IOPCIClassMatch','IONameMatch','IOPropertyMatch','IOResourceMatch','idVendor','idProduct','bInterfaceClass','bInterfaceSubClass','bInterfaceProtocol','I2CClkRate','I2CSclFallingTimeNs','I2CSdaFallingTimeNs','I2CSdaHoldTimeNs','IOProbeScore','port-count','ports','model','controller-name','IOParentMatch','IOPathMatch']
allout={}
for label,efi in SOURCES.items():
    cfgpath=efi/'OC/config.plist';cfg=plistlib.loads(cfgpath.read_bytes());kexts=[];refs=[];acpi=[]
    for i,e in enumerate(cfg['Kernel']['Add']):
        bundle=efi/'OC/Kexts'/e['BundlePath'];infofile=bundle/e['PlistPath'];exe=bundle/e['ExecutablePath'] if e['ExecutablePath'] else None
        r={'index':i,**{k:e.get(k) for k in ['BundlePath','Enabled','Arch','MinKernel','MaxKernel','ExecutablePath','PlistPath']},'allowed_darwin24':kernel_allowed(e,24),'allowed_darwin25':kernel_allowed(e,25),'bundle_exists':bundle.is_dir(),'info_exists':infofile.is_file(),'executable_exists':exe.is_file() if exe else None}
        if infofile.is_file():
            inf=plistlib.loads(infofile.read_bytes())
            r.update({k:inf.get(k) for k in ['CFBundleIdentifier','CFBundleVersion','CFBundleShortVersionString','CFBundleCompatibleVersion','OSBundleRequired','OSBundleLibraries','LSMinimumSystemVersion','MinimumOSVersion','DTSDKName','DTPlatformVersion'] if k in inf})
            r['info_sha256']=sha(infofile)
            r['personalities']={pn:{key:pv[key] for key in MATCH_KEYS if key in pv} for pn,pv in inf.get('IOKitPersonalities',{}).items()}
        if exe and exe.is_file():r['macho']=macho(exe)
        kexts.append(r)
    enabled_by_id={k.get('CFBundleIdentifier'):k for k in kexts if k['Enabled']}
    deps=[]
    for k in kexts:
        if not k['Enabled']:continue
        for lib,ver in k.get('OSBundleLibraries',{}).items():
            if lib.startswith('com.apple.'):continue
            d=enabled_by_id.get(lib)
            deps.append({'consumer':k['BundlePath'],'required_id':lib,'required_version':ver,'provider':d['BundlePath'] if d else None,'provider_version':d.get('CFBundleVersion') if d else None,'provider_compatible':d.get('CFBundleCompatibleVersion') if d else None,'provider_before_consumer':d['index']<k['index'] if d else None})
    for group,items,base in [('ACPI',cfg['ACPI']['Add'],efi/'OC/ACPI'),('UEFI',cfg['UEFI']['Drivers'],efi/'OC/Drivers'),('Tools',cfg['Misc']['Tools'],efi/'OC/Tools')]:
        for x in items:
            p=base/x['Path'];refs.append({'group':group,'path':x['Path'],'enabled':x['Enabled'],'exists':p.is_file(),'sha256':sha(p) if p.is_file() else None})
            if group=='ACPI' and p.is_file():
                b=p.read_bytes();acpi.append({'file':x['Path'],'enabled':x['Enabled'],'bytes':len(b),'declared_length':struct.unpack_from('<I',b,4)[0],'checksum':sum(b)%256,'oem_id':b[10:16].decode('ascii','replace'),'oem_table_id':b[16:24].decode('ascii','replace'),'sha256':sha(p),'namespace_strings':sorted(set(s.decode('ascii') for s in re.findall(rb'(?:_SB_|PC00|PC02|PCI0|LPCB|EC0_|EC__|BAT0|GPI0|XHC[0-9]?|RP[0-9]{2}|PR[0-9]{2}|USBX|XOSI|AWAC|RTC_|SBUS|MCHC)',b)))})
    secret_ns=cfg.get('NVRAM',{}).get('Add',{}).get('7C436110-AB2A-4BBB-A880-FE41995C9F82',{})
    safe_cfg={'ACPI':cfg['ACPI'],'Booter':cfg['Booter'],'DeviceProperties':cfg['DeviceProperties'],'Kernel':{k:v for k,v in cfg['Kernel'].items() if k!='Add'},'UEFI':cfg['UEFI'],'MiscSecurity':cfg['Misc']['Security'],'PlatformInfo':{'SystemProductName':cfg['PlatformInfo'].get('Generic',{}).get('SystemProductName'),'UpdateSMBIOSMode':cfg['PlatformInfo'].get('UpdateSMBIOSMode')},'boot_args':secret_ns.get('boot-args'),'csr_active_config':secret_ns.get('csr-active-config')}
    files=[{'path':str(p.relative_to(efi)).replace('\\','/'),'bytes':p.stat().st_size,'sha256':sha(p)} for folder in ['OC','BOOT'] for p in (efi/folder).rglob('*') if p.is_file()]
    allout[label]={'root':str(efi),'config_sha256':sha(cfgpath),'config_bytes':cfgpath.stat().st_size,'kexts':kexts,'nonapple_dependencies':deps,'references':refs,'acpi_tables':acpi,'config_sanitized':safe_cfg,'file_manifest':files}
scan=json.loads(SCAN.read_text(encoding='utf-8-sig'))
emit('original-scan-pretty.json',{'source':str(SCAN),'sha256':sha(SCAN),'scan':scan})
emit('two-efi-static.json',allout)
summary={k:{'config_sha256':v['config_sha256'],'enabled_kexts':sum(x['Enabled'] for x in v['kexts']),'missing_enabled_refs':[x for x in v['references'] if x['enabled'] and not x['exists']],'missing_enabled_kext_files':[x['BundlePath'] for x in v['kexts'] if x['Enabled'] and (not x['info_exists'] or x['executable_exists'] is False)],'acpi_bad_checksum':[x['file'] for x in v['acpi_tables'] if x['checksum']],'dependencies_missing':[x for x in v['nonapple_dependencies'] if not x['provider']],'dependencies_order_bad':[x for x in v['nonapple_dependencies'] if x['provider_before_consumer'] is False]} for k,v in allout.items()}
emit('static-summary.json',summary)
print(json.dumps(summary,ensure_ascii=False,indent=2))
