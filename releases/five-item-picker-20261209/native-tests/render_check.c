/* RAM-only regression of the real picker compositor. No EFI entry point,
 * firmware, port I/O, or EFI file protocol is executed. The only input file
 * is a local copy of the staged TBUI asset pack, supplied by the runner. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#define memcpy tbui_memcpy
#define memset tbui_memset
#define memmove tbui_memmove
#include "../src/picker.c"
#undef memcpy
#undef memset
#undef memmove

static UINT64 assertions, failures, pixel_comparisons, frames, blts, skipped;
static UINT64 snap_only_frames, carousel_terminals, snap_terminals;
static UINT64 first_blt_checks, disjoint_frames, changed_tail_frames;
static UINT64 allocated_bytes, peak_bytes;
static const char *scenario="startup";
static UINT64 virtual_now;
static UINT32 test_w, test_h;
static void check_at(int ok,const char *expression,int line)
{
    ++assertions;
    if(!ok) {
        ++failures;
        fprintf(stderr,"FAIL line=%d scenario=%s size=%ux%u time_us=%llu assertion=%s\n",
            line,scenario,test_w,test_h,virtual_now,expression);
        if(failures>=30) { fprintf(stderr,"FAIL stopped after 30 failures\n"); exit(2); }
    }
}
#define CHECK(e) check_at(!!(e),#e,__LINE__)
_Noreturn static void fatal(const char *message)
{ fprintf(stderr,"FATAL %s\n",message); exit(3); }

#define GUARD 32U
#define MAX_ALLOCS 2048U
typedef struct { UINT8 *Raw; void *User; UINTN Size; } ALLOCATION;
static ALLOCATION allocations[MAX_ALLOCS];
static void check_guard(const ALLOCATION *p)
{
    UINT32 i; int good=1;
    for(i=0;i<GUARD;++i) if(p->Raw[i]!=0xa5 || p->Raw[GUARD+p->Size+i]!=0x5a) good=0;
    CHECK(good);
}
static EFI_STATUS EFIAPI native_allocate(UINT32 type,UINTN size,void **out)
{
    UINT32 i; UINT8 *raw;
    CHECK(type==EFI_LOADER_DATA);
    for(i=0;i<MAX_ALLOCS && allocations[i].User;++i) { }
    if(i==MAX_ALLOCS || size>(UINTN)(size_t)-1-2*GUARD) return EFI_OUT_OF_RESOURCES;
    raw=malloc((size_t)size+2*GUARD); if(!raw) return EFI_OUT_OF_RESOURCES;
    memset(raw,0xa5,GUARD); memset(raw+GUARD,0xcd,(size_t)size); memset(raw+GUARD+size,0x5a,GUARD);
    allocations[i]=(ALLOCATION){raw,raw+GUARD,size}; *out=raw+GUARD;
    allocated_bytes+=size; if(allocated_bytes>peak_bytes) peak_bytes=allocated_bytes;
    return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI native_free(void *p)
{
    UINT32 i;
    for(i=0;i<MAX_ALLOCS;++i) if(allocations[i].User==p) {
        check_guard(&allocations[i]); allocated_bytes-=allocations[i].Size;
        free(allocations[i].Raw); memset(&allocations[i],0,sizeof(allocations[i])); return EFI_SUCCESS;
    }
    CHECK(0 && "free of an unowned pool"); return EFI_INVALID_PARAMETER;
}
static int equal_rect(RECT a,RECT b)
{ return a.X==b.X && a.Y==b.Y && a.W==b.W && a.H==b.H; }
static void compare_pixels(const PIXEL *actual,const PIXEL *expected,UINTN n,const char *phase)
{
    UINTN i; ++assertions; pixel_comparisons+=n;
    if(!memcmp(actual,expected,(size_t)n*sizeof(PIXEL))) return;
    ++failures;
    for(i=0;i<n;++i) if(memcmp(actual+i,expected+i,sizeof(PIXEL))) {
        fprintf(stderr,"FAIL pixels phase=%s scenario=%s size=%ux%u time_us=%llu x=%llu y=%llu actual=%02x%02x%02x%02x expected=%02x%02x%02x%02x\n",
            phase,scenario,test_w,test_h,virtual_now,i%test_w,i/test_w,
            actual[i].Blue,actual[i].Green,actual[i].Red,actual[i].Reserved,
            expected[i].Blue,expected[i].Green,expected[i].Red,expected[i].Reserved);
        break;
    }
    if(failures>=30) exit(2);
}
static EFI_BOOT_SERVICES boot;
static EFI_SYSTEM_TABLE system_table;
static EFI_SIMPLE_TEXT_INPUT_PROTOCOL legacy;
static EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL extended;
static EFI_GRAPHICS_OUTPUT_PROTOCOL gop;
static EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE gop_mode;
static EFI_GRAPHICS_OUTPUT_MODE_INFORMATION infos[8],current_info;
static UINT32 mode_count;
static APP *present_app;
static EDID_PROTOCOL active_edid, discovered_edid;
static UINT8 active_edid_bytes[128], discovered_edid_bytes[128];
static int active_edid_present, discovered_edid_present;
static DIRTY expected_dirty;
static PIXEL *reference_pixels,*video_pixels;
static UINT32 call_index,fail_blt_at;
static int setup_phase,raw_present;
static EFI_STATUS input_status=EFI_NOT_READY,wait_status=EFI_DEVICE_ERROR;
static EFI_STATUS check_status=EFI_NOT_READY;
static UINT32 input_reads,wait_calls,check_calls;
static EFI_STATUS EFIAPI native_blt(EFI_GRAPHICS_OUTPUT_PROTOCOL *g,PIXEL *buffer,UINT32 operation,
    UINTN sx,UINTN sy,UINTN dx,UINTN dy,UINTN width,UINTN height,UINTN delta)
{
    UINTN y;
    CHECK(g==&gop);
    if(setup_phase) {
        CHECK(operation==EFI_BLT_VIDEO_TO_BUFFER);
        CHECK(!sx && !sy && !dx && !dy && width==test_w && height==test_h && delta==width*4);
        memset(buffer,0,(size_t)width*height*4); return EFI_SUCCESS;
    }
    ++blts; ++call_index;
    CHECK(operation==EFI_BLT_BUFFER_TO_VIDEO);
    CHECK(buffer==present_app->Frame.Pixels);
    CHECK(delta==(UINTN)test_w*4);
    CHECK(width>0 && height>0 && sx<=test_w && sy<=test_h && width<=test_w-sx && height<=test_h-sy);
    CHECK(dx<=test_w && dy<=test_h && width<=test_w-dx && height<=test_h-dy);
    CHECK(sx==dx && sy==dy);
    if(!raw_present) {
        RECT r={0};
        CHECK(call_index<=expected_dirty.Count);
        if(call_index<=expected_dirty.Count) r=expected_dirty.R[call_index-1];
        CHECK(sx==(UINTN)r.X && sy==(UINTN)r.Y && width==(UINTN)r.W && height==(UINTN)r.H);
        if(call_index==1) {
            /* This happens INSIDE the first callback, before any upload.
             * A full-frame comparison proves every disjoint dirty rectangle
             * has already been composited, and also catches omitted dirties. */
            compare_pixels(buffer,reference_pixels,(UINTN)test_w*test_h,"before-first-Blt");
            ++first_blt_checks;
        }
    }
    if(fail_blt_at && call_index==fail_blt_at) return EFIERR(31);
    for(y=0;y<height;++y) memcpy(video_pixels+(dy+y)*test_w+dx,
        (UINT8 *)buffer+(sy+y)*delta+sx*4,(size_t)width*4);
    return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI native_query(EFI_GRAPHICS_OUTPUT_PROTOCOL *g,UINT32 mode,UINTN *size,
    EFI_GRAPHICS_OUTPUT_MODE_INFORMATION **out)
{
    EFI_STATUS status;
    CHECK(g==&gop && mode<mode_count);
    if(mode>=mode_count) return EFI_INVALID_PARAMETER;
    *size=sizeof(**out); status=native_allocate(EFI_LOADER_DATA,*size,(void **)out);
    if(!EFI_ERROR(status)) **out=infos[mode]; return status;
}
static EFI_STATUS EFIAPI native_set_mode(EFI_GRAPHICS_OUTPUT_PROTOCOL *g,UINT32 mode)
{
    CHECK(g==&gop && mode<mode_count);
    if(mode>=mode_count) return EFI_INVALID_PARAMETER;
    gop_mode.Mode=mode; current_info=infos[mode]; return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI native_handle(EFI_HANDLE handle,EFI_GUID *guid,void **out)
{
    if(handle==system_table.ConsoleOutHandle && bytes_equal(guid,&gop_guid,sizeof(*guid))) {
        *out=&gop; return EFI_SUCCESS;
    }
    if(handle==system_table.ConsoleOutHandle && bytes_equal(guid,&edid_active_guid,sizeof(*guid))) {
        *out=active_edid_present?&active_edid:0; return active_edid_present?EFI_SUCCESS:EFI_NOT_FOUND;
    }
    if(handle==system_table.ConsoleOutHandle && bytes_equal(guid,&edid_discovered_guid,sizeof(*guid))) {
        *out=discovered_edid_present?&discovered_edid:0; return discovered_edid_present?EFI_SUCCESS:EFI_NOT_FOUND;
    }
    *out=0; return EFI_UNSUPPORTED;
}
static void make_edid(UINT8 bytes[128],UINT32 w,UINT32 h)
{
    static const UINT8 header[8]={0,255,255,255,255,255,255,0};
    UINT32 i,sum=0; UINT8 *d;
    memset(bytes,0,128); memcpy(bytes,header,8);
    d=bytes+54; d[0]=1; d[1]=1; d[2]=(UINT8)w;
    d[4]=(UINT8)(((w>>8)&15U)<<4); d[5]=(UINT8)h;
    d[7]=(UINT8)(((h>>8)&15U)<<4);
    for(i=0;i<127;++i) sum+=bytes[i];
    bytes[127]=(UINT8)(0U-sum);
}
static EFI_STATUS EFIAPI native_legacy_read(EFI_SIMPLE_TEXT_INPUT_PROTOCOL *in,EFI_INPUT_KEY *key)
{ CHECK(in==&legacy); ++input_reads; (void)key; return input_status; }
static EFI_STATUS EFIAPI native_ex_read(EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *in,EFI_KEY_DATA *key)
{ CHECK(in==&extended); ++input_reads; (void)key; return input_status; }
static EFI_STATUS EFIAPI native_wait(UINTN count,EFI_EVENT *events,UINTN *index)
{
    CHECK(count==2 && events[0]==(EFI_EVENT)1 && events[1]==(EFI_EVENT)2);
    ++wait_calls; *index=0; return wait_status;
}
static EFI_STATUS EFIAPI native_check(EFI_EVENT event)
{
    CHECK(event==(EFI_EVENT)1 || event==(EFI_EVENT)2); ++check_calls; return check_status;
}
static void set_clock(APP *a,UINT64 now)
{
    virtual_now=now; a->Clock.EpochTicks=read_tsc();
    a->Clock.TicksPer10ms=1000000000000ULL; a->Clock.LastUs=now;
}
static void make_oracle(APP *a,INT32 seconds)
{
    APP oracle=*a;
    RECT full={0,0,(INT32)test_w,(INT32)test_h};
    oracle.Frame.Pixels=reference_pixels;
    draw_region(&oracle,full); draw_counter(&oracle,seconds,full); draw_status(&oracle,full);
}
static EFI_STATUS present_checked(APP *a,DIRTY *dirty,INT32 seconds,UINT32 failure_call)
{
    EFI_STATUS status;
    make_oracle(a,seconds); present_app=a; expected_dirty=*dirty; call_index=0;
    fail_blt_at=failure_call; raw_present=0;
    if(dirty->Count>1) ++disjoint_frames;
    status=render_frame(a,dirty,seconds,moving(a));
    CHECK(call_index==(failure_call && failure_call<=dirty->Count?failure_call:dirty->Count));
    if(dirty->Count) {
        ++frames;
        compare_pixels(a->Frame.Pixels,reference_pixels,(UINTN)test_w*test_h,"dirty-versus-full");
        if(!failure_call) compare_pixels(video_pixels,reference_pixels,(UINTN)test_w*test_h,"RAM-upload-versus-full");
    }
    return status;
}
static void reset_state(APP *a,UINT64 now,BOOLEAN tools)
{
    DIRTY dirty={0};
    set_clock(a,now); a->Tools=a->LastTools=tools; a->Selection=a->DefaultSelection=0;
    a->Notice=0; a->Countdown=EFI_FALSE; a->NeedsRedraw=EFI_FALSE; a->LastCounter=-1;
    a->ConInEx=&extended; a->NextFrameStart=0;
    tbui_motion_init(&a->MainX,0); tbui_motion_init(&a->ToolsX,0); tbui_motion_init(&a->ToolWeight,0);
    tbui_snap_init(&a->Snap,now);
    dirty_add(a,&dirty,(RECT){0,0,(INT32)test_w,(INT32)test_h});
    CHECK(present_checked(a,&dirty,-1,0)==EFI_SUCCESS);
}
static void tick(APP *a,UINT64 now)
{
    DIRTY dirty={0};
    BOOLEAN wc=active_motion(a)->Active,ws=a->Snap.Active,wt=a->ToolWeight.Active;
    BOOLEAN needs=a->NeedsRedraw,page_changed=a->Tools!=a->LastTools;
    UINT64 deadline=a->NextFrameStart;
    INT32 seconds=a->Countdown?12:-1;
    set_clock(a,now); sample_motion(a,now);
    add_motion_dirty(a,&dirty,wc,ws,wt,now);
    if(wc && !active_motion(a)->Active) { ++carousel_terminals; CHECK(dirty.Count>0); }
    if(ws && !a->Snap.Active) { ++snap_terminals; CHECK(dirty.Count>0); }
    if(!wc && !active_motion(a)->Active && !needs && !page_changed &&
       (ws || a->Snap.Active) && (now>=deadline || !a->Snap.Active)) {
        CHECK(dirty.Count==1 && equal_rect(dirty.R[0],a->SnapBounds)); ++snap_only_frames;
        make_oracle(a,seconds);
        if(memcmp(a->Frame.Pixels,reference_pixels,(size_t)test_w*test_h*4)) ++changed_tail_frames;
    }
    if(seconds!=a->LastCounter) dirty_add(a,&dirty,a->CounterRect);
    if(dirty.Count) CHECK(present_checked(a,&dirty,seconds,0)==EFI_SUCCESS);
    else { UINT64 prior=blts; CHECK(render_frame(a,&dirty,seconds,moving(a))==EFI_SUCCESS); CHECK(blts==prior); ++skipped; }
    a->LastCounter=seconds; a->LastTools=a->Tools; a->NeedsRedraw=EFI_FALSE;
}
static void key(APP *a,UINT16 scan,CHAR16 unicode,UINT64 now)
{
    EFI_KEY_DATA data={0}; const char *choice=0;
    data.Key.ScanCode=scan; data.Key.UnicodeChar=unicode;
    CHECK(handle_key(a,&data,now,&choice)==EFI_NOT_READY && !choice); tick(a,now);
}
static UINT64 settle(APP *a,UINT64 now)
{
    UINT32 i;
    for(i=0;i<160 && moving(a);++i) { now+=16667; tick(a,now); }
    CHECK(!moving(a)); now+=16667; tick(a,now); return now;
}
static UINT64 rotation_sequence(APP *a,UINT64 now,UINT16 scan,UINT32 turns)
{
    UINT32 i;
    for(i=0;i<turns;++i) {
        UINT64 started=now;
        key(a,scan,0,now);
        do { now+=16667; tick(a,now); } while(now-started<400000);
    }
    CHECK(a->Selection==0);
    return settle(a,now);
}
static void sequence_tests(APP *a)
{
    UINT64 now=1000000,start;
    UINT32 i,event=0;
    static const UINT64 times[]={0,13000,29000,45000,51000,75000,110000,128000,159000,195000};
    static const UINT16 scans[]={3,3,4,3,4,4,3,4,3,3};
    scenario="main-right-and-positive-five-wrap"; reset_state(a,now,EFI_FALSE);
    now=rotation_sequence(a,now+20000,3,5);
    CHECK(a->MainX.To==5LL*CAROUSEL_SPACING*FP && !a->ToolsX.Active);
    scenario="main-left-and-negative-five-wrap"; reset_state(a,now+20000,EFI_FALSE); now+=40000;
    now=rotation_sequence(a,now,4,5); CHECK(a->MainX.To==-5LL*CAROUSEL_SPACING*FP);
    scenario="rapid-reversal-and-frame-gating"; reset_state(a,now+20000,EFI_FALSE); start=now+=40000;
    for(i=0;i<90;++i) {
        UINT64 at=start+(UINT64)i*4000;
        while(event<sizeof(times)/sizeof(times[0]) && times[event]<=(UINT64)i*4000) {
            key(a,scans[event],0,start+times[event]); ++event;
        }
        tick(a,at); now=at;
    }
    CHECK(event==sizeof(times)/sizeof(times[0])); now=settle(a,now);
    CHECK(a->Selection==2);
    scenario="up-to-gear-smoothly-focuses-main-index-four"; key(a,2,0,now+=20000);
    CHECK(a->Selection==4 && a->MainX.Active && a->ToolWeight.Current==0 && !a->ToolWeight.Active);
    now=settle(a,now); CHECK(a->MainX.Current==a->MainX.To && a->Selection==4);
    CHECK(selected_center(a)==screen_x(a,640));
    scenario="enter-on-gear-opens-three-tool-page"; key(a,0,13,now+=20000);
    CHECK(a->Tools && a->Selection==0 && page_tile_count(a)==3);
    scenario="tools-right-and-repeated-firpe-wrap"; now=rotation_sequence(a,now+20000,3,3);
    CHECK(a->ToolsX.To==3LL*CAROUSEL_SPACING*FP && a->Selection==0);
    scenario="tools-left-wrap"; now=rotation_sequence(a,now+20000,4,3);
    CHECK(a->ToolsX.To==0 && a->Selection==0);
    scenario="page-switch-during-motion"; key(a,3,0,now+=20000); tick(a,now+=31000);
    key(a,23,0,now+=1000); CHECK(!a->Tools && a->Selection==a->DefaultSelection);
    now=settle(a,now);
    scenario="gear-focus-out-returns-default"; key(a,2,0,now+=20000);
    CHECK(a->Selection==4 && a->MainX.Active); now=settle(a,now);
    key(a,1,0,now+=20000); CHECK(a->Selection==a->DefaultSelection);
    now=settle(a,now); CHECK(a->MainX.Current==a->MainX.To);
    CHECK(snap_only_frames && changed_tail_frames && carousel_terminals && snap_terminals);
}
static void tool_weight_visual_test(APP *a)
{
    RECT full={0,0,(INT32)test_w,(INT32)test_h};
    scenario="legacy-mini-state-has-no-rendered-corner-visual";
    a->Tools=EFI_FALSE; a->Selection=4; a->MainX.Current=a->MainX.To=4LL*CAROUSEL_SPACING*FP;
    a->ToolWeight.Current=0; draw_region(a,full);
    memcpy(reference_pixels,a->Frame.Pixels,(size_t)test_w*test_h*4);
    a->ToolWeight.Current=FP; draw_region(a,full);
    compare_pixels(a->Frame.Pixels,reference_pixels,(UINTN)test_w*test_h,"ToolWeight-does-not-draw-MiniRect");
    a->ToolWeight.Current=0;
}
/* Deliberately place completion BEFORE NextFrameStart. Sampling must preserve
 * the was-active edge, otherwise the final pixels remain stale forever. */
static void terminal_tests(APP *a)
{
    UINT64 now=10000000; UINT64 before;
    scenario="carousel-terminal-before-budget"; reset_state(a,now,EFI_FALSE);
    key(a,3,0,now+=20000); tick(a,now+=180000);
    a->NextFrameStart=now+1000000; before=carousel_terminals;
    tick(a,now+=180000); CHECK(carousel_terminals==before+1 && !a->MainX.Active);
    scenario="snap-terminal-before-budget"; reset_state(a,now+=2000000,EFI_FALSE);
    a->Snap.X=8*FP; a->Snap.Gain=FP/3; a->Snap.Active=EFI_TRUE;
    { DIRTY dirty={0}; dirty_add(a,&dirty,a->SnapBounds); CHECK(present_checked(a,&dirty,-1,0)==EFI_SUCCESS); }
    a->NextFrameStart=now+4000000; before=snap_terminals;
    tick(a,now+=3000000); CHECK(snap_terminals==before+1 && !a->Snap.Active && a->Snap.X==0 && a->Snap.Gain==0);
    scenario="gear-focus-terminal-before-budget"; reset_state(a,now+=2000000,EFI_FALSE);
    key(a,2,0,now+=20000); CHECK(a->Selection==4 && a->MainX.Active);
    a->NextFrameStart=now+1000000; before=carousel_terminals;
    tick(a,now+=TBUI_ANIMATION_US); CHECK(carousel_terminals==before+1 && !a->MainX.Active && a->Selection==4);
    scenario="active-frame-is-throttled"; reset_state(a,now+=2000000,EFI_FALSE);
    key(a,3,0,now+=20000); before=blts; tick(a,now+=1); CHECK(blts==before);
}
static void callback_and_error_tests(APP *a)
{
    DIRTY dirty={0}; EFI_STATUS status; UINT64 before; UINT32 i;
    static const RECT invalid[]={{0,0,0,1},{0,0,1,0},{-1,0,4,4},{0,-1,4,4},
        {2147483647,0,2147483647,1},{0,2147483647,1,2147483647}};
    scenario="all-disjoint-regions-complete-before-first-Blt"; reset_state(a,20000000,EFI_FALSE);
    /* Poison three separate regions. The reference is the real full compositor;
     * a draw/present/draw/present implementation fails inside callback #1. */
    dirty_add(a,&dirty,a->SnapBounds); dirty_add(a,&dirty,a->ToolRect); dirty_add(a,&dirty,a->CounterRect);
    CHECK(dirty.Count==3);
    for(i=0;i<dirty.Count;++i) {
        RECT r=dirty.R[i]; INT32 y;
        for(y=r.Y;y<r.Y+r.H;++y) memset(a->Frame.Pixels+(UINTN)y*test_w+r.X,0xd7,(size_t)r.W*4);
    }
    a->Snap.X=4*FP; a->Snap.Gain=FP/4;
    CHECK(present_checked(a,&dirty,11,0)==EFI_SUCCESS);
    scenario="Blt-error-stops-and-propagates";
    for(i=1;i<=dirty.Count;++i) {
        status=present_checked(a,&dirty,11,i); CHECK(status==EFIERR(31) && call_index==i);
    }
    fail_blt_at=0;
    scenario="present-parameter-bounds-and-unconditional-Blt"; raw_present=1;
    for(i=0;i<sizeof(invalid)/sizeof(invalid[0]);++i) {
        before=blts; CHECK(present_region(a,invalid[i])==EFI_INVALID_PARAMETER); CHECK(blts==before);
    }
    before=blts; CHECK(present_region(a,(RECT){(INT32)test_w-1,0,2,1})==EFI_INVALID_PARAMETER); CHECK(blts==before);
    CHECK(present_region(a,(RECT){0,(INT32)test_h-1,1,2})==EFI_INVALID_PARAMETER); CHECK(blts==before);
    /* A Direct flag and bogus framebuffer address must never bypass GOP Blt. */
    a->Direct=EFI_TRUE; a->PixelFormat=1; a->FrameBufferBase=1; a->FrameBufferSize=~0ULL;
    CHECK(present_region(a,(RECT){(INT32)test_w-1,(INT32)test_h-1,1,1})==EFI_SUCCESS); CHECK(blts==before+1);
    a->Direct=EFI_FALSE; raw_present=0;
    scenario="empty-frame-does-not-upload-or-advance-budget";
    dirty.Count=0; before=blts; a->NextFrameStart=12345;
    CHECK(render_frame(a,&dirty,-1,EFI_FALSE)==EFI_SUCCESS && a->NextFrameStart==12345 && blts==before);
    scenario="frame-budget-saturates";
    set_clock(a,~0ULL-1000); dirty_add(a,&dirty,a->SnapBounds);
    CHECK(present_checked(a,&dirty,11,0)==EFI_SUCCESS && a->NextFrameStart==~0ULL);
    set_clock(a,30000000);
}
static void input_error_tests(APP *a)
{
    EFI_KEY_DATA data; const char *choice; EFI_STATUS status; UINT32 i;
    static const EFI_STATUS errors[]={EFIERR(31),EFI_DEVICE_ERROR,EFI_ABORTED};
    scenario="input-errors-retain-exact-status";
    for(i=0;i<sizeof(errors)/sizeof(errors[0]);++i) {
        input_status=errors[i]; memset(&data,0xff,sizeof(data)); a->ConInEx=&extended;
        CHECK(read_picker_key(a,&data)==errors[i]); CHECK(!data.Key.ScanCode && !data.Key.UnicodeChar && !data.KeyState.KeyShiftState);
        memset(&data,0xff,sizeof(data)); a->ConInEx=0;
        CHECK(read_picker_key(a,&data)==errors[i]); CHECK(!data.Key.ScanCode && !data.Key.UnicodeChar && !data.KeyState.KeyShiftState);
    }
    /* run_picker itself, with only RAM callbacks, must return input/wait errors.
     * The initial full redraw's reference is prepared before entering it. */
    scenario="run-picker-propagates-input-error"; reset_state(a,40000000,EFI_FALSE);
    a->ConInEx=&extended; input_status=EFIERR(31); choice=0;
    a->Countdown=EFI_TRUE; a->LastCounter=TRIBOOT_TIMEOUT_SECONDS;
    make_oracle(a,TRIBOOT_TIMEOUT_SECONDS); expected_dirty=(DIRTY){.R={{0,0,(INT32)test_w,(INT32)test_h}},.Count=1};
    present_app=a; call_index=0; fail_blt_at=0;
    status=run_picker(a,&choice); CHECK(status==EFIERR(31) && !choice && call_index==1);
    scenario="run-picker-propagates-wait-error"; reset_state(a,41000000,EFI_FALSE);
    input_status=EFI_NOT_READY; wait_status=EFIERR(32); choice=0;
    make_oracle(a,TRIBOOT_TIMEOUT_SECONDS); expected_dirty=(DIRTY){.R={{0,0,(INT32)test_w,(INT32)test_h}},.Count=1}; call_index=0;
    status=run_picker(a,&choice); CHECK(status==EFIERR(32) && !choice && wait_calls>0);
    scenario="active-wait-propagates-event-error";
    a->NextFrameStart=~0ULL; check_status=EFIERR(34);
    CHECK(wait_active_frame(a)==EFIERR(34) && check_calls>0); check_status=EFI_NOT_READY;
    input_status=EFI_NOT_READY;
}
typedef struct { UINT32 Width,Height; } MODE_SIZE;
static void configure_display(APP *a,const MODE_SIZE *modes,UINT32 count,UINT32 initial_w,UINT32 initial_h)
{
    UINT32 i; EFI_STATUS status;
    memset(a,0,sizeof(*a)); memset(&boot,0,sizeof(boot)); memset(&system_table,0,sizeof(system_table));
    memset(&gop,0,sizeof(gop)); memset(&gop_mode,0,sizeof(gop_mode));
    test_w=initial_w; test_h=initial_h; set_clock(a,1000000);
    boot.AllocatePool=native_allocate; boot.FreePool=native_free; boot.HandleProtocol=native_handle;
    a->Boot=&boot; a->System=&system_table;
    system_table.ConsoleOutHandle=(EFI_HANDLE)3;
    a->Gop=&gop; gop.Blt=native_blt; gop.QueryMode=native_query; gop.SetMode=native_set_mode; gop.Mode=&gop_mode;
    mode_count=count;
    for(i=0;i<mode_count;++i) {
        infos[i]=(EFI_GRAPHICS_OUTPUT_MODE_INFORMATION){0}; infos[i].HorizontalResolution=modes[i].Width;
        infos[i].VerticalResolution=modes[i].Height; infos[i].PixelFormat=1; infos[i].PixelsPerScanLine=modes[i].Width;
    }
    current_info=infos[0]; gop_mode.Mode=0; gop_mode.Info=&current_info;
    gop_mode.SizeOfInfo=sizeof(current_info); gop_mode.MaxMode=mode_count;
    setup_phase=1; status=setup_display(a); setup_phase=0;
    CHECK(status==EFI_SUCCESS);
}
static void release_display(APP *a)
{
    UINT32 i;
    for(i=0;i<1024;++i) if(a->OwnedPools[i]) CHECK(app_free(a,a->OwnedPools[i])==EFI_SUCCESS);
    CHECK(a->OwnedBytes==0 && allocated_bytes==0);
    active_edid_present=discovered_edid_present=0;
}
static void display_preference_case(const char *name,const MODE_SIZE *modes,UINT32 count,
                                   UINT32 edid_w,UINT32 edid_h,int invalid_edid,int discovered,
                                   UINT32 expected_w,UINT32 expected_h)
{
    APP a; UINT32 expected_mode=~0U,i;
    scenario=name; active_edid_present=(edid_w && !discovered); discovered_edid_present=(edid_w && discovered);
    if(edid_w) {
        UINT8 *bytes=discovered?discovered_edid_bytes:active_edid_bytes;
        EDID_PROTOCOL *protocol=discovered?&discovered_edid:&active_edid;
        make_edid(bytes,edid_w,edid_h); if(invalid_edid) bytes[127]^=1;
        protocol->SizeOfEdid=128; protocol->Edid=bytes;
    }
    configure_display(&a,modes,count,modes[0].Width,modes[0].Height);
    for(i=0;i<count;++i) if(modes[i].Width==expected_w && modes[i].Height==expected_h) { expected_mode=i; break; }
    CHECK(expected_mode!=~0U && gop_mode.Mode==expected_mode);
    CHECK(a.SelectedMode==expected_mode && a.Frame.Width==expected_w && a.Frame.Height==expected_h);
    release_display(&a);
}
static void display_preference_tests(void)
{
    static const MODE_SIZE all[]={{1024,768},{1280,800},{1920,1080},{1920,1200},{2560,1600},{1600,900}};
    static const MODE_SIZE no_2560[]={{1024,768},{1280,800},{1920,1080},{1920,1200}};
    static const MODE_SIZE no_2560_1200[]={{1024,768},{1280,800},{1920,1080}};
    static const MODE_SIZE only_1280[]={{1024,768},{1280,800}};
    display_preference_case("valid-active-EDID-native-mode-first",all,6,1600,900,0,0,1600,900);
    display_preference_case("valid-discovered-EDID-native-mode",all,6,1600,900,0,1,1600,900);
    display_preference_case("invalid-EDID-falls-back-to-2560x1600",all,6,1600,900,1,0,2560,1600);
    display_preference_case("no-EDID-2560x1600-priority",all,6,0,0,0,0,2560,1600);
    display_preference_case("1920x1200-priority-after-2560",no_2560,4,0,0,0,0,1920,1200);
    display_preference_case("1920x1080-priority-after-1200",no_2560_1200,3,0,0,0,0,1920,1080);
    display_preference_case("1280x800-last-preferred-mode",only_1280,2,0,0,0,0,1280,800);
}
static void setup(APP *a,const char *asset_path,UINT32 w,UINT32 h)
{
    FILE *f; long length;
    MODE_SIZE modes[1]={{w,h}};
    scenario="real-assets-and-production-cache-build"; active_edid_present=discovered_edid_present=0;
    configure_display(a,modes,1,w,h);
    boot.WaitForEvent=native_wait; boot.CheckEvent=native_check;
    legacy.ReadKeyStroke=native_legacy_read; legacy.WaitForKey=(EFI_EVENT)1;
    extended.ReadKeyStrokeEx=native_ex_read; extended.WaitForKeyEx=(EFI_EVENT)1;
    system_table.ConIn=&legacy; a->KeyWait=(EFI_EVENT)1; a->Timer=(EFI_EVENT)2;
    CHECK(a->Frame.Width==w && a->Frame.Height==h && !a->Direct && gop_mode.Mode==0);
    f=fopen(asset_path,"rb"); if(!f) fatal("cannot open local asset fixture");
    if(fseek(f,0,SEEK_END) || (length=ftell(f))<216 || length>(long)ASSET_LIMIT || fseek(f,0,SEEK_SET)) fatal("invalid local asset size");
    a->AssetLength=(UINTN)length; CHECK(app_allocate(a,a->AssetLength,(void **)&a->AssetBytes)==EFI_SUCCESS);
    if(fread(a->AssetBytes,1,(size_t)length,f)!=(size_t)length || fclose(f)) fatal("cannot read local asset fixture");
    CHECK(validate_assets(a)==EFI_SUCCESS); CHECK(build_caches(a)==EFI_SUCCESS);
    CHECK(nonempty(a->CircleBand) && nonempty(a->LabelBand));
    reference_pixels=malloc((size_t)w*h*4); video_pixels=malloc((size_t)w*h*4);
    if(!reference_pixels || !video_pixels) fatal("oracle allocation failed");
    memset(video_pixels,0xb3,(size_t)w*h*4); present_app=a;
}
static void release(APP *a)
{
    UINT32 i;
    for(i=0;i<MAX_ALLOCS;++i) if(allocations[i].User) check_guard(&allocations[i]);
    for(i=0;i<1024;++i) if(a->OwnedPools[i]) CHECK(app_free(a,a->OwnedPools[i])==EFI_SUCCESS);
    CHECK(a->OwnedBytes==0 && allocated_bytes==0); free(reference_pixels); free(video_pixels);
    reference_pixels=video_pixels=0;
}
int main(int argc,char **argv)
{
    APP *a; UINT32 i;
    static const UINT32 sizes[][2]={{1280,800},{1920,1080},{1024,768},{2560,1600}};
    if(argc!=2) fatal("usage: render_check.exe LOCAL_ASSETS_BIN");
    a=malloc(sizeof(*a)); if(!a) fatal("APP allocation failed");
    display_preference_tests();
    for(i=0;i<sizeof(sizes)/sizeof(sizes[0]);++i) {
        UINT64 before=frames;
        setup(a,argv[1],sizes[i][0],sizes[i][1]); tool_weight_visual_test(a); sequence_tests(a); terminal_tests(a);
        callback_and_error_tests(a); input_error_tests(a); release(a);
        printf("MATRIX %ux%u frames=%llu failures=%llu\n",test_w,test_h,frames-before,failures); fflush(stdout);
    }
    free(a);
    printf("RESULT {\"assertions\":%llu,\"failures\":%llu,\"frames\":%llu,\"blt_calls\":%llu,\"pixel_comparisons\":%llu,"
        "\"skipped_frames\":%llu,\"snap_only_frames\":%llu,\"changed_tail_frames\":%llu,\"carousel_terminals\":%llu,"
        "\"snap_terminals\":%llu,\"first_blt_checks\":%llu,\"disjoint_frames\":%llu,\"peak_pool_bytes\":%llu}\n",
        assertions,failures,frames,blts,pixel_comparisons,skipped,snap_only_frames,changed_tail_frames,
        carousel_terminals,snap_terminals,first_blt_checks,disjoint_frames,peak_bytes);
    return failures?1:0;
}
