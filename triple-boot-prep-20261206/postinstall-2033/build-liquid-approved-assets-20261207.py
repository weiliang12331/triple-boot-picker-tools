"""Build the user-approved logo artwork in the workspace; never touch a device.
Retains the rejected initial draft and replaces only the undeployed asset bundle.
"""
from pathlib import Path
from datetime import datetime
import hashlib,json,math,os,runpy,struct
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter
R=Path(__file__).resolve().parent;L=R/'usb-liquid-ui-20261207';ST=L/'stage/EFI/TribootLiquid'
ART=L/'artwork-approved-v2';HISTORY=L/'history/initial-artwork'
V=runpy.run_path(str(R/'render-liquid-concept-v2-20261207.py'));BASE=V['BASE']
OLD_SHA='488688256d5e731d3cd6217fc8e2caac0cbc27dc71c8761430e27b05f330d8cd'
CONFIRMED=L/'concept-dark-20261207/Liquid-Glass-Dark-Logos-v2-2560x1600.png'
CONFIRMED_SHA='8f9d35c083da95bb5a39779db0f7a9173c984f3fe8ad65c7e6e21f4d0c87849b'
def sha(b):return hashlib.sha256(b).hexdigest()
def put(p,b):
 p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 if p.read_bytes()!=b:raise RuntimeError('Readback differs: '+str(p))
def glass_overlay():
 w,h=420,476;y,x=np.mgrid[:h,:w].astype(np.float32);cx=(w-1)/2;cy=(h-1)/2;r=70
 qx=np.abs(x-cx)-(cx-r-2);qy=np.abs(y-cy)-(cy-r-2)
 sdf=np.hypot(np.maximum(qx,0),np.maximum(qy,0))+np.minimum(np.maximum(qx,qy),0)-r
 inside=np.clip(.5-sdf,0,1);depth=np.maximum(-sdf,0)
 gy,gx=np.gradient(sdf);norm=np.maximum(np.hypot(gx,gy),.0001);gx/=norm;gy/=norm
 lighting=np.clip(.20+.61*np.maximum(-gx*.58-gy*.82,0)+.28*np.maximum(gx*.6+gy*.8,0),0,1)
 sheen=np.exp(-(((x-w*.12)/(w*.9))**2+((y-h*.05)/(h*.75))**2)*2)
 tint=.034+.034*sheen;rim=np.exp(-((sdf+1)/1.05)**2)*lighting*.81
 inner=np.exp(-((depth-4.4)/1.8)**2)*lighting*.11
 caustic=np.exp(-((depth-14)/4.7)**2)*np.maximum(gx*.75+gy*.55,0)*.07
 alpha=1-(1-tint)*(1-rim)*(1-inner)*(1-caustic)
 rgba=np.zeros((h,w,4),np.uint8)
 rgb=np.zeros((h,w,3),np.float32);rgb[:]=[186,198,215]
 rgb=rgb*(1-rim[...,None])+np.array([224,237,252])*rim[...,None]
 rgba[:,:,:3]=np.uint8(np.clip(rgb,0,255));rgba[:,:,3]=np.uint8(np.clip(alpha*inside*255,0,255))
 im=Image.fromarray(rgba);BASE['arrow'](im,210,427)
 return im

def tile(name,kind,art):
 im=Image.new('RGBA',(384,448));V['orb'](im,art,192,168,kind,kind=='apple')
 BASE['label'](im,192,330,name,True)
 return im

def tools():
 im=Image.new('RGBA',(384,448));d=ImageDraw.Draw(im);cx,cy=192,224;r=70;color=(178,188,204,210)
 for i in range(8):
  a=i*math.pi/4
  d.line((cx+math.cos(a)*(r-2),cy+math.sin(a)*(r-2),cx+math.cos(a)*(r+14),cy+math.sin(a)*(r+14)),fill=color,width=14)
 d.ellipse((cx-r,cy-r,cx+r,cy+r),outline=color,width=10);d.ellipse((cx-27,cy-27,cx+27,cy+27),outline=color,width=10)
 return im

def rescue(name,kind):
 im=Image.new('RGBA',(384,448));d=ImageDraw.Draw(im);c=(222,234,248,235)
 d.ellipse((66,42,318,294),fill=(31,44,62,235),outline=(156,178,204,150),width=2)
 if kind=='install':
  d.rounded_rectangle((133,112,251,224),12,outline=c,width=5);d.line((192,132,192,204),fill=c,width=5);d.line((156,168,228,168),fill=c,width=5)
 elif kind=='safe':
  d.polygon([(192,104),(249,125),(243,184),(223,213),(192,234),(161,213),(141,184),(135,125)],fill=c)
  d.line((160,165,183,188,224,144),fill=(33,52,69,255),width=8)
 else:
  d.rounded_rectangle((145,121,239,215),13,outline=c,width=5)
  for q in (157,181,205,229):
   d.line((q,107,q,120),fill=c,width=5);d.line((q,216,q,229),fill=c,width=5)
   d.line((131,q-24,144,q-24),fill=c,width=5);d.line((240,q-24,253,q-24),fill=c,width=5)
 f=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',30)
 d.text((192,330),name,font=f,fill=(234,241,252,245),anchor='mt')
 return im

