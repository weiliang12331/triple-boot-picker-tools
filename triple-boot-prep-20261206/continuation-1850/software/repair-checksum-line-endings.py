from pathlib import Path
from datetime import datetime
import json,hashlib,tarfile,subprocess
O=Path(__file__).resolve().parent;D=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件');archive=D/'Ubuntu三件套离线安装包-20261206.tar'
sha=lambda p:hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
for root in [O,D]:
 p=root/'三件套清单.sha256';text=p.read_text('utf8');p.write_text(text,encoding='utf8',newline='\n');assert b'\r'not in p.read_bytes()
# Rebuild only the exact archive created in this session, preserving every payload.
with tarfile.open(archive,'w',format=tarfile.PAX_FORMAT) as tar:
 for name in ['一键安装三件套.sh','检查三件套.sh','启动三件套.sh','三件套-先读我.md','三件套清单.sha256','三件套离线安装包']:
  tar.add(D/name,arcname='Ubuntu三件套离线安装包-20261206/'+name)
archivehash=sha(archive)
p=D/(archive.name+'.sha256');p.read_text('utf8');p.write_text(archivehash+'  '+archive.name+'\n',encoding='utf8',newline='\n')
p=D/'software.sha256';old=p.read_text('utf8');lines=[]
for line in old.splitlines():
 digest,name=line.split('  ',1)
 if name in ['三件套清单.sha256',archive.name,archive.name+'.sha256']:digest=sha(D/name)
 lines.append(digest+'  '+name)
p.write_text('\n'.join(lines)+'\n',encoding='utf8',newline='\n')
r=json.loads((O/'delivery-result.json').read_text('utf8'));r.update(completed_at=datetime.now().astimezone().isoformat(),archive_sha256=archivehash,checksum_files_use_LF=True);(O/'delivery-result.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'archive_sha256':archivehash,'archive_bytes':archive.stat().st_size,'checksum_files_LF':True},indent=2),flush=True)
