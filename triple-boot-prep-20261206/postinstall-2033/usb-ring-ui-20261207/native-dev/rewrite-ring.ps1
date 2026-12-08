$ErrorActionPreference='Stop'
$p=Join-Path $PSScriptRoot '..\src\picker.c'
$s=[IO.File]::ReadAllText($p)
$s=$s.Replace('TriBoot Liquid','TriBoot Ring').Replace('TribootLiquid','TribootRing')
$s=$s.Replace('#define TILE_COUNT 3U',"#define TILE_COUNT 3U`n#define CAROUSEL_PHASES 48U`n#define CACHE_BUDGET (252ULL * 1024ULL * 1024ULL)")
$s=$s.Replace('typedef struct { UINT32 SizeOfEdid;',"typedef struct { INT32 X, W; UINTN Offset; } CACHE_SPAN;`ntypedef struct { PIXEL *Pixels; CACHE_SPAN *Spans; UINTN Count; } CACHE_FRAME;`ntypedef struct { UINT32 SizeOfEdid;")
$s=$s.Replace('    SURFACE Glass, Tool, Glyphs[12];',"    SURFACE Glass, MiniGlass, Tool, Glyphs[12];`n    CACHE_FRAME Carousel[2][CAROUSEL_PHASES];`n    UINT64 CacheBytes;`n    UINT32 LastPhase;`n    BOOLEAN LastTools, NeedsRedraw;")
$s=$s.Replace('    RECT Row, RingRect, ToolRect, CounterRect;','    RECT Row, RingRect, ToolRect, MiniRect, CounterRect;')
$s=$s.Replace('    TBUI_MOTION MainX, ToolsX, MainWeight, ToolWeight, Page;','    TBUI_MOTION MainX, ToolsX, ToolWeight;')
$s=[regex]::Replace($s,'static BOOLEAN equal_rect\(RECT a, RECT b\)\r?\n\{[^}]*\}\r?\n','')
$s=$s.Replace('if(w!=420 || h!=476)','if(w!=360 || h!=512)')
$s=$s.Replace('a->Row=logical_rect(a,280,258,720,270);','a->Row=logical_rect(a,160,270,960,256);'+"`n"+'    a->RingRect=logical_rect(a,550,270,180,256);')
$start=$s.IndexOf('static void covered_span(')
$end=$s.IndexOf('static void composite(',$start)
$s=$s.Remove($start,$end-$start)
$start=$s.IndexOf('static UINT32 integer_sqrt(')
$end=$s.IndexOf('static UINT64 read_tsc(',$start)
$new=@'
/* Only startup performs source-over. Runtime carousel phases are opaque sparse
 * row spans, already composited over the fixed ring/background. Both pages
 * together contain 96 phases, not 3*64 full-width rows. */
