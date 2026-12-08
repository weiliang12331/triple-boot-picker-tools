from pathlib import Path
import ast,json
from PIL import Image
ROOT=Path(__file__).resolve().parent
for name in ('finalize_preview.py','package_candidate.py'):
    ast.parse((ROOT/name).read_text(encoding='utf-8'))
p=ROOT/'test-results/20261208-105608-motion-gif-macos-left-ebac0d5c/report.json'
d=json.loads(p.read_text(encoding='utf-8')); seen=set(); result=[]
for name,digest in d['frameHashes'].items():
    if digest not in seen:
        result.append(name); seen.add(digest)
with Image.open(d['gif']) as im:
    print(json.dumps({'scriptsParse':True,'gifFrames':im.n_frames,'gifSize':im.size,'differentFrames':result},indent=2))
