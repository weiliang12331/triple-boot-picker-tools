"""Second independent read-only check: config semantics, GRUB embedded paths, matched validator, historical evidence.
Writes JSON/text under this script directory only. Does not run EFI binaries.
"""
import base64,hashlib,json,pathlib,plistlib,re,struct,subprocess,zipfile
O=pathlib.Path(__file__).resolve().parent
H=pathlib.Path('H:/'); B=pathlib.Path(r'D:\Administrator\Desktop\2026-12-5黑苹果备份')
V=pathlib.Path(r'D:\Administrator\MyDocuments\ChatGPT\黑苹果\检查备份-20261129-150330\校验工具\ocvalidate-1.0.9-matched.exe')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
c=plistlib.loads((H/'EFI/OC/config.plist').read_bytes()); guid='7C436110-AB2A-4BBB-A880-FE41995C9F82'
args=c['NVRAM']['Add'][guid]['boot-args']; first=args.split()[0]
try:decoded=base64.b64decode(first,validate=True).decode('ascii')
except Exception:decoded=None
r={'boot_args':{'type':type(args).__name__,'length':len(args),'malformed_first_token_length':len(first),'decoded_first_token':decoded,'literal_tail':args.partition(' ')[2],'decoded_parameters_absent_from_literal':[x for x in (decoded or '').split() if x not in args.split()]},'key_settings':{'SecureBootModel':c['Misc']['Security']['SecureBootModel'],'SIP_hex':c['NVRAM']['Add'][guid]['csr-active-config'].hex(),'SIP_little_endian':hex(int.from_bytes(c['NVRAM']['Add'][guid]['csr-active-config'],'little')),'KernelBlock':c['Kernel']['Block'],'KernelEmulate':{k:v.hex() if isinstance(v,bytes) else v for k,v in c['Kernel']['Emulate'].items()},'BooterQuirks':c['Booter']['Quirks'],'DeviceProperties':{k:{x:y.hex() if isinstance(y,bytes) else y for x,y in v.items()} for k,v in c['DeviceProperties']['Add'].items()}},'wifi':{},'grub':{},'validators':[]}
for name in ['AirportItlwm.kext','itlwm.kext','RTL812xLucy.kext']:
    p=H/'EFI/OC/Kexts'/name/'Contents/Info.plist'; info=plistlib.loads(p.read_bytes())
    q=next((i for i in c['Kernel']['Add'] if i['BundlePath']==name),None)
    r['wifi'][name]={'bundle_id':info.get('CFBundleIdentifier'),'version':info.get('CFBundleVersion'),'copyright':info.get('NSHumanReadableCopyright'),'minimum':info.get('LSMinimumSystemVersion'),'enabled':q.get('Enabled') if q else None,'min_kernel':q.get('MinKernel') if q else None,'max_kernel':q.get('MaxKernel') if q else None,'IOPCI_matches':{n:{k:v for k,v in p.items() if k in ('IOPCIMatch','IOPCIPrimaryMatch','IOProviderClass','IOClass')} for n,p in info.get('IOKitPersonalities',{}).items()},'sha256':sha(p)}
for p in [H/'EFI/ubuntu/grubx64.efi',H/'EFI/BOOT/BOOTx64.efi']:
    b=p.read_bytes(); strings=[s.decode('ascii') for s in re.findall(rb'[\x20-\x7e]{8,}',b)]; matches=[s for s in strings if any(x in s.lower() for x in ['efi/ubuntu','efi\\ubuntu','grub.cfg','(memdisk)','/boot/grub','prefix=','48d3-39d7','111f-3a1c'])]
    r['grub'][str(p)]={'size':len(b),'sha256':sha(p),'embedded_path_strings':matches[:100],'occurrences':{s:b.count(s.encode()) for s in ['(memdisk)','/EFI/ubuntu','/boot/grub','grub.cfg']}}
if sha(V)=='a7cc577a8a83d5cee05071925d89897a3cf6a17e477caa8d49d2f1ca5f1a7b98':
    for name,p in [('current',H/'EFI/OC/config.plist'),('usb_backup',B/'EFI/OC/config.plist'),('internal_backup',B/'Internal-EFI-H/OC/config.plist'),('bootargs_candidate',O/'config-bootargs-candidate.plist')]:
        # This is the Windows validator, not an EFI program. Its hash matches the recorded pinned upstream archive.
        proc=subprocess.run([str(V),str(p)],capture_output=True,check=False)
        text=(proc.stdout+proc.stderr).decode('utf8',errors='replace');(O/f'ocvalidate-{name}.txt').write_text(text,encoding='utf8')
        r['validators'].append({'config':str(p),'validator_sha256':sha(V),'returncode':proc.returncode,'output':text})
else:r['validators'].append({'error':'validator did not match recorded pinned SHA256; refused to execute'})
archive=O/'OpenCore-1.0.9-DEBUG.zip'
if archive.exists():
    r['official_opencore_archive']={'sha256':sha(archive)}
    try:
        with zipfile.ZipFile(archive) as z:
            r['official_opencore_archive']['members']=[n for n in z.namelist() if n.endswith(('OpenCore.efi','ocvalidate.exe','BOOTx64.efi','OpenRuntime.efi'))]
            matches=[]
            for n in r['official_opencore_archive']['members']:
                b=z.read(n);digest=hashlib.sha256(b).hexdigest();target=V if n.endswith('ocvalidate.exe') else H/('EFI/OC/OpenCore.efi' if n.endswith('OpenCore.efi') else 'EFI/OC/Drivers/OpenRuntime.efi' if n.endswith('OpenRuntime.efi') else 'EFI/BOOT/BOOTx64.efi');matches.append({'member':n,'sha256':digest,'matches_current':target.exists() and sha(target)==digest})
            r['official_opencore_archive']['comparisons']=matches
    except Exception as e:r['official_opencore_archive']['error']=str(e)
(O/'crosscheck-data.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(r,ensure_ascii=True,indent=2))
