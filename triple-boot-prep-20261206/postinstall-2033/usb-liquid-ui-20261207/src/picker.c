/* TriBoot Liquid -- freestanding x86_64 UEFI picker, never an OS loader.
 * Only the existing, same-image-device TribootLiquid/choice.env can be written.
 * Assets: exact TBUI0001/10-record RGBA8 protocol. All animation uses RAM caches.
 */
#include "efi_min.h"
#include "motion.h"

#ifndef TRIBOOT_TIMEOUT_SECONDS
#define TRIBOOT_TIMEOUT_SECONDS 15
#endif
_Static_assert(TRIBOOT_TIMEOUT_SECONDS >= 1 && TRIBOOT_TIMEOUT_SECONDS <= 99,
               "Countdown fits the supplied font atlas");
#define ASSET_LIMIT (16U * 1024U * 1024U)
#define SCREEN_PIXEL_LIMIT (16ULL * 1024ULL * 1024ULL)
#define DIAG_CAPACITY 8192U
#define FRAME_INTERVAL_US 8333ULL
/* Endpoints reuse StaticRow/Foreground. Only the 15 interior phases allocate. */
#define PAGE_PHASES 16U
#define FP TBUI_FP_ONE
#define BY_PROTOCOL 2U

typedef EFI_GRAPHICS_OUTPUT_BLT_PIXEL PIXEL;
typedef struct { PIXEL *Pixels; UINT32 Width, Height; } SURFACE;
typedef struct { UINT32 Width, Height; PIXEL *Pixels; } ASSET;
typedef struct { INT32 X, Y, W, H; } RECT;
typedef struct { RECT R[10]; UINT32 Count; } DIRTY;
typedef struct { INT32 Offset; UINT32 Weight; } REFRACTION;
typedef struct { UINT32 Begin[2], End[2]; } REFRACTION_ROW;
typedef UINT8 BYTES8 __attribute__((vector_size(8)));
typedef UINT8 BYTES16 __attribute__((vector_size(16)));
typedef UINT16 WORDS8 __attribute__((vector_size(16)));
typedef UINT32 VEC4 __attribute__((vector_size(16)));
typedef struct { UINT64 EpochTicks, TicksPer10ms, LastUs; } CLOCK;
typedef struct { UINT64 Timestamp; UINT32 DrawUs, PresentUs, Pixels; INT32 FocusX; UINT32 Episode; } FRAME_STAT;
typedef struct { UINT32 SizeOfEdid; UINT8 *Edid; } EDID_PROTOCOL;
typedef struct PCI_IO PCI_IO;
typedef EFI_STATUS (EFIAPI *PCI_READ)(PCI_IO *, UINT32, UINT32, UINTN, void *);
struct PCI_IO { void *PollMem, *PollIo, *MemRead, *MemWrite, *IoRead, *IoWrite; PCI_READ PciRead; void *PciWrite; };

typedef struct {
    EFI_SYSTEM_TABLE *System;
    EFI_BOOT_SERVICES *Boot;
    EFI_FILE_PROTOCOL *Root;
    EFI_GRAPHICS_OUTPUT_PROTOCOL *Gop;
    EFI_HANDLE GopHandle;
    EFI_EVENT Timer;
    UINT8 *AssetBytes;
    UINTN AssetLength;
    ASSET Assets[17];
    SURFACE Background, Frame, Saved, Foreground[2], StaticRow[2];
    SURFACE PhaseRow[PAGE_PHASES-1], PhaseForeground[PAGE_PHASES-1];
    SURFACE DefaultPageGlass[PAGE_PHASES+1];
    SURFACE Glass, MiniGlass, Tool, Glyphs[12];
    REFRACTION *Refraction;
    REFRACTION_ROW *RefractionRows;
    RECT Row, ToolRect, MiniRect, CounterRect;
    RECT LastGlass[2];
    UINT32 Scale;
    INT32 OriginX, OriginY;
    UINT32 OriginalMode;
    BOOLEAN ModeChanged, DisplayTouched, CursorChanged, OriginalCursor;
    BOOLEAN Direct;
    UINT32 PixelFormat, Stride;
    UINT64 FrameBufferBase, FrameBufferSize;
    UINT32 NativeW, NativeH, SelectedMode;
    UINT32 PciId;
    BOOLEAN PciKnown;
    CLOCK Clock;
    UINT32 Selection;
    BOOLEAN Tools, Countdown, LastPageMoving;
    INT32 LastCounter;
    UINT64 DeadlineUs, NextFrameStart;
    TBUI_MOTION MainX, ToolsX, MainWeight, ToolWeight, Page;
    BOOLEAN Diagnostic;
    UINT32 StatCount, StatDropped, Episode;
} APP;

/* No CRT. REP copies operate on complete rows, including direct BGRX output. */
void *memcpy(void *destination, const void *source, UINTN n)
{
    void *result = destination;
    UINTN words = n / 8, tail = n & 7;
    __asm__ volatile ("rep movsq" : "+D"(destination), "+S"(source), "+c"(words) : : "memory");
    __asm__ volatile ("rep movsb" : "+D"(destination), "+S"(source), "+c"(tail) : : "memory");
    return result;
}
void *memset(void *destination, int value, UINTN n)
{
    void *result = destination;
    UINT64 byte = (UINT8)value, pattern = byte * 0x0101010101010101ULL;
    UINTN words = n / 8, tail = n & 7;
    __asm__ volatile ("rep stosq" : "+D"(destination), "+c"(words) : "a"(pattern) : "memory");
    __asm__ volatile ("rep stosb" : "+D"(destination), "+c"(tail) : "a"((UINT8)value) : "memory");
    return result;
}
void *memmove(void *destination, const void *source, UINTN n)
{
    UINT8 *d = destination;
    const UINT8 *s = source;
    UINTN i;
    if ((UINTN)d <= (UINTN)s || (UINTN)d - (UINTN)s >= n) return memcpy(d, s, n);
    for (i = n; i; --i) d[i - 1] = s[i - 1];
    return destination;
}

