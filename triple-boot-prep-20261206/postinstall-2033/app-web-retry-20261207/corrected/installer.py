#!/usr/bin/env python3
"""Verified per-user Ubuntu 26.04 amd64 installer. Python standard library only.
No package lifecycle scripts, global npm install, account login or boot changes.
"""
from pathlib import Path, PurePosixPath
from datetime import datetime
import argparse,copy,hashlib,http.cookiejar,json,os,platform,re,shlex,shutil,signal,subprocess,sys,tarfile,time,urllib.parse,urllib.request,uuid

ROOT=Path(__file__).resolve().parent
PAYLOAD=ROOT/'payloads'
BASE=Path.home()/'.local/share/ubuntu-ai-kit'
NODE='node-v26.14.0-linux-x64.tar.xz'
CODEX='codex-0.174.0.tgz'
CODEX_NATIVE='codex-0.174.0-linux-x64.tgz'
DSH='deepseek-ai-dsh-0.2.2-rc.5.tgz'
PNPM='pnpm-11.28.5.tgz'
STORE='dsh-pnpm-store-v11.tar.gz'
METADATA='dsh-pnpm-metadata-v12.tar.gz'
MARKER='ubuntu-ai-kit-20261206-v1'

class Failure(RuntimeError):pass

def say(text):print(text,flush=True)

def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def verify():
 manifest=json.loads((ROOT/'manifest.json').read_text('utf8'))
 failures=[]
 for row in manifest['files']:
  rel=PurePosixPath(row['path'])
  if rel.is_absolute() or '..' in rel.parts or '\\' in row['path']:
   failures.append('非法清单路径 '+row['path']);continue
  p=ROOT.joinpath(*rel.parts)
  if p.is_symlink() or not p.is_file():failures.append('缺失或不允许的链接 '+row['path']);continue
  if p.stat().st_size!=row['bytes'] or digest(p)!=row['sha256']:failures.append('校验不一致 '+row['path'])
 if failures:raise Failure('\n'.join(failures))
 say(f"文件校验通过：{len(manifest['files'])} 个文件，SHA256 完全一致。")
 return manifest

def system_check():
 if sys.platform!='linux' or platform.machine() not in ['x86_64','amd64']:raise Failure('请在 Ubuntu 26.04 amd64 中运行；Windows 仅支持 --verify-only。')
 if os.geteuid()==0:raise Failure('请使用普通 Ubuntu 桌面用户运行，不要 sudo 整个入口。在线补依赖时才会单独请求 sudo。')
 info={}
 for line in Path('/etc/os-release').read_text().splitlines():
  if '=' in line:k,v=line.split('=',1);info[k]=v.strip('"')
 if info.get('ID')!='ubuntu' or info.get('VERSION_ID')!='26.04':raise Failure('本依赖证据针对 Ubuntu 26.04；当前为 '+info.get('PRETTY_NAME','未知系统'))
 for cmd in ['bash','ldd','dpkg-query','dpkg-deb','apt-get']:
  if not shutil.which(cmd):raise Failure('缺少系统命令 '+cmd)
 return info

def run(args,log=None,cwd=None,env=None,timeout=180,show=True):
 # Never run through a shell or interpolate untrusted package paths as code.
 say('$ '+shlex.join([str(x) for x in args]))
 try:
  p=subprocess.run([str(x) for x in args],cwd=cwd,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout,errors='replace')
  text=p.stdout
  if log:Path(log).write_text(text,encoding='utf8')
  if show and text:say(text.rstrip())
  return p.returncode,text
 except subprocess.TimeoutExpired as ex:
  text=ex.stdout or b''
  if isinstance(text,bytes):text=text.decode('utf8','replace')
  if log:Path(log).write_text(text+'\nTIMEOUT\n',encoding='utf8')
  return 124,text+'\nTIMEOUT'

def checked(args,**kwargs):
 rc,text=run(args,**kwargs)
 if rc:raise Failure(f'命令退出码 {rc}；请检查上述输出和日志。')
 return text

