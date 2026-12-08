from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import hashlib, json, subprocess, os

work = Path(__file__).parent
root = Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06')
software = root / '03-Ubuntu软件'
software.mkdir(parents=True, exist_ok=True)
node_index = json.loads((work / 'node-index.json').read_text('utf-8-sig'))
node_release = next(x for x in node_index if x.get('lts') and 'linux-x64' in x.get('files', []))
version = node_release['version']
node_name = f'node-{version}-linux-x64.tar.xz'
requests = [
    {'name':'chatgpt_amd64.deb', 'url':'https://persistent.oaistatic.com/codex-app-prod/linux/deb/latest/chatgpt_amd64.deb', 'kind':'OpenAI official Linux GUI preview; contains Codex; Ubuntu 24.04/26.04 x64'},
    {'name':'magpie-linux-amd64', 'url':'https://github.com/yetone/magpie-releases/releases/download/v0.1.5824/magpie-linux-amd64', 'kind':'Magpie official native GUI x86-64; GTK3 and WebKitGTK4.1 required'},
    {'name':node_name, 'url':f'https://nodejs.org/dist/{version}/{node_name}', 'kind':f'Node.js {version} LTS Linux x64 runtime for official DSH web install'},
    {'name':f'node-{version}-SHASUMS256.txt', 'url':f'https://nodejs.org/dist/{version}/SHASUMS256.txt', 'kind':'Official Node.js SHA256 manifest'},
]

def fetch(item):
    dst = software / item['name']
    if dst.exists():
        raise RuntimeError(f'Refusing to overwrite existing software: {dst.name}')
    part = dst.with_name(dst.name + '.part')
    status = subprocess.run(['curl.exe','-fL','--retry','2','--connect-timeout','20','--max-time','600','-sS','-o',str(part),item['url']], check=False, stdin=subprocess.DEVNULL)
    if status.returncode != 0:
        return {**item,'ok':False,'curl_exit':status.returncode}
    digest = hashlib.file_digest(part.open('rb'),'sha256').hexdigest()
    size = part.stat().st_size
    if size < 100:
        return {**item,'ok':False,'error':'unexpected short file','bytes':size}
    if item['name'].endswith('.deb') and part.open('rb').read(8) != b'!<arch>\n':
        return {**item,'ok':False,'error':'not a Debian ar archive'}
    if item['name']=='magpie-linux-amd64':
        with part.open('rb') as stream: header=stream.read(20)
        if header[:4] != b'\x7fELF' or int.from_bytes(header[18:20],'little') != 62:
            return {**item,'ok':False,'error':'not an ELF x86-64 executable'}
    # Both paths are fixed children of this preparation folder and were checked above.
    part.replace(dst)
    return {**item,'ok':True,'bytes':size,'sha256':digest,'path':str(dst),'source_check':'official HTTPS origin; local SHA256 recorded'}

results=[]
with ThreadPoolExecutor(max_workers=3) as pool:
    for fut in as_completed([pool.submit(fetch,item) for item in requests]):
        item=fut.result();results.append(item)
        print(json.dumps(item,ensure_ascii=False),flush=True)
node_hashes = software / f'node-{version}-SHASUMS256.txt'
if node_hashes.exists():
    wanted = next(line.split()[0] for line in node_hashes.read_text('utf-8').splitlines() if line.split()[-1] == node_name)
    node = next((x for x in results if x['name']==node_name), None)
    if node:
        node['official_sha256']=wanted
        node['official_hash_match']=(node.get('sha256')==wanted)
        node['ok']=node.get('ok') and node['official_hash_match']
        print('NODE_OFFICIAL_SHA256_MATCH',node['official_hash_match'],flush=True)
report={'completedAt':datetime.now().astimezone().isoformat(),'purpose':'Prepared files only; no software installed and no system/boot settings changed','node_version':version,'files':results}
(root/'02-检查记录'/'04-Ubuntu软件下载校验.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
if not all(x.get('ok') for x in results):
    raise SystemExit('One or more software files failed validation')
