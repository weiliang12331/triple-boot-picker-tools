$ErrorActionPreference='Stop'
$p=Join-Path $PSScriptRoot '..\src\picker.c'
$s=[IO.File]::ReadAllText($p)
if(-not $s.Contains('static EFI_STATUS index_tile_rows(')) { throw 'Expected live sparse row source' }
$s=$s.Replace('#define TILE_COUNT 3U',"#define TILE_COUNT 3U`n#define TINT_LEVELS 32U")
$s=$s.Replace('    SURFACE CarouselTile[2][TILE_COUNT];',"    SURFACE CarouselTile[2][TILE_COUNT];`n    SURFACE Tint[2][TILE_COUNT][TINT_LEVELS];")
$a=$s.IndexOf('static INT64 periodic(')
$tint=@'
static UINT32 tint_level(INT64 dx)
{
    INT64 distance=dx<0?-dx:dx;
    INT64 range=(INT64)CAROUSEL_SPACING*FP;
    if(distance>=range) return 0;
    return (UINT32)((31*(range-distance)+range/2)/range);
}
static UINT32 edge_opacity(INT64 dx)
{
    INT64 distance=dx<0?-dx:dx;
    INT64 edge=(INT64)CAROUSEL_SPACING*FP;
    INT64 fade=(INT64)EDGE_FADE*FP;
    INT64 remain;
    if(distance<=edge) return 255;
    remain=edge+fade-distance;
    return remain>0?(UINT32)(remain*255/fade):0;
}
'@
$s=$s.Insert($a,$tint+"`n")
$a=$s.IndexOf('static EFI_STATUS build_caches(APP *a)')
$build=@'
static EFI_STATUS build_tints(APP *a,UINT32 page,UINT32 index)
{
    SURFACE *source=&a->CarouselTile[page][index];
    UINTN count=(UINTN)source->Width*source->Height,p;
    UINT32 level;
    EFI_STATUS status;
    for(level=0;level<TINT_LEVELS;++level) {
        SURFACE *tint=&a->Tint[page][index][level];
        UINT32 factor=SIDE_OPACITY+(UINT32)((255U-SIDE_OPACITY)*level+15U)/31U;
        status=allocate_surface(a,tint,source->Width,source->Height);
        if(EFI_ERROR(status)) return status;
        a->CacheBytes+=count*4;
        for(p=0;p<count;++p) {
            PIXEL v=source->Pixels[p];
            v.Blue=(UINT8)div255((UINT32)v.Blue*factor);
            v.Green=(UINT8)div255((UINT32)v.Green*factor);
            v.Red=(UINT8)div255((UINT32)v.Red*factor);
            tint->Pixels[p]=v; /* source alpha is unchanged */
        }
    }
    return EFI_SUCCESS;
}
'@
$s=$s.Insert($a,$build+"`n")
$s=$s.Replace('        status=index_tile_rows(a,page,i);'+"`n"+'        if(EFI_ERROR(status)) return status;','        status=index_tile_rows(a,page,i);'+"`n"+'        if(EFI_ERROR(status)) return status;'+"`n"+'        status=build_tints(a,page,i);'+"`n"+'        if(EFI_ERROR(status)) return status;')
$s=$s.Replace('static void composite_tile(APP *a,UINT32 page,UINT32 index,INT32 x,INT32 y,UINT32 opacity,RECT clip)','static void composite_tile(APP *a,UINT32 page,UINT32 index,UINT32 level,INT32 x,INT32 y,UINT32 opacity,RECT clip)')
$s=$s.Replace('    const SURFACE *tile=&a->CarouselTile[page][index];'+"`n"+'    const TILE_ROW *rows=a->TileRows[page][index];','    const SURFACE *tile=&a->Tint[page][index][level];'+"`n"+'    const TILE_ROW *rows=a->TileRows[page][index];')
$s=$s.Replace('            UINT32 opacity=position_opacity(dx);'+"`n"+'            if(opacity) composite_tile(a,a->Tools?1:0,i,','            UINT32 level=tint_level(dx),opacity=edge_opacity(dx);'+"`n"+'            if(opacity) composite_tile(a,a->Tools?1:0,i,level,')
$s=$s.Replace('            status=free_surface(a,&a->CarouselTile[i][j],status);'+"`n"+'            if(a->TileRows[i][j]) status=keep_error(status,app_free(a,a->TileRows[i][j]));','            UINT32 level;'+"`n"+'            status=free_surface(a,&a->CarouselTile[i][j],status);'+"`n"+'            for(level=0;level<TINT_LEVELS;++level) status=free_surface(a,&a->Tint[i][j][level],status);'+"`n"+'            if(a->TileRows[i][j]) status=keep_error(status,app_free(a,a->TileRows[i][j]));')
$a=$s.IndexOf('static UINT32 position_opacity('); $b=$s.IndexOf('static UINT64 read_tsc(void);',$a)
if($a -lt 0 -or $b -lt 0) { throw 'Old opacity block missing' }
$s=$s.Remove($a,$b-$a)
[IO.File]::WriteAllText($p,$s,[Text.UTF8Encoding]::new($false))
Get-FileHash -Algorithm SHA256 -LiteralPath $p | Select-Object Hash | ConvertTo-Json -Compress