def safe_extract(archive,dest,prefix=None):
 dest.mkdir(parents=True,exist_ok=True)
 if not hasattr(tarfile,'data_filter'):raise Failure('需要 Python >=3.12 的安全 tar 解包支持（Ubuntu26.04自带）。')
 with tarfile.open(archive,'r:*') as t:
  members=[]
  for member in t.getmembers():
   parts=PurePosixPath(member.name).parts
   if member.name.startswith(('/','\\')) or '..' in parts or '\\' in member.name:raise Failure('归档包含不安全路径 '+member.name)
   if prefix:
    if not parts or parts[0]!=prefix:raise Failure('归档根目录不符合预期 '+member.name)
    parts=parts[1:]
    if not parts:continue
   if not (member.isfile() or member.isdir() or member.issym() or member.islnk()):raise Failure('归档包含特殊文件 '+member.name)
   item=copy.copy(member);item.name=PurePosixPath(*parts).as_posix()
   if prefix and item.islnk():
    linkparts=PurePosixPath(item.linkname).parts
    if linkparts and linkparts[0]==prefix:item.linkname=PurePosixPath(*linkparts[1:]).as_posix()
   members.append(item)
  t.extractall(dest,members=members,filter='data')

def shell_wrapper(path,body):
 path.parent.mkdir(parents=True,exist_ok=True)
 path.write_text('#!/usr/bin/env bash\nset -euo pipefail\nROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)\n'+body+'\n',encoding='utf8');path.chmod(0o755)

def env_for(release):
 env=dict(os.environ)
 env['PATH']=str(release/'runtime/node/bin')+os.pathsep+env.get('PATH','')
 env['COREPACK_ENABLE_AUTO_PIN']='0'
 env['npm_config_update_notifier']='false'
 return env

def dependencies():return json.loads((ROOT/'system-dependencies.json').read_text('utf8'))

def installed_packages(names):
 missing=[]
 for name in names:
  rc,text=run(['dpkg-query','-W','-f=${db:Status-Status}',name],show=False)
  if rc or text.strip()!='installed':missing.append(name)
 return missing

def apt_check(names,log=None,deb=None):
 args=['apt-get','-s','--no-download','--no-install-recommends','--no-remove','install']+(list(names) if not deb else [str(deb)])
 rc,text=run(args,log=log)
 pending=[line for line in text.splitlines() if line.startswith(('Inst ','Remv '))]
 say(f'APT 模拟退出码={rc}；拟安装/变更 {len(pending)} 项。模拟本身不证明归档已缓存。')
 return rc,text,pending

def online_dependencies(names,logs,label):
 # Explicit --online-fallback is the only path that may contact APT repositories.
 checked(['sudo','apt-get','update'],log=logs/(label+'-apt-update.log'),timeout=600)
 checked(['sudo','apt-get','-s','--no-install-recommends','--no-remove','install',*names],log=logs/(label+'-apt-online-plan.log'))
 checked(['sudo','apt-get','-y','--no-install-recommends','--no-remove','install',*names],log=logs/(label+'-apt-install.log'),timeout=1200)

def ldd_check(binary,logs,label):
 rc,text=run(['ldd',binary],log=logs/(label+'-ldd.log'))
 # Static musl Codex intentionally has no dynamic dependencies.
 static=any(s in text for s in ['not a dynamic executable','statically linked'])
 if 'not found' in text or (rc and not static):raise Failure(label+' 系统动态库检查失败；缺少的库见 ldd 日志。')
 return text

def runtime_install(release,logs,online):
 safe_extract(PAYLOAD/NODE,release/'runtime/node','node-v26.14.0-linux-x64')
 safe_extract(PAYLOAD/PNPM,release/'runtime/pnpm','package')
 try:ldd_check(release/'runtime/node/bin/node',logs,'node')
 except Failure:
  if not online:raise
  online_dependencies(dependencies()['node_packages'],logs,'node')
  ldd_check(release/'runtime/node/bin/node',logs,'node')
 checked([release/'runtime/node/bin/node','--version'],log=logs/'node-version.log')
 checked([release/'runtime/node/bin/node',release/'runtime/pnpm/bin/pnpm.cjs','--version'],log=logs/'pnpm-version.log',env=env_for(release))

def magpie_install(release,logs,online):
 target=release/'magpie/magpie';target.parent.mkdir(parents=True);shutil.copyfile(PAYLOAD/'magpie-linux-amd64',target);target.chmod(0o755)
 shell_wrapper(release/'bin/magpie','exec "$ROOT/magpie/magpie" --gui "$@"')
 try:ldd_check(target,logs,'magpie')
 except Failure:
  if not online:
   apt_check(dependencies()['magpie_packages'],logs/'magpie-apt-offline-plan.log')
   raise Failure('Magpie 文件已安装，系统 GTK3/WebKit4.1/libsoup3 等库缺失。可联网重跑 --online-fallback；当前未下载任何依赖。')
  online_dependencies(dependencies()['magpie_packages'],logs,'magpie')
  ldd_check(target,logs,'magpie')
 return '文件已安装；真实 ldd 通过；GUI 首次窗口仍待打开验收。'

