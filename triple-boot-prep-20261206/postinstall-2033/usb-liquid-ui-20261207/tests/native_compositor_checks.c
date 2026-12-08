/* Compile the actual production compositor into a Windows test process.
 * Firmware entry points are never called. Covers SSE2 source-over/mix tails,
 * partial opacity, premultiplication and continuous motion retargeting. */
#include <stdio.h>
#include "../src/picker.c"
static UINT32 seed=0x19760312U;
static UINT32 random32(void) { seed=seed*1664525U+1013904223U; return seed; }
static PIXEL premult_pixel(void)
{
    PIXEL p; UINT32 alpha=random32()&255U;
    p.Reserved=(UINT8)alpha;
    p.Blue=(UINT8)div255((random32()&255U)*alpha);
    p.Green=(UINT8)div255((random32()&255U)*alpha);
    p.Red=(UINT8)div255((random32()&255U)*alpha);
    return p;
}
static int same_pixels(const PIXEL *a,const PIXEL *b,UINTN n)
{ return bytes_equal(a,b,n*sizeof(PIXEL)); }
int main(void)
{
    PIXEL source[36],other[36],dest[36],reference[36];
    UINT32 round,n,offset,opacity,i; UINT64 checked=0;
    TBUI_MOTION motion; INT64 midpoint;
    for(round=0;round<1200;++round) {
        for(i=0;i<36;++i) { source[i]=premult_pixel();other[i]=premult_pixel(); }
        for(n=1;n<=27;++n) for(offset=0;offset<4;++offset) {
            opacity=(round%9==0)?0:((round%9==1)?255:(random32()&255U));
            for(i=0;i<36;++i) dest[i]=reference[i]=premult_pixel();
            for(i=0;i<n;++i) blend_pixel(reference+offset+i,source+offset+i,opacity);
            blend_span(dest+offset,source+offset,n,opacity);
            if(!same_pixels(dest,reference,36)) { printf("FAIL source-over round=%u count=%u offset=%u opacity=%u\n",round,n,offset,opacity);return 1; }
            ++checked;
            for(i=0;i<36;++i) dest[i]=reference[i]=premult_pixel();
            for(i=0;i<n;++i) reference[offset+i]=mix_pixel(source[offset+i],other[offset+i],opacity);
            mix_span(dest+offset,source+offset,other+offset,n,opacity,EFI_FALSE);
            if(!same_pixels(dest,reference,36)) { printf("FAIL linear-mix round=%u count=%u offset=%u opacity=%u\n",round,n,offset,opacity);return 2; }
            ++checked;
            for(i=0;i<36;++i) dest[i]=reference[i]=premult_pixel();
            for(i=0;i<n;++i) { PIXEL p=mix_pixel(source[offset+i],other[offset+i],opacity);blend_pixel(reference+offset+i,&p,255); }
            mix_span(dest+offset,source+offset,other+offset,n,opacity,EFI_TRUE);
            if(!same_pixels(dest,reference,36)) { printf("FAIL mixed-source-over round=%u count=%u offset=%u opacity=%u\n",round,n,offset,opacity);return 3; }
            ++checked;
        }
    }
    tbui_motion_init(&motion,400*FP);tbui_motion_retarget(&motion,640*FP,0);
    midpoint=tbui_motion_sample(&motion,70000);
    if(midpoint<=400*FP || midpoint>=640*FP) return 4;
    tbui_motion_retarget(&motion,400*FP,70000);
    if(tbui_motion_sample(&motion,70000)!=midpoint) return 5;
    if(tbui_motion_sample(&motion,270000)!=400*FP || motion.Active) return 6;
    printf("PRODUCTION_COMPOSITOR_CHECKS_PASSED spans=%llu motionAssertions=4\n",checked);
    return 0;
}
