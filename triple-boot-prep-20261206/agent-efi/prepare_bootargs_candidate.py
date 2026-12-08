"""Prepare a narrowly scoped offline config candidate. Never writes the ESP.
Decodes the malformed leading Base64 token; keeps the literal tail's original order.
Only decoded parameters missing from the tail are prepended. Fails on unexpected input.
"""
from pathlib import Path
import base64, copy, hashlib, html, json, plistlib, re
OUT=Path(__file__).resolve().parent
SOURCE=Path('H:/EFI/OC/config.plist')
TARGET=OUT/'config-bootargs-candidate.plist'
EXPECTED_SHA='17de5a5f57d0b1c66511a9f8d88433c855637e1105975affd16f6aed7b3682b3'
GUID='7C436110-AB2A-4BBB-A880-FE41995C9F82'
original=SOURCE.read_bytes()
assert hashlib.sha256(original).hexdigest()==EXPECTED_SHA,'Source config changed; stop for review'
c=plistlib.loads(original);old=c['NVRAM']['Add'][GUID]['boot-args']
encoded,sep,tail=old.partition(' ');assert sep and tail
# Validation is strict, and we never execute the decoded value.
decoded=base64.b64decode(encoded,validate=True).decode('ascii')
assert re.fullmatch(r'[A-Za-z0-9_ =,./:\-]+',decoded), 'Unexpected decoded characters'
expected=['-v','debug=0x100','keepsyms=1','-vi2c-force-polling','ctrsmt=full','nvfb=1','nvaccel=1','nvfbheads=4','-nvkmsnosmooth','amfi_get_out_of_my_way=0x1','amfi=0x80','ipc_control_port_options=0','gfxrst=4','itlwm_he=1']
assert decoded.split()==expected,'Decoded parameters changed; stop for review'
key=lambda x:x.split('=',1)[0]
tail_tokens=tail.split();tail_keys={key(t):t for t in tail_tokens}
assert len(tail_keys)==len(tail_tokens),'Literal tail has duplicate parameter keys'
for token in decoded.split():
    assert key(token) not in tail_keys or tail_keys[key(token)]==token,'Conflicting decoded and literal parameter values'
added=[t for t in decoded.split() if key(t) not in tail_keys]
new=' '.join(added+tail_tokens)
assert len(new.encode('utf8'))<1024
text=original.decode('utf8');xml_old='<string>'+html.escape(old,quote=False)+'</string>';xml_new='<string>'+html.escape(new,quote=False)+'</string>'
assert text.count(xml_old)==1
candidate=text.replace(xml_old,xml_new,1).encode('utf8')
actual=plistlib.loads(candidate);expected_tree=copy.deepcopy(c);expected_tree['NVRAM']['Add'][GUID]['boot-args']=new
assert actual==expected_tree,'Other plist data changed'
# Confirm only this leaf differs across the parsed tree.
def differences(a,b,p=''):
    if type(a)!=type(b):return [p]
    if isinstance(a,dict):
        assert a.keys()==b.keys();return [q for k in a for q in differences(a[k],b[k],p+'/'+k)]
    if isinstance(a,list):
        assert len(a)==len(b);return [q for i,(x,y) in enumerate(zip(a,b)) for q in differences(x,y,p+'/'+str(i))]
    return [] if a==b else [p]
diff=differences(c,actual)
assert diff==['/NVRAM/Add/'+GUID+'/boot-args']
# A rerun reads the existing candidate before replacing it, and only accepts this exact deterministic result.
if TARGET.exists(): assert TARGET.read_bytes()==candidate,'Existing candidate differs; retain it for review'
else: TARGET.write_bytes(candidate)
report={'source':str(SOURCE),'target':str(TARGET),'original_sha256':EXPECTED_SHA,'candidate_sha256':hashlib.sha256(candidate).hexdigest(),'original_size':len(original),'candidate_size':len(candidate),'changed_leaf_paths':diff,'removed':'one malformed Base64 token (not reproduced)','added_literal_parameters':added,'preserved_tail_parameters_in_original_order':tail_tokens,'new_boot_args':new,'xml_bytes_changed_only_at_boot_args_string':True,'written_to_esp':False,'note':'ctrsmt=full and all decoded settings are recovered from this exact existing configuration; hardware behavior still requires a permitted later boot.'}
(OUT/'bootargs-candidate-diff.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(report,ensure_ascii=True,indent=2))
