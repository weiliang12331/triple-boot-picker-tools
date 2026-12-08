from pathlib import Path
import json,datetime,hashlib,sqlite3,shutil
O=Path(__file__).resolve().parent;D=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件\DSH离线依赖准备')
# Read v11 SQLite catalog without updates; older inventory logic expected v10 JSON indexes.
con=sqlite3.connect((D/'pnpm-store/v11/index.db').as_uri()+'?mode=ro',uri=True)
tables=con.execute("SELECT name,sql FROM sqlite_master WHERE type='table'").fetchall();con.close()
(D/'store-schema-evidence.json').write_text(json.dumps(tables,indent=2),encoding='utf8')
for path in [O/'offline-store-manifest.json',D/'offline-store-manifest.json']:
    m=json.loads(path.read_text('utf8'));m['store']['indexed_package_count']=None;m['store']['layout']='pnpm v11 SQLite index.db plus content-addressable files; not v10 JSON indexes';m['store']['successful_fetch_package_count']=599
    m['native_related']=['@deepseek-ai/node-addon-system-linux-x640.1.2','@img/sharp-linux-x64 0.35.5','@img/sharp-libvips-linux-x64 1.3.4','@koromix/koffi-linux-x64 3.1.1','@vscode/ripgrep-linux-x64 1.18.0','node-addon-require-builtin-linux-x64-gnu0.1.10','node-pty1.2.0-beta.15 prebuilds/linux-x64/pty.node present; loader falls back to prebuilds']
    path.write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf8')
