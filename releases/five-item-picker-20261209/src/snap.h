#ifndef TBUI_SNAP_H
#define TBUI_SNAP_H
#include "motion.h"
/* Q16.16 damped spring: same 34 rad/s, 0.67 damping as the approved
 * browser preview. Time is monotonic; subdivision is bounded to 4.167ms.
 * Retargets preserve both displacement and velocity. No heap or file I/O. */
typedef struct {
    INT64 X, VX, Gain, VGain;
    UINT64 LastUs;
    INT32 Direction;
    BOOLEAN Active;
} TBUI_SNAP;
static INT64 tbui_snap_abs(INT64 n) { return n<0?-n:n; }
static void tbui_snap_init(TBUI_SNAP *s,UINT64 now)
{ s->X=s->VX=s->Gain=s->VGain=0; s->LastUs=now; s->Direction=1; s->Active=EFI_FALSE; }
static void tbui_snap_step(INT64 *value,INT64 *velocity,INT64 goal,UINT64 dt)
{
    INT64 acceleration=1156*(goal-*value)-4556*(*velocity)/100;
    *velocity+=acceleration*(INT64)dt/1000000;
    *value+=(*velocity)*(INT64)dt/1000000;
}
static void tbui_snap_sample(TBUI_SNAP *s,const TBUI_MOTION *motion,UINT64 now)
{
    UINT64 dt=now>=s->LastUs?now-s->LastUs:0;
    UINT64 at;
    s->LastUs=now;
    /* Catch up actual elapsed time. For an exceptional >2s firmware stall,
     * integrate the final 2s: this covers the whole 360ms curve and more than
     * 1.6s of damping, while bounding the loop to 480 substeps. */
    if(dt>2000000)dt=2000000;
    at=now-dt;
    while(dt) {
        UINT64 step=dt>4167?4167:dt;
        INT64 pull=0,goal_x;
        dt-=step;at+=step;
        if(motion->From!=motion->To && motion->DurationUs && at>=motion->StartedUs) {
            UINT64 elapsed=at-motion->StartedUs;
            if(elapsed<motion->DurationUs) {
                INT64 t=(INT64)(elapsed*TBUI_FP_ONE/motion->DurationUs);
                INT64 p=t*(TBUI_FP_ONE-t)/TBUI_FP_ONE;
                /* Bhaskara's bounded sine approximation, zero at both ends. */
                pull=16*p*TBUI_FP_ONE/(5*TBUI_FP_ONE-4*p);
            }
        }
        goal_x=(INT64)s->Direction*24*pull;
        tbui_snap_step(&s->X,&s->VX,goal_x,step);
        tbui_snap_step(&s->Gain,&s->VGain,pull,step);
    }
    s->Active=motion->Active || tbui_snap_abs(s->X)>1638 ||
        tbui_snap_abs(s->VX)>7864 || tbui_snap_abs(s->Gain)>200 || tbui_snap_abs(s->VGain)>1600;
    if(!s->Active) { s->X=s->VX=s->Gain=s->VGain=0; }
}
#endif
