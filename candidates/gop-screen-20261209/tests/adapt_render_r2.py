"""One-time R2 adaptation of the copied baseline; writes only tests/render_check.c."""
from pathlib import Path
P=Path(__file__).with_name('render_check.c')
s=P.read_text(encoding='utf-8')
def replace(old,new):
    global s
    if s.count(old)!=1: raise ValueError(f'Expected one maintenance anchor: {old[:100]!r}')
    s=s.replace(old,new)
replace('static int setup_phase,raw_present;', '''static int setup_phase,raw_present;
static RECT oracle_pending; static int oracle_pending_valid;
/* Independent clipping/hull: do not use production dirty_add to predict bounds. */
static RECT bounded_hull(RECT a,RECT b)
{
    INT32 left=a.X<b.X?a.X:b.X,top=a.Y<b.Y?a.Y:b.Y;
    INT32 right=a.X+a.W>b.X+b.W?a.X+a.W:b.X+b.W;
    INT32 bottom=a.Y+a.H>b.Y+b.H?a.Y+a.H:b.Y+b.H;
    return (RECT){left,top,right-left,bottom-top};
}
static RECT independent_clip(RECT r)
{
    INT64 left=r.X,top=r.Y,right=left+r.W,bottom=top+r.H;
    if(left<0) left=0; if(top<0) top=0;
    if(right>(INT64)test_w) right=test_w;
    if(bottom>(INT64)test_h) bottom=test_h;
    if(right<=left || bottom<=top) return (RECT){0};
    return (RECT){(INT32)left,(INT32)top,(INT32)(right-left),(INT32)(bottom-top)};
}
static void expect_dirty(const DIRTY *d)
{
    UINT32 i;
    for(i=0;i<d->Count;++i) {
        RECT r=independent_clip(d->R[i]);
        if(r.W<=0 || r.H<=0) continue;
        oracle_pending=oracle_pending_valid?bounded_hull(oracle_pending,r):r;
        oracle_pending_valid=1;
    }
    expected_dirty=(DIRTY){0};
    if(oracle_pending_valid) { expected_dirty.R[0]=oracle_pending; expected_dirty.Count=1; }
}''')
replace('''        RECT r={0};
        CHECK(call_index<=expected_dirty.Count);
        if(call_index<=expected_dirty.Count) r=expected_dirty.R[call_index-1];''','''        RECT r={0};
        CHECK(call_index==1 && expected_dirty.Count>0);
        if(expected_dirty.Count) {
            UINT32 i; r=expected_dirty.R[0];
            for(i=1;i<expected_dirty.Count;++i) r=bounded_hull(r,expected_dirty.R[i]);
        }''')
replace('''    CHECK(g==&gop && mode<mode_count);
    if(mode>=mode_count) return EFI_INVALID_PARAMETER;
    gop_mode.Mode=mode; current_info=infos[mode]; return EFI_SUCCESS;''','''    CHECK(g==&gop && mode<mode_count); ++set_mode_calls;
    if(mode>=mode_count) return EFI_INVALID_PARAMETER;
    if(mode==reject_set_mode) return EFIERR(36);
    gop_mode.Mode=mode; current_info=infos[mode]; return EFI_SUCCESS;''')
replace('''static EFI_STATUS EFIAPI native_ex_read(EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *in,EFI_KEY_DATA *key)
{ CHECK(in==&extended); ++input_reads; (void)key; return input_status; }''','''static EFI_STATUS EFIAPI native_ex_read(EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *in,EFI_KEY_DATA *key)
{
    CHECK(in==&extended); ++input_reads;
    if(loaded_input) {
        if(loaded_reads++>=loaded_limit) return EFIERR(39);
        set_clock(loaded_app,virtual_now+1000);
        key->Key.ScanCode=loaded_reads%7<4?3:4;
        return EFI_SUCCESS;
    }
    return input_status;
}''')
replace('''    CHECK(event==(EFI_EVENT)1 || event==(EFI_EVENT)2); ++check_calls; return check_status;''','''    CHECK(event==(EFI_EVENT)1 || event==(EFI_EVENT)2); ++check_calls;
    if(loaded_input) return EFI_SUCCESS; /* Saturated input is always ready. */
    return check_status;''')
