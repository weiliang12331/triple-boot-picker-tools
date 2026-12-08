from pathlib import Path
from datetime import datetime
import struct,hashlib,json
P=Path(__file__).parent
results=[]
for version,folder in [('Tahoe-26.7.3','macOS-Tahoe-26.7.3'),('Sequoia-15.8.2','macOS-Sequoia-15.8.2')]:
 table=(P/(version+'.integrityDataV1')).read_bytes()
 magic,head,ver,method,sigmethod,reserved,count,chunksoff,sigoff=struct.unpack_from('<4sIBBBBQQQ',table)
 assert magic==b'CNKL'and head==36 and method==1 and sigmethod==2
 image=Path(r'E:\三系统安装介质-20261206')/folder/'InstallAssistant.pkg'
 records=[];offset=0
 with image.open('rb')as f:
  for i in range(count):
   length=struct.unpack_from('<I',table,chunksoff+i*36)[0];expected=table[chunksoff+i*36+4:chunksoff+i*36+36].hex()
   data=f.read(length);actual=hashlib.sha256(data).hexdigest()
   if actual!=expected:records.append({'index':i,'offset':offset,'bytes':length,'expectedSHA256':expected,'actualSHA256':actual})
   offset+=length
 assert offset==image.stat().st_size
 result={'version':version,'file':str(image),'chunks':count,'bytes':offset,'badChunks':records,'mismatches':len(records),'signatureMethod':sigmethod,'signatureOffset':sigoff,'signatureBytes':len(table)-sigoff,'note':'SHA256 per-block comparison with Apple HTTPS integrity table. RSA table signature not yet verified.'}
 results.append(result);print(json.dumps({'version':version,'chunks':count,'mismatches':len(records),'firstBad':records[:3]},indent=2),flush=True)
(P/'apple-block-audit.json').write_text(json.dumps({'completedAt':datetime.now().astimezone().isoformat(),'files':results},ensure_ascii=False,indent=2),encoding='utf8')