report='''# Linux x64 DSH Web 离线依赖准备

2026-12-06，Windows侧准备。结论：已从发布包实际生产依赖生成锁文件，并缓存Linux x64/glibc目标依赖；这已超过仅保存CLI tgz的准备程度，但**尚未在Ubuntu启动验收，不能称全功能完全离线就绪**。

## 已有实物与核验

- 本目录`package.json`引用同目录DSH0.2.2-rc.5 tgz；`pnpm-lock.yaml`固定本次解析树；`pnpm-workspace.yaml`指定linux/x64/glibc；`.npmrc`禁用scripts。
- pnpm11.28.5的`install --lockfile-only --ignore-scripts`成功，解析668包；`fetch --ignore-scripts`成功，目标实际599包（598下载、1本地tgz）。独立store约606749756字节、34784文件，数字是18:39快照。pnpm v11使用SQLite `index.db`而非旧版本JSON索引；搬运须完整保留整个store。
- `pnpm fetch --offline --ignore-scripts`已exit0，见`offline-fetch-verification.json/.txt`；另以全新virtual-store-dir做离线重建的结果见`offline-fresh-store-verification.json/.txt`。这检验缓存可离线提供包，不检验Linux程序能运行。
- `pnpm-11.28.5.tgz`5736887字节，SHA256 `1ef4e447a68713656064f3f174c0f44719960a043a3fe2299169d08cf1dbf8ee`，下载后与npm发布元数据SHA512 integrity一致；`pnpm-bootstrap`为不执行脚本的安全解包，可供Linux Node直接运行bin/pnpm.cjs。
- 上一级Linux Node26.14.0 tar.xz34762392字节，SHA256 `9d71dc178e15eb59247e7acfc863b1ad501d0c8feffbec81ff775d43cfb0e8f1`与既存SHASUMS相同，归档bin/node为ELF64x86_64；未在Windows执行它。
- DSH tgz2201324字节，SHA256 `67da5a3c458f46cd278e0eec6ad0e3a44e99fd13087c6f11a1b362268900a52c`；要求Node>=24.9.0。版本Node26满足声明范围，不等于所有原生ABI已实测。
- 原生Linux包已出现：node-addon-system、sharp/libvips、koffi、ripgrep、node-addon-require-builtin GNU；node-pty包实际含prebuilds/linux-x64/pty.node，其源码loader会回退到prebuilds目录。本轮未加载这些二进制，未执行install/postinstall，仍须Ubuntu实测。

## 默认profile与联网边界

从npm固定0.2.2-rc.5发布包源码核读：官方web模板为`@deepseek-ai/dsh-base`+`@deepseek-ai/dsh-web-app`；两者已是CLI生产依赖，包含在本次锁和store。app-boot的initProfile只生成空dependencies及bundle选择，从安装包解析默认bundle；所读路径没有为默认profile另外联网安装一套依赖。因此不把默认profile误列为必需再下载的缺包。

Web配置里Desktop专属workspace-dependencies由条件禁用，Office技能使用用户Python；本缓存**没有**为Linux生成DSH_PRIMARY_RUNTIME、Python科学/Office包或浏览器模型文件。模型调用/登录凭据/API/网络搜索/远程MCP仍需相应网络或用户提供的本地服务；以后启用额外插件、语音模型、外部工具也可能再下载。

Ubuntu仍需现场确认：目标Node26和glibc加载、原生模块ABI、终端node-pty和系统shell、Web UI静态资源/启动、Python及可选工具、模型接通。未在Windows启动DSH，未改现用DSH服务或全局配置。

## Ubuntu本地安装步骤（供以后现场执行，本轮未执行）

把**本目录全部文件（尤其隐藏文件、完整pnpm-store）**与上一级Node tar复制到Linux本地ext4目录，保留相对关系。不要直接运行Windows生成的node_modules；以本机pnpm离线重建。可不复制node_modules和offline-probe，这两者只是Windows缓存验证副产物，真正必需的是store、锁、manifest、配置、tgz和pnpm-bootstrap。

在该目录的Linux终端运行（全部使用本地目录，不需sudo或全局安装）：

```bash
mkdir -p .node
# 如Node归档位置不同，先改此相对路径。
tar -xJf ../node-v26.14.0-linux-x64.tar.xz --strip-components=1 -C .node
export PATH="$PWD/.node/bin:$PATH"
node pnpm-bootstrap/bin/pnpm.cjs install --offline --frozen-lockfile --ignore-scripts --store-dir "$PWD/pnpm-store"
```

必须exit0，再由现场人员审阅原生依赖加载和启动；不会自动批准或执行被禁用的构建脚本。以后明确决定启动时，使用该安装的CLI入口：

```bash
node node_modules/@deepseek-ai/dsh/lib/bin.js --profile web --no-open --host 127.0.0.1
```

启动会在Linux用户目录初始化配置；启动/账户配置不在本轮Windows准备范围内。不要把这里的启动示例当已经运行成功。

## 来源与局限

包来自https://registry.npmjs.org/，固定DSH0.2.2-rc.5，pnpm11.28.5；锁内含包integrity，pnpm下载按清单校验。Node仅重新比对已有SHASUMS，不重新验证发布者GPG签名。离线fetch证明缓存层有效，不代替发布者独立认证或Ubuntu执行验收。源检查与准备脚本在workspace的software-dsh-only目录，未读取私人凭据。
'''
(D/'DSH离线准备说明.md').write_text(report,encoding='utf8');(O/'DSH离线准备报告.md').write_text(report,encoding='utf8')
# Copy standalone source evidence to portable folder; no tools execute it.
shutil.copyfile(O/'archive-inspection.json',D/'archive-inspection.json')
shutil.copyfile(O/'profile-evidence-fetch.json',D/'profile-evidence-fetch.json')
# Header+lock hashes useful for copying; store carries its own integrity catalog.
items=['package.json','pnpm-lock.yaml','pnpm-workspace.yaml','.npmrc','deepseek-ai-dsh-0.2.2-rc.5.tgz','pnpm-11.28.5.tgz','DSH离线准备说明.md']
(D/'SHA256SUMS-preparation.txt').write_text(''.join(hashlib.sha256((D/n).read_bytes()).hexdigest()+'  '+n+'\n' for n in items),encoding='utf8')
print(json.dumps({'portable':str(D),'report':str(O/'DSH离线准备报告.md'),'store_layout':'v11 SQLite index.db','offline_fetch_success':True,'linux_runtime_executed':False,'time':datetime.datetime.now().astimezone().isoformat()},ensure_ascii=True,indent=2))
