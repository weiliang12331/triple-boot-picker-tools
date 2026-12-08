"""Review-only render with system logos and a more legible glass lens.
No EFI build, USB access, stage changes or deployment.
"""
from pathlib import Path
from datetime import datetime
import runpy, math, re, json, hashlib
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

R=Path(__file__).resolve().parent
BASE=runpy.run_path(str(R/'render-liquid-concept-20261207.py'))
D=R/'usb-liquid-ui-20261207/concept-dark-20261207'
OUT=D/'Liquid-Glass-Dark-Logos-v2-2560x1600.png'
W,H=2560,1600
APPLE='M12.152 6.896c-.948 0-2.415-1.078-3.96-1.04-2.04.027-3.91 1.183-4.961 3.014-2.117 3.675-.546 9.103 1.519 12.09 1.013 1.454 2.208 3.09 3.792 3.039 1.52-.065 2.09-.987 3.935-.987 1.831 0 2.35.987 3.96.948 1.637-.026 2.676-1.48 3.676-2.948 1.156-1.688 1.636-3.325 1.662-3.415-.039-.013-3.182-1.221-3.22-4.857-.026-3.04 2.48-4.494 2.597-4.559-1.429-2.09-3.623-2.324-4.39-2.376-2-.156-3.675 1.09-4.61 1.09zM15.53 3.83c.843-1.012 1.4-2.427 1.245-3.83-1.207.052-2.662.805-3.532 1.818-.78.896-1.454 2.338-1.273 3.714 1.338.104 2.715-.688 3.559-1.701'
UBUNTU='M17.61.455a3.41 3.41 0 0 0-3.41 3.41 3.41 3.41 0 0 0 3.41 3.41 3.41 3.41 0 0 0 3.41-3.41 3.41 3.41 0 0 0-3.41-3.41zM12.92.8C8.923.777 5.137 2.941 3.148 6.451a4.5 4.5 0 0 1 .26-.007 4.92 4.92 0 0 1 2.585.737A8.316 8.316 0 0 1 12.688 3.6 4.944 4.944 0 0 1 13.723.834 11.008 11.008 0 0 0 12.92.8zm9.226 4.994a4.915 4.915 0 0 1-1.918 2.246 8.36 8.36 0 0 1-.273 8.303 4.89 4.89 0 0 1 1.632 2.54 11.156 11.156 0 0 0 .559-13.089zM3.41 7.932A3.41 3.41 0 0 0 0 11.342a3.41 3.41 0 0 0 3.41 3.409 3.41 3.41 0 0 0 3.41-3.41 3.41 3.41 0 0 0-3.41-3.41zm2.027 7.866a4.908 4.908 0 0 1-2.915.358 11.1 11.1 0 0 0 7.991 6.698 11.234 11.234 0 0 0 2.422.249 4.879 4.879 0 0 1-.999-2.85 8.484 8.484 0 0 1-.836-.136 8.304 8.304 0 0 1-5.663-4.32zm11.405.928a3.41 3.41 0 0 0-3.41 3.41 3.41 3.41 0 0 0 3.41 3.41 3.41 3.41 0 0 0 3.41-3.41 3.41 3.41 0 0 0-3.41-3.41z'


def vector_mask(path,n):
    """Rasterize the sourced M/L/C/A/Z logo outlines with supersampling."""
    tokens=re.findall(r'[a-zA-Z]|[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:[eE][-+]?\d+)?',path)
    im=Image.new('L',(n*4,n*4));draw=ImageDraw.Draw(im)
    points=[];pos=np.array([0.,0.]);start=pos.copy();cmd=None;i=0;scale=n*4/24
    def flush():
        if len(points)>2:draw.polygon([(float(p[0]*scale),float(p[1]*scale)) for p in points],fill=255)
    while i<len(tokens):
        if tokens[i].isalpha():
            cmd=tokens[i];i+=1
            if cmd.upper()=='Z':
                flush();points=[];pos=start.copy();continue
        upper=cmd.upper();relative=cmd.islower()
        count={'M':2,'L':2,'C':6,'A':7}[upper]
        vals=list(map(float,tokens[i:i+count]));i+=count
        if upper in ('M','L'):
            p=np.array(vals)+(pos if relative else 0)
            if upper=='M':
                flush();points=[];start=p.copy();cmd='l' if relative else 'L'
            pos=p;points.append(pos.copy())
        elif upper=='C':
            p1,p2,p3=np.array(vals).reshape(3,2)+(pos if relative else 0)
            for t in np.linspace(0,1,25)[1:]:
                points.append((1-t)**3*pos+3*(1-t)**2*t*p1+3*(1-t)*t*t*p2+t**3*p3)
            pos=p3
        elif upper=='A':
            rx,ry,rot,large,sweep,ex,ey=vals
            target=np.array([ex,ey])+(pos if relative else 0)
            phi=math.radians(rot);co,si=math.cos(phi),math.sin(phi)
            transform=np.array([[co,si],[-si,co]])
            mid=transform@((pos-target)/2)
            rx,ry=abs(rx),abs(ry)
            lam=(mid[0]/rx)**2+(mid[1]/ry)**2
            if lam>1:rx*=math.sqrt(lam);ry*=math.sqrt(lam)
            numerator=max(0.,rx*rx*ry*ry-rx*rx*mid[1]**2-ry*ry*mid[0]**2)
            denom=rx*rx*mid[1]**2+ry*ry*mid[0]**2
            factor=(-1 if bool(large)==bool(sweep) else 1)*math.sqrt(numerator/max(denom,1e-12))
            cp=factor*np.array([rx*mid[1]/ry,-ry*mid[0]/rx])
            center=transform.T@cp+(pos+target)/2
            u=(mid-cp)/[rx,ry];v=(-mid-cp)/[rx,ry]
            a0=math.atan2(u[1],u[0]);delta=math.atan2(u[0]*v[1]-u[1]*v[0],float(u@v))
            if not sweep and delta>0:delta-=2*math.pi
            if sweep and delta<0:delta+=2*math.pi
            for a in np.linspace(a0,a0+delta,max(8,int(abs(delta)*18)))[1:]:
                points.append(transform.T@np.array([rx*math.cos(a),ry*math.sin(a)])+center)
            pos=target
    flush()
    return im.resize((n,n),Image.Resampling.LANCZOS)


