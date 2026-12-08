"""Small deterministic FAT32 disk image for isolated UEFI tests, never a host disk."""
from pathlib import Path
import math,struct
SECTOR=512
TOTAL=262144
RESERVED=32
FAT_SECTORS=2048
DATA_START=RESERVED+2*FAT_SECTORS
class Node:
    def __init__(self,name,parent=None,data=None):self.name=name;self.parent=parent;self.data=data;self.children=[];self.alias=b'';self.clusters=[]
    @property
    def directory(self):return self.data is None

def checksum(alias):
    value=0
    for b in alias:value=(((value&1)<<7)+(value>>1)+b)&255
    return value

def long_entries(name,alias):
    raw=name.encode('utf-16le')+b'\0\0';units=list(struct.unpack('<'+'H'*(len(raw)//2),raw))
    while len(units)%13:units.append(0xffff)
    chunks=[units[i:i+13] for i in range(0,len(units),13)];entries=[]
    for i in range(len(chunks)-1,-1,-1):
        out=bytearray(32);out[0]=(i+1)|(0x40 if i==len(chunks)-1 else 0);out[11]=0x0f;out[13]=checksum(alias)
        out[1:11]=struct.pack('<5H',*chunks[i][:5]);out[14:26]=struct.pack('<6H',*chunks[i][5:11]);out[28:32]=struct.pack('<2H',*chunks[i][11:]);entries.append(bytes(out))
    return entries

def short_entry(alias,directory,cluster,size):
    out=bytearray(32);out[:11]=alias;out[11]=0x10 if directory else 0x20
    struct.pack_into('<H',out,20,cluster>>16);struct.pack_into('<H',out,26,cluster&65535);struct.pack_into('<I',out,28,size)
    return bytes(out)

def build(path,files):
    path=Path(path)
    if path.exists():raise RuntimeError('Test image exists; never overwrite')
    root=Node('');nodes=[root]
    for rel,data in sorted(files.items()):
        parts=Path(rel).parts
        if Path(rel).is_absolute() or '..' in parts:raise ValueError('Unsafe FAT test path')
        parent=root
        for name in parts[:-1]:
            found=next((n for n in parent.children if n.name.casefold()==name.casefold()),None)
            if found is None:found=Node(name,parent);parent.children.append(found);nodes.append(found)
            if not found.directory:raise ValueError('Conflicting file/directory')
            parent=found
        if any(n.name.casefold()==parts[-1].casefold() for n in parent.children):raise ValueError('Duplicate FAT test path')
        child=Node(parts[-1],parent,bytes(data));parent.children.append(child);nodes.append(child)
    for directory in [n for n in nodes if n.directory]:
        used=set()
        for child in directory.children:
            if '.' in child.name:base,ext=child.name.rsplit('.',1)
            else:base,ext=child.name,''
            clean=''.join(c for c in base.upper() if c.isalnum() and ord(c)<128) or 'FILE';ext=''.join(c for c in ext.upper() if c.isalnum() and ord(c)<128)[:3]
            serial=1;alias=(clean[:8].ljust(8)+ext.ljust(3)).encode()
            while alias in used:
                suffix='~'+str(serial);alias=((clean[:8-len(suffix)]+suffix).ljust(8)+ext.ljust(3)).encode();serial+=1
            used.add(alias);child.alias=alias
    next_cluster=2
    for n in nodes:
        if n.directory:
            count=(0 if n is root else 2)+sum(len(long_entries(c.name,c.alias))+1 for c in n.children)+1
            size=count*32
        else:size=len(n.data)
        count=max(1,math.ceil(size/SECTOR)) if n.directory else math.ceil(size/SECTOR)
        n.clusters=list(range(next_cluster,next_cluster+count));next_cluster+=count
    if next_cluster>=TOTAL-DATA_START:raise RuntimeError('Test FAT image full')
    fat=bytearray(FAT_SECTORS*SECTOR);struct.pack_into('<II',fat,0,0x0ffffff8,0xffffffff)
    for n in nodes:
        for i,c in enumerate(n.clusters):struct.pack_into('<I',fat,c*4,n.clusters[i+1] if i+1<len(n.clusters) else 0x0fffffff)
    boot=bytearray(SECTOR);boot[:3]=b'\xebX\x90';boot[3:11]=b'TBUIFAT '
    struct.pack_into('<HBHBHHBHHHII',boot,11,512,1,RESERVED,2,0,0,0xf8,0,63,255,0,TOTAL)
    struct.pack_into('<IHHIHH',boot,36,FAT_SECTORS,0,0,2,1,6);boot[64]=0x80;boot[66]=0x29;struct.pack_into('<I',boot,67,0x54425549)
    boot[71:82]=b'TBUI_TEST  ';boot[82:90]=b'FAT32   ';boot[510:512]=b'\x55\xaa'
    fs=bytearray(SECTOR);struct.pack_into('<I',fs,0,0x41615252);struct.pack_into('<III',fs,484,0x61417272,0xffffffff,0xffffffff);struct.pack_into('<I',fs,508,0xaa550000)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f:
        f.truncate(TOTAL*SECTOR)
        for sector,data in ((0,boot),(1,fs),(6,boot),(7,fs),(RESERVED,fat),(RESERVED+FAT_SECTORS,fat)):
            f.seek(sector*SECTOR);f.write(data)
        for n in nodes:
            if n.directory:
                entries=[]
                if n is not root:
                    entries+=[short_entry(b'.          ',True,n.clusters[0],0),short_entry(b'..         ',True,0 if n.parent is root else n.parent.clusters[0],0)]
                for c in n.children:entries+=long_entries(c.name,c.alias)+[short_entry(c.alias,c.directory,c.clusters[0] if c.clusters else 0,0 if c.directory else len(c.data))]
                data=b''.join(entries)+bytes(32)
            else:data=n.data
            for i,c in enumerate(n.clusters):f.seek((DATA_START+c-2)*SECTOR);f.write(data[i*SECTOR:(i+1)*SECTOR].ljust(SECTOR,b'\0'))
    for rel,data in files.items():
        if read_file(path,rel)!=data:raise RuntimeError('Test image initial readback differs: '+rel)
    return {'path':str(path),'bytes':TOTAL*SECTOR,'files':len(files),'usedClusters':next_cluster-2}

def read_file(path,relative):
    with Path(path).open('rb') as f:
        boot=f.read(SECTOR);bps=struct.unpack_from('<H',boot,11)[0];spc=boot[13];reserved=struct.unpack_from('<H',boot,14)[0];nfats=boot[16];fatsize=struct.unpack_from('<I',boot,36)[0];root=struct.unpack_from('<I',boot,44)[0];datastart=reserved+nfats*fatsize
        if bps!=512 or spc!=1:raise ValueError('Unexpected test image geometry')
        f.seek(reserved*512);fat=f.read(fatsize*512)
        def chain(c):
            result=[];seen=set()
            while 2<=c<0x0ffffff8:
                if c in seen:raise ValueError('FAT cycle')
                seen.add(c);f.seek((datastart+c-2)*512);result.append(f.read(512));c=struct.unpack_from('<I',fat,c*4)[0]&0x0fffffff
            return b''.join(result)
        cluster=root;size=None
        for part in Path(relative).parts:
            raw=chain(cluster);pending={};found=False
            for off in range(0,len(raw),32):
                e=raw[off:off+32]
                if e[0]==0:break
                if e[0]==0xe5:pending={};continue
                if e[11]==0x0f:
                    units=struct.unpack('<5H',e[1:11])+struct.unpack('<6H',e[14:26])+struct.unpack('<2H',e[28:32]);pending[e[0]&31]=units;continue
                if pending:
                    units=sum((list(pending[k]) for k in sorted(pending)),[]);units=[u for u in units if u not in (0,0xffff)];name=struct.pack('<'+'H'*len(units),*units).decode('utf-16le');pending={}
                else:
                    stem=e[:8].decode('ascii').rstrip();ext=e[8:11].decode('ascii').rstrip();name=stem+('.'+ext if ext else '')
                if name.casefold()==part.casefold():cluster=(struct.unpack_from('<H',e,20)[0]<<16)|struct.unpack_from('<H',e,26)[0];size=struct.unpack_from('<I',e,28)[0];found=True;break
            if not found:raise FileNotFoundError(relative)
        return chain(cluster)[:size]
