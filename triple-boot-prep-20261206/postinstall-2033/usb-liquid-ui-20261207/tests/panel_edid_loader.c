/* Test-only EDID injection. Loads the unchanged production picker in a
 * disposable guest. Does not replace GOP methods or expose host drives. */
#include "../src/efi_min.h"
void *memcpy(void *d,const void *s,UINTN n) { UINT8 *a=d;const UINT8 *b=s;while(n--)*a++=*b++;return d; }
void *memset(void *d,int v,UINTN n) { UINT8 *a=d;while(n--)*a++=(UINT8)v;return d; }
typedef struct {UINT32 SizeOfEdid;UINT8 *Edid;} EDID;
typedef EFI_STATUS(EFIAPI *INSTALL)(EFI_HANDLE *,EFI_GUID *,UINT32,void *);
typedef EFI_STATUS(EFIAPI *UNINSTALL)(EFI_HANDLE,EFI_GUID *,void *);
typedef EFI_STATUS(EFIAPI *REINSTALL)(EFI_HANDLE,EFI_GUID *,void *,void *);
typedef EFI_STATUS(EFIAPI *LOAD)(BOOLEAN,EFI_HANDLE,void *,void *,UINTN,EFI_HANDLE *);
typedef EFI_STATUS(EFIAPI *START)(EFI_HANDLE,UINTN *,CHAR16 **);
static EFI_GUID gop_id={0x9042a9de,0x23dc,0x4a38,{0x96,0xfb,0x7a,0xde,0xd0,0x80,0x51,0x6a}};
static EFI_GUID active_id={0xbd8c1056,0x9f36,0x44ec,{0x92,0xa8,0xa6,0x33,0x7f,0x81,0x79,0x86}};
static EFI_GUID loaded_id={0x5b1b31a1,0x9562,0x11d2,{0x8e,0x3f,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static EFI_GUID fs_id={0x964e5b22,0x6459,0x11d2,{0x8e,0x39,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static UINT8 raw_edid[128];static EDID edid={128,raw_edid};
UINT64 EFIAPI efi_main(EFI_HANDLE image,EFI_SYSTEM_TABLE *sys)
{
    EFI_BOOT_SERVICES *bs=sys->BootServices;
    EFI_STATUS status,restore;
    EFI_HANDLE *handles=EFI_NULL,gop=EFI_NULL,child=EFI_NULL;
    EFI_GRAPHICS_OUTPUT_PROTOCOL *graphics=EFI_NULL;
    EFI_LOADED_IMAGE_PROTOCOL *parent=EFI_NULL,*loaded=EFI_NULL;
    EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *fs=EFI_NULL;
    EFI_FILE_PROTOCOL *root=EFI_NULL,*file=EFI_NULL;
    void *bytes=EFI_NULL,*old=EFI_NULL;
    UINTN count=0,i,len=0,exit_size=0;
    CHAR16 *exit_text=EFI_NULL;
    BOOLEAN replaced=EFI_FALSE;
    status=bs->HandleProtocol(sys->ConsoleOutHandle,&gop_id,(void **)&graphics);
    if(!EFI_ERROR(status)&&graphics) gop=sys->ConsoleOutHandle;
    else {
        status=bs->LocateHandleBuffer(2,&gop_id,EFI_NULL,&count,&handles);
        if(EFI_ERROR(status)) return status;
        for(i=0;i<count;++i) {
            if(!EFI_ERROR(bs->HandleProtocol(handles[i],&gop_id,(void **)&graphics))&&graphics) { gop=handles[i];break; }
        }
        bs->FreePool(handles);
    }
    if(!gop) return EFI_NOT_FOUND;
    memset(raw_edid,0,sizeof(raw_edid));
    for(i=1;i<7;++i) raw_edid[i]=255;
    raw_edid[18]=1;raw_edid[19]=4;
    /* A nonzero pixel clock is mandatory for this descriptor to be a DTD. */
    raw_edid[54]=0x1c;raw_edid[55]=0x20;
#ifdef TBUI_PANEL_1920X1080
    raw_edid[56]=0x80;raw_edid[58]=0x70;raw_edid[59]=0x38;raw_edid[61]=0x40;
#else
    raw_edid[56]=0;raw_edid[58]=0x50;raw_edid[59]=0x20;raw_edid[61]=0x30;
#endif
    { UINT32 sum=0;for(i=0;i<127;++i) sum+=raw_edid[i];raw_edid[127]=(UINT8)(0-sum); }
    status=bs->HandleProtocol(gop,&active_id,&old);
    if(!EFI_ERROR(status)&&old) { replaced=EFI_TRUE;status=((REINSTALL)bs->ReinstallProtocolInterface)(gop,&active_id,old,&edid); }
    else status=((INSTALL)bs->InstallProtocolInterface)(&gop,&active_id,0,&edid);
    if(EFI_ERROR(status)) return status;
    status=bs->HandleProtocol(image,&loaded_id,(void **)&parent);
    if(!EFI_ERROR(status)) status=bs->HandleProtocol(parent->DeviceHandle,&fs_id,(void **)&fs);
    if(!EFI_ERROR(status)) status=fs->OpenVolume(fs,&root);
    if(!EFI_ERROR(status)) status=root->Open(root,&file,u"\\EFI\\TribootLiquid\\Picker.efi",EFI_FILE_MODE_READ,0);
    if(!EFI_ERROR(status)) status=bs->AllocatePool(EFI_LOADER_DATA,1024*1024,&bytes);
    if(!EFI_ERROR(status)) { len=1024*1024;status=file->Read(file,&len,bytes); }
    if(file) file->Close(file);
    if(root) root->Close(root);
    if(!EFI_ERROR(status)) status=((LOAD)bs->LoadImage)(EFI_FALSE,image,EFI_NULL,bytes,len,&child);
    if(bytes) bs->FreePool(bytes);
    if(!EFI_ERROR(status)) status=bs->HandleProtocol(child,&loaded_id,(void **)&loaded);
    if(!EFI_ERROR(status)) { loaded->DeviceHandle=parent->DeviceHandle;status=((START)bs->StartImage)(child,&exit_size,&exit_text); }
    if(exit_text) bs->FreePool(exit_text);
    if(replaced) restore=((REINSTALL)bs->ReinstallProtocolInterface)(gop,&active_id,&edid,old);
    else restore=((UNINSTALL)bs->UninstallProtocolInterface)(gop,&active_id,&edid);
    return EFI_ERROR(status)?status:restore;
}
UINT64 EFIAPI EfiMain(EFI_HANDLE image,EFI_SYSTEM_TABLE *sys) { return efi_main(image,sys); }
