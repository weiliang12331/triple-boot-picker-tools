"""Add a FirPE rescue carousel tile to the unpublished Ring package only.
This never opens or writes a physical device; old staged bundle is archived first.
"""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,struct
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter
R=Path(__file__).resolve().parent;Q=R/'usb-ring-ui-20261207';ART=Q/'artwork';ST=Q/'stage/EFI/TribootRing'
OLD_ASSET_SHA='e5d4c5ccb78ba10c0a6207a9df23f4a9a71ef05b64bf8e33b0bf70ab8757c24a'
RING_RENDER_SHA='7940c2686934b27a92ff72143a4cd2f6eccd23d10b27da079be8a9b48efa9f59'
def sha(b):return hashlib.sha256(b).hexdigest()
def fsync_write(p,data):
    with p.open('xb') as f:
        if f.write(data)!=len(data):raise RuntimeError('Short write '+str(p))
        f.flush();os.fsync(f.fileno())
    if p.read_bytes()!=data:raise RuntimeError('Readback differs '+str(p))
def tile():
    im=Image.new('RGBA',(384,448));d=ImageDraw.Draw(im);cx,cy=192,168
    d.ellipse((64,40,320,296),fill=(23,36,54,235),outline=(169,190,213,165),width=3)
    # A quiet repair-kit/boot volume mark, distinct from the Windows system logo.
    d.rounded_rectangle((123,97,261,239),22,outline=(222,235,249,225),width=5)
    d.rounded_rectangle((138,113,246,223),13,fill=(126,166,208,38),outline=(198,219,243,150),width=2)
    f=ImageFont.truetype('C:/Windows/Fonts/segoeuib.ttf',49)
    d.text((192,143),'PE',font=f,fill=(242,247,253,248),anchor='mm')
    # Small up-chevron denotes boot/rescue without a bulky labeled panel.
    d.line((192,214,192,235),fill=(196,223,250,235),width=4)
    d.line((184,222,192,214,200,222),fill=(196,223,250,235),width=4)
    name=ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf',29)
    d.text((192,330),'FirPE',font=name,fill=(234,241,252,245),anchor='mt')
    return im

def main():
    out=ST/'assets.bin';meta=Q/'artwork-staging.json';old=out.read_bytes()
    if sha(old)!=OLD_ASSET_SHA:raise RuntimeError('Expected pre-FirPE Ring asset hash differs')
    record=json.loads(meta.read_text('utf-8-sig'))
    if record.get('assetSHA256')!=OLD_ASSET_SHA or record.get('confirmedRenderSHA256')!=RING_RENDER_SHA:raise RuntimeError('Ring approval binding differs')
    if 'FirPE' in record.get('addedBootEntries',[]):raise RuntimeError('FirPE asset already integrated')
    magic=old[:8];count,total=struct.unpack_from('<II',old,8)
    if magic!=b'TBUI0001' or count!=10 or total!=len(old):raise RuntimeError('Ring asset contract changed')
    rows=[list(struct.unpack_from('<IIIII',old,16+i*20)) for i in range(count)]
    row=next(x for x in rows if x[0]==16)
    if row[1:3]!=[384,448] or row[4]!=384*448*4:raise RuntimeError('Existing rescue tile schema differs')
    if row[3]+row[4]>len(old):raise RuntimeError('Asset record out of bounds')
    im=tile();data=im.tobytes()
    if len(data)!=row[4]:raise RuntimeError('FirPE tile dimensions differ')
    firpe_png=ART/'firpe.png';png_tmp=ART/'firpe.pending.png'
    if firpe_png.exists() or png_tmp.exists():raise RuntimeError('Existing FirPE design files; inspect, do not overwrite')
    ART.mkdir(parents=True,exist_ok=True);im.save(png_tmp);os.replace(png_tmp,firpe_png)
    payload=bytearray(old);payload[row[3]:row[3]+row[4]]=data
    new=bytes(payload);new_sha=sha(new)
    history=Q/'history/pre-firpe-assets';history.mkdir(parents=True,exist_ok=False)
    fsync_write(history/'assets.bin',old);fsync_write(history/'artwork-staging.json',meta.read_bytes())
    temp=ST/'assets.firpe.pending'
    if temp.exists():raise RuntimeError('Pending stage exists; inspect first')
    fsync_write(temp,new)
    if sha(out.read_bytes())!=OLD_ASSET_SHA:raise RuntimeError('Stage asset changed concurrently')
    os.replace(temp,out)
    if out.read_bytes()!=new:raise RuntimeError('Updated Ring asset readback differs')
    record.update(status='RING_AND_FIRPE_ARTWORK_STAGED_NOT_RUNTIME_VERIFIED',assetSHA256=new_sha,assetBytes=len(new),firpeTileSHA256=sha(data),previousAssetSHA256=OLD_ASSET_SHA,previousArtworkBackup=str(history),addedBootEntries=['FirPE'])
    meta_temp=Q/'artwork-staging.firpe.pending.json';fsync_write(meta_temp,(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode());os.replace(meta_temp,meta)
    print(json.dumps({'status':record['status'],'assetSHA256':new_sha,'previousAssetSHA256':OLD_ASSET_SHA,'tileSHA256':sha(data),'backup':str(history),'USBWritten':False,'physicalTested':False},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