def codex_install(release,logs,runtime_ok):
 safe_extract(PAYLOAD/CODEX,release/'codex','package')
 safe_extract(PAYLOAD/CODEX_NATIVE,release/'codex/node_modules/@openai/codex-linux-x64','package')
 shell_wrapper(release/'bin/codex','export PATH="$ROOT/runtime/node/bin:$PATH"\nexec "$ROOT/runtime/node/bin/node" "$ROOT/codex/bin/codex.js" "$@"')
 if not runtime_ok:raise Failure('Codex 原生文件已安装，但共享 Node 未通过。请先检查 node-ldd.log。')
 native=release/'codex/node_modules/@openai/codex-linux-x64/vendor/x86_64-unknown-linux-musl/bin/codex'
 ldd_check(native,logs,'codex')
 checked([release/'bin/codex','--version'],log=logs/'codex-version.log',env=env_for(release),timeout=60)
 return '独立官方 Codex CLI 文件已安装，原生 --version 实际执行通过。'

def dsh_install(release,logs,runtime_ok):
 project=release/'dsh';project.mkdir()
 for name in ['package.json','pnpm-lock.yaml','pnpm-workspace.yaml','.npmrc']:shutil.copyfile(ROOT/'project'/name,project/name)
 shutil.copyfile(PAYLOAD/DSH,project/DSH)
 safe_extract(PAYLOAD/STORE,release/'cache')
 safe_extract(PAYLOAD/METADATA,release/'cache/xdg')
 shell_wrapper(release/'bin/dsh-web','export PATH="$ROOT/runtime/node/bin:$PATH"\nexport DSH_HOME="$ROOT/user-data/dsh"\nexec "$ROOT/runtime/node/bin/node" "$ROOT/dsh/node_modules/@deepseek-ai/dsh/lib/bin.js" --profile web --host 127.0.0.1 --port 0 "$@"')
 shell_wrapper(release/'bin/dsh-cli','export PATH="$ROOT/runtime/node/bin:$PATH"\nexport DSH_HOME="$ROOT/user-data/dsh"\nexec "$ROOT/runtime/node/bin/node" "$ROOT/dsh/node_modules/@deepseek-ai/dsh/lib/bin.js" "$@"')
 if not runtime_ok:raise Failure('DSH 离线项目/store已展开，但共享 Node 未通过。')
 env=env_for(release)
 env.update(XDG_CACHE_HOME=str(release/'cache/xdg'),XDG_STATE_HOME=str(release/'state'),npm_config_userconfig=str(project/'.npmrc'))
 checked([release/'runtime/node/bin/node',release/'runtime/pnpm/bin/pnpm.cjs','install','--offline','--frozen-lockfile','--ignore-scripts','--store-dir',release/'cache/pnpm-store','--package-import-method=copy','--reporter','append-only'],cwd=project,env=env,log=logs/'dsh-offline-install.log',timeout=1200)
 if digest(project/'pnpm-lock.yaml')!=digest(ROOT/'project/pnpm-lock.yaml'):raise Failure('离线安装后锁文件改变，停止验收。')
 checked([release/'runtime/node/bin/node',ROOT/'diagnose-native.mjs',project],env=env,log=logs/'dsh-native.log',timeout=180)
 return '离线 pnpm 安装与原生模块实际检查通过；Web 启动由 --diagnose --web-smoke 进一步验收。'

def optional_desktop(logs,online):
 deb=PAYLOAD/'chatgpt_amd64.deb'
 # Outer deb is ChatGPT; inspected app.asar identifies openai-codex-electron / Codex.
 if online:checked(['sudo','apt-get','update'],log=logs/'openai-desktop-apt-update.log',timeout=600)
 rc,text,pending=apt_check([],logs/'openai-desktop-apt-offline-plan.log',deb)
 if rc:raise Failure('官方 OpenAI 桌面包 APT 模拟失败；t64/Provides 以现场 APT 为准。')
 if online:
  checked(['sudo','apt-get','-y','--no-install-recommends','--no-remove','install',deb],log=logs/'openai-desktop-install.log',timeout=1200)
 else:
  checked(['sudo','apt-get','-y','--no-download','--no-install-recommends','--no-remove','install',deb],log=logs/'openai-desktop-install.log',timeout=600)
 return '官方桌面 deb 已由本机 APT 安装；桌面显示 ChatGPT，内部 package.json 标识 Codex。'

