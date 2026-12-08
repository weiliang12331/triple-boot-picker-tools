"""Read-only package verification; writes only reports and extracted certificates.
Does not install, modify packages, or delete range-download evidence.
"""
from pathlib import Path
from datetime import datetime,timezone
import base64,hashlib,json,struct,subprocess,zlib,xml.etree.ElementTree as ET
OUT=Path(__file__).parent/'apple-signature-verification'
OUT.mkdir(parents=True,exist_ok=True)
PREV=Path(__file__).resolve().parents[1]/'resume'
MEDIA=Path(r'E:\三系统安装介质-20261206')
OPENSSL=Path(r'D:\Hermes\runtime\git-2.56.1+1-win32-x64\usr\bin\openssl.exe')
# SHA-256 of the publicly documented Apple Root CA (2006, expires 2035).
# This is a fixed pin, NOT a truncated SHA-256 compared against SHA-1.
ROOT_SHA256='b0b1730ecbc7ff4505142c49f1295e6eda6bcaed7e2c68c5be91b5a11001f024'
products=json.loads((PREV/'apple-installassistant-products.json').read_text('utf-8'))
blocks=json.loads((PREV/'apple-block-audit.json').read_text('utf-8'))['files']
def arg(p):
 s=str(p.resolve()).replace('\\','/')
 return '/'+s[0].lower()+s[2:] if len(s)>1 and s[1]==':' else s

def run(args,log):
 with log.open('w',encoding='utf-8') as stream:
  code=subprocess.run([str(OPENSSL),*[arg(x) if isinstance(x,Path) else str(x) for x in args]],stdout=stream,stderr=subprocess.STDOUT).returncode
 assert code==0, f'OpenSSL verification failed; read {log}'

def file_hashes(p):
 h256=hashlib.sha256();h1=hashlib.sha1()
 with p.open('rb') as stream:
  while b:=stream.read(16*1024**2):h256.update(b);h1.update(b)
 return h256.hexdigest(),h1.hexdigest()