static INT64 periodic(INT64 value)
{
    const INT64 period=(INT64)CAROUSEL_PERIOD*FP;
    value%=period; if(value<0) value+=period;
    return value;
}
static UINT32 phase_index(TBUI_MOTION *motion)
{
    INT64 value=periodic(motion->Current);
    return (UINT32)((value*CAROUSEL_PHASES+((INT64)CAROUSEL_PERIOD*FP)/2)/
        ((INT64)CAROUSEL_PERIOD*FP))%CAROUSEL_PHASES;
}
static UINT32 position_opacity(INT64 dx)
{
    UINT32 opacity;
    if(dx<0) dx=-dx;
    if(dx<=CAROUSEL_SPACING*FP)
        opacity=CENTER_OPACITY-(UINT32)((CENTER_OPACITY-SIDE_OPACITY)*dx/(CAROUSEL_SPACING*FP));
    else {
        INT64 remain=(CAROUSEL_SPACING+EDGE_FADE)*FP-dx;
        opacity=remain>0?(UINT32)(SIDE_OPACITY*remain/(EDGE_FADE*FP)):0;
    }
    return opacity;
}
static EFI_STATUS capture_phase(APP *a,UINT32 page,UINT32 phase,SURFACE *front)
{
    CACHE_FRAME *cache=&a->Carousel[page][phase];
    UINT32 x,y;
    UINTN count=0;
    EFI_STATUS status;
    status=a->Boot->AllocatePool(EFI_LOADER_DATA,(UINTN)a->Row.H*sizeof(CACHE_SPAN),(void **)&cache->Spans);
    if(EFI_ERROR(status)) return status;
    a->CacheBytes+=(UINTN)a->Row.H*sizeof(CACHE_SPAN);
    for(y=0;y<(UINT32)a->Row.H;++y) {
        UINT32 left=(UINT32)a->Row.W,right=0;
        for(x=0;x<(UINT32)a->Row.W;++x) if(front->Pixels[(UINTN)y*a->Row.W+x].Reserved) {
            if(x<left) left=x; right=x+1;
        }
        cache->Spans[y].X=(INT32)left;
        cache->Spans[y].W=right>left?(INT32)(right-left):0;
        cache->Spans[y].Offset=count;
        if(right>left) count+=right-left;
    }
    if(a->CacheBytes+(UINT64)count*4>CACHE_BUDGET) return EFI_OUT_OF_RESOURCES;
    cache->Count=count;
    status=a->Boot->AllocatePool(EFI_LOADER_DATA,count?count*4:4,(void **)&cache->Pixels);
    if(EFI_ERROR(status)) return status;
    a->CacheBytes+=(UINT64)count*4;
    for(y=0;y<(UINT32)a->Row.H;++y) {
        CACHE_SPAN *span=cache->Spans+y;
        PIXEL *dst=cache->Pixels+span->Offset;
        if(!span->W) continue;
        memcpy(dst,a->Background.Pixels+(UINTN)(a->Row.Y+(INT32)y)*a->Background.Width+a->Row.X+span->X,(UINTN)span->W*4);
        blend_span(dst,front->Pixels+(UINTN)y*a->Row.W+span->X,(UINTN)span->W,255);
    }
    return EFI_SUCCESS;
}
static EFI_STATUS build_caches(APP *a)
{
    SURFACE wallpaper={0},front={0};
    UINT32 x,y,page,i,phase;
    EFI_STATUS status;
    RECT full={0,0,(INT32)a->Background.Width,(INT32)a->Background.Height};
    RECT bounds={0,0,a->Row.W,a->Row.H};
    premultiply_assets(a);
    status=resample(a,&wallpaper,&a->Assets[1],0,0,1280,800,(UINT32)scaled(a,1280),(UINT32)scaled(a,800));
    if(EFI_ERROR(status)) return status;
    for(y=0;y<a->Background.Height;++y) {
        INT32 sy=maximum(0,minimum((INT32)wallpaper.Height-1,(INT32)y-a->OriginY));
        for(x=0;x<a->Background.Width;++x) {
            INT32 sx=maximum(0,minimum((INT32)wallpaper.Width-1,(INT32)x-a->OriginX));
            PIXEL p=wallpaper.Pixels[(UINTN)sy*wallpaper.Width+sx];
            p.Reserved=255; a->Background.Pixels[(UINTN)y*a->Background.Width+x]=p;
        }
    }
    status=a->Boot->FreePool(wallpaper.Pixels); if(EFI_ERROR(status)) return status;
    status=resample(a,&a->Glass,&a->Assets[2],0,0,360,512,(UINT32)a->RingRect.W,(UINT32)a->RingRect.H);
    if(EFI_ERROR(status)) return status;
    /* Source centre(180,180) -> logical(640,360), arrow(180,422)
     * -> logical(640,481). This location never depends on carousel focus. */
    composite(&a->Background,&a->Glass,a->RingRect.X,a->RingRect.Y,255,full);
    status=resample(a,&a->MiniGlass,&a->Assets[2],0,0,360,512,(UINT32)a->MiniRect.W,(UINT32)a->MiniRect.H);
    if(EFI_ERROR(status)) return status;
    status=resample(a,&a->Tool,&a->Assets[13],0,0,384,448,(UINT32)a->ToolRect.W,(UINT32)a->ToolRect.H);
    if(EFI_ERROR(status)) return status;
    for(i=0;i<12;++i) {
        status=resample(a,&a->Glyphs[i],&a->Assets[3],i*64,0,64,64,(UINT32)scaled(a,16),(UINT32)scaled(a,16));
        if(EFI_ERROR(status)) return status;
    }
    for(page=0;page<2;++page) for(i=0;i<TILE_COUNT;++i) {
        status=resample(a,&a->CarouselTile[page][i],&a->Assets[(page?14:10)+i],0,0,384,448,
            (UINT32)scaled(a,192),(UINT32)scaled(a,224));
        if(EFI_ERROR(status)) return status;
    }
    status=allocate_surface(a,&front,(UINT32)a->Row.W,(UINT32)a->Row.H);
    if(EFI_ERROR(status)) return status;
    for(page=0;page<2;++page) for(phase=0;phase<CAROUSEL_PHASES;++phase) {
        INT64 offset=(INT64)phase*CAROUSEL_PERIOD*FP/CAROUSEL_PHASES;
        memset(front.Pixels,0,(UINTN)front.Width*front.Height*4);
        for(i=0;i<TILE_COUNT;++i) {
            INT32 copy;
            for(copy=-1;copy<=2;++copy) {
                INT64 dx=((INT64)i*CAROUSEL_SPACING+(INT64)copy*CAROUSEL_PERIOD)*FP-offset;
                UINT32 opacity=position_opacity(dx);
                INT32 tile_x;
                if(!opacity) continue;
                tile_x=screen_x(a,640)+(INT32)(dx*a->Scale/(FP*FP))-scaled(a,96)-a->Row.X;
                composite(&front,&a->CarouselTile[page][i],tile_x,screen_y(a,276)-a->Row.Y,opacity,bounds);
            }
        }
        status=capture_phase(a,page,phase,&front);
        if(EFI_ERROR(status)) { a->Boot->FreePool(front.Pixels); return status; }
    }
    status=a->Boot->FreePool(front.Pixels);
    memcpy(a->Frame.Pixels,a->Background.Pixels,(UINTN)a->Frame.Width*a->Frame.Height*4);
    return status;
}

