/* Real TBUI tools artwork, resampled by the C compositor at eleven scales.
 * Pixel-edge centres use doubled coordinates: 1 unit is half a physical pixel.
 * Integer placement can quantize a half-pixel centre by <=0.5 px; the source
 * radius/bilinear alpha-bound quantization contributes at most another 0.5 px. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define memcpy tbui_memcpy
#define memset tbui_memset
#define memmove tbui_memmove
#include "../src/picker.c"
#undef memcpy
#undef memset
#undef memmove
static UINT32 checks,failures;
#define CHECK(e) do { ++checks; if(!(e)) { ++failures; printf("FAIL %s line=%d\n",#e,__LINE__); } } while(0)
static EFI_STATUS EFIAPI allocate(UINT32 type,UINTN size,void **out)
{ (void)type; *out=malloc((size_t)size); return *out?EFI_SUCCESS:EFI_OUT_OF_RESOURCES; }
static EFI_STATUS EFIAPI release_pool(void *p) { free(p); return EFI_SUCCESS; }
int main(int argc,char **argv)
{
    static const UINT32 scales[]={32768,40960,52428,65536,73728,81920,88473,98304,106496,114688,131072};
    APP a={0}; EFI_BOOT_SERVICES boot={0}; FILE *f; long length; UINT32 i;
    if(argc!=2) { fprintf(stderr,"usage: alignment_check.exe LOCAL_ASSETS_BIN\n"); return 3; }
    boot.AllocatePool=allocate; boot.FreePool=release_pool; a.Boot=&boot;
    f=fopen(argv[1],"rb"); if(!f) return 3;
    if(fseek(f,0,SEEK_END) || (length=ftell(f))<216 || length>(long)ASSET_LIMIT || fseek(f,0,SEEK_SET)) return 3;
    a.AssetBytes=malloc((size_t)length); if(!a.AssetBytes) return 3; a.AssetLength=(UINTN)length;
    if(fread(a.AssetBytes,1,(size_t)length,f)!=(size_t)length || fclose(f)) return 3;
    CHECK(validate_assets(&a)==EFI_SUCCESS);
    CHECK(a.Assets[13].Width==384 && a.Assets[13].Height==448);
    if(failures) { free(a.AssetBytes); return 1; }
    premultiply_assets(&a);
    for(i=0;i<sizeof(scales)/sizeof(scales[0]);++i) {
        SURFACE tile={0}; INT32 x,y,left=100000,top=100000,right=-1,bottom=-1;
        INT32 actual_x2,actual_y2,expected_x2,expected_y2,dx2,dy2;
        a.Scale=scales[i]; a.OriginX=17; a.OriginY=29;
        CHECK(resample(&a,&tile,&a.Assets[13],0,0,384,448,(UINT32)scaled(&a,192),(UINT32)scaled(&a,224))==EFI_SUCCESS);
        if(!tile.Pixels) return 3;
        /* Body only: embedded/replacement label begins below logical y150. */
        for(y=0;y<scaled(&a,150) && y<(INT32)tile.Height;++y) for(x=0;x<(INT32)tile.Width;++x)
            if(tile.Pixels[(UINTN)y*tile.Width+x].Reserved) {
                if(x<left)left=x; if(x>right)right=x; if(y<top)top=y; if(y>bottom)bottom=y;
            }
        CHECK(left<=right && top<=bottom);
        expected_x2=2*screen_x(&a,640); expected_y2=2*screen_y(&a,360);
        actual_x2=2*(screen_x(&a,640)-tile_anchor_x(&tile))+left+right+1;
        actual_y2=2*(screen_y(&a,360)-tile_anchor_y(&tile))+top+bottom+1;
        dx2=actual_x2-expected_x2; dy2=actual_y2-expected_y2;
        /* <=1 px including documented alpha-bound quantization, never >1 px. */
        CHECK(abs(dx2)<=2 && abs(dy2)<=2);
        /* The analytical source anchor itself has only nearest-pixel rounding. */
        CHECK(abs((INT32)tile.Width-2*tile_anchor_x(&tile))<=1);
        CHECK(llabs((INT64)tile.Height*168-(INT64)tile_anchor_y(&tile)*448)<=224);
        printf("ALIGN real_asset=13 scale_q16=%u bbox=(%d,%d,%d,%d) centre_offset_halfpx=(%d,%d) limit_halfpx=2\n",
            scales[i],left,top,right,bottom,dx2,dy2);
        CHECK(app_free(&a,tile.Pixels)==EFI_SUCCESS);
    }
    free(a.AssetBytes); CHECK(!a.OwnedBytes);
    printf("RESULT alignment_scales=11 real_assets=1 checks=%u failures=%u\n",checks,failures);
    return failures?1:0;
}
