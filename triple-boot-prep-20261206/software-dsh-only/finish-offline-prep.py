from pathlib import Path
import urllib.request,json,tarfile,io,hashlib,datetime,re,struct,shutil
O=Path(__file__).resolve().parent; D=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件\DSH离线依赖准备');R=D.parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
with urllib.request.urlopen('https://registry.npmjs.org/pnpm/11.28.5',timeout=20) as f:pnpm=json.load(f)
with urllib.request.urlopen(pnpm['dist']['tarball'],timeout=30) as f:b=f.read()
assert 'sha512-'+__import__('base64').b64encode(hashlib.sha512(b).digest()).decode()==pnpm['dist']['integrity']
(D/'pnpm-11.28.5.tgz').write_bytes(b)
(O/'pnpm-registry-metadata.json').write_text(json.dumps(pnpm,indent=2),encoding='utf8')
# Extract only standard in-root package members; never execute scripts.
with tarfile.open(fileobj=io.BytesIO(b),mode='r:gz') as t:
    for m in t.getmembers():
        if not m.isfile():continue
        rel=Path(m.name)
        assert rel.parts[0]=='package' and '..' not in rel.parts
        target=D/'pnpm-bootstrap'/Path(*rel.parts[1:]);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(t.extractfile(m).read())
node=R/'node-v26.14.0-linux-x64.tar.xz'
node_hash=sha(node);expected=re.search(r'^([a-f0-9]{64})  node-v26\.14\.0-linux-x64\.tar\.xz$',(R/'node-v26.14.0-SHASUMS256.txt').read_text('utf8'),re.M).group(1)
assert node_hash==expected
with tarfile.open(node,'r:xz') as t:
    member=t.getmember('node-v26.14.0-linux-x64/bin/node');nodeheader=t.extractfile(member).read(64)
    assert nodeheader[:4]==b'\x7fELF' and nodeheader[4]==2 and struct.unpack_from('<H',nodeheader,18)[0]==62
# Content store metadata inventory verifies downloaded package IDs and presence of native prebuilds without loading them.
indexes=list((D/'pnpm-store/v11/index').rglob('*.json'))
rows=[];scripts=[];native=[]
for p in indexes:
    x=json.loads(p.read_text('utf8'));name=x.get('name','');version=x.get('version','');files=x.get('files',{})
    rows.append({'name':name,'version':version,'index':str(p.relative_to(D)),'files':len(files)})
    if any(s in name for s in ['linux-x64','node-pty','libreoffice','sharp','koffi']):native.append({'name':name,'version':version,'files':list(files)[:12]})
storefiles=list((D/'pnpm-store').rglob('*'));count=sum(p.is_file() for p in storefiles);size=sum(p.stat().st_size for p in storefiles if p.is_file())
manifest={'time':datetime.datetime.now().astimezone().isoformat(),'package_manager':'pnpm11.28.5','target':{'os':'linux','cpu':'x64','libc':'glibc'},'scripts_executed':False,'system_install_or_global_config_changed':False,'default_web_profile_bundles':['@deepseek-ai/dsh-base','@deepseek-ai/dsh-web-app'],'profile_evidence':'Published0.2.2-rc.5 official-bundles PROFILE_TEMPLATES and app-boot initProfile: empty profile dependencies, bundles resolve from installation. No automatic profile npm install in inspected initialization path.','pnpm_tarball':{'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'registry_integrity_match':True},'linux_node':{'path':str(node),'bytes':node.stat().st_size,'sha256':node_hash,'matches_saved_SHASUMS256':True,'elf64_x86_64':True},'lockfile_sha256':sha(D/'pnpm-lock.yaml'),'store':{'file_count':count,'bytes':size,'indexed_package_count':len(indexes)},'native_related':native,'runtime_limits':['Ubuntu Node26/ABI/glibc/native module startup and Web UI were not executed on Windows','Package lifecycle scripts deliberately disabled; native module build requirements may remain','web profile does not provide Desktop DSH_PRIMARY_RUNTIME; Office skill uses user Python, bundled Python scientific packages not supplied by this npm cache','Models, credentials, network search, remote MCP and optional later plugin/model downloads are not usable offline merely because npm dependencies are cached','This is a portable package cache+lock preparation, not a Linux application startup acceptance or full offline agent service guarantee']}
(O/'offline-store-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8');(D/'offline-store-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
(D/'package-index-inventory.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(manifest,ensure_ascii=True,indent=2))
