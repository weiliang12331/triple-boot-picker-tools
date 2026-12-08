"""Third read-only source comparison: binary structure versus pinned upstream and archive consistency.
Does not execute binaries. All outputs are workspace-local.
"""
from pathlib import Path
import hashlib,json,re,struct,tarfile,zipfile
O=Path(__file__).resolve().parent;H=Path('H:/')
sha=lambda b:hashlib.sha256(b).hexdigest()
def pe_fields(b):
    p=struct.unpack_from('<I',b,0x3c)[0];n=struct.unpack_from('<H',b,p+6)[0];s=struct.unpack_from('<H',b,p+20)[0]
    fields={'timestamp':struct.unpack_from('<I',b,p+8)[0],'pe_checksum':struct.unpack_from('<I',b,p+24+64)[0],'sections':[]}
    for i in range(n):
        at=p+24+s+i*40;name=b[at:at+8].rstrip(b'\0').decode('ascii',errors='replace');size,ptr=struct.unpack_from('<II',b,at+16)
        fields['sections'].append({'name':name,'raw_offset':ptr,'raw_size':size,'sha256':sha(b[ptr:ptr+size])})
    return fields
with zipfile.ZipFile(O/'OpenCore-1.0.9-DEBUG.zip') as z:
    upstream=z.read('X64/EFI/OC/OpenCore.efi');current=(H/'EFI/OC/OpenCore.efi').read_bytes()
    diffs=[i for i,(a,b) in enumerate(zip(upstream,current)) if a!=b];spans=[]
    for i in diffs:
        if spans and i==spans[-1][1]:spans[-1][1]=i+1
        else:spans.append([i,i+1])
    core={'current_sha256':sha(current),'upstream_sha256':sha(upstream),'current_size':len(current),'upstream_size':len(upstream),'differing_bytes_in_overlap':len(diffs),'first_difference_spans':spans[:40],'current_pe':pe_fields(current),'upstream_pe':pe_fields(upstream),'version_strings_current':[s.decode('ascii') for s in re.findall(rb'[\x20-\x7e]{6,}',current) if b'DBG-' in s or b'REL-' in s][:6],'version_strings_upstream':[s.decode('ascii') for s in re.findall(rb'[\x20-\x7e]{6,}',upstream) if b'DBG-' in s or b'REL-' in s][:6]}
# Cross-compare each regular tar member with the extracted pkgroot. Self-consistency is not publisher authentication.
with tarfile.open(H/'NullMoth/nullmoth-nvidia-2.6.5.tar.gz','r:gz') as t:
    mismatches=[];regular=0;links=[]
    for m in t.getmembers():
        parts=Path(m.name).parts
        if '..' in parts or Path(m.name).is_absolute():raise ValueError('unsafe archive member')
        if m.isfile():
            regular+=1;local=H/'NullMoth'/m.name
            if not local.is_file():mismatches.append({'member':m.name,'local_missing':True});continue
            digest=sha(t.extractfile(m).read())
            if sha(local.read_bytes())!=digest:mismatches.append({'member':m.name,'hash_mismatch':True})
        elif m.issym() or m.islnk():links.append({'name':m.name,'target':m.linkname})
    archive={'regular_members':regular,'archive_extracted_mismatches':mismatches,'link_members':links}
result={'OpenCore_vs_pinned_Dortania_78d5ff8':core,'NullMoth_archive_vs_extracted':archive,'source_limit':'Exact NullMoth v2.6.5 README and 1401 policy fetched from publisher tags; current old release assets list contains source archives only, so no independent publisher checksum for the stored 2.6.5 binary archive was available. No substitution/update performed.'}
(O/'provenance-data.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(result,ensure_ascii=True,indent=2))
