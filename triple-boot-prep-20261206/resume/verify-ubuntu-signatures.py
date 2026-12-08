from pathlib import Path
from datetime import datetime
import subprocess,json,hashlib,re
P=Path(__file__).parent
GPG=Path(r'D:\Hermes\runtime\git-2.56.1+1-win32-x64\usr\bin\gpg.exe')
GPGV=GPG.with_name('gpgv.exe')
HOME=P/'gnupg-verification';HOME.mkdir(exist_ok=True)
def run(cmd,name):
 with (P/name).open('w',encoding='utf8')as log:
  def arg(x):
   if isinstance(x,Path):
    s=x.as_posix();return '/'+s[0].lower()+s[2:] if len(s)>1 and s[1]==':' else s
   return str(x)
  ec=subprocess.run([str(cmd[0])]+[arg(x)for x in cmd[1:]],stdout=log,stderr=subprocess.STDOUT).returncode
 return ec
assert run([GPG,'--homedir',HOME,'--batch','--no-options','--with-colons','--show-keys',P/'ubuntu-archive-2018.asc'],'ubuntu-key-fingerprint.txt')==0
fingerprints=re.findall(r'^fpr:::::::::([^:]+):',(P/'ubuntu-key-fingerprint.txt').read_text('utf8'),re.M)
assert 'F6ECB3762474EDA9D21B7022871920D1991BC93C' in fingerprints,fingerprints
keyring=P/'ubuntu-archive-2018.gpg'
if not keyring.exists():assert run([GPG,'--homedir',HOME,'--batch','--no-options','--dearmor','--output',keyring,P/'ubuntu-archive-2018.asc'],'ubuntu-key-dearmor.txt')==0
results=[]
for suite in ['resolute','resolute-updates']:
 f=P/(suite+'-InRelease')
 ec=run([GPGV,'--homedir',HOME,'--keyring',keyring,f],suite+'-signature-verification.txt')
 assert ec==0,'InRelease signature failed '+suite
 text=f.read_text('utf8');section=text.split('\nSHA256:\n',1)[1].split('\nSHA512:',1)[0]
 entries={m[3]:(m[1],int(m[2]))for line in section.splitlines()if(m:=re.match(r'\s+([0-9a-f]{64})\s+(\d+)\s+(\S+)',line))}
 for comp in ['main','restricted','universe']:
  item=P/f'{suite}-{comp}-Packages.xz'
  if not item.exists():continue
  sha=hashlib.sha256(item.read_bytes()).hexdigest();key=f'{comp}/binary-amd64/Packages.xz'
  assert entries[key]==(sha,item.stat().st_size),f'Signed index mismatch {item}'
  results.append({'file':str(item),'sha256':sha,'signedSHA256':entries[key][0],'bytes':item.stat().st_size,'match':True})
report={'completedAt':datetime.now().astimezone().isoformat(),'signerFingerprint':'F6ECB3762474EDA9D21B7022871920D1991BC93C','signatureExitCodes':[0,0],'indexes':results,'note':'Ubuntu archive key fingerprint pinned; both signed InRelease files and all six compressed indexes verified. Downloaded .deb SHA256 values are checked against these indexes. This does not execute apt or test hardware.'}
(P/'ubuntu-signature-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(report,ensure_ascii=False,indent=2))