def write_json(p,value):p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

def clean_parents(path):
 # Keep pre-existing arbitrary symlinks out of installation/publication paths.
 for p in [path,*path.parents]:
  if p.is_symlink():raise Failure('不支持安装路径祖先为符号链接：'+str(p))
  if p.exists() and not p.is_dir():raise Failure('安装路径祖先不是目录：'+str(p))

def desktop_entries(release,software_results):
 folder=Path.home()/'.local/share/applications';clean_parents(folder);folder.mkdir(parents=True,exist_ok=True)
 results=[]
 for app,title,binary,terminal,icon in [('magpie','Magpie (离线准备版)','magpie',False,'applications-development'),('codex','Codex CLI (官方离线版)','codex',True,'utilities-terminal'),('dsh','DSH Web (离线准备版)','dsh-web',True,'web-browser')]:
  if not software_results.get(app,{}).get('ok'):continue
  p=folder/('triboot-'+app+'.desktop')
  if p.is_symlink() or (p.exists() and ('X-UbuntuAIKit='+MARKER) not in p.read_text('utf8')):
   results.append('保留既有文件，未覆盖 '+str(p));continue
  # Desktop Exec quoting is different from shell quoting. Escape its four special chars.
  exe=str(release/'bin'/binary).replace('\\','\\\\').replace('"','\\"').replace('`','\\`').replace('$','\\$').replace('%','%%')
  text=f'[Desktop Entry]\nType=Application\nName={title}\nExec="{exe}"\nIcon={icon}\nTerminal={str(terminal).lower()}\nCategories=Development;Utility;\nX-UbuntuAIKit={MARKER}\n'
  p.write_text(text,encoding='utf8');p.chmod(0o644);results.append(str(p))
 return results

def install(options):
 clean_parents(BASE);BASE.mkdir(parents=True,exist_ok=True,mode=0o700)
 if shutil.disk_usage(BASE).free<5*1024**3:raise Failure('Ubuntu 用户目录至少需要 5 GiB 可用空间（便携解包和离线 store）。')
 stamp=datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]
 release=BASE/'releases'/stamp;release.mkdir(parents=True,mode=0o700)
 (release/'bin').mkdir();logs=release/'logs';logs.mkdir(mode=0o700);(release/'user-data').mkdir(mode=0o700)
 result={'marker':MARKER,'time':datetime.now().astimezone().isoformat(),'release':str(release),'offline_default':not options.online_fallback,'software':{},'account_login_performed':False}
 runtime_ok=False
 try:runtime_install(release,logs,options.online_fallback);runtime_ok=True;result['runtime']={'ok':True}
 except Exception as ex:result['runtime']={'ok':False,'error':str(ex)};say('Node/pnpm 失败：'+str(ex))
 tasks=[('magpie',lambda:magpie_install(release,logs,options.online_fallback)),('codex',lambda:codex_install(release,logs,runtime_ok)),('dsh',lambda:dsh_install(release,logs,runtime_ok))]
 if options.with_chatgpt:tasks.append(('openai-desktop',lambda:optional_desktop(logs,options.online_fallback)))
 for name,fn in tasks:
  say('\n正在安装/验证 '+name)
  try:message=fn();result['software'][name]={'ok':True,'message':message};say('通过：'+message)
  except Exception as ex:result['software'][name]={'ok':False,'error':str(ex)};say('失败：'+str(ex)+'；继续处理其他软件。')
 result['launchers']=desktop_entries(release,result['software'])
 core_ok=all(result['software'].get(name,{}).get('ok') for name in ['magpie','codex','dsh'])
 result['published_as_current']=core_ok
 write_json(release/'installation-result.json',result)
 attempt=BASE/('attempt-'+stamp+'.json');write_json(attempt,{'marker':MARKER,'release':str(release)});os.replace(attempt,BASE/'last-attempt.json')
 # A failed retry must not replace a previous complete working release.
 if core_ok:
  pointer=BASE/('current-'+stamp+'.json');write_json(pointer,{'marker':MARKER,'release':str(release)});os.replace(pointer,BASE/'current.json')
 say('\n逐项结果：'+json.dumps(result['software'],ensure_ascii=False,indent=2))
 say('本次安装及日志目录：'+str(release))
 if core_ok:say('三件套已通过安装检查并设为当前版本；可运行“启动三件套.sh”。账户和模型需在 Ubuntu 中自行设置。')
 else:say('本次未设为当前完整版本；旧current保留。仅成功项目生成菜单入口。诊断最近尝试：--diagnose --last-attempt。')
 return 0 if all(v['ok'] for v in result['software'].values()) else 1

