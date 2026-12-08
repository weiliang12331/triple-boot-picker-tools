"""Read EDID timings from Windows display registry; do not modify display settings."""
from pathlib import Path
from datetime import datetime
import json,winreg
L=Path(__file__).resolve().parents[1]
def subkeys(k):
 i=0
 while True:
  try:yield winreg.EnumKey(k,i);i+=1
  except OSError:return
modes=[]
with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SYSTEM\CurrentControlSet\Enum\DISPLAY') as root:
 for device in subkeys(root):
  with winreg.OpenKey(root,device) as dk:
   for instance in subkeys(dk):
    try:
     with winreg.OpenKey(dk,instance+r'\Device Parameters') as params:raw,_=winreg.QueryValueEx(params,'EDID')
    except OSError:continue
    if len(raw)<128 or raw[:8]!=b'\x00\xff\xff\xff\xff\xff\xff\x00':continue
    for off in (54,72,90,108):
     d=raw[off:off+18]
     if len(d)<18 or int.from_bytes(d[:2],'little')==0:continue
     w=d[2]+((d[4]&240)<<4);h=d[5]+((d[7]&240)<<4)
     row={'width':w,'height':h,'preferredFirstDetailedTiming':off==54,'baseBlockChecksumValid':sum(raw[:128])%256==0}
     if row not in modes:modes.append(row)
report={'observedAt':datetime.now().astimezone().isoformat(),'source':'Windows registry EDID detailed timings, read-only; does not prove UEFI mode availability','detailedTimings':modes,'settingsChanged':False,'physicalUEFITest':False}
p=L/'panel-edid-readonly.json'
with p.open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps(report,ensure_ascii=False,indent=2))
