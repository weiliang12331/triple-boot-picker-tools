from pathlib import Path
import ast,struct,json,hashlib,gzip,io,os
from compression import zstd
OUT=Path(__file__).resolve().parent
source=(OUT/'inspect-installed-readonly.py').read_text('utf-8')
tree=ast.parse(source)
cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Ext4RO')
module='from pathlib import Path\nimport struct,uuid,posixpath\n'+ast.get_source_segment(source,cls).replace('maxbytes=24*1024*1024','maxbytes=768*1024*1024')+'\n'
modulefile=OUT/'ext4ro.py'
assert not modulefile.exists();modulefile.write_text(module,encoding='utf-8')
namespace={};exec(compile(module,str(modulefile),'exec'),namespace)
fs=namespace['Ext4RO'](r'\\.\PhysicalDrive1',941429358592,82778783744)
STAGE=OUT/'maintenance-stage';STAGE.mkdir(exist_ok=True)
for name,dst in [('/boot/vmlinuz-7.0.0-44-generic','vmlinuz'),('/boot/initrd.img-7.0.0-44-generic','initrd-original.img')]:
    blob=fs.file(name);(STAGE/dst).write_bytes(blob)
    print(json.dumps({'source':name,'bytes':len(blob),'sha256':hashlib.sha256(blob).hexdigest()}),flush=True)

# Inspect actual initramfs, preserving its contents as read-only extracted evidence.
raw=(STAGE/'initrd-original.img').read_bytes();pos=0;members={};formats=[]
def parse_cpio(data,pos):
    global members
    while data[pos:pos+6] in [b'070701',b'070702']:
        header=data[pos:pos+110]
        values=[int(header[6+i*8:14+i*8],16) for i in range(13)]
        size=values[6];namesize=values[11];name=data[pos+110:pos+110+namesize-1].decode('utf-8',errors='replace')
        start=(pos+110+namesize+3)//4*4;end=start+size
        assert end<=len(data)
        if name!='TRAILER!!!':members[name.lstrip('./')]={'mode':values[1],'data':data[start:end]}
        pos=(end+3)//4*4
        if name=='TRAILER!!!':break
    return pos
while pos<len(raw):
    while pos<len(raw) and raw[pos]==0:pos+=1
    if pos>=len(raw):break
    if raw[pos:pos+6] in [b'070701',b'070702']:
        formats.append({'offset':pos,'type':'cpio'});pos=parse_cpio(raw,pos);continue
    if raw[pos:pos+4]==b'\x28\xb5\x2f\xfd':
        formats.append({'offset':pos,'type':'zstd'});data=zstd.decompress(raw[pos:]);at=0
        while at<len(data):
            while at<len(data) and data[at]==0:at+=1
            if at>=len(data):break
            assert data[at:at+6] in [b'070701',b'070702'],data[at:at+16]
            at=parse_cpio(data,at)
        break
    if raw[pos:pos+3]==b'\x1f\x8b\x08':
        formats.append({'offset':pos,'type':'gzip'});data=gzip.decompress(raw[pos:]);parse_cpio(data,0);break
    raise RuntimeError(f'Unexpected initramfs format at {pos}: {raw[pos:pos+16]!r}')
for name in ['init','scripts/functions','scripts/local','scripts/init-top/udev','scripts/local-premount/resume']:
    if name in members:(OUT/('initramfs-'+name.replace('/','-'))).write_bytes(members[name]['data'])
summary={'formats':formats,'memberCount':len(members),'scripts':sorted(n for n in members if n.startswith('scripts/')),'binaries':sorted(n for n in members if n.startswith(('bin/','sbin/','usr/bin/','usr/sbin/')))}
(OUT/'initramfs-contents.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
# Resolve dependencies of a bounded set of maintenance utilities from the real installed OS.
def elfdeps(blob):
    assert blob[:5]==b'\x7fELF\x02' and blob[5]==1
    phoff=struct.unpack_from('<Q',blob,32)[0];entsize,num=struct.unpack_from('<HH',blob,54)
    segments=[];dynamic=None
    for i in range(num):
        vals=struct.unpack_from('<IIQQQQQQ',blob,phoff+i*entsize)
        typ,flags,off,va,pa,filesz,memsz,align=vals
        if typ==1:segments.append((va,va+filesz,off))
        if typ==2:dynamic=(off,filesz)
    if dynamic is None:return []
    tags={};needed=[]
    for off in range(dynamic[0],sum(dynamic),16):
        typ,val=struct.unpack_from('<qQ',blob,off)
        if typ==0:break
        if typ==1:needed.append(val)
        tags[typ]=val
    if 5 not in tags:return []
    va=tags[5];strbase=next(off+va-start for start,end,off in segments if start<=va<end)
    return [blob[strbase+n:blob.index(b'\0',strbase+n)].decode() for n in needed]

TOOL=STAGE/'tools';(TOOL/'bin').mkdir(parents=True,exist_ok=True);(TOOL/'lib').mkdir(exist_ok=True)
programs=['/usr/sbin/e2fsck','/usr/sbin/resize2fs','/usr/sbin/tune2fs','/usr/sbin/blkid','/usr/sbin/sfdisk','/usr/sbin/blockdev','/usr/bin/sha256sum','/usr/bin/lsblk','/usr/bin/dd','/usr/bin/head','/usr/bin/tee','/usr/bin/cmp','/usr/bin/du']
report=[];dependencies=set()
for path in programs:
    try:blob=fs.file(path)
    except FileNotFoundError:
        path=path.replace('/usr/sbin/','/sbin/').replace('/usr/bin/','/bin/');blob=fs.file(path)
    dest=TOOL/'bin'/Path(path).name;dest.write_bytes(blob)
    deps=elfdeps(blob);dependencies.update(deps)
    report.append({'source':path,'dest':str(dest.relative_to(STAGE)),'bytes':len(blob),'needed':deps})
loader=fs.file('/lib64/ld-linux-x86-64.so.2');(TOOL/'lib/ld-linux-x86-64.so.2').write_bytes(loader)
visited=set()
while dependencies-visited:
    name=sorted(dependencies-visited)[0];visited.add(name);blob=None
    for directory in ['/usr/lib/x86_64-linux-gnu','/lib/x86_64-linux-gnu','/usr/lib','/lib']:
        try:blob=fs.file(directory+'/'+name);path=directory+'/'+name;break
        except FileNotFoundError:continue
    assert blob is not None,name
    (TOOL/'lib'/name).write_bytes(blob);deps=elfdeps(blob);dependencies.update(deps)
    report.append({'source':path,'dest':'tools/lib/'+name,'bytes':len(blob),'needed':deps})
(OUT/'maintenance-tools.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
# Actual native boot scripts and binaries used by the second-stage chroot.
for name in ['/usr/share/initramfs-tools/scripts/local','/usr/share/initramfs-tools/init','/usr/sbin/grub-install','/usr/sbin/update-grub','/usr/sbin/grub-mkconfig']:
    try:
        blob=fs.file(name)
        if blob[:2]==b'#!':(OUT/('native'+name.replace('/','-'))).write_bytes(blob)
    except FileNotFoundError:pass
print(json.dumps({'initramfsFormats':formats,'initramfsMembers':len(members),'toolFiles':len(report),'toolBytes':sum(x['bytes'] for x in report)},indent=2),flush=True)