def current_release(last_attempt=False):
 p=BASE/('last-attempt.json' if last_attempt else 'current.json')
 if not p.is_file() or p.is_symlink():raise Failure('还没有本入口安装记录；先运行一键安装三件套.sh。')
 x=json.loads(p.read_text('utf8'));r=Path(x['release']).resolve()
 if x.get('marker')!=MARKER or not r.is_relative_to((BASE/'releases').resolve()) or not r.is_dir():raise Failure('安装记录路径不符合预期。')
 return r

def smoke_web(release,logs):
 # A new empty DSH_HOME ensures no real profile or credential is read/changed.
 home=release/'validation'/('smoke-'+uuid.uuid4().hex);home.mkdir(parents=True,mode=0o700)
 env=env_for(release);env['DSH_HOME']=str(home)
 log=logs/('dsh-web-smoke-'+datetime.now().strftime('%H%M%S')+'.log')
 args=[release/'runtime/node/bin/node',release/'dsh/node_modules/@deepseek-ai/dsh/lib/bin.js','--profile','web','--host','127.0.0.1','--port','0','--no-open']
 with log.open('w',encoding='utf8') as stream:
  proc=subprocess.Popen([str(x) for x in args],env=env,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
  try:
   deadline=time.monotonic()+60;url=None
   while time.monotonic()<deadline:
    text=log.read_text('utf8',errors='replace')
    found=re.search(r'dsh web: (http://127\.0\.0\.1:\d+[^\s]*)',text)
    if found:
     url=found.group(1)
     # Exchange the printed launch token for the browser-session cookie.
     jar=http.cookiejar.CookieJar()
     opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(jar))
     origin=urllib.parse.urlsplit(url)
     if origin.scheme!='http' or origin.hostname!='127.0.0.1' or not origin.port:raise Failure('Web 启动地址不是预期回环服务。')
     with opener.open(url,timeout=5) as response:
      body=response.read();final=urllib.parse.urlsplit(response.geturl())
      if (final.scheme,final.netloc)!=(origin.scheme,origin.netloc):raise Failure('Web 首页跳转离开临时回环服务。')
      if response.status!=200 or response.headers.get_content_type()!='text/html' or b'<html' not in body.lower():raise Failure('Web 返回内容不是 HTML 首页。')
     page=body.decode('utf8')
     if '<title>DeepSeek Harness</title>' not in page or 'id="root"' not in page:raise Failure('DSH 首页缺少预期标题或应用根节点。')
     refs=re.findall(r'(?:src|href)="([^"]+\.(?:js|css)(?:\?[^"]*)?)"',page)
     if not refs:raise Failure('Web 首页未引用本地 JS/CSS 资源。')
     for ref in dict.fromkeys(refs):
      asset=urllib.parse.urljoin(url,ref);parts=urllib.parse.urlsplit(asset)
      if (parts.scheme,parts.netloc)!=(origin.scheme,origin.netloc):raise Failure('Web 资源指向临时服务之外。')
      with opener.open(asset,timeout=10) as response:
       data=response.read();final=urllib.parse.urlsplit(response.geturl())
       if (final.scheme,final.netloc)!=(origin.scheme,origin.netloc) or response.status!=200 or not data or response.headers.get_content_type()=='text/html':raise Failure('Web 本地资源未正常返回。')
     say('DSH 首页及本地 JS/CSS 均返回200；仅使用临时浏览器会话，未登录模型账户。')
     return {'ok':True,'http_status':200,'html_bytes':len(body),'frontend_assets':len(set(refs)),'browser_cookie_flow':True,'model_account_login':False,'log':str(log)}
    if proc.poll() is not None:raise Failure('DSH 启动退出 '+str(proc.returncode)+'，见 '+str(log))
    time.sleep(0.4)
   raise Failure('DSH 60秒内未产生可用Web地址，见 '+str(log))
  finally:
   if proc.poll() is None:
    os.killpg(proc.pid,signal.SIGTERM)
    try:proc.wait(timeout=8)
    except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=5)