start=s.index('static EFI_STATUS present_checked(')
end=s.index('static void reset_state(',start)
s=s[:start]+'''static EFI_STATUS present_checked(APP *a,DIRTY *dirty,INT32 seconds,UINT32 failure_call)
{
    EFI_STATUS status; UINT64 budget=a->NextFrameStart;
    UINT32 last_rects=a->LastRects,last_pixels=a->LastPixels;
    int due;
    expect_dirty(dirty); due=oracle_pending_valid && virtual_now>=budget;
    make_oracle(a,seconds); present_app=a; call_index=0;
    fail_blt_at=failure_call; raw_present=0;
    if(dirty->Count>1) ++disjoint_frames;
    status=render_frame(a,dirty,seconds,moving(a));
    CHECK(call_index==(due?1U:0U));
    if(call_index) {
        ++frames;
        compare_pixels(a->Frame.Pixels,reference_pixels,(UINTN)test_w*test_h,"dirty-versus-full");
        if(!EFI_ERROR(status)) {
            compare_pixels(video_pixels,reference_pixels,(UINTN)test_w*test_h,"RAM-upload-versus-full");
            CHECK(!a->PendingDirty.Count);
            oracle_pending_valid=0;
            if(!dirty->Count) ++empty_flushes;
        } else CHECK(a->PendingDirty.Count>0);
    } else {
        CHECK(status==EFI_SUCCESS && a->NextFrameStart==budget);
        CHECK(a->LastRects==last_rects && a->LastPixels==last_pixels);
        if(oracle_pending_valid) { CHECK(a->PendingDirty.Count>0); ++deferred_frames; }
        else { CHECK(!a->PendingDirty.Count); ++skipped; }
    }
    return status;
}
''' +s[end:]
replace('''    a->ConInEx=&extended; a->NextFrameStart=0;''','''    a->ConInEx=&extended; a->NextFrameStart=0;
    a->PendingDirty.Count=0; a->PendingAnimation=EFI_FALSE;
    a->ScreenDebug=EFI_FALSE; a->DebugRedraw=EFI_FALSE;
    oracle_pending_valid=0; last_commit_us=0;''')
replace('''    if(dirty.Count) CHECK(present_checked(a,&dirty,seconds,0)==EFI_SUCCESS);
    else { UINT64 prior=blts; CHECK(render_frame(a,&dirty,seconds,moving(a))==EFI_SUCCESS); CHECK(blts==prior); ++skipped; }''','''    /* Empty input is intentional: it must flush a previously deferred terminal. */
    CHECK(present_checked(a,&dirty,seconds,0)==EFI_SUCCESS);''')
replace('''    for(i=0;i<160 && moving(a);++i) { now+=16667; tick(a,now); }
    CHECK(!moving(a)); now+=16667; tick(a,now); return now;''','''    for(i=0;i<160 && (moving(a) || a->PendingDirty.Count);++i) { now+=16667; tick(a,now); }
    CHECK(!moving(a) && !a->PendingDirty.Count); now+=16667; tick(a,now); return now;''')
replace('''    scenario="rapid-reversal-and-frame-gating"; reset_state(a,now+20000,EFI_FALSE); start=now+=40000;''','''    scenario="rapid-reversal-and-frame-gating"; reset_state(a,now+20000,EFI_FALSE); start=now+=40000;
    enforce_intervals=1; last_commit_us=0;''')
replace('''    CHECK(a->Selection==2);
    scenario="up-to-gear-smoothly-focuses-main-index-four";''','''    CHECK(a->Selection==2); CHECK(interval_checks>0); enforce_intervals=0;
    scenario="up-to-gear-smoothly-focuses-main-index-four";''')
