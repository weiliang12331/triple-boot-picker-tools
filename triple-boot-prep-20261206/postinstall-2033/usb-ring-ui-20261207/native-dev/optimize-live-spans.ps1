$ErrorActionPreference='Stop'
$p=Join-Path $PSScriptRoot '..\src\picker.c'
$s=[IO.File]::ReadAllText($p)
if(-not $s.Contains('static INT32 carousel_center(')) { throw 'Live source required' }
$s=$s.Replace('typedef struct { RECT R[10]; UINT32 Count; } DIRTY;','typedef struct { RECT R[10]; UINT32 Count; } DIRTY;'+"`n"+'typedef struct { INT32 Left, Right; } TILE_ROW;')
$s=$s.Replace('    SURFACE CarouselTile[2][TILE_COUNT];','    SURFACE CarouselTile[2][TILE_COUNT];'+"`n"+'    TILE_ROW *TileRows[2][TILE_COUNT];')
$s=$s.Replace('    RECT Row, RingRect, ToolRect, MiniRect, CounterRect;','    RECT Row, CircleBand, LabelBand, RingRect, ToolRect, MiniRect, CounterRect;')
$at=$s.IndexOf('/* Tiles are premultiplied/resampled once.')
$new=@'
/* Startup alpha bounds are exact after scaling, one sparse span per row.
 * Empty tile margins never enter the runtime SSE2 loop. */
static EFI_STATUS index_tile_rows(APP *a,UINT32 page,UINT32 index)
{
    SURFACE *tile=&a->CarouselTile[page][index];
    TILE_ROW *rows=EFI_NULL;
    UINT32 x,y;
    EFI_STATUS status=app_allocate(a,(UINTN)tile->Height*sizeof(TILE_ROW),(void **)&rows);
    if(EFI_ERROR(status)) return status;
    a->TileRows[page][index]=rows;
    a->CacheBytes+=(UINTN)tile->Height*sizeof(TILE_ROW);
    for(y=0;y<tile->Height;++y) {
        INT32 left=(INT32)tile->Width,right=0;
        for(x=0;x<tile->Width;++x) if(tile->Pixels[(UINTN)y*tile->Width+x].Reserved) {
            if((INT32)x<left) left=(INT32)x;
            right=(INT32)x+1;
        }
        rows[y].Left=left; rows[y].Right=right;
        if(right>left) {
            RECT *band=(INT32)y<scaled(a,150)?&a->CircleBand:&a->LabelBand;
            INT32 top=screen_y(a,276)+(INT32)y;
            if(!band->H) { band->Y=top; band->H=1; }
            else {
                INT32 bottom=maximum(band->Y+band->H,top+1);
                band->Y=minimum(band->Y,top); band->H=bottom-band->Y;
            }
        }
    }
    return EFI_SUCCESS;
}
static void composite_tile(APP *a,UINT32 page,UINT32 index,INT32 x,INT32 y,UINT32 opacity,RECT clip)
{
    const SURFACE *tile=&a->CarouselTile[page][index];
    const TILE_ROW *rows=a->TileRows[page][index];
    RECT sr={x,y,(INT32)tile->Width,(INT32)tile->Height};
    RECT bounds={0,0,(INT32)a->Frame.Width,(INT32)a->Frame.Height};
    RECT r=intersection(intersection(sr,clip),bounds);
    INT32 yy;
    if(!opacity || !nonempty(r)) return;
    for(yy=r.Y;yy<r.Y+r.H;++yy) {
        const TILE_ROW *row=rows+yy-y;
        INT32 left=maximum(r.X,x+row->Left),right=minimum(r.X+r.W,x+row->Right);
        if(right>left) blend_span(a->Frame.Pixels+(UINTN)yy*a->Frame.Width+left,
            tile->Pixels+(UINTN)(yy-y)*tile->Width+left-x,(UINTN)(right-left),opacity);
    }
}
'@
$s=$s.Insert($at,$new+"`n")
$s=$s.Replace('    for(page=0;page<2;++page) for(i=0;i<TILE_COUNT;++i) {','    a->CircleBand=(RECT){a->Row.X,screen_y(a,426),a->Row.W,0};'+"`n"+'    a->LabelBand=(RECT){a->Row.X,screen_y(a,500),a->Row.W,0};'+"`n"+'    for(page=0;page<2;++page) for(i=0;i<TILE_COUNT;++i) {')
$s=$s.Replace('            (UINT32)scaled(a,192),(UINT32)scaled(a,224));'+"`n"+'        if(EFI_ERROR(status)) return status;','            (UINT32)scaled(a,192),(UINT32)scaled(a,224));'+"`n"+'        if(EFI_ERROR(status)) return status;'+"`n"+'        status=index_tile_rows(a,page,i);'+"`n"+'        if(EFI_ERROR(status)) return status;')
$s=$s.Replace('if(opacity) composite(&a->Frame,&a->CarouselTile[a->Tools?1:0][i],','if(opacity) composite_tile(a,a->Tools?1:0,i,')
$s=$s.Replace('            dirty_add(a,&dirty,a->Row);','        {'+"`n"+'            dirty_add(a,&dirty,a->CircleBand); dirty_add(a,&dirty,a->LabelBand);'+"`n"+'        }')
$s=$s.Replace('        for(j=0;j<TILE_COUNT;++j) status=free_surface(a,&a->CarouselTile[i][j],status);','        for(j=0;j<TILE_COUNT;++j) {'+"`n"+'            status=free_surface(a,&a->CarouselTile[i][j],status);'+"`n"+'            if(a->TileRows[i][j]) status=keep_error(status,app_free(a,a->TileRows[i][j]));'+"`n"+'        }')
[IO.File]::WriteAllText($p,$s,[Text.UTF8Encoding]::new($false))
Get-FileHash -Algorithm SHA256 -LiteralPath $p | Select-Object Hash | ConvertTo-Json -Compress