'@
$s=$s.Remove($start,$end-$start).Insert($start,$new)
$start=$s.IndexOf('static RECT glass_rect(')
$end=$s.IndexOf('static void draw_counter(',$start)
$new=@'
static TBUI_MOTION *active_motion(APP *a) { return a->Tools?&a->ToolsX:&a->MainX; }
static void sample_motion(APP *a,UINT64 now)
{
    tbui_motion_sample(&a->MainX,now); tbui_motion_sample(&a->ToolsX,now);
    tbui_motion_sample(&a->ToolWeight,now);
}
static BOOLEAN moving(APP *a)
{ return a->MainX.Active || a->ToolsX.Active || a->ToolWeight.Active; }
static void draw_region(APP *a,RECT clip)
{
    CACHE_FRAME *cache=&a->Carousel[a->Tools?1:0][phase_index(active_motion(a))];
    RECT row=intersection(a->Row,clip);
    INT32 y;
    copy_rect(&a->Frame,&a->Background,clip);
    for(y=row.Y;y<row.Y+row.H;++y) {
        CACHE_SPAN *span=cache->Spans+y-a->Row.Y;
        INT32 x=maximum(row.X,a->Row.X+span->X);
        INT32 end=minimum(row.X+row.W,a->Row.X+span->X+span->W);
        if(x<end) memcpy(a->Frame.Pixels+(UINTN)y*a->Frame.Width+x,
            cache->Pixels+span->Offset+x-a->Row.X-span->X,(UINTN)(end-x)*4);
    }
    composite(&a->Frame,&a->MiniGlass,a->MiniRect.X,a->MiniRect.Y,(UINT32)(a->ToolWeight.Current*255/FP),clip);
    composite(&a->Frame,&a->Tool,a->ToolRect.X,a->ToolRect.Y,a->Tools?80:255,clip);
}
static INT32 selected_center(APP *a)
{
    INT64 dx=(INT64)a->Selection*CAROUSEL_SPACING*FP-periodic(active_motion(a)->Current);
    while(dx>CAROUSEL_PERIOD*FP/2) dx-=CAROUSEL_PERIOD*FP;
    while(dx<-(CAROUSEL_PERIOD*FP/2)) dx+=CAROUSEL_PERIOD*FP;
    return screen_x(a,640)+(INT32)(dx*a->Scale/(FP*FP));
}
'@
$s=$s.Remove($start,$end-$start).Insert($start,$new)
$s=[regex]::Replace($s,'s->FocusX=a->Tools\?\(glass_rect[\s\S]*?s->Episode=a->Episode;',"s->FocusX=(!a->Tools && a->Selection==3)?a->ToolRect.X+a->ToolRect.W/2:selected_center(a);`n            s->Episode=a->Episode; s->CarouselIndex=a->Selection;")
$start=$s.IndexOf('static void target_selection(')
$end=$s.IndexOf('static EFI_STATUS write_choice(',$start)
$new=@'
static void rotate_selection(APP *a,INT32 direction,UINT64 now)
{
    TBUI_MOTION *motion=active_motion(a);
    INT64 target;
    if(!a->Tools && a->Selection==3) return;
    a->Selection=(a->Selection+(direction>0?1:2))%3;
    /* Keep an unwrapped target so Windows->macOS always flows left. Sampling
     * before retarget gives continuous position during rapid reversal. */
    target=motion->To+(INT64)direction*CAROUSEL_SPACING*FP;
    tbui_motion_retarget(motion,target,now);
}
static void focus_gear(APP *a,BOOLEAN gear,UINT64 now)
{
    if(a->Tools) return;
    if(gear) a->Selection=3;
    else {
        INT64 position=a->MainX.To/(CAROUSEL_SPACING*FP);
        position%=3; if(position<0) position+=3;
        a->Selection=(UINT32)position;
    }
    tbui_motion_retarget(&a->ToolWeight,gear?FP:0,now);
}
static void change_page(APP *a,BOOLEAN tools,UINT64 now)
{
    a->Tools=tools; a->NeedsRedraw=EFI_TRUE;
    if(tools) { a->Selection=0; tbui_motion_init(&a->ToolsX,0); }
    else a->Selection=3;
    tbui_motion_retarget(&a->ToolWeight,tools?0:FP,now);
}
static const char *selection_value(APP *a)
{
    static const char *main_values[3]={"windows","macos","ubuntu"};
    static const char *tools_values[3]={"install","safe","firmware"};
    return a->Tools?tools_values[a->Selection]:main_values[a->Selection];
}
static EFI_STATUS wait_active_frame(APP *a)
{
    UINT32 batch=0,i;
    EFI_STATUS status;
    while(clock_us(a)<a->NextFrameStart) {
        if((batch++&31U)==0U && a->Boot->CheckEvent) {
            status=a->Boot->CheckEvent(a->System->ConIn->WaitForKey);
            if(status==EFI_SUCCESS) return EFI_SUCCESS;
            if(EFI_ERROR(status) && status!=EFI_NOT_READY) return status;
            status=a->Boot->CheckEvent(a->Timer);
            if(EFI_ERROR(status) && status!=EFI_NOT_READY) return status;
        }
        for(i=0;i<32;++i) __asm__ volatile("pause" : : : "memory");
    }
    return EFI_SUCCESS;
}
static EFI_STATUS run_picker(APP *a,const char **choice)
{
    EFI_INPUT_KEY key;
    EFI_EVENT events[2];
    UINTN event_index;
    EFI_STATUS status;
    UINT64 now;
    INT32 seconds;
    BOOLEAN got_key,was_moving;
    DIRTY dirty={0};
    RECT full={0,0,(INT32)a->Frame.Width,(INT32)a->Frame.Height};
    tbui_motion_init(&a->MainX,0); tbui_motion_init(&a->ToolsX,0); tbui_motion_init(&a->ToolWeight,0);
    a->Selection=0; a->Tools=EFI_FALSE; a->Countdown=EFI_TRUE;
    a->LastCounter=TRIBOOT_TIMEOUT_SECONDS;
    dirty_add(a,&dirty,full); status=render_frame(a,&dirty,a->LastCounter,EFI_FALSE);
    if(EFI_ERROR(status)) return status;
    /* Cache startup and the complete first presentation do not consume time. */
    a->DeadlineUs=clock_us(a)+(UINT64)TRIBOOT_TIMEOUT_SECONDS*1000000;
    a->LastPhase=0; a->LastTools=EFI_FALSE;
    events[0]=a->System->ConIn->WaitForKey; events[1]=a->Timer;
    for(;;) {
        UINT32 phase;
        dirty.Count=0; now=clock_us(a); was_moving=moving(a);
        status=a->System->ConIn->ReadKeyStroke(a->System->ConIn,&key); got_key=status==EFI_SUCCESS;
        if(EFI_ERROR(status) && status!=EFI_NOT_READY) return status;
        if(got_key) {
            a->Countdown=EFI_FALSE;
            if(key.ScanCode==4 || key.ScanCode==3) rotate_selection(a,key.ScanCode==3?1:-1,now);
            else if(key.ScanCode==2) focus_gear(a,EFI_TRUE,now);
            else if(key.ScanCode==1) focus_gear(a,EFI_FALSE,now);
            else if(key.UnicodeChar==9) {
                if(a->Tools) change_page(a,EFI_FALSE,now);
                else focus_gear(a,a->Selection!=3,now);
            } else if(key.ScanCode==23 || key.UnicodeChar==27) {
                if(!a->Tools) return EFI_ABORTED;
                change_page(a,EFI_FALSE,now);
            } else if(key.UnicodeChar==13 || key.UnicodeChar==10) {
                if(!a->Tools && a->Selection==3) change_page(a,EFI_TRUE,now);
                else { *choice=selection_value(a); return EFI_SUCCESS; }
            }
        }
        if(!was_moving && moving(a)) ++a->Episode;
        sample_motion(a,now); phase=phase_index(active_motion(a));
        if(a->Countdown && now>=a->DeadlineUs) { *choice="windows"; return EFI_SUCCESS; }
        seconds=a->Countdown?(INT32)((a->DeadlineUs-now+999999)/1000000):-1;
        if(phase!=a->LastPhase || a->Tools!=a->LastTools || a->NeedsRedraw || (was_moving && !moving(a)))
            dirty_add(a,&dirty,a->Row);
        if(a->ToolWeight.Active || (was_moving && !moving(a)) || a->NeedsRedraw)
            dirty_add(a,&dirty,a->MiniRect);
        if(seconds!=a->LastCounter) dirty_add(a,&dirty,a->CounterRect);
        status=render_frame(a,&dirty,seconds,was_moving || moving(a));
        if(EFI_ERROR(status)) return status;
        a->LastCounter=seconds; a->LastPhase=phase; a->LastTools=a->Tools; a->NeedsRedraw=EFI_FALSE;
        if(moving(a)) {
            status=wait_active_frame(a); if(EFI_ERROR(status)) return status;
        } else if(!got_key) {
            status=a->Boot->WaitForEvent(2,events,&event_index);
            if(EFI_ERROR(status)) return status;
            if(event_index>1) return EFI_DEVICE_ERROR;
        }
    }
}