def background():
    y,x=np.mgrid[:H,:W].astype(np.float32);x/=W;y/=H
    a=np.zeros((H,W,3),np.float32);a[:]=[7,9,13]
    a+=np.exp(-(((x-.5)/.46)**2+((y-.48)/.46)**2)*2)[...,None]*[6,8,12]
    boundary=.49+.046*np.sin(x*6.2)+.015*np.sin(x*12)
    dist=y-boundary
    a+=np.exp(-((dist-.024)/.043)**2)[...,None]*[4,6,9]
    a+=np.exp(-((dist)/.0025)**2)[...,None]*[8,11,16]
    a+=np.exp(-((dist+.016)/.003)**2)[...,None]*[3,4,6]
    lower=y-(.91-.22*x)
    a+=np.exp(-((lower)/.085)**2)[...,None]*[3,4,6]
    return Image.fromarray(np.uint8(np.clip(a,0,255))).convert('RGBA')


def sample_bilinear(rgb,x,y):
    x=np.clip(x,0,W-1.001);y=np.clip(y,0,H-1.001)
    x0=x.astype(np.int32);y0=y.astype(np.int32)
    fx=(x-x0)[...,None];fy=(y-y0)[...,None]
    return ((rgb[y0,x0]*(1-fx)+rgb[y0,x0+1]*fx)*(1-fy)+
            (rgb[y0+1,x0]*(1-fx)+rgb[y0+1,x0+1]*fx)*fy)


def glass(im,box):
    left,top,right,bottom=box;w=right-left;h=bottom-top
    y,x=np.mgrid[:h,:w].astype(np.float32);cx=(w-1)/2;cy=(h-1)/2;radius=70
    qx=np.abs(x-cx)-(cx-radius-2);qy=np.abs(y-cy)-(cy-radius-2)
    sdf=np.sqrt(np.maximum(qx,0)**2+np.maximum(qy,0)**2)+np.minimum(np.maximum(qx,qy),0)-radius
    alpha=np.clip(.5-sdf,0,1);depth=np.maximum(-sdf,0)
    shadow=Image.new('RGBA',im.size)
    ImageDraw.Draw(shadow).rounded_rectangle((left+3,top+17,right+3,bottom+17),radius,fill=(0,0,0,125))
    im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(25)))
    raw=np.asarray(im.convert('RGB'),dtype=np.float32)
    blur=np.asarray(im.convert('RGB').filter(ImageFilter.GaussianBlur(5)),dtype=np.float32)
    gy,gx=np.gradient(sdf);length=np.maximum(np.hypot(gx,gy),.0001);gx/=length;gy/=length
    curvature=np.exp(-((depth-8)/12)**2)
    sx=left+cx+(x-cx)*.982+gx*curvature*19
    sy=top+cy+(y-cy)*.982+gy*curvature*19
    body=sample_bilinear(raw,sx,sy)*.81+sample_bilinear(blur,sx,sy)*.19
    sheen=np.exp(-(((x-w*.12)/(w*.9))**2+((y-h*.05)/(h*.75))**2)*2)
    tint=(.034+.034*sheen)[...,None]
    body=body*(1-tint)+np.array([186,198,215])*tint
    # A restrained blue-violet reflection from the cover on the clear material.
    reflection=np.exp(-(((x-cx)/(w*.34))**2+((y-h*.47)/(h*.30))**2)*2)
    body+=reflection[...,None]*[2,5,11]
    body*=1-(np.exp(-((depth-7)/3.5)**2)*.19)[...,None]
    lighting=np.clip(.20+.61*np.maximum(-gx*.58-gy*.82,0)+.28*np.maximum(gx*.6+gy*.8,0),0,1)
    # Narrow exterior highlight plus a broad inner meniscus make curved thickness visible.
    rim=np.exp(-((sdf+1)/1.05)**2)*lighting*.81
    body=body*(1-rim[...,None])+np.array([224,237,252])*rim[...,None]
    inner=np.exp(-((depth-4.4)/1.8)**2)*lighting*.20
    body+=inner[...,None]*[105,125,148]
    caustic=np.exp(-((depth-14)/4.7)**2)*np.maximum(gx*.75+gy*.55,0)
    body+=caustic[...,None]*[8,11,16]
    patch=np.zeros((h,w,4),np.uint8)
    patch[:,:,:3]=np.uint8(np.clip(body,0,255));patch[:,:,3]=np.uint8(alpha*255)
    im.alpha_composite(Image.fromarray(patch),(left,top))


