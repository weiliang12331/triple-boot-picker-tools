"""Finish the candidate-only Chinese status cache; no device access."""
from pathlib import Path
import re
ROOT=Path(__file__).resolve().parent
assert ROOT.name=='usb-ring-ui-20261208-default-candidate'
p=ROOT/'src/ui_zh.h'
s=p.read_text(encoding='utf-8')
s=s.replace('UINT32 Width, Height; const UINT8 *Runs;', 'UINT32 Width, Height, RunBytes; const UINT8 *Runs;')
s=re.sub(r'\{(\d+),(\d+),(tbui_status_runs_\d+)\}',r'{\1,\2,sizeof(\3),\3}',s)
p.write_text(s,encoding='utf-8',newline='\n')
p=ROOT/'src/picker.c'; s=p.read_text(encoding='utf-8')
start=s.index('static void draw_status_text(')
end=s.index('static void draw_counter(',start)
s=s[:start]+"""/* The only footer line is a small antialiased Chinese default/save status. */
static void draw_status(APP *a,RECT clip)
{
    UINT32 index=a->DefaultSelection<3?a->DefaultSelection:0;
    const SURFACE *line;
    if(a->Notice==1) index+=3;
    else if(a->Notice==2) index=6;
    else if(a->Notice==3) index=7;
    else if(!a->ConInEx) index=8;
    line=&a->Status[index];
    composite(&a->Frame,line,screen_x(a,640)-(INT32)line->Width/2,screen_y(a,642),255,clip);
}
""" + s[end:]
marker='static EFI_STATUS build_caches(APP *a)\n'
assert s.count(marker)==1
s=s.replace(marker,"""/* Decode trusted bounded RLE masks once, then reuse scaled premultiplied surfaces. */
static EFI_STATUS build_status_cache(APP *a)
{
    UINT32 i;
    for(i=0;i<TBUI_STATUS_COUNT;++i) {
        const TBUI_STATUS_MASK *mask=&tbui_status_masks[i];
        SURFACE raw={0};
        ASSET source;
        UINTN pixels=(UINTN)mask->Width*mask->Height,position=0;
        UINT32 run;
        PIXEL color=i<3?(PIXEL){177,174,167,255}:
            (i<6?(PIXEL){154,221,161,255}:(PIXEL){122,176,241,255});
        EFI_STATUS status=allocate_surface(a,&raw,mask->Width,mask->Height);
        if(EFI_ERROR(status)) return status;
        if(mask->RunBytes&1U) status=EFI_COMPROMISED_DATA;
        for(run=0;!EFI_ERROR(status) && run<mask->RunBytes;run+=2) {
            UINT32 count=mask->Runs[run],alpha=mask->Runs[run+1],j;
            PIXEL value;
            if(!count || count>pixels-position) { status=EFI_COMPROMISED_DATA; break; }
            value.Blue=(UINT8)div255((UINT32)color.Blue*alpha);
            value.Green=(UINT8)div255((UINT32)color.Green*alpha);
            value.Red=(UINT8)div255((UINT32)color.Red*alpha);
            value.Reserved=(UINT8)alpha;
            for(j=0;j<count;++j) raw.Pixels[position++]=value;
        }
        if(!EFI_ERROR(status) && position!=pixels) status=EFI_COMPROMISED_DATA;
        source=(ASSET){raw.Width,raw.Height,raw.Pixels};
        if(!EFI_ERROR(status)) status=resample(a,&a->Status[i],&source,0,0,raw.Width,raw.Height,
            (UINT32)scaled(a,(INT32)raw.Width/2),(UINT32)scaled(a,(INT32)raw.Height/2));
        status=keep_error(status,app_free(a,raw.Pixels));
        if(EFI_ERROR(status)) return status;
        a->CacheBytes+=(UINTN)a->Status[i].Width*a->Status[i].Height*4;
    }
    return EFI_SUCCESS;
}
""" + marker)
needle='    a->CircleBand=(RECT){a->Row.X,screen_y(a,426),a->Row.W,0};'
assert s.count(needle)==1
s=s.replace(needle,'    status=build_status_cache(a); if(EFI_ERROR(status)) return status;\n'+needle)
needle='    for(i=0;i<12;++i) status=free_surface(a,&a->Glyphs[i],status);'
assert s.count(needle)==1
s=s.replace(needle,needle+'\n    for(i=0;i<TBUI_STATUS_COUNT;++i) status=free_surface(a,&a->Status[i],status);')
assert 'tbui_glyph_row' not in s and 'DEFAULT SAVED' not in s and 'ENTER: BOOT' not in s
p.write_text(s,encoding='utf-8',newline='\n')
print('Chinese cached status connected; permanent English help removed.')
