from pathlib import Path
from urllib.parse import urlencode,urlparse
from datetime import datetime
import uuid,subprocess,json,hashlib,re
P=Path(__file__).parent
BASE='https://www.microsoft.com/software-download-connector/api/'
sid=str(uuid.uuid4())
def api(action,extra,name):
 q={'profile':'606624d44113','ProductEditionId':'3813','Locale':'zh-cn','sessionID':sid,**extra}
 url=BASE+action+'?'+urlencode(q);out=P/name
 ec=subprocess.run(['curl.exe','-fLsS','--connect-timeout','20','--max-time','90','-o',str(out),url]).returncode
 if ec:raise RuntimeError('Microsoft request failed '+str(ec))
 return json.loads(out.read_text('utf-8-sig'))
skus=api('getskuinformationbyproductedition',{},'windows-skus.json')
if not skus.get('Skus'):raise RuntimeError('Microsoft has not returned SKU choices; see saved response')
sku=next(x for x in skus['Skus'] if x.get('Language','').lower() in ['chinese (simplified)','chinese simplified'] or '简体' in x.get('LocalizedLanguage',''))
links=api('GetProductDownloadLinksBySku',{'SKU':sku['Id']},'windows-links.json')
options=links.get('ProductDownloadOptions',[])
if not options:raise RuntimeError('Microsoft did not return download links; see saved response')
item=next((x for x in options if 'x64' in str(x).lower() or str(x.get('DownloadType'))=='1'),options[0])
url=item['Uri'];host=urlparse(url).hostname
if not any(host==x or host.endswith('.'+x) for x in ['microsoft.com','windowsupdate.com','windows.com']):raise RuntimeError('Unexpected download host '+str(host))
name=Path(urlparse(url).path).name
if not name.lower().endswith('.iso'):raise RuntimeError('Unexpected filename')
dest=Path(r'E:\三系统安装介质-20261206\Windows')/name;dest.parent.mkdir(parents=True,exist_ok=True)
if dest.exists():raise RuntimeError('Refusing overwrite')
print('Downloading official Windows ISO: '+name,flush=True)
ec=subprocess.run(['curl.exe','-fLsS','--retry','2','--connect-timeout','20','--max-time','3600','-o',str(dest),url]).returncode
if ec:raise RuntimeError('ISO download failed '+str(ec))
with dest.open('rb')as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
# Microsoft JSON may include Sha256 or Hash; preserve metadata and verify when supplied.
values=[v.lower() for k,v in item.items() if isinstance(v,str) and re.fullmatch('[0-9a-fA-F]{64}',v)]
report={'completedAt':datetime.now().astimezone().isoformat(),'path':str(dest),'bytes':dest.stat().st_size,'sha256':sha,'microsoftSHA256Values':values,'officialHashMatch':sha in values if values else None,'source':'https://www.microsoft.com/zh-cn/software-download/windows11','downloadHost':host,'product':item.get('ProductDisplayName'),'language':sku,'note':'Official release recovery/install ISO. Current Insider 26340 system is newer/different; no in-place repair compatibility is asserted. No USB written, mounted or booted by this download.'}
(P/'windows-download-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
(dest.parent/'windows-download-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
if values and sha not in values:raise SystemExit(1)
