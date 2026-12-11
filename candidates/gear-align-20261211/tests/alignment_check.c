/* Check the actual generated medallion against the ring's screen anchor. */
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
int main(void)
{
    static const UINT32 scales[]={32768,40960,52428,65536,73728,81920,88473,98304,106496,114688,131072};
    UINT32 i,failures=0;
    for(i=0;i<sizeof(scales)/sizeof(scales[0]);++i) {
        APP a={0}; SURFACE tile; INT32 x,y,left=100000,top=100000,right=-1,bottom=-1;
        INT32 expected_x,expected_y,actual_x,actual_y;
        a.Scale=scales[i]; a.OriginX=17; a.OriginY=29;
        tile=(SURFACE){0,(UINT32)scaled(&a,192),(UINT32)scaled(&a,224)};
        tile.Pixels=calloc((size_t)tile.Width*tile.Height,sizeof(PIXEL));
        if(!tile.Pixels)return 3;
        style_gear_tile(&a,&tile);
        for(y=0;y<(INT32)tile.Height;++y)for(x=0;x<(INT32)tile.Width;++x)
            if(tile.Pixels[(UINTN)y*tile.Width+x].Reserved) {
                if(x<left)left=x;if(x>right)right=x;if(y<top)top=y;if(y>bottom)bottom=y;
            }
        expected_x=screen_x(&a,640);expected_y=screen_y(&a,360);
        actual_x=screen_x(&a,640)-scaled(&a,96)+(left+right)/2;
        actual_y=screen_y(&a,276)+(top+bottom)/2;
        if(actual_x!=expected_x || actual_y!=expected_y)++failures;
        printf("ALIGN scale_q16=%u expected=(%d,%d) actual=(%d,%d) offset=(%d,%d)\n",
            scales[i],expected_x,expected_y,actual_x,actual_y,actual_x-expected_x,actual_y-expected_y);
        free(tile.Pixels);
    }
    printf("RESULT alignment_scales=%u failures=%u\n",(unsigned)(sizeof(scales)/sizeof(scales[0])),failures);
    return failures?1:0;
}
