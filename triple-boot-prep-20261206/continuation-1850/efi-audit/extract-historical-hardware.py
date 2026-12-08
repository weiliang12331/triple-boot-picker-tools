from pathlib import Path
import json, hashlib
OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1]
src=ROOT/'resume'/'initial-session-decoded.jsonl'
results=[]
for line in src.open(encoding='utf-8'):
    obj=json.loads(line)
    if obj.get('type')!='tool/result':continue
    content=obj.get('data',{}).get('message',{}).get('content',[])
    for c in content:
        text=c.get('text','')
        # Only the early original hardware captures, not later wifi/config outputs.
        if obj.get('seq',9999)<220 and ('"ComputerSystem"' in text or ('"HardwareID"' in text and 'PCI' in text)):
            results.append({'seq':obj['seq'],'time':obj.get('time'),'text':text})
(OUT/'historical-hardware-original.json').write_text(json.dumps({'source':str(src),'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'records':results},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'records':len(results),'seqs':[x['seq'] for x in results]}))
