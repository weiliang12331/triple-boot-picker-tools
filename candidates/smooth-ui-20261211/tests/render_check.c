/* RAM-only regression of the real picker compositor. No EFI entry point,
 * firmware, port I/O, or EFI file protocol is executed. The only input file
 * is a local copy of the staged TBUI asset pack, supplied by the runner.
 * Maintenance source: releases/five-item-picker-20261209/native-tests/render_check.c.
 * Smooth UI retains the broad real-compositor matrix. Its independent pixel
 * masks require exact dirty coverage, disjoint transfers and compositing of
 * every RAM region before the first GOP callback. */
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
static UINT64 deferred_frames, empty_flushes, interval_checks, minimum_interval=~0ULL;
static UINT64 last_commit_us; static int enforce_intervals;
static UINT32 set_mode_calls, reject_set_mode=~0U;
static int cleanup_phase, loaded_input; static UINT32 loaded_reads, loaded_limit;
static APP *loaded_app;
static UINT64 loaded_key_ready_us;
static UINT32 loaded_read_delay_us=1000;
static int terminal_input; static UINT32 terminal_reads,terminal_uploads[3];
static const char *snapshot_dir;
static void set_clock(APP *a,UINT64 now);
static void make_oracle(APP *a,INT32 seconds);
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
static PIXEL *reference_pixels,*video_pixels;
static UINT8 *oracle_pending_mask,*attempt_writes;
static UINT32 call_index,fail_blt_at;
static UINT64 upload_pixels,overlap_checks,exact_union_checks,multi_rect_frames;
static RECT last_upload_rect;
static int setup_phase,raw_present,oracle_pending_valid,auto_frame_open;
static UINT32 terminal_frames[3];
/* Independent clipping and pixel-set union. Never predict a production hull,
 * subtraction order or rectangle count; every requested pixel must be written
 * once, and every pixel outside that exact union must remain unsubmitted. */
