"""Resume after verified MSI extraction; failed previous step only read remote checksum."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,subprocess,urllib.request
BASE=Path(__file__).resolve().parent/'usb-motion-ui-20261207/tools'
URL='https://qemu.weilnetz.de/w64/qemu-w64-setup-20261205.exe'
SHA='75a3f5a47f5194d18f76843bf58b988054e111b2a5139d862d1b9554d1291333813c00186e80d5aa25121e3d9465cd79790e55a7e6eeada766d6cdaaaa1e2cf2'
def main():
    archive=BASE/'qemu-w64-setup-20261205.exe';temp=archive.with_suffix('.exe.download');out=BASE/'qemu-portable';receipt=BASE/'qemu-download-receipt.json'
    if any(p.exists() for p in (archive,temp,out,receipt)):raise RuntimeError('QEMU download/extraction state changed; inspect first')
    if hashlib.sha256((BASE/'7z2606-x64.msi').read_bytes()).hexdigest()!='6dc822569e777d9a3ecd5ffcbc22b55600af87e6c5d9810a64e8566cf5a4af9f':raise RuntimeError('Original extractor MSI hash differs')
    for n in ('7z.exe','7z.dll'):
        if (BASE/'7zip-portable'/n).read_bytes()!=(BASE/'7zip-portable/cab-files'/('_'+n)).read_bytes():raise RuntimeError('Extracted MSI executable differs')
    digest=hashlib.sha512();count=0;nextprogress=16*1024*1024
    with urllib.request.urlopen(URL,timeout=45) as r,temp.open('xb') as f:
        while block:=r.read(1024*1024):
            count+=len(block)
            if count>300*1024*1024:raise RuntimeError('Unexpected archive size')
            digest.update(block);f.write(block)
            if count>=nextprogress:print(json.dumps({'downloadedBytes':count}),flush=True);nextprogress+=16*1024*1024
        f.flush();os.fsync(f.fileno())
    if digest.hexdigest()!=SHA:raise RuntimeError('QEMU official SHA512 mismatch')
    os.replace(temp,archive);out.mkdir()
    subprocess.run([str(BASE/'7zip-portable/7z.exe'),'x',str(archive),'-o'+str(out),'-y','-bso0','-bsp0'],check=True)
    if not (out/'qemu-system-x86_64.exe').is_file():raise RuntimeError('QEMU binary not found after extraction')
    result={'finishedAt':datetime.now().astimezone().isoformat(),'source':URL,'checksumSource':URL.removesuffix('.exe')+'.sha512','SHA512':SHA,'bytes':count,'directory':str(out),'installerExecuted':False,'systemInstalled':False,'PATHChanged':False}
    with receipt.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(result,indent=2),flush=True)
if __name__=='__main__':main()