def diagnose(options):
 release=current_release(options.last_attempt);logs=release/'logs';result={}
 checks=[('magpie',lambda:ldd_check(release/'magpie/magpie',logs,'magpie-diagnose')),('codex',lambda:checked([release/'bin/codex','--version'],log=logs/'codex-diagnose.log',env=env_for(release))),('dsh-native',lambda:checked([release/'runtime/node/bin/node',ROOT/'diagnose-native.mjs',release/'dsh'],log=logs/'dsh-native-diagnose.log',env=env_for(release),timeout=180))]
 if options.web_smoke:checks.append(('dsh-web',lambda:smoke_web(release,logs)))
 for name,fn in checks:
  try:fn();result[name]={'ok':True}
  except Exception as ex:result[name]={'ok':False,'error':str(ex)};say(name+' 失败：'+str(ex))
 apt_check(dependencies()['node_packages']+dependencies()['magpie_packages'],logs/'system-apt-diagnose.log')
 write_json(logs/'diagnosis-result.json',result);say(json.dumps(result,ensure_ascii=False,indent=2))
 return 0 if all(x['ok'] for x in result.values()) else 1

def launch():
 release=current_release()
 if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):raise Failure('请在 Ubuntu 图形桌面终端运行启动入口。')
 terminal=shutil.which('x-terminal-emulator') or shutil.which('gnome-terminal')
 if not terminal:raise Failure('未找到终端模拟器；请直接运行 '+str(release/'bin/codex')+' 或 '+str(release/'bin/dsh-web'))
 codes=[]
 for app in ['magpie','codex','dsh-web']:
  binary=release/'bin'/app
  try:
   if not binary.is_file():raise Failure('缺少启动器 '+str(binary))
   if app=='magpie':
    ldd_check(release/'magpie/magpie',release/'logs','magpie-launch')
    with (release/'logs/magpie-launch.log').open('a',encoding='utf8') as stream:subprocess.Popen([str(binary)],stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
   else:
    args=[terminal,'--',str(binary)] if Path(terminal).name=='gnome-terminal' else [terminal,'-e',str(binary)]
    subprocess.Popen(args,start_new_session=True)
   say('已请求启动 '+app+'（窗口出现和账户连接仍以实际结果为准）。');codes.append(0)
  except Exception as ex:say(app+' 启动失败：'+str(ex));codes.append(1)
 return max(codes)

def main(argv=None):
 parser=argparse.ArgumentParser(description='Magpie + 官方 Codex CLI + DSH Web，Ubuntu26.04用户级离线安装')
 group=parser.add_mutually_exclusive_group()
 for flag in ['install','check','diagnose','verify-only','launch']:group.add_argument('--'+flag,action='store_true')
 net=parser.add_mutually_exclusive_group();net.add_argument('--offline',action='store_true',help='默认模式；禁止联网安装依赖');net.add_argument('--online-fallback',action='store_true',help='允许sudo APT联网补系统依赖；pnpm始终离线')
 parser.add_argument('--with-chatgpt',action='store_true',help='额外安装外层包名ChatGPT、内部标识Codex的OpenAI官方桌面deb')
 parser.add_argument('--web-smoke',action='store_true',help='配合--diagnose：真实启动DSH并请求本机HTTP首页，然后停止临时进程')
 parser.add_argument('--last-attempt',action='store_true',help='配合--diagnose：检查最近一次安装，包括未全部成功的尝试')
 options=parser.parse_args(argv)
 verify()
 if options.verify_only:return 0
 system_check()
 if options.check:
  names=dependencies()['node_packages']+dependencies()['magpie_packages'];missing=installed_packages(names)
  say('本机尚未安装的直接系统包：'+(', '.join(missing) if missing else '无'))
  rc,_,pending=apt_check(names)
  if options.with_chatgpt:
   rc2,_,_=apt_check([],deb=PAYLOAD/'chatgpt_amd64.deb');rc=rc or rc2
  say('这是现场模拟，没有执行安装；Linux ELF 及原生模块会在 --install / --diagnose 中实际加载。')
  return 0 if rc==0 and not missing else 1
 if options.diagnose:return diagnose(options)
 if options.launch:return launch()
 return install(options)

if __name__=='__main__':
 try:sys.exit(main())
 except (Failure,OSError,ValueError,tarfile.TarError) as ex:say('停止：'+str(ex));sys.exit(1)
 except KeyboardInterrupt:say('用户中断；已完成的独立项目和日志保留。');sys.exit(130)
