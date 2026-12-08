"""One-shot, root-owned integration patch; exact candidate source only."""
from pathlib import Path
ROOT=Path(__file__).resolve().parent
p=ROOT/'src/picker.c'
s=p.read_text(encoding='utf-8')
def replace(old,new):
    global s
    assert s.count(old)==1, old[:100]
    s=s.replace(old,new,1)
def region(start,end,text):
    global s
    assert s.count(start)==1 and s.count(end)==1
    a=s.index(start); b=s.index(end,a)
    s=s[:a]+text+s[b:]
replace('#include "choice_env.h"\n','#include "choice_env.h"\n#include "ui_text.h"\n')
replace('    INT32 LastCounter;','    UINT32 Notice; /* 0 default, 1 saved, 2 unconfirmed, 3 OS-only */\n    INT32 LastCounter;')
region('static UINT32 parse_default_choice(', 'static EFI_STATUS validate_assets(', r'''static EFI_STATUS read_default_choice(APP *a)
{
    UINT8 block[TBUI_ENV_SIZE];
    UINT64 length=0;
    TBUI_ENV env;
    EFI_FILE_PROTOCOL *f=EFI_NULL;
    EFI_STATUS status,closed;
    a->DefaultSelection=0; a->DefaultSaved=EFI_FALSE;
    status=a->Root->Open(a->Root,&f,choice_path,EFI_FILE_MODE_READ,0);
    if(EFI_ERROR(status)) return status;
    if(!f || !f->Close) return EFI_DEVICE_ERROR;
    status=get_file_size(a,f,&length);
    if(!EFI_ERROR(status) && length!=sizeof(block)) status=EFI_BAD_BUFFER_SIZE;
    if(!EFI_ERROR(status) && !f->SetPosition) status=EFI_UNSUPPORTED;
    if(!EFI_ERROR(status)) status=f->SetPosition(f,0);
    if(!EFI_ERROR(status)) status=read_exact(f,block,sizeof(block));
    if(!EFI_ERROR(status)) status=require_eof(f);
    if(!EFI_ERROR(status)) status=tbui_env_parse(block,sizeof(block),&env);
    closed=f->Close(f); status=keep_error(status,closed);
    if(EFI_ERROR(status)) return status;
    a->DefaultSelection=env.DefaultSelection; a->DefaultSaved=env.HasDefault;
    return EFI_SUCCESS;
}
static void setup_input(APP *a)
{
    EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *input=EFI_NULL;
    EFI_STATUS status;
    a->KeyWait=a->System->ConIn->WaitForKey;
    if(!a->System->ConsoleInHandle) return;
    /* Use the console's aggregate handle, never an arbitrary keyboard device. */
    status=a->Boot->HandleProtocol(a->System->ConsoleInHandle,&simple_text_input_ex_guid,(void **)&input);
    if(!EFI_ERROR(status) && input && input->ReadKeyStrokeEx && input->WaitForKeyEx) {
        a->ConInEx=input; a->KeyWait=input->WaitForKeyEx;
    }
}
static EFI_STATUS read_picker_key(APP *a,EFI_KEY_DATA *key)
{
    memset(key,0,sizeof(*key));
    if(a->ConInEx) return a->ConInEx->ReadKeyStrokeEx(a->ConInEx,key);
    return a->System->ConIn->ReadKeyStroke(a->System->ConIn,&key->Key);
}
''')
region('static void draw_default_saved_mark(', 'static void draw_counter(', r'''static void draw_status_text(APP *a,const char *text,INT32 logical_y,PIXEL color,RECT clip)
{
    UINT32 row,column;
    UINTN length=0,i;
    INT32 left,px,py,dx,dy,unit=maximum(1,scaled(a,2));
    while(text[length]) ++length;
    left=screen_x(a,640)-(INT32)(length*6-1)*unit/2;
    for(i=0;i<length;++i) for(row=0;row<7;++row) {
        UINT8 bits=tbui_glyph_row(text[i],row);
        for(column=0;column<5;++column) if(bits&(1U<<(4-column))) {
            for(dy=0;dy<unit;++dy) for(dx=0;dx<unit;++dx) {
                px=left+(INT32)(i*6+column)*unit+dx;
                py=screen_y(a,logical_y)+(INT32)row*unit+dy;
                if(px>=clip.X && py>=clip.Y && px<clip.X+clip.W && py<clip.Y+clip.H &&
                   px>=0 && py>=0 && (UINT32)px<a->Frame.Width && (UINT32)py<a->Frame.Height)
                    a->Frame.Pixels[(UINTN)(UINT32)py*a->Frame.Width+(UINT32)px]=color;
            }
        }
    }
}
static void draw_status(APP *a,RECT clip)
{
    static const char *const defaults[3]={"DEFAULT: WINDOWS","DEFAULT: MACOS","DEFAULT: UBUNTU"};
    static const char *const saved[3]={"DEFAULT SAVED: WINDOWS","DEFAULT SAVED: MACOS","DEFAULT SAVED: UBUNTU"};
    PIXEL normal={177,174,167,255},success={154,221,161,255},warning={122,176,241,255};
    const char *line=defaults[a->DefaultSelection<3?a->DefaultSelection:0];
    PIXEL color=normal;
    if(a->Notice==1) { line=saved[a->DefaultSelection]; color=success; }
    else if(a->Notice==2) { line="SAVE FAILED - DEFAULT NOT CONFIRMED"; color=warning; }
    else if(a->Notice==3) { line="ONLY WINDOWS, MACOS OR UBUNTU CAN BE DEFAULT"; color=warning; }
    draw_status_text(a,line,636,color,clip);
    draw_status_text(a,a->ConInEx?"ENTER: BOOT   CTRL+ENTER: SAVE DEFAULT":
        "ENTER: BOOT   CTRL SHORTCUT UNAVAILABLE",668,normal,clip);
}
''')
replace('    draw_default_saved_mark(a,clip);\n','')
replace('    for(i=0;i<dirty->Count;++i) { draw_region(a,dirty->R[i]); draw_counter(a,seconds,dirty->R[i]); }',
'''    for(i=0;i<dirty->Count;++i) {
        draw_region(a,dirty->R[i]); draw_counter(a,seconds,dirty->R[i]); draw_status(a,dirty->R[i]);
    }''')