def logo(im,kind,cx,cy):
    n=86 if kind!='windows' else 78
    if kind=='windows':
        mask=Image.new('L',(n*4,n*4));d=ImageDraw.Draw(mask);gap=12;half=(n*4-gap)//2
        for xx in (0,half+gap):
            for yy in (0,half+gap):d.rectangle((xx,yy,xx+half-1,yy+half-1),fill=255)
        mask=mask.resize((n,n),Image.Resampling.LANCZOS)
    else:mask=vector_mask(APPLE if kind=='apple' else UBUNTU,n)
    overlay=Image.new('RGBA',im.size);shadow=Image.new('RGBA',(n+28,n+28),(0,0,0,0))
    shadow.putalpha(ImageOps.expand(mask,14).filter(ImageFilter.GaussianBlur(4)).point(lambda a:int(a*.55)))
    overlay.alpha_composite(shadow,(cx-n//2-14,cy-n//2-11))
    y,x=np.mgrid[:n,:n].astype(np.float32);t=y/max(1,n-1)
    color=np.zeros((n,n,4),np.uint8)
    for j,(a,b) in enumerate(zip([252,254,255],[214,226,241])):color[:,:,j]=np.uint8(a*(1-t)+b*t)
    color[:,:,3]=np.asarray(mask)
    overlay.alpha_composite(Image.fromarray(color),(cx-n//2,cy-n//2));im.alpha_composite(overlay)


def orb(im,art,cx,cy,kind,selected=False):
    BASE['orb'](im,art,cx,cy,n=256,selected=selected)
    # Delicate curved edge reflection on each round cover, below the logo.
    n=256;y,x=np.mgrid[:n,:n].astype(np.float32);dx=(x-127.5)/127.5;dy=(y-127.5)/127.5
    dist=np.sqrt(dx*dx+dy*dy);angle=np.arctan2(dy,dx)
    glint=np.exp(-((dist-.967)/.008)**2)*np.exp(-((angle+2.15)/.64)**2)*.62
    a=np.zeros((n,n,4),np.uint8);a[:,:,:3]=[227,241,255];a[:,:,3]=np.uint8(glint*255)
    im.alpha_composite(Image.fromarray(a),(cx-128,cy-128));logo(im,kind,cx,cy)


def main():
    if OUT.exists():raise RuntimeError('Use a new version path; do not overwrite an earlier render.')
    im=background();glass(im,(1070,548,1490,1024))
    with Image.open('C:/Windows/Web/Wallpaper/Windows/img19.jpg') as win:orb(im,win,800,720,'windows')
    with Image.open(D/'macos-sequoia-source.jpg') as mac:orb(im,mac,1280,720,'apple',True)
    orb(im,BASE['ubuntu_art'](768),1760,720,'ubuntu')
    for x,name in ((800,'Windows'),(1280,'macOS'),(1760,'Ubuntu')):BASE['label'](im,x,882,name,x==1280)
    BASE['arrow'](im,1280,975);BASE['footer'](im)
    im.convert('RGB').save(OUT,optimize=True)
    record={'createdAt':datetime.now().astimezone().isoformat(),'status':'VISUAL_CONCEPT_AWAITING_USER_CONFIRMATION','renderOnly':True,'firmwareScreenshot':False,'USBWritten':False,'nativeImplementationApproved':False,'width':W,'height':H,'output':str(OUT),'SHA256':hashlib.sha256(OUT.read_bytes()).hexdigest(),'changes':['System logos inside matching circular covers','Bilinear background refraction through curved glass edges','Visible graphite ribbon distortion','Directional meniscus highlight and inner caustic','Subtle blue-violet cover reflection'],'logoSources':{'apple':'https://cdn.jsdelivr.net/npm/simple-icons@v11/icons/apple.svg','ubuntu':'https://cdn.jsdelivr.net/npm/simple-icons@v11/icons/ubuntu.svg','windows':'Geometric four-pane Windows mark'},'wallpaperSource':'See the original render-review.json in this directory','animationImplemented':False}
    (D/'render-review-v2.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(record,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
