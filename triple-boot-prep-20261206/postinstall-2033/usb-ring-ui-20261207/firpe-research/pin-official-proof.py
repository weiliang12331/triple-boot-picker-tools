from pathlib import Path
import hashlib,json,re,urllib.request
ROOT=Path(__file__).resolve().parent/'official-followup'
PATH='docs/zh/guide/quickstart/assets/10.png'
URL='https://github.com/FirPE-Team/FirPE-Docs/blob/main/'+PATH
with urllib.request.urlopen(urllib.request.Request(URL,headers={'User-Agent':'FirPE-static-source-review/1.0'}),timeout=30) as r:
 html=r.read(2_000_001)
if len(html)>2_000_000: raise RuntimeError('Bounded proof-page limit')
(ROOT/'official-screenshot-source.html').write_bytes(html)
text=html.decode('utf-8')
commits=re.findall(r'"currentOid":"([a-f0-9]{40})"',text)
if not commits: raise RuntimeError('Cannot independently pin proof asset')
commit=commits[0]
pinned=f'https://raw.githubusercontent.com/FirPE-Team/FirPE-Docs/{commit}/{PATH}'
with urllib.request.urlopen(urllib.request.Request(pinned,headers={'User-Agent':'FirPE-static-source-review/1.0'}),timeout=30) as r:
 data=r.read(2_000_001)
if len(data)>2_000_000: raise RuntimeError('Bounded proof-asset limit')
sha=hashlib.sha256(data).hexdigest()
if sha!='54e24365c8b55ba2616b44f7c8e54d6f99b8c0a894d94db5283c17ec782a0f57': raise RuntimeError('Official screenshot content drift')
(ROOT/'official-screenshot-pinned.png').write_bytes(data)
proof={'repository':'FirPE-Team/FirPE-Docs','commit':commit,'sourcePage':URL,'pinnedAssetURL':pinned,'assetBytes':len(data),'assetSHA256':sha,'transcriptionVerifiedByImageInspection':True,'filename':'FirPE-V2.0.2.exe','officialPublishedChecksums':{'MD5':'1B887083EFC8BBFB916487C7E5185CE2','SHA1':'859D9AA51766E9B399B1244B44D3C6B3573F9AFB','CRC32':'50275EB3'},'officialPublishedSHA256Available':False,'scope':'Older 2.0.2 only; do not apply these checksums to other versions'}
(ROOT/'official-package-checksum-proof.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof,indent=2))