replace('''    else a->Selection=3;
    tbui_motion_retarget(&a->ToolWeight,tools?0:FP,now);''', '''    else {
        a->Selection=a->DefaultSelection;
        tbui_motion_init(&a->MainX,(INT64)a->Selection*CAROUSEL_SPACING*FP);
    }
    tbui_motion_retarget(&a->ToolWeight,0,now);''')
replace('a->Boot->CheckEvent(a->System->ConIn->WaitForKey)','a->Boot->CheckEvent(a->KeyWait)')
region('static EFI_STATUS run_picker(', 'static void out8(', r'''static EFI_STATUS write_choice(APP *a,const char *choice,UINT32 default_selection)
{
    UINT8 current[TBUI_ENV_SIZE],expected[TBUI_ENV_SIZE],verified[TBUI_ENV_SIZE];
    UINTN amount;
    UINT32 index=tbui_choice_index(choice);
    UINT64 length=0;
    EFI_FILE_PROTOCOL *f=EFI_NULL;
    EFI_STATUS status,closed;
    if(index>=TBUI_CHOICE_INVALID || default_selection>=3) return EFI_INVALID_PARAMETER;
    /* Never CREATE, delete, resize, traverse volumes, or load an OS. */
    status=a->Root->Open(a->Root,&f,choice_path,EFI_FILE_MODE_READ|EFI_FILE_MODE_WRITE,0);
    if(EFI_ERROR(status)) return status;
    if(!f || !f->Close) return EFI_DEVICE_ERROR;
    status=get_file_size(a,f,&length);
    if(!EFI_ERROR(status) && length!=sizeof(expected)) status=EFI_BAD_BUFFER_SIZE;
    if(!EFI_ERROR(status) && (!f->Read || !f->Write || !f->SetPosition || !f->Flush)) status=EFI_UNSUPPORTED;
    if(!EFI_ERROR(status)) status=f->SetPosition(f,0);
    if(!EFI_ERROR(status)) status=read_exact(f,current,sizeof(current));
    if(!EFI_ERROR(status)) status=require_eof(f);
    if(!EFI_ERROR(status)) status=tbui_env_update(expected,current,sizeof(current),index,default_selection);
    if(!EFI_ERROR(status)) status=f->SetPosition(f,0);
    if(!EFI_ERROR(status)) {
        amount=sizeof(expected); status=f->Write(f,&amount,expected); /* exactly one Write */
        if(!EFI_ERROR(status) && amount!=sizeof(expected)) status=EFI_DEVICE_ERROR;
    }
    if(!EFI_ERROR(status)) status=f->Flush(f);
    closed=f->Close(f); status=keep_error(status,closed);
    if(EFI_ERROR(status)) return status;
    f=EFI_NULL; status=a->Root->Open(a->Root,&f,choice_path,EFI_FILE_MODE_READ,0);
    if(EFI_ERROR(status)) return status;
    if(!f || !f->Close) return EFI_DEVICE_ERROR;
    status=get_file_size(a,f,&length);
    if(!EFI_ERROR(status) && length!=sizeof(verified)) status=EFI_BAD_BUFFER_SIZE;
    if(!EFI_ERROR(status) && !f->SetPosition) status=EFI_UNSUPPORTED;
    if(!EFI_ERROR(status)) status=f->SetPosition(f,0);
    if(!EFI_ERROR(status)) status=read_exact(f,verified,sizeof(verified));
    if(!EFI_ERROR(status)) status=require_eof(f);
    if(!EFI_ERROR(status) && !bytes_equal(expected,verified,sizeof(expected))) status=EFI_DEVICE_ERROR;
    closed=f->Close(f); return keep_error(status,closed);
}
/* EFI_NOT_READY means remain in the picker; success means a one-shot launch. */
static EFI_STATUS handle_key(APP *a,const EFI_KEY_DATA *data,UINT64 now,const char **choice)
{
    EFI_INPUT_KEY key=data->Key;
    EFI_STATUS status;
    if(!key.ScanCode && !key.UnicodeChar) return EFI_NOT_READY;
    a->Countdown=EFI_FALSE; a->Notice=0; a->NeedsRedraw=EFI_TRUE;
    if(key.ScanCode==4 || key.ScanCode==3) rotate_selection(a,key.ScanCode==3?1:-1,now);
    else if(key.ScanCode==2) focus_gear(a,EFI_TRUE,now);
    else if(key.ScanCode==1) focus_gear(a,EFI_FALSE,now);
    else if(key.UnicodeChar==9) {
        if(a->Tools) change_page(a,EFI_FALSE,now);
        else focus_gear(a,a->Selection!=3,now);
    } else if(key.ScanCode==23 || key.UnicodeChar==27) {
        if(!a->Tools) return EFI_ABORTED;
        change_page(a,EFI_FALSE,now);
    } else if(key.UnicodeChar==13 || key.UnicodeChar==10) {
        if(tbui_control_pressed(data)) {
            if(a->Tools || a->Selection>=3) a->Notice=3;
            else {
                status=write_choice(a,"none",a->Selection);
                if(EFI_ERROR(status)) a->Notice=2;
                else { a->DefaultSelection=a->Selection; a->DefaultSaved=EFI_TRUE; a->Notice=1; }
            }
        } else if(!a->Tools && a->Selection==3) change_page(a,EFI_TRUE,now);
        else { *choice=selection_value(a); return EFI_SUCCESS; }
    }
    return EFI_NOT_READY;
}
static EFI_STATUS run_picker(APP *a,const char **choice)
{
    EFI_KEY_DATA key;
    EFI_EVENT events[2];
    UINTN event_index;
    EFI_STATUS status;
    UINT64 now;
    INT32 seconds;
    BOOLEAN got_key,was_moving;
    DIRTY dirty={0};
    RECT full={0,0,(INT32)a->Frame.Width,(INT32)a->Frame.Height};
    RECT status_rect=logical_rect(a,180,630,920,60);
    a->Selection=a->DefaultSelection<3?a->DefaultSelection:0;
    tbui_motion_init(&a->MainX,(INT64)a->Selection*CAROUSEL_SPACING*FP);
    tbui_motion_init(&a->ToolsX,0); tbui_motion_init(&a->ToolWeight,0);
    a->Tools=EFI_FALSE; a->Countdown=EFI_TRUE;
    a->LastCounter=TRIBOOT_TIMEOUT_SECONDS;
    dirty_add(a,&dirty,full); status=render_frame(a,&dirty,a->LastCounter,EFI_FALSE);
    if(EFI_ERROR(status)) return status;
    a->FirstPresentUs=a->StartupUs+clock_us(a);
    /* Cache startup and the complete first presentation do not consume time. */
    a->DeadlineUs=clock_us(a)+(UINT64)TRIBOOT_TIMEOUT_SECONDS*1000000;
    a->LastTools=EFI_FALSE;
    events[0]=a->KeyWait; events[1]=a->Timer;
    for(;;) {
        dirty.Count=0; now=clock_us(a); was_moving=moving(a);
        status=read_picker_key(a,&key);
        got_key=status==EFI_SUCCESS && (key.Key.ScanCode || key.Key.UnicodeChar);
        if(EFI_ERROR(status) && status!=EFI_NOT_READY) return status;
        if(got_key) {
            status=handle_key(a,&key,now,choice);
            if(status!=EFI_NOT_READY) return status;
            now=clock_us(a); /* synchronous save must not move the clock backward */
        }
        if(!was_moving && moving(a)) ++a->Episode;
        sample_motion(a,now);
        if(a->Countdown && now>=a->DeadlineUs) {
            *choice=tbui_choice_name(a->DefaultSelection); return EFI_SUCCESS;
        }
        seconds=a->Countdown?(INT32)((a->DeadlineUs-now+999999)/1000000):-1;
        if(((was_moving || moving(a)) && (now>=a->NextFrameStart || !moving(a))) || a->Tools!=a->LastTools || a->NeedsRedraw) {
            dirty_add(a,&dirty,a->CircleBand); dirty_add(a,&dirty,a->LabelBand);
        }
        if(((a->ToolWeight.Active || (was_moving && !moving(a))) && (now>=a->NextFrameStart || !moving(a))) || a->NeedsRedraw)
            dirty_add(a,&dirty,a->MiniRect);
        if(a->NeedsRedraw) { dirty_add(a,&dirty,a->ToolRect); dirty_add(a,&dirty,status_rect); }
        if(seconds!=a->LastCounter) dirty_add(a,&dirty,a->CounterRect);
        status=render_frame(a,&dirty,seconds,was_moving || moving(a));
        if(EFI_ERROR(status)) return status;
        a->LastCounter=seconds; a->LastTools=a->Tools; a->NeedsRedraw=EFI_FALSE;
        if(moving(a)) {
            status=wait_active_frame(a); if(EFI_ERROR(status)) return status;
        } else if(!got_key) {
            status=a->Boot->WaitForEvent(2,events,&event_index);
            if(EFI_ERROR(status)) return status;
            if(event_index>1) return EFI_DEVICE_ERROR;
        }
    }
}

''')
replace('    serial_text("TBUI_GOP");', '''    serial_text("TBUI_DEFAULT"); serial_field(a->DefaultSelection); serial_field(a->DefaultSaved);
    serial_field(a->ConInEx!=EFI_NULL); serial_field(a->Notice); serial_text("\\r\\n");
    serial_text("TBUI_SELECTION"); serial_field(a->Selection); serial_field(a->Tools); serial_text("\\r\\n");
    serial_text("TBUI_GOP");''')
replace('''    if(!EFI_ERROR(status)) status=load_assets(&app);''','''    if(!EFI_ERROR(status)) {
        (void)read_default_choice(&app); /* validated default or Windows fallback */
        setup_input(&app);
        status=load_assets(&app);
    }''')
replace('choice?write_choice(&app,choice):EFI_ABORTED','choice?write_choice(&app,choice,app.DefaultSelection):EFI_ABORTED')
p.write_text(s,encoding='utf-8',newline='\n')
print('Integrated candidate picker default input, persistence, feedback and timeout')
