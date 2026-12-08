$ErrorActionPreference='Stop'
$p=Join-Path $PSScriptRoot '..\src\picker.c'
$s=[IO.File]::ReadAllText($p)
if(-not $s.Contains('static EFI_STATUS capture_phase(')) { throw 'Expected frozen cached renderer' }
$s=$s.Replace("#define CAROUSEL_PHASES 96U`n#define CACHE_ROW_SPANS 4U`n#define CACHE_BUDGET (224ULL * 1024ULL * 1024ULL)`n",'')
$s=$s.Replace("typedef struct { INT32 Offset; UINT32 Weight; } REFRACTION;`n",'').Replace("typedef struct { UINT32 Begin[2], End[2]; } REFRACTION_ROW;`n",'')
$s=$s.Replace("typedef struct { INT32 X, W; UINTN Offset; } CACHE_SPAN;`n",'').Replace("typedef struct { PIXEL *Pixels; CACHE_SPAN *Spans; UINTN Count; } CACHE_FRAME;`n",'')
$s=$s.Replace("    CACHE_FRAME Carousel[2][CAROUSEL_PHASES];`n",'').Replace("    UINT32 LastPhase;`n",'')
$s=$s.Replace('    BOOLEAN Tools, Countdown, LastPageMoving;','    BOOLEAN Tools, Countdown;')
$s=$s.Replace("/* Only startup performs source-over. Runtime carousel phases are opaque sparse`n * row spans, already composited over the fixed ring/background. Both pages`n * together contain 96 phases, not 3*64 full-width rows. */",'/* Tiles are premultiplied/resampled once. Runtime position and brightness use the actual continuous Q16.16 motion, never a cached phase index. */')
$a=$s.IndexOf('static UINT32 phase_index('); $b=$s.IndexOf('static UINT32 position_opacity(',$a)
$s=$s.Remove($a,$b-$a)
$a=$s.IndexOf('static EFI_STATUS capture_phase('); $b=$s.IndexOf('static EFI_STATUS build_caches(',$a)
$s=$s.Remove($a,$b-$a)
$s=$s.Replace('    SURFACE wallpaper={0},front={0};','    SURFACE wallpaper={0};').Replace('    UINT32 x,y,page,i,phase;','    UINT32 x,y,page,i;')
$s=$s.Replace("    RECT bounds={0,0,a->Row.W,a->Row.H};`n",'')
# Ring stays at its approved underpaint location; runtime tiles do not move it.
$a=$s.IndexOf('    status=allocate_surface(a,&front,'); $b=$s.IndexOf('    a->CacheBuildEndTicks=read_tsc();',$a)
if($a -lt 0 -or $b -lt 0) { throw 'Cache build block missing' }
$s=$s.Remove($a,$b-$a)
$a=$s.IndexOf('static void draw_region('); $b=$s.IndexOf('static void draw_counter(',$a)
$new=@'
static INT32 carousel_center(APP *a,INT64 dx)
{
    /* Round symmetric physical positions from the actual Q16.16 offset. */
    INT64 physical=dx*a->Scale;
    INT64 half=FP*FP/2;
    return screen_x(a,640)+(INT32)(physical>=0?(physical+half)/(FP*FP):-((-physical+half)/(FP*FP)));
}
static void draw_region(APP *a,RECT clip)
{
    INT64 offset=periodic(active_motion(a)->Current);
    UINT32 i;
    RECT row=intersection(a->Row,clip);
    copy_rect(&a->Frame,&a->Background,clip);
    if(nonempty(row)) for(i=0;i<TILE_COUNT;++i) {
        INT32 copy;
        for(copy=-1;copy<=2;++copy) {
            INT64 dx=((INT64)i*CAROUSEL_SPACING+(INT64)copy*CAROUSEL_PERIOD)*FP-offset;
            UINT32 opacity=position_opacity(dx);
            if(opacity) composite(&a->Frame,&a->CarouselTile[a->Tools?1:0][i],
                carousel_center(a,dx)-scaled(a,96),screen_y(a,276),opacity,row);
        }
    }
    composite(&a->Frame,&a->MiniGlass,a->MiniRect.X,a->MiniRect.Y,(UINT32)(a->ToolWeight.Current*255/FP),clip);
    composite(&a->Frame,&a->Tool,a->ToolRect.X,a->ToolRect.Y,a->Tools?80:255,clip);
}
static INT32 selected_center(APP *a)
{
    INT64 dx=(INT64)a->Selection*CAROUSEL_SPACING*FP-periodic(active_motion(a)->Current);
    while(dx>CAROUSEL_PERIOD*FP/2) dx-=CAROUSEL_PERIOD*FP;
    while(dx<-(CAROUSEL_PERIOD*FP/2)) dx+=CAROUSEL_PERIOD*FP;
    return carousel_center(a,dx);
}
'@
$s=$s.Remove($a,$b-$a).Insert($a,$new+"`n")
$s=$s.Replace('    a->LastPhase=0; a->LastTools=EFI_FALSE;','    a->LastTools=EFI_FALSE;')
$s=$s.Replace("        UINT32 phase;`n",'')
$s=$s.Replace('        sample_motion(a,now); phase=phase_index(active_motion(a));','        sample_motion(a,now);')
$s=$s.Replace('        if(phase!=a->LastPhase || a->Tools!=a->LastTools || a->NeedsRedraw || (was_moving && !moving(a)))','        if(((was_moving || moving(a)) && now>=a->NextFrameStart) || a->Tools!=a->LastTools || a->NeedsRedraw)')
$s=$s.Replace('        if(a->ToolWeight.Active || (was_moving && !moving(a)) || a->NeedsRedraw)','        if(((a->ToolWeight.Active || (was_moving && !moving(a))) && now>=a->NextFrameStart) || a->NeedsRedraw)')
$s=$s.Replace('        a->LastCounter=seconds; a->LastPhase=phase; a->LastTools=a->Tools; a->NeedsRedraw=EFI_FALSE;','        a->LastCounter=seconds; a->LastTools=a->Tools; a->NeedsRedraw=EFI_FALSE;')
# Always service the terminal sample, even if it coincides with the last curve tick.
$s=$s.Replace('((was_moving || moving(a)) && now>=a->NextFrameStart)','((was_moving || moving(a)) && (now>=a->NextFrameStart || !moving(a)))')
$a=$s.IndexOf('        for(j=0;j<CAROUSEL_PHASES;'); $b=$s.IndexOf("`n    }",$a)
if($a -lt 0 -or $b -lt 0) { throw 'Cache cleanup missing' }
$s=$s.Remove($a,$b-$a)
$s=$s.Replace('status=free_surface(a,&a->Saved,status);    if(a->AssetBytes)','status=free_surface(a,&a->Saved,status);'+"`n"+'    if(a->AssetBytes)')
[IO.File]::WriteAllText($p,$s,[Text.UTF8Encoding]::new($false))
Get-FileHash -Algorithm SHA256 -LiteralPath $p | Select-Object Hash | ConvertTo-Json -Compress
