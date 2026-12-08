from pathlib import Path
import struct,zlib,xml.etree.ElementTree as ET,base64,hashlib,subprocess,json
OUT=Path(__file__).parent/'apple-cert-inspection'
OUT.mkdir(parents=True,exist_ok=True)
OPENSSL=Path(r'D:\Hermes\runtime\git-2.56.1+1-win32-x64\usr\bin\openssl.exe')
MEDIA=Path(r'E:\三系统安装介质-20261206')
def posix(p):
 s=str(p.resolve()).replace('\\','/')
 return '/'+s[0].lower()+s[2:] if len(s)>1 and s[1]==':' else s
records=[]
for folder in ['macOS-Tahoe-26.7.3','macOS-Sequoia-15.8.2']:
 p=MEDIA/folder/'InstallAssistant.pkg'
 with p.open('rb') as f:
  magic,hs,ver,cs,us,alg=struct.unpack('>4sHHQQI',f.read(28))
  assert magic==b'xar!' and hs==28
  root=ET.fromstring(zlib.decompress(f.read(cs)))
 for i,node in enumerate(root.findall('.//{http://www.w3.org/2000/09/xmldsig#}X509Certificate')):
  der=base64.b64decode(node.text)
  cert=OUT/f'{folder}-cert-{i}.pem'
  cert.write_bytes(b'-----BEGIN CERTIFICATE-----\n'+base64.encodebytes(der)+b'-----END CERTIFICATE-----\n')
  log=OUT/f'{folder}-cert-{i}-details.txt'
  with log.open('w',encoding='utf-8') as out:
   code=subprocess.run([str(OPENSSL),'x509','-in',posix(cert),'-noout','-subject','-issuer','-dates','-fingerprint','-sha256'],stdout=out,stderr=subprocess.STDOUT).returncode
  assert code==0
  records.append({'folder':folder,'index':i,'sha1':hashlib.sha1(der).hexdigest(),'sha256':hashlib.sha256(der).hexdigest(),'details':str(log)})
(OUT/'certs.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(records,ensure_ascii=False,indent=2))
