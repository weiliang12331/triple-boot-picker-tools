from pathlib import Path
import json,hashlib,zipfile,datetime
OUT=Path(__file__).resolve().parent
archive=OUT/'EFI-两套未实测候选-20261206.zip'
assert not archive.exists()
# Include complete two EFI trees and the safe audit handoff documents; exclude earlier nested zip files.
extras=['EFI硬件逐项独立审查报告.md','候选使用边界.md','硬件逐项矩阵.md','hardware-efi-matrix.json','hardware-efi-matrix.csv','all-present-devices-matrix.json','all-present-devices-matrix.csv','original-inventory-coverage.json','kext-catalog.json','kext-catalog.csv','candidate-summary.json','exact-semantic-diffs.json','final-verification.json','driver-development-blockers.json','macos-readonly-acceptance.sh','archive-verification.json']
files=[p for p in(OUT/'candidates').rglob('*')if p.is_file()]
files += [OUT/n for n in extras]
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6)as z:
    for p in files:z.write(p,p.relative_to(OUT))
with zipfile.ZipFile(archive)as z:
    assert z.testzip() is None
    configs=[n for n in z.namelist()if n.endswith('/EFI/OC/config.plist')]
    assert len(configs)==2,configs
    for p in files:assert hashlib.sha256(z.read(str(p.relative_to(OUT)).replace('\\','/'))).digest()==hashlib.sha256(p.read_bytes()).digest()
result={'archive':str(archive),'bytes':archive.stat().st_size,'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'created_at':datetime.datetime.now().astimezone().isoformat(),'entries':len(files),'config_members':configs,'zip_crc_test_ok':True,'all_members_sha256_readback_equal':True,'private_efi_identity_preserved':True,'not_deployed_not_runtime_tested':True}
(OUT/'combined-archive-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
