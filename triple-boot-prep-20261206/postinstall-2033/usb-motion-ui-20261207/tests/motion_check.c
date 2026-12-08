#include "../src/motion.h"
int main(void) {
    TBUI_MOTION m;
    INT64 samples[7];
    UINT64 times[7]={0,16000,40000,80000,120000,160000,200000};
    unsigned int i;
    tbui_motion_init(&m,0);
    tbui_motion_retarget(&m,112*TBUI_FP_ONE,0);
    for(i=0;i<7;i++)samples[i]=tbui_motion_sample(&m,times[i]);
    if(samples[0]!=0 || samples[6]!=112*TBUI_FP_ONE || m.Active)return 1;
    for(i=1;i<7;i++)if(samples[i]<=samples[i-1])return 2;
    tbui_motion_init(&m,0);
    tbui_motion_retarget(&m,112*TBUI_FP_ONE,1000);
    INT64 current=tbui_motion_sample(&m,51000);
    tbui_motion_retarget(&m,224*TBUI_FP_ONE,51000);
    if(m.From!=current || tbui_motion_sample(&m,51000)!=current)return 3;
    if(tbui_motion_sample(&m,251000)!=224*TBUI_FP_ONE)return 4;
    tbui_motion_retarget(&m,0,251000);
    INT64 reverse=tbui_motion_sample(&m,291000);
    if(reverse>=224*TBUI_FP_ONE || reverse<=0)return 5;
    tbui_motion_retarget(&m,336*TBUI_FP_ONE,291000);
    if(m.From!=reverse || tbui_motion_sample(&m,291000)!=reverse)return 6;
    if(tbui_motion_sample(&m,491000)!=336*TBUI_FP_ONE)return 7;
    tbui_motion_retarget(&m,336*TBUI_FP_ONE,500000);
    if(m.Active)return 8;
    return 0;
}
