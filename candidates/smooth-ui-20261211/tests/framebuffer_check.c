/* RAM-only BGRX framebuffer presentation: no device address is ever supplied.
 * Valid metadata points to guarded malloc RAM with padded stride. Invalid
 * metadata deliberately uses address 1; a dereference is a hard native failure. */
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
#define TEST_WIDTH 640U
#define TEST_HEIGHT 400U
#define STRIDE (TEST_WIDTH+7U)
#define GUARD 64U
static UINT32 checks,failures,blts;
static EFI_STATUS blt_status;
static APP app;
static EFI_GRAPHICS_OUTPUT_PROTOCOL gop;
static EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE mode;
static EFI_GRAPHICS_OUTPUT_MODE_INFORMATION info;
static UINT8 *raw_fb,*raw_frame,*expected_fb;
static UINTN fb_bytes=(UINTN)STRIDE*TEST_HEIGHT*4,frame_bytes=(UINTN)TEST_WIDTH*TEST_HEIGHT*4;
static RECT request={17,23,301,137};
#define CHECK(e) do { ++checks; if(!(e)) { ++failures; printf("FAIL %s line=%d\n",#e,__LINE__); } } while(0)
static EFI_STATUS EFIAPI blt(EFI_GRAPHICS_OUTPUT_PROTOCOL *g,PIXEL *buffer,UINT32 operation,
    UINTN sx,UINTN sy,UINTN dx,UINTN dy,UINTN width,UINTN height,UINTN delta)
{
    ++blts; CHECK(g==&gop && buffer==app.Frame.Pixels && operation==EFI_BLT_BUFFER_TO_VIDEO);
    CHECK(sx==(UINTN)request.X && dx==sx && sy==(UINTN)request.Y && dy==sy);
    CHECK(width==(UINTN)request.W && height==(UINTN)request.H && delta==TEST_WIDTH*4U);
    return blt_status;
}
static void check_guards(void)
{
    UINT32 i; int good=1;
    for(i=0;i<GUARD;++i) if(raw_fb[i]!=0xa5 || raw_fb[GUARD+fb_bytes+i]!=0x5a ||
        raw_frame[i]!=0xa5 || raw_frame[GUARD+frame_bytes+i]!=0x5a) good=0;
    CHECK(good);
}
static void seed(void)
{
    UINTN i; memset(&app,0,sizeof(app)); memset(&gop,0,sizeof(gop));
    memset(&mode,0,sizeof(mode)); memset(&info,0,sizeof(info));
    memset(raw_fb,0xa5,GUARD); memset(raw_fb+GUARD,0x6b,(size_t)fb_bytes); memset(raw_fb+GUARD+fb_bytes,0x5a,GUARD);
    memset(raw_frame,0xa5,GUARD); memset(raw_frame+GUARD+frame_bytes,0x5a,GUARD);
    app.Frame=(SURFACE){(PIXEL *)(raw_frame+GUARD),TEST_WIDTH,TEST_HEIGHT};
    for(i=0;i<(UINTN)TEST_WIDTH*TEST_HEIGHT;++i) app.Frame.Pixels[i]=(PIXEL){(UINT8)i,(UINT8)(i>>3),(UINT8)(i>>7),(UINT8)(0x80+(i%113))};
    app.Gop=&gop; gop.Mode=&mode; gop.Blt=blt;
    info.HorizontalResolution=TEST_WIDTH; info.VerticalResolution=TEST_HEIGHT; info.PixelFormat=1; info.PixelsPerScanLine=STRIDE;
    mode.Info=&info; mode.SizeOfInfo=sizeof(info); mode.Mode=3;
    mode.FrameBufferBase=(UINT64)(UINTN)(raw_fb+GUARD); mode.FrameBufferSize=fb_bytes;
    framebuffer_setup(&app); blts=0; blt_status=EFI_SUCCESS;
}
static void direct_copy_tests(void)
{
    UINT32 x,y; RECT cases[]={{17,23,301,137},{0,0,1,1},{(INT32)TEST_WIDTH-1,(INT32)TEST_HEIGHT-1,1,1},{0,0,TEST_WIDTH,TEST_HEIGHT}};
    UINT32 k;
    for(k=0;k<sizeof(cases)/sizeof(cases[0]);++k) {
        seed(); request=cases[k]; CHECK(app.Direct && framebuffer_usable(&app));
        memcpy(expected_fb,raw_fb+GUARD,(size_t)fb_bytes);
        for(y=(UINT32)request.Y;y<(UINT32)(request.Y+request.H);++y)
            memcpy(expected_fb+((UINTN)y*STRIDE+request.X)*4,app.Frame.Pixels+(UINTN)y*TEST_WIDTH+request.X,(size_t)request.W*4);
        CHECK(present_region(&app,request)==EFI_SUCCESS && app.DisplayTouched && !blts);
        CHECK(!memcmp(raw_fb+GUARD,expected_fb,(size_t)fb_bytes));
        for(y=0;y<TEST_HEIGHT;++y) for(x=TEST_WIDTH;x<STRIDE;++x)
            CHECK(!memcmp(raw_fb+GUARD+((UINTN)y*STRIDE+x)*4,"kkkk",4));
        check_guards();
    }
}
static void fallback_tests(void)
{
    UINT32 which;
    for(which=0;which<17;++which) {
        seed(); request=(RECT){17,23,301,137};
        /* Unusable metadata must be rejected before any pointer arithmetic or
         * destination access; the callback alone observes a valid RAM source. */
        switch(which) {
        case 0: mode.FrameBufferSize=app.FrameBufferSize=((UINT64)(TEST_HEIGHT-1)*STRIDE+TEST_WIDTH)*4-1; break;
        case 1: info.PixelsPerScanLine=app.Stride=TEST_WIDTH-1; break;
        case 2: mode.FrameBufferBase=app.FrameBufferBase=0; break;
        case 3: mode.FrameBufferBase=app.FrameBufferBase=1; break;
        case 4: info.PixelFormat=app.PixelFormat=0; break;
        case 5: info.PixelFormat=app.PixelFormat=2; break;
        case 6: info.PixelFormat=app.PixelFormat=3; break;
        case 7: ++mode.Mode; break;
        case 8: ++info.HorizontalResolution; break;
        case 9: ++info.VerticalResolution; break;
        case 10: ++info.PixelsPerScanLine; break;
        case 11: mode.FrameBufferBase+=4; break;
        case 12: --mode.FrameBufferSize; break;
        case 13: mode.SizeOfInfo=sizeof(info)-1; break;
        case 14: info.PixelsPerScanLine=app.Stride=0; break;
        case 15: mode.FrameBufferBase=app.FrameBufferBase=~0ULL-3; break;
        default: mode.FrameBufferBase=app.FrameBufferBase=(UINT64)(UINTN)(raw_fb+GUARD)+1; break;
        }
        CHECK(!framebuffer_usable(&app));
        memcpy(expected_fb,raw_fb+GUARD,(size_t)fb_bytes);
        CHECK(present_region(&app,request)==EFI_SUCCESS && blts==1);
        CHECK(!memcmp(raw_fb+GUARD,expected_fb,(size_t)fb_bytes)); check_guards();
        blt_status=EFIERR(31); CHECK(present_region(&app,request)==EFIERR(31) && blts==2);
        CHECK(!memcmp(raw_fb+GUARD,expected_fb,(size_t)fb_bytes)); check_guards();
    }
    seed(); app.Direct=EFI_FALSE; request=(RECT){17,23,301,137}; blt_status=EFI_DEVICE_ERROR;
    CHECK(present_region(&app,request)==EFI_DEVICE_ERROR && blts==1); check_guards();
}
int main(void)
{
    raw_fb=malloc((size_t)fb_bytes+2*GUARD); raw_frame=malloc((size_t)frame_bytes+2*GUARD); expected_fb=malloc((size_t)fb_bytes);
    if(!raw_fb || !raw_frame || !expected_fb) return 3;
    direct_copy_tests(); fallback_tests();
    free(raw_fb); free(raw_frame); free(expected_fb);
    printf("RESULT framebuffer_checks=%u failures=%u direct_cases=4 fallback_cases=17 padded_stride=%u\n",checks,failures,STRIDE);
    return failures?1:0;
}