def main():
 if (R/'boot-final-20261207/usb-liquid-deployment-20261207.json').exists():raise RuntimeError('Already deployed; do not rebuild')
 if ART.exists():raise RuntimeError('Approved artwork output already exists; inspect before replay')
 old=(ST/'assets.bin').read_bytes()
 if sha(old)!=OLD_SHA:raise RuntimeError('Unexpected initial draft asset hash')
 if sha(CONFIRMED.read_bytes())!=CONFIRMED_SHA:raise RuntimeError('Confirmed render differs')
 immutable={p:sha(p.read_bytes()) for p in (ST/'choice.env',L/'stage/boot/grub/grub.cfg')}
 ART.mkdir(parents=True)
 background=V['background']().resize((1280,800),Image.Resampling.LANCZOS);glass=glass_overlay()
 atlas=Image.new('RGBA',(768,128));ad=ImageDraw.Draw(atlas);f=ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf',40)
 for i,c in enumerate('0123456789s↵'):ad.text((i*64+32,6),c,font=f,fill=(201,214,232,190),anchor='mt')
 with Image.open('C:/Windows/Web/Wallpaper/Windows/img19.jpg') as w:win=tile('Windows','windows',w)
 with Image.open(L/'concept-dark-20261207/macos-sequoia-source.jpg') as m:mac=tile('macOS','apple',m)
 ubuntu=tile('Ubuntu','ubuntu',BASE['ubuntu_art'](768))
 tiles=[win,mac,ubuntu,tools(),rescue('安装 / 修复','install'),rescue('安全图形','safe'),rescue('UEFI 设置','firmware')]
 images=[(1,'wallpaper',background),(2,'glass',glass),(3,'digits',atlas)]+[(10+i,n,t) for i,(n,t) in enumerate(zip(('windows','macos','ubuntu','tools','install','safe','firmware'),tiles))]
 rec=[];chunks=[];offset=16+20*len(images)
 for ident,name,im in images:
  im.save(ART/(name+'.png'));b=im.convert('RGBA').tobytes();rec.append((ident,im.width,im.height,offset,len(b)));chunks.append(b);offset+=len(b)
 payload=b'TBUI0001'+struct.pack('<II',len(rec),offset)+b''.join(struct.pack('<IIIII',*row) for row in rec)+b''.join(chunks)
 if len(payload)>=16*1024*1024:raise RuntimeError('Asset limit')
 put(HISTORY/'assets.bin',old);put(HISTORY/'artwork-staging.json',(L/'artwork-staging.json').read_bytes())
 put(ART/'assets.bin',payload)
 temp=ST/'assets.approved-v2.pending';put(temp,payload)
 if sha((ST/'assets.bin').read_bytes())!=OLD_SHA:raise RuntimeError('Stage changed concurrently')
 os.replace(temp,ST/'assets.bin')
 if (ST/'assets.bin').read_bytes()!=payload:raise RuntimeError('Staged bundle readback differs')
 for p,digest in immutable.items():
  if sha(p.read_bytes())!=digest:raise RuntimeError('Non-artwork stage changed')
 # Same actual tiles at native 2x for later pixel comparison; concept is still separate.
 preview=V['background']();V['glass'](preview,(1070,548,1490,1024))
 for i in range(3):preview.alpha_composite(tiles[i],(608+480*i,552))
 BASE['arrow'](preview,1280,975);BASE['footer'](preview)
 preview.convert('RGB').save(ART/'asset-reconstruction-2560x1600.png',optimize=True)
 record={'builtAt':datetime.now().astimezone().isoformat(),'status':'APPROVED_ARTWORK_STAGED_NOT_RUNTIME_VERIFIED','userAuthorization':'先按这个制作，动效一定要流畅，高帧率，不准掉帧卡顿','confirmedRenderSHA256':CONFIRMED_SHA,'assetSHA256':sha(payload),'assetBytes':len(payload),'assetRecords':[dict(zip(('id','width','height','offset','bytes'),row)) for row in rec],'previousDraftSHA256':OLD_SHA,'previousDraftBackup':str(HISTORY),'previewIsReconstruction':True,'nativeImplementationVerified':False,'USBWritten':False,'physicalUEFITest':False,'logoSources':{'apple':'https://cdn.jsdelivr.net/npm/simple-icons@v11/icons/apple.svg','ubuntu':'https://cdn.jsdelivr.net/npm/simple-icons@v11/icons/ubuntu.svg'},'wallpaperSources':{'Windows':'C:/Windows/Web/Wallpaper/Windows/img19.jpg','macOS':'https://media.512pixels.net/wp-content/uploads/2025/06/15-Sequoia-Dark-thumbnail.jpg','Ubuntu':'Original artwork'},'layout':{'tileLogicalSize':[192,224],'tileLeft':[304,544,784],'tileTop':276,'glassLogicalSize':[210,238],'glassTop':274,'glassLeftRelativeToCenter':-105,'nativeReference':[2560,1600]}}
 put(L/'artwork-approved-staging.json',(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode())
 print(json.dumps(record,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
