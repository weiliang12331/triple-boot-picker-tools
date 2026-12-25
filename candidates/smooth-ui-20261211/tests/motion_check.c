/* Native, RAM-only motion regression checks. Never starts EFI, QEMU or disk I/O. */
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

static unsigned long long checks, failures;
static unsigned cases, failed_cases;
static const char *case_name;
static unsigned details;
static INT64 max_rollback;

static void check_result(int ok, const char *expression, int line)
{
    ++checks;
    if (ok) return;
    ++failures;
    if (details++ < 4U)
        fprintf(stderr, "FAIL %s line %d: %s\n", case_name, line, expression);
}
#define CHECK(x) check_result(!!(x), #x, __LINE__)
static unsigned long long before_case;
static void begin_case(const char *name)
{ case_name=name; details=0; before_case=failures; ++cases; }
static void end_case(void)
{
    if (failures!=before_case) ++failed_cases;
    printf("CASE %s %s failures=%llu\n", case_name,
        failures==before_case ? "PASS" : "FAIL", failures-before_case);
}
static INT64 abs64(INT64 x) { return x < 0 ? -x : x; }
static int within(INT64 x, INT64 a, INT64 b)
{ return a<=b ? x>=a && x<=b : x>=b && x<=a; }
static void init_app(APP *a)
{
    memset(a,0,sizeof(*a)); a->Scale=(UINT32)FP;
    a->Frame.Width=1280; a->Frame.Height=800;
    a->Row=logical_rect(a,183,275,914,226);
    a->CircleBand=logical_rect(a,183,276,914,150);
    a->LabelBand=logical_rect(a,183,426,914,74);
    a->MiniRect=logical_rect(a,1170,706,52,74);
    tbui_motion_init(&a->MainX,0); tbui_motion_init(&a->ToolsX,0);
    tbui_motion_init(&a->ToolWeight,0);
}
static void equal_steps(const char *name, INT64 from, INT64 to, UINT64 step)
{
    TBUI_MOTION m; INT64 previous, current; UINT64 elapsed;
    begin_case(name); tbui_motion_init(&m,from); tbui_motion_retarget(&m,to,1000000);
    previous=from;
    for(elapsed=0;elapsed<TBUI_ANIMATION_US;elapsed+=step) {
        current=tbui_motion_sample(&m,1000000+elapsed);
        CHECK(within(current,from,to));
        CHECK(to>=from ? current>=previous : current<=previous);
        if ((to>=from && current<previous) || (to<from && current>previous)) {
            INT64 rollback=abs64(current-previous);
            if(rollback>max_rollback) max_rollback=rollback;
        }
        previous=current;
    }
    CHECK(tbui_motion_sample(&m,1000000+TBUI_ANIMATION_US)==to);
    CHECK(!m.Active); end_case();
}
static void init_and_endpoints(void)
{
    TBUI_MOTION m;
    begin_case("init_idle_and_exact_endpoints");
    tbui_motion_init(&m,-12*FP);
    CHECK(!m.Active && m.From==-12*FP && m.To==m.Current);
    CHECK(tbui_motion_sample(&m,~0ULL)==-12*FP);
    tbui_motion_retarget(&m,240*FP,1000);
    CHECK(tbui_motion_sample(&m,1000)==-12*FP && m.Active);
    CHECK(tbui_motion_sample(&m,1000+TBUI_ANIMATION_US)==240*FP && !m.Active);
    CHECK(tbui_motion_sample(&m,1001+TBUI_ANIMATION_US)==240*FP);
    tbui_motion_retarget(&m,240*FP,2000+TBUI_ANIMATION_US);
    CHECK(!m.Active); end_case();

    begin_case("zero_duration_and_large_timestamp");
    tbui_motion_init(&m,0); tbui_motion_retarget(&m,-240*FP,500);
    m.DurationUs=0; CHECK(tbui_motion_sample(&m,499)==-240*FP && !m.Active);
    tbui_motion_init(&m,0); tbui_motion_retarget(&m,240*FP,~0ULL-1000);
    CHECK(tbui_motion_sample(&m,~0ULL)>0);
    CHECK(within(m.Current,0,4*FP) && m.Active);
    tbui_motion_retarget(&m,-240*FP,~0ULL);
    CHECK(m.From==m.Current); end_case();
}
static void clock_tests(void)
{
    TBUI_MOTION m; APP a;
    begin_case("backward_before_start_no_unsigned_wrap");
    tbui_motion_init(&m,-FP); tbui_motion_retarget(&m,FP,1000000);
    CHECK(tbui_motion_sample(&m,999999)==-FP && m.Active);
    CHECK(tbui_motion_sample(&m,0)==-FP && m.Active);
    CHECK(tbui_motion_sample(&m,1000000+TBUI_ANIMATION_US)==FP && !m.Active);
    end_case();
    begin_case("picker_clock_clamps_backward_time");
    init_app(&a); a.Clock.TicksPer10ms=10000;
    a.Clock.EpochTicks=~0ULL; a.Clock.LastUs=123456;
    CHECK(clock_us(&a)==123456);
    a.Clock.EpochTicks=read_tsc(); a.Clock.LastUs=1000000000000000ULL;
    CHECK(clock_us(&a)==1000000000000000ULL);
    CHECK(a.Clock.LastUs==1000000000000000ULL); end_case();
}
static void retarget_tests(void)
{
    static const UINT64 offsets[]={0,1,9000,40000,120000,180000,239999,240000,300000};
    unsigned i; TBUI_MOTION m,reference; INT64 sampled;
    begin_case("retarget_samples_identically_at_all_phases");
    for(i=0;i<sizeof(offsets)/sizeof(offsets[0]);++i) {
        tbui_motion_init(&m,-240*FP); tbui_motion_retarget(&m,480*FP,1000000);
        reference=m; sampled=tbui_motion_sample(&reference,1000000+offsets[i]);
        tbui_motion_retarget(&m,-480*FP,1000000+offsets[i]);
        CHECK(m.From==sampled && m.Current==sampled);
        CHECK(tbui_motion_sample(&m,1000000+offsets[i])==sampled);
        CHECK(m.To==-480*FP && m.StartedUs==1000000+offsets[i]);
    }
    end_case();
}
static void rapid_tests(void)
{
    APP a; TBUI_MOTION reference; UINT64 now=1000000; INT64 sampled,target,previous;
    unsigned i,j; const INT32 directions[]={1,1,-1,1,-1,-1,-1,1};
    begin_case("rapid_reversal_position_continuity"); init_app(&a);
    for(i=0;i<600;++i) {
        INT32 direction=directions[i%8]; now+=9000+(i%4)*3000;
        reference=a.MainX; sampled=tbui_motion_sample(&reference,now);
        target=a.MainX.To+(INT64)direction*CAROUSEL_SPACING*FP;
        rotate_selection(&a,direction,now);
        CHECK(a.MainX.Current==sampled && a.MainX.From==sampled);
        CHECK(a.MainX.To==target && periodic(&a,target)==(INT64)a.Selection*CAROUSEL_SPACING*FP);
        CHECK(tbui_motion_sample(&a.MainX,now)==sampled);
        previous=sampled;
        for(j=1;j<=5;++j) {
            INT64 current=tbui_motion_sample(&a.MainX,now+j*1000);
            CHECK(within(current,sampled,target));
            CHECK(target>=sampled ? current>=previous : current<=previous); previous=current;
        }
    }
    CHECK(tbui_motion_sample(&a.MainX,now+TBUI_ANIMATION_US)==a.MainX.To && !a.MainX.Active);
    end_case();

    begin_case("queued_reverse_keeps_selected_target_without_jump");
    init_app(&a); rotate_selection(&a,1,1000000); rotate_selection(&a,1,1040000);
    reference=a.MainX; sampled=tbui_motion_sample(&reference,1080000);
    rotate_selection(&a,-1,1080000);
    CHECK(a.MainX.Current==sampled && a.MainX.To==240*FP && a.Selection==1);
    CHECK(a.MainX.To<sampled); /* The selected reverse target may already be behind the sampled position. */
    printf("OBS queued_reverse current_q16=%lld target_q16=%lld\n",sampled,a.MainX.To);
    end_case();

    begin_case("same_timestamp_repeat_has_no_position_jump");
    init_app(&a);
    for(i=0;i<3000;++i) { rotate_selection(&a,1,now); CHECK(a.MainX.Current==0); }
    CHECK(a.MainX.To==3000LL*CAROUSEL_SPACING*FP && a.Selection==0);
    CHECK(tbui_motion_sample(&a.MainX,now+TBUI_ANIMATION_US)==a.MainX.To); end_case();
}
static void wrap_tests(BOOLEAN tools,INT32 direction,const char *name)
{
    APP a; UINT64 now=1000000; unsigned i,j,count; INT64 before,to,period;
    begin_case(name); init_app(&a); a.Tools=tools; count=tools?3U:5U;
    period=(INT64)count*CAROUSEL_SPACING*FP;
    CHECK(page_tile_count(&a)==count);
    for(i=0;i<1000*count;++i) {
        TBUI_MOTION *motion=active_motion(&a);
        before=motion->Current; rotate_selection(&a,direction,now); to=motion->To;
        CHECK(motion->From==before && motion->Current==before);
        CHECK(a.Selection==(direction>0?(i+1)%count:(count-1-i%count)));
        for(j=0;j<=4;++j) {
            INT64 value=tbui_motion_sample(motion,now+TBUI_ANIMATION_US*j/4);
            CHECK(within(value,before,to));
        }
        CHECK(motion->Current==to && !motion->Active);
        CHECK(periodic(&a,to)==(INT64)a.Selection*CAROUSEL_SPACING*FP);
        CHECK(abs64(to-before)==CAROUSEL_SPACING*FP);
        now+=TBUI_ANIMATION_US+1;
    }
    CHECK(active_motion(&a)->Current==(INT64)direction*1000*period);
    CHECK(a.Selection==0 && periodic(&a,active_motion(&a)->Current)==0);
    CHECK(tools?a.MainX.Current==0:a.ToolsX.Current==0); end_case();
}
static void rapid_wrap_test(BOOLEAN tools,const char *name)
{
    APP a; TBUI_MOTION reference,*motion; UINT64 now=0; unsigned i,count; INT64 sampled,period;
    begin_case(name); init_app(&a); a.Tools=tools; count=tools?3U:5U;
    period=(INT64)count*CAROUSEL_SPACING*FP; motion=active_motion(&a);
    for(i=0;i<1000*count;++i) {
        now+=1000; reference=*motion; sampled=tbui_motion_sample(&reference,now);
        rotate_selection(&a,1,now);
        CHECK(motion->Current==sampled && motion->From==sampled);
        CHECK(within(motion->Current,0,motion->To));
        CHECK(periodic(&a,motion->To)==(INT64)a.Selection*CAROUSEL_SPACING*FP);
    }
    CHECK(tbui_motion_sample(motion,now+TBUI_ANIMATION_US)==1000*period);
    CHECK(periodic(&a,motion->Current)==0 && !motion->Active); end_case();
}
static void periodic_geometry(void)
{
    APP a; unsigned scale,i,page,count; INT64 offset;
    begin_case("main_and_tools_periodic_visibility_and_dirty_envelope");
    for(page=0;page<2;++page) for(scale=1;scale<=4;++scale) {
        init_app(&a); a.Tools=(BOOLEAN)page; count=page?3U:5U;
        a.Scale=(UINT32)(FP*scale/2); a.Row=logical_rect(&a,183,275,914,226);
        CHECK(page_tile_count(&a)==count && page_tile_count(&a)==(page?3U:5U));
        for(offset=0;offset<page_tile_count(&a)*CAROUSEL_SPACING*FP;offset+=FP/2) {
            unsigned visible=0;
            for(i=0;i<count;++i) { INT32 copy;
                for(copy=-1;copy<=2;++copy) {
                    INT64 dx=((INT64)i*CAROUSEL_SPACING+(INT64)copy*page_tile_count(&a)*CAROUSEL_SPACING)*FP-offset;
                    UINT32 opacity=edge_opacity(dx);
                    CHECK(tint_level(dx)<TINT_LEVELS && opacity<=255);
                    if(opacity) {
                        INT32 left=carousel_center(&a,dx)-scaled(&a,96);
                        ++visible; CHECK(left>=a.Row.X);
                        CHECK(left+scaled(&a,192)<=a.Row.X+a.Row.W);
                    }
                }
            }
            CHECK(visible>=2 && visible<=4);
            CHECK(periodic(&a,offset+1000LL*page_tile_count(&a)*CAROUSEL_SPACING*FP)==offset);
            CHECK(periodic(&a,offset-1000LL*page_tile_count(&a)*CAROUSEL_SPACING*FP)==offset);
        }
    }
    CHECK(CAROUSEL_PERIOD==5*CAROUSEL_SPACING);
    CHECK(edge_opacity(240*FP)==255 && edge_opacity(360*FP)==0);
    CHECK(edge_opacity(-240*FP)==255 && edge_opacity(-360*FP)==0); end_case();
}
static void render_equivalence(void)
{
    APP a; PIXEL *tiles[2][5],*reference; TILE_ROW *rows[2][5]; unsigned i,l,y,x,page,phase,count;
    const UINTN pixels=1280ULL*800;
    begin_case("actual_draw_main5_tools3_periodic_equivalence_and_no_blank_row"); init_app(&a);
    a.Background=(SURFACE){calloc((size_t)pixels,sizeof(PIXEL)),1280,800};
    a.Frame.Pixels=calloc((size_t)pixels,sizeof(PIXEL)); reference=malloc((size_t)pixels*sizeof(PIXEL));
    if(!a.Background.Pixels || !a.Frame.Pixels || !reference) { CHECK(0); exit(2); }
    for(page=0;page<2;++page) for(i=0;i<(page?3U:5U);++i) {
        tiles[page][i]=calloc(192U*224U,sizeof(PIXEL)); rows[page][i]=malloc(224U*sizeof(TILE_ROW));
        if(!tiles[page][i] || !rows[page][i]) { CHECK(0); exit(2); }
        for(y=0;y<224;++y) rows[page][i][y]=(TILE_ROW){192,0};
        rows[page][i][84]=(TILE_ROW){90,103}; rows[page][i][200]=(TILE_ROW){80,113};
        for(y=0;y<224;++y) for(x=(unsigned)rows[page][i][y].Left;x<(unsigned)rows[page][i][y].Right;++x)
            tiles[page][i][y*192+x]=(PIXEL){(UINT8)(40+page*20+i*30),100,120,255};
        a.CarouselTile[page][i]=(SURFACE){tiles[page][i],192,224};
        a.TileRows[page][i]=rows[page][i];
        for(l=0;l<TINT_LEVELS;++l) a.Tint[page][i][l]=(SURFACE){tiles[page][i],192,224};
    }
    for(page=0;page<2;++page) { a.Tools=(BOOLEAN)page; count=page?3U:5U;
        for(phase=0;phase<=48;++phase) {
            unsigned visible_pixels=0; INT64 value=(INT64)phase*page_tile_count(&a)*5*FP/16;
            active_motion(&a)->Current=value; draw_region(&a,a.Row);
            memcpy(reference,a.Frame.Pixels,(size_t)pixels*sizeof(PIXEL));
            for(x=0;x<1280;++x) if(a.Frame.Pixels[360U*1280+x].Reserved) ++visible_pixels;
            CHECK(visible_pixels>=26);
            active_motion(&a)->Current=value+1000LL*page_tile_count(&a)*CAROUSEL_SPACING*FP; draw_region(&a,a.Row);
            CHECK(!memcmp(reference,a.Frame.Pixels,(size_t)pixels*sizeof(PIXEL)));
            active_motion(&a)->Current=value-1000LL*page_tile_count(&a)*CAROUSEL_SPACING*FP; draw_region(&a,a.Row);
            CHECK(!memcmp(reference,a.Frame.Pixels,(size_t)pixels*sizeof(PIXEL)));
            CHECK(count==page_tile_count(&a));
        }
    }
    for(page=0;page<2;++page) for(i=0;i<(page?3U:5U);++i) { free(tiles[page][i]); free(rows[page][i]); }
    free(reference); free(a.Frame.Pixels); free(a.Background.Pixels); end_case();
}
static void tool_weight_compatibility(void)
{
    APP a; begin_case("tool_weight_compatibility_state_remains_idle"); init_app(&a);
    focus_gear(&a,EFI_TRUE,1000000);
    CHECK(a.ToolWeight.Current==0 && !a.ToolWeight.Active);
    CHECK(a.Selection==4 && a.MainX.Active);
    sample_motion(&a,4000000);
    CHECK(!moving(&a) && !a.ToolWeight.Active);
    end_case();
}
static void main_firpe_and_gear_tests(void)
{
    APP a; UINT64 now=1000000; TBUI_MOTION reference; INT64 sampled;
    begin_case("main_firpe_gear_focus_unwrapped_5_period"); init_app(&a);
    CHECK(page_tile_count(&a)==5 && CAROUSEL_PERIOD==5*CAROUSEL_SPACING);
    rotate_selection(&a,1,now); rotate_selection(&a,1,now+TBUI_ANIMATION_US+1);
    rotate_selection(&a,1,now+2*(TBUI_ANIMATION_US+1));
    CHECK(a.Selection==3 && a.MainX.To==3LL*CAROUSEL_SPACING*FP);
    rotate_selection(&a,1,now+3*(TBUI_ANIMATION_US+1));
    CHECK(a.Selection==4 && a.MainX.To==4LL*CAROUSEL_SPACING*FP);
    reference=a.MainX; sampled=tbui_motion_sample(&reference,now+3*(TBUI_ANIMATION_US+1)+90000);
    focus_gear(&a,EFI_TRUE,now+3*(TBUI_ANIMATION_US+1)+90000);
    CHECK(a.Selection==4 && a.MainX.To==4LL*CAROUSEL_SPACING*FP);
    CHECK(a.MainX.From==sampled && a.MainX.Current==sampled && a.MainX.Active);
    CHECK(a.ToolWeight.Current==0 && !a.ToolWeight.Active);
    CHECK(tbui_motion_sample(&a.MainX,now+3*(TBUI_ANIMATION_US+1)+90000+TBUI_ANIMATION_US)==4LL*CAROUSEL_SPACING*FP);
    CHECK(!a.MainX.Active && a.Selection==4);
    rotate_selection(&a,1,now+4*(TBUI_ANIMATION_US+1));
    CHECK(a.Selection==0 && a.MainX.To==5LL*CAROUSEL_SPACING*FP);
    rotate_selection(&a,-1,now+5*(TBUI_ANIMATION_US+1));
    CHECK(a.Selection==4 && a.MainX.To==4LL*CAROUSEL_SPACING*FP);
    a.DefaultSelection=1;
    focus_gear(&a,EFI_FALSE,now+6*(TBUI_ANIMATION_US+1));
    CHECK(a.Selection==1 && a.MainX.To==6LL*CAROUSEL_SPACING*FP && a.MainX.Active);
    tbui_motion_sample(&a.MainX,now+6*(TBUI_ANIMATION_US+1)+TBUI_ANIMATION_US);
    change_page(&a,EFI_TRUE,now+7*(TBUI_ANIMATION_US+1)); CHECK(page_tile_count(&a)==3);
    CHECK(periodic(&a,a.MainX.To)==0 && periodic(&a,a.ToolsX.To)==0);
    { INT64 main_target=a.MainX.To; rotate_selection(&a,1,now+7*(TBUI_ANIMATION_US+1));
      CHECK(a.MainX.To==main_target && a.ToolsX.To==CAROUSEL_SPACING*FP && a.Selection==1); }
    CHECK(active_motion(&a)==&a.ToolsX); end_case();
}
static EFI_STATUS EFIAPI native_allocate(UINT32 type,UINTN size,void **out)
{ (void)type; *out=malloc((size_t)size); return *out?EFI_SUCCESS:EFI_OUT_OF_RESOURCES; }
static EFI_STATUS EFIAPI native_free(void *p) { free(p); return EFI_SUCCESS; }
static void status_tests(void)
{
    unsigned i,run,scale; UINTN sum; APP a; EFI_BOOT_SERVICES boot={0};
    begin_case("chinese_rle_counts_and_declared_sizes");
    CHECK(TBUI_STATUS_COUNT==sizeof(tbui_status_masks)/sizeof(tbui_status_masks[0]));
    for(i=0;i<TBUI_STATUS_COUNT;++i) {
        const TBUI_STATUS_MASK *m=&tbui_status_masks[i]; sum=0;
        CHECK(m->Width>0 && !(m->Width&1U) && m->Height==40 && !(m->RunBytes&1U));
        for(run=0;run<m->RunBytes;run+=2) { CHECK(m->Runs[run]>0); sum+=m->Runs[run]; }
        CHECK(sum==(UINTN)m->Width*m->Height);
    }
    end_case();
    begin_case("actual_chinese_cache_decode_and_resample");
    boot.AllocatePool=native_allocate; boot.FreePool=native_free;
    for(scale=1;scale<=2;++scale) {
        init_app(&a); a.Boot=&boot; a.Scale=(UINT32)(scale*FP);
        CHECK(build_status_cache(&a)==EFI_SUCCESS);
        for(i=0;i<TBUI_STATUS_COUNT;++i) {
            CHECK(a.Status[i].Width==tbui_status_masks[i].Width*scale/2);
            CHECK(a.Status[i].Height==20*scale && a.Status[i].Pixels);
            CHECK(app_free(&a,a.Status[i].Pixels)==EFI_SUCCESS);
        }
        CHECK(!a.OwnedBytes);
    }
    end_case();
}
static void cubic_expected_test(void)
{
    TBUI_MOTION m; begin_case("240ms_cubic_easeout_quarter_half_threequarter");
    CHECK(TBUI_ANIMATION_US==240000ULL && SIDE_OPACITY==128U);
    tbui_motion_init(&m,0); tbui_motion_retarget(&m,64*FP,1000);
    CHECK(tbui_motion_sample(&m,61000)==37*FP);
    CHECK(tbui_motion_sample(&m,121000)==56*FP);
    CHECK(tbui_motion_sample(&m,181000)==63*FP);
    CHECK(tbui_motion_sample(&m,241000)==64*FP && !m.Active); end_case();
}
int main(void)
{
    cubic_expected_test(); init_and_endpoints();
    equal_steps("equal_step_8333us_forward",0,240*FP,8333);
    equal_steps("equal_step_8333us_reverse",240*FP,-240*FP,8333);
    equal_steps("equal_step_1000us_forward",0,240*FP,1000);
    equal_steps("equal_step_1us_forward",0,240*FP,1);
    equal_steps("equal_step_1us_reverse",240*FP,0,1);
    equal_steps("equal_step_1us_tool_weight",0,FP,1);
    clock_tests(); retarget_tests(); rapid_tests();
    main_firpe_and_gear_tests();
    wrap_tests(EFI_FALSE,1,"main_1000_settled_forward_5_item_wraps");
    wrap_tests(EFI_FALSE,-1,"main_1000_settled_reverse_5_item_wraps");
    wrap_tests(EFI_TRUE,1,"tools_1000_settled_forward_3_item_wraps");
    wrap_tests(EFI_TRUE,-1,"tools_1000_settled_reverse_3_item_wraps");
    rapid_wrap_test(EFI_FALSE,"main_rapid_5_item_wraps");
    rapid_wrap_test(EFI_TRUE,"tools_rapid_3_item_wraps");
    periodic_geometry(); render_equivalence(); tool_weight_compatibility(); status_tests();
    printf("OBS max_monotonic_rollback_q16=%lld\n",max_rollback);
    printf("RESULT cases=%u passed=%u failed=%u checks=%llu failed_checks=%llu\n",
        cases,cases-failed_cases,failed_cases,checks,failures);
    return failed_cases?1:0;
}
