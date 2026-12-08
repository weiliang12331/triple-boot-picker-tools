"""Complete the portable emulator's missing SDL3 runtime from the official MSYS2 package."""
from pathlib import Path
from datetime import datetime
import hashlib,json,subprocess,tarfile,urllib.request
BASE=Path(__file__).resolve().parent/'usb-motion-ui-20261207/tools'
OUT=BASE/'sdl3-runtime-extra'
URL='https://repo.msys2.org/mingw/mingw64/mingw-w64-x86_64-sdl3-3.4.22-1-any.pkg.tar.zst'
def main():
    if OUT.exists() or (BASE/'qemu-portable/SDL3.dll').exists():raise RuntimeError('SDL runtime preparation already attempted; inspect before retry')
    OUT.mkdir();archive=OUT/'sdl3.pkg.tar.zst'
    with urllib.request.urlopen(URL,timeout=35) as r,archive.open('xb') as f:
        count=0
        while block:=r.read(1024*1024):
            count+=len(block)
            if count>10*1024*1024:raise RuntimeError('Unexpected SDL3 package size')
            f.write(block)
    subprocess.run([str(BASE/'7zip-portable/7z.exe'),'x',str(archive),'-o'+str(OUT/'container'),'-y','-bso0'],check=True)
    archives=list((OUT/'container').glob('*'))
    if len(archives)!=1:raise RuntimeError('Unexpected SDL3 zstd container')
    with tarfile.open(archives[0]) as t:
        wanted=next((m for m in t.getmembers() if m.name.endswith('/bin/SDL3.dll')),None)
        if wanted is None:raise RuntimeError('Official package missing SDL3.dll')
        data=t.extractfile(wanted).read()
        with (BASE/'qemu-portable/SDL3.dll').open('xb') as f:f.write(data)
    report={'finishedAt':datetime.now().astimezone().isoformat(),'source':URL,'archiveSHA256':hashlib.sha256(archive.read_bytes()).hexdigest(),'DLLSHA256':hashlib.sha256(data).hexdigest(),'systemInstalled':False,'onlyTaskQemuChanged':True}
    (OUT/'receipt.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    subprocess.run([str(BASE/'qemu-portable/qemu-system-x86_64.exe'),'--version'],check=True,timeout=20)
    print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':main()
