/* Host-side checks for the production scalar/SSE2 renderer; no firmware/port I/O. */
#include "../src/picker.c"
extern int printf(const char *, ...);
static UINT32 random_state=0x20261207U;
static UINT32 next_random(void)
{
    random_state^=random_state<<13; random_state^=random_state>>17; random_state^=random_state<<5;
    return random_state;
}
static PIXEL random_premultiplied(void)
{
    PIXEL p;
    p.Reserved=(UINT8)next_random();
    p.Red=(UINT8)(next_random()%((UINT32)p.Reserved+1));
    p.Green=(UINT8)(next_random()%((UINT32)p.Reserved+1));
    p.Blue=(UINT8)(next_random()%((UINT32)p.Reserved+1));
    return p;
}
int main(void)
{
    PIXEL source[67],second[67],original[67],scalar[67],simd[67];
    UINT32 test,opacity,i,over;
    APP app;
    EFI_GRAPHICS_OUTPUT_PROTOCOL gop;
    EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE mode;
    EFI_GRAPHICS_OUTPUT_MODE_INFORMATION info;
    for(test=0;test<1000;++test) {
        for(i=0;i<67;++i) { source[i]=random_premultiplied(); second[i]=random_premultiplied(); original[i]=random_premultiplied(); }
        if(test%4==0) for(i=0;i<67;++i) { second[i].Reserved=255; }
        if(test%4==1) for(i=0;i<67;++i) { memset(second+i,0,sizeof(PIXEL)); }
        for(opacity=0;opacity<=255;++opacity) {
            memcpy(scalar,original,sizeof(scalar)); memcpy(simd,original,sizeof(simd));
            for(i=0;i<67;++i) blend_pixel(scalar+i,source+i,opacity);
            blend_span(simd,source,67,opacity);
            if(!bytes_equal(scalar,simd,sizeof(scalar))) { printf("FAIL source-over test=%u opacity=%u\n",test,opacity); return 1; }
            memcpy(scalar,original,sizeof(scalar)); memcpy(simd,original,sizeof(simd));
            for(i=0;i<67;++i) { blend_pixel(scalar+i,source+i,opacity); blend_pixel(scalar+i,second+i,255); }
            covered_span(simd,source,second,67,opacity);
            if(!bytes_equal(scalar,simd,sizeof(scalar))) { printf("FAIL fused glass/foreground test=%u opacity=%u\n",test,opacity); return 10; }
            for(over=0;over<2;++over) {
                memcpy(scalar,original,sizeof(scalar)); memcpy(simd,original,sizeof(simd));
                for(i=0;i<67;++i) {
                    PIXEL mixed=mix_pixel(source[i],second[i],opacity);
                    if(over) blend_pixel(scalar+i,&mixed,255); else scalar[i]=mixed;
                }
                mix_span(simd,source,second,67,opacity,(BOOLEAN)over);
                if(!bytes_equal(scalar,simd,sizeof(scalar))) { printf("FAIL crossfade test=%u opacity=%u over=%u\n",test,opacity,over); return 2; }
            }
        }
    }
    memset(&app,0,sizeof(app)); memset(&gop,0,sizeof(gop)); memset(&mode,0,sizeof(mode)); memset(&info,0,sizeof(info));
    app.Gop=&gop; gop.Mode=&mode; mode.Info=&info;
    info.HorizontalResolution=1280; info.VerticalResolution=800; info.PixelsPerScanLine=1280;
    info.PixelFormat=1; mode.FrameBufferBase=0x100000; mode.FrameBufferSize=1280ULL*800*4;
    framebuffer_setup(&app); if(!app.Direct) return 3;
    info.PixelsPerScanLine=1279; framebuffer_setup(&app); if(app.Direct) return 4;
    info.PixelsPerScanLine=1280; mode.FrameBufferSize-=1; framebuffer_setup(&app); if(app.Direct) return 5;
    mode.FrameBufferSize+=1; mode.FrameBufferBase=~0ULL-1024; framebuffer_setup(&app); if(app.Direct) return 6;
    mode.FrameBufferBase=0x100000; info.PixelFormat=2; framebuffer_setup(&app); if(app.Direct) return 7;
    info.PixelFormat=3; framebuffer_setup(&app); if(app.Direct) return 8;
    for(i=0;i<67;++i) ((UINT32 *)source)[i]=next_random();
    copy_rgbx((UINT32 *)simd,(const UINT32 *)source,67);
    for(i=0;i<67;++i) {
        UINT32 p=((UINT32 *)source)[i],expected=(p&0xff00ff00U)|((p&255U)<<16)|((p&0xff0000U)>>16);
        if(((UINT32 *)simd)[i]!=expected) return 9;
    }
    printf("PASS: 51,456,000 scalar/SSE2 source-over and crossfade pixel comparisons; 17,152,000 fused glass/foreground pixel comparisons; framebuffer bounds/format guards; RGBX swaps.\n");
    return 0;
}
