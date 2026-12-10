#ifndef TBUI_SCREEN_DEBUG_H
#define TBUI_SCREEN_DEBUG_H
#if TRIBOOT_SCREEN_DIAGNOSTICS
/* ASCII is restricted to numeric PCI identifiers and measured values. All
 * explanatory text uses antialiased Chinese masks from the same font as the UI. */
static void debug_text(APP *a,RECT clip,INT32 x,INT32 y,const char *text)
{
    const PIXEL ink={226,231,238,255};
    INT32 size=maximum(1,scaled(a,2)),start=screen_x(a,x),top=screen_y(a,y);
    UINT32 i,row,col;
    RECT screen={0,0,(INT32)a->Frame.Width,(INT32)a->Frame.Height};
    clip=intersection(clip,screen);
    for(i=0;text[i] && i<100;++i) for(row=0;row<7;++row) {
        UINT8 bits=tbui_glyph_row(text[i],row);
        for(col=0;col<5;++col) if(bits&(1U<<(4U-col))) {
            INT32 bx,by,px=start+(INT32)(i*6U+col)*size,py=top+(INT32)row*size;
            for(by=0;by<size;++by) for(bx=0;bx<size;++bx) {
                INT32 tx=px+bx,ty=py+by;
                if(tx>=clip.X && ty>=clip.Y && tx<clip.X+clip.W && ty<clip.Y+clip.H)
                    a->Frame.Pixels[(UINTN)ty*a->Frame.Width+tx]=ink;
            }
        }
    }
}
static void debug_label(APP *a,RECT clip,UINT32 index,INT32 x,INT32 y)
{
    if(index<TBUI_DEBUG_COUNT)
        composite(&a->Frame,&a->DebugText[index],screen_x(a,x),screen_y(a,y),255,clip);
}
static UINT32 debug_append(char *out,UINT32 index,UINT32 capacity,const char *text)
{
    while(*text && index+1<capacity) out[index++]=*text++;
    out[index]=0; return index;
}
static UINT32 debug_number(char *out,UINT32 index,UINT32 capacity,UINT64 value,UINT32 base,UINT32 minimum_width)
{
    static const char hex[]="0123456789ABCDEF";
    char reverse[24]; UINT32 n=0;
    do { reverse[n++]=hex[value%base]; value/=base; } while(value && n<sizeof(reverse));
    while(n<minimum_width && n<sizeof(reverse)) reverse[n++]='0';
    while(n && index+1<capacity) out[index++]=reverse[--n];
    out[index]=0; return index;
}
static void debug_values(APP *a,RECT clip,INT32 y,UINT32 label,UINT64 first,UINT64 second,UINT64 third,UINT32 count)
{
    char text[96]; UINT32 p=debug_number(text,0,sizeof(text),first,10,1);
    debug_label(a,clip,label,56,y-2);
    if(count>1) { p=debug_append(text,p,sizeof(text)," / "); p=debug_number(text,p,sizeof(text),second,10,1); }
    if(count>2) { p=debug_append(text,p,sizeof(text)," / "); (void)debug_number(text,p,sizeof(text),third,10,1); }
    debug_text(a,clip,480,y,text);
}
static void draw_screen_debug(APP *a,RECT clip)
{
    RECT screen={0,0,(INT32)a->Frame.Width,(INT32)a->Frame.Height};
    RECT r=intersection(screen,clip);
    const PIXEL field={30,23,17,255};
    INT32 x,y; char text[96]; UINT32 p;
    for(y=r.Y;y<r.Y+r.H;++y) for(x=r.X;x<r.X+r.W;++x)
        a->Frame.Pixels[(UINTN)y*a->Frame.Width+x]=field;
    debug_label(a,clip,0,56,36);
    debug_label(a,clip,1,56,72);
    debug_label(a,clip,2,56,112);
    debug_label(a,clip,a->ProbeAssociation==1?3:(a->ProbeAssociation==2?4:(a->ProbeAssociation==3?5:6)),56,146);
    debug_label(a,clip,7,56,180);
    if(a->ProbePciKnown) {
        p=debug_number(text,0,sizeof(text),a->ProbePciId&65535U,16,4);
        p=debug_append(text,p,sizeof(text),":");
        (void)debug_number(text,p,sizeof(text),a->ProbePciId>>16,16,4);
        debug_text(a,clip,480,184,text);
        debug_label(a,clip,8,56,214);
        (void)debug_number(text,0,sizeof(text),a->ProbeClassRevision,16,8);
        debug_text(a,clip,480,218,text);
    } else {
        debug_label(a,clip,23,480,180);
        debug_label(a,clip,24,56,214);
        (void)debug_number(text,0,sizeof(text),a->ProbeStatus,16,16);
        debug_text(a,clip,480,218,text);
    }
    debug_label(a,clip,9,56,248);
    if(a->ProbeLocationKnown) {
        p=debug_number(text,0,sizeof(text),a->ProbeSegment,16,4); p=debug_append(text,p,sizeof(text),":");
        p=debug_number(text,p,sizeof(text),a->ProbeBus,16,2); p=debug_append(text,p,sizeof(text),":");
        p=debug_number(text,p,sizeof(text),a->ProbeDevice,16,2); p=debug_append(text,p,sizeof(text),".");
        (void)debug_number(text,p,sizeof(text),a->ProbeFunction,16,1);
        debug_text(a,clip,480,252,text);
    } else debug_label(a,clip,24,480,248);
    debug_values(a,clip,292,10,a->Frame.Width,a->Frame.Height,a->SelectedMode,3);
    debug_values(a,clip,326,11,a->PixelFormat,a->Stride,0,2);
    debug_values(a,clip,360,12,a->NativeW,a->NativeH,0,2);
    debug_values(a,clip,400,13,a->AnimationFrames,0,0,1);
    debug_values(a,clip,434,14,a->LastDrawUs,a->AnimationFrames?a->DrawTotalUs/a->AnimationFrames:0,a->MaxDrawUs,3);
    debug_values(a,clip,468,15,a->LastPresentUs,a->AnimationFrames?a->PresentTotalUs/a->AnimationFrames:0,a->MaxPresentUs,3);
    debug_values(a,clip,502,16,a->LastRects,a->MaxRects,0,2);
    debug_values(a,clip,536,17,a->LastPixels,0,0,1);
    debug_label(a,clip,18,56,576);
    debug_label(a,clip,19,56,616);
    debug_label(a,clip,20,56,650);
    debug_label(a,clip,21,56,696);
    debug_label(a,clip,22,56,730);
}
#endif
#endif