'@
$s=$s.Remove($start,$end-$start).Insert($start,$new)
$s=$s.Replace('    UINT32 i;'+"`n"+'    if(!a->Diagnostic)', '    UINT32 i;'+"`n"+'    if(!a->Diagnostic)')
$s=$s.Replace('serial_field(s->Pixels); serial_field((UINT32)s->FocusX); serial_field(s->Episode); serial_text("\r\n");','serial_field(s->Pixels); serial_field((UINT32)s->FocusX); serial_field(s->Episode); serial_text("\r\n");'+"`n"+'        serial_text("TBUI_CAROUSEL"); serial_field(i); serial_field(s->CarouselIndex); serial_text("\r\n");')
$start=$s.IndexOf('    for(i=0;i<2;++i) { status=free_surface')
$end=$s.IndexOf('    if(a->AssetBytes)',$start)
$new=@'
    for(i=0;i<2;++i) {
        UINT32 j;
        for(j=0;j<TILE_COUNT;++j) status=free_surface(a,&a->CarouselTile[i][j],status);
        for(j=0;j<CAROUSEL_PHASES;++j) {
            CACHE_FRAME *cache=&a->Carousel[i][j];
            if(cache->Pixels) status=keep_error(status,a->Boot->FreePool(cache->Pixels));
            if(cache->Spans) status=keep_error(status,a->Boot->FreePool(cache->Spans));
        }
    }
    for(i=0;i<12;++i) status=free_surface(a,&a->Glyphs[i],status);
    status=free_surface(a,&a->Glass,status); status=free_surface(a,&a->MiniGlass,status); status=free_surface(a,&a->Tool,status);
    status=free_surface(a,&a->Background,status); status=free_surface(a,&a->Frame,status); status=free_surface(a,&a->Saved,status);
'@
$s=$s.Remove($start,$end-$start).Insert($start,$new)
[IO.File]::WriteAllText($p,$s,[Text.UTF8Encoding]::new($false))
Write-Output ('WROTE '+$p+' bytes='+$s.Length)