static EFI_GUID loaded_image_guid = {0x5b1b31a1U,0x9562U,0x11d2U,{0x8e,0x3f,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static EFI_GUID file_system_guid = {0x964e5b22U,0x6459U,0x11d2U,{0x8e,0x39,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static EFI_GUID file_info_guid = {0x09576e92U,0x6d3fU,0x11d2U,{0x8e,0x39,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static EFI_GUID gop_guid = {0x9042a9deU,0x23dcU,0x4a38U,{0x96,0xfb,0x7a,0xde,0xd0,0x80,0x51,0x6a}};
static EFI_GUID edid_active_guid = {0xbd8c1056U,0x9f36U,0x44ecU,{0x92,0xa8,0xa6,0x33,0x7f,0x81,0x79,0x86}};
static EFI_GUID edid_discovered_guid = {0x1c0c34f6U,0xd380U,0x41faU,{0xa0,0x49,0x8a,0xd0,0x6c,0x1a,0x66,0xaa}};
static EFI_GUID pci_io_guid = {0x4cf5b200U,0x68b8U,0x4ca5U,{0x9e,0xec,0xb2,0x3e,0x3f,0x50,0x02,0x9a}};
static CHAR16 assets_path[] = u"\\EFI\\TribootLiquid\\assets.bin";
static CHAR16 choice_path[] = u"\\EFI\\TribootLiquid\\choice.env";
static FRAME_STAT diagnostic_frames[DIAG_CAPACITY];

static EFI_STATUS keep_error(EFI_STATUS first, EFI_STATUS next)
{ return EFI_ERROR(first) ? first : (EFI_ERROR(next) ? next : first); }
static UINT32 le32(const UINT8 *p)
{ return (UINT32)p[0] | ((UINT32)p[1] << 8) | ((UINT32)p[2] << 16) | ((UINT32)p[3] << 24); }
static BOOLEAN bytes_equal(const void *a, const void *b, UINTN n)
{
    const UINT8 *x = a, *y = b;
    UINTN i;
    for (i = 0; i < n; ++i) if (x[i] != y[i]) return EFI_FALSE;
    return EFI_TRUE;
}
static INT32 minimum(INT32 x, INT32 y) { return x < y ? x : y; }
static INT32 maximum(INT32 x, INT32 y) { return x > y ? x : y; }
static UINT32 div255(UINT32 x) { return (x + 128U + ((x + 128U) >> 8)) >> 8; }
static INT32 scaled(APP *a, INT32 logical)
{ return (INT32)(((INT64)logical * a->Scale + FP / 2) / FP); }
static INT32 screen_x(APP *a, INT32 logical) { return a->OriginX + scaled(a, logical); }
static INT32 screen_y(APP *a, INT32 logical) { return a->OriginY + scaled(a, logical); }
static RECT logical_rect(APP *a, INT32 x, INT32 y, INT32 w, INT32 h)
{
    RECT r = {screen_x(a,x),screen_y(a,y),scaled(a,w),scaled(a,h)};
    return r;
}
static RECT intersection(RECT a, RECT b)
{
    RECT r;
    r.X = maximum(a.X,b.X); r.Y = maximum(a.Y,b.Y);
    r.W = maximum(0,minimum(a.X+a.W,b.X+b.W)-r.X);
    r.H = maximum(0,minimum(a.Y+a.H,b.Y+b.H)-r.Y);
    return r;
}
static BOOLEAN nonempty(RECT r) { return r.W > 0 && r.H > 0; }
static BOOLEAN equal_rect(RECT a, RECT b)
{ return a.X==b.X && a.Y==b.Y && a.W==b.W && a.H==b.H; }
static void dirty_add(APP *a, DIRTY *d, RECT r)
{
    UINT32 i;
    RECT screen = {0,0,(INT32)a->Frame.Width,(INT32)a->Frame.Height};
    r = intersection(r,screen);
    if (!nonempty(r)) return;
    for (i=0; i<d->Count;) {
        RECT p = d->R[i];
        if (r.X <= p.X+p.W && p.X <= r.X+r.W && r.Y <= p.Y+p.H && p.Y <= r.Y+r.H) {
            INT32 right=maximum(r.X+r.W,p.X+p.W), bottom=maximum(r.Y+r.H,p.Y+p.H);
            r.X=minimum(r.X,p.X); r.Y=minimum(r.Y,p.Y); r.W=right-r.X; r.H=bottom-r.Y;
            d->R[i]=d->R[--d->Count]; i=0;
        } else ++i;
    }
    if (d->Count < 10) d->R[d->Count++]=r;
}

static EFI_STATUS get_file_size(APP *a, EFI_FILE_PROTOCOL *f, UINT64 *size)
{
    EFI_FILE_INFO *info=EFI_NULL;
    UINTN needed=0, capacity;
    EFI_STATUS status, freed;
    if (!f->GetInfo) return EFI_UNSUPPORTED;
    status=f->GetInfo(f,&file_info_guid,&needed,EFI_NULL);
    if (status!=EFI_BUFFER_TOO_SMALL) return EFI_ERROR(status)?status:EFI_COMPROMISED_DATA;
    if (needed<82 || needed>65536) return EFI_COMPROMISED_DATA;
    capacity=needed;
    status=a->Boot->AllocatePool(EFI_LOADER_DATA,capacity,(void **)&info);
    if (EFI_ERROR(status)) return status;
    status=f->GetInfo(f,&file_info_guid,&needed,info);
    if (!EFI_ERROR(status)) {
        if (needed<82 || needed>capacity || info->Size<82 || info->Size>needed ||
            (info->Attribute&EFI_FILE_DIRECTORY)) status=EFI_COMPROMISED_DATA;
        else *size=info->FileSize;
    }
    freed=a->Boot->FreePool(info);
    return keep_error(status,freed);
}
static EFI_STATUS read_exact(EFI_FILE_PROTOCOL *f, UINT8 *destination, UINTN length)
{
    UINTN offset=0, amount;
    EFI_STATUS status;
    if (!f->Read) return EFI_UNSUPPORTED;
    while (offset<length) {
        amount=length-offset; status=f->Read(f,&amount,destination+offset);
        if (EFI_ERROR(status)) return status;
        if (!amount || amount>length-offset) return EFI_DEVICE_ERROR;
        offset+=amount;
    }
    return EFI_SUCCESS;
}
static EFI_STATUS require_eof(EFI_FILE_PROTOCOL *f)
{
    UINT8 extra;
    UINTN amount=1;
    EFI_STATUS status=f->Read(f,&amount,&extra);
    if (EFI_ERROR(status)) return status;
    return !amount?EFI_SUCCESS:EFI_COMPROMISED_DATA;
}
static void cpuid(UINT32 leaf, UINT32 *eax, UINT32 *ebx, UINT32 *ecx, UINT32 *edx)
{
    __asm__ volatile("cpuid" : "=a"(*eax),"=b"(*ebx),"=c"(*ecx),"=d"(*edx) : "a"(leaf),"c"(0));
}
static BOOLEAN qemu_tcg(void)
{
    UINT32 a,b,c,d, vendor[3];
    cpuid(1,&a,&b,&c,&d);
    if (!(c&0x80000000U)) return EFI_FALSE;
    cpuid(0x40000000U,&a,&b,&c,&d);
    vendor[0]=b; vendor[1]=c; vendor[2]=d;
    return bytes_equal(vendor,"TCGTCGTCGTCG",12);
}
static BOOLEAN diagnostic_option(EFI_LOADED_IMAGE_PROTOCOL *loaded)
{
    static const char option[]="TBUI_DIAGNOSTIC";
    const CHAR16 *p=loaded->LoadOptions;
    UINT32 i,j,n=loaded->LoadOptionsSize/2;
    if (!p || loaded->LoadOptionsSize>4096 || (loaded->LoadOptionsSize&1)) return EFI_FALSE;
    for(i=0;i<n && p[i];++i) {
        if (i && p[i-1]!=' ' && p[i-1]!='\t') continue;
        for(j=0;option[j] && i+j<n && p[i+j]==(CHAR16)option[j];++j) { }
        if (!option[j] && (i+j==n || !p[i+j] || p[i+j]==' ' || p[i+j]=='\t')) return EFI_TRUE;
    }
    return EFI_FALSE;
}
static EFI_STATUS open_own_volume(APP *a, EFI_HANDLE image)
{
    EFI_LOADED_IMAGE_PROTOCOL *loaded=EFI_NULL;
    EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *fs=EFI_NULL;
    EFI_STATUS status=a->Boot->HandleProtocol(image,&loaded_image_guid,(void **)&loaded);
    if (EFI_ERROR(status)) return status;
    if (!loaded || !loaded->DeviceHandle) return EFI_NOT_FOUND;
    a->Diagnostic=qemu_tcg() || diagnostic_option(loaded);
    /* Only the image's own DeviceHandle. Never locate an arbitrary filesystem. */
    status=a->Boot->HandleProtocol(loaded->DeviceHandle,&file_system_guid,(void **)&fs);
    if (EFI_ERROR(status)) return status;
    if (!fs || !fs->OpenVolume) return EFI_UNSUPPORTED;
    status=fs->OpenVolume(fs,&a->Root);
    if (!EFI_ERROR(status) && (!a->Root || !a->Root->Open || !a->Root->Close)) return EFI_DEVICE_ERROR;
    return status;
}
static EFI_STATUS validate_assets(APP *a)
{
    static const UINT8 magic[8]={'T','B','U','I','0','0','0','1'};
    UINT32 i,j,id,w,h,offset,length,seen=0;
    const UINT32 table_end=16+10*20;
    if (a->AssetLength<table_end || !bytes_equal(a->AssetBytes,magic,8) ||
        le32(a->AssetBytes+8)!=10 || le32(a->AssetBytes+12)!=a->AssetLength)
        return EFI_COMPROMISED_DATA;
    for(i=0;i<10;++i) {
        const UINT8 *r=a->AssetBytes+16+i*20;
        id=le32(r); w=le32(r+4); h=le32(r+8); offset=le32(r+12); length=le32(r+16);
        if ((UINT64)w*h*4!=length || offset<table_end || offset>a->AssetLength ||
            length>a->AssetLength-offset) return EFI_COMPROMISED_DATA;
        for(j=0;j<i;++j) {
            const UINT8 *p=a->AssetBytes+16+j*20;
            UINT32 po=le32(p+12), pl=le32(p+16);
            if(id==le32(p) || ((UINT64)offset<(UINT64)po+pl && (UINT64)po<(UINT64)offset+length))
                return EFI_COMPROMISED_DATA;
        }
        if(id==1) { if(w!=1280 || h!=800) return EFI_COMPROMISED_DATA; seen|=1; }
        else if(id==2) { if(w!=420 || h!=476) return EFI_COMPROMISED_DATA; seen|=2; }
        else if(id==3) { if(w!=768 || h!=128) return EFI_COMPROMISED_DATA; seen|=4; }
        else if(id>=10 && id<=16) { if(w!=384 || h!=448) return EFI_COMPROMISED_DATA; seen|=1U<<(id-7); }
        else return EFI_COMPROMISED_DATA;
        a->Assets[id].Width=w; a->Assets[id].Height=h;
        a->Assets[id].Pixels=(PIXEL *)(a->AssetBytes+offset);
    }
    return seen==1023?EFI_SUCCESS:EFI_COMPROMISED_DATA;
}
static EFI_STATUS load_assets(APP *a)
{
    EFI_FILE_PROTOCOL *f=EFI_NULL;
    UINT64 length=0;
    EFI_STATUS status=a->Root->Open(a->Root,&f,assets_path,EFI_FILE_MODE_READ,0), closed;
    if(EFI_ERROR(status)) return status;
    if(!f || !f->Close || !f->SetPosition) return EFI_DEVICE_ERROR;
    status=get_file_size(a,f,&length);
    if(!EFI_ERROR(status) && (length<216 || length>ASSET_LIMIT)) status=EFI_BAD_BUFFER_SIZE;
    if(!EFI_ERROR(status)) {
        a->AssetLength=(UINTN)length;
        status=a->Boot->AllocatePool(EFI_LOADER_DATA,a->AssetLength,(void **)&a->AssetBytes);
    }
    if(!EFI_ERROR(status)) status=f->SetPosition(f,0);
    if(!EFI_ERROR(status)) status=read_exact(f,a->AssetBytes,a->AssetLength);
    if(!EFI_ERROR(status)) status=require_eof(f);
    closed=f->Close(f); status=keep_error(status,closed);
    return EFI_ERROR(status)?status:validate_assets(a);
}

static BOOLEAN dimensions_valid(UINT32 w, UINT32 h)
{ return w && h && w<=8192 && h<=8192 && (UINT64)w*h<=SCREEN_PIXEL_LIMIT; }
static EFI_STATUS allocate_surface(APP *a, SURFACE *s, UINT32 w, UINT32 h)
{
    EFI_STATUS status;
    if(!dimensions_valid(w,h)) return EFI_UNSUPPORTED;
    status=a->Boot->AllocatePool(EFI_LOADER_DATA,(UINTN)w*h*4,(void **)&s->Pixels);
    if(!EFI_ERROR(status)) { s->Width=w; s->Height=h; }
    return status;
}
static BOOLEAN valid_gop(EFI_GRAPHICS_OUTPUT_PROTOCOL *g)
{
    return g && g->Blt && g->QueryMode && g->SetMode && g->Mode && g->Mode->Info &&
        g->Mode->SizeOfInfo>=sizeof(EFI_GRAPHICS_OUTPUT_MODE_INFORMATION) &&
        dimensions_valid(g->Mode->Info->HorizontalResolution,g->Mode->Info->VerticalResolution);
}
static EFI_STATUS find_gop(APP *a)
{
    EFI_HANDLE *handles=EFI_NULL;
    EFI_GRAPHICS_OUTPUT_PROTOCOL *g=EFI_NULL;
    EFI_STATUS status;
    UINTN count=0,i;
    status=a->Boot->HandleProtocol(a->System->ConsoleOutHandle,&gop_guid,(void **)&g);
    if(!EFI_ERROR(status) && valid_gop(g)) { a->Gop=g; a->GopHandle=a->System->ConsoleOutHandle; return EFI_SUCCESS; }
    if(!a->Boot->LocateHandleBuffer) return EFI_UNSUPPORTED;
    status=a->Boot->LocateHandleBuffer(BY_PROTOCOL,&gop_guid,EFI_NULL,&count,&handles);
    if(!EFI_ERROR(status) && handles && count && count<=1024) {
        for(i=0;i<count;++i) {
            g=EFI_NULL;
            status=a->Boot->HandleProtocol(handles[i],&gop_guid,(void **)&g);
            if(!EFI_ERROR(status) && valid_gop(g)) { a->Gop=g; a->GopHandle=handles[i]; break; }
        }
        status=a->Gop?EFI_SUCCESS:EFI_NOT_FOUND;
    } else if(!EFI_ERROR(status)) status=EFI_NOT_FOUND;
    if(handles) status=keep_error(status,a->Boot->FreePool(handles));
    return status;
}
static BOOLEAN parse_edid(EDID_PROTOCOL *e, UINT32 *w, UINT32 *h)
{
    static const UINT8 header[8]={0,255,255,255,255,255,255,0};
    UINT32 i,sum=0;
    if(!e || !e->Edid || e->SizeOfEdid<128 || !bytes_equal(e->Edid,header,8)) return EFI_FALSE;
    for(i=0;i<128;++i) sum+=e->Edid[i];
    if(sum&255) return EFI_FALSE;
    for(i=54;i<=108;i+=18) {
        const UINT8 *d=e->Edid+i;
        UINT32 x=(UINT32)d[2]+((UINT32)(d[4]&0xf0)<<4);
        UINT32 y=(UINT32)d[5]+((UINT32)(d[7]&0xf0)<<4);
        if((d[0] || d[1]) && x>=640 && y>=400 && dimensions_valid(x,y)) { *w=x; *h=y; return EFI_TRUE; }
    }
    return EFI_FALSE;
}
static void device_hints(APP *a)
{
    EDID_PROTOCOL *edid=EFI_NULL;
    PCI_IO *pci=EFI_NULL;
    EFI_STATUS status=a->Boot->HandleProtocol(a->GopHandle,&edid_active_guid,(void **)&edid);
    if(EFI_ERROR(status) || !parse_edid(edid,&a->NativeW,&a->NativeH)) {
        edid=EFI_NULL;
        status=a->Boot->HandleProtocol(a->GopHandle,&edid_discovered_guid,(void **)&edid);
        if(!EFI_ERROR(status)) (void)parse_edid(edid,&a->NativeW,&a->NativeH);
    }
    if(!a->NativeW && a->System->ConsoleOutHandle!=a->GopHandle) {
        edid=EFI_NULL;
        status=a->Boot->HandleProtocol(a->System->ConsoleOutHandle,&edid_active_guid,(void **)&edid);
        if(EFI_ERROR(status) || !parse_edid(edid,&a->NativeW,&a->NativeH)) {
            edid=EFI_NULL;
            status=a->Boot->HandleProtocol(a->System->ConsoleOutHandle,&edid_discovered_guid,(void **)&edid);
            if(!EFI_ERROR(status)) (void)parse_edid(edid,&a->NativeW,&a->NativeH);
        }
    }
    /* A PCI identity is meaningful only if exposed by this very GOP handle. */
    status=a->Boot->HandleProtocol(a->GopHandle,&pci_io_guid,(void **)&pci);
    if(!EFI_ERROR(status) && pci && pci->PciRead &&
       !EFI_ERROR(pci->PciRead(pci,2,0,1,&a->PciId)) && (a->PciId&65535U)!=65535U)
        a->PciKnown=EFI_TRUE;
}
static void framebuffer_setup(APP *a)
{
    EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE *m=a->Gop->Mode;
    UINT64 bytes;
    a->PixelFormat=m->Info->PixelFormat; a->Stride=m->Info->PixelsPerScanLine;
    a->FrameBufferBase=m->FrameBufferBase; a->FrameBufferSize=m->FrameBufferSize;
    a->SelectedMode=m->Mode; a->Direct=EFI_FALSE;
    if(a->PixelFormat>1 || a->Stride<m->Info->HorizontalResolution || !a->FrameBufferBase) return;
    bytes=(UINT64)a->Stride*m->Info->VerticalResolution*4;
    if(bytes>a->FrameBufferSize || a->FrameBufferBase>~0ULL-a->FrameBufferSize ||
       a->FrameBufferBase>~0ULL-bytes) return;
    a->Direct=EFI_TRUE;
}
static EFI_STATUS setup_display(APP *a)
{
    UINT32 widths[5]={0,2560,1920,1920,1280}, heights[5]={0,1600,1200,1080,800};
    UINT32 candidates[5]={~0U,~0U,~0U,~0U,~0U};
    UINT32 mode,p,w,h;
    UINTN size;
    EFI_GRAPHICS_OUTPUT_MODE_INFORMATION *info;
    EFI_STATUS status=find_gop(a);
    BOOLEAN selected=EFI_FALSE;
    if(EFI_ERROR(status)) return status;
    a->OriginalMode=a->Gop->Mode->Mode;
    w=a->Gop->Mode->Info->HorizontalResolution; h=a->Gop->Mode->Info->VerticalResolution;
    status=allocate_surface(a,&a->Saved,w,h);
    if(EFI_ERROR(status)) return status;
    status=a->Gop->Blt(a->Gop,a->Saved.Pixels,EFI_BLT_VIDEO_TO_BUFFER,0,0,0,0,w,h,(UINTN)w*4);
    if(EFI_ERROR(status)) return status;
    device_hints(a); widths[0]=a->NativeW; heights[0]=a->NativeH;
    if(!a->Gop->Mode->MaxMode || a->Gop->Mode->MaxMode>1024) return EFI_UNSUPPORTED;
    for(mode=0;mode<a->Gop->Mode->MaxMode;++mode) {
        info=EFI_NULL; size=0;
        status=a->Gop->QueryMode(a->Gop,mode,&size,&info);
        if(!EFI_ERROR(status) && info && size>=sizeof(*info) && info->PixelFormat<=3) {
            for(p=0;p<5;++p) if(widths[p] && info->HorizontalResolution==widths[p] &&
                info->VerticalResolution==heights[p] && candidates[p]==~0U) candidates[p]=mode;
        }
        /* QueryMode buffers are firmware pool allocations, even on odd error paths. */
        if(info) { status=a->Boot->FreePool(info); if(EFI_ERROR(status)) return status; }
    }
    for(p=0;p<5;++p) {
        if(candidates[p]==~0U) continue;
        a->ModeChanged=EFI_TRUE; a->DisplayTouched=EFI_TRUE;
        status=a->Gop->SetMode(a->Gop,candidates[p]);
        if(!EFI_ERROR(status) && valid_gop(a->Gop) &&
           a->Gop->Mode->Info->HorizontalResolution==widths[p] &&
           a->Gop->Mode->Info->VerticalResolution==heights[p]) { selected=EFI_TRUE; break; }
    }
    if(!selected) {
        /* Last-resort current mode permits smaller firmware/QEMU displays. */
        a->ModeChanged=EFI_TRUE; a->DisplayTouched=EFI_TRUE;
        status=a->Gop->SetMode(a->Gop,a->OriginalMode);
        if(EFI_ERROR(status)) return status;
        if(!valid_gop(a->Gop)) return EFI_DEVICE_ERROR;
    }
    w=a->Gop->Mode->Info->HorizontalResolution; h=a->Gop->Mode->Info->VerticalResolution;
    if(w<640 || h<400) return EFI_UNSUPPORTED;
    status=allocate_surface(a,&a->Background,w,h); if(EFI_ERROR(status)) return status;
    status=allocate_surface(a,&a->Frame,w,h); if(EFI_ERROR(status)) return status;
    a->Scale=(UINT32)minimum((INT32)((UINT64)w*FP/1280),(INT32)((UINT64)h*FP/800));
    a->OriginX=((INT32)w-scaled(a,1280))/2; a->OriginY=((INT32)h-scaled(a,800))/2;
    a->Row=logical_rect(a,280,258,720,270);
    a->CounterRect=logical_rect(a,608,710,64,20);
    a->ToolRect.W=scaled(a,32); a->ToolRect.H=scaled(a,37);
    a->ToolRect.X=(INT32)w-scaled(a,60)-a->ToolRect.W/2;
    a->ToolRect.Y=(INT32)h-scaled(a,60)-a->ToolRect.H/2;
    a->MiniRect.W=scaled(a,52); a->MiniRect.H=scaled(a,59);
    a->MiniRect.X=(INT32)w-scaled(a,60)-a->MiniRect.W/2;
    a->MiniRect.Y=(INT32)h-scaled(a,60)-a->MiniRect.H/2;
    framebuffer_setup(a);
    if(a->System->ConOut && a->System->ConOut->Mode && a->System->ConOut->EnableCursor) {
        a->OriginalCursor=a->System->ConOut->Mode->CursorVisible;
        status=a->System->ConOut->EnableCursor(a->System->ConOut,EFI_FALSE);
        a->CursorChanged=!EFI_ERROR(status);
    }
    return EFI_SUCCESS;
}

/* All RGBA sources become BGRA premultiplied exactly once, before resampling. */
static void premultiply_assets(APP *a)
{
    UINT32 id;
    for(id=1;id<=16;++id) if(a->Assets[id].Pixels) {
        UINTN n=(UINTN)a->Assets[id].Width*a->Assets[id].Height,i;
        UINT8 *p=(UINT8 *)a->Assets[id].Pixels;
        for(i=0;i<n;++i,p+=4) {
            UINT32 alpha=p[3]; UINT8 red=p[0],blue=p[2];
            p[0]=(UINT8)div255(blue*alpha); p[1]=(UINT8)div255(p[1]*alpha); p[2]=(UINT8)div255(red*alpha);
        }
    }
}
static PIXEL bilinear(const ASSET *s, UINT32 sx, UINT32 sy, UINT32 sw, UINT32 sh, UINT32 x, UINT32 y)
{
    UINT32 ix=x>>16,iy=y>>16,fx=x&65535,fy=y&65535;
    const UINT8 *p,*q,*r,*t;
    PIXEL out;
    UINT8 *o=(UINT8 *)&out;
    UINT32 channel;
    if(ix>=sw) ix=sw-1;
    if(iy>=sh) iy=sh-1;
    p=(const UINT8 *)(s->Pixels+(UINTN)(sy+iy)*s->Width+sx+ix);
    q=p+(ix+1<sw?4:0); r=p+(iy+1<sh?(UINTN)s->Width*4:0); t=r+(ix+1<sw?4:0);
    for(channel=0;channel<4;++channel) {
        UINT32 upper=(UINT32)p[channel]*(65536-fx)+(UINT32)q[channel]*fx;
        UINT32 lower=(UINT32)r[channel]*(65536-fx)+(UINT32)t[channel]*fx;
        o[channel]=(UINT8)(((UINT64)upper*(65536-fy)+(UINT64)lower*fy+(1ULL<<31))>>32);
    }
    return out;
}
static EFI_STATUS resample(APP *a,SURFACE *out,const ASSET *source,UINT32 sx,UINT32 sy,
                           UINT32 sw,UINT32 sh,UINT32 w,UINT32 h)
{
    UINT32 x,y;
    EFI_STATUS status=allocate_surface(a,out,w,h);
    if(EFI_ERROR(status)) return status;
    for(y=0;y<h;++y) {
        INT64 fy=((INT64)(2ULL*y+1)*sh*32768/(INT64)h)-32768;
        if(fy<0) fy=0;
        for(x=0;x<w;++x) {
            INT64 fx=((INT64)(2ULL*x+1)*sw*32768/(INT64)w)-32768;
            if(fx<0) fx=0;
            out->Pixels[(UINTN)y*w+x]=bilinear(source,sx,sy,sw,sh,(UINT32)fx,(UINT32)fy);
        }
    }
    return EFI_SUCCESS;
}
static void copy_rect(SURFACE *dest,const SURFACE *source,RECT r)
{
    INT32 y;
    for(y=r.Y;y<r.Y+r.H;++y) memcpy(dest->Pixels+(UINTN)y*dest->Width+r.X,
        source->Pixels+(UINTN)y*source->Width+r.X,(UINTN)r.W*4);
}
static void blend_pixel(PIXEL *d,const PIXEL *s,UINT32 opacity)
{
    UINT32 alpha,inverse;
    if(!s->Reserved || !opacity) return;
    if(opacity==255) {
        alpha=s->Reserved; inverse=255-alpha;
        if(alpha==255) { *d=*s; return; }
        d->Blue=(UINT8)(s->Blue+div255((UINT32)d->Blue*inverse));
        d->Green=(UINT8)(s->Green+div255((UINT32)d->Green*inverse));
        d->Red=(UINT8)(s->Red+div255((UINT32)d->Red*inverse));
    } else {
        alpha=div255((UINT32)s->Reserved*opacity); inverse=255-alpha;
        if(!alpha) return;
        d->Blue=(UINT8)(div255((UINT32)s->Blue*opacity)+div255((UINT32)d->Blue*inverse));
        d->Green=(UINT8)(div255((UINT32)s->Green*opacity)+div255((UINT32)d->Green*inverse));
        d->Red=(UINT8)(div255((UINT32)s->Red*opacity)+div255((UINT32)d->Red*inverse));
    }
    d->Reserved=(UINT8)(alpha+div255((UINT32)d->Reserved*inverse));
}
/* SSE2 packed premultiplied source-over. These compiler vectors lower to
 * unpack/pmullw/shift/pack instructions, four BGRA pixels per iteration. */
static WORDS8 low_words(BYTES16 x)
{
    BYTES8 half=__builtin_shufflevector(x,x,0,1,2,3,4,5,6,7);
    return __builtin_convertvector(half,WORDS8);
}
static WORDS8 high_words(BYTES16 x)
{
    BYTES8 half=__builtin_shufflevector(x,x,8,9,10,11,12,13,14,15);
    return __builtin_convertvector(half,WORDS8);
}
static BYTES16 pack_words(WORDS8 lo,WORDS8 hi)
{
    BYTES8 l=__builtin_convertvector(lo,BYTES8),h=__builtin_convertvector(hi,BYTES8);
    return __builtin_shufflevector(l,h,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15);
}
static WORDS8 divide255_words(WORDS8 x)
{
    x+=(UINT16)128;
    return (x+(x>>8))>>8;
}
static BYTES16 over_words(BYTES16 destination,WORDS8 lo,WORDS8 hi)
{
    WORDS8 al=__builtin_shufflevector(lo,lo,3,3,3,3,7,7,7,7);
    WORDS8 ah=__builtin_shufflevector(hi,hi,3,3,3,3,7,7,7,7);
    WORDS8 dl=low_words(destination),dh=high_words(destination);
    lo+=divide255_words(dl*((UINT16)255-al));
    hi+=divide255_words(dh*((UINT16)255-ah));
    return pack_words(lo,hi);
}
static void blend_span(PIXEL *destination,const PIXEL *source,UINTN count,UINT32 opacity)
{
    UINTN i=0;
    for(;i+4<=count;i+=4) {
        VEC4 bits;
        BYTES16 src,dst,result;
        WORDS8 lo,hi;
        __builtin_memcpy(&bits,source+i,16);
        if(!((bits[0]|bits[1]|bits[2]|bits[3])&0xff000000U)) continue;
        if(opacity==255 && ((bits[0]&bits[1]&bits[2]&bits[3])&0xff000000U)==0xff000000U) {
            __builtin_memcpy(destination+i,&bits,16); continue;
        }
        __builtin_memcpy(&src,&bits,16); __builtin_memcpy(&dst,destination+i,16);
        lo=low_words(src); hi=high_words(src);
        if(opacity!=255) { lo=divide255_words(lo*(UINT16)opacity); hi=divide255_words(hi*(UINT16)opacity); }
        result=over_words(dst,lo,hi);
        __builtin_memcpy(destination+i,&result,16);
    }
    for(;i<count;++i) blend_pixel(destination+i,source+i,opacity);
}
static void covered_span(PIXEL *destination,const PIXEL *glass,const PIXEL *front,UINTN count,UINT32 opacity)
{
    UINTN i=0;
    for(;i+4<=count;i+=4) {
        VEC4 gb,fb;
        BYTES16 g,f,d;
        WORDS8 lo,hi;
        __builtin_memcpy(&fb,front+i,16);
        if(((fb[0]&fb[1]&fb[2]&fb[3])&0xff000000U)==0xff000000U) {
            __builtin_memcpy(destination+i,&fb,16); continue;
        }
        __builtin_memcpy(&gb,glass+i,16); __builtin_memcpy(&d,destination+i,16);
        if((gb[0]|gb[1]|gb[2]|gb[3])&0xff000000U) {
            __builtin_memcpy(&g,&gb,16); lo=low_words(g); hi=high_words(g);
            if(opacity!=255) { lo=divide255_words(lo*(UINT16)opacity); hi=divide255_words(hi*(UINT16)opacity); }
            d=over_words(d,lo,hi);
        }
        if((fb[0]|fb[1]|fb[2]|fb[3])&0xff000000U) {
            __builtin_memcpy(&f,&fb,16); d=over_words(d,low_words(f),high_words(f));
        }
        __builtin_memcpy(destination+i,&d,16);
    }
    for(;i<count;++i) { blend_pixel(destination+i,glass+i,opacity); blend_pixel(destination+i,front+i,255); }
}
static void composite(SURFACE *destination,const SURFACE *source,INT32 x,INT32 y,UINT32 opacity,RECT clip)
{
    RECT sr={x,y,(INT32)source->Width,(INT32)source->Height};
    RECT bounds={0,0,(INT32)destination->Width,(INT32)destination->Height};
    RECT r=intersection(intersection(sr,clip),bounds);
    INT32 yy;
    if(!opacity || !nonempty(r)) return;
    for(yy=r.Y;yy<r.Y+r.H;++yy) {
        PIXEL *d=destination->Pixels+(UINTN)yy*destination->Width+r.X;
        const PIXEL *s=source->Pixels+(UINTN)(yy-y)*source->Width+(r.X-x);
        blend_span(d,s,(UINTN)r.W,opacity);
    }
}
static UINT32 integer_sqrt(UINT32 n)
{
    UINT32 result=0,bit=1U<<30;
    while(bit>n) bit>>=2;
    while(bit) {
        if(n>=result+bit) { n-=result+bit; result=(result>>1)+bit; }
        else result>>=1;
        bit>>=2;
    }
    return result;
}
static EFI_STATUS build_refraction(APP *a)
{
    UINT32 x,y,w=a->Glass.Width,h=a->Glass.Height;
    INT32 radius=scaled(a,36),edge=maximum(1,scaled(a,9)),magnitude=maximum(1,scaled(a,4));
    EFI_STATUS status=a->Boot->AllocatePool(EFI_LOADER_DATA,(UINTN)w*h*sizeof(REFRACTION),(void **)&a->Refraction);
    if(EFI_ERROR(status)) return status;
    memset(a->Refraction,0,(UINTN)w*h*sizeof(REFRACTION));
    status=a->Boot->AllocatePool(EFI_LOADER_DATA,(UINTN)h*sizeof(REFRACTION_ROW),(void **)&a->RefractionRows);
    if(EFI_ERROR(status)) return status;
    for(y=0;y<h;++y) {
        a->RefractionRows[y].Begin[0]=a->RefractionRows[y].Begin[1]=w;
        a->RefractionRows[y].End[0]=a->RefractionRows[y].End[1]=0;
    }
    for(y=0;y<h;++y) for(x=0;x<w;++x) {
        INT32 dx=0,dy=0,inside,dist=0;
        INT32 cx=(INT32)x<radius?(INT32)x-radius:((INT32)x>=(INT32)w-radius?(INT32)x-((INT32)w-radius-1):0);
        INT32 cy=(INT32)y<radius?(INT32)y-radius:((INT32)y>=(INT32)h-radius?(INT32)y-((INT32)h-radius-1):0);
        REFRACTION *r=a->Refraction+(UINTN)y*w+x;
        if(cx && cy) { dist=(INT32)integer_sqrt((UINT32)(cx*cx+cy*cy)); inside=radius-dist; }
        else inside=minimum(minimum((INT32)x,(INT32)w-1-(INT32)x),minimum((INT32)y,(INT32)h-1-(INT32)y));
        if(inside<0 || inside>=edge || a->Glass.Pixels[(UINTN)y*w+x].Reserved<12) continue;
        if(dist) { dx=-cx*magnitude*(edge-inside)/(edge*dist); dy=-cy*magnitude*(edge-inside)/(edge*dist); }
        else if((INT32)x<edge) dx=magnitude*(edge-inside)/edge;
        else if((INT32)x>=(INT32)w-edge) dx=-magnitude*(edge-inside)/edge;
        else if((INT32)y<edge) dy=magnitude*(edge-inside)/edge;
        else dy=-magnitude*(edge-inside)/edge;
        r->Offset=dy*(INT32)a->Frame.Width+dx;
        r->Weight=(UINT32)(88*(edge-inside)/edge);
        if(r->Weight) {
            UINT32 half=x<w/2?0:1;
            if(x<a->RefractionRows[y].Begin[half]) a->RefractionRows[y].Begin[half]=x;
            a->RefractionRows[y].End[half]=x+1;
        }
    }
    return EFI_SUCCESS;
}
static EFI_STATUS build_page_caches(APP *a);
static EFI_STATUS build_caches(APP *a)
{
    SURFACE wallpaper={0},tile={0};
    UINT32 x,y,page,i;
    EFI_STATUS status;
    RECT row_bounds={0,0,a->Row.W,a->Row.H};
    premultiply_assets(a);
    status=resample(a,&wallpaper,&a->Assets[1],0,0,1280,800,(UINT32)scaled(a,1280),(UINT32)scaled(a,800));
    if(EFI_ERROR(status)) return status;
    /* Letterbox space repeats the edge of the same uniformly-scaled wallpaper. */
    for(y=0;y<a->Background.Height;++y) {
        INT32 sy=maximum(0,minimum((INT32)wallpaper.Height-1,(INT32)y-a->OriginY));
        for(x=0;x<a->Background.Width;++x) {
            INT32 sx=maximum(0,minimum((INT32)wallpaper.Width-1,(INT32)x-a->OriginX));
            PIXEL p=wallpaper.Pixels[(UINTN)sy*wallpaper.Width+sx];
            p.Reserved=255; a->Background.Pixels[(UINTN)y*a->Background.Width+x]=p;
        }
    }
    status=a->Boot->FreePool(wallpaper.Pixels); if(EFI_ERROR(status)) return status;
    status=resample(a,&a->Glass,&a->Assets[2],0,0,420,476,(UINT32)scaled(a,210),(UINT32)scaled(a,238));
    if(EFI_ERROR(status)) return status;
    status=resample(a,&a->MiniGlass,&a->Assets[2],0,0,420,476,(UINT32)a->MiniRect.W,(UINT32)a->MiniRect.H);
    if(EFI_ERROR(status)) return status;
    status=resample(a,&a->Tool,&a->Assets[13],0,0,384,448,(UINT32)a->ToolRect.W,(UINT32)a->ToolRect.H);
    if(EFI_ERROR(status)) return status;
    for(i=0;i<12;++i) {
        status=resample(a,&a->Glyphs[i],&a->Assets[3],i*64,0,64,64,(UINT32)scaled(a,16),(UINT32)scaled(a,16));
        if(EFI_ERROR(status)) return status;
    }
    for(page=0;page<2;++page) {
        status=allocate_surface(a,&a->Foreground[page],(UINT32)a->Row.W,(UINT32)a->Row.H);
        if(EFI_ERROR(status)) return status;
        memset(a->Foreground[page].Pixels,0,(UINTN)a->Row.W*a->Row.H*4);
        for(i=0;i<3;++i) {
            status=resample(a,&tile,&a->Assets[(page?14:10)+i],0,0,384,448,(UINT32)scaled(a,192),(UINT32)scaled(a,224));
            if(EFI_ERROR(status)) return status;
            composite(&a->Foreground[page],&tile,screen_x(a,304+(INT32)i*240)-a->Row.X,
                screen_y(a,276)-a->Row.Y,255,row_bounds);
            status=a->Boot->FreePool(tile.Pixels); tile.Pixels=EFI_NULL;
            if(EFI_ERROR(status)) return status;
        }
        status=allocate_surface(a,&a->StaticRow[page],(UINT32)a->Row.W,(UINT32)a->Row.H);
        if(EFI_ERROR(status)) return status;
        for(y=0;y<(UINT32)a->Row.H;++y) memcpy(a->StaticRow[page].Pixels+(UINTN)y*a->Row.W,
            a->Background.Pixels+(UINTN)(a->Row.Y+(INT32)y)*a->Background.Width+a->Row.X,(UINTN)a->Row.W*4);
        composite(&a->StaticRow[page],&a->Foreground[page],0,0,255,row_bounds);
    }
    status=build_refraction(a);
    if(EFI_ERROR(status)) return status;
    status=build_page_caches(a);
    if(EFI_ERROR(status)) return status;
    memcpy(a->Frame.Pixels,a->Background.Pixels,(UINTN)a->Frame.Width*a->Frame.Height*4);
    return EFI_SUCCESS;
}

static UINT64 read_tsc(void)
{
    UINT32 lo,hi;
    __asm__ volatile("lfence\n\trdtsc\n\tlfence" : "=a"(lo),"=d"(hi) : : "memory");
    return ((UINT64)hi<<32)|lo;
}
static EFI_STATUS calibrate_clock(APP *a)
{
    UINT64 start,end,delta,best=~0ULL;
    UINT32 i;
    EFI_STATUS status;
    for(i=0;i<3;++i) {
        start=read_tsc(); status=a->Boot->Stall(10000); end=read_tsc();
        if(EFI_ERROR(status)) return status;
        if(end<=start) return EFI_DEVICE_ERROR;
        delta=end-start; if(delta<best) best=delta;
    }
    if(best<10000 || best>10000000000ULL) return EFI_UNSUPPORTED;
    a->Clock.TicksPer10ms=best; a->Clock.EpochTicks=read_tsc(); a->Clock.LastUs=0;
    return EFI_SUCCESS;
}
static UINT64 clock_us(APP *a)
{
    UINT64 ticks=read_tsc(),elapsed,now;
    if(ticks<a->Clock.EpochTicks) return a->Clock.LastUs;
    elapsed=ticks-a->Clock.EpochTicks;
    now=elapsed/a->Clock.TicksPer10ms*10000ULL+(elapsed%a->Clock.TicksPer10ms)*10000ULL/a->Clock.TicksPer10ms;
    if(now<a->Clock.LastUs) now=a->Clock.LastUs;
    a->Clock.LastUs=now; return now;
}
static RECT glass_rect(APP *a,TBUI_MOTION *motion)
{
    RECT r;
    r.X=a->OriginX+(INT32)((motion->Current*a->Scale+FP*FP/2)/(FP*FP))-scaled(a,105);
    r.Y=screen_y(a,274); r.W=(INT32)a->Glass.Width; r.H=(INT32)a->Glass.Height;
    return r;
}
static void sample_motion(APP *a,UINT64 now)
{
    (void)tbui_motion_sample(&a->MainX,now); (void)tbui_motion_sample(&a->ToolsX,now);
    (void)tbui_motion_sample(&a->MainWeight,now); (void)tbui_motion_sample(&a->ToolWeight,now);
    (void)tbui_motion_sample(&a->Page,now);
}
static BOOLEAN moving(APP *a)
{ return a->MainX.Active || a->ToolsX.Active || a->MainWeight.Active || a->ToolWeight.Active || a->Page.Active; }
static void background_outside_row(APP *a,RECT clip)
{
    RECT row=intersection(a->Row,clip),r;
    if(!nonempty(row)) { copy_rect(&a->Frame,&a->Background,clip); return; }
    r=(RECT){clip.X,clip.Y,clip.W,row.Y-clip.Y};
    if(nonempty(r)) copy_rect(&a->Frame,&a->Background,r);
    r=(RECT){clip.X,row.Y+row.H,clip.W,clip.Y+clip.H-row.Y-row.H};
    if(nonempty(r)) copy_rect(&a->Frame,&a->Background,r);
    r=(RECT){clip.X,row.Y,row.X-clip.X,row.H};
    if(nonempty(r)) copy_rect(&a->Frame,&a->Background,r);
    r=(RECT){row.X+row.W,row.Y,clip.X+clip.W-row.X-row.W,row.H};
    if(nonempty(r)) copy_rect(&a->Frame,&a->Background,r);
}
static void cached_row_except(APP *a,const SURFACE *source,RECT clip,DIRTY *holes)
{
    RECT r=intersection(a->Row,clip);
    INT32 y;
    if(holes->Count==2 && holes->R[0].X>holes->R[1].X) {
        RECT swap=holes->R[0]; holes->R[0]=holes->R[1]; holes->R[1]=swap;
    }
    for(y=r.Y;y<r.Y+r.H;++y) {
        UINT32 i;
        INT32 left=r.X,right=r.X+r.W;
        for(i=0;i<holes->Count;++i) {
            RECT hole=holes->R[i];
            INT32 begin,end;
            if(y<hole.Y || y>=hole.Y+hole.H) continue;
            begin=maximum(left,hole.X); end=minimum(right,hole.X+hole.W);
            if(begin>=end) continue;
            if(begin>left) memcpy(a->Frame.Pixels+(UINTN)y*a->Frame.Width+left,
                source->Pixels+(UINTN)(y-a->Row.Y)*a->Row.W+left-a->Row.X,(UINTN)(begin-left)*4);
            left=end;
        }
        if(left<right) memcpy(a->Frame.Pixels+(UINTN)y*a->Frame.Width+left,
            source->Pixels+(UINTN)(y-a->Row.Y)*a->Row.W+left-a->Row.X,(UINTN)(right-left)*4);
    }
}
static void draw_glass(APP *a,RECT location,UINT32 opacity,RECT clip,const SURFACE *front)
{
    RECT r=intersection(location,clip);
    INT32 x,y,margin=maximum(1,scaled(a,4));
    if(!opacity || !nonempty(r)) return;
    /* The LUT's largest dx/dy is margin. Guard the entire location once so
     * every background sample remains in-bounds without per-pixel clamping. */
    if(location.X<margin || location.Y<margin ||
       location.X+location.W+margin>(INT32)a->Frame.Width ||
       location.Y+location.H+margin>(INT32)a->Frame.Height) return;
    for(y=r.Y;y<r.Y+r.H;++y) {
        const REFRACTION_ROW *row=&a->RefractionRows[y-location.Y];
        UINT32 half;
        /* Sparse startup bounds skip the entire clear interior of the glass.
         * Only the two possible rim intervals are inspected on each row. */
        for(half=0;half<2;++half) {
            INT32 begin=maximum(r.X-location.X,(INT32)row->Begin[half]);
            INT32 end=minimum(r.X+r.W-location.X,(INT32)row->End[half]);
            UINTN index=(UINTN)y*a->Frame.Width+location.X+begin;
            UINTN source=(UINTN)(y-location.Y)*a->Glass.Width+begin;
            for(x=begin;x<end;++x,++index,++source) {
                PIXEL *d=a->Frame.Pixels+index;
                const REFRACTION *ref=a->Refraction+source;
                if(ref->Weight) {
                    UINT32 weight=opacity==255?ref->Weight:div255(ref->Weight*opacity);
                    const PIXEL *s=a->Background.Pixels+(INT64)index+ref->Offset;
                    d->Blue=(UINT8)div255((UINT32)s->Blue*weight+(UINT32)d->Blue*(255-weight));
                    d->Green=(UINT8)div255((UINT32)s->Green*weight+(UINT32)d->Green*(255-weight));
                    d->Red=(UINT8)div255((UINT32)s->Red*weight+(UINT32)d->Red*(255-weight));
                }
            }
        }
        /* Refraction touches the thin cached rim. The overlay itself is a
         * contiguous SSE2 span, including transparent and opaque fast paths. */
        if(front) covered_span(a->Frame.Pixels+(UINTN)y*a->Frame.Width+r.X,
            a->Glass.Pixels+(UINTN)(y-location.Y)*a->Glass.Width+r.X-location.X,
            front->Pixels+(UINTN)(y-a->Row.Y)*a->Row.W+r.X-a->Row.X,(UINTN)r.W,opacity);
        else blend_span(a->Frame.Pixels+(UINTN)y*a->Frame.Width+r.X,
            a->Glass.Pixels+(UINTN)(y-location.Y)*a->Glass.Width+r.X-location.X,(UINTN)r.W,opacity);
    }
}
static PIXEL mix_pixel(PIXEL first,PIXEL second,UINT32 opacity)
{
    PIXEL p;
    p.Blue=(UINT8)div255((UINT32)first.Blue*(255-opacity)+(UINT32)second.Blue*opacity);
    p.Green=(UINT8)div255((UINT32)first.Green*(255-opacity)+(UINT32)second.Green*opacity);
    p.Red=(UINT8)div255((UINT32)first.Red*(255-opacity)+(UINT32)second.Red*opacity);
    p.Reserved=(UINT8)div255((UINT32)first.Reserved*(255-opacity)+(UINT32)second.Reserved*opacity);
    return p;
}
static void mix_span(PIXEL *destination,const PIXEL *first,const PIXEL *second,
                     UINTN count,UINT32 opacity,BOOLEAN over)
{
    UINTN i=0;
    for(;i+4<=count;i+=4) {
        BYTES16 x,y,z,d;
        WORDS8 lo,hi;
        __builtin_memcpy(&x,first+i,16); __builtin_memcpy(&y,second+i,16);
        lo=divide255_words(low_words(x)*(UINT16)(255-opacity)+low_words(y)*(UINT16)opacity);
        hi=divide255_words(high_words(x)*(UINT16)(255-opacity)+high_words(y)*(UINT16)opacity);
        if(over) {
            if(!(lo[3]|lo[7]|hi[3]|hi[7])) continue;
            __builtin_memcpy(&d,destination+i,16); z=over_words(d,lo,hi);
        } else z=pack_words(lo,hi);
        __builtin_memcpy(destination+i,&z,16);
    }
    for(;i<count;++i) {
        PIXEL p=mix_pixel(first[i],second[i],opacity);
        if(over) blend_pixel(destination+i,&p,255); else destination[i]=p;
    }
}
static const SURFACE *phase_surface(APP *a,UINT32 phase,BOOLEAN foreground);
static EFI_STATUS build_page_caches(APP *a)
{
    UINT32 phase,y;
    UINTN pixels=(UINTN)a->Row.W*a->Row.H;
    RECT location={screen_x(a,400)-scaled(a,105),screen_y(a,274),(INT32)a->Glass.Width,(INT32)a->Glass.Height};
    EFI_STATUS status;
    for(phase=1;phase<PAGE_PHASES;++phase) {
        UINT32 opacity=(phase*255+PAGE_PHASES/2)/PAGE_PHASES;
        SURFACE *row=&a->PhaseRow[phase-1],*front=&a->PhaseForeground[phase-1];
        status=allocate_surface(a,row,(UINT32)a->Row.W,(UINT32)a->Row.H);
        if(EFI_ERROR(status)) return status;
        status=allocate_surface(a,front,(UINT32)a->Row.W,(UINT32)a->Row.H);
        if(EFI_ERROR(status)) return status;
        /* This arithmetic runs at startup, never during an input animation. */
        mix_span(row->Pixels,a->StaticRow[0].Pixels,a->StaticRow[1].Pixels,pixels,opacity,EFI_FALSE);
        mix_span(front->Pixels,a->Foreground[0].Pixels,a->Foreground[1].Pixels,pixels,opacity,EFI_FALSE);
    }
    /* The ordinary page path has its main glass hidden and rescue focus at400.
     * Cache only that final glass-sized patch, not another 17 full page rows. */
    for(phase=0;phase<=PAGE_PHASES;++phase) {
        UINT32 opacity=(phase*255+PAGE_PHASES/2)/PAGE_PHASES;
        SURFACE *patch=&a->DefaultPageGlass[phase];
        const SURFACE *front=phase_surface(a,phase,EFI_TRUE);
        status=allocate_surface(a,patch,a->Glass.Width,a->Glass.Height);
        if(EFI_ERROR(status)) return status;
        copy_rect(&a->Frame,&a->Background,location);
        if(opacity) draw_glass(a,location,opacity,location,front);
        else composite(&a->Frame,front,a->Row.X,a->Row.Y,255,location);
        for(y=0;y<patch->Height;++y) memcpy(patch->Pixels+(UINTN)y*patch->Width,
            a->Frame.Pixels+(UINTN)(location.Y+(INT32)y)*a->Frame.Width+location.X,(UINTN)patch->Width*4);
    }
    return EFI_SUCCESS;
}
static const SURFACE *phase_surface(APP *a,UINT32 phase,BOOLEAN foreground)
{
    if(phase==0 || phase==PAGE_PHASES) return foreground?&a->Foreground[phase/PAGE_PHASES]:&a->StaticRow[phase/PAGE_PHASES];
    return foreground?&a->PhaseForeground[phase-1]:&a->PhaseRow[phase-1];
}
static void draw_region(APP *a,RECT clip)
{
    UINT32 page=(UINT32)(a->Page.Current*255/FP),main_weight=(UINT32)(a->MainWeight.Current*255/FP);
    UINT32 mini_weight=div255((UINT32)(a->ToolWeight.Current*255/FP)*(255-page));
    RECT main=glass_rect(a,&a->MainX),tools=glass_rect(a,&a->ToolsX),r;
    /* Restore wallpaper only outside the row. Inside it, copy each static
     * pixel at most once and exclude live-glass holes from the opaque copy. */
    background_outside_row(a,clip);
    if(a->Page.Active || (page && page<255)) {
        DIRTY overlay={0};
        UINT32 i,weight=div255(main_weight*(255-page));
        UINT32 phase=(UINT32)((a->Page.Current*PAGE_PHASES+FP/2)/FP);
        const SURFACE *front=phase_surface(a,phase,EFI_TRUE);
        /* A settled default rescue focus can use the fully composited patch.
         * Continuous retargets and overlapping main-glass fades use live draw. */
        if(main_weight==0 && !a->ToolsX.Active && a->ToolsX.Current==400*FP) {
            const SURFACE *patch=&a->DefaultPageGlass[phase];
            INT32 y;
            r=intersection(tools,clip);
            dirty_add(a,&overlay,r);
            cached_row_except(a,phase_surface(a,phase,EFI_FALSE),clip,&overlay);
            for(y=r.Y;y<r.Y+r.H;++y) memcpy(a->Frame.Pixels+(UINTN)y*a->Frame.Width+r.X,
                patch->Pixels+(UINTN)(y-tools.Y)*patch->Width+r.X-tools.X,(UINTN)r.W*4);
            goto tool_overlay;
        }
        /* Time-driven phase choice; every row is already composited at startup.
         * At runtime the whole row is only a REP copy. The same-phase foreground
         * is blended just over a live glass, preserving its crisp logo/text. */
        if(weight) dirty_add(a,&overlay,intersection(main,clip));
        if(page) dirty_add(a,&overlay,intersection(tools,clip));
        cached_row_except(a,phase_surface(a,phase,EFI_FALSE),clip,&overlay);
        for(i=0;i<overlay.Count;++i) {
            RECT area=overlay.R[i];
            copy_rect(&a->Frame,&a->Background,area);
            if(!weight || !page) draw_glass(a,weight?main:tools,weight?weight:page,area,front);
            else {
                draw_glass(a,main,weight,area,EFI_NULL); draw_glass(a,tools,page,area,EFI_NULL);
                composite(&a->Frame,front,a->Row.X,a->Row.Y,255,area);
            }
        }
    } else {
        UINT32 active=page==255?1:0,weight=active?255:main_weight;
        RECT glass=active?tools:main;
        DIRTY overlay={0};
        r=intersection(glass,clip);
        if(weight) dirty_add(a,&overlay,r);
        cached_row_except(a,&a->StaticRow[active],clip,&overlay);
        if(weight && nonempty(r)) {
            copy_rect(&a->Frame,&a->Background,r);
            /* Glass and crisp foreground share a single SSE2 writeback. */
            draw_glass(a,glass,weight,r,&a->Foreground[active]);
        }
    }
tool_overlay:
    composite(&a->Frame,&a->MiniGlass,a->MiniRect.X,a->MiniRect.Y,mini_weight,clip);
    composite(&a->Frame,&a->Tool,a->ToolRect.X,a->ToolRect.Y,255-page,clip);
}
static void draw_counter(APP *a,INT32 seconds,RECT clip)
{
    INT32 start=screen_x(a,616),y=screen_y(a,712);
    if(seconds<0) return;
    composite(&a->Frame,&a->Glyphs[(UINT32)seconds/10],start,y,220,clip);
    composite(&a->Frame,&a->Glyphs[(UINT32)seconds%10],start+scaled(a,16),y,220,clip);
    composite(&a->Frame,&a->Glyphs[10],start+scaled(a,32),y,190,clip);
}

static void copy_rgbx(UINT32 *destination,const UINT32 *source,UINTN count)
{
    UINTN i=0;
    /* SSE2 channel swap, unaligned load/store through compiler vector helpers. */
    for(;i+4<=count;i+=4) {
        VEC4 v;
        __builtin_memcpy(&v,source+i,16);
        v=(v&0xff00ff00U)|((v&0x00ff0000U)>>16)|((v&0x000000ffU)<<16);
        __builtin_memcpy(destination+i,&v,16);
    }
    for(;i<count;++i) {
        UINT32 p=source[i]; destination[i]=(p&0xff00ff00U)|((p&0xff0000U)>>16)|((p&255U)<<16);
    }
}
static EFI_STATUS present_region(APP *a,RECT r)
{
    INT32 y;
    if(!nonempty(r) || r.X<0 || r.Y<0 || (UINT64)(UINT32)r.X+(UINT32)r.W>a->Frame.Width ||
       (UINT64)(UINT32)r.Y+(UINT32)r.H>a->Frame.Height) return EFI_INVALID_PARAMETER;
    a->DisplayTouched=EFI_TRUE;
    if(a->Direct) {
        for(y=r.Y;y<r.Y+r.H;++y) {
            UINT32 *dest=(UINT32 *)(UINTN)a->FrameBufferBase+(UINTN)y*a->Stride+r.X;
            const UINT32 *source=(const UINT32 *)a->Frame.Pixels+(UINTN)y*a->Frame.Width+r.X;
            if(a->PixelFormat==1) memcpy(dest,source,(UINTN)r.W*4);
            else copy_rgbx(dest,source,(UINTN)r.W);
        }
        __asm__ volatile("sfence" : : : "memory");
        return EFI_SUCCESS;
    }
    return a->Gop->Blt(a->Gop,a->Frame.Pixels,EFI_BLT_BUFFER_TO_VIDEO,r.X,r.Y,r.X,r.Y,r.W,r.H,(UINTN)a->Frame.Width*4);
}
static EFI_STATUS render_frame(APP *a,DIRTY *dirty,INT32 seconds,BOOLEAN animation)
{
    UINT32 i,pixels=0;
    UINT64 start,draw_end,end;
    EFI_STATUS status=EFI_SUCCESS;
    if(!dirty->Count) return status;
    start=clock_us(a);
    a->NextFrameStart=start>~0ULL-FRAME_INTERVAL_US?~0ULL:start+FRAME_INTERVAL_US;
    for(i=0;i<dirty->Count;++i) { draw_region(a,dirty->R[i]); draw_counter(a,seconds,dirty->R[i]); }
    draw_end=clock_us(a);
    for(i=0;i<dirty->Count;++i) {
        pixels+=(UINT32)dirty->R[i].W*(UINT32)dirty->R[i].H;
        status=present_region(a,dirty->R[i]); if(EFI_ERROR(status)) break;
    }
    end=clock_us(a);
    if(a->Diagnostic && animation) {
        if(a->StatCount<DIAG_CAPACITY) {
            FRAME_STAT *s=diagnostic_frames+a->StatCount++;
            s->Timestamp=start; s->DrawUs=(UINT32)(draw_end-start); s->PresentUs=(UINT32)(end-draw_end); s->Pixels=pixels;
            s->FocusX=a->Tools?(glass_rect(a,&a->ToolsX).X+(INT32)a->Glass.Width/2):
                (a->Selection==3?a->MiniRect.X+a->MiniRect.W/2:glass_rect(a,&a->MainX).X+(INT32)a->Glass.Width/2);
            s->Episode=a->Episode;
        } else ++a->StatDropped;
    }
    return status;
}
static void target_selection(APP *a,UINT64 now)
{
    if(a->Tools) tbui_motion_retarget(&a->ToolsX,(400+(INT64)a->Selection*240)*FP,now);
    else {
        if(a->Selection<3) tbui_motion_retarget(&a->MainX,(400+(INT64)a->Selection*240)*FP,now);
        tbui_motion_retarget(&a->MainWeight,a->Selection<3?FP:0,now);
        tbui_motion_retarget(&a->ToolWeight,a->Selection==3?FP:0,now);
    }
}
static void change_page(APP *a,BOOLEAN tools,UINT64 now)
{
    /* Reset an invisible old rescue focus; never snap an in-flight reversal. */
    if(tools && !a->Page.Active && a->Page.Current==0) tbui_motion_init(&a->ToolsX,400*FP);
    a->Tools=tools; a->Selection=tools?0:3;
    target_selection(a,now); tbui_motion_retarget(&a->Page,tools?FP:0,now);
}
static const char *selection_value(APP *a)
{
    static const char *main_values[3]={"windows","macos","ubuntu"};
    static const char *tools_values[3]={"install","safe","firmware"};
    return a->Tools?tools_values[a->Selection]:main_values[a->Selection];
}
static EFI_STATUS wait_active_frame(APP *a)
{
    UINT32 batch=0,i;
    EFI_STATUS status;
    /* Exit against elapsed time, never the number of PAUSE instructions:
     * instruction throughput varies widely across physical x86 processors. */
    while(clock_us(a)<a->NextFrameStart) {
        if((batch++&31U)==0U && a->Boot->CheckEvent) {
            status=a->Boot->CheckEvent(a->System->ConIn->WaitForKey);
            if(status==EFI_SUCCESS) return EFI_SUCCESS;
            if(EFI_ERROR(status) && status!=EFI_NOT_READY) return status;
            status=a->Boot->CheckEvent(a->Timer);
            if(EFI_ERROR(status) && status!=EFI_NOT_READY) return status;
        }
        for(i=0;i<32;++i) __asm__ volatile("pause" : : : "memory");
    }
    return EFI_SUCCESS;
}
static EFI_STATUS run_picker(APP *a,const char **choice)
{
    EFI_INPUT_KEY key;
    EFI_EVENT events[2];
    UINTN event_index;
    EFI_STATUS status;
    UINT64 now;
    INT32 seconds;
    BOOLEAN got_key,was_moving,old_page_moving;
    DIRTY dirty={0};
    RECT full={0,0,(INT32)a->Frame.Width,(INT32)a->Frame.Height};
    tbui_motion_init(&a->MainX,400*FP); tbui_motion_init(&a->ToolsX,400*FP);
    tbui_motion_init(&a->MainWeight,FP); tbui_motion_init(&a->ToolWeight,0); tbui_motion_init(&a->Page,0);
    a->Selection=0; a->Tools=EFI_FALSE; a->Countdown=EFI_TRUE;
    a->LastCounter=TRIBOOT_TIMEOUT_SECONDS; now=clock_us(a);
    a->DeadlineUs=now+(UINT64)TRIBOOT_TIMEOUT_SECONDS*1000000;
    dirty_add(a,&dirty,full); status=render_frame(a,&dirty,a->LastCounter,EFI_FALSE);
    if(EFI_ERROR(status)) return status;
    a->LastGlass[0]=glass_rect(a,&a->MainX); a->LastGlass[1]=glass_rect(a,&a->ToolsX);
    events[0]=a->System->ConIn->WaitForKey; events[1]=a->Timer;
    for(;;) {
        dirty.Count=0; now=clock_us(a); was_moving=moving(a); old_page_moving=a->Page.Active;
        status=a->System->ConIn->ReadKeyStroke(a->System->ConIn,&key); got_key=status==EFI_SUCCESS;
        if(EFI_ERROR(status) && status!=EFI_NOT_READY) return status;
        if(got_key) {
            UINT32 count=a->Tools?3:4;
            /* Any input, including unrelated Unicode, cancels auto-boot. */
            a->Countdown=EFI_FALSE;
            if(key.ScanCode>=1 && key.ScanCode<=4) {
                if(key.ScanCode==1 || key.ScanCode==4) a->Selection=a->Selection? a->Selection-1:count-1;
                else a->Selection=a->Selection+1==count?0:a->Selection+1;
                target_selection(a,now);
            } else if(key.UnicodeChar==9) {
                if(a->Tools) change_page(a,EFI_FALSE,now);
                else { a->Selection=3; target_selection(a,now); }
            } else if(key.ScanCode==23 || key.UnicodeChar==27) {
                if(!a->Tools) return EFI_ABORTED;
                change_page(a,EFI_FALSE,now);
            } else if(key.UnicodeChar==13 || key.UnicodeChar==10) {
                if(!a->Tools && a->Selection==3) change_page(a,EFI_TRUE,now);
                else { *choice=selection_value(a); return EFI_SUCCESS; }
            }
        }
        if(!was_moving && moving(a)) ++a->Episode;
        sample_motion(a,now);
        if(a->Countdown && now>=a->DeadlineUs) { *choice="windows"; return EFI_SUCCESS; }
        seconds=a->Countdown?(INT32)((a->DeadlineUs-now+999999)/1000000):-1;
        if(old_page_moving || a->Page.Active || a->LastPageMoving) {
            dirty_add(a,&dirty,a->Row); dirty_add(a,&dirty,a->MiniRect);
        } else if(was_moving || moving(a)) {
            RECT main=glass_rect(a,&a->MainX),tools=glass_rect(a,&a->ToolsX);
            if(!a->Tools) { dirty_add(a,&dirty,a->LastGlass[0]); dirty_add(a,&dirty,main); dirty_add(a,&dirty,a->MiniRect); }
            else { dirty_add(a,&dirty,a->LastGlass[1]); dirty_add(a,&dirty,tools); }
        }
        /* Final position is drawn even if sampling just completed its curve. */
        if(!equal_rect(a->LastGlass[0],glass_rect(a,&a->MainX)) && !a->Tools) {
            dirty_add(a,&dirty,a->LastGlass[0]); dirty_add(a,&dirty,glass_rect(a,&a->MainX));
        }
        if(!equal_rect(a->LastGlass[1],glass_rect(a,&a->ToolsX)) && a->Tools) {
            dirty_add(a,&dirty,a->LastGlass[1]); dirty_add(a,&dirty,glass_rect(a,&a->ToolsX));
        }
        if(seconds!=a->LastCounter) dirty_add(a,&dirty,a->CounterRect);
        status=render_frame(a,&dirty,seconds,was_moving || moving(a) || old_page_moving || a->LastPageMoving);
        if(EFI_ERROR(status)) return status;
        a->LastCounter=seconds; a->LastPageMoving=a->Page.Active;
        a->LastGlass[0]=glass_rect(a,&a->MainX); a->LastGlass[1]=glass_rect(a,&a->ToolsX);
        /* A consumed key is not permission to render a redundant immediate
         * frame. New queued input can still interrupt this deadline wait. */
        if(moving(a)) {
            status=wait_active_frame(a);
            if(EFI_ERROR(status)) return status;
        } else if(!got_key) {
            status=a->Boot->WaitForEvent(2,events,&event_index);
            if(EFI_ERROR(status)) return status;
            if(event_index>1) return EFI_DEVICE_ERROR;
        }
    }
}

static EFI_STATUS write_choice(APP *a,const char *choice)
{
    static const char prefix[]="# GRUB Environment Block\ntriboot_choice=";
    UINT8 expected[1024],verified[1024];
    UINTN i,position=0,amount;
    UINT64 length=0;
    EFI_FILE_PROTOCOL *f=EFI_NULL;
    EFI_STATUS status,closed;
    memset(expected,'#',sizeof(expected));
    for(i=0;prefix[i];++i) expected[position++]=(UINT8)prefix[i];
    for(i=0;choice[i];++i) {
        if(position>=sizeof(expected)-1) return EFI_INVALID_PARAMETER;
        expected[position++]=(UINT8)choice[i];
    }
    expected[position]='\n';
    /* Never CREATE, delete, resize, traverse volumes, or load an OS. */
    status=a->Root->Open(a->Root,&f,choice_path,EFI_FILE_MODE_READ|EFI_FILE_MODE_WRITE,0);
    if(EFI_ERROR(status)) return status;
    if(!f || !f->Close) return EFI_DEVICE_ERROR;
    status=get_file_size(a,f,&length);
    if(!EFI_ERROR(status) && length!=sizeof(expected)) status=EFI_BAD_BUFFER_SIZE;
    if(!EFI_ERROR(status) && (!f->Write || !f->SetPosition || !f->Flush)) status=EFI_UNSUPPORTED;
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

static void out8(UINT16 port,UINT8 value) { __asm__ volatile("outb %0,%1" : : "a"(value),"Nd"(port)); }
static UINT8 in8(UINT16 port) { UINT8 v; __asm__ volatile("inb %1,%0" : "=a"(v) : "Nd"(port)); return v; }
static BOOLEAN serial_put(char c)
{
    UINT32 timeout=100000;
    while(timeout-- && !(in8(0x3fd)&0x20)) { }
    if(!(in8(0x3fd)&0x20)) return EFI_FALSE;
    out8(0x3f8,(UINT8)c); return EFI_TRUE;
}
static void serial_text(const char *s) { while(*s) { if(!serial_put(*s++)) return; } }
static void serial_number(UINT64 n)
{
    char b[24]; UINT32 i=0;
    do { b[i++]=(char)('0'+n%10); n/=10; } while(n);
    while(i) if(!serial_put(b[--i])) return;
}
static void serial_field(UINT64 n) { serial_put(' '); serial_number(n); }
static void dump_diagnostics(APP *a,EFI_STATUS status)
{
    UINT32 i;
    if(!a->Diagnostic) return; /* NO port I/O on ordinary physical execution. */
    out8(0x3f9,0); out8(0x3fb,0x80); out8(0x3f8,1); out8(0x3f9,0);
    out8(0x3fb,3); out8(0x3fa,0xc7); out8(0x3fc,3);
    serial_text("TBUI_MODE"); serial_field(a->Frame.Width); serial_field(a->Frame.Height);
    serial_field(a->PixelFormat); serial_field(a->Stride); serial_field(a->FrameBufferSize); serial_field(a->Direct); serial_text("\r\n");
    serial_text("TBUI_GOP"); serial_field(a->OriginalMode); serial_field(a->SelectedMode); serial_text("\r\n");
    serial_text("TBUI_EDID"); serial_field(a->NativeW); serial_field(a->NativeH); serial_text("\r\n");
    serial_text("TBUI_PCI");
    if(a->PciKnown) { serial_field(a->PciId&65535); serial_field(a->PciId>>16); }
    else serial_text(" unknown");
    serial_text("\r\n");
    for(i=0;i<a->StatCount;++i) {
        FRAME_STAT *s=diagnostic_frames+i;
        serial_text("TBUI_FRAME"); serial_field(s->Timestamp); serial_field(s->DrawUs); serial_field(s->PresentUs);
        serial_field(s->Pixels); serial_field((UINT32)s->FocusX); serial_field(s->Episode); serial_text("\r\n");
    }
    serial_text("TBUI_STATS"); serial_field((UINT64)a->StatCount+a->StatDropped); serial_field(a->StatDropped); serial_text("\r\n");
    serial_text("TBUI_EXIT"); serial_field(status); serial_text("\r\n");
}
static EFI_STATUS free_surface(APP *a,SURFACE *s,EFI_STATUS status)
{ return s->Pixels?keep_error(status,a->Boot->FreePool(s->Pixels)):status; }
static EFI_STATUS cleanup(APP *a,EFI_STATUS status)
{
    EFI_STATUS result;
    UINT32 i;
    if(a->Timer) {
        status=keep_error(status,a->Boot->SetTimer(a->Timer,TIMER_CANCEL,0));
        status=keep_error(status,a->Boot->CloseEvent(a->Timer));
    }
    if(a->ModeChanged) status=keep_error(status,a->Gop->SetMode(a->Gop,a->OriginalMode));
    if(a->DisplayTouched && a->Saved.Pixels && a->Gop->Mode && a->Gop->Mode->Info &&
       a->Gop->Mode->Info->HorizontalResolution==a->Saved.Width && a->Gop->Mode->Info->VerticalResolution==a->Saved.Height) {
        result=a->Gop->Blt(a->Gop,a->Saved.Pixels,EFI_BLT_BUFFER_TO_VIDEO,0,0,0,0,a->Saved.Width,a->Saved.Height,(UINTN)a->Saved.Width*4);
        status=keep_error(status,result);
    }
    if(a->CursorChanged) status=keep_error(status,a->System->ConOut->EnableCursor(a->System->ConOut,a->OriginalCursor));
    if(a->Root) status=keep_error(status,a->Root->Close(a->Root));
    for(i=0;i<2;++i) { status=free_surface(a,&a->Foreground[i],status); status=free_surface(a,&a->StaticRow[i],status); }
    for(i=0;i<PAGE_PHASES-1;++i) { status=free_surface(a,&a->PhaseRow[i],status); status=free_surface(a,&a->PhaseForeground[i],status); }
    for(i=0;i<=PAGE_PHASES;++i) status=free_surface(a,&a->DefaultPageGlass[i],status);
    for(i=0;i<12;++i) status=free_surface(a,&a->Glyphs[i],status);
    status=free_surface(a,&a->Glass,status); status=free_surface(a,&a->MiniGlass,status); status=free_surface(a,&a->Tool,status);
    status=free_surface(a,&a->Background,status); status=free_surface(a,&a->Frame,status); status=free_surface(a,&a->Saved,status);
    if(a->Refraction) status=keep_error(status,a->Boot->FreePool(a->Refraction));
    if(a->RefractionRows) status=keep_error(status,a->Boot->FreePool(a->RefractionRows));
    if(a->AssetBytes) status=keep_error(status,a->Boot->FreePool(a->AssetBytes));
    dump_diagnostics(a,status);
    return status;
}
UINT64 EFIAPI efi_main(EFI_HANDLE image,EFI_SYSTEM_TABLE *system)
{
    static APP app;
    EFI_STATUS status;
    const char *choice=EFI_NULL;
    memset(&app,0,sizeof(app));
    if(!system || system->Hdr.Signature!=EFI_SYSTEM_TABLE_SIGNATURE || system->Hdr.HeaderSize<sizeof(EFI_SYSTEM_TABLE) ||
       !system->BootServices || system->BootServices->Hdr.Signature!=EFI_BOOT_SERVICES_SIGNATURE ||
       system->BootServices->Hdr.HeaderSize<TBUI_OFFSETOF(EFI_BOOT_SERVICES,LocateProtocol)+sizeof(void *) ||
       !system->ConIn || !system->ConIn->ReadKeyStroke || !system->ConIn->WaitForKey) return EFI_INVALID_PARAMETER;
    app.System=system; app.Boot=system->BootServices;
    if(!app.Boot->AllocatePool || !app.Boot->FreePool || !app.Boot->HandleProtocol || !app.Boot->LocateHandleBuffer ||
       !app.Boot->CreateEvent || !app.Boot->SetTimer || !app.Boot->CloseEvent || !app.Boot->WaitForEvent || !app.Boot->Stall)
        return EFI_UNSUPPORTED;
    status=open_own_volume(&app,image);
    if(!EFI_ERROR(status)) status=load_assets(&app);
    if(!EFI_ERROR(status)) status=setup_display(&app);
    if(!EFI_ERROR(status)) status=build_caches(&app);
    if(!EFI_ERROR(status)) status=calibrate_clock(&app);
    if(!EFI_ERROR(status)) status=app.Boot->CreateEvent(EVT_TIMER,TPL_APPLICATION,EFI_NULL,EFI_NULL,&app.Timer);
    if(!EFI_ERROR(status)) status=app.Boot->SetTimer(app.Timer,TIMER_PERIODIC,80000ULL);
    if(!EFI_ERROR(status)) status=run_picker(&app,&choice);
    if(!EFI_ERROR(status)) status=choice?write_choice(&app,choice):EFI_ABORTED;
    return cleanup(&app,status);
}
UINT64 EFIAPI EfiMain(EFI_HANDLE image,EFI_SYSTEM_TABLE *system) { return efi_main(image,system); }
