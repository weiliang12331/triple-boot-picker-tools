/* Temporal and exact transfer-area regression; RAM metadata only. */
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
static UINT32 failures,checks;
#define CHECK(e) do { ++checks; if(!(e)) { ++failures; printf("FAIL %s line=%d\n",#e,__LINE__); } } while(0)
static int equal_rect(RECT a,RECT b)
{ return a.X==b.X && a.Y==b.Y && a.W==b.W && a.H==b.H; }
static UINT64 area(const DIRTY *d)
{ UINT32 i; UINT64 n=0; for(i=0;i<d->Count;++i) { RECT r=dirty_at(d,i); n+=(UINT64)r.W*r.H; } return n; }
static void seed(APP *a)
{
    UINT32 page,i; memset(a,0,sizeof(*a)); a->Scale=2*FP;
    a->Frame.Width=2560; a->Frame.Height=1600;
    a->Row=logical_rect(a,183,275,914,226);
    a->MotionRect=logical_rect(a,183,248,914,253);
    a->SnapBounds=logical_rect(a,508,248,264,224);
    a->ConInEx=(void *)1;
    tbui_motion_init(&a->MainX,0); tbui_motion_init(&a->ToolsX,0);
    tbui_motion_init(&a->ToolWeight,0); tbui_snap_init(&a->Snap,0);
    /* Nonempty body/label metadata makes this exercise the tight path. Real
     * alpha bounds and full compositing are checked by render_check. */
    for(page=0;page<2;++page) for(i=0;i<(page?3U:5U);++i) {
        a->CarouselTile[page][i]=(SURFACE){0,384,448};
        a->TileBounds[page][i][0]=(RECT){64,40,256,256};
        a->TileBounds[page][i][1]=(RECT){100,328,184,32};
    }
    for(i=0;i<SNAP_SHAPES;++i) a->SnapShape[i]=(SURFACE){0,360,360};
    visual_bounds(a,&a->LastVisual);
}
static void check_partition(APP *a,const DIRTY *d,int footer)
{
    UINT32 i,j; RECT f=logical_rect(a,180,630,920,42);
    CHECK(d->Count>1 && area(d)<(UINT64)a->MotionRect.W*a->MotionRect.H+(footer?(UINT64)f.W*f.H:0));
    for(i=0;i<d->Count;++i) {
        RECT r=dirty_at(d,i);
        CHECK(nonempty(r));
        CHECK(equal_rect(intersection(r,a->MotionRect),r) || (footer && equal_rect(intersection(r,f),r)));
        for(j=0;j<i;++j) CHECK(!nonempty(intersection(r,dirty_at(d,j))));
    }
}
static void transfer_test(void)
{
    APP a; DIRTY dirty={0}; EFI_KEY_DATA key={0}; const char *choice=0;
    seed(&a); key.Key.ScanCode=3;
    CHECK(handle_key(&a,&key,1000,&choice)==EFI_NOT_READY && !choice);
    sample_motion(&a,41000); add_motion_dirty(&a,&dirty,EFI_FALSE,EFI_FALSE,EFI_FALSE,41000);
    check_partition(&a,&dirty,0); CHECK(!a.NeedsRedraw);
    printf("TRANSFER motion_pixels=%llu exact_upload_pixels=%llu rects=%u\n",
        (UINT64)a.MotionRect.W*a.MotionRect.H,area(&dirty),dirty.Count);
    a.Notice=1; dirty.Count=0;
    CHECK(handle_key(&a,&key,51000,&choice)==EFI_NOT_READY);
    add_motion_dirty(&a,&dirty,EFI_TRUE,EFI_TRUE,EFI_FALSE,51000);
    CHECK(a.Notice==0 && a.NeedsFooterRedraw && !a.NeedsRedraw); check_partition(&a,&dirty,1);
    seed(&a); dirty.Count=0; a.Notice=1; key.Key.ScanCode=0; key.Key.UnicodeChar='x';
    CHECK(handle_key(&a,&key,61000,&choice)==EFI_NOT_READY);
    add_motion_dirty(&a,&dirty,EFI_FALSE,EFI_FALSE,EFI_FALSE,61000);
    CHECK(dirty.Count==1 && equal_rect(dirty_at(&dirty,0),logical_rect(&a,180,630,920,42)));
}
static void retarget_test(void)
{
    APP direct,sampled; EFI_KEY_DATA key={0}; const char *choice=0;
    seed(&direct); key.Key.ScanCode=3;
    CHECK(handle_key(&direct,&key,1000,&choice)==EFI_NOT_READY);
    sample_motion(&direct,101000); sampled=direct;
    sample_motion(&sampled,191000); key.Key.ScanCode=4;
    CHECK(handle_key(&direct,&key,191000,&choice)==EFI_NOT_READY); sample_motion(&direct,191000);
    CHECK(handle_key(&sampled,&key,191000,&choice)==EFI_NOT_READY); sample_motion(&sampled,191000);
    CHECK(direct.Snap.X==sampled.Snap.X && direct.Snap.VX==sampled.Snap.VX &&
          direct.Snap.Gain==sampled.Snap.Gain && direct.Snap.VGain==sampled.Snap.VGain);
    CHECK(direct.MainX.Current==sampled.MainX.Current && direct.MainX.To==sampled.MainX.To);
    sample_motion(&direct,251000); sample_motion(&sampled,251000);
    CHECK(direct.Snap.X==sampled.Snap.X && direct.Snap.Gain==sampled.Snap.Gain);
}
int main(void)
{
    APP a; DIRTY dirty={0}; EFI_KEY_DATA key={0}; const char *choice=0;
    transfer_test(); retarget_test(); seed(&a); key.Key.UnicodeChar='x';
    CHECK(handle_key(&a,&key,1000,&choice)==EFI_NOT_READY && !a.NeedsRedraw);
    add_motion_dirty(&a,&dirty,EFI_FALSE,EFI_FALSE,EFI_FALSE,1000); CHECK(!dirty.Count);
    a.Tools=a.LastTools=EFI_TRUE; a.Selection=2; key.Key.UnicodeChar=13;
    key.KeyState.KeyShiftState=EFI_SHIFT_STATE_VALID|EFI_LEFT_CONTROL_PRESSED;
    CHECK(handle_key(&a,&key,2000,&choice)==EFI_NOT_READY && a.Notice==3 && a.NeedsFooterRedraw && !a.NeedsRedraw);
    add_motion_dirty(&a,&dirty,EFI_FALSE,EFI_FALSE,EFI_FALSE,2000);
    CHECK(dirty.Count==1 && equal_rect(dirty_at(&dirty,0),logical_rect(&a,180,630,920,42)));
    CHECK(area(&dirty)==154560ULL);
    printf("RESULT transition_checks=%u failures=%u\n",checks,failures); return failures?1:0;
}
