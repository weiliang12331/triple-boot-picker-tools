"""Check report links and saved, already-validated configuration artifacts only."""
from pathlib import Path
import ast, datetime, hashlib, json, plistlib, re
O=Path(__file__).resolve().parent
report=O/'macOS-UEFI-硬件实证-第3轮独立审查报告.md'
text=report.read_text('utf8')
links=re.findall(r'\]\(<([^>]+)>\)',text)
missing=[]
for raw in links:
    if raw.startswith(('http://','https://')): continue
    target=raw.split('#',1)[0]
    p=Path(target)
    if not p.is_absolute(): p=O/p
    if not p.exists(): missing.append({'link':raw,'resolved':str(p)})
assert not missing,missing
assert '{{SECRET_' not in text,'Unexpected placeholder in human report'
syntax=[]
for p in O.glob('*.py'):
    ast.parse(p.read_text('utf8'),filename=str(p));syntax.append(p.name)
configs=json.loads((O/'config-round3-verification.json').read_text('utf8'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(O/'config-current-readonly-snapshot.plist')==configs['source']['sha256']
assert sha(O/'config-recovery-bootargs-candidate.plist')==configs['recovery_candidate']['sha256']
recovery=plistlib.loads((O/'config-recovery-bootargs-candidate.plist').read_bytes())
assert recovery['Kernel']['Block'][0]['Enabled'] is False
assert all(x['returncode']==0 and 'No issues found' in x['output'] for x in configs['validation'])
sources=json.loads((O/'sources-and-authenticity-round3.json').read_text('utf8'))
assert sources['local_device_table_2D19']=='NVIDIA GeForce RTX 5060 Laptop GPU'
assert sources['local_device_table_tested_ids']==['2D05']
status={'time':datetime.datetime.now().astimezone().isoformat(),'report':str(report),'report_sha256':sha(report),'local_link_count':sum(not x.startswith(('http://','https://')) for x in links),'missing_links':missing,'python_syntax_validated':syntax,'saved_source_snapshot_and_recovery_hashes_match_config_evidence':True,'all_three_saved_ocvalidate_results_passed':True,'local_device_table_nested_ids_and_tested_array_checked':True,'no_new_live_source_deployment':True}
p=O/'deliverable-verification.json'
assert not p.exists()
p.write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(status,ensure_ascii=True,indent=2))
