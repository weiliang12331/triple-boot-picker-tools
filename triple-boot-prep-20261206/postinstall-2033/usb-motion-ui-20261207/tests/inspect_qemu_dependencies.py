from pathlib import Path
import json,struct
BASE=Path(__file__).resolve().parents[1]/'tools/qemu-portable'
def imports(path):
 b=path.read_bytes();pe=struct.unpack_from('<I',b,0x3c)[0];n=struct.unpack_from('<H',b,pe+6)[0];optsz=struct.unpack_from('<H',b,pe+20)[0];o=pe+24;magic=struct.unpack_from('<H',b,o)[0];rva,size=struct.unpack_from('<II',b,o+(112 if magic==0x20b else 96)+8);sections=[]
 for i in range(n):
  p=o+optsz+i*40;vs,va,rs,rp=struct.unpack_from('<IIII',b,p+8);sections.append((va,max(vs,rs),rp))
 def offset(v):
  for va,sz,rp in sections:
   if va<=v<va+sz:return rp+v-va
  raise ValueError('RVA outside sections')
 if not rva:return []
 result=[];p=offset(rva)
 while any(b[p:p+20]):
  name=offset(struct.unpack_from('<I',b,p+12)[0]);result.append(b[name:b.index(0,name)].decode('ascii'));p+=20
 return result
seen=set();missing={};pending=[BASE/'qemu-system-x86_64.exe']
while pending:
 p=pending.pop()
 if p.name.casefold() in seen:continue
 seen.add(p.name.casefold())
 for name in imports(p):
  own=BASE/name
  if own.is_file():pending.append(own)
  elif not (Path('C:/Windows/System32')/name).is_file() and not name.startswith(('api-ms-','ext-ms-')):missing.setdefault(name,[]).append(p.name)
print(json.dumps({'checkedLocalPEFiles':len(seen),'missingDLLs':missing},indent=2))