results=[]
for product,folder,version in [('142-54128','macOS-Tahoe-26.7.3','26.7.3 (25G342)'),('142-50013','macOS-Sequoia-15.8.2','15.8.2 (24H232)')]:
 meta=next(x for x in products if x['product']==product)['packages'][0]
 image=MEDIA/folder/'InstallAssistant.pkg';out=OUT/folder;out.mkdir(exist_ok=True)
 previous=json.loads((image.parent/'verification.json').read_text('utf-8'))
 with image.open('rb') as f:
  magic,headerlen,formatver,compressed,uncompressed,alg=struct.unpack('>4sHHQQI',f.read(28))
  assert magic==b'xar!' and headerlen==28 and formatver==1 and alg==1
  ctoc=f.read(compressed);toc=zlib.decompress(ctoc);assert len(toc)==uncompressed
  root=ET.fromstring(toc);heap=headerlen+compressed
  checksum=root.find('toc/checksum');sig=root.find('toc/signature')
  assert checksum is not None and sig is not None and sig.attrib.get('style')=='RSA'
  f.seek(heap+int(checksum.findtext('offset')));stored=f.read(int(checksum.findtext('size')))
  toc_sha1=hashlib.sha1(ctoc).digest()
  assert stored==toc_sha1 and toc_sha1.hex()==meta['Digest'],'Catalog digest is compressed TOC SHA1'
  f.seek(heap+int(sig.findtext('offset')));signature=f.read(int(sig.findtext('size')))
  (out/'toc.compressed').write_bytes(ctoc);(out/'xar-signature.bin').write_bytes(signature)
  decoded=[base64.b64decode(n.text,validate=False) for n in root.findall('.//{http://www.w3.org/2000/09/xmldsig#}X509Certificate')]
  assert len(decoded)>=3 and hashlib.sha256(decoded[-1]).hexdigest()==ROOT_SHA256,'Unexpected Apple root certificate'
  pem=[]
  for i,der in enumerate(decoded):
   data=b'-----BEGIN CERTIFICATE-----\n'+base64.encodebytes(der)+b'-----END CERTIFICATE-----\n'
   pem.append(data);(out/f'cert-{i}.pem').write_bytes(data)
  (out/'intermediates.pem').write_bytes(b''.join(pem[1:-1]))
  run(['verify','-CAfile',out/f'cert-{len(decoded)-1}.pem','-untrusted',out/'intermediates.pem',out/'cert-0.pem'],out/'chain-validation.txt')
  run(['x509','-in',out/'cert-0.pem','-pubkey','-noout'],out/'leaf-public-key.pem')
  run(['x509','-in',out/'cert-0.pem','-noout','-subject','-issuer','-dates'],out/'signer-details.txt')
  run(['dgst','-sha1','-verify',out/'leaf-public-key.pem','-signature',out/'xar-signature.bin',out/'toc.compressed'],out/'xar-signature-validation.txt')
  payloads=[]
  for entry in root.findall('.//file'):
   data=entry.find('data')
   if data is None:continue
   name=entry.findtext('name');length=int(data.findtext('length'));start=heap+int(data.findtext('offset'))
   expected=data.findtext('archived-checksum');style=data.find('archived-checksum').attrib['style']
   assert style.lower() in ('sha1','sha256','sha512') and length>=0 and heap<=start<=image.stat().st_size and start+length<=image.stat().st_size
   digest=hashlib.new(style);f.seek(start);remaining=length
   while remaining:
    b=f.read(min(16*1024**2,remaining));assert b;digest.update(b);remaining-=len(b)
   assert digest.hexdigest()==expected,f'Signed payload checksum mismatch: {name}'
   payloads.append({'name':name,'bytes':length,'algorithm':style,'digest':digest.hexdigest(),'matchesSignedTOC':True})
 assert payloads
 sha256,sha1=file_hashes(image)
 assert sha256==previous['sha256'] and sha1==previous.get('sha1',previous.get('fullFileSHA1')),'Package changed after block audit'
 block=next(x for x in blocks if x['version']==folder.replace('macOS-',''))
 assert block['mismatches']==0 and block['bytes']==meta['Size']==image.stat().st_size
 result={'completedAt':datetime.now().astimezone().isoformat(),'version':version,'product':product,'path':str(image),'url':meta.get('URL'),
 'bytes':image.stat().st_size,'expectedBytes':meta['Size'],'sha256':sha256,'sha1':sha1,'catalogTOCSHA1':toc_sha1.hex(),
 'catalogDigestMeaning':'SHA1 of compressed XAR TOC, not the entire package','TOCMatchesCatalog':True,
 'XAR_RSAPKCS1SignatureValid':True,'certificateChainValidAtCurrentTime':True,'AppleRootCA_SHA256':ROOT_SHA256,
 'rootTrustMethod':'Fixed public Apple Root CA SHA256 pin; package embedded DER matched. Online independent root retrieval was unavailable (HTTP403); this pin is not an OS trust-store verification.',
 'onlineRootReauthenticated':False,'revocationChecked':False,'signedPayloads':payloads,'contentBlocksInherited':block['chunks'],'badBlocks':0,
 'fullFileUnchangedSinceBlockAudit':True,'ok':True,'bootableUSBPrepared':False,
 'notes':['SHA1 catalog digest mismatch in old report came from incorrectly hashing the whole package; correct compressed-TOC digest matches.',
 'Earlier verifier used a truncated SHA256 as a SHA1 pin; corrected to full SHA256. XAR signature and all payload checksums now pass.',
 'Apple root certificate matches a fixed public fingerprint; online root refresh/OCSP/CRL and macOS pkgutil policy validation remain unperformed.',
 'Full InstallAssistant.pkg is a complete package, not a bootable USB; install/createinstallmedia must be run on macOS with a reviewed target.']}
 (out/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
 results.append(result)
 print(json.dumps({'version':version,'bytes':image.stat().st_size,'sha256':sha256,'signedPayloads':len(payloads),'ok':True},ensure_ascii=False),flush=True)
report={'completedAt':datetime.now().astimezone().isoformat(),'files':results,'allCryptographicChecksPassed':True,'onlineRootReauthenticated':False,'revocationChecked':False,'bootableUSBPrepared':False}
(OUT/'verification-summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print('Both Apple packages verified; report: '+str(OUT/'verification-summary.json'),flush=True)
