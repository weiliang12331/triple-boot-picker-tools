/* Synthetic EDID input fixture for isolated file-backed UEFI tests only.
 * Never a production Picker, physical EDID probe, GOP replacement, or mode hook.
 * Installs one absent EDID_ACTIVE interface on the production-selected GOP,
 * then nested-starts the original shim on this image's own filesystem.
 */
#include "../src/efi_min.h"
#ifndef FIXTURE_WIDTH
#error FIXTURE_WIDTH is required
#endif
#ifndef FIXTURE_HEIGHT
#error FIXTURE_HEIGHT is required
#endif
#if !((FIXTURE_WIDTH == 1280 && FIXTURE_HEIGHT == 800) || \
      (FIXTURE_WIDTH == 1920 && FIXTURE_HEIGHT == 1080))
#error Only the two explicitly reviewed synthetic display profiles are supported
#endif

typedef struct { UINT8 Type, SubType, Length[2]; } DEVICE_PATH;
typedef struct { UINT32 SizeOfEdid; UINT8 *Edid; } EDID_ACTIVE;
typedef struct { EDID_ACTIVE Interface; UINT8 Bytes[128]; } EDID_STORAGE;
typedef EFI_STATUS (EFIAPI *INSTALL_PROTOCOL)(EFI_HANDLE *, EFI_GUID *, UINT32, void *);
typedef EFI_STATUS (EFIAPI *UNINSTALL_PROTOCOL)(EFI_HANDLE, EFI_GUID *, void *);
typedef EFI_STATUS (EFIAPI *LOAD_IMAGE)(BOOLEAN, EFI_HANDLE, DEVICE_PATH *, void *, UINTN, EFI_HANDLE *);
typedef EFI_STATUS (EFIAPI *START_IMAGE)(EFI_HANDLE, UINTN *, CHAR16 **);
typedef EFI_STATUS (EFIAPI *UNLOAD_IMAGE)(EFI_HANDLE);
_Static_assert(sizeof(DEVICE_PATH)==4 && sizeof(EDID_ACTIVE)==16, "UEFI protocol layouts");
_Static_assert(TBUI_OFFSETOF(EDID_ACTIVE,Edid)==8, "EDID pointer alignment");
_Static_assert(TBUI_OFFSETOF(EFI_BOOT_SERVICES,InstallProtocolInterface)==0x80, "InstallProtocol slot");
_Static_assert(TBUI_OFFSETOF(EFI_BOOT_SERVICES,LoadImage)==0xc8, "LoadImage slot");
_Static_assert(TBUI_OFFSETOF(EFI_BOOT_SERVICES,StartImage)==0xd0, "StartImage slot");

