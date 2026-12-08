"""Read-only package/control/ELF/theme metadata inspection. Never execute binaries."""
from pathlib import Path
from datetime import datetime
import json,io,tarfile,struct,subprocess,re,hashlib
from PIL import Image
OUT=Path(__file__).resolve().parent
DELIVERY=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06')
SOFTWARE=DELIVERY/'03-Ubuntu软件'
USB=Path('G:/')

def control_fields(text):
    result={};key=None
    for line in text.splitlines():
        if line.startswith(' ') and key:result[key]+='\n'+line
        elif ': ' in line:key,value=line.split(': ',1);result[key]=value
    return result

def ar_control(path):
    with path.open('rb') as f:
        assert f.read(8)==b'!<arch>\n'
        while True:
            header=f.read(60)
            if not header:raise ValueError('control archive absent')
            name=header[:16].decode().strip().rstrip('/');size=int(header[48:58])
            if name.startswith('control.tar'):
                data=f.read(size)
                try:
                    with tarfile.open(fileobj=io.BytesIO(data),mode='r:*') as t:
                        m=next(x for x in t.getmembers() if x.name.lstrip('./')=='control')
                        text=t.extractfile(m).read().decode()
                except tarfile.ReadError:
                    # Windows bundled bsdtar supports zstd; stdout only, no extraction.
                    proc=subprocess.run(['tar.exe','-xOf','-','./control'],input=data,capture_output=True,check=True)
                    text=proc.stdout.decode()
                return {'control_member':name,'fields':control_fields(text)}
            f.seek(size+(size%2),1)

def elf_dynamic(path):
    with path.open('rb') as f:
        head=f.read(64)
        assert head[:6]==b'\x7fELF\x02\x01','Requires ELF64 little endian'
        phoff=struct.unpack_from('<Q',head,32)[0];entsize,count=struct.unpack_from('<HH',head,54)
        segments=[]
        for i in range(count):
            f.seek(phoff+i*entsize);v=struct.unpack('<IIQQQQQQ',f.read(56))
            segments.append(dict(type=v[0],offset=v[2],vaddr=v[3],filesz=v[5]))
        dynamic=next(s for s in segments if s['type']==2)
        f.seek(dynamic['offset']);data=f.read(dynamic['filesz']);tags=[]
        for off in range(0,len(data),16):
            tag,value=struct.unpack_from('<QQ',data,off)
            if tag==0:break
            tags.append((tag,value))
        st=next(value for tag,value in tags if tag==5)
        string_size=next(value for tag,value in tags if tag==10)
        load=next(s for s in segments if s['type']==1 and s['vaddr']<=st<s['vaddr']+s['filesz'])
        f.seek(load['offset']+st-load['vaddr']);strings=f.read(string_size)
        needed=[strings[v:].split(b'\0',1)[0].decode() for t,v in tags if t==1]
        interp=None
        for s in segments:
            if s['type']==3:f.seek(s['offset']);interp=f.read(s['filesz']).rstrip(b'\0').decode()
        return {'elf_class':64,'machine':struct.unpack_from('<H',head,18)[0],'interpreter':interp,'DT_NEEDED':needed}

def packages(path):
    return [control_fields(x) for x in path.read_text('utf-8').split('\n\n') if x.strip()]

def manifest(path):
    return {n.split(':')[0]:v for n,v in (line.split('\t',1) for line in path.read_text().splitlines() if '\t' in line)}

result={'timestamp':datetime.now().astimezone().isoformat(),'read_only':True,'no_binaries_executed':True}
result['software_files']=[{'name':p.name,'bytes':p.stat().st_size} for p in SOFTWARE.iterdir() if p.is_file()]
result['chatgpt_control']=ar_control(SOFTWARE/'chatgpt_amd64.deb')
result['magpie_elf']=elf_dynamic(SOFTWARE/'magpie-linux-amd64')
ms={name:manifest(USB/'casper'/name) for name in ['minimal.manifest.full','minimal.standard.manifest.full','minimal.standard.live.manifest.full']}
result['selected_manifest_libraries']={name:{p:v for p,v in m.items() if re.match(r'^(libgtk-3|libwebkit2gtk-4\.1|libayatana-appindicator|libnss3|libgbm1|libasound2|libnotify4|libxss1|libxtst6|libc6$|libstdc\+\+6$|linux-headers-|dkms$|build-essential$|gcc-[0-9]+$|make$|ubuntu-drivers-common$)',p)} for name,m in ms.items()}
result['chatgpt_dep_presence_by_manifest']={}
for clause in result['chatgpt_control']['fields'].get('Depends','').split(','):
    alternatives=[re.split(r'[\s(:]',s.strip())[0] for s in clause.split('|')]
    result['chatgpt_dep_presence_by_manifest'][clause.strip()]={name:{p:m[p] for p in alternatives if p in m} for name,m in ms.items()}
restricted=packages(USB/'dists/resolute/restricted/binary-amd64/Packages')
result['nvidia_restricted_packages']=[]
for p in restricted:
    if any(term in p.get('Package','') for term in ['nvidia-driver','nvidia-kernel-source','linux-modules-nvidia','nvidia-dkms']):
        result['nvidia_restricted_packages'].append({k:p[k] for k in ['Package','Version','Depends','Provides','Description','Filename','Size','SHA256'] if k in p})
result['nvidia_any_open_named_package']=any('open' in p.get('Package','') for p in restricted)
# Parse control of the exact kernel-source packages to resolve suffix ambiguity.
result['nvidia_source_controls']=[]
for p in restricted:
    if p.get('Package','').startswith('nvidia-kernel-source-'):
        result['nvidia_source_controls'].append({'path':p['Filename'],**ar_control(USB/p['Filename'])})

live=Path('H:/EFI/ubuntu/theme')
backup=DELIVERY/'01-安装前备份/当前ESP-H/EFI/ubuntu/theme'
result['theme']={'source':str(live),'backup_reference':str(backup),'files':[]}
for p in sorted(live.rglob('*')):
    if not p.is_file():continue
    rel=p.relative_to(live).as_posix();b=p.read_bytes();ref=backup/rel
    row={'path':rel,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'backup_matches':ref.is_file() and b==ref.read_bytes()}
    if p.suffix=='.png':
        with Image.open(io.BytesIO(b)) as im:row['image']={'width':im.width,'height':im.height,'mode':im.mode};im.verify()
    if p.suffix=='.pf2':
        chunks={};off=0
        while off+8<=len(b):
            tag=b[off:off+4].decode('ascii','replace');size=struct.unpack_from('>I',b,off+4)[0]
            if off+8+size>len(b):break
            if tag in ['FILE','NAME','FAMI','PTSZ']:chunks[tag]=b[off+8:off+8+size].hex() if tag=='PTSZ' else b[off+8:off+8+size].rstrip(b'\0').decode('utf-8','replace')
            off+=8+size
        row['pf2_headers']=chunks
    result['theme']['files'].append(row)
result['theme']['all_backup_matches']=all(p['backup_matches'] for p in result['theme']['files'])
result['theme']['theme_text']=(live/'theme.txt').read_text('utf-8-sig')
(OUT/'offline-and-theme.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
