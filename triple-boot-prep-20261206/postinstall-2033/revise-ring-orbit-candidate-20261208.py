"""Revise only the separately created, undeployed preview candidate."""
from pathlib import Path
import hashlib
R=Path(__file__).resolve().parent
Q=R/'usb-ring-orbit-preview-20261208'
p=Q/'src/picker.c'
text=p.read_text('utf-8')
if hashlib.sha256(p.read_bytes()).hexdigest()!='e42fb01a84ccea8f288cabd784bd3388a57bbba3d56700acfd2707a64ee02224':raise RuntimeError('Candidate has already changed; do not replay')
def replace(old,new):
    global text
    if text.count(old)!=1:raise RuntimeError('Expected unique source match: '+old[:80])
    text=text.replace(old,new,1)
replace('#include "motion.h"','#include "motion.h"\n#include "orbit_table.h"')
replace('#define TINT_LEVELS 32U','#define ORBIT_X_LIMIT 4096U')
replace('    SURFACE Tint[2][TILE_COUNT][TINT_LEVELS];\n    TILE_ROW *TileRows[2][TILE_COUNT];','    UINT32 OrbitXIndex[ORBIT_X_LIMIT], OrbitXWeight[ORBIT_X_LIMIT];\n    PIXEL OrbitSpan[ORBIT_X_LIMIT];')
replace('    /* Full non-clipping envelope: fade copies reach |dx|<360 and each tile extends96px; keep 1px rounding margin. */\n    a->Row=logical_rect(a,183,275,914,226);','    /* Three unique sprites orbit within a conservative whole-row envelope. */\n    a->Row=logical_rect(a,250,250,780,252);')
start=text.index('/* Startup alpha bounds are exact after scaling, one sparse span per row.')
end=text.index('static EFI_STATUS build_caches(APP *a)',start)
text=text[:start]+'''/* No periodic duplicate sprites or cached brightness phases. Each icon has
 * one continuous angle; depth controls perspective, luminance and draw order. */
static INT64 periodic(INT64 value)
{
    const INT64 period=(INT64)CAROUSEL_PERIOD*FP;
    value%=period; if(value<0) value+=period;
    return value;
}
static INT32 orbit_sin(INT64 position)
{
    const INT64 period=(INT64)CAROUSEL_PERIOD*FP;
    INT64 phase=periodic(position)*1024;
    UINT32 index=(UINT32)(phase/period);
    INT64 remainder=phase%period;
    return orbit_sine[index]+(INT32)((INT64)(orbit_sine[index+1]-orbit_sine[index])*remainder/period);
}
static INT32 orbit_cos(INT64 position)
{ return orbit_sin(position+(INT64)CAROUSEL_PERIOD*FP/4); }
static UINT32 pixel_lerp(UINT32 p,UINT32 q,UINT32 weight)
{
    UINT32 inverse=256-weight;
    UINT32 rb=(((p&0x00ff00ffU)*inverse+(q&0x00ff00ffU)*weight)>>8)&0x00ff00ffU;
    UINT32 ag=(( ((p>>8)&0x00ff00ffU)*inverse+((q>>8)&0x00ff00ffU)*weight))&0xff00ff00U;
    return rb|ag;
}
static UINT32 shade_pixel_bits(UINT32 bits,UINT32 luminance)
{
    UINT32 rb=(((bits&0x00ff00ffU)*luminance+0x00800080U)>>8)&0x00ff00ffU;
    UINT32 green=(((bits&0x0000ff00U)*luminance+0x00008000U)>>8)&0x0000ff00U;
    return (bits&0xff000000U)|rb|green;
}
static void orbit_composite(APP *a,UINT32 page,UINT32 index,INT32 cx,INT32 cy,
                            INT32 width,INT32 height,UINT32 luminance,RECT clip)
{
    const SURFACE *tile=&a->CarouselTile[page][index];
    INT32 x=cx-width/2,y=cy-(INT32)((INT64)height*84/224);
    RECT box={x,y,width,height},bounds={0,0,(INT32)a->Frame.Width,(INT32)a->Frame.Height};
    RECT r=intersection(intersection(box,clip),bounds);
    INT32 xx,yy;
    if(!nonempty(r) || width<=0 || height<=0 || (UINT32)width>ORBIT_X_LIMIT) return;
    for(xx=r.X;xx<r.X+r.W;++xx) {
        INT64 sample=((INT64)(2*(xx-x)+1)*tile->Width*FP/(2*width))-FP/2;
        UINT32 offset=(UINT32)(xx-r.X),ix;
        if(sample<0) sample=0;
        ix=(UINT32)(sample/FP); if(ix>=tile->Width) ix=tile->Width-1;
        a->OrbitXIndex[offset]=ix; a->OrbitXWeight[offset]=(UINT32)(sample&65535)>>8;
    }
    for(yy=r.Y;yy<r.Y+r.H;++yy) {
        INT64 sample=((INT64)(2*(yy-y)+1)*tile->Height*FP/(2*height))-FP/2;
        UINT32 iy,fy;
        const UINT32 *upper,*lower;
        PIXEL *destination=a->Frame.Pixels+(UINTN)yy*a->Frame.Width+r.X;
        if(sample<0) sample=0;
        iy=(UINT32)(sample/FP); if(iy>=tile->Height) iy=tile->Height-1;
        fy=(UINT32)(sample&65535)>>8;
        upper=(const UINT32 *)(tile->Pixels+(UINTN)iy*tile->Width);
        lower=(const UINT32 *)(tile->Pixels+(UINTN)(iy+1<tile->Height?iy+1:iy)*tile->Width);
        for(xx=0;xx<r.W;++xx) {
            UINT32 ix=a->OrbitXIndex[xx],next=ix+1<tile->Width?ix+1:ix;
            UINT32 top=pixel_lerp(upper[ix],upper[next],a->OrbitXWeight[xx]);
            UINT32 bottom=pixel_lerp(lower[ix],lower[next],a->OrbitXWeight[xx]);
            UINT32 bits=pixel_lerp(top,bottom,fy);
            bits=shade_pixel_bits(bits,luminance);
            __builtin_memcpy(a->OrbitSpan+xx,&bits,4);
        }
        blend_span(destination,a->OrbitSpan,(UINTN)r.W,255);
    }
}
static UINT64 read_tsc(void);
''' +text[end:]
replace('    composite(&a->Background,&a->Glass,a->RingRect.X,a->RingRect.Y,255,full);','    /* Keep the fixed ring as a foreground overlay so rear icons pass behind it. */\n    (void)full;')
replace('        status=index_tile_rows(a,page,i);\n        if(EFI_ERROR(status)) return status;\n        status=build_tints(a,page,i);\n        if(EFI_ERROR(status)) return status;','        a->CacheBytes+=(UINTN)a->CarouselTile[page][i].Width*a->CarouselTile[page][i].Height*4;')
start=text.index('static INT32 carousel_center(APP *a,INT64 dx)')
end=text.index('static void draw_counter(APP *a,INT32 seconds,RECT clip)',start)
text=text[:start]+'''typedef struct { UINT32 Index, Luminance; INT32 Depth, X, Y, W, H; } ORBIT_ITEM;
static ORBIT_ITEM orbit_item(APP *a,UINT32 index,INT64 offset)
{
    INT64 angle=(INT64)index*CAROUSEL_SPACING*FP-offset;
    INT32 sine=orbit_sin(angle),cosine=orbit_cos(angle);
    INT64 depth=((INT64)cosine+FP)/2;
    INT64 size=44564+depth*20972/FP; /* 68% behind, 100% in front */
    INT64 face=47186+(INT64)(cosine<0?-cosine:cosine)*18350/FP;
    ORBIT_ITEM item;
    item.Index=index; item.Depth=cosine;
    item.X=screen_x(a,640)+(INT32)((INT64)sine*18161869/FP*a->Scale/(FP*FP));
    item.Y=screen_y(a,360)-(INT32)((FP-depth)*28*a->Scale/(FP*FP));
    item.W=maximum(1,(INT32)((INT64)scaled(a,192)*size/FP*face/FP));
    item.H=maximum(1,(INT32)((INT64)scaled(a,224)*size/FP));
    /* 30% at rear -> 100% at centre; continuous cosine, no 32-level jumps. */
    item.Luminance=77U+(UINT32)(depth*179/FP);
    return item;
}
static void draw_region(APP *a,RECT clip)
{
    INT64 offset=periodic(active_motion(a)->Current);
    ORBIT_ITEM items[TILE_COUNT],swap;
    UINT32 i,j;
    RECT row=intersection(a->Row,clip);
    copy_rect(&a->Frame,&a->Background,clip);
    for(i=0;i<TILE_COUNT;++i) items[i]=orbit_item(a,i,offset);
    /* Stable far-to-near composition. Back icons never duplicate at wrap. */
    for(i=1;i<TILE_COUNT;++i) for(j=i;j>0 && items[j-1].Depth>items[j].Depth;--j) {
        swap=items[j-1]; items[j-1]=items[j]; items[j]=swap;
    }
    if(nonempty(row)) for(i=0;i<TILE_COUNT;++i) {
        ORBIT_ITEM *item=items+i;
        orbit_composite(a,a->Tools?1:0,item->Index,item->X,item->Y,item->W,item->H,item->Luminance,row);
    }
    composite(&a->Frame,&a->Glass,a->RingRect.X,a->RingRect.Y,255,clip);
    composite(&a->Frame,&a->MiniGlass,a->MiniRect.X,a->MiniRect.Y,(UINT32)(a->ToolWeight.Current*255/FP),clip);
    composite(&a->Frame,&a->Tool,a->ToolRect.X,a->ToolRect.Y,a->Tools?80:255,clip);
}
static INT32 selected_center(APP *a)
{ return orbit_item(a,a->Selection%3,periodic(active_motion(a)->Current)).X; }
''' +text[end:]
replace('            dirty_add(a,&dirty,a->CircleBand); dirty_add(a,&dirty,a->LabelBand);','            dirty_add(a,&dirty,a->Row);')
replace('            UINT32 level;\n            status=free_surface(a,&a->CarouselTile[i][j],status);\n            for(level=0;level<TINT_LEVELS;++level) status=free_surface(a,&a->Tint[i][j][level],status);\n            if(a->TileRows[i][j]) status=keep_error(status,app_free(a,a->TileRows[i][j]));','            status=free_surface(a,&a->CarouselTile[i][j],status);')
p.write_text(text,encoding='utf-8')
# Slower, smooth-in/out travel makes the full side-to-side path visible.
m=Q/'src/motion.h'
s=m.read_text('utf-8').replace('#define TBUI_ANIMATION_US 200000ULL','#define TBUI_ANIMATION_US 420000ULL')
s=s.replace('    ease = (UINT64)TBUI_FP_ONE - inverse_cubed; /* cubic ease-out */','    ease = t*t/(UINT64)TBUI_FP_ONE;\n    ease = ease*(3*(UINT64)TBUI_FP_ONE-2*t)/(UINT64)TBUI_FP_ONE; /* smoothstep: no abrupt first-frame leap */\n    (void)inverse_cubed;')
m.write_text(s,encoding='utf-8')
print('ISOLATED_ORBIT_SOURCE_REVISED')
