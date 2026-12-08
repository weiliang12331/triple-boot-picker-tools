from pathlib import Path
from datetime import datetime
import hashlib,json,subprocess,ast,os
OUT=Path(__file__).parent
TASK=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06')
BASH=Path(r'D:\Hermes\runtime\git-2.56.1+1-win32-x64\usr\bin\bash.exe')
SCRIPT=TASK/'04-现场执行包'
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
records=[]
for f in sorted(SCRIPT.glob('*.sh')):
 with (OUT/(f.name+'-bash-n.txt')).open('w',encoding='utf-8') as stream:
  code=subprocess.run([str(BASH),'--noprofile','--norc','-n',str(f)],stdout=stream,stderr=subprocess.STDOUT).returncode
 assert code==0,f'Bash syntax failed: {f}'
 records.append({'path':str(f),'sha256':digest(f),'bashSyntaxExit':code,'actuallyExecuted':False})
theme=SCRIPT/'boot-theme';lines=(SCRIPT/'boot-theme.sha256').read_text('utf-8').splitlines();theme_files=[]
for line in lines:
 if not line.strip():continue
 expected,rel=line.split(None,1);rel=rel.strip().lstrip('*')
 p=theme/rel
 assert p.resolve().is_relative_to(theme.resolve()) and digest(p)==expected
 theme_files.append(rel)
assert len(theme_files)==17
pkgdir=TASK/'03-Ubuntu软件/Ubuntu离线驱动与主题依赖'
r=json.loads((pkgdir/'download-verification.json').read_text('utf-8'))
assert r['allHashesMatch']
assert {x.name for x in pkgdir.glob('*.deb')}=={Path(x['path'].replace('\\','/')).name for x in r['files']}
for row in r['files']:
 p=pkgdir/Path(row['path'].replace('\\','/')).name
 assert p.stat().st_size==row['bytes'] and digest(p)==row['officialSHA256']==row['sha256']
# Actual APT was not run; verify that only explicit --apply and optional desktop
# selections reach package installation and all disk identity guards remain.
text=(SCRIPT/'install-ubuntu-offline.sh').read_text('utf-8')
for fragment in ['mode=--check','with_chatgpt=false','--with-chatgpt','--no-download --no-install-recommends --no-remove','d3029082-0e07-4125-ad27-d8df9e35579a','41da0cd0-3d14-4b4a-b951-ad0241214134','"${local_inputs[@]}"']:
 assert fragment in text,fragment
report={'completedAt':datetime.now().astimezone().isoformat(),'bashScripts':records,'themeFilesVerified':len(theme_files),'ubuntuDEBFilesVerified':len(r['files']),'ubuntuDEBBytes':sum(x['bytes'] for x in r['files']),'allSHA256MatchSignedIndex':True,'realAPTRun':False,'LinuxBootTested':False,'notes':['The menu transaction fault tests and full USB audit remain the timestamped earlier independent evidence; this script does not relabel them as a new full run.','Modified offline driver entry keeps default --check and makes desktop deb opt-in.'],'passed':True}
(OUT/'handoff-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'bashScripts':len(records),'themeFiles':len(theme_files),'debFiles':len(r['files']),'passed':True},ensure_ascii=False))
