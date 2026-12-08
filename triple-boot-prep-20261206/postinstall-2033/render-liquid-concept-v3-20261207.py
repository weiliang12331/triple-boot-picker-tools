"""Review-only v3: ring-shaped liquid glass focus, others subdued.
Does not alter the staged EFI, USB, OpenCore, NVRAM, or firmware order.
"""
from pathlib import Path
from datetime import datetime
import runpy, math, json, hashlib
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
R=Path(__file__).resolve().parent;L=R/'usb-liquid-ui-20261207';D=L/'concept-dark-20261207';V=runpy.run_path(str(R/'render-liquid-concept-v2-20261207.py'));BASE=V['BASE']
OUT=D/'Liquid-Glass-Ring-Focus-v3-2560x1600.png';W,H=2560,1600

def dim_layer(art,cx,cy,kind,alpha):
    lay=Image.new('RGBA',(W,H))
    V['orb'](lay,art,cx,cy,kind,False)
    lay.putalpha(lay.getchannel('A').point(lambda a:int(a*alpha)))
    return lay

def liquid_focus_ring(im,cx,cy):
    # A translucent circular lens halo and two polished meniscus edges.
    n=360;y,x=np.mgrid[:n,:n].astype(np.float32);x-=n/2;y-=n/2
    radius=np.hypot(x,y);angle=np.arctan2(y,x)
    halo=np.exp(-((radius-148)/11)**2)*.18
    ring=np.exp(-((radius-143.0)/1.65)**2)
    inner=np.exp(-((radius-137.5)/1.2)**2)
    # Directional Fresnel: cool top/left glint, softer lower/right caustic.
    highlight=np.clip(.28+.58*np.maximum(-np.cos(angle+math.pi/4),0)+.34*np.maximum(np.cos(angle+math.pi/4),0),0,1)
    rgba=np.zeros((n,n,4),np.uint8)
    rgba[:,:,:3]=np.stack((np.full((n,n),191),np.full((n,n),222),np.full((n,n),255)),axis=2)
    rgba[:,:,3]=np.uint8(np.clip(halo*255,0,255))
    im.alpha_composite(Image.fromarray(rgba),(cx-n//2,cy-n//2))
    edge=Image.new('RGBA',(n,n));ed=np.zeros((n,n,4),np.uint8)
    color=np.stack((np.full((n,n),232),np.full((n,n),244),np.full((n,n),255)),axis=2)
    ed[:,:,:3]=color;ed[:,:,3]=np.uint8(np.clip(ring*highlight*236,0,255));edge.alpha_composite(Image.fromarray(ed))
    glow=edge.filter(ImageFilter.GaussianBlur(7));glow.putalpha(glow.getchannel('A').point(lambda a:int(a*.23)))
    im.alpha_composite(glow,(cx-n//2,cy-n//2));im.alpha_composite(edge,(cx-n//2,cy-n//2))
    # Fine inner glass lip, with a short brighter liquid highlight arc.
    lip=Image.new('RGBA',(n,n));ld=ImageDraw.Draw(lip)
    ld.ellipse((n/2-137.5,n/2-137.5,n/2+137.5,n/2+137.5),outline=(188,218,246,92),width=1)
    ld.arc((n/2-143,n/2-143,n/2+143,n/2+143),198,292,fill=(248,252,255,205),width=2)
    ld.arc((n/2-143,n/2-143,n/2+143,n/2+143),18,76,fill=(143,187,229,142),width=2)
    im.alpha_composite(lip,(cx-n//2,cy-n//2))

def main():
    if OUT.exists():raise RuntimeError('Refuse to overwrite an earlier render')
    im=V['background']()
    with Image.open('C:/Windows/Web/Wallpaper/Windows/img19.jpg') as win:win=win.copy()
    with Image.open(D/'macos-sequoia-source.jpg') as mac:mac=mac.copy()
    ubuntu=BASE['ubuntu_art'](768)
    im.alpha_composite(dim_layer(win,800,720,'windows',.34))
    im.alpha_composite(dim_layer(ubuntu,1760,720,'ubuntu',.34))
    # Selected cover stays crisp and bright; the glass ring wraps its circular edge.
    V['orb'](im,mac,1280,720,'apple',True)
    liquid_focus_ring(im,1280,720)
    text_layer=Image.new('RGBA',im.size)
    f=ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf',33)
    for x,name,alpha in ((800,'Windows',105),(1280,'macOS',249),(1760,'Ubuntu',105)):
        ImageDraw.Draw(text_layer).text((x,884),name,font=f,fill=(224,231,242,alpha),anchor='mt')
    im.alpha_composite(text_layer)
    BASE['arrow'](im,1280,962)
    BASE['footer'](im)
    im.convert('RGB').save(OUT,optimize=True)
    record={'createdAt':datetime.now().astimezone().isoformat(),'status':'VISUAL_CONCEPT_AWAITING_USER_CONFIRMATION','renderOnly':True,'firmwareScreenshot':False,'USBWritten':False,'internalEFIWritten':False,'OpenCoreChanged':False,'width':W,'height':H,'output':str(OUT),'SHA256':hashlib.sha256(OUT.read_bytes()).hexdigest(),'selection':'Circular glass meniscus ring around selected macOS cover; removed rectangular selection card','unselectedAppearance':'Windows and Ubuntu covers at 34 percent opacity, labels at 41 percent opacity','macOSPathChangeImplemented':False,'note':'Static visual review only. Motion and macOS boot behavior are separate implementation/validation steps.'}
    (D/'render-review-v3.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(record,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
