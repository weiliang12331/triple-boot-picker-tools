/* Temporal and transfer-area regression; no EFI entry/hardware/file access. */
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
static UINT32 failures, checks;
#define CHECK(e) do { ++checks; if(!(e)) { ++failures; printf("FAIL %s line=%d\n",#e,__LINE__); } } while(0)
static void seed(APP *a)
{
    memset(a,0,sizeof(*a)); a->Scale=2*FP;
    a->Frame.Width=2560; a->Frame.Height=1600;
    a->MotionRect=logical_rect(a,183,248,914,253);
    a->SnapBounds=logical_rect(a,508,248,264,224);
    a->ConInEx=(void *)1;
    tbui_motion_init(&a->MainX,0); tbui_motion_init(&a->ToolsX,0);
    tbui_motion_init(&a->ToolWeight,0); tbui_snap_init(&a->Snap,0);
}
static int equal_rect(RECT a,RECT b)
{ return a.X==b.X && a.Y==b.Y && a.W==b.W && a.H==b.H; }
static RECT hull(DIRTY *d)
{
    UINT32 i; RECT r=d->R[0];
    for(i=1;i<d->Count;++i) {
        RECT p=d->R[i]; INT32 right=maximum(r.X+r.W,p.X+p.W),bottom=maximum(r.Y+r.H,p.Y+p.H);
        r.X=minimum(r.X,p.X); r.Y=minimum(r.Y,p.Y); r.W=right-r.X; r.H=bottom-r.Y;
    }
    return r;
}
static void transfer_test(void)
{
    APP a; DIRTY dirty={0}; EFI_KEY_DATA key={0}; const char *choice=0; RECT uploaded;
    seed(&a); key.Key.ScanCode=3;
    CHECK(handle_key(&a,&key,1000,&choice)==EFI_NOT_READY && !choice);
    add_motion_dirty(&a,&dirty,EFI_FALSE,EFI_FALSE,EFI_FALSE,1000);
    CHECK(dirty.Count>0); uploaded=hull(&dirty);
    printf("TRANSFER motion_pixels=%llu upload_pixels=%llu top=%d bottom=%d\n",
        (UINT64)a.MotionRect.W*a.MotionRect.H,(UINT64)uploaded.W*uploaded.H,uploaded.Y,uploaded.Y+uploaded.H);
    CHECK(uploaded.X==a.MotionRect.X && uploaded.Y==a.MotionRect.Y &&
          uploaded.W==a.MotionRect.W && uploaded.H==a.MotionRect.H);
    CHECK(!a.NeedsRedraw);
    a.Notice=1; dirty.Count=0;
    CHECK(handle_key(&a,&key,2000,&choice)==EFI_NOT_READY);
    add_motion_dirty(&a,&dirty,EFI_TRUE,EFI_TRUE,EFI_FALSE,2000);
    uploaded=hull(&dirty);
    CHECK(a.Notice==0 && a.NeedsFooterRedraw && !a.NeedsRedraw);
    CHECK(uploaded.Y==a.MotionRect.Y && uploaded.Y+uploaded.H==screen_y(&a,672));
    seed(&a); dirty.Count=0; a.Notice=1; key.Key.ScanCode=0; key.Key.UnicodeChar='x';
    CHECK(handle_key(&a,&key,3000,&choice)==EFI_NOT_READY);
    add_motion_dirty(&a,&dirty,EFI_FALSE,EFI_FALSE,EFI_FALSE,3000);
    CHECK(dirty.Count==1 && equal_rect(dirty.R[0],logical_rect(&a,180,630,920,42)));
}
static void retarget_test(void)
{
    APP direct, sampled; EFI_KEY_DATA key={0}; const char *choice=0;
    seed(&direct); key.Key.ScanCode=3;
    CHECK(handle_key(&direct,&key,1000,&choice)==EFI_NOT_READY);
    sample_motion(&direct,101000); sampled=direct;
    /* A key at t must not change spring history earlier than t. */
    sample_motion(&sampled,191000);
    key.Key.ScanCode=4;
    CHECK(handle_key(&direct,&key,191000,&choice)==EFI_NOT_READY);
    sample_motion(&direct,191000);
    CHECK(handle_key(&sampled,&key,191000,&choice)==EFI_NOT_READY);
    sample_motion(&sampled,191000);
    printf("RETARGET direct_x=%lld reference_x=%lld direct_gain=%lld reference_gain=%lld\n",
        direct.Snap.X,sampled.Snap.X,direct.Snap.Gain,sampled.Snap.Gain);
    CHECK(direct.Snap.X==sampled.Snap.X && direct.Snap.VX==sampled.Snap.VX &&
          direct.Snap.Gain==sampled.Snap.Gain && direct.Snap.VGain==sampled.Snap.VGain);
    CHECK(direct.MainX.Current==sampled.MainX.Current && direct.MainX.To==sampled.MainX.To);
    sample_motion(&direct,251000); sample_motion(&sampled,251000);
    CHECK(direct.Snap.X==sampled.Snap.X && direct.Snap.Gain==sampled.Snap.Gain);
}
int main(void)
{
    transfer_test(); retarget_test();
    {
        APP a; DIRTY dirty={0}; EFI_KEY_DATA key={0}; const char *choice=0;
        seed(&a); key.Key.UnicodeChar='x';
        CHECK(handle_key(&a,&key,1000,&choice)==EFI_NOT_READY && !a.NeedsRedraw);
        add_motion_dirty(&a,&dirty,EFI_FALSE,EFI_FALSE,EFI_FALSE,1000);
        CHECK(dirty.Count==0);
        a.Tools=a.LastTools=EFI_TRUE; a.Selection=2; key.Key.UnicodeChar=13;
        key.KeyState.KeyShiftState=EFI_SHIFT_STATE_VALID|EFI_LEFT_CONTROL_PRESSED;
        CHECK(handle_key(&a,&key,2000,&choice)==EFI_NOT_READY && a.Notice==3 &&
              a.NeedsFooterRedraw && !a.NeedsRedraw);
        dirty.Count=0; add_motion_dirty(&a,&dirty,EFI_FALSE,EFI_FALSE,EFI_FALSE,2000);
        CHECK(dirty.Count==1);
        { RECT r=dirty.R[0],footer=logical_rect(&a,180,630,920,42);
          CHECK(equal_rect(r,footer)); CHECK((UINT64)r.W*r.H==154560ULL); }
    }
    printf("RESULT transition_checks=%u failures=%u\n",checks,failures);
    return failures?1:0;
}