static EFI_GUID gop_guid={0x9042a9deU,0x23dcU,0x4a38U,{0x96,0xfb,0x7a,0xde,0xd0,0x80,0x51,0x6a}};
static EFI_GUID edid_guid={0xbd8c1056U,0x9f36U,0x44ecU,{0x92,0xa8,0xa6,0x33,0x7f,0x81,0x79,0x86}};
static EFI_GUID loaded_guid={0x5b1b31a1U,0x9562U,0x11d2U,{0x8e,0x3f,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static EFI_GUID path_guid={0x09576e91U,0x6d3fU,0x11d2U,{0x8e,0x39,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static const CHAR16 child_path[]={ '\\','E','F','I','\\','B','O','O','T','\\',
    'O','R','I','G','I','N','A','L','X','6','4','.','E','F','I',0 };
static UINT8 edid_bytes[128];

void *memcpy(void *dst,const void *src,UINTN n)
{ UINT8 *d=(UINT8 *)dst; const UINT8 *s=(const UINT8 *)src; UINTN i; for(i=0;i<n;++i)d[i]=s[i]; return dst; }
void *memset(void *dst,int value,UINTN n)
{ UINT8 *d=(UINT8 *)dst; UINTN i; for(i=0;i<n;++i)d[i]=(UINT8)value; return dst; }
static BOOLEAN equal_bytes(const void *x,const void *y,UINTN n)
{ const UINT8 *a=(const UINT8 *)x,*b=(const UINT8 *)y; UINTN i; for(i=0;i<n;++i)if(a[i]!=b[i])return EFI_FALSE;return EFI_TRUE; }
static EFI_STATUS kept(EFI_STATUS earlier,EFI_STATUS later)
{ return EFI_ERROR(earlier)?earlier:later; }
static void out8(UINT16 port,UINT8 value) { __asm__ volatile("outb %0,%1"::"a"(value),"Nd"(port)); }
static UINT8 in8(UINT16 port) { UINT8 value; __asm__ volatile("inb %1,%0":"=a"(value):"Nd"(port));return value; }
static void serial_init(void)
{ out8(0x3f9,0);out8(0x3fb,0x80);out8(0x3f8,1);out8(0x3f9,0);out8(0x3fb,3);out8(0x3fa,0xc7);out8(0x3fc,3); }
static void text(const char *s)
{ while(*s){UINT32 spin;for(spin=0;spin<100000 && !(in8(0x3fd)&0x20);++spin){}if(!(in8(0x3fd)&0x20))return;out8(0x3f8,(UINT8)*s++);} }
static void number(UINT64 value)
{ char digits[24];UINT32 n=0;do{digits[n++]=(char)('0'+value%10);value/=10;}while(value);while(n){char c[2]={digits[--n],0};text(c);} }
static void result(const char *label,EFI_STATUS status)
{ text(label);text(" ");number(status);text("\r\n"); }

static void make_edid(void)
{
    UINT8 *e=edid_bytes,*d=e+54;
    UINT32 i,sum=0;
#if FIXTURE_WIDTH == 1280
    const UINT32 hb=400,vb=31,hfront=72,hsync=128,vfront=3,vsync=6,clock=8350,mmw=340,mmh=210;
#else
    const UINT32 hb=280,vb=45,hfront=88,hsync=44,vfront=4,vsync=5,clock=14850,mmw=510,mmh=287;
#endif
    memset(e,0,128); e[0]=0; for(i=1;i<7;++i)e[i]=255;
    e[8]=0x52;e[9]=0x74; /* synthetic vendor TST */
    e[10]=(UINT8)FIXTURE_WIDTH;e[11]=(UINT8)(FIXTURE_WIDTH>>8);
    e[12]=1;e[16]=1;e[17]=36;e[18]=1;e[19]=4;e[20]=0x80;
    e[21]=(UINT8)((mmw+5)/10);e[22]=(UINT8)((mmh+5)/10);e[23]=120;e[24]=0x0a;
    /* sRGB primaries/white point; unused standard timings are 01 01. */
    e[25]=0xee;e[26]=0x91;e[27]=0xa3;e[28]=0x54;e[29]=0x4c;e[30]=0x99;e[31]=0x26;e[32]=0x0f;e[33]=0x50;e[34]=0x54;
    for(i=38;i<54;++i)e[i]=1;
    d[0]=(UINT8)clock;d[1]=(UINT8)(clock>>8);
    d[2]=(UINT8)FIXTURE_WIDTH;d[3]=(UINT8)hb;d[4]=(UINT8)(((FIXTURE_WIDTH>>8)<<4)|(hb>>8));
    d[5]=(UINT8)FIXTURE_HEIGHT;d[6]=(UINT8)vb;d[7]=(UINT8)(((FIXTURE_HEIGHT>>8)<<4)|(vb>>8));
    d[8]=(UINT8)hfront;d[9]=(UINT8)hsync;d[10]=(UINT8)((vfront<<4)|vsync);
    d[11]=(UINT8)(((hfront>>8)<<6)|((hsync>>8)<<4)|((vfront>>4)<<2)|(vsync>>4));
    d[12]=(UINT8)mmw;d[13]=(UINT8)mmh;d[14]=(UINT8)(((mmw>>8)<<4)|(mmh>>8));
    d[17]=FIXTURE_WIDTH==1280?0x1a:0x1e;
    /* A synthetic monitor-name descriptor and otherwise dummy descriptors. */
    e[75]=0xfc;e[77]='T';e[78]='B';e[79]='U';e[80]='I';e[81]=' ';e[82]='F';e[83]='I';e[84]='X';e[85]='T';e[86]='U';e[87]='R';e[88]='E';e[89]=10;
    e[93]=0x10;e[111]=0x10;e[126]=0;
    for(i=0;i<127;++i)sum+=e[i];e[127]=(UINT8)(0U-sum);
}
static BOOLEAN valid_gop(EFI_GRAPHICS_OUTPUT_PROTOCOL *g)
{
    UINT32 w,h;
    if(!g||!g->Blt||!g->QueryMode||!g->SetMode||!g->Mode||!g->Mode->Info||
       g->Mode->SizeOfInfo<sizeof(EFI_GRAPHICS_OUTPUT_MODE_INFORMATION))return EFI_FALSE;
    w=g->Mode->Info->HorizontalResolution;h=g->Mode->Info->VerticalResolution;
    return w&&h&&w<=8192&&h<=8192&&(UINT64)w*h<=16ULL*1024*1024;
}
static EFI_STATUS find_gop(EFI_SYSTEM_TABLE *s,EFI_HANDLE *selected,EFI_GRAPHICS_OUTPUT_PROTOCOL **gop)
{
    EFI_BOOT_SERVICES *b=s->BootServices;
    EFI_HANDLE *handles=EFI_NULL;EFI_GRAPHICS_OUTPUT_PROTOCOL *g=EFI_NULL;
    UINTN count=0,i;EFI_STATUS status;
    status=b->HandleProtocol(s->ConsoleOutHandle,&gop_guid,(void **)&g);
    if(!EFI_ERROR(status)&&valid_gop(g)){*selected=s->ConsoleOutHandle;*gop=g;text("FIXTURE_GOP console\r\n");return EFI_SUCCESS;}
    status=b->LocateHandleBuffer(2,&gop_guid,EFI_NULL,&count,&handles);
    if(!EFI_ERROR(status)&&handles&&count&&count<=1024){
        for(i=0;i<count;++i){g=EFI_NULL;status=b->HandleProtocol(handles[i],&gop_guid,(void **)&g);
            if(!EFI_ERROR(status)&&valid_gop(g)){*selected=handles[i];*gop=g;text("FIXTURE_GOP enumerated ");number(i);text("\r\n");break;}}
        status=*gop?EFI_SUCCESS:EFI_NOT_FOUND;
    }else if(!EFI_ERROR(status))status=EFI_NOT_FOUND;
    if(handles)status=kept(status,b->FreePool(handles));return status;
}
static EFI_STATUS target_mode_exists(EFI_BOOT_SERVICES *b,EFI_GRAPHICS_OUTPUT_PROTOCOL *g)
{
    UINT32 mode;BOOLEAN found=EFI_FALSE;
    if(!g->Mode->MaxMode||g->Mode->MaxMode>1024)return EFI_UNSUPPORTED;
    for(mode=0;mode<g->Mode->MaxMode;++mode){
        EFI_GRAPHICS_OUTPUT_MODE_INFORMATION *info=EFI_NULL;UINTN size=0;
        EFI_STATUS status=g->QueryMode(g,mode,&size,&info);
        if(!EFI_ERROR(status)&&info&&size>=sizeof(*info)&&info->PixelFormat<=3&&
           info->HorizontalResolution==FIXTURE_WIDTH&&info->VerticalResolution==FIXTURE_HEIGHT){
            found=EFI_TRUE;text("FIXTURE_TARGET_GOP_MODE ");number(mode);text("\r\n");}
        if(info){status=b->FreePool(info);if(EFI_ERROR(status))return status;}
    }
    return found?EFI_SUCCESS:EFI_UNSUPPORTED;
}
static EFI_STATUS child_device_path(EFI_BOOT_SERVICES *b,EFI_HANDLE image,DEVICE_PATH **out,EFI_HANDLE *device)
{
    EFI_LOADED_IMAGE_PROTOCOL *loaded=EFI_NULL;DEVICE_PATH *source=EFI_NULL;
    UINTN offset=0,nodes=0,file_length=4+sizeof(child_path),total;UINT8 *target;
    EFI_STATUS status=b->HandleProtocol(image,&loaded_guid,(void **)&loaded);
    if(EFI_ERROR(status)||!loaded||!loaded->DeviceHandle)return EFI_ERROR(status)?status:EFI_COMPROMISED_DATA;
    *device=loaded->DeviceHandle;
    status=b->HandleProtocol(*device,&path_guid,(void **)&source);
    if(EFI_ERROR(status)||!source)return EFI_ERROR(status)?status:EFI_COMPROMISED_DATA;
    while(offset<=65532 && nodes++<1024){
        DEVICE_PATH *node=(DEVICE_PATH *)((UINT8 *)source+offset);
        UINTN length=(UINTN)node->Length[0]+((UINTN)node->Length[1]<<8);
        if(length<4||length>65536-offset)return EFI_COMPROMISED_DATA;
        if(node->Type==0x7f){
            /* Refuse multiple instances or malformed end; do not silently truncate. */
            if(node->SubType!=0xff||length!=4)return EFI_UNSUPPORTED;
            break;
        }
        offset+=length;
    }
    if(nodes>1024||offset>65532)return EFI_COMPROMISED_DATA;
    total=offset+file_length+4;
    status=b->AllocatePool(EFI_LOADER_DATA,total,(void **)&target);if(EFI_ERROR(status))return status;
    memcpy(target,source,offset);
    target[offset]=4;target[offset+1]=4;target[offset+2]=(UINT8)file_length;target[offset+3]=(UINT8)(file_length>>8);
    memcpy(target+offset+4,child_path,sizeof(child_path));
    target[offset+file_length]=0x7f;target[offset+file_length+1]=0xff;target[offset+file_length+2]=4;target[offset+file_length+3]=0;
    *out=(DEVICE_PATH *)target;return EFI_SUCCESS;
}
EFI_STATUS EFIAPI efi_main(EFI_HANDLE image,EFI_SYSTEM_TABLE *s)
{
    EFI_BOOT_SERVICES *b;EFI_STATUS status,cleanup_status;
    EFI_HANDLE gop_handle=EFI_NULL,installed_handle=EFI_NULL,child=EFI_NULL,device=EFI_NULL;
    EFI_GRAPHICS_OUTPUT_PROTOCOL *gop=EFI_NULL;EDID_ACTIVE *observed=EFI_NULL;
    EFI_LOADED_IMAGE_PROTOCOL *child_loaded=EFI_NULL;DEVICE_PATH *path=EFI_NULL;
    EDID_STORAGE *storage=EFI_NULL;
    UINTN exit_size=0;CHAR16 *exit_data=EFI_NULL;BOOLEAN installed=EFI_FALSE;
    serial_init();text("FIXTURE_SYNTHETIC_EDID_ONLY\r\n");
    if(!s||s->Hdr.Signature!=EFI_SYSTEM_TABLE_SIGNATURE||!s->BootServices||
       s->BootServices->Hdr.Signature!=EFI_BOOT_SERVICES_SIGNATURE||
       s->BootServices->Hdr.HeaderSize<TBUI_OFFSETOF(EFI_BOOT_SERVICES,LocateHandleBuffer)+sizeof(void *))return EFI_INVALID_PARAMETER;
    b=s->BootServices;
    if(!b->HandleProtocol||!b->LocateHandleBuffer||!b->AllocatePool||!b->FreePool||
       !b->InstallProtocolInterface||!b->UninstallProtocolInterface||!b->LoadImage||!b->StartImage||!b->UnloadImage)return EFI_UNSUPPORTED;
    status=find_gop(s,&gop_handle,&gop);if(EFI_ERROR(status)){result("FIXTURE_FIND_GOP_FAILED",status);return status;}
    status=target_mode_exists(b,gop);if(EFI_ERROR(status)){result("FIXTURE_TARGET_MODE_ABSENT",status);return status;}
    status=b->HandleProtocol(gop_handle,&edid_guid,(void **)&observed);
    if(!EFI_ERROR(status)){result("FIXTURE_EXISTING_ACTIVE_REFUSED",EFI_ABORTED);return EFI_ABORTED;}
    if(status!=EFI_UNSUPPORTED&&status!=EFI_NOT_FOUND){result("FIXTURE_ACTIVE_QUERY_FAILED",status);return status;}
    status=child_device_path(b,image,&path,&device);if(EFI_ERROR(status)){result("FIXTURE_DEVICE_PATH_FAILED",status);return status;}
    status=b->AllocatePool(EFI_LOADER_DATA,sizeof(*storage),(void **)&storage);
    if(EFI_ERROR(status))goto cleanup;
    make_edid();memcpy(storage->Bytes,edid_bytes,128);
    storage->Interface.SizeOfEdid=128;storage->Interface.Edid=storage->Bytes;
    installed_handle=gop_handle;
    status=((INSTALL_PROTOCOL)b->InstallProtocolInterface)(&installed_handle,&edid_guid,0,&storage->Interface);
    if(EFI_ERROR(status)){result("FIXTURE_INSTALL_FAILED",status);goto cleanup;}
    installed=EFI_TRUE;
    if(installed_handle!=gop_handle){status=EFI_COMPROMISED_DATA;goto cleanup;}
    observed=EFI_NULL;status=b->HandleProtocol(gop_handle,&edid_guid,(void **)&observed);
    if(EFI_ERROR(status)||observed!=&storage->Interface||observed->SizeOfEdid!=128||!equal_bytes(observed->Edid,edid_bytes,128)){
        if(!EFI_ERROR(status))status=EFI_COMPROMISED_DATA;result("FIXTURE_EDID_READBACK_FAILED",status);goto cleanup;}
    text("FIXTURE_EDID_INSTALLED ");number(FIXTURE_WIDTH);text(" ");number(FIXTURE_HEIGHT);text("\r\n");
    text("FIXTURE_CHILD_PATH \\EFI\\BOOT\\ORIGINALX64.EFI\r\n");
    status=((LOAD_IMAGE)b->LoadImage)(EFI_FALSE,image,path,EFI_NULL,0,&child);
    if(EFI_ERROR(status)){result("FIXTURE_CHILD_LOAD_FAILED",status);goto cleanup;}
    status=b->HandleProtocol(child,&loaded_guid,(void **)&child_loaded);
    if(EFI_ERROR(status)||!child_loaded||child_loaded->DeviceHandle!=device){
        if(!EFI_ERROR(status))status=EFI_COMPROMISED_DATA;result("FIXTURE_CHILD_VOLUME_MISMATCH",status);goto cleanup;}
    text("FIXTURE_CHILD_SAME_VOLUME\r\n");
    status=((START_IMAGE)b->StartImage)(child,&exit_size,&exit_data);
    result("FIXTURE_CHILD_RETURNED",status);
cleanup:
    if(exit_data)status=kept(status,b->FreePool(exit_data));
    if(child){cleanup_status=((UNLOAD_IMAGE)b->UnloadImage)(child);result("FIXTURE_CHILD_UNLOAD_STATUS",cleanup_status);}
    if(installed){cleanup_status=((UNINSTALL_PROTOCOL)b->UninstallProtocolInterface)(installed_handle,&edid_guid,&storage->Interface);
        result("FIXTURE_EDID_UNINSTALL_STATUS",cleanup_status);status=kept(status,cleanup_status);
        if(!EFI_ERROR(cleanup_status))installed=EFI_FALSE;}
    /* If firmware refuses uninstall, retain plain pool data rather than leave a
     * dangling protocol pointer into an image that is about to be unloaded. */
    if(storage&&!installed)status=kept(status,b->FreePool(storage));
    if(path)status=kept(status,b->FreePool(path));
    result("FIXTURE_EXIT",status);return status;
}
/* Zig's UEFI target also references the canonical entry symbol. */
EFI_STATUS EFIAPI EfiMain(EFI_HANDLE image,EFI_SYSTEM_TABLE *system)
{ return efi_main(image,system); }
