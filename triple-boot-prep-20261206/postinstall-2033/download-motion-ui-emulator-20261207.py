"""Get a hash-verified portable QEMU, extracting MSI data without installing it."""
from pathlib import Path
import ctypes,hashlib,json,os,subprocess,urllib.request
from ctypes import wintypes as W
from datetime import datetime
BASE=Path(__file__).resolve().parent/'usb-motion-ui-20261207/tools'
ZIPURL='https://www.7-zip.org/a/7z2606-x64.msi'
ZIPSHA='6dc822569e777d9a3ecd5ffcbc22b55600af87e6c5d9810a64e8566cf5a4af9f'
QURL='https://qemu.weilnetz.de/w64/qemu-w64-setup-20261205.exe'

def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def download(url,path,expected,algorithm,maxbytes):
    require(not path.exists() and not path.with_suffix(path.suffix+'.download').exists(),'Archive already attempted: '+str(path))
    temp=path.with_suffix(path.suffix+'.download');digest=hashlib.new(algorithm);count=0;nextprogress=16*1024*1024
    with urllib.request.urlopen(url,timeout=45) as response,temp.open('xb') as out:
        while chunk:=response.read(1024*1024):
            count+=len(chunk);require(count<=maxbytes,'Unexpected archive size');out.write(chunk);digest.update(chunk)
            if count>=nextprogress:print(json.dumps({'url':url,'downloadedBytes':count}),flush=True);nextprogress+=16*1024*1024
        out.flush();os.fsync(out.fileno())
    require(digest.hexdigest()==expected,'Downloaded hash differs from published hash');os.replace(temp,path)
    return {'url':url,'bytes':count,algorithm:expected}
def extract_msi_data(msipath,out):
    # Only read the MSI database/streams. Never execute installer actions or register a product.
    msi=ctypes.WinDLL('msi');db=W.UINT();view=W.UINT();rec=W.UINT()
    msi.MsiOpenDatabaseW.argtypes=[W.LPCWSTR,W.LPCWSTR,ctypes.POINTER(W.UINT)]
    msi.MsiDatabaseOpenViewW.argtypes=[W.UINT,W.LPCWSTR,ctypes.POINTER(W.UINT)]
    msi.MsiViewExecute.argtypes=[W.UINT,W.UINT];msi.MsiViewFetch.argtypes=[W.UINT,ctypes.POINTER(W.UINT)]
    msi.MsiRecordGetStringW.argtypes=[W.UINT,W.UINT,W.LPWSTR,ctypes.POINTER(W.DWORD)]
    msi.MsiRecordReadStream.argtypes=[W.UINT,W.UINT,ctypes.c_void_p,ctypes.POINTER(W.DWORD)]
    msi.MsiCloseHandle.argtypes=[W.UINT]
    require(msi.MsiOpenDatabaseW(str(msipath),None,ctypes.byref(db))==0,'Cannot read MSI database')
    def records(sql):
        vv=W.UINT();require(msi.MsiDatabaseOpenViewW(db,sql,ctypes.byref(vv))==0,'Cannot open read-only MSI view')
        try:
            require(msi.MsiViewExecute(vv,0)==0,'Cannot execute MSI query')
            while True:
                rr=W.UINT();status=msi.MsiViewFetch(vv,ctypes.byref(rr))
                if status==259:break
                require(status==0,'Cannot read MSI record')
                try:yield rr
                finally:msi.MsiCloseHandle(rr)
        finally:msi.MsiCloseHandle(vv)
    def field(rr,index):
        buf=ctypes.create_unicode_buffer(2048);length=W.DWORD(2048)
        require(msi.MsiRecordGetStringW(rr,index,buf,ctypes.byref(length))==0,'Cannot read MSI field');return buf.value
    try:
        mapping={field(rr,1):field(rr,2).split('|')[-1] for rr in records('SELECT `File`, `FileName` FROM `File`')}
        cabinets=[]
        for rr in records('SELECT `Name`, `Data` FROM `_Streams`'):
            name=field(rr,1)
            if not name.lower().endswith('.cab'):continue
            require(Path(name).name==name and '..' not in name,'Unsafe MSI cabinet name');cab=out/name;total=0
            with cab.open('xb') as f:
                while True:
                    buf=ctypes.create_string_buffer(65536);size=W.DWORD(65536)
                    require(msi.MsiRecordReadStream(rr,2,buf,ctypes.byref(size))==0,'Cannot read MSI cabinet stream')
                    if not size.value:break
                    total+=size.value;require(total<30*1024*1024,'MSI cabinet too large');f.write(buf.raw[:size.value])
            cabinets.append(cab)
        require(cabinets,'No embedded cabinet in MSI')
    finally:msi.MsiCloseHandle(db)
    raw=out/'cab-files';raw.mkdir()
    for cab in cabinets:subprocess.run(['C:/Windows/System32/expand.exe','-F:*',str(cab),str(raw)],check=True)
    for wanted in ('7z.exe','7z.dll'):
        keys=[k for k,v in mapping.items() if v.casefold()==wanted.casefold()];require(len(keys)==1,'Expected7zip file absent fromMSI table')
        source=raw/keys[0];require(source.is_file(),'Expected cabinet file missing: '+keys[0]);target=out/wanted
        with target.open('xb') as f:f.write(source.read_bytes())
    return out/'7z.exe'
def main():
    BASE.mkdir(parents=True,exist_ok=True);record=BASE/'qemu-download-receipt.json';extractor=BASE/'7zip-portable';qemu=BASE/'qemu-portable'
    require(not record.exists() and not extractor.exists() and not qemu.exists(),'Emulator preparation already attempted; inspect before retry')
    msi=BASE/'7z2606-x64.msi';seven=download(ZIPURL,msi,ZIPSHA,'sha256',10*1024*1024)
    extractor.mkdir();exe=extract_msi_data(msi,extractor)
    with urllib.request.urlopen(QURL.removesuffix('.exe')+'.sha512',timeout=30) as r:checksum=r.read(8192).decode('ascii')
    digest=checksum.split()[0].lower();require(len(digest)==128 and all(c in '0123456789abcdef' for c in digest),'Malformed publishedQEMU checksum')
    qarchive=BASE/'qemu-w64-setup-20261205.exe';qmeta=download(QURL,qarchive,digest,'sha512',300*1024*1024)
    qemu.mkdir();subprocess.run([str(exe),'x',str(qarchive),'-o'+str(qemu),'-y','-bso0','-bsp0'],check=True)
    result={'finishedAt':datetime.now().astimezone().isoformat(),'extractor':seven,'qemu':qmeta,'directory':str(qemu),'MSIReadOnlyDatabaseExtraction':True,'installerExecuted':False,'systemInstalled':False,'PATHChanged':False}
    with record.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(result,indent=2),flush=True)
if __name__=='__main__':main()
