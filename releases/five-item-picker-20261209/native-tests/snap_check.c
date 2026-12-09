/* RAM-only regression of the actual spring implementation. */
#include <stdio.h>
#include <stdlib.h>
#include "../src/snap.h"
static unsigned checks;
#define CHECK(x) do { ++checks;if(!(x)){fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x);return 1;} } while(0)
int main(void)
{
    TBUI_MOTION m;TBUI_SNAP s;UINT64 now;INT64 peak=0,gain=0;
    tbui_motion_init(&m,0);tbui_snap_init(&s,0);
    tbui_motion_retarget(&m,240*TBUI_FP_ONE,0);s.Direction=1;s.Active=EFI_TRUE;
    for(now=1000;now<=2000000;now+=1000) {
        tbui_motion_sample(&m,now);tbui_snap_sample(&s,&m,now);
        if(s.X>peak)peak=s.X;if(s.Gain>gain)gain=s.Gain;
        CHECK(tbui_snap_abs(s.X)<32*TBUI_FP_ONE);
        CHECK(s.Gain>-TBUI_FP_ONE/4 && s.Gain<5*TBUI_FP_ONE/4);
    }
    CHECK(peak>20*TBUI_FP_ONE);CHECK(gain>9*TBUI_FP_ONE/10);
    CHECK(!s.Active && s.X==0 && s.Gain==0);
    tbui_motion_init(&m,0);tbui_snap_init(&s,0);
    tbui_motion_retarget(&m,240*TBUI_FP_ONE,0);
    for(now=8333;now<140000;now+=8333){tbui_motion_sample(&m,now);tbui_snap_sample(&s,&m,now);}
    {
        INT64 x=s.X,v=s.VX,g=s.Gain;UINT64 at=now-8333;
        tbui_motion_retarget(&m,0,at);s.Direction=-1;s.Active=EFI_TRUE;
        CHECK(s.X==x && s.VX==v && s.Gain==g);
        for(now=at+8333;now<at+2000000;now+=8333){
            tbui_motion_sample(&m,now);tbui_snap_sample(&s,&m,now);
            CHECK(tbui_snap_abs(s.X)<32*TBUI_FP_ONE);
        }
        CHECK(!s.Active && s.X==0 && m.Current==0);
    }
    tbui_motion_init(&m,0);tbui_snap_init(&s,0);
    tbui_motion_retarget(&m,240*TBUI_FP_ONE,0);
    /* Long render stalls remain bounded; next samples converge without NaN/overflow. */
    tbui_motion_sample(&m,10000000);tbui_snap_sample(&s,&m,10000000);
    CHECK(!s.Active && s.X==0 && s.Gain==0);
    {
        TBUI_MOTION slowm,fastm;TBUI_SNAP slow,fast;
        tbui_motion_init(&slowm,0);tbui_motion_init(&fastm,0);
        tbui_snap_init(&slow,0);tbui_snap_init(&fast,0);
        tbui_motion_retarget(&slowm,240*TBUI_FP_ONE,0);
        tbui_motion_retarget(&fastm,240*TBUI_FP_ONE,0);
        for(now=1000;now<=200000;now+=1000){tbui_motion_sample(&fastm,now);tbui_snap_sample(&fast,&fastm,now);}
        tbui_motion_sample(&slowm,200000);tbui_snap_sample(&slow,&slowm,200000);
        CHECK(tbui_snap_abs(slow.X-fast.X)<TBUI_FP_ONE);
        CHECK(tbui_snap_abs(slow.Gain-fast.Gain)<TBUI_FP_ONE/20);
        CHECK(slow.X>20*TBUI_FP_ONE);
    }
    printf("PASS spring attraction, bounds, reversal continuity, settling, slow frames and long stall: %u checks\n",checks);
    return 0;
}
