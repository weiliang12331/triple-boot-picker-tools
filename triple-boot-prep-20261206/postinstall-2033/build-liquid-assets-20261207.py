"""Create original, restrained startup-disk artwork and high-density alpha assets."""
from pathlib import Path
from datetime import datetime
import hashlib,json,math,os,struct
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter
R=Path(__file__).resolve().parent;L=R/'usb-liquid-ui-20261207';OUT=L/'stage/EFI/TribootLiquid';ART=L/'artwork'
def sha(b):return hashlib.sha256(b).hexdigest()
def put(p,b):
 p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 if p.read_bytes()!=b:raise RuntimeError('Asset readback differs')
def font(n,zh=False):return ImageFont.truetype('C:/Windows/Fonts/'+('msyh.ttc' if zh else 'segoeui.ttf'),n)
def text(im,xy,s,size,color=(244,246,253,235),zh=False):
 d=ImageDraw.Draw(im);f=font(size,zh);d.text(xy,s,font=f,fill=color,anchor='mt',stroke_width=0)
def wallpaper(w=1280,h=800):
 y,x=np.mgrid[0:h,0:w].astype(np.float32);x/=w;y/=h
 a=np.zeros((h,w,3),np.float32);a[:]=[13,20,32]
 def light(cx,cy,rx,ry,color,power=1):
  nonlocal a
  k=np.exp(-(((x-cx)/rx)**2+((y-cy)/ry)**2)*power)[...,None]
  a+=k*np.array(color,dtype=np.float32)
 light(.12,.0,.8,.7,[16,28,44]);light(.92,.85,.64,.75,[9,36,42]);light(.48,.64,.8,.48,[17,17,34])
 # Broad sculpted ribbons: reflective edges, dark folds, no texture or decoration.
 boundary=.86-.30*x+.11*np.sin(x*5.2+.5)
 dist=y-boundary
 k=np.exp(-((dist-.075)/.18)**2)[...,None]
 a=a*(1-k*.50)+k*np.array([37,73,103])
 edge=np.exp(-((dist+.002)/.011)**2)[...,None]
 a+=edge*np.array([25,46,66])
 boundary2=1.08-.32*x-.035*np.sin(x*6)
 d2=y-boundary2;k2=np.exp(-((d2-.03)/.16)**2)[...,None]
 a=a*(1-k2*.65)+k2*np.array([18,54,72]);a+=np.exp(-((d2)/.005)**2)[...,None]*[12,26,36]
 # Gentle vignette; source is smooth and is uniformly fitted by the EFI renderer.
 vign=np.clip(1-.20*((x-.5)**2+(y-.4)**2),.72,1)[...,None]
 return Image.fromarray(np.uint8(np.clip(a*vign,0,255))).convert('RGBA')
def glass():
 w,h=512,480;y,x=np.mgrid[0:h,0:w].astype(np.float32)
 # Rounded signed distance field, analytic high-density antialiasing.
 cx,cy=256,231;hx,hy=232,217;radius=66
 qx=np.abs(x-cx)-(hx-radius);qy=np.abs(y-cy)-(hy-radius)
 sdf=np.sqrt(np.maximum(qx,0)**2+np.maximum(qy,0)**2)+np.minimum(np.maximum(qx,qy),0)-radius
 inside=np.clip(.5-sdf,0,1);rim=np.exp(-(sdf/1.8)**2)
 halo=np.exp(-(np.maximum(sdf,0)/16)**2)*(1-inside)
 alpha=inside*(22+8*(1-y/h))+rim*(95+85*np.clip((.8-x/w-y/h*.35),0,1))+halo*9
 colors=np.zeros((h,w,4),np.float32);colors[:,:,:3]=[212,229,246];colors[:,:,3]=np.clip(alpha,0,235)
 # Slight cool refraction at the lower rim; no opaque slab.
 colors[:,:,0]-=np.clip(y/h-.5,0,1)*42
 im=Image.fromarray(np.uint8(colors));d=ImageDraw.Draw(im)
 # A small circular boot affordance, matching macOS startup-disk selection.
 d.ellipse((236,416,276,456),fill=(230,242,255,22),outline=(244,250,255,150),width=2)
 d.line((256,446,256,427),fill=(250,252,255,205),width=2)
 d.line((249,434,256,427,263,434),fill=(250,252,255,205),width=2)
 return im
