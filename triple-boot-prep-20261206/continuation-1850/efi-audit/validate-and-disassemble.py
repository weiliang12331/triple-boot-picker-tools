from pathlib import Path
import subprocess,json,hashlib,plistlib
OUT=Path(__file__).resolve().parent;WS=OUT.parents[2]
IASL=Path('D:/刷机/黑苹果/1401-3.2.0/1401/engine/app/upstream/OpCore-Simplify/Scripts/iasl.exe')
OCV=Path('D:/Administrator/MyDocuments/ChatGPT/黑苹果/检查备份-20261129-150330/校验工具/ocvalidate-1.0.9-matched.exe')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
records=[]
def run(args,log):
    p=subprocess.run([str(x) for x in args],cwd=OUT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (OUT/log).write_bytes(p.stdout);return p.returncode
for label,base in [('live',Path('H:/EFI/OC')),('old_tahoe',WS/'EFI-MECHREVO-255HX-RTX5060-Tahoe26/EFI/OC')]:
    records.append({'operation':'ocvalidate','source':str(base/'config.plist'),'tool_sha256':sha(OCV),'exit':run([OCV,base/'config.plist'],f'ocvalidate-{label}.txt')})
    cfg=plistlib.loads((base/'config.plist').read_bytes())
    for a in cfg['ACPI']['Add']:
        source=base/'ACPI'/a['Path'];prefix=OUT/(label+'-'+source.stem)
        records.append({'operation':'iasl-disassemble','source':str(source),'tool_sha256':sha(IASL),'exit':run([IASL,'-p',prefix,'-d',source],prefix.name+'-iasl.txt')})
for label,source in [('current-dsdt',OUT/'DSDT-00.aml'),('original-scan-dsdt',Path('D:/刷机/黑苹果/1401-3.2.0/扫描/ACPI/DSDT.aml'))]:
    prefix=OUT/label
    records.append({'operation':'iasl-disassemble','source':str(source),'source_sha256':sha(source),'tool_sha256':sha(IASL),'exit':run([IASL,'-p',prefix,'-d',source],label+'-iasl.txt')})
(OUT/'native-tools-verification.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(records,ensure_ascii=False,indent=2))
