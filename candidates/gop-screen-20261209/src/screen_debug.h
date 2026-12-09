#ifndef TBUI_SCREEN_DEBUG_H
#define TBUI_SCREEN_DEBUG_H
#if TRIBOOT_SCREEN_DIAGNOSTICS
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
static void debug_values(APP *a,RECT clip,INT32 y,const char *label,UINT64 first,UINT64 second,UINT64 third,UINT32 count)
{
    char text[96]; UINT32 p=debug_append(text,0,sizeof(text),label);
    p=debug_number(text,p,sizeof(text),first,10,1);
    if(count>1) { p=debug_append(text,p,sizeof(text)," / "); p=debug_number(text,p,sizeof(text),second,10,1); }
    if(count>2) { p=debug_append(text,p,sizeof(text)," / "); (void)debug_number(text,p,sizeof(text),third,10,1); }
    debug_text(a,clip,56,y,text);
}
static void draw_screen_debug(APP *a,RECT clip)
{
    RECT screen={0,0,(INT32)a->Frame.Width,(INT32)a->Frame.Height};
    RECT r=intersection(screen,clip);
    const PIXEL field={30,23,17,255};
    INT32 x,y; char text[96]; UINT32 p;
    for(y=r.Y;y<r.Y+r.H;++y) for(x=r.X;x<r.X+r.W;++x)
        a->Frame.Pixels[(UINTN)y*a->Frame.Width+x]=field;
    debug_text(a,clip,56,40,"TRIBOOT GOP DIAGNOSTIC / G1");
    debug_text(a,clip,56,76,"F2 OR ESC: BACK / COUNTDOWN CANCELLED");
    debug_text(a,clip,56,116,"SOURCE: GOP USED BY THIS PICKER");
    debug_text(a,clip,56,150,a->ProbeAssociation==1?"PCI LINK: SAME GOP HANDLE":
        a->ProbeAssociation==2?"PCI LINK: DEVICE PATH CONTROLLER":
        a->ProbeAssociation==3?"PCI LINK: UNIQUE FRAMEBUFFER GOP ALIAS":"PCI LINK: UNKNOWN");
    if(a->ProbePciKnown) {
        p=debug_append(text,0,sizeof(text),"PCI ID: ");
        p=debug_number(text,p,sizeof(text),a->ProbePciId&65535U,16,4);
        p=debug_append(text,p,sizeof(text),":");
        (void)debug_number(text,p,sizeof(text),a->ProbePciId>>16,16,4);
        debug_text(a,clip,56,184,text);
        p=debug_append(text,0,sizeof(text),"CLASS / REV: ");
        (void)debug_number(text,p,sizeof(text),a->ProbeClassRevision,16,8);
        debug_text(a,clip,56,218,text);
    } else {
        debug_text(a,clip,56,184,"PCI ID: UNCONFIRMED");
        p=debug_append(text,0,sizeof(text),"PROBE STATUS: ");
        (void)debug_number(text,p,sizeof(text),a->ProbeStatus,16,16);
        debug_text(a,clip,56,218,text);
    }
    if(a->ProbeLocationKnown) {
        p=debug_append(text,0,sizeof(text),"PCI ADDRESS: ");
        p=debug_number(text,p,sizeof(text),a->ProbeSegment,16,4); p=debug_append(text,p,sizeof(text),":");
        p=debug_number(text,p,sizeof(text),a->ProbeBus,16,2); p=debug_append(text,p,sizeof(text),":");
        p=debug_number(text,p,sizeof(text),a->ProbeDevice,16,2); p=debug_append(text,p,sizeof(text),".");
        (void)debug_number(text,p,sizeof(text),a->ProbeFunction,16,1);
        debug_text(a,clip,56,252,text);
    } else debug_text(a,clip,56,252,"PCI ADDRESS: UNKNOWN");
    debug_values(a,clip,292,"MODE W / H / NUMBER: ",a->Frame.Width,a->Frame.Height,a->SelectedMode,3);
    debug_values(a,clip,326,"PIXEL FORMAT / STRIDE: ",a->PixelFormat,a->Stride,0,2);
    debug_values(a,clip,360,"EDID W / H: ",a->NativeW,a->NativeH,0,2);
    debug_values(a,clip,400,"ANIMATION FRAMES: ",a->AnimationFrames,0,0,1);
    debug_values(a,clip,434,"DRAW US LAST / MEAN / MAX: ",a->LastDrawUs,a->AnimationFrames?a->DrawTotalUs/a->AnimationFrames:0,a->MaxDrawUs,3);
    debug_values(a,clip,468,"BLT US LAST / MEAN / MAX: ",a->LastPresentUs,a->AnimationFrames?a->PresentTotalUs/a->AnimationFrames:0,a->MaxPresentUs,3);
    debug_values(a,clip,502,"RECTS LAST / MAX: ",a->LastRects,a->MaxRects,0,2);
    debug_values(a,clip,536,"PIXELS LAST: ",a->LastPixels,0,0,1);
    debug_text(a,clip,56,580,"BUDGET: 16667 US / GOP BLT / NO VSYNC API");
    debug_text(a,clip,56,620,"NO BAR OR GPU REGISTER ACCESS");
    debug_text(a,clip,56,654,"PIPE AND LIVE SCANLINE: NOT MEASURED");
    debug_text(a,clip,56,700,"SWITCH LEFT / RIGHT THEN F2 TO CAPTURE TIMES");
    debug_text(a,clip,56,734,"TIMES USE CALIBRATED TSC / NOT PANEL FPS");
}
#endif
#endif