start=s.index('static void terminal_tests(')
end=s.index('static void callback_and_error_tests(',start)
s=s[:start]+'''static void flush_pending_at_budget(APP *a,INT32 seconds)
{
    DIRTY empty={0}; UINT64 prior=blts,deadline=a->NextFrameStart;
    CHECK(a->PendingDirty.Count>0 && oracle_pending_valid);
    set_clock(a,deadline-1); CHECK(present_checked(a,&empty,seconds,0)==EFI_SUCCESS && blts==prior);
    set_clock(a,deadline); CHECK(present_checked(a,&empty,seconds,0)==EFI_SUCCESS && blts==prior+1);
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
''' + s[end:]
replace('''    a->Snap.X=4*FP; a->Snap.Gain=FP/4;
    CHECK(present_checked(a,&dirty,11,0)==EFI_SUCCESS);
    scenario="Blt-error-stops-and-propagates";
    for(i=1;i<=dirty.Count;++i) {
        status=present_checked(a,&dirty,11,i); CHECK(status==EFIERR(31) && call_index==i);
    }
    fail_blt_at=0;''','''    /* Poison the gaps as well: the complete enclosing rectangle is redrawn. */
    { RECT hull=dirty.R[0]; INT32 y; for(i=1;i<dirty.Count;++i) hull=bounded_hull(hull,dirty.R[i]);
      CHECK(hull.W<(INT32)test_w || hull.H<(INT32)test_h);
      for(y=hull.Y;y<hull.Y+hull.H;++y) memset(a->Frame.Pixels+(UINTN)y*test_w+hull.X,0xd7,(size_t)hull.W*4); }
    a->Snap.X=4*FP; a->Snap.Gain=FP/4; set_clock(a,20020000);
    CHECK(present_checked(a,&dirty,11,0)==EFI_SUCCESS && call_index==1);
    scenario="Blt-error-stops-and-propagates"; set_clock(a,20040000);
    status=present_checked(a,&dirty,11,1); CHECK(status==EFIERR(31) && call_index==1 && a->PendingDirty.Count>0);
    fail_blt_at=0; set_clock(a,20060000);
    { DIRTY empty={0}; CHECK(present_checked(a,&empty,11,0)==EFI_SUCCESS && call_index==1 && !a->PendingDirty.Count); }''')
replace('''    setup_phase=1; status=setup_display(a); setup_phase=0;''','''    set_mode_calls=0;
    setup_phase=1; status=setup_display(a); setup_phase=0;''')
replace('''static void release_display(APP *a)
{
    UINT32 i;
    for(i=0;i<1024;++i) if(a->OwnedPools[i]) CHECK(app_free(a,a->OwnedPools[i])==EFI_SUCCESS);
    CHECK(a->OwnedBytes==0 && allocated_bytes==0);
    active_edid_present=discovered_edid_present=0;
}''','''static void release_display(APP *a)
{
    present_app=a; cleanup_phase=1; CHECK(cleanup(a,EFI_SUCCESS)==EFI_SUCCESS); cleanup_phase=0;
    CHECK(a->OwnedBytes==0 && allocated_bytes==0);
    active_edid_present=discovered_edid_present=0;
}''')
replace('''    CHECK(a.SelectedMode==expected_mode && a.Frame.Width==expected_w && a.Frame.Height==expected_h);
    release_display(&a);''','''    CHECK(a.SelectedMode==expected_mode && a.Frame.Width==expected_w && a.Frame.Height==expected_h);
    CHECK(set_mode_calls==(expected_mode?1U:0U));
    release_display(&a);
    CHECK(set_mode_calls==(expected_mode?2U:0U));''')
replace('''    display_preference_case("1280x800-last-preferred-mode",only_1280,2,0,0,0,0,1280,800);
}''','''    display_preference_case("1280x800-last-preferred-mode",only_1280,2,0,0,0,0,1280,800);
    display_preference_case("same-EDID-current-mode-entry-exit-zero-SetMode",all,6,1024,768,0,0,1024,768);
    { static const MODE_SIZE same[]={{2560,1600},{1280,800}};
      display_preference_case("same-preferred-current-mode-entry-exit-zero-SetMode",same,2,0,0,0,0,2560,1600); }
    { APP a; static const MODE_SIZE failed[]={{1600,900},{2560,1600}};
      scenario="failed-preferred-mode-does-not-reset-unchanged-current"; reject_set_mode=1;
      configure_display(&a,failed,2,1600,900);
      CHECK(set_mode_calls==1 && !a.ModeChanged && gop_mode.Mode==0);
      release_display(&a); CHECK(set_mode_calls==1); reject_set_mode=~0U; }
}''')
replace('''    CHECK(nonempty(a->CircleBand) && nonempty(a->LabelBand));''','''    CHECK(nonempty(a->CircleBand) && nonempty(a->LabelBand));
    CHECK(TBUI_ANIMATION_US==360000ULL && FRAME_INTERVAL_US>=16667ULL);
    CHECK(sizeof(a->Glyphs)/sizeof(a->Glyphs[0])==10U);
    { UINT32 i; for(i=0;i<10;++i) CHECK(a->Glyphs[i].Pixels && a->Glyphs[i].Width && a->Glyphs[i].Height);
      for(i=0;i<TBUI_LABEL_COUNT;++i) CHECK(a->Labels[i].Pixels && a->Labels[i].Width && a->Labels[i].Height);
      for(i=0;i<TBUI_DEBUG_COUNT;++i) CHECK(a->DebugText[i].Pixels && a->DebugText[i].Width && a->DebugText[i].Height); }''')
