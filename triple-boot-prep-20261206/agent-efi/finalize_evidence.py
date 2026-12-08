"""Produce a bounded technical summary and remove the malformed opaque token from evidence.
Read-only sources; writes only this workspace subdirectory.
"""
from pathlib import Path
import hashlib,json
O=Path(__file__).resolve().parent
p=O/'crosscheck-data.json';cross=json.loads(p.read_text('utf8'))
token=cross['boot_args'].pop('base64_first_token',None)
if token is not None:cross['boot_args']['malformed_first_token_length']=len(token)
p.write_text(json.dumps(cross,ensure_ascii=False,indent=2),encoding='utf8')
data=json.loads((O/'audit-data.json').read_text('utf8'));candidate=json.loads((O/'bootargs-candidate-diff.json').read_text('utf8'))
summary={'passes':[],'candidate':candidate,'validators':[{'config':r['config'],'returncode':r['returncode']} for r in cross['validators']],'source_config_sha256_at_final_check':hashlib.sha256(Path('H:/EFI/OC/config.plist').read_bytes()).hexdigest()}
for c in data['configurations']:
    ds=c.get('dependencies',[])
    summary['passes'].append({'config':c['path'],'configuration_sha256':c['sha256'],'dependency_records':len(ds),'enabled_kext_count':sum(d['kind']=='kext' and d['enabled'] for d in ds),'disabled_kext_count':sum(d['kind']=='kext' and not d['enabled'] for d in ds),'ACPI_count':sum(d['kind']=='ACPI' for d in ds),'ACPI_checksum_failures':sum(d.get('checksum_ok') is False or d.get('declared_size_ok') is False for d in ds),'enabled_missing_files':[d.get('path',d.get('bundle')) for d in ds if d.get('enabled',True) and (d.get('exists') is False or d.get('plist_exists') is False or d.get('executable_exists') is False)],'dependency_order_errors':c.get('dependency_errors'),'duplicate_enabled_bundle_ids':c.get('duplicate_enabled_bundle_ids'),'wrong_efi_architecture':[p for p,d in c['efi_binaries'].items() if d.get('arch')!='x86_64'],'wrong_enabled_kext_architecture':[d['bundle'] for d in ds if d['kind']=='kext' and d['enabled'] and 'macho' in d and not d['macho']['x86_64']]})
assert len(summary['passes'])==4
assert all(v['returncode']==0 for v in summary['validators'])
assert summary['passes'][-1]['configuration_sha256']==candidate['candidate_sha256']
assert all(not r['enabled_missing_files'] and not r['dependency_order_errors'] and not r['wrong_enabled_kext_architecture'] and not r['wrong_efi_architecture'] and not r['ACPI_checksum_failures'] for r in summary['passes'])
(O/'verification-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(summary,ensure_ascii=True,indent=2))
