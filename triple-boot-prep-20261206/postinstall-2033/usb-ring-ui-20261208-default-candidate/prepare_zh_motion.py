"""Preserve the reviewed baseline and generate a tiny antialiased Chinese status atlas."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import hashlib,json,shutil,itertools
ROOT=Path(__file__).resolve().parent
assert ROOT.name=='usb-ring-ui-20261208-default-candidate'
archive=ROOT/'revisions/english-200ms'
archive.mkdir(parents=True,exist_ok=False)
for name in ('src','build-report.json','native-tests/report.json','native-tests/default_check.c','review','preview','README.md','candidate-manifest.json','package-receipt.json','package_candidate.py','finalize_delivery.py','verify_final.py'):
    source=ROOT/name; target=archive/name
    target.parent.mkdir(parents=True,exist_ok=True)
    if source.is_dir(): shutil.copytree(source,target)
    else: shutil.copy2(source,target)
fontfile=Path(r'C:\Windows\Fonts\msyh.ttc')
font=ImageFont.truetype(str(fontfile),32)
messages=['默认启动 · Windows','默认启动 · macOS','默认启动 · Ubuntu','已设为默认 · Windows','已设为默认 · macOS','已设为默认 · Ubuntu','保存失败，请重试','仅可将系统设为默认','当前固件不支持组合键']
output=['/* Generated from the installed Microsoft YaHei font, 2x antialiased alpha masks. */','#ifndef TBUI_UI_ZH_H','#define TBUI_UI_ZH_H','#include "efi_min.h"','typedef struct { UINT32 Width, Height, RunBytes; const UINT8 *Runs; } TBUI_STATUS_MASK;']
meta=[]; images=[]
for index,text in enumerate(messages):
    left,top,right,bottom=font.getbbox(text)
    w=(right-left+3)//2*2; h=40
    image=Image.new('L',(w,h)); ImageDraw.Draw(image).text((-left,0-top+(h-(bottom-top))//2),text,font=font,fill=255)
    runs=[]
    for value,group in itertools.groupby(image.tobytes()):
        count=sum(1 for _ in group)
        while count: n=min(count,255); runs.extend((n,value)); count-=n
    output.append('static const UINT8 tbui_status_runs_'+str(index)+'[]={'+','.join(str(n) for n in runs)+'};')
    images.append((text,image)); meta.append((w,h,index))
output.append('static const TBUI_STATUS_MASK tbui_status_masks[]={'+','.join('{%d,%d,sizeof(tbui_status_runs_%d),tbui_status_runs_%d}'%(w,h,i,i) for w,h,i in meta)+'};')
output+=['#define TBUI_STATUS_COUNT 9U','#endif','']
(ROOT/'src/ui_zh.h').write_text('\n'.join(output),encoding='utf-8')
canvas=Image.new('RGB',(900,75*len(images)),(18,20,24))
for index,(text,mask) in enumerate(images):
    canvas.paste((170,175,182),(35,index*75+16),mask)
(ROOT/'design-review').mkdir(exist_ok=True)
canvas.save(ROOT/'design-review/chinese-status.png')
(ROOT/'design-review/chinese-status.json').write_text(json.dumps({'font':'Microsoft YaHei','fontSHA256':hashlib.sha256(fontfile.read_bytes()).hexdigest(),'rasterSize':32,'logicalSize':16,'messages':messages,'permanentShortcutHelpRemoved':True},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('Baseline preserved; Chinese atlas generated:',len(output),'lines')
