"""Build an interactive design-only motion preview; never touches boot devices."""
from pathlib import Path
import base64,hashlib,json
from datetime import datetime
R=Path(__file__).resolve().parent;Q=R/'usb-ring-ui-20261207'
def main():
    dest=Q/'preview';dest.mkdir(exist_ok=True)
    out=dest/'ring-carousel-preview.html'
    if out.exists():raise RuntimeError('Preview already exists; inspect before rewriting')
    art=Q/'artwork'
    data={n:'data:image/png;base64,'+base64.b64encode((art/(n+'.png')).read_bytes()).decode() for n in ('wallpaper','ring','windows','macos','ubuntu')}
    page='''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>圆环轮转预览</title><style>
*{box-sizing:border-box}html,body{margin:0;background:#080b11;color:#d9e2ef;font-family:Segoe UI,Microsoft Yahei,sans-serif;height:100%;overflow:hidden}.app{height:100%;display:grid;grid-template-rows:1fr auto}canvas{width:100%;height:100%;min-height:0;display:block}.bar{display:flex;align-items:center;justify-content:center;gap:20px;min-height:68px;background:#0b0e15;border-top:1px solid #ffffff0c;color:#8190a8;font-size:12px;padding:12px 18px;flex-wrap:wrap}button{width:38px;height:38px;border-radius:50%;border:1px solid #d1e4ff28;background:#d1e4ff08;color:#dceaff;font-size:18px;cursor:pointer}button:hover{background:#d1e4ff15}.status{min-width:128px;text-align:center;color:#ccd6e8}.note{opacity:.8}@media(max-width:600px){.note{display:none}}</style></head><body><div class="app"><canvas id="view" aria-label="固定中央圆环，三个系统图标横向轮转动效设计预览"></canvas><div class="bar"><button id="left" aria-label="上一个系统">←</button><span class="status" id="status">Windows</span><button id="right" aria-label="下一个系统">→</button><span class="note">左右键切换 · 快速反向可连续接续 · 设计动效，不代表固件实测帧率</span></div></div><script>
const sources=__SOURCES__;const names=['Windows','macOS','Ubuntu'];const keys=['windows','macos','ubuntu'];const canvas=document.getElementById('view'),ctx=canvas.getContext('2d');let pics={},position=0,from=0,target=0,start=0,active=false,raf=0;
function wrap(n,m){return ((n%m)+m)%m}function sample(now){if(!active)return position;const t=Math.min(1,Math.max(0,(now-start)/220));position=from+(target-from)*(1-Math.pow(1-t,3));if(t===1)active=false;return position}
function change(d){const now=performance.now();sample(now);from=position;target+=d;start=now;active=true;document.getElementById('status').textContent=names[wrap(target,3)];request()}
function request(){if(!raf)raf=requestAnimationFrame(draw)}function draw(now){raf=0;sample(now);const box=canvas.getBoundingClientRect(),dpr=Math.min(devicePixelRatio||1,2);if(canvas.width!==Math.round(box.width*dpr)||canvas.height!==Math.round(box.height*dpr)){canvas.width=Math.round(box.width*dpr);canvas.height=Math.round(box.height*dpr)}ctx.setTransform(dpr,0,0,dpr,0,0);const s=Math.min(box.width/1280,box.height/800),ox=(box.width-1280*s)/2,oy=(box.height-800*s)/2;ctx.fillStyle='#080b11';ctx.fillRect(0,0,box.width,box.height);ctx.save();ctx.translate(ox,oy);ctx.scale(s,s);ctx.drawImage(pics.wallpaper,0,0,1280,800);
for(let i=0;i<3;i++){let d=wrap(i-position+1.5,3)-1.5;let edge=Math.min(1,Math.max(0,(1.5-Math.abs(d))*3));let focus=Math.max(0,1-Math.abs(d));ctx.globalAlpha=(.32+.68*focus*focus)*edge;ctx.drawImage(pics[keys[i]],640+d*240-96,276,192,224)}ctx.globalAlpha=1;ctx.drawImage(pics.ring,550,270,180,256);ctx.restore();if(active)request()}
document.getElementById('left').onclick=()=>change(-1);document.getElementById('right').onclick=()=>change(1);addEventListener('keydown',e=>{if(e.key==='ArrowRight'){e.preventDefault();change(1)}if(e.key==='ArrowLeft'){e.preventDefault();change(-1)}});addEventListener('resize',request);Promise.all(Object.entries(sources).map(([n,url])=>new Promise(resolve=>{const im=new Image;im.onload=()=>{pics[n]=im;resolve()};im.src=url}))).then(request);
</script></body></html>'''.replace('__SOURCES__',json.dumps(data,ensure_ascii=False,separators=(',',':')))
    out.write_text(page,encoding='utf-8')
    print(json.dumps({'createdAt':datetime.now().astimezone().isoformat(),'status':'DESIGN_MOTION_PREVIEW_NOT_FIRMWARE','path':str(out),'SHA256':hashlib.sha256(out.read_bytes()).hexdigest(),'USBWritten':False,'actualHardwareFrameRateMeasured':False},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
