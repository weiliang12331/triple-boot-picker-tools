from pathlib import Path
from datetime import datetime
import ast,struct,hashlib,json
HERE=Path(__file__).parent
upstream=HERE.parent/'resume/upstream-macrecovery.py'
# Parse only a literal public key assignment; do not import or run the downloader.
tree=ast.parse(upstream.read_text('utf-8'))
keys=[ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='Apple_EFI_ROM_public_key_1' for t in n.targets)]
assert len(keys)==1 and isinstance(keys[0],int) and keys[0].bit_length()==2048
public_key=keys[0];cnkl=Path('H:/com.apple.recovery.boot/BaseSystem.chunklist');dmg=Path('H:/com.apple.recovery.boot/BaseSystem.dmg')
header=struct.Struct('<4sIBBBxQQQ');entry=struct.Struct('<I32s')
raw=cnkl.read_bytes();magic,hs,ver,method,signature_method,count,offset,sigoffset=header.unpack_from(raw)
assert magic==b'CNKL' and hs==36 and ver==1 and method==1 and offset==36 and sigoffset==offset+entry.size*count
assert signature_method==1 and len(raw)==sigoffset+256,'Recovery chunklist does not contain the expected RSA signature'
digest=hashlib.sha256(raw[:sigoffset]).digest()
sig=int.from_bytes(raw[sigoffset:],'little')
plaintext=pow(sig,65537,public_key).to_bytes(256,'big')
expected=b'\x00\x01'+b'\xff'*202+b'\x00'+bytes.fromhex('3031300d060960864801650304020105000420')+digest
assert len(expected)==256 and plaintext==expected,'Recovery chunklist RSA signature mismatch'
total=0;filedigest=hashlib.sha256()
with dmg.open('rb') as image:
 for i in range(count):
  size,expected_hash=entry.unpack_from(raw,offset+i*entry.size)
  content=image.read(size);assert len(content)==size and hashlib.sha256(content).digest()==expected_hash,f'Bad block {i}'
  filedigest.update(content);total+=size
 assert image.read(1)==b''
assert total==dmg.stat().st_size==888615275
report={'completedAt':datetime.now().astimezone().isoformat(),'image':str(dmg),'chunklist':str(cnkl),'bytes':total,'blocks':count,'allBlockHashesMatch':True,'sha256':filedigest.hexdigest(),'signatureMethod':signature_method,'RSAPKCS1_SHA256_SignatureValid':True,'keySource':str(upstream),'keySourceSHA256':hashlib.sha256(upstream.read_bytes()).hexdigest(),'keyTrustScope':'Apple EFI ROM public key literal from the previously saved OpenCore macrecovery source; downloader was parsed, not executed. No new independent online key provenance was obtained.','bootTested':False,'completeOfflineInstaller':False,'ok':True}
(HERE/'recovery-signature-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
