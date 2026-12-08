from pathlib import Path
import tarfile,json,hashlib,shutil,datetime
O=Path(__file__).resolve().parent
R=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件')
D=R/'DSH离线依赖准备';D.mkdir(exist_ok=True)
P=R/'deepseek-ai-dsh-0.2.2-rc.5.tgz'
with tarfile.open(P,'r:gz') as t:
    members=t.getmembers(); names=[m.name for m in members]
    manifest=json.load(t.extractfile('package/package.json'))
    (O/'upstream-package.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
    relevant=[n for n in names if any(x in n.lower() for x in ['profile','runtime','bootstrap','init'])]
    (O/'archive-selected-files.json').write_text(json.dumps(relevant,indent=2),encoding='utf8')
    extracts=[]
    for n in relevant:
        if n.endswith(('.json','.yaml','.yml','.js','.mjs','.md','.ts')):
            m=t.getmember(n)
            if m.size<2*1024*1024:
                out=O/'package-evidence'/n.removeprefix('package/')
                out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(t.extractfile(m).read());extracts.append(n)
    summary={'time':datetime.datetime.now().astimezone().isoformat(),'archive':str(P),'bytes':P.stat().st_size,'sha256':hashlib.sha256(P.read_bytes()).hexdigest(),'package':manifest,'archive_entries':len(names),'selected_count':len(relevant),'readable_evidence_extracted_count':len(extracts),'default_profile_members':[n for n in names if 'default' in n.lower() and ('profile' in n.lower() or 'preset' in n.lower())]}
    (O/'archive-inspection.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
# All package-manager outputs and its private home/cache are confined here.
for d in ['private-home','pnpm-store','cache','state']:(D/d).mkdir(exist_ok=True)
shutil.copyfile(P,D/P.name)
project={'name':'dsh-linux-x64-offline-preparation','private':True,'version':'1.0.0','dependencies':{'@deepseek-ai/dsh':'file:./'+P.name}}
(D/'package.json').write_text(json.dumps(project,indent=2)+'\n',encoding='utf8')
(D/'pnpm-workspace.yaml').write_text("supportedArchitectures:\n  os:\n    - linux\n  cpu:\n    - x64\n  libc:\n    - glibc\nonlyBuiltDependencies: []\n",encoding='utf8')
(D/'.npmrc').write_text('ignore-scripts=true\nupdate-notifier=false\nregistry=https://registry.npmjs.org/\n',encoding='utf8')
print(json.dumps(summary,ensure_ascii=True,indent=2))
