"""Review-only 2560x1600 design render. Does not read/write USB or build EFI."""
from pathlib import Path
from datetime import datetime
import hashlib,json,math
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter,ImageOps,ImageEnhance
R=Path(__file__).resolve().parent;D=R/'usb-liquid-ui-20261207/concept-dark-20261207'
W,H=2560,1600

def background():
 y,x=np.mgrid[:H,:W].astype(np.float32);x/=W;y/=H
 a=np.zeros((H,W,3),np.float32);a[:]=[6,8,12]
 for cx,cy,rx,ry,color in ((.5,.45,.48,.5,[7,10,15]),(.25,.83,.65,.32,[6,7,11]),(.87,.58,.48,.60,[4,4,7])):
  a+=np.exp(-(((x-cx)/rx)**2+((y-cy)/ry)**2)*2)[...,None]*np.array(color,np.float32)
 # Restrained graphite silk below the selection row, almost black above it.
 boundary=.86-.23*x+.065*np.sin(x*4.8)
 dist=y-boundary
 a+=np.exp(-((dist-.04)/.14)**2)[...,None]*[4,7,11]
 a+=np.exp(-((dist)/.005)**2)[...,None]*[3,5,8]
 vign=np.clip(1-.35*((x-.5)**2+(y-.48)**2),.68,1)
 return Image.fromarray(np.uint8(np.clip(a*vign[...,None],0,255))).convert('RGBA')

def glass(im,box):
 left,top,right,bottom=box;w=right-left;h=bottom-top
 y,x=np.mgrid[:h,:w].astype(np.float32);cx=(w-1)/2;cy=(h-1)/2;radius=70
 qx=np.abs(x-cx)-(cx-radius-2);qy=np.abs(y-cy)-(cy-radius-2)
 sdf=np.sqrt(np.maximum(qx,0)**2+np.maximum(qy,0)**2)+np.minimum(np.maximum(qx,qy),0)-radius
 inside=np.clip(.5-sdf,0,1)
 # Soft external shadow and a real refracted, slightly frosted background sample.
 shadow=Image.new('RGBA',im.size);sd=ImageDraw.Draw(shadow);sd.rounded_rectangle((left+6,top+16,right+6,bottom+16),radius,fill=(0,0,0,140));im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(30)))
 raw=np.asarray(im.convert('RGB'));blur=np.asarray(im.convert('RGB').filter(ImageFilter.GaussianBlur(15)))
 edge=np.exp(-((sdf+5)/9)**2);nx=(x-cx)/max(cx,1);ny=(y-cy)/max(cy,1)
 sx=np.clip((left+cx+(x-cx)*.975+nx*edge*8).astype(np.int32),0,W-1)
 sy=np.clip((top+cy+(y-cy)*.975+ny*edge*8).astype(np.int32),0,H-1)
 sample=raw[sy,sx].astype(np.float32)*.34+blur[sy,sx].astype(np.float32)*.66
 sheen=np.exp(-(((x-w*.15)/(w*.95))**2+((y-h*.05)/(h*.8))**2)*2)
 tint=(.055+.045*sheen)[...,None]
 body=sample*(1-tint)+np.array([182,195,211],np.float32)*tint
 # Fresnel double rim; top-left and lower-right catch light independently.
 rim=np.exp(-((sdf+1)/1.15)**2)
 light=np.clip(.24+.55*(1-x/w)*(1-y/h)+.21*(x/w)*(y/h),0,1)
 body=body*(1-(rim*light*.70)[...,None])+np.array([226,237,250])*((rim*light*.70)[...,None])
 inner=np.exp(-((sdf+6)/2.2)**2)*.075
 body+=inner[...,None]*[55,70,85]
 patch=np.zeros((h,w,4),np.uint8);patch[:,:,:3]=np.uint8(np.clip(body,0,255));patch[:,:,3]=np.uint8(inside*255)
 im.alpha_composite(Image.fromarray(patch),(left,top))

def ubuntu_art(n):
 y,x=np.mgrid[:n,:n].astype(np.float32);x/=n;y/=n
 a=np.zeros((n,n,3),np.float32);a[:]=[42,11,57]
 for cy,width,col in ((.15+.7*x,.19,[122,38,112]),(.32+.65*x,.12,[190,48,95]),(.50+.58*x,.10,[235,91,51]),(.66+.53*x,.055,[255,156,81]),(.85+.4*x,.15,[98,29,105])):
  t=np.exp(-((y-cy)/width)**2)[...,None];a=a*(1-t*.96)+np.array(col)*t*.96
 return Image.fromarray(np.uint8(np.clip(a,0,255))).convert('RGBA')

