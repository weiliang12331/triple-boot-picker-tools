from pathlib import Path
from datetime import datetime
import ast,json,subprocess,hashlib,shutil,tarfile,sys,importlib.util
O=Path(__file__).resolve().parent;B=O/'bundle';D=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件')
PY=r'C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
NODE=r'C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe'
BASH=r'D:\Hermes\runtime\git-2.56.1+1-win32-x64\usr\bin\bash.exe'
sha=lambda p:hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
final=json.loads((O/'verification-final-fullmeta/final-offline-reconstruction.json').read_text('utf8'))
assert final['exit_code']==0 and final['supply_chain_passed'] and final['all_599_reused_zero_downloads']
prov=B/'provenance'
for name in ['final-offline-reconstruction.json','final-offline-reconstruction.log']:shutil.copyfile(O/'verification-final-fullmeta'/name,prov/name)
# Verify direct dependencies against exact standard ISO manifest, no version guesses.
manifest={n.split(':')[0]:v for n,v in (x.split('\t',1) for x in (O/'evidence/minimal.standard.manifest.full').read_text().splitlines() if '\t' in x)}
system=json.loads((B/'system-dependencies.json').read_text('utf8'))
direct={n:manifest.get(n) for n in system['node_packages']+system['magpie_packages']}
assert all(direct.values()),direct
(prov/'standard-iso-direct-dependencies.json').write_text(json.dumps({'time':datetime.now().astimezone().isoformat(),'evidence':'minimal.standard.manifest.full','all_direct_dependencies_in_standard_image':True,'packages':direct,'apt_solver_executed':False,'no_Ubuntu_runtime_executed':True},ensure_ascii=False,indent=2),encoding='utf8')
checks=[]
for p in [B/'installer.py']:
 ast.parse(p.read_text('utf8'),filename=str(p));checks.append({'check':'Python AST syntax','file':p.name,'ok':True})
for p in [B/'diagnose-native.mjs']:
 proc=subprocess.run([NODE,'--check',str(p)],capture_output=True,text=True)
 checks.append({'check':'Node --check','file':p.name,'exit_code':proc.returncode,'output':proc.stdout+proc.stderr});assert proc.returncode==0
for name in ['一键安装三件套.sh','检查三件套.sh','启动三件套.sh']:
 p=O/name;posix='/'+p.as_posix()[0].lower()+p.as_posix()[2:]
 proc=subprocess.run([BASH,'-n',posix],capture_output=True,text=True)
 checks.append({'check':'GitBash bash -n','file':name,'exit_code':proc.returncode,'output':proc.stdout+proc.stderr});assert proc.returncode==0
# Read exact published CLI/API sources already inspected; save concise line evidence.
cli=O/'verification-final-fullmeta/fresh-project/node_modules/@deepseek-ai/dsh/lib/bin-CwxESKe-.js'
text=cli.read_text('utf8');assert 'same as: dsh --profile web' in text
require=(O/'evidence/dsh-public-source/node-addon-require-builtin/lib/index.js').read_text('utf8')
systemapi=(O/'evidence/dsh-public-source/@deepseek-ai/node-addon-system/lib/index.js').read_text('utf8')
assert 'function getBindingInfo()' in require and 'export function launcherPath(' in systemapi and 'export function probe(' in systemapi
(prov/'published-api-evidence.txt').write_text('DSH CLI --profile web is equivalent to dsh web; no extra web command needed.\n'+ '\n'.join(f'{i+1}: {line}' for i,line in enumerate(text.splitlines()) if any(s in line for s in ['same as: dsh --profile web','--profile <name>','["--profile", ...argv]']))+'\n\nnode-addon-system exports launcherPath()/probe(), actual public lib read.\nnode-addon-require-builtin exports getBindingInfo(), actual public lib read.\n',encoding='utf8')
shutil.copyfile(O/'三件套-先读我.md',B/'README.zh-CN.md')
validation='''# 验证结论（Windows准备侧）

- Bash三入口 `bash -n`、Python AST、Node `--check` 已通过。
- 最终隔离离线重建exit0：667条供应链检查通过，599 reused，0 downloaded，599 added；锁未变、scripts未执行；无预先lockfile-verified跳检缓存。全量656份官方packument已随包，不只store。
- Codex、Node、Magpie是真Linux ELF64 x86_64，动态库和包内容已实读。Codex主程序静态musl；Node需要libatomic等，Magpie需要GTK3/WebKit4.1/libsoup3。标准ISO直接依赖名单全部存在。
- Codex、DSH、pnpm的npm integrity通过；Magpie厂商SHA256通过；Node官方保存SHASUMS通过；OpenAI桌面包只有官方HTTPS与本地摘要，没有宣称独立签名验证。
- **当前Windows无已安装WSL/Linux执行环境：没有Ubuntu实装、没有Linux原生模块加载、没有真实GUI/Web启动或模型登录。** 随包现场diagnose会实际执行，而非mock空壳。
- 安装器默认纯用户级离线；`--online-fallback`才sudo联网APT。缺系统库时不会声称断网可补，依赖最终交由现场dpkg/ldd/APT。
- 未读取/复制Windows认证密钥或用户配置；未写H/G、分区、BCD或重启。

完整证据见provenance/final-offline-reconstruction.json及.log、binary-inspection.json、standard-iso-direct-dependencies.json、software-dependency-provides.json。
'''
(B/'VALIDATION.md').write_text(validation,encoding='utf8')
# Empty-credential/root guard is evaluated before any installation; no Linux binary is run on Windows.
rows=[]
for p in sorted(B.rglob('*')):
 if p.is_file() and p.name not in ['manifest.json','SHA256SUMS']:
  assert '__pycache__' not in p.parts
  rows.append({'path':p.relative_to(B).as_posix(),'bytes':p.stat().st_size,'sha256':sha(p)})
