from pathlib import Path, PurePosixPath
from datetime import datetime
import os,struct,uuid,json,hashlib,posixpath
OUT=Path(__file__).resolve().parent
ESP=Path('\\\\?\\Volume{7530eae6-07ad-4ce8-b1fe-0777655de02e}\\')
for rel in ['EFI/ubuntu/grub.cfg','EFI/ubuntu/BOOTX64.CSV']:
    src=ESP/rel
    blob=src.read_bytes()
    (OUT/('new-esp-'+Path(rel).name)).write_bytes(blob)
    print(rel,repr(blob.decode('utf-16' if rel.endswith('.CSV') else 'utf-8',errors='replace')))

class Ext4RO:
    def __init__(self,device,offset,limit):
        self.handle=open(device,'rb',buffering=0)
        self.base=offset;self.limit=limit
        self.sb=self.read(1024,1024)
        assert struct.unpack_from('<H',self.sb,56)[0]==0xef53,'Not ext filesystem'
        self.bs=1024<<struct.unpack_from('<I',self.sb,24)[0]
        self.ipg=struct.unpack_from('<I',self.sb,40)[0]
        self.isize=struct.unpack_from('<H',self.sb,88)[0]
        self.incompat=struct.unpack_from('<I',self.sb,96)[0]
        self.descsize=max(32,struct.unpack_from('<H',self.sb,254)[0]) if self.incompat&0x80 else 32
        assert self.bs in [1024,2048,4096,8192,16384,32768,65536]
        self.fs_uuid=str(uuid.UUID(bytes=self.sb[104:120]))
    def read(self,offset,count):
        assert 0<=offset and 0<=count and offset+count<=self.limit
        absolute=self.base+offset;begin=absolute//512*512;end=(absolute+count+511)//512*512
        self.handle.seek(begin);data=self.handle.read(end-begin)
        assert len(data)==end-begin,'Short raw read'
        return data[absolute-begin:absolute-begin+count]
    def inode(self,number):
        group=(number-1)//self.ipg;local=(number-1)%self.ipg
        gd=self.read((2 if self.bs==1024 else 1)*self.bs+group*self.descsize,self.descsize)
        table=struct.unpack_from('<I',gd,8)[0]
        if self.descsize>=64:table|=struct.unpack_from('<I',gd,40)[0]<<32
        return self.read(table*self.bs+local*self.isize,self.isize)
    def extent_list(self,node,guard=0):
        magic,entries,maximum,depth,generation=struct.unpack_from('<HHHHI',node,0)
        assert magic==0xf30a and entries<=maximum and depth<=5 and guard<=5
        out=[]
        for index in range(entries):
            pos=12+index*12
            if depth:
                _,lo,hi=struct.unpack_from('<IIH',node,pos)
                out.extend(self.extent_list(self.read((lo|(hi<<32))*self.bs,self.bs),guard+1))
            else:
                logical,length,hi,lo=struct.unpack_from('<IHHI',node,pos)
                unwritten=length>32768;length=length-32768 if unwritten else length
                out.append((logical,length,(hi<<32)|lo,unwritten))
        return out
    def data(self,number,maxbytes=24*1024*1024):
        inode=self.inode(number);mode=struct.unpack_from('<H',inode,0)[0]
        size=struct.unpack_from('<I',inode,4)[0]
        if mode&0xf000==0x8000:size|=struct.unpack_from('<I',inode,108)[0]<<32
        assert size<=maxbytes,f'Bounded read exceeded: {size}'
        if mode&0xf000==0xa000 and size<=60:return inode[40:40+size]
        flags=struct.unpack_from('<I',inode,32)[0]
        assert flags&0x80000,'Non-extent inode unsupported'
        result=bytearray(size)
        for logical,length,physical,unwritten in self.extent_list(inode[40:100]):
            start=logical*self.bs;count=min(length*self.bs,max(0,size-start))
            if count and not unwritten:result[start:start+count]=self.read(physical*self.bs,count)
        return bytes(result)
    def entries(self,number):
        data=self.data(number);offset=0;out=[]
        while offset+8<=len(data):
            child,length,namelen,ftype=struct.unpack_from('<IHBB',data,offset)
            assert length>=8 and length%4==0 and offset+length<=len(data)
            if child:out.append((data[offset+8:offset+8+namelen].decode('utf-8',errors='replace'),child,ftype))
            offset+=length
        return out
    def resolve(self,path,depth=0):
        assert depth<12
        parts=[p for p in posixpath.normpath('/'+path).split('/') if p]
        inode=2
        for index,part in enumerate(parts):
            matches=[item for item in self.entries(inode) if item[0]==part]
            if len(matches)!=1:raise FileNotFoundError(path)
            _,inode,typ=matches[0]
            if typ==7:
                link=self.data(inode).decode('utf-8')
                parent='/'+('/'.join(parts[:index]))
                dest=link if link.startswith('/') else posixpath.join(parent,link)
                return self.resolve(posixpath.join(dest,*parts[index+1:]),depth+1)
        return inode
    def file(self,path):return self.data(self.resolve(path))
    def listing(self,path):return [{'name':name,'inode':node,'type':typ} for name,node,typ in self.entries(self.resolve(path)) if name not in ['.','..']]

fs=Ext4RO(r'\\.\PhysicalDrive1',941429358592,82778783744)
report={'checkedAt':datetime.now().astimezone().isoformat(),'deviceOpenedReadOnly':True,'rootPARTUUID':'0e434dc7-3e3b-4a52-a0dc-821f598845d5','rootOffset':fs.base,'rootBytes':fs.limit,'fsUUID':fs.fs_uuid,'blockSize':fs.bs,'files':{},'directories':{}}
for name in ['/etc/os-release','/etc/fstab','/etc/default/grub','/boot/grub/grub.cfg','/var/log/installer/media-info','/var/lib/ubuntu-drivers-common/last_gfx_boot','/etc/modprobe.d/blacklist-nouveau.conf','/etc/gdm3/custom.conf']:
    try:
        blob=fs.file(name)
        target=OUT/('root'+name.replace('/','-'))
        target.write_bytes(blob)
        report['files'][name]={'localCopy':str(target),'bytes':len(blob),'sha256':hashlib.sha256(blob).hexdigest()}
        if name in ['/etc/os-release','/etc/fstab','/etc/default/grub']:print(name,blob.decode('utf-8',errors='replace'))
    except FileNotFoundError:report['files'][name]={'exists':False}
for name in ['/boot','/lib/modules','/etc/modprobe.d','/var/log/installer']:
    try:report['directories'][name]=fs.listing(name)
    except FileNotFoundError:report['directories'][name]=None
# Read only package names, versions, and installation status; no account data.
status=fs.file('/var/lib/dpkg/status').decode('utf-8',errors='replace')
packages=[]
for para in status.split('\n\n'):
    fields=dict(line.split(': ',1) for line in para.splitlines() if ': ' in line and not line.startswith(' '))
    name=fields.get('Package','')
    if any(s in name for s in ['nvidia','linux-image','linux-modules','gdm3','ubuntu-desktop','grub-efi','shim-signed']):
        packages.append({key:fields.get(key,'') for key in ['Package','Status','Version','Architecture']})
report['relevantPackages']=packages
(OUT/'installed-system-readonly.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({key:value for key,value in report.items() if key not in ['files']},ensure_ascii=False,indent=2))
