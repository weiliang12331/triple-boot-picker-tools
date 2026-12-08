from pathlib import Path
import urllib.request,json,hashlib,tarfile,zipfile,plistlib,re
OUT=Path(__file__).resolve().parent;WS=OUT.parents[2]
items=[('forbidden-tag-README.md','https://raw.githubusercontent.com/retropineaple/ForbiddenItlwm/v0.7.0-beta.2/README.md'),('forbidden-tag-SHA256SUMS.txt','https://github.com/retropineaple/ForbiddenItlwm/releases/download/v0.7.0-beta.2/SHA256SUMS.txt'),('arrowlake-i2c-README.md','https://raw.githubusercontent.com/watchthelight-labs/WTLI2CArrowLake/1.2.0/README.md')]
results=[]
for name,url in items:
    try:
        req=urllib.request.Request(url,headers={'User-Agent':'EFI-readonly-audit/1.0'})
        with urllib.request.urlopen(req,timeout=12) as response:b=response.read();actual=response.geturl().split('?',1)[0]
        (OUT/name).write_bytes(b);results.append({'url':url,'final_url':actual,'file':name,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'ok':True})
    except Exception as e:results.append({'url':url,'ok':False,'error':str(e)})
archives=[]
for name in ['ForbiddenItlwm-0.7.0-beta.2-Tahoe.zip','BTLEAdvFixup-0.9.11-Tahoe.zip']:
    p=Path('D:/刷机/黑苹果/ForbiddenItlwm')/name
    r={'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size}
    sm=OUT/'forbidden-tag-SHA256SUMS.txt'
    if sm.is_file():
        exp=re.search(r'([0-9a-fA-F]{64})\s+[*]?'+re.escape(name),sm.read_text(encoding='utf-8'))
        r['publisher_sha256']=exp[1].lower() if exp else None;r['publisher_sha256_matches']=bool(exp and exp[1].lower()==r['sha256'])
    with zipfile.ZipFile(p) as z:
        comparisons=[]
        for entry in z.namelist():
            if '.kext/' not in entry or entry.endswith('/'):continue
            start=entry.split('/',1)[0] if '.kext' in entry.split('/',1)[0] else None
            if start:
                local=WS/'EFI-MECHREVO-255HX-RTX5060-Tahoe26/EFI/OC/Kexts'/entry
                comparisons.append({'archive_member':entry,'exists_in_old_tahoe':local.is_file(),'bytes_equal':local.is_file() and local.read_bytes()==z.read(entry)})
        r['kext_member_comparisons']=comparisons
    archives.append(r)
p=Path('D:/刷机/黑苹果/1401-3.2.0/1401/NullMoth/nullmoth-nvidia-3.2.tar.gz')
nmx={'archive':str(p),'archive_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'selected_members':[]}
with tarfile.open(p,'r:gz') as t:
    for m in t.getmembers():
        if not m.isfile():continue
        if ('NMXAudio' in m.name and m.name.endswith('Info.plist')) or m.name in ['pkgroot/README.md','pkgroot/BASELINE-IDENTITY.json']:
            b=t.extractfile(m).read();r={'name':m.name,'bytes':m.size,'sha256':hashlib.sha256(b).hexdigest()}
            if m.name.endswith('Info.plist'):r['plist']=plistlib.loads(b)
            elif m.size<100000:r['text']=b.decode('utf-8','replace')
            nmx['selected_members'].append(r)
    nmx['audio_related_member_names']=[m.name for m in t.getmembers() if 'audio' in m.name.lower()]
(OUT/'extra-source-verification.json').write_text(json.dumps({'sources':results,'wireless_archives':archives,'nullmoth32_audio':nmx},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'sources':results,'wireless_hashes':[{'name':Path(a['path']).name,'hash_matches':a.get('publisher_sha256_matches'),'mismatched_members':sum(not x['bytes_equal'] for x in a['kext_member_comparisons'])} for a in archives],'nmx_members':nmx['audio_related_member_names']},ensure_ascii=False,indent=2))