def drive(symbol):
 # Silver startup disk with an inset OS emblem, drawn at native 2x density.
 im=Image.new('RGBA',(384,448));w,h=248,240;y,x=np.mgrid[:h,:w].astype(np.float32)
 t=y/h;rgb=np.zeros((h,w,4),np.uint8)
 for c,(lo,hi) in enumerate(zip((249,250,252),(163,175,189))):rgb[:,:,c]=lo+(hi-lo)*t
 rgb[:,:,3]=255;plate=Image.fromarray(rgb);mask=Image.new('L',(w,h));md=ImageDraw.Draw(mask);md.rounded_rectangle((1,1,w-2,h-2),radius=39,fill=255)
 shadow=Image.new('RGBA',im.size);sd=ImageDraw.Draw(shadow);sd.rounded_rectangle((70,63,314,301),radius=40,fill=(0,0,0,100));shadow=shadow.filter(ImageFilter.GaussianBlur(12));im.alpha_composite(shadow)
 im.paste(plate,(68,40),mask);d=ImageDraw.Draw(im);d.rounded_rectangle((69,41,314,278),39,outline=(255,255,255,215),width=3)
 d.line((87,251,297,251),fill=(112,126,145,105),width=2);d.ellipse((285,261,291,267),fill=(74,164,137,220))
 if symbol=='windows':
  # Clean four-pane engraving, visually consistent with the silver disk.
  for xx in (139,195):
   for yy in (104,160):d.rounded_rectangle((xx,yy,xx+48,yy+48),3,fill=(60,113,174,255))
 else:
  cx,cy,rad=192,152,62;d.ellipse((cx-rad,cy-rad,cx+rad,cy+rad),fill=(230,87,37,255))
  d.arc((cx-35,cy-35,cx+35,cy+35),22,338,fill=(255,255,255,255),width=11)
  for angle in (0,120,240):
   a=math.radians(angle);px=cx+math.cos(a)*40;py=cy+math.sin(a)*40
   d.ellipse((px-10,py-10,px+10,py+10),fill=(230,87,37,255));d.ellipse((px-7,py-7,px+7,py+7),fill=(255,255,255,255))
 return im
def mac_disk():
 im=Image.new('RGBA',(384,448));size=256;y,x=np.mgrid[:size,:size].astype(np.float32);x/=size;y/=size
 a=np.zeros((size,size,3),np.float32);a[:]=[34,101,185]
 for edge,width,color in ((.84-.8*x,.17,[139,209,245]),(.98-.8*x,.095,[222,240,249]),(1.16-.8*x,.11,[45,120,192]),(.35-.38*x,.13,[63,157,224])):
  k=np.exp(-((y-edge)/width)**2)[...,None];a=a*(1-k*.95)+k*.95*np.array(color)
 orb=Image.fromarray(np.uint8(np.clip(a,0,255))).convert('RGBA');mask=Image.new('L',(size,size));d=ImageDraw.Draw(mask);d.ellipse((2,2,size-3,size-3),fill=255)
 shadow=Image.new('RGBA',im.size);sd=ImageDraw.Draw(shadow);sd.ellipse((69,47,315,293),fill=(0,0,0,110));shadow=shadow.filter(ImageFilter.GaussianBlur(12));im.alpha_composite(shadow);im.paste(orb,(64,34),mask)
 d=ImageDraw.Draw(im);d.ellipse((66,36,317,287),outline=(240,248,255,230),width=4);d.arc((71,41,312,282),195,295,fill=(255,255,255,120),width=2)
 return im
def gear_tile():
 im=Image.new('RGBA',(384,448));d=ImageDraw.Draw(im);cx,cy=192,140
 for i in range(8):
  a=i*math.pi/4;bx=cx+math.cos(a)*69;by=cy+math.sin(a)*69;d.rounded_rectangle((bx-15,by-15,bx+15,by+15),8,fill=(221,232,246,170))
 d.ellipse((cx-66,cy-66,cx+66,cy+66),fill=(221,232,246,170));d.ellipse((cx-27,cy-27,cx+27,cy+27),fill=(24,40,57,255));text(im,(192,259),'工具',84,(223,232,245,180),True)
 return im
