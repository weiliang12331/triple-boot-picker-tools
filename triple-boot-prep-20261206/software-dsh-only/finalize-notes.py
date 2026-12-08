from pathlib import Path
import json,hashlib
O=Path(__file__).resolve().parent;D=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件\DSH离线依赖准备')
for name in ['offline-fetch-verification.txt','offline-fresh-store-verification.txt']:
    p=D/name;b=p.read_bytes();text=b.decode('utf-16') if b.startswith((b'\xff\xfe',b'\xfe\xff')) else b.decode('utf-8-sig')
    (D/name.replace('.txt','-utf8.txt')).write_text(text,encoding='utf8')
fresh=json.loads((D/'offline-fresh-store-verification.json').read_text('utf-8-sig'))
assert fresh['ExitCode']==1
for p in [D/'DSH离线准备说明.md',O/'DSH离线准备报告.md']:
    s=p.read_text('utf8');s=s.replace('另以全新virtual-store-dir做离线重建的结果见`offline-fresh-store-verification.json/.txt`。这检验缓存可离线提供包，不检验Linux程序能运行。','额外换全新virtual-store-dir重建尝试exit1，见`offline-fresh-store-verification.json`和UTF8日志`offline-fresh-store-verification-utf8.txt`；该额外试验未通过，不据此宣称搬迁后已重建成功。已通过的检查仍是首次599包下载和原项目离线fetch。必须在Ubuntu按下面命令实际重建验收。')
    p.write_text(s,encoding='utf8')
items=['package.json','pnpm-lock.yaml','pnpm-workspace.yaml','.npmrc','deepseek-ai-dsh-0.2.2-rc.5.tgz','pnpm-11.28.5.tgz','DSH离线准备说明.md']
(D/'SHA256SUMS-preparation.txt').write_text(''.join(hashlib.sha256((D/n).read_bytes()).hexdigest()+'  '+n+'\n' for n in items),encoding='utf8')
print((D/'offline-fresh-store-verification-utf8.txt').read_text('utf8'))
print('README='+str(D/'DSH离线准备说明.md'))