start=s.index('int main(int argc,char **argv)')
extra='''static void pending_and_input_load_tests(APP *a)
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
    loaded_input=0; enforce_intervals=0; oracle_pending_valid=0;
    /* Preserve the accumulated terminal state after saturated input as well. */
    expect_dirty(&a->PendingDirty); settle(a,virtual_now+16667);
    CHECK(minimum_interval>=16667ULL && interval_checks>30);
}
static void export_ppm(APP *a,const char *label,INT32 seconds)
{
    char path[2048]; FILE *f; UINT32 x,y;
    if(!snapshot_dir) return;
    if(snprintf(path,sizeof(path),"%s/countdown_%s_%ux%u.ppm",snapshot_dir,label,test_w,test_h)<0) fatal("snapshot path formatting");
    f=fopen(path,"wb"); if(!f) fatal("cannot create PPM snapshot");
    if(fprintf(f,"P6\\n%u %u\\n255\\n",test_w,test_h)<0) fatal("cannot write PPM header");
    for(y=0;y<test_h;++y) for(x=0;x<test_w;++x) {
        PIXEL p=video_pixels[(UINTN)y*test_w+x]; UINT8 rgb[3]={p.Red,p.Green,p.Blue};
        if(fwrite(rgb,1,3,f)!=3) fatal("cannot write PPM pixels");
    }
    if(fclose(f)) fatal("cannot close PPM snapshot");
    printf("SNAPSHOT %s seconds=%d width=%u height=%u source=actual-C-compositor-and-GOP-RAM-upload\\n",path,seconds,test_w,test_h);
    (void)a;
}
static void countdown_snapshot_tests(APP *a)
{
    static const INT32 seconds[]={15,10,9,1}; static const char *labels[]={"15","10","9","1"};
    UINT32 i; UINT64 now=80000000; DIRTY dirty={0};
    scenario="countdown-15-10-9-1-and-cancel-actual-compositor"; reset_state(a,now,EFI_FALSE);
    for(i=0;i<4;++i) {
        RECT r=a->CounterRect; UINTN n=(UINTN)test_w*test_h; UINT32 x,y,ink=0;
        a->Countdown=EFI_TRUE; dirty.Count=0; dirty_add(a,&dirty,r); set_clock(a,now+=20000);
        CHECK(present_checked(a,&dirty,seconds[i],0)==EFI_SUCCESS && call_index==1);
        for(y=(UINT32)r.Y;y<(UINT32)(r.Y+r.H);++y) for(x=(UINT32)r.X;x<(UINT32)(r.X+r.W);++x)
            if(memcmp(video_pixels+(UINTN)y*test_w+x,a->Background.Pixels+(UINTN)y*test_w+x,4)) ++ink;
        CHECK(ink>0 && n>ink); export_ppm(a,labels[i],seconds[i]);
    }
    key(a,0,'x',now+=20000); CHECK(!a->Countdown && !a->PendingDirty.Count);
    { RECT r=a->CounterRect; INT32 y;
      for(y=r.Y;y<r.Y+r.H;++y) compare_pixels(video_pixels+(UINTN)y*test_w+r.X,
          a->Background.Pixels+(UINTN)y*test_w+r.X,(UINTN)r.W,"cancel-removes-all-counter-ink"); }
    export_ppm(a,"cancelled",-1);
}
'''
s=s[:start]+extra+s[start:]
replace('''    if(argc!=2) fatal("usage: render_check.exe LOCAL_ASSETS_BIN");''','''    if(argc!=2 && argc!=3) fatal("usage: render_check.exe LOCAL_ASSETS_BIN [SNAPSHOT_DIR]");
    snapshot_dir=argc==3?argv[2]:0;''')
replace('''        callback_and_error_tests(a); input_error_tests(a); release(a);''','''        callback_and_error_tests(a); input_error_tests(a); pending_and_input_load_tests(a); countdown_snapshot_tests(a); release(a);''')
replace('''    free(a);
    printf("RESULT''','''    free(a);
    printf("R2 deferred=%llu empty_flushes=%llu interval_checks=%llu minimum_interval_us=%llu\\n",
        deferred_frames,empty_flushes,interval_checks,minimum_interval);
    printf("RESULT''')
P.write_text(s,encoding='utf-8')
print(f'Adapted {P.name}: {len(s.splitlines())} lines')
