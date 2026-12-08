from pathlib import Path
import tarfile,json
source=Path(r'D:\Administrator\Desktop\三系统安装准备-2026-12-06\03-Ubuntu软件\macOS风格主题')
out=Path(__file__).parent/'theme-script-inspection';out.mkdir(exist_ok=True)
records=[]
for archive in source.glob('*.tar.gz'):
 with tarfile.open(archive) as tar:
  members=tar.getmembers()
  for m in members:
   if m.isfile() and (m.name.endswith('.sh') or Path(m.name).name in ('index.theme',)) and m.size<400000:
    rel=Path(m.name)
    assert '..' not in rel.parts and not rel.is_absolute()
    target=out/rel;target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(tar.extractfile(m).read())
  records.append({'archive':archive.name,'members':len(members),'root':members[0].name.split('/')[0]})
(out/'archives.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
print(json.dumps(records,indent=2))
