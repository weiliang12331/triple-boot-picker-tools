from pathlib import Path
from datetime import datetime,timezone
import struct,zlib,xml.etree.ElementTree as ET,base64,hashlib,subprocess,json,re,os
P=Path(__file__).parent
OPENSSL=Path(r'D:\Hermes\runtime\git-2.56.1+1-win32-x64\usr\bin\openssl.exe')
MEDIA=Path(r'E:\三系统安装介质-20261206')
products=json.loads((P/'apple-installassistant-products.json').read_text())
blocks=json.loads((P/'apple-block-audit.json').read_text('utf8'))['files']
OUT=P/'apple-signatures';OUT.mkdir(exist_ok=True)
def patharg(p):
 s=p.as_posix();return '/'+s[0].lower()+s[2:] if len(s)>1 and s[1]==':' else s
def run(args,out):
 with out.open('w',encoding='utf8')as log:ec=subprocess.run([str(OPENSSL)]+[patharg(x)if isinstance(x,Path)else str(x)for x in args],stdout=log,stderr=subprocess.STDOUT).returncode
 return ec
results=[]
for product,folder,ver in [('142-54128','macOS-Tahoe-26.7.3','26.7.3 (25G342)'),('142-50013','macOS-Sequoia-15.8.2','15.8.2 (24H232)')]:
 meta=next(x for x in products if x['product']==product)['packages'][0];image=MEDIA/folder/'InstallAssistant.pkg';out=OUT/folder;out.mkdir(exist_ok=True)
 with image.open('rb')as f:
  hdr=f.read(28);magic,headerlen,version,compressed,uncompressed,alg=struct.unpack('>4sHHQQI',hdr)
  assert magic==b'xar!'and headerlen==28 and version==1 and alg==1
  ctoc=f.read(compressed);toc=zlib.decompress(ctoc);assert len(toc)==uncompressed
  root=ET.fromstring(toc);heap=headerlen+compressed
  checksum=root.find('toc/checksum');sig=root.find('toc/signature');offset=int(checksum.findtext('offset'));size=int(checksum.findtext('size'));f.seek(heap+offset);stored=f.read(size)
  actual=hashlib.sha1(ctoc).digest();assert stored==actual and actual.hex()==meta['Digest'],'Apple catalog/TOC digest mismatch'
  f.seek(heap+int(sig.findtext('offset')));signature=f.read(int(sig.findtext('size')))
  (out/'toc.compressed').write_bytes(ctoc);(out/'xar-signature.bin').write_bytes(signature)
  certs=root.findall('.//{http://www.w3.org/2000/09/xmldsig#}X509Certificate')
  decoded=[base64.b64decode(x.text)for x in certs]
  # Widely published fingerprint of the Apple Root CA embedded by this Apple-signed XAR.
  assert hashlib.sha1(decoded[-1]).hexdigest()=='b0b1730ecbc7ff4505142c49f1295e6eda6bcaed','Unexpected Apple trust root'
  pem=[]
  for i,der in enumerate(decoded):
   data=b'-----BEGIN CERTIFICATE-----\n'+base64.encodebytes(der)+b'-----END CERTIFICATE-----\n';pem.append(data);(out/f'cert-{i}.pem').write_bytes(data)
  (out/'intermediates.pem').write_bytes(b''.join(pem[1:-1]))
  assert run(['verify','-CAfile',out/f'cert-{len(decoded)-1}.pem','-untrusted',out/'intermediates.pem',out/'cert-0.pem'],out/'chain-validation.txt')==0,'Apple certificate chain validation failed'
  assert run(['x509','-in',out/'cert-0.pem','-pubkey','-noout'],out/'leaf-public-key.pem')==0
  assert run(['dgst','-sha1','-verify',out/'leaf-public-key.pem','-signature',out/'xar-signature.bin',out/'toc.compressed'],out/'xar-signature-validation.txt')==0,'XAR RSA signature failed'
  archive_results=[]
  for entry in root.findall('toc/file'):
   data=entry.find('data')
   if data is None:continue
   name=entry.findtext('name');length=int(data.findtext('length'));start=heap+int(data.findtext('offset'));expected=data.findtext('archived-checksum');algorithm=data.find('archived-checksum').attrib['style']
   h=hashlib.new(algorithm);f.seek(start);remaining=length
   while remaining:
    b=f.read(min(16*1024**2,remaining));assert b;h.update(b);remaining-=len(b)
   assert h.hexdigest()==expected,f'XAR signed payload mismatch {name}'
   archive_results.append({'name':name,'archivedBytes':length,'algorithm':algorithm,'digest':h.hexdigest(),'matchesSignedTOC':True})
 block=next(x for x in blocks if x['version']==folder.replace('macOS-',''))
 assert block['mismatches']==0 and block['bytes']==meta['Size']==image.stat().st_size
 old=json.loads((image.parent/'verification.json').read_text('utf8'))
 result={'completedAt':datetime.now().astimezone().isoformat(),'version':ver,'path':str(image),'bytes':image.stat().st_size,'sha256':old['sha256'],'fullFileSHA1':old['sha1'],'catalogDigestMeaning':'SHA1 of compressed XAR table of contents, not entire package','catalogTOCSHA1':meta['Digest'],'TOCMatchesCatalog':True,'contentBlocks':block['chunks'],'badBlocks':0,'XAR_RSAPKCS1SignatureValid':True,'certificateChainValidAtCurrentTime':True,'AppleRootCA_SHA1':'b0b1730ecbc7ff4505142c49f1295e6eda6bcaed','signedPayloads':archive_results,'ok':True,'notes':['XAR RSA signature and certificate chain validated using pinned Apple Root CA fingerprint; certificate revocation/OCSP not checked.','All signed TOC archived payload checksums and Apple HTTPS integrity table SHA256 blocks verified.','Full InstallAssistant package is not a bootable USB; use pkgutil and installer/createinstallmedia only in macOS with a reviewed target.','Earlier failed whole-file catalog comparison was an incorrect digest interpretation; this result supersedes that diagnostic.']}
 (image.parent/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');results.append(result);print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
 # Remove redundant range copies only after every content, signature and catalog check succeeds.
 safe=(image.parent/'verified-range-parts').resolve()
 if safe.is_dir():
  assert safe.parent==image.parent.resolve() and not safe.is_symlink()
  for file in safe.iterdir():
   assert file.is_file()and not file.is_symlink()and file.resolve().parent==safe and re.fullmatch(r'\d{12}-\d{12}\.(part|headers)',file.name)
   file.unlink()
  safe.rmdir()
report={'completedAt':datetime.now().astimezone().isoformat(),'files':results,'allVerified':True}
for f in [P/'apple-complete-verification.json',MEDIA/'apple-complete-verification.json']:f.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
