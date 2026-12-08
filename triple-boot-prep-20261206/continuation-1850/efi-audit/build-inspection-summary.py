from pathlib import Path
import json,plistlib,re,struct,hashlib
OUT=Path(__file__).resolve().parent
D=json.loads((OUT/'two-efi-static.json').read_text(encoding='utf-8'))
HW=json.loads((OUT/'hardware-current-sanitized.json').read_text(encoding='utf-8-sig'))
lines=[]
for label,x in D.items():
    lines += [label.upper(),f"config {x['config_sha256']}",str(x['config_sanitized']['DeviceProperties']),str(x['config_sanitized']['Kernel']['Emulate']),str(x['config_sanitized']['Kernel']['Block']),str(x['config_sanitized']['boot_args']),str(x['config_sanitized']['Kernel']['Quirks'])]
    for k in x['kexts']:
        lines.append(f"{k['index']:02} {'ON ' if k['Enabled'] else 'OFF'} {k['BundlePath']}: {k.get('CFBundleVersion')} [{k['MinKernel']} .. {k['MaxKernel']}] arch {k.get('macho',{}).get('architectures','codeless')}")
        if 'I2C.kext'==k['BundlePath'].replace('Voodoo','') or k['BundlePath']=='VoodooI2C.kext':lines.append(str(k.get('macho',{}).get('class_name_strings')))
    lines.append('ACPI patches')
    tables=[p for p in OUT.glob('*.aml') if p.name.startswith(('DSDT-','SSDT-'))]
    for p in x['config_sanitized']['ACPI']['Patch']:
        find=bytes.fromhex(p['Find']['data_hex']);replace=bytes.fromhex(p['Replace']['data_hex']);sig=bytes.fromhex(p['TableSignature']['data_hex'])
        counts={t.name:t.read_bytes().count(find) for t in tables if find and (not sig or t.read_bytes().startswith(sig))}
        counts={k:v for k,v in counts.items() if v}
        lines.append(f"{p['Enabled']} {p['Comment']} {find.hex()}=>{replace.hex()} Counts:{counts}")
lines.append('\nCURRENT DEVICES')
for d in HW['Devices']:
    lines.append(f"{d['Name']} | {d['InstanceHardware']} | {d['LocationPaths']} | {d['Status']}")
(OUT/'inspection-summary.txt').write_text('\n'.join(lines),encoding='utf-8')
# Sanitize original tool-output capture before retaining it as an audit artifact.
hp=OUT/'historical-hardware-original.json';hist=json.loads(hp.read_text(encoding='utf-8'))
def clean(v,k=''):
    if isinstance(v,dict):return {key:clean(value,key) for key,value in v.items()}
    if isinstance(v,list):return [clean(x,k) for x in v]
    if isinstance(v,str) and ('serial' in k.lower() or 'macaddress' in k.lower()):return '[redacted]'
    if isinstance(v,str) and k.lower() in ('pnpdeviceid','instanceid'):return v.rsplit('\\',1)[0]
    return v
for r in hist['records']:
    if 'text' in r:
        try:r['sanitized_hardware']=clean(json.loads(r.pop('text')))
        except json.JSONDecodeError:r['text']='[original capture not valid JSON; consult source locally]'
hist['privacy']='Serial fields, PnP instance tails omitted'
hp.write_text(json.dumps(hist,ensure_ascii=False,indent=2),encoding='utf-8')
print('inspection-summary.txt written')