def orb(im,art,cx,cy,n=256,selected=False):
 # All systems use the same optical shape; no improvised disk-drive glyphs.
 k=2;N=n*k
 source=ImageOps.fit(art.convert('RGB'),(N,N),Image.Resampling.LANCZOS,centering=(.5,.5)).convert('RGBA')
 if not selected:source=ImageEnhance.Color(source).enhance(.88)
 y,x=np.mgrid[:N,:N].astype(np.float32);d=np.sqrt((x-(N-1)/2)**2+(y-(N-1)/2)**2);r=N/2-3
 alpha=np.clip(r+.5-d,0,1)
 rgb=np.asarray(source).copy().astype(np.float32)
 # Small domed specular reflection and a narrow silver bevel.
 gleam=np.exp(-(((x-N*.29)/(N*.53))**2+((y-N*.12)/(N*.30))**2)*2)*.15
 rgb[:,:,:3]=rgb[:,:,:3]*(1-gleam[...,None])+255*gleam[...,None]
 edge=np.exp(-((d-(r-1.8))/1.3)**2)*.62
 rgb[:,:,:3]=rgb[:,:,:3]*(1-edge[...,None])+np.array([215,226,240])*edge[...,None]
 rgb[:,:,3]=alpha*255;circle=Image.fromarray(np.uint8(np.clip(rgb,0,255))).resize((n,n),Image.Resampling.LANCZOS)
 shadow=Image.new('RGBA',im.size);sd=ImageDraw.Draw(shadow);sd.ellipse((cx-n/2+4,cy-n/2+14,cx+n/2+4,cy+n/2+14),fill=(0,0,0,175));im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(18)))
 im.alpha_composite(circle,(cx-n//2,cy-n//2))

def label(im,cx,y,s,selected=False):
 f=ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf',33);d=ImageDraw.Draw(im)
 d.text((cx,y),s,font=f,fill=(246,248,252,245) if selected else (193,200,211,235),anchor='mt')

def arrow(im,cx,cy):
 overlay=Image.new('RGBA',im.size);d=ImageDraw.Draw(overlay);r=25
 d.ellipse((cx-r,cy-r,cx+r,cy+r),fill=(222,235,248,12),outline=(223,233,248,90),width=1)
 d.arc((cx-r,cy-r,cx+r,cy+r),194,290,fill=(250,253,255,140),width=1)
 d.line((cx,cy+9,cx,cy-9),fill=(240,247,255,220),width=2)
 d.line((cx-6,cy-3,cx,cy-9,cx+6,cy-3),fill=(240,247,255,220),width=2)
 im.alpha_composite(overlay)

def footer(im):
 # Quiet auxiliary entry in the corner, without instructional copy.
 d=ImageDraw.Draw(im);cx,cy=2440,1480;r=13
 for i in range(8):
  a=i*math.pi/4;ex=cx+math.cos(a)*(r+2);ey=cy+math.sin(a)*(r+2);d.line((cx+math.cos(a)*r,cy+math.sin(a)*r,ex,ey),fill=(155,164,179,150),width=3)
 d.ellipse((cx-r,cy-r,cx+r,cy+r),outline=(155,164,179,150),width=2);d.ellipse((cx-5,cy-5,cx+5,cy+5),outline=(155,164,179,150),width=2)

def main():
 D.mkdir(parents=True,exist_ok=True);out=D/'Liquid-Glass-Dark-2560x1600.png'
 if out.exists():raise RuntimeError('Concept render exists; use a new version filename')
 im=background();glass(im,(1070,548,1490,1024))
 win=Image.open('C:/Windows/Web/Wallpaper/Windows/img19.jpg')
 mac=Image.open(D/'macos-sequoia-source.jpg')
 orb(im,win,800,720);orb(im,mac,1280,720,selected=True);orb(im,ubuntu_art(768),1760,720)
 for x,s in ((800,'Windows'),(1280,'macOS'),(1760,'Ubuntu')):label(im,x,882,s,x==1280)
 arrow(im,1280,975);footer(im)
 im.convert('RGB').save(out,optimize=True)
 record={'createdAt':datetime.now().astimezone().isoformat(),'status':'VISUAL_CONCEPT_AWAITING_USER_CONFIRMATION','output':str(out),'width':W,'height':H,'SHA256':hashlib.sha256(out.read_bytes()).hexdigest(),'renderOnly':True,'firmwareScreenshot':False,'USBWritten':False,'nativeImplementationApproved':False,'wallpaperSources':{'Windows':'Local Windows supplied Bloom C:/Windows/Web/Wallpaper/Windows/img19.jpg','macOS':'https://512pixels.net/projects/default-mac-wallpapers-in-5k/ (Sequoia dark artwork, retrieved source image stored beside render)','Ubuntu':'Original abstract purple/orange artwork'},'design':'Graphite-black background, three matching circular system covers, restrained frosted/refractive glass selection, no left copy, small corner tools affordance'}
 (D/'render-review.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(record,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
