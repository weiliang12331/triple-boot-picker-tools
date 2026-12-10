/* Metadata and key-isolation tests: no firmware entry point or hardware I/O. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#undef assert
#define assert(e) do { if(!(e)) { fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#e); exit(2); } } while(0)
#define memcpy tbui_memcpy
#define memset tbui_memset
#define memmove tbui_memmove
#include "../src/picker.c"
#undef memcpy
#undef memset
#undef memmove
static EFI_BOOT_SERVICES boot;
static PCI_IO pci;
static APP app;
static EFI_GRAPHICS_OUTPUT_PROTOCOL selected_gop,underlying_gop;
static EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE selected_mode,underlying_mode;
static EFI_GRAPHICS_OUTPUT_MODE_INFORMATION selected_info,underlying_info;
static UINT32 freed;
static UINT8 path[12]={1,1,8,0,0,0,0,0,0x7f,0xff,4,0};
static UINT32 mode,reads,locations,locates,writes,cases,identity=0x7d678086U,classrev=0x03000001U;
static EFI_STATUS EFIAPI config_read(PCI_IO *this,UINT32 width,UINT32 offset,UINTN count,void *buffer)
{
    assert(this==&pci && width==2 && count==1 && (offset==0 || offset==8)); ++reads;
    if(mode==5) return EFI_DEVICE_ERROR;
    *(UINT32 *)buffer=offset==0?identity:classrev; return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI location(PCI_IO *this,UINTN *s,UINTN *b,UINTN *d,UINTN *f)
{ assert(this==&pci);++locations;*s=0;*b=0;*d=2;*f=0;return EFI_SUCCESS; }
static EFI_STATUS EFIAPI handle(EFI_HANDLE h,EFI_GUID *g,void **out)
{
    *out=0;
    if(mode>=9) {
        if(bytes_equal(g,&gop_guid,sizeof(*g)) && (h==(void *)4 || h==(void *)5)) {if(mode==13 && h==(void *)5)return EFI_DEVICE_ERROR;*out=&underlying_gop;return EFI_SUCCESS;}
        if(bytes_equal(g,&pci_io_guid,sizeof(*g)) && h==(void *)4) {*out=&pci;return EFI_SUCCESS;}
        return EFI_UNSUPPORTED;
    }
    if(bytes_equal(g,&pci_io_guid,sizeof(*g))) {
        if((mode!=1 && mode!=2 && mode!=3 && mode!=8 && h==(void *)1) || (h==(void *)2 && (mode==1 || mode==3 || mode==8))) {*out=&pci;return EFI_SUCCESS;}
    } else if(bytes_equal(g,&tbui_device_path_guid,sizeof(*g)) && h==(void *)1 && mode!=2) {*out=path;return EFI_SUCCESS;}
    return EFI_UNSUPPORTED;
}
static EFI_STATUS EFIAPI locate(EFI_GUID *g,void **remaining,EFI_HANDLE *out)
{
    assert(bytes_equal(g,&pci_io_guid,sizeof(*g)) && *remaining==path);++locates;
    *remaining=mode==8?path:(mode==3?path+5:path+8);*out=(void *)2;return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI forbid_open(EFI_FILE_PROTOCOL *f,EFI_FILE_PROTOCOL **out,CHAR16 *p,UINT64 m,UINT64 a)
{ (void)f;(void)out;(void)p;(void)m;(void)a;++writes;assert(0 && "Unexpected file access");return EFI_DEVICE_ERROR; }
static EFI_STATUS EFIAPI alias_handles(UINT32 type,EFI_GUID *g,void *key,UINTN *count,EFI_HANDLE **out)
{ assert(type==BY_PROTOCOL && bytes_equal(g,&gop_guid,sizeof(*g)) && !key);*count=(mode==10 || mode==13)?3:2;*out=malloc((size_t)*count*sizeof(**out));assert(*out);(*out)[0]=(void *)1;(*out)[1]=(void *)4;if(*count==3)(*out)[2]=(void *)5;return EFI_SUCCESS; }
static EFI_STATUS EFIAPI free_handles(void *p) {++freed;free(p);return EFI_SUCCESS;}
static void seed(UINT32 selected_mode)
{
    memset(&boot,0,sizeof(boot));memset(&pci,0,sizeof(pci));memset(&app,0,sizeof(app));
    mode=selected_mode; reads=locations=locates=writes=0;identity=0x7d678086U;classrev=0x03000001U;
    path[2]=8;path[3]=0;path[8]=0x7f;path[9]=0xff;
    boot.HandleProtocol=handle;boot.LocateDevicePath=(void *)locate;
    pci.PciRead=config_read;pci.GetLocation=location;
    /* Poison every hardware/write slot: these tests must never invoke them. */
    pci.MemRead=pci.MemWrite=pci.IoRead=pci.IoWrite=pci.PciWrite=(void *)1;
    app.Boot=&boot;app.GopHandle=(void *)1;app.Countdown=EFI_TRUE;
}
static void probe_tests(void)
{
    seed(0);probe_gop_identity(&app);assert(app.ProbePciKnown && app.ProbeAssociation==1 && app.ProbePciId==identity && app.ProbeLocationKnown && app.ProbeDevice==2);assert(reads==2 && locations==1 && !locates);++cases;
    probe_gop_identity(&app);assert(reads==2 && locations==1);++cases;
    seed(1);probe_gop_identity(&app);assert(app.ProbePciKnown && app.ProbeAssociation==2 && reads==2 && locates==1);++cases;
    seed(2);probe_gop_identity(&app);assert(!app.ProbePciKnown && !reads && !locates);++cases;
    seed(3);probe_gop_identity(&app);assert(!app.ProbePciKnown && !reads && locates==1);++cases;
    seed(8);probe_gop_identity(&app);assert(!app.ProbePciKnown && !reads);++cases;
    seed(1);path[2]=3;probe_gop_identity(&app);assert(!app.ProbePciKnown && !reads && !locates && app.ProbeStatus==EFI_COMPROMISED_DATA);++cases;
    seed(0);classrev=0x06040001;probe_gop_identity(&app);assert(!app.ProbePciKnown && reads==2 && !locations);++cases;
    seed(0);identity=0xffffffff;probe_gop_identity(&app);assert(!app.ProbePciKnown && reads==1 && !locations);++cases;
    seed(0);identity=0;probe_gop_identity(&app);assert(!app.ProbePciKnown && reads==1);++cases;
    seed(5);probe_gop_identity(&app);assert(!app.ProbePciKnown && reads==1 && app.ProbeStatus==EFI_DEVICE_ERROR);++cases;
    seed(0);pci.GetLocation=0;probe_gop_identity(&app);assert(app.ProbePciKnown && !app.ProbeLocationKnown && !locations);++cases;
    seed(1);boot.LocateDevicePath=0;probe_gop_identity(&app);assert(!app.ProbePciKnown && !reads && !locates);++cases;
}
static void alias_tests(void)
{
    UINT32 scenario;
    for(scenario=9;scenario<=14;++scenario) {
        seed(scenario);freed=0;
        memset(&selected_gop,0,sizeof(selected_gop));memset(&underlying_gop,0,sizeof(underlying_gop));
        memset(&selected_mode,0,sizeof(selected_mode));memset(&selected_info,0,sizeof(selected_info));
        selected_info.HorizontalResolution=1280;selected_info.VerticalResolution=800;selected_info.PixelsPerScanLine=1280;selected_info.PixelFormat=1;
        if(scenario==12) selected_info.PixelFormat=3;
        selected_mode.Info=&selected_info;selected_mode.SizeOfInfo=sizeof(selected_info);selected_mode.FrameBufferBase=0x80000000;selected_mode.FrameBufferSize=1280*800*4;
        selected_gop.Mode=&selected_mode;selected_gop.QueryMode=(void *)1;selected_gop.SetMode=(void *)1;selected_gop.Blt=(void *)1;
        underlying_info=selected_info;underlying_mode=selected_mode;underlying_mode.Info=&underlying_info;
        underlying_gop=selected_gop;underlying_gop.Mode=&underlying_mode;
        if(scenario==11)underlying_mode.FrameBufferBase+=4096;
        app.Gop=&selected_gop;boot.LocateHandleBuffer=alias_handles;boot.FreePool=free_handles;
        if(scenario==14)classrev=0x06040001;
        probe_gop_identity(&app);
        if(scenario==9)assert(app.ProbePciKnown && app.ProbeAssociation==3 && reads==2);
        else if(scenario==14)assert(!app.ProbePciKnown && reads==2 && app.ProbeAssociation==0);
        else assert(!app.ProbePciKnown && !reads);
        assert(freed==1);++cases;
    }
}
static EFI_STATUS key(UINT16 scan,CHAR16 unicode,UINT32 modifiers,const char **choice)
{ EFI_KEY_DATA data={0};data.Key.ScanCode=scan;data.Key.UnicodeChar=unicode;data.KeyState.KeyShiftState=modifiers;return handle_key(&app,&data,1000000,choice); }
static void input_tests(void)
{
    UINT32 i; const char *choice=0; EFI_FILE_PROTOCOL root={0};root.Open=forbid_open;
    seed(0);app.Root=&root;app.Selection=2;app.DefaultSelection=1;
    assert(key(12,0,0,&choice)==EFI_NOT_READY && app.ScreenDebug && app.DebugRedraw && !app.Countdown && !choice);++cases;
    for(i=0;i<6;++i) {UINT16 scans[]={3,4,2,1,0,0};CHAR16 chars[]={0,0,0,0,13,13};UINT32 mods=i==5?EFI_SHIFT_STATE_VALID|EFI_LEFT_CONTROL_PRESSED:0;
        assert(key(scans[i],chars[i],mods,&choice)==EFI_NOT_READY && !choice && app.Selection==2 && app.DefaultSelection==1 && !writes && app.ScreenDebug);}
    ++cases;
    assert(key(23,0,0,&choice)==EFI_NOT_READY && !app.ScreenDebug && app.Selection==2 && !app.Countdown);++cases;
    assert(key(23,0,0,&choice)==EFI_ABORTED && !choice);++cases;
    seed(0);app.Tools=EFI_TRUE;app.Selection=2;app.DefaultSelection=1;
    assert(key(12,0,0,&choice)==EFI_NOT_READY && app.ScreenDebug && app.Tools);
    assert(key(12,0,0,&choice)==EFI_NOT_READY && !app.ScreenDebug && app.Tools && app.Selection==2);++cases;
    assert(key(12,0,0,&choice)==EFI_NOT_READY && app.ScreenDebug);
    assert(key(0,27,0,&choice)==EFI_NOT_READY && !app.ScreenDebug && app.Tools && app.Selection==2);
    assert(key(23,0,0,&choice)==EFI_NOT_READY && !app.Tools && app.Selection==1);++cases;
    assert(key(23,0,0,&choice)==EFI_ABORTED);++cases;
}
static void render_tests(void)
{
    static const UINT32 sizes[][2]={{640,400},{1024,768},{1280,800},{2560,1600}};
    UINT32 i,c,row;
    for(c='0';c<='9';++c) { UINT32 ink=0;for(row=0;row<7;++row){UINT8 bits=tbui_glyph_row((char)c,row);assert(bits<32);ink+=bits;}assert(ink && !tbui_glyph_row((char)c,7)); }++cases;
    for(i=0;i<4;++i) {
        UINT32 w=sizes[i][0],h=sizes[i][1];UINTN n=(UINTN)w*h,off;UINT32 *pixels=malloc((size_t)(n+32)*4);assert(pixels);
        seed(0);app.Frame=(SURFACE){(PIXEL *)(pixels+16),w,h};app.Scale=(UINT32)minimum((INT32)((UINT64)w*FP/1280),(INT32)((UINT64)h*FP/800));app.OriginX=((INT32)w-scaled(&app,1280))/2;app.OriginY=((INT32)h-scaled(&app,800))/2;
        for(off=0;off<n+32;++off)pixels[off]=0xa55aa55a;
        draw_screen_debug(&app,(RECT){-10,-10,(INT32)w+20,(INT32)h+20});
        for(off=0;off<16;++off)assert(pixels[off]==0xa55aa55a && pixels[n+16+off]==0xa55aa55a);
        assert(pixels[16]!=0xa55aa55a && pixels[n+15]!=0xa55aa55a);++cases;
        for(off=0;off<n+32;++off)pixels[off]=0xa55aa55a;
        debug_text(&app,(RECT){2,2,3,3},0,0,"8086:7D67");
        for(off=0;off<n;++off) {UINT32 x=(UINT32)(off%w),y=(UINT32)(off/w);if(x<2 || x>=5 || y<2 || y>=5)assert(pixels[off+16]==0xa55aa55a);}
        free(pixels);++cases;
    }
}
int main(void){probe_tests();alias_tests();input_tests();render_tests();printf("PASS %u metadata, input isolation and guarded rendering cases\n",cases);return 0;}