meta={'format':1,'prepared_at':datetime.now().astimezone().isoformat(),'target':'Ubuntu26.04-amd64','default_apps':['Magpie0.1.5824','OfficialCodexCLI0.174.0','DSHWeb0.2.2-rc.5'],'optional':'OpenAI desktop package26.1201.41126 outerChatGPT innerCodex','offline_dependency_reconstruction_passed':True,'Ubuntu_runtime_acceptance':False,'files':rows}
(B/'manifest.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
(B/'SHA256SUMS').write_text(''.join(f"{r['sha256']}  {r['path']}\n" for r in rows)+sha(B/'manifest.json')+'  manifest.json\n',encoding='utf8',newline='\n')
proc=subprocess.run([PY,str(B/'installer.py'),'--verify-only'],capture_output=True,text=True,encoding='utf8',errors='replace')
checks.append({'check':'full shipped manifest verification via installer --verify-only','exit_code':proc.returncode,'output':proc.stdout+proc.stderr});assert proc.returncode==0
(O/'static-validation.json').write_text(json.dumps({'time':datetime.now().astimezone().isoformat(),'checks':checks,'Linux_runtime_executed':False},ensure_ascii=False,indent=2),encoding='utf8')
# Copy bounded final deliverables only, no Windows node_modules/private-home/cache trials.
target=D/'三件套离线安装包';assert not target.exists(),'Final target exists; inspect before overwriting'
shutil.copytree(B,target)
for name in ['一键安装三件套.sh','检查三件套.sh','启动三件套.sh','三件套-先读我.md']:
 assert not (D/name).exists();shutil.copyfile(O/name,D/name)
outer=''.join(sha(D/name)+'  '+name+'\n' for name in ['一键安装三件套.sh','检查三件套.sh','启动三件套.sh'])+sha(target/'SHA256SUMS')+'  三件套离线安装包/SHA256SUMS\n'
(O/'三件套清单.sha256').write_text(outer,encoding='utf8',newline='\n');(D/'三件套清单.sha256').write_text(outer,encoding='utf8',newline='\n')
# A complete, uncompressed tar avoids recompressing 1GB of compressed official payloads.
archive=D/'Ubuntu三件套离线安装包-20261206.tar';assert not archive.exists()
with tarfile.open(archive,'w',format=tarfile.PAX_FORMAT) as tar:
 for name in ['一键安装三件套.sh','检查三件套.sh','启动三件套.sh','三件套-先读我.md','三件套清单.sha256','三件套离线安装包']:
  tar.add(D/name,arcname='Ubuntu三件套离线安装包-20261206/'+name)
archivehash=sha(archive)
(D/(archive.name+'.sha256')).write_text(archivehash+'  '+archive.name+'\n',encoding='utf8',newline='\n')
# Previous software.sha256 remains a compatible superset with all previous lines intact.
old=(D/'software.sha256').read_text('utf8');assert 'chatgpt_amd64.deb' in old
extra=['一键安装三件套.sh','检查三件套.sh','启动三件套.sh','三件套-先读我.md','三件套清单.sha256','三件套离线安装包/SHA256SUMS',archive.name,archive.name+'.sha256']
new=old.rstrip('\n')+'\n'+''.join(sha(D/n)+'  '+n+'\n' for n in extra)
(D/'software.sha256').write_text(new,encoding='utf8',newline='\n')
# Final copy of manifest bytes must match the already-validated workspace source.
assert sha(target/'manifest.json')==sha(B/'manifest.json') and sha(target/'SHA256SUMS')==sha(B/'SHA256SUMS')
r={'completed_at':datetime.now().astimezone().isoformat(),'desktop_folder':str(D),'default_entry':str(D/'一键安装三件套.sh'),'portable_archive':str(archive),'archive_bytes':archive.stat().st_size,'archive_sha256':archivehash,'manifest':str(target/'manifest.json'),'file_count':len(rows),'static_validation':str(O/'static-validation.json'),'isolated_offline_success':True,'Linux_runtime_executed':False,'no_credentials_copied':True}
(O/'delivery-result.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(r,ensure_ascii=True,indent=2),flush=True)
