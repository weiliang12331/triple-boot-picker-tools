"""Download official, hash-pinned portable Zig compiler into this task only."""
from pathlib import Path
import hashlib,json,os,urllib.request,zipfile
from datetime import datetime
BASE=Path(__file__).resolve().parent/'usb-motion-ui-20261207/tools'
URL='https://ziglang.org/download/0.14.1/zig-x86_64-windows-0.14.1.zip'
SHA='554f5378228923ffd558eac35e21af020c73789d87afeabf4bfd16f2e6feed2c'
SIZE=82229343

def main():
    archive=BASE/'zig-x86_64-windows-0.14.1.zip';temp=BASE/'zig-x86_64-windows-0.14.1.zip.download'
    dest=BASE/'zig-x86_64-windows-0.14.1';receipt=BASE/'zig-download-receipt.json'
    if archive.exists() or temp.exists() or dest.exists() or receipt.exists():raise RuntimeError('Download/extraction already attempted; inspect before retry')
    BASE.mkdir(parents=True,exist_ok=True)
    count=0;digest=hashlib.sha256();next_progress=8*1024*1024
    with urllib.request.urlopen(URL,timeout=40) as response,temp.open('xb') as out:
        while chunk:=response.read(1024*1024):
            count+=len(chunk)
            if count>SIZE:raise RuntimeError('Compiler download exceeds official size')
            out.write(chunk);digest.update(chunk)
            if count>=next_progress:print(json.dumps({'downloadedBytes':count,'expectedBytes':SIZE}),flush=True);next_progress+=8*1024*1024
        out.flush();os.fsync(out.fileno())
    if count!=SIZE or digest.hexdigest()!=SHA:raise RuntimeError('Official compiler size/hash mismatch; archive not used')
    os.replace(temp,archive)
    with zipfile.ZipFile(archive) as z:
        total=0
        for member in z.infolist():
            target=(BASE/member.filename).resolve();total+=member.file_size
            if target!=BASE.resolve() and BASE.resolve() not in target.parents:raise RuntimeError('Unsafe compiler archive path')
            if total>1024*1024*1024:raise RuntimeError('Unexpected unpacked compiler size')
        z.extractall(BASE)
    if not (dest/'zig.exe').is_file():raise RuntimeError('Compiler executable missing after extraction')
    result={'downloadedAt':datetime.now().astimezone().isoformat(),'source':URL,'metadataSource':'https://ziglang.org/download/index.json','SHA256':SHA,'bytes':count,'executable':str(dest/'zig.exe'),'portableTaskLocalOnly':True,'PATHChanged':False,'systemInstalled':False}
    receipt.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2),flush=True)
if __name__=='__main__':main()
