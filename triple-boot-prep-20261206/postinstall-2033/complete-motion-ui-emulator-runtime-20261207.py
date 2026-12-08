"""Add only missing portable emulator DLLs and paired OVMF test firmware."""
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import hashlib,io,json,os,subprocess,tarfile,urllib.request
BASE=Path(__file__).resolve().parent/'usb-motion-ui-20261207/tools'
OUT=BASE/'emulator-runtime-extra'
SEVEN=BASE/'7zip-portable/7z.exe'
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
def get(url,name):
 p=OUT/name;require(not p.exists(),'Dependency archive already exists')
 with urllib.request.urlopen(url,timeout=35) as r,p.open('xb') as f:
  length=0
  while chunk:=r.read(1024*1024):
   length+=len(chunk);require(length<30*1024*1024,'Dependency too large');f.write(chunk)
  f.flush();os.fsync(f.fileno())
 return {'url':url,'file':name,'bytes':p.stat().st_size,'SHA256':hashlib.sha256(p.read_bytes()).hexdigest()}
def main():
 require(not OUT.exists(),'Runtime preparation exists; inspect before retry');OUT.mkdir()
 urls=[('https://repo.msys2.org/mingw/mingw64/mingw-w64-x86_64-openssl-3.6.5-1-any.pkg.tar.zst','openssl.pkg.tar.zst'),('https://deb.debian.org/debian/pool/main/e/edk2/ovmf_2025.02-8+deb13u1_all.deb','ovmf.deb')]
 with ThreadPoolExecutor(max_workers=2) as pool:records=list(pool.map(lambda x:get(*x),urls))
 subprocess.run([str(SEVEN),'x',str(OUT/'openssl.pkg.tar.zst'),'-o'+str(OUT/'openssl-container'),'-y','-bso0'],check=True)
 archives=list((OUT/'openssl-container').glob('*'));require(len(archives)==1,'Unexpected zstd container')
 with tarfile.open(archives[0]) as t:
  for name in ('libcrypto-3-x64.dll','libssl-3-x64.dll'):
   member=next((m for m in t.getmembers() if m.name.endswith('/bin/'+name)),None);require(member is not None,'Missing official DLL '+name)
   target=BASE/'qemu-portable'/name;require(not target.exists(),'Do not overwrite emulator DLL')
   with target.open('xb') as f:f.write(t.extractfile(member).read())
 raw=(OUT/'ovmf.deb').read_bytes();require(raw.startswith(b'!<arch>\n'),'OVMF is not Debian ar package');pos=8;payload=None
 while pos+60<=len(raw):
  header=raw[pos:pos+60];name=header[:16].decode('ascii').strip().rstrip('/');size=int(header[48:58].decode('ascii'));data=raw[pos+60:pos+60+size]
  if name.startswith('data.tar'):payload=data;break
  pos+=60+size+(size%2)
 require(payload is not None,'Debian data archive missing')
 with tarfile.open(fileobj=io.BytesIO(payload),mode='r:*') as t:
  for name in ('OVMF_CODE_4M.fd','OVMF_VARS_4M.fd'):
   members=[m for m in t.getmembers() if m.name.endswith('/'+name) and m.isfile()];require(len(members)==1,'Paired OVMF firmware absent')
   with (OUT/name).open('xb') as f:f.write(t.extractfile(members[0]).read())
 result={'finishedAt':datetime.now().astimezone().isoformat(),'status':'PORTABLE_EMULATOR_RUNTIME_COMPLETED','sources':records,'DLLsAddedOnlyToTaskQemu':True,'systemInstalled':False,'pairedCode':str(OUT/'OVMF_CODE_4M.fd'),'pairedVars':str(OUT/'OVMF_VARS_4M.fd'),'testOnly':True}
 (OUT/'receipt.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2),flush=True)
if __name__=='__main__':main()