static RECT independent_clip(RECT r)
{
    INT64 left=r.X,top=r.Y,right=left+r.W,bottom=top+r.H;
    if(r.W<=0 || r.H<=0) return (RECT){0};
    if(left<0) left=0; if(top<0) top=0;
    if(right>(INT64)test_w) right=test_w;
    if(bottom>(INT64)test_h) bottom=test_h;
    if(right<=left || bottom<=top) return (RECT){0};
    return (RECT){(INT32)left,(INT32)top,(INT32)(right-left),(INT32)(bottom-top)};
}
static void clear_expected(void)
{
    if(oracle_pending_mask) memset(oracle_pending_mask,0,(size_t)test_w*test_h);
    oracle_pending_valid=0;
}
static void expect_rect(RECT input)
{
    RECT r=independent_clip(input); INT32 y;
    if(!nonempty(r)) return;
    for(y=r.Y;y<r.Y+r.H;++y) memset(oracle_pending_mask+(UINTN)y*test_w+r.X,1,(size_t)r.W);
    oracle_pending_valid=1;
}
static void expect_dirty(const DIRTY *d)
{
    UINT32 i; for(i=0;i<d->Count;++i) expect_rect(dirty_at(d,i));
}
static void begin_upload(void)
{
    call_index=0; upload_pixels=0;
    memset(attempt_writes,0,(size_t)test_w*test_h);
}
static void check_uploaded_union(void)
{
    CHECK(!memcmp(oracle_pending_mask,attempt_writes,(size_t)test_w*test_h));
    ++exact_union_checks;
}
static void check_dirty_union(const DIRTY *d)
{
    UINT32 i; int inside=1,disjoint=1;
    begin_upload();
    for(i=0;i<d->Count;++i) {
        RECT raw=dirty_at(d,i),r=independent_clip(raw); INT32 x,y;
        CHECK(equal_rect(raw,r) && nonempty(r));
        for(y=r.Y;y<r.Y+r.H;++y) for(x=r.X;x<r.X+r.W;++x) {
            UINTN at=(UINTN)y*test_w+x;
            if(!oracle_pending_mask[at]) inside=0;
            if(attempt_writes[at]) disjoint=0;
            attempt_writes[at]=1;
        }
    }
    CHECK(inside && disjoint); check_uploaded_union();
}
static void close_auto_frame(void)
{
    if(!auto_frame_open) return;
    check_uploaded_union();
    compare_pixels(video_pixels,reference_pixels,(UINTN)test_w*test_h,"run-picker-upload-versus-full");
    ++frames; if(call_index>1) ++multi_rect_frames;
    auto_frame_open=0; clear_expected();
}
static EFI_STATUS input_status=EFI_NOT_READY,wait_status=EFI_DEVICE_ERROR;
static EFI_STATUS check_status=EFI_NOT_READY;
static UINT32 input_reads,wait_calls,check_calls;
static EFI_STATUS EFIAPI native_blt(EFI_GRAPHICS_OUTPUT_PROTOCOL *g,PIXEL *buffer,UINT32 operation,
    UINTN sx,UINTN sy,UINTN dx,UINTN dy,UINTN width,UINTN height,UINTN delta)
{
    UINTN y;
    CHECK(g==&gop);
    if(cleanup_phase) {
        CHECK(operation==EFI_BLT_BUFFER_TO_VIDEO && buffer==present_app->Saved.Pixels);
        return EFI_SUCCESS;
    }
    if(setup_phase) {
        CHECK(operation==EFI_BLT_VIDEO_TO_BUFFER);
        CHECK(!sx && !sy && !dx && !dy && width==test_w && height==test_h && delta==width*4);
        memset(buffer,0,(size_t)width*height*4); return EFI_SUCCESS;
    }
    if((loaded_input || terminal_input) && !auto_frame_open) {
        /* run_picker owns its incoming requests. Its pending set defines allowed
         * upload pixels here; full-frame rendering independently checks omitted
         * motion dirties. Explicit calls below use the original input bitmap. */
        clear_expected(); expect_dirty(&present_app->PendingDirty); begin_upload();
        make_oracle(present_app,present_app->Countdown?TRIBOOT_TIMEOUT_SECONDS:-1);
        auto_frame_open=1;
    }
    ++blts; ++call_index;
    if(terminal_input) {
        CHECK(terminal_reads<3);
        if(terminal_reads<3) {
            ++terminal_uploads[terminal_reads];
            if(call_index==1) ++terminal_frames[terminal_reads];
        }
    }
    if(enforce_intervals && call_index==1) {
        if(last_commit_us) {
            UINT64 interval=virtual_now-last_commit_us;
            CHECK(virtual_now>=last_commit_us && interval>=16667ULL);
            if(interval<minimum_interval) minimum_interval=interval;
            ++interval_checks;
        }
        last_commit_us=virtual_now;
    }
    CHECK(operation==EFI_BLT_BUFFER_TO_VIDEO);
    CHECK(buffer==present_app->Frame.Pixels);
    CHECK(delta==(UINTN)test_w*4);
    CHECK(width>0 && height>0 && sx<=test_w && sy<=test_h && width<=test_w-sx && height<=test_h-sy);
    CHECK(dx<=test_w && dy<=test_h && width<=test_w-dx && height<=test_h-dy);
    CHECK(sx==dx && sy==dy);
    last_upload_rect=(RECT){(INT32)dx,(INT32)dy,(INT32)width,(INT32)height};
    if(!raw_present) {
        UINTN x; int inside=1,once=1;
        CHECK(oracle_pending_valid);
        for(y=0;y<height;++y) for(x=0;x<width;++x) {
            UINTN at=(dy+y)*test_w+dx+x;
            if(!oracle_pending_mask[at]) inside=0;
            if(attempt_writes[at]) once=0;
            attempt_writes[at]=1;
        }
        CHECK(inside); CHECK(once); ++overlap_checks;
        upload_pixels+=(UINT64)width*height;
        if(call_index==1) {
            /* This happens INSIDE callback #1, before any upload. */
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
    CHECK(g==&gop && mode<mode_count); ++set_mode_calls;
    if(mode>=mode_count) return EFI_INVALID_PARAMETER;
    if(mode==reject_set_mode) return EFIERR(36);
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
{
    close_auto_frame(); CHECK(in==&extended); ++input_reads;
    if(terminal_input) {
        if(terminal_reads>=2) { ++terminal_reads; return EFIERR(40); }
        set_clock(loaded_app,virtual_now+(terminal_reads?TBUI_ANIMATION_US+1000:20000));
        ++terminal_reads; key->Key.ScanCode=2; /* Repeat the same gear target. */
        return EFI_SUCCESS;
    }
    if(loaded_input) {
        if(loaded_reads) CHECK(loaded_app->MainX.StartedUs==loaded_key_ready_us);
        if(loaded_reads++>=loaded_limit) return EFIERR(39);
        set_clock(loaded_app,virtual_now+loaded_read_delay_us);
        loaded_key_ready_us=virtual_now;
        key->Key.ScanCode=loaded_reads%7<4?3:4;
        return EFI_SUCCESS;
    }
    return input_status;
}
static EFI_STATUS EFIAPI native_wait(UINTN count,EFI_EVENT *events,UINTN *index)
{
    CHECK(count==2 && events[0]==(EFI_EVENT)1 && events[1]==(EFI_EVENT)2);
    ++wait_calls; *index=0; return wait_status;
}
static EFI_STATUS EFIAPI native_check(EFI_EVENT event)
{
    CHECK(event==(EFI_EVENT)1 || event==(EFI_EVENT)2); ++check_calls;
    if(loaded_input || terminal_input) return EFI_SUCCESS; /* Scripted input is ready. */
    return check_status;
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
    if(oracle.ScreenDebug) draw_screen_debug(&oracle,full);
    else { draw_region(&oracle,full); draw_counter(&oracle,seconds,full); draw_status(&oracle,full); }
}
static EFI_STATUS present_checked_animation(APP *a,DIRTY *dirty,INT32 seconds,UINT32 failure_call,BOOLEAN animation)
{
    EFI_STATUS status; UINT64 budget=a->NextFrameStart;
    UINT32 last_rects=a->LastRects,last_pixels=a->LastPixels;
    int due;
    expect_dirty(dirty); due=oracle_pending_valid && virtual_now>=budget;
    if(due) make_oracle(a,seconds);
    present_app=a; begin_upload();
    fail_blt_at=failure_call; raw_present=0;
    if(dirty->Count>1) ++disjoint_frames;
    status=render_frame(a,dirty,seconds,animation);
    CHECK(due?call_index>0:call_index==0);
    if(call_index) {
        ++frames; if(call_index>1) ++multi_rect_frames;
        compare_pixels(a->Frame.Pixels,reference_pixels,(UINTN)test_w*test_h,"dirty-versus-full");
        if(!EFI_ERROR(status)) {
            check_uploaded_union();
            compare_pixels(video_pixels,reference_pixels,(UINTN)test_w*test_h,"RAM-upload-versus-full");
            CHECK(!a->PendingDirty.Count);
            if(animation && !a->ScreenDebug && !a->PendingStatsExcluded)
                CHECK(a->LastRects==call_index && a->LastPixels==upload_pixels);
            clear_expected();
            if(!dirty->Count) ++empty_flushes;
        } else {
            CHECK(status==EFIERR(31) && failure_call && call_index==failure_call);
            CHECK(a->PendingDirty.Count>0 && a->NextFrameStart==budget);
            check_dirty_union(&a->PendingDirty);
            call_index=failure_call;
        }
    } else {
        CHECK(status==EFI_SUCCESS && a->NextFrameStart==budget);
        CHECK(a->LastRects==last_rects && a->LastPixels==last_pixels);
        if(oracle_pending_valid) { CHECK(a->PendingDirty.Count>0); ++deferred_frames; check_dirty_union(&a->PendingDirty); }
        else { CHECK(!a->PendingDirty.Count); ++skipped; }
    }
    return status;
}
static EFI_STATUS present_checked(APP *a,DIRTY *dirty,INT32 seconds,UINT32 failure_call)
{
    return present_checked_animation(a,dirty,seconds,failure_call,moving(a));
}
static void reset_state(APP *a,UINT64 now,BOOLEAN tools)
{
    DIRTY dirty={0};
    set_clock(a,now); a->Tools=a->LastTools=tools; a->Selection=a->DefaultSelection=0;
    a->Notice=0; a->Countdown=EFI_FALSE; a->NeedsRedraw=EFI_FALSE; a->NeedsFooterRedraw=EFI_FALSE; a->LastCounter=-1;
    a->ConInEx=&extended; a->NextFrameStart=0;
    a->PendingDirty.Count=0; a->LastVisual.Count=0; a->DirtyStatus=EFI_SUCCESS; a->PendingAnimation=EFI_FALSE;
    a->ScreenDebug=EFI_FALSE; a->DebugRedraw=EFI_FALSE;
    clear_expected(); auto_frame_open=0; last_commit_us=0;
    tbui_motion_init(&a->MainX,0); tbui_motion_init(&a->ToolsX,0); tbui_motion_init(&a->ToolWeight,0);
    tbui_snap_init(&a->Snap,now);
    dirty_add(a,&dirty,(RECT){0,0,(INT32)test_w,(INT32)test_h});
    CHECK(present_checked(a,&dirty,-1,0)==EFI_SUCCESS);
}
static void tick(APP *a,UINT64 now)
{
    DIRTY dirty={0};
    BOOLEAN wc=active_motion(a)->Active,ws=a->Snap.Active,wt=a->ToolWeight.Active;
    BOOLEAN needs=a->NeedsRedraw || a->NeedsFooterRedraw,page_changed=a->Tools!=a->LastTools;
    UINT64 deadline=a->NextFrameStart;
    INT32 seconds=a->Countdown?12:-1;
    set_clock(a,now); sample_motion(a,now);
    add_motion_dirty(a,&dirty,wc,ws,wt,now);
    if(wc && !active_motion(a)->Active) { ++carousel_terminals; CHECK(dirty.Count>0); }
    if(ws && !a->Snap.Active) { ++snap_terminals; CHECK(dirty.Count>0); }
    if(!wc && !active_motion(a)->Active && !needs && !page_changed &&
       (ws || a->Snap.Active) && (now>=deadline || !a->Snap.Active)) {
        CHECK(dirty.Count>0); ++snap_only_frames;
        make_oracle(a,seconds);
        if(memcmp(a->Frame.Pixels,reference_pixels,(size_t)test_w*test_h*4)) ++changed_tail_frames;
    }
    if(seconds!=a->LastCounter) dirty_add(a,&dirty,a->CounterRect);
    /* Empty input is intentional: it must flush a previously deferred terminal. */
    CHECK(present_checked(a,&dirty,seconds,0)==EFI_SUCCESS);
    a->LastCounter=seconds; a->LastTools=a->Tools; a->NeedsRedraw=EFI_FALSE; a->NeedsFooterRedraw=EFI_FALSE;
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
    for(i=0;i<160 && (moving(a) || a->PendingDirty.Count);++i) { now+=16667; tick(a,now); }
    CHECK(!moving(a) && !a->PendingDirty.Count); now+=16667; tick(a,now); return now;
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
    enforce_intervals=1; last_commit_us=0;
    for(i=0;i<90;++i) {
        UINT64 at=start+(UINT64)i*4000;
        while(event<sizeof(times)/sizeof(times[0]) && times[event]<=(UINT64)i*4000) {
            key(a,scans[event],0,start+times[event]); ++event;
        }
        tick(a,at); now=at;
    }
    CHECK(event==sizeof(times)/sizeof(times[0])); now=settle(a,now);
    CHECK(a->Selection==2); CHECK(interval_checks>0); enforce_intervals=0;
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
static void flush_pending_at_budget(APP *a,INT32 seconds)
{
    DIRTY empty={0}; UINT64 prior=blts,deadline=a->NextFrameStart;
    CHECK(a->PendingDirty.Count>0 && oracle_pending_valid);
    set_clock(a,deadline-1); CHECK(present_checked(a,&empty,seconds,0)==EFI_SUCCESS && blts==prior);
    set_clock(a,deadline); CHECK(present_checked(a,&empty,seconds,0)==EFI_SUCCESS && blts>prior);
    CHECK(!a->PendingDirty.Count && !oracle_pending_valid);
}
static void terminal_tests(APP *a)
{
    UINT64 now=10000000,before,prior;
    scenario="carousel-terminal-before-budget"; reset_state(a,now,EFI_FALSE);
    key(a,3,0,now+=20000); tick(a,now+=180000);
    a->NextFrameStart=now+1000000; before=carousel_terminals; prior=blts;
    tick(a,now+=180000); CHECK(carousel_terminals==before+1 && !a->MainX.Active && blts==prior);
    flush_pending_at_budget(a,-1);
    scenario="snap-terminal-before-budget"; reset_state(a,now+=2000000,EFI_FALSE);
    a->Snap.X=8*FP; a->Snap.Gain=FP/3; a->Snap.Active=EFI_TRUE;
    { DIRTY dirty={0}; set_clock(a,now+16667); dirty_add(a,&dirty,a->SnapBounds); CHECK(present_checked(a,&dirty,-1,0)==EFI_SUCCESS); }
    a->NextFrameStart=now+4000000; before=snap_terminals; prior=blts;
    tick(a,now+=3000000); CHECK(snap_terminals==before+1 && !a->Snap.Active && a->Snap.X==0 && a->Snap.Gain==0 && blts==prior);
    flush_pending_at_budget(a,-1);
    scenario="gear-focus-terminal-before-budget"; reset_state(a,now+=2000000,EFI_FALSE);
    key(a,2,0,now+=20000); CHECK(a->Selection==4 && a->MainX.Active);
    a->NextFrameStart=now+1000000; before=carousel_terminals; prior=blts;
    tick(a,now+=TBUI_ANIMATION_US); CHECK(carousel_terminals==before+1 && !a->MainX.Active && a->Selection==4 && blts==prior);
    flush_pending_at_budget(a,-1);
    scenario="active-frame-is-throttled"; reset_state(a,now+=2000000,EFI_FALSE);
    key(a,3,0,now+=20000); before=blts; tick(a,now+=1); CHECK(blts==before);
}
static void callback_and_error_tests(APP *a)
{
    DIRTY dirty={0},empty={0}; EFI_STATUS status; UINT64 before; UINT32 i,failed;
    static const RECT invalid[]={{0,0,0,1},{0,0,1,0},{-1,0,4,4},{0,-1,4,4},
        {2147483647,0,2147483647,1},{0,2147483647,1,2147483647}};
    scenario="all-disjoint-regions-complete-before-first-Blt"; reset_state(a,20000000,EFI_FALSE);
    dirty_add(a,&dirty,a->SnapBounds); dirty_add(a,&dirty,a->ToolRect); dirty_add(a,&dirty,a->CounterRect);
    CHECK(dirty.Count==3);
    /* Only requested regions are poisoned. Clean gaps must never be uploaded. */
    for(i=0;i<dirty.Count;++i) {
        RECT r=dirty_at(&dirty,i); INT32 y;
        for(y=r.Y;y<r.Y+r.H;++y) memset(a->Frame.Pixels+(UINTN)y*test_w+r.X,0xd7,(size_t)r.W*4);
    }
    a->Snap.X=4*FP; a->Snap.Gain=FP/4; set_clock(a,20020000);
    CHECK(present_checked(a,&dirty,11,0)==EFI_SUCCESS && call_index==3);
    for(failed=1;failed<=dirty.Count;++failed) {
        scenario="Blt-error-at-first-second-and-last-callback-retains-whole-union";
        set_clock(a,a->NextFrameStart); before=blts;
        status=present_checked(a,&dirty,11,failed);
        CHECK(status==EFIERR(31) && call_index==failed && blts==before+failed && a->PendingDirty.Count>0);
        set_clock(a,virtual_now+1);
        CHECK(present_checked(a,&empty,11,0)==EFI_SUCCESS && call_index==3 && !a->PendingDirty.Count);
    }
    scenario="present-parameter-bounds-and-invalid-direct-fallback"; raw_present=1; fail_blt_at=0;
    for(i=0;i<sizeof(invalid)/sizeof(invalid[0]);++i) {
        before=blts; CHECK(present_region(a,invalid[i])==EFI_INVALID_PARAMETER); CHECK(blts==before);
    }
    before=blts; CHECK(present_region(a,(RECT){(INT32)test_w-1,0,2,1})==EFI_INVALID_PARAMETER); CHECK(blts==before);
    CHECK(present_region(a,(RECT){0,(INT32)test_h-1,1,2})==EFI_INVALID_PARAMETER); CHECK(blts==before);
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
static void dirty_capacity_test(APP *a)
{
    DIRTY dirty={0}; UINT32 i; UINT64 before;
    static const RECT overlap[]={{-4,-3,8,7},{30,30,40,4},{48,18,4,40},{48,18,4,40},
        {31,31,2,2},{34,34,10,9},{44,34,10,9},{38,39,29,3}};
    scenario="dirty-subtract-overlap-duplicates-adjacency-and-clipping"; reset_state(a,85000000,EFI_FALSE);
    for(i=0;i<sizeof(overlap)/sizeof(overlap[0]);++i) {
        expect_rect(overlap[i]); dirty_add(a,&dirty,overlap[i]);
    }
    check_dirty_union(&dirty); set_clock(a,a->NextFrameStart);
    CHECK(present_checked_animation(a,&dirty,-1,0,EFI_FALSE)==EFI_SUCCESS);
    dirty.Count=0;
    scenario="dirty-saturation-169-disjoint-requests-no-clean-gaps";
    for(i=0;i<169;++i) {
        RECT r={20+(INT32)(i%13)*12,20+(INT32)(i/13)*12,3,3}; INT32 y;
        expect_rect(r); dirty_add(a,&dirty,r);
        for(y=r.Y;y<r.Y+r.H;++y) memset(a->Frame.Pixels+(UINTN)y*test_w+r.X,0xd7,(size_t)r.W*4);
    }
    CHECK(dirty.Count==169 && dirty.Extra && !EFI_ERROR(a->DirtyStatus)); check_dirty_union(&dirty);
    before=blts; set_clock(a,a->NextFrameStart);
    CHECK(present_checked_animation(a,&dirty,-1,0,EFI_FALSE)==EFI_SUCCESS && blts==before+169);
    if(dirty.Extra) CHECK(app_free(a,dirty.Extra)==EFI_SUCCESS);
    printf("BOUNDARY dirty-exact-union-and-spill-169 size=%ux%u failures=%llu\n",test_w,test_h,failures);
}
#if TRIBOOT_SCREEN_DIAGNOSTICS
typedef struct {
    UINT32 AnimationFrames,StatCount,StatDropped,LastRects,MaxRects,LastPixels;
    UINT64 DrawTotalUs,PresentTotalUs,MaxDrawUs,MaxPresentUs,LastDrawUs,LastPresentUs;
} STATS_SNAPSHOT;
static STATS_SNAPSHOT capture_stats(APP *a)
{
    return (STATS_SNAPSHOT){a->AnimationFrames,a->StatCount,a->StatDropped,a->LastRects,a->MaxRects,a->LastPixels,
        a->DrawTotalUs,a->PresentTotalUs,a->MaxDrawUs,a->MaxPresentUs,a->LastDrawUs,a->LastPresentUs};
}
static void check_stats_unchanged(APP *a,STATS_SNAPSHOT saved)
{
    STATS_SNAPSHOT current=capture_stats(a);
    CHECK(current.AnimationFrames==saved.AnimationFrames && current.StatCount==saved.StatCount &&
          current.StatDropped==saved.StatDropped && current.LastRects==saved.LastRects &&
          current.MaxRects==saved.MaxRects && current.LastPixels==saved.LastPixels &&
          current.DrawTotalUs==saved.DrawTotalUs && current.PresentTotalUs==saved.PresentTotalUs &&
          current.MaxDrawUs==saved.MaxDrawUs && current.MaxPresentUs==saved.MaxPresentUs &&
          current.LastDrawUs==saved.LastDrawUs && current.LastPresentUs==saved.LastPresentUs);
}
static void diagnostic_transition_test(APP *a)
{
    DIRTY dirty={0},empty={0}; EFI_KEY_DATA data={0}; const char *choice=0;
    UINT32 phase; UINT64 now=90000000,before,budget; STATS_SNAPSHOT saved;
    scenario="diagnostic-entry-return-deferred-full-upload-and-Blt-retry";
    reset_state(a,now,EFI_FALSE); a->Diagnostic=EFI_TRUE; saved=capture_stats(a);
    rotate_selection(a,1,now+1); dirty_add(a,&dirty,a->MotionRect);
    set_clock(a,now+1); before=blts;
    CHECK(present_checked_animation(a,&dirty,-1,0,EFI_TRUE)==EFI_SUCCESS && blts==before);
    CHECK(a->PendingAnimation && a->PendingDirty.Count && !a->PendingStatsExcluded);
    check_stats_unchanged(a,saved);
    for(phase=0;phase<2;++phase) {
        now=virtual_now+1; set_clock(a,now);
        if(phase) {
            dirty.Count=0; dirty_add(a,&dirty,a->MotionRect); before=blts;
            CHECK(present_checked_animation(a,&dirty,-1,0,EFI_TRUE)==EFI_SUCCESS && blts==before);
            CHECK(a->PendingAnimation && a->PendingDirty.Count); check_stats_unchanged(a,saved);
        }
        data.Key.ScanCode=phase?23:SCREEN_DEBUG_SCAN_CODE;
        CHECK(handle_key(a,&data,now,&choice)==EFI_NOT_READY && !choice);
        CHECK(a->ScreenDebug==!phase && a->DebugRedraw && a->PendingStatsExcluded);
        budget=a->NextFrameStart; before=blts; dirty.Count=0;
        dirty_add(a,&dirty,(RECT){0,0,(INT32)test_w,(INT32)test_h});
        CHECK(present_checked_animation(a,&dirty,-1,0,EFI_FALSE)==EFI_SUCCESS && blts==before);
        a->DebugRedraw=EFI_FALSE; /* The real loop clears this even when deferred. */
        CHECK(a->PendingStatsExcluded && a->PendingDirty.Count);
        CHECK(a->PendingDirty.Count==1 &&
              equal_rect(a->PendingDirty.R[0],(RECT){0,0,(INT32)test_w,(INT32)test_h}));
        check_stats_unchanged(a,saved);
        set_clock(a,budget-1);
        CHECK(present_checked_animation(a,&empty,-1,0,EFI_FALSE)==EFI_SUCCESS && blts==before);
        CHECK(a->PendingStatsExcluded); check_stats_unchanged(a,saved);
        set_clock(a,budget);
        CHECK(present_checked_animation(a,&empty,-1,1,EFI_FALSE)==EFIERR(31) && blts==before+1);
        CHECK(a->PendingStatsExcluded && a->PendingDirty.Count && a->NextFrameStart==budget);
        check_stats_unchanged(a,saved);
        set_clock(a,budget+1);
        CHECK(present_checked_animation(a,&empty,-1,0,EFI_FALSE)==EFI_SUCCESS && blts==before+2);
        CHECK(!a->PendingStatsExcluded && !a->PendingDirty.Count && !a->PendingAnimation);
        check_stats_unchanged(a,saved);
        if(!phase) {
            /* ScreenDebug alone excludes both statistic sinks after the marker clears. */
            dirty.Count=0; dirty_add(a,&dirty,(RECT){0,0,(INT32)test_w,(INT32)test_h});
            set_clock(a,a->NextFrameStart);
            CHECK(present_checked_animation(a,&dirty,-1,0,EFI_TRUE)==EFI_SUCCESS);
            CHECK(!a->PendingStatsExcluded); check_stats_unchanged(a,saved);
        }
    }
    /* A later ordinary animation must be counted: exclusion is not sticky. */
    dirty.Count=0; dirty_add(a,&dirty,a->MotionRect); set_clock(a,a->NextFrameStart);
    CHECK(present_checked_animation(a,&dirty,-1,0,EFI_TRUE)==EFI_SUCCESS);
    CHECK(a->AnimationFrames==saved.AnimationFrames+1 && a->StatCount==saved.StatCount+1 &&
          a->StatDropped==saved.StatDropped && !a->PendingStatsExcluded);
    a->Diagnostic=EFI_FALSE; a->NeedsRedraw=EFI_FALSE; a->NeedsFooterRedraw=EFI_FALSE; a->DebugRedraw=EFI_FALSE;
    printf("BOUNDARY diagnostic-deferred-transition-and-retry size=%ux%u failures=%llu\n",test_w,test_h,failures);
}
#endif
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
    make_oracle(a,TRIBOOT_TIMEOUT_SECONDS); clear_expected(); expect_rect((RECT){0,0,(INT32)test_w,(INT32)test_h}); begin_upload();
    present_app=a; call_index=0; fail_blt_at=0;
    status=run_picker(a,&choice); CHECK(status==EFIERR(31) && !choice && call_index==1);
    scenario="run-picker-propagates-wait-error"; reset_state(a,41000000,EFI_FALSE);
    input_status=EFI_NOT_READY; wait_status=EFIERR(32); choice=0;
    make_oracle(a,TRIBOOT_TIMEOUT_SECONDS); clear_expected(); expect_rect((RECT){0,0,(INT32)test_w,(INT32)test_h}); begin_upload(); call_index=0;
    status=run_picker(a,&choice); CHECK(status==EFIERR(32) && !choice && wait_calls>0);
    scenario="active-wait-propagates-event-error";
    a->NextFrameStart=~0ULL; check_status=EFIERR(34);
    CHECK(wait_active_frame(a)==EFIERR(34) && check_calls>0); check_status=EFI_NOT_READY;
    input_status=EFI_NOT_READY;
}
static void footer_upload_area_test(APP *a)
{
    UINT32 deferred;
    RECT footer=logical_rect(a,180,630,920,42);
    for(deferred=0;deferred<2;++deferred) {
        DIRTY dirty={0},empty={0}; EFI_KEY_DATA data={0}; const char *choice=0;
        UINT64 before,at=82000000+(UINT64)deferred*2000000,budget;
        scenario=deferred?"stationary-save-footer-deferred-real-Blt":"stationary-save-footer-immediate-real-Blt";
        reset_state(a,at,EFI_TRUE); budget=a->NextFrameStart;
        at=deferred?at+1:budget;
        data.Key.UnicodeChar=13;
        data.KeyState.KeyShiftState=EFI_SHIFT_STATE_VALID|EFI_LEFT_CONTROL_PRESSED;
        CHECK(handle_key(a,&data,at,&choice)==EFI_NOT_READY && !choice && a->Notice==3);
        CHECK(a->NeedsFooterRedraw && !a->NeedsRedraw && !moving(a));
        add_motion_dirty(a,&dirty,EFI_FALSE,EFI_FALSE,EFI_FALSE,at);
        CHECK(dirty.Count==1 && equal_rect(dirty.R[0],footer));
        before=blts; set_clock(a,at);
        CHECK(present_checked_animation(a,&dirty,-1,0,EFI_FALSE)==EFI_SUCCESS);
        /* The production loop clears event flags even when presentation defers. */
        a->NeedsRedraw=EFI_FALSE; a->NeedsFooterRedraw=EFI_FALSE;
        if(deferred) {
            CHECK(blts==before && a->PendingDirty.Count==1 && !a->PendingAnimation);
            CHECK(equal_rect(a->PendingDirty.R[0],footer));
            set_clock(a,budget-1);
            CHECK(present_checked_animation(a,&empty,-1,0,EFI_FALSE)==EFI_SUCCESS && blts==before);
            set_clock(a,budget);
            CHECK(present_checked_animation(a,&empty,-1,0,EFI_FALSE)==EFI_SUCCESS);
        }
        CHECK(blts==before+1 && call_index==1 && !a->PendingDirty.Count);
        CHECK(equal_rect(last_upload_rect,footer));
        CHECK((UINT64)last_upload_rect.W*last_upload_rect.H<(UINT64)a->MotionRect.W*a->MotionRect.H);
        if(test_w==2560 && test_h==1600) CHECK((UINT64)last_upload_rect.W*last_upload_rect.H==154560ULL);
        printf("FOOTER_UPLOAD size=%ux%u deferred=%u pixels=%llu motion_pixels=%llu\n",test_w,test_h,deferred,
            (UINT64)last_upload_rect.W*last_upload_rect.H,(UINT64)a->MotionRect.W*a->MotionRect.H);

        scenario="unknown-key-clears-old-notice-with-footer-only-upload";
        at=a->NextFrameStart; data=(EFI_KEY_DATA){0}; data.Key.UnicodeChar='x'; dirty.Count=0;
        CHECK(handle_key(a,&data,at,&choice)==EFI_NOT_READY && !choice && !a->Notice);
        CHECK(a->NeedsFooterRedraw && !a->NeedsRedraw && !moving(a));
        add_motion_dirty(a,&dirty,EFI_FALSE,EFI_FALSE,EFI_FALSE,at);
        CHECK(dirty.Count==1 && equal_rect(dirty.R[0],footer));
        before=blts; set_clock(a,at);
        CHECK(present_checked_animation(a,&dirty,-1,0,EFI_FALSE)==EFI_SUCCESS && blts==before+1);
        CHECK(equal_rect(last_upload_rect,footer)); a->NeedsFooterRedraw=EFI_FALSE;

        scenario="unknown-key-without-notice-does-not-upload";
        dirty.Count=0; before=blts; budget=a->NextFrameStart;
        CHECK(handle_key(a,&data,at+1,&choice)==EFI_NOT_READY && !choice);
        add_motion_dirty(a,&dirty,EFI_FALSE,EFI_FALSE,EFI_FALSE,at+1);
        CHECK(!dirty.Count && !a->NeedsFooterRedraw && !a->NeedsRedraw);
        set_clock(a,budget);
        CHECK(present_checked_animation(a,&dirty,-1,0,EFI_FALSE)==EFI_SUCCESS && blts==before);
        CHECK(a->NextFrameStart==budget);

        scenario="ordinary-arrow-uploads-motion-without-footer";
        at=budget; data=(EFI_KEY_DATA){0}; data.Key.ScanCode=3; dirty.Count=0;
        CHECK(handle_key(a,&data,at,&choice)==EFI_NOT_READY && !choice);
        CHECK(!a->NeedsFooterRedraw && !a->NeedsRedraw && moving(a));
        sample_motion(a,at); add_motion_dirty(a,&dirty,EFI_TRUE,EFI_TRUE,EFI_FALSE,at);
        CHECK(dirty.Count>0);
        before=blts;
        CHECK(present_checked_animation(a,&dirty,-1,0,EFI_TRUE)==EFI_SUCCESS && blts>before);
        CHECK(upload_pixels<(UINT64)a->MotionRect.W*a->MotionRect.H);
        tick(a,at+TBUI_ANIMATION_US/2);
        CHECK(upload_pixels<(UINT64)a->MotionRect.W*a->MotionRect.H);
        settle(a,virtual_now);
    }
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
    set_mode_calls=0;
    setup_phase=1; status=setup_display(a); setup_phase=0;
    CHECK(status==EFI_SUCCESS);
}
static void release_display(APP *a)
{
    present_app=a; cleanup_phase=1; CHECK(cleanup(a,EFI_SUCCESS)==EFI_SUCCESS); cleanup_phase=0;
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
    CHECK(set_mode_calls==(expected_mode?1U:0U));
    release_display(&a);
    CHECK(set_mode_calls==(expected_mode?2U:0U));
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
    display_preference_case("same-EDID-current-mode-entry-exit-zero-SetMode",all,6,1024,768,0,0,1024,768);
    { static const MODE_SIZE same[]={{2560,1600},{1280,800}};
      display_preference_case("same-preferred-current-mode-entry-exit-zero-SetMode",same,2,0,0,0,0,2560,1600); }
    { APP a; static const MODE_SIZE failed[]={{1600,900},{2560,1600}};
      scenario="failed-preferred-mode-does-not-reset-unchanged-current"; reject_set_mode=1;
      configure_display(&a,failed,2,1600,900);
      CHECK(set_mode_calls==1 && !a.ModeChanged && gop_mode.Mode==0);
      release_display(&a); CHECK(set_mode_calls==1); reject_set_mode=~0U; }
    { APP a; static const MODE_SIZE failed_native[]={{1600,900},{2560,1600}};
      scenario="EDID-2560x1600-duplicate-preference-failed-SetMode-once";
      make_edid(active_edid_bytes,2560,1600); active_edid.SizeOfEdid=128;
      active_edid.Edid=active_edid_bytes; active_edid_present=1; reject_set_mode=1;
      configure_display(&a,failed_native,2,1600,900);
      CHECK(a.NativeW==2560 && a.NativeH==1600 && set_mode_calls==1 &&
            !a.ModeChanged && gop_mode.Mode==0 && a.SelectedMode==0 &&
            a.Frame.Width==1600 && a.Frame.Height==900);
      release_display(&a); CHECK(set_mode_calls==1); reject_set_mode=~0U;
      printf("BOUNDARY EDID-2560x1600-duplicate-failed-SetMode attempts=%u failures=%llu\n",set_mode_calls,failures); }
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
    CHECK(TBUI_ANIMATION_US==240000ULL && FRAME_INTERVAL_US>=16667ULL && SIDE_OPACITY==128U);
    CHECK(sizeof(a->Glyphs)/sizeof(a->Glyphs[0])==10U);
    { UINT32 i; for(i=0;i<10;++i) CHECK(a->Glyphs[i].Pixels && a->Glyphs[i].Width && a->Glyphs[i].Height);
      for(i=0;i<TBUI_LABEL_COUNT;++i) CHECK(a->Labels[i].Pixels && a->Labels[i].Width && a->Labels[i].Height);
      for(i=0;i<TBUI_DEBUG_COUNT;++i) CHECK(a->DebugText[i].Pixels && a->DebugText[i].Width && a->DebugText[i].Height); }
    reference_pixels=malloc((size_t)w*h*4); video_pixels=malloc((size_t)w*h*4); oracle_pending_mask=calloc((size_t)w*h,1); attempt_writes=calloc((size_t)w*h,1);
    if(!reference_pixels || !video_pixels || !oracle_pending_mask || !attempt_writes) fatal("oracle allocation failed");
    memset(video_pixels,0xb3,(size_t)w*h*4); present_app=a;
}
static void release(APP *a)
{
    UINT32 i;
    for(i=0;i<MAX_ALLOCS;++i) if(allocations[i].User) check_guard(&allocations[i]);
    for(i=0;i<1024;++i) if(a->OwnedPools[i]) CHECK(app_free(a,a->OwnedPools[i])==EFI_SUCCESS);
    CHECK(a->OwnedBytes==0 && allocated_bytes==0); free(reference_pixels); free(video_pixels); free(oracle_pending_mask); free(attempt_writes);
    reference_pixels=video_pixels=0; oracle_pending_mask=attempt_writes=0;
}
static void pending_and_input_load_tests(APP *a)
{
    DIRTY first={.R={{-4,-3,8,7}},.Count=1},second={.R={{(INT32)test_w-3,(INT32)test_h-4,8,9}},.Count=1},empty={0};
    UINT64 before,now=60000000; const char *choice=0; EFI_STATUS status;
    scenario="deferred-disjoint-dirties-accumulate-and-empty-flush"; reset_state(a,now,EFI_FALSE);
    before=blts; set_clock(a,now+1); CHECK(present_checked(a,&first,-1,0)==EFI_SUCCESS && blts==before);
    set_clock(a,now+2); CHECK(present_checked(a,&second,-1,0)==EFI_SUCCESS && blts==before);
    CHECK(a->PendingDirty.Count==2); flush_pending_at_budget(a,-1);
    scenario="idle-no-upload-no-budget-change"; before=blts; now=virtual_now;
    { UINT32 i; UINT64 budget=a->NextFrameStart;
      for(i=0;i<100;++i) { set_clock(a,now+(UINT64)i*16667); CHECK(present_checked(a,&empty,-1,0)==EFI_SUCCESS); }
      CHECK(blts==before && a->NextFrameStart==budget); }
    scenario="real-run-picker-saturated-input-keeps-frame-budget"; reset_state(a,70000000,EFI_FALSE);
    loaded_app=a; loaded_input=1; loaded_reads=0; loaded_limit=800;
    before=blts; enforce_intervals=1; last_commit_us=0; fail_blt_at=0; present_app=a;
    status=run_picker(a,&choice);
    CHECK(status==EFIERR(39) && !choice && loaded_reads==loaded_limit+1 && blts>before+20);
    close_auto_frame(); loaded_input=0; enforce_intervals=0; clear_expected();
    /* Preserve the accumulated terminal state after saturated input as well. */
    expect_dirty(&a->PendingDirty); settle(a,virtual_now+16667);
    CHECK(minimum_interval>=16667ULL && interval_checks>30);
    scenario="real-run-picker-slow-input-uses-key-return-time"; reset_state(a,75000000,EFI_FALSE);
    loaded_app=a; loaded_input=1; loaded_reads=0; loaded_limit=24; loaded_read_delay_us=40000;
    before=blts; enforce_intervals=1; last_commit_us=0; fail_blt_at=0; present_app=a;
    status=run_picker(a,&choice);
    CHECK(status==EFIERR(39) && !choice && loaded_reads==loaded_limit+1 && blts>before+10);
    close_auto_frame(); loaded_input=0; loaded_read_delay_us=1000; enforce_intervals=0; clear_expected();
    expect_dirty(&a->PendingDirty); settle(a,virtual_now+16667);
}
static void event_terminal_test(APP *a)
{
    UINT64 before; const char *choice=0; EFI_STATUS status;
    scenario="real-run-picker-repeated-focus-after-blocking-input-terminal";
    reset_state(a,79000000,EFI_FALSE);
    loaded_app=a; terminal_input=1; terminal_reads=0; memset(terminal_uploads,0,sizeof(terminal_uploads)); memset(terminal_frames,0,sizeof(terminal_frames)); before=blts;
    fail_blt_at=0; present_app=a;
    status=run_picker(a,&choice);
    CHECK(status==EFIERR(40) && !choice && terminal_reads==3);
    /* Exactly one startup upload and one for each of the two input events. */
    close_auto_frame(); CHECK(blts>=before+3 && !a->PendingDirty.Count);
    CHECK(terminal_frames[0]==1 && terminal_frames[1]==1 && terminal_frames[2]==1); CHECK(terminal_uploads[0]>0 && terminal_uploads[1]>0 && terminal_uploads[2]>0);
    CHECK(!a->Countdown && a->LastCounter==-1 && !a->MainX.Active);
    CHECK(a->Selection==4 && a->MainX.Current==a->MainX.To);
    CHECK(upload_pixels<(UINT64)a->MotionRect.W*a->MotionRect.H);
    close_auto_frame(); terminal_input=0; clear_expected();
    make_oracle(a,-1);
    compare_pixels(video_pixels,reference_pixels,(UINTN)test_w*test_h,"event-terminal-full-upload");
    printf("EVENT_TERMINAL size=%ux%u uploads=%llu failures=%llu\n",test_w,test_h,blts-before,failures);
}
static void export_ppm(APP *a,const char *label,INT32 seconds)
{
    char path[2048]; FILE *f; UINT32 x,y;
    if(!snapshot_dir) return;
    if(snprintf(path,sizeof(path),"%s/%s_%ux%u.ppm",snapshot_dir,label,test_w,test_h)<0) fatal("snapshot path formatting");
    f=fopen(path,"wb"); if(!f) fatal("cannot create PPM snapshot");
    if(fprintf(f,"P6\n%u %u\n255\n",test_w,test_h)<0) fatal("cannot write PPM header");
    for(y=0;y<test_h;++y) for(x=0;x<test_w;++x) {
        PIXEL p=video_pixels[(UINTN)y*test_w+x]; UINT8 rgb[3]={p.Red,p.Green,p.Blue};
        if(fwrite(rgb,1,3,f)!=3) fatal("cannot write PPM pixels");
    }
    if(fclose(f)) fatal("cannot close PPM snapshot");
    printf("SNAPSHOT %s seconds=%d width=%u height=%u source=actual-C-compositor-and-GOP-RAM-upload\n",path,seconds,test_w,test_h);
    (void)a;
}
static void countdown_snapshot_tests(APP *a)
{
    static const INT32 seconds[]={15,10,9,1}; static const char *labels[]={"countdown_15","countdown_10","countdown_9","countdown_1"};
    UINT32 i; UINT64 now=80000000; DIRTY dirty={0};
    scenario="countdown-15-10-9-1-and-cancel-actual-compositor"; reset_state(a,now,EFI_FALSE);
    for(i=0;i<4;++i) {
        RECT r=a->CounterRect; UINTN n=(UINTN)test_w*test_h; UINT32 x,y,ink=0;
        a->Countdown=EFI_TRUE; dirty.Count=0; dirty_add(a,&dirty,r); set_clock(a,now+=20000);
        CHECK(present_checked(a,&dirty,seconds[i],0)==EFI_SUCCESS && call_index==1);
        for(y=(UINT32)r.Y;y<(UINT32)(r.Y+r.H);++y) for(x=(UINT32)r.X;x<(UINT32)(r.X+r.W);++x)
            if(memcmp(video_pixels+(UINTN)y*test_w+x,a->Background.Pixels+(UINTN)y*test_w+x,4)) ++ink;
        CHECK(ink>0 && n>ink); a->LastCounter=seconds[i]; export_ppm(a,labels[i],seconds[i]);
    }
    key(a,0,'x',now+=20000); CHECK(!a->Countdown && !a->PendingDirty.Count);
    { RECT r=a->CounterRect; INT32 y;
      for(y=r.Y;y<r.Y+r.H;++y) compare_pixels(video_pixels+(UINTN)y*test_w+r.X,
          a->Background.Pixels+(UINTN)y*test_w+r.X,(UINTN)r.W,"cancel-removes-all-counter-ink"); }
    export_ppm(a,"countdown_cancelled",-1);
}
static void gear_preview_test(APP *a)
{
    DIRTY dirty={0}; UINT64 now=83000000; UINT32 x,y;
    SURFACE *tile=&a->CarouselTile[0][4];
    INT32 left=(INT32)tile->Width,top=(INT32)tile->Height,right=-1,bottom=-1;
    scenario="gear-medallion-body-and-ring-centres";
    for(y=0;y<(UINT32)scaled(a,150);++y)for(x=0;x<tile->Width;++x)
        if(tile->Pixels[(UINTN)y*tile->Width+x].Reserved) {
            if((INT32)x<left)left=(INT32)x;if((INT32)x>right)right=(INT32)x;
            if((INT32)y<top)top=(INT32)y;if((INT32)y>bottom)bottom=(INT32)y;
        }
    CHECK(left<=right && top<=bottom);
    CHECK(abs(left+right+1-2*tile_anchor_x(tile))<=2);
    CHECK(abs(top+bottom+1-2*tile_anchor_y(tile))<=2);
    reset_state(a,now,EFI_FALSE);
    a->Selection=4;tbui_motion_init(&a->MainX,4LL*CAROUSEL_SPACING*FP);
    dirty_add(a,&dirty,(RECT){0,0,(INT32)test_w,(INT32)test_h});set_clock(a,now+20000);
    CHECK(present_checked(a,&dirty,-1,0)==EFI_SUCCESS);export_ppm(a,"gear-selected",-1);
    reset_state(a,now+40000,EFI_FALSE);export_ppm(a,"gear-side",-1);
    { static const char *names[]={"main-firpe","tools-install","tools-safe"}; UINT32 j;
      for(j=0;j<3;++j) {
        reset_state(a,now+60000+(UINT64)j*40000,(BOOLEAN)(j>0));
        a->Selection=j?j-1:3; tbui_motion_init(active_motion(a),(INT64)a->Selection*CAROUSEL_SPACING*FP);
        dirty.Count=0; dirty_add(a,&dirty,(RECT){0,0,(INT32)test_w,(INT32)test_h}); set_clock(a,a->NextFrameStart);
        CHECK(present_checked(a,&dirty,-1,0)==EFI_SUCCESS); export_ppm(a,names[j],-1);
      }
    }
}
int main(int argc,char **argv)
{
    APP *a; UINT32 i;
    static const UINT32 sizes[][2]={{1280,800},{1920,1080},{1024,768},{2560,1600}};
    if(argc!=2 && argc!=3) fatal("usage: render_check.exe LOCAL_ASSETS_BIN [SNAPSHOT_DIR]");
    snapshot_dir=argc==3?argv[2]:0;
    a=malloc(sizeof(*a)); if(!a) fatal("APP allocation failed");
    display_preference_tests();
    for(i=0;i<sizeof(sizes)/sizeof(sizes[0]);++i) {
        UINT64 before=frames;
        setup(a,argv[1],sizes[i][0],sizes[i][1]); tool_weight_visual_test(a); sequence_tests(a); terminal_tests(a);
        callback_and_error_tests(a); input_error_tests(a); pending_and_input_load_tests(a);
        dirty_capacity_test(a); footer_upload_area_test(a); event_terminal_test(a);
#if TRIBOOT_SCREEN_DIAGNOSTICS
        diagnostic_transition_test(a);
#endif
        countdown_snapshot_tests(a); gear_preview_test(a); release(a);
        printf("MATRIX %ux%u frames=%llu failures=%llu\n",test_w,test_h,frames-before,failures); fflush(stdout);
    }
    free(a);
    printf("R3 deferred=%llu empty_flushes=%llu interval_checks=%llu minimum_interval_us=%llu\n",
        deferred_frames,empty_flushes,interval_checks,minimum_interval);
    printf("RESULT {\"assertions\":%llu,\"failures\":%llu,\"frames\":%llu,\"blt_calls\":%llu,\"pixel_comparisons\":%llu,"
        "\"skipped_frames\":%llu,\"snap_only_frames\":%llu,\"changed_tail_frames\":%llu,\"carousel_terminals\":%llu,"
        "\"snap_terminals\":%llu,\"first_blt_checks\":%llu,\"disjoint_frames\":%llu,\"peak_pool_bytes\":%llu}\n",
        assertions,failures,frames,blts,pixel_comparisons,skipped,snap_only_frames,changed_tail_frames,
        carousel_terminals,snap_terminals,first_blt_checks,disjoint_frames,peak_bytes);
    return failures?1:0;
}