def rescue(label,symbol):
 im=Image.new('RGBA',(384,448));d=ImageDraw.Draw(im)
 d.rounded_rectangle((72,42,312,282),48,fill=(121,153,182,45),outline=(229,243,255,175),width=3)
 if symbol=='install':
  d.rounded_rectangle((128,101,256,213),12,outline=(234,246,255,235),width=5);d.line((151,157,232,157),fill=(234,246,255,235),width=5);d.line((192,119,192,195),fill=(234,246,255,235),width=5)
 elif symbol=='safe':
  pts=[(192,91),(248,111),(244,174),(225,203),(192,225),(159,203),(140,174),(136,111)];d.polygon(pts,fill=(199,226,243,170));d.line((161,155,184,179,226,134),fill=(35,67,83,255),width=7)
 else:
  d.rounded_rectangle((141,112,243,214),15,outline=(234,246,255,235),width=5)
  for n in range(4):
   q=153+n*26
   d.line((q,99,q,111),fill=(234,246,255,235),width=5);d.line((q,215,q,228),fill=(234,246,255,235),width=5);d.line((128,q-40,140,q-40),fill=(234,246,255,235),width=5);d.line((244,q-40,257,q-40),fill=(234,246,255,235),width=5)
 text(im,(192,348),label,38,(244,247,253,230),True);return im
def main():
 if (OUT/'assets.bin').exists():raise RuntimeError('Assets already exist; inspect before rebuilding')
 ART.mkdir(parents=True,exist_ok=True)
 bg=wallpaper();g=glass();atlas=Image.new('RGBA',(768,128))
 for n,c in enumerate('0123456789s↵'):text(atlas,(n*64+32,6),c,40,(237,245,255,190))
 tiles=[]
 for label,symbol in (('Windows','windows'),('macOS','macos'),('Ubuntu','ubuntu')):
  im=mac_disk() if symbol=='macos' else drive(symbol);text(im,(192,348),label,40);tiles.append(im)
 tiles+=[gear_tile(),rescue('安装 / 修复','install'),rescue('安全图形','safe'),rescue('UEFI 设置','firmware')]
 images=[(1,'wallpaper',bg),(2,'glass',g),(3,'digits',atlas)]+[(10+i,name,im) for i,(name,im) in enumerate(zip(('windows','macos','ubuntu','tools','install','safe','firmware'),tiles))]
 records=[];chunks=[];offset=16+20*len(images)
 for ident,name,im in images:
  im.save(ART/(name+'.png'));raw=im.convert('RGBA').tobytes();records.append((ident,im.width,im.height,offset,len(raw)));chunks.append(raw);offset+=len(raw)
 payload=b'TBUI0001'+struct.pack('<II',len(records),offset)+b''.join(struct.pack('<IIIII',*r) for r in records)+b''.join(chunks)
 put(OUT/'assets.bin',payload);env=b'# GRUB Environment Block\ntriboot_choice=none\n';put(OUT/'choice.env',env+b'#'*(1024-len(env)))
 cfg=(R/'usb-motion-ui-20261207/stage/boot/grub/grub.cfg').read_bytes().replace(b'TribootMotion',b'TribootLiquid')
 put(L/'stage/boot/grub/grub.cfg',cfg)
 # A reconstruction from the same actual artwork, explicitly not a firmware screenshot.
 preview=bg.copy();preview.alpha_composite(g.resize((256,240),Image.Resampling.LANCZOS),(272,268))
 for i in range(3):preview.alpha_composite(tiles[i].resize((192,224),Image.Resampling.LANCZOS),(304+240*i,276))
 preview.alpha_composite(tiles[3].resize((64,74),Image.Resampling.LANCZOS),(608,623));preview.save(ART/'layout-preview-1280x800.png')
 user=Path('C:/Users/Administrator/.dsh/attachments/v1/objects/b8/b8d33b5352b536e632aff7d88156a3cc18693bedea1149521616d45578a36dc0')
 if user.is_file():put(L/'user-reference.jpg',user.read_bytes())
 record={'builtAt':datetime.now().astimezone().isoformat(),'status':'ARTWORK_STAGED_NOT_NATIVE_VERIFIED_NOT_DEPLOYED','design':'Minimal horizontal startup disks; no left copy; thin translucent glass; original subdued blue wallpaper; high-density labels','assetSHA256':sha(payload),'assetBytes':len(payload),'assetRecords':[dict(zip(('id','width','height','offset','bytes'),r)) for r in records],'wrapperSHA256':sha(cfg),'priorPhysicalFeedback':{'blackBlocksGone':True,'lowFrameRate':True,'wrongRatioResolution':True,'visualDesignRejected':True},'previewIsReconstruction':True,'physicalUEFITest':False,'USBWritten':False}
 put(L/'artwork-staging.json',(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode());print(json.dumps(record,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
