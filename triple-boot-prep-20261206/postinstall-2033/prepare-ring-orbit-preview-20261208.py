"""Create a separate, undeployed orbit candidate; frozen release is read-only."""
from pathlib import Path
from datetime import datetime
import hashlib,json,math,os
R=Path(__file__).resolve().parent
OLD=R/'usb-ring-ui-20261207'
NEW=R/'usb-ring-orbit-preview-20261208'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    if NEW.exists():raise RuntimeError('Candidate already exists; inspect before continuing')
    assert sha(OLD/'src/picker.c')=='e42fb01a84ccea8f288cabd784bd3388a57bbba3d56700acfd2707a64ee02224'
    for d in ('src','stage/EFI/TribootRing','stage/boot/grub','tests','preview','build'): (NEW/d).mkdir(parents=True,exist_ok=True)
    for p in (OLD/'src').iterdir():
        if p.is_file():(NEW/'src'/p.name).write_bytes(p.read_bytes())
    for rel in ('EFI/TribootRing/assets.bin','EFI/TribootRing/choice.env','boot/grub/grub.cfg'):(NEW/'stage'/rel).write_bytes((OLD/'stage'/rel).read_bytes())
    lut=[round(math.sin(math.tau*i/1024)*65536) for i in range(1025)]
    text='#ifndef TBUI_ORBIT_TABLE_H\n#define TBUI_ORBIT_TABLE_H\nstatic const INT32 orbit_sine[1025]={\n'+',\n'.join(','.join(str(v) for v in lut[i:i+16]) for i in range(0,len(lut),16))+'\n};\n#endif\n'
    (NEW/'src/orbit_table.h').write_text(text,encoding='utf-8')
    record={'createdAt':datetime.now().astimezone().isoformat(),'status':'ISOLATED_ORBIT_CANDIDATE_NOT_DEPLOYED','derivedFrom':str(OLD),'frozenSourceSHA256':sha(OLD/'src/picker.c'),'frozenReleaseManifestSHA256':sha(OLD/'release-manifest.json'),'USBWritten':False,'candidateDirectory':str(NEW),'design':'Three unique icons orbit continuously, depth ordered, fixed foreground glass ring; no edge fade copies.'}
    (NEW/'candidate-origin.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(record,ensure_ascii=False))
if __name__=='__main__':main()
