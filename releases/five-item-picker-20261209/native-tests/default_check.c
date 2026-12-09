#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#undef assert
#define assert(expression) do { if(!(expression)) { fprintf(stderr,"FAIL %s:%d: %s\\n",__FILE__,__LINE__,#expression); abort(); } } while(0)
#define memcpy tbui_memcpy
#define memset tbui_memset
#define memmove tbui_memmove
#include "../src/picker.c"
#undef memcpy
#undef memset
#undef memmove

static UINT8 disk[TBUI_ENV_SIZE];
static UINTN cursor;
static UINT64 file_length;
static UINT32 writes,opens,fail_mode;
static EFI_FILE_PROTOCOL file,root;
static EFI_BOOT_SERVICES boot;
static EFI_SYSTEM_TABLE system_table;
static EFI_SIMPLE_TEXT_INPUT_PROTOCOL legacy;
static EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL extended;
static UINT32 cases;
static EFI_STATUS EFIAPI alloc_pool(UINT32 type,UINTN size,void **out)
{ (void)type; *out=malloc((size_t)size); return *out?EFI_SUCCESS:EFI_OUT_OF_RESOURCES; }
static EFI_STATUS EFIAPI free_pool(void *ptr) { free(ptr); return EFI_SUCCESS; }
static EFI_STATUS EFIAPI file_close(EFI_FILE_PROTOCOL *f)
{ (void)f; return fail_mode==6?EFI_DEVICE_ERROR:EFI_SUCCESS; }
static EFI_STATUS EFIAPI file_position(EFI_FILE_PROTOCOL *f,UINT64 offset)
{ (void)f; cursor=offset; return EFI_SUCCESS; }
static EFI_STATUS EFIAPI file_info(EFI_FILE_PROTOCOL *f,EFI_GUID *guid,UINTN *size,void *buffer)
{
    EFI_FILE_INFO *info=buffer;
    (void)f; (void)guid;
    if(*size<82) { *size=82; return EFI_BUFFER_TOO_SMALL; }
    memset(buffer,0,82); info->Size=82; info->FileSize=file_length; *size=82; return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI file_read(EFI_FILE_PROTOCOL *f,UINTN *size,void *buffer)
{
    UINTN n=*size,i;
    (void)f;
    if(cursor>=file_length) n=0;
    else if(n>file_length-cursor) n=file_length-cursor;
    for(i=0;i<n;++i) ((UINT8 *)buffer)[i]=disk[cursor+i];
    if(fail_mode==4 && opens>=2 && n) ((UINT8 *)buffer)[0]^=1;
    cursor+=n; *size=n; return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI file_write(EFI_FILE_PROTOCOL *f,UINTN *size,void *buffer)
{
    UINTN n=*size;
    (void)f; ++writes;
    if(fail_mode==2) --n;
    assert(cursor+n<=sizeof(disk)); memcpy(disk+cursor,buffer,(size_t)n); cursor+=n; *size=n;
    return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI file_flush(EFI_FILE_PROTOCOL *f)
{ (void)f; return fail_mode==3?EFI_DEVICE_ERROR:EFI_SUCCESS; }
static EFI_STATUS EFIAPI file_open(EFI_FILE_PROTOCOL *f,EFI_FILE_PROTOCOL **out,CHAR16 *path,UINT64 mode,UINT64 attrs)
{
    (void)f; (void)attrs; ++opens;
    assert(bytes_equal(path,choice_path,sizeof(choice_path)));
    assert(mode==EFI_FILE_MODE_READ || mode==(EFI_FILE_MODE_READ|EFI_FILE_MODE_WRITE));
    if(fail_mode==1 && (mode&EFI_FILE_MODE_WRITE)) return EFIERR(8);
    cursor=0; *out=&file; return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI legacy_read(EFI_SIMPLE_TEXT_INPUT_PROTOCOL *in,EFI_INPUT_KEY *key)
{ (void)in; key->ScanCode=0; key->UnicodeChar=13; return EFI_SUCCESS; }
static EFI_STATUS EFIAPI ex_read(EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *in,EFI_KEY_DATA *key)
{ (void)in; key->Key.ScanCode=0; key->Key.UnicodeChar=13; key->KeyState.KeyShiftState=EFI_SHIFT_STATE_VALID|EFI_LEFT_CONTROL_PRESSED; return EFI_SUCCESS; }
static EFI_STATUS EFIAPI handle_protocol(EFI_HANDLE handle,EFI_GUID *guid,void **out)
{
    assert(handle==system_table.ConsoleInHandle);
    assert(bytes_equal(guid,&simple_text_input_ex_guid,sizeof(*guid)));
    if(fail_mode==5) return EFI_UNSUPPORTED;
    *out=&extended; return EFI_SUCCESS;
}
static void seed(const char *records)
{
    const char *header="# GRUB Environment Block\n";
    memset(disk,'#',sizeof(disk)); memcpy(disk,header,strlen(header));
    memcpy(disk+strlen(header),records,strlen(records)); file_length=sizeof(disk);
    writes=opens=fail_mode=0;
}
static void init(APP *app)
{
    memset(app,0,sizeof(*app)); memset(&boot,0,sizeof(boot)); memset(&file,0,sizeof(file));
    root.Open=file_open; file.Close=file_close; file.GetInfo=file_info; file.Read=file_read;
    file.Write=file_write; file.SetPosition=file_position; file.Flush=file_flush;
    boot.AllocatePool=alloc_pool; boot.FreePool=free_pool; boot.HandleProtocol=handle_protocol;
    legacy.ReadKeyStroke=legacy_read; legacy.WaitForKey=(void *)1;
    extended.ReadKeyStrokeEx=ex_read; extended.WaitForKeyEx=(void *)2;
    system_table.ConIn=&legacy; system_table.ConsoleInHandle=(void *)3;
    app->Root=&root; app->Boot=&boot; app->System=&system_table;
    tbui_motion_init(&app->MainX,0); tbui_motion_init(&app->ToolsX,0); tbui_motion_init(&app->ToolWeight,0);
}
static EFI_KEY_DATA enter(UINT32 modifiers)
{
    EFI_KEY_DATA key={0}; key.Key.UnicodeChar=13; key.KeyState.KeyShiftState=modifiers; return key;
}
static EFI_KEY_DATA scan_key(UINT16 scan)
{ EFI_KEY_DATA key={0}; key.Key.ScanCode=scan; return key; }
static void env_tests(void)
{
    UINT8 result[TBUI_ENV_SIZE],original[TBUI_ENV_SIZE]; TBUI_ENV env; UINT32 choice,def;
    for(choice=0;choice<7;++choice) for(def=0;def<3;++def) {
        assert(tbui_env_build(result,sizeof(result),choice,def)==EFI_SUCCESS);
        assert(tbui_env_parse(result,sizeof(result),&env)==EFI_SUCCESS);
        assert(env.Choice==choice && env.DefaultSelection==def && env.HasDefault); ++cases;
    }
    seed("triboot_choice=none\n"); assert(!EFI_ERROR(tbui_env_parse(disk,sizeof(disk),&env)));
    assert(env.DefaultSelection==0 && !env.HasDefault); ++cases;
    seed("triboot_choice=none\ntriboot_default=firpe\n"); assert(!EFI_ERROR(tbui_env_parse(disk,sizeof(disk),&env)));
    assert(env.DefaultSelection==0 && !env.HasDefault); ++cases;
    seed("keep_key=hello world=123\ntriboot_default=ubuntu\ntriboot_choice=none\nsecond_key=value\n");
    assert(!EFI_ERROR(tbui_env_update(result,disk,sizeof(result),0,1)));
    assert(!EFI_ERROR(tbui_env_parse(result,sizeof(result),&env)) && env.Choice==0 && env.DefaultSelection==1);
    assert(tbui_bytes_equal(result+strlen("# GRUB Environment Block\ntriboot_choice=windows\ntriboot_default=macos\n"),
        "keep_key=hello world=123\nsecond_key=value\n",strlen("keep_key=hello world=123\nsecond_key=value\n"))); ++cases;
    seed("triboot_choice=none\ntriboot_default=windows\ntriboot_default=macos\n");
    assert(EFI_ERROR(tbui_env_parse(disk,sizeof(disk),&env))); ++cases;
    seed("triboot_choice=none\n"); disk[900]=0; assert(EFI_ERROR(tbui_env_parse(disk,sizeof(disk),&env))); ++cases;
    seed("triboot_choice=none\n"); disk[0]='!'; assert(EFI_ERROR(tbui_env_parse(disk,sizeof(disk),&env))); ++cases;
    seed("triboot_choice=none\n"); assert(EFI_ERROR(tbui_env_parse(disk,1023,&env))); ++cases;
    seed("triboot_choice=none\nkeep=");
    memset(disk+strlen("# GRUB Environment Block\ntriboot_choice=none\nkeep="),'a',1000-strlen("# GRUB Environment Block\ntriboot_choice=none\nkeep="));
    disk[1000]='\n'; memcpy(original,disk,sizeof(disk));
    assert(tbui_env_update(result,disk,sizeof(result),0,2)==EFI_BAD_BUFFER_SIZE);
    assert(!memcmp(original,disk,sizeof(disk))); ++cases;
}
static void persistence_tests(void)
{
    APP app; EFI_KEY_DATA key; const char *choice; TBUI_ENV env; UINT32 i;
    for(i=0;i<3;++i) {
        init(&app); seed("triboot_choice=none\ntriboot_default=windows\nkeep=value\n"); app.Selection=i;
        key=enter(EFI_SHIFT_STATE_VALID|(i&1?EFI_RIGHT_CONTROL_PRESSED:EFI_LEFT_CONTROL_PRESSED)); choice=0;
        assert(handle_key(&app,&key,1,&choice)==EFI_NOT_READY && !choice);
        assert(writes==1 && app.Notice==1 && app.DefaultSaved && app.DefaultSelection==i && !app.Countdown);
        assert(!EFI_ERROR(tbui_env_parse(disk,sizeof(disk),&env)) && env.Choice==TBUI_CHOICE_NONE && env.DefaultSelection==i);
        assert(!EFI_ERROR(read_default_choice(&app)) && app.DefaultSelection==i && app.DefaultSaved); ++cases;
    }
    for(i=1;i<=6;++i) if(i!=5) {
        init(&app); seed("triboot_choice=none\ntriboot_default=macos\n"); app.Selection=2; app.DefaultSelection=1; app.DefaultSaved=EFI_TRUE;
        fail_mode=i; key=enter(EFI_SHIFT_STATE_VALID|EFI_LEFT_CONTROL_PRESSED); choice=0;
        assert(handle_key(&app,&key,1,&choice)==EFI_NOT_READY && !choice && app.Notice==2);
        assert(app.DefaultSelection==1 && app.DefaultSaved); ++cases;
    }
    init(&app); seed("triboot_choice=none\n"); disk[0]='!'; app.Selection=1; key=enter(EFI_SHIFT_STATE_VALID|EFI_LEFT_CONTROL_PRESSED);
    choice=0; assert(handle_key(&app,&key,1,&choice)==EFI_NOT_READY && app.Notice==2 && !writes && !choice); ++cases;
    for(i=0;i<5;++i) {
        UINT8 original[TBUI_ENV_SIZE];
        init(&app); seed("triboot_choice=none\ntriboot_default=macos\n"); app.DefaultSelection=1; app.DefaultSaved=EFI_TRUE;
        app.Tools=(BOOLEAN)(i<3); app.Selection=i;
        memcpy(original,disk,sizeof(original));
        key=enter(EFI_SHIFT_STATE_VALID|EFI_LEFT_CONTROL_PRESSED); choice=0;
        assert(handle_key(&app,&key,1,&choice)==EFI_NOT_READY && !choice && !writes && !opens && app.Notice==3);
        assert(app.DefaultSelection==1 && app.DefaultSaved && !memcmp(original,disk,sizeof(original)));
        if(i<3) assert(page_tile_count(&app)==3 && app.Tools);
        else assert(page_tile_count(&app)==5 && !app.Tools && app.Selection>=3);
        ++cases;
    }
    init(&app); seed("triboot_choice=none\ntriboot_default=macos\n"); app.Selection=2; app.DefaultSelection=1;
    key=enter(0); choice=0; assert(handle_key(&app,&key,1,&choice)==EFI_SUCCESS && tbui_text_equal(choice,"ubuntu") && !writes);
    assert(!EFI_ERROR(write_choice(&app,choice,app.DefaultSelection)));
    assert(!EFI_ERROR(tbui_env_parse(disk,sizeof(disk),&env)) && env.Choice==2 && env.DefaultSelection==1); ++cases;
    init(&app); seed("triboot_choice=none\n"); app.Selection=1; key=enter(EFI_LEFT_CONTROL_PRESSED); choice=0;
    assert(handle_key(&app,&key,1,&choice)==EFI_SUCCESS && tbui_text_equal(choice,"macos") && !writes); ++cases;
    init(&app); seed("triboot_choice=none\n"); app.Selection=3; key=enter(0); choice=0;
    assert(handle_key(&app,&key,1,&choice)==EFI_SUCCESS && tbui_text_equal(choice,"firpe") && !writes); ++cases;
    init(&app); seed("triboot_choice=none\n"); app.Selection=4; key=enter(0); choice=0;
    assert(handle_key(&app,&key,1,&choice)==EFI_NOT_READY && !choice && app.Tools && app.Selection==0 && !writes);
    app.Selection=2; key=enter(0); choice=0;
    assert(handle_key(&app,&key,1,&choice)==EFI_SUCCESS && tbui_text_equal(choice,"firpe") && !writes); ++cases;
    init(&app); app.DefaultSelection=2; app.Selection=0; key=scan_key(1); choice=0;
    assert(handle_key(&app,&key,1,&choice)==EFI_NOT_READY && app.Selection==0 && app.MainX.To==0); ++cases;
    init(&app); app.DefaultSelection=2; app.Selection=4; tbui_motion_init(&app.MainX,4LL*CAROUSEL_SPACING*FP);
    key=scan_key(1); choice=0;
    assert(handle_key(&app,&key,1,&choice)==EFI_NOT_READY && app.Selection==2 && app.MainX.To==2LL*CAROUSEL_SPACING*FP && app.MainX.Active); ++cases;
    init(&app); seed("triboot_choice=none\ntriboot_default=ubuntu\n");
    assert(!EFI_ERROR(read_default_choice(&app)) && app.DefaultSelection==2);
    app.Tools=EFI_TRUE; app.Selection=1; key.Key.UnicodeChar=27; key.Key.ScanCode=0;
    assert(handle_key(&app,&key,1,&choice)==EFI_NOT_READY && !app.Tools && app.Selection==2 && app.MainX.Current==2LL*CAROUSEL_SPACING*FP); ++cases;
}
static void input_tests(void)
{
    APP app; EFI_KEY_DATA key;
    init(&app); seed("triboot_choice=none\n"); setup_input(&app);
    assert(app.ConInEx==&extended && app.KeyWait==extended.WaitForKeyEx);
    assert(read_picker_key(&app,&key)==EFI_SUCCESS && tbui_control_pressed(&key)); ++cases;
    init(&app); fail_mode=5; setup_input(&app);
    assert(!app.ConInEx && app.KeyWait==legacy.WaitForKey);
    memset(&key,255,sizeof(key)); assert(read_picker_key(&app,&key)==EFI_SUCCESS && !tbui_control_pressed(&key) && key.Key.UnicodeChar==13); ++cases;
    init(&app); extended.ReadKeyStrokeEx=0; setup_input(&app); assert(!app.ConInEx && app.KeyWait==legacy.WaitForKey); ++cases;
    init(&app); system_table.ConsoleInHandle=0; setup_input(&app); assert(!app.ConInEx && app.KeyWait==legacy.WaitForKey); ++cases;
}
int main(void)
{
    env_tests(); persistence_tests(); input_tests();
    printf("PASS %u native behavior and failure cases\n",cases); return 0;
}
