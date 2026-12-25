/* TriBoot Ring -- freestanding x86_64 UEFI picker, never an OS loader.
 * Only the existing, same-image-device TribootSnap/choice.env can be written.
 * Assets: exact TBUI0001/10-record RGBA8 protocol. All animation uses RAM caches.
 */
#include "efi_min.h"
#include "motion.h"
#include "snap.h"
#include "choice_env.h"
#include "ui_zh.h"
#include "ui_text.h"

#ifndef TRIBOOT_TIMEOUT_SECONDS
#define TRIBOOT_TIMEOUT_SECONDS 15
#endif
_Static_assert(TRIBOOT_TIMEOUT_SECONDS >= 1 && TRIBOOT_TIMEOUT_SECONDS <= 99,
               "Countdown fits the supplied font atlas");
#define ASSET_LIMIT (16U * 1024U * 1024U)
#define SCREEN_PIXEL_LIMIT (16ULL * 1024ULL * 1024ULL)
#define DIAG_CAPACITY 8192U
#ifndef TRIBOOT_SCREEN_DIAGNOSTICS
#define TRIBOOT_SCREEN_DIAGNOSTICS 0
#endif
#if TRIBOOT_SCREEN_DIAGNOSTICS
#define SCREEN_DEBUG_SCAN_CODE 12U /* UEFI F2 */
#endif
/* A 60 Hz budget avoids racing the firmware upload path at 120 Hz. */
#define FRAME_INTERVAL_US 16667ULL
#define FP TBUI_FP_ONE
#define BY_PROTOCOL 2U
#define CAROUSEL_SPACING 240
#define CAROUSEL_PERIOD (5 * CAROUSEL_SPACING) /* main-page period; tools page is dynamic */
#define SIDE_OPACITY 128U
#define CENTER_OPACITY 255U
#define EDGE_FADE 120
#define MAIN_TILE_COUNT 5U
#define TOOLS_TILE_COUNT 3U
#define MAX_TILE_COUNT MAIN_TILE_COUNT
#define TINT_LEVELS 32U
#define SNAP_SHAPES 49U

typedef EFI_GRAPHICS_OUTPUT_BLT_PIXEL PIXEL;
typedef struct { PIXEL *Pixels; UINT32 Width, Height; } SURFACE;
typedef struct { UINT32 Width, Height; PIXEL *Pixels; } ASSET;
typedef struct { INT32 X, Y, W, H; } RECT;
#define DIRTY_INLINE 128U
typedef struct { RECT R[DIRTY_INLINE]; UINT32 Count; RECT *Extra; UINT32 ExtraCapacity; } DIRTY;
typedef struct { INT32 Left, Right; } TILE_ROW;
typedef UINT8 BYTES8 __attribute__((vector_size(8)));
typedef UINT8 BYTES16 __attribute__((vector_size(16)));
typedef UINT16 WORDS8 __attribute__((vector_size(16)));
typedef UINT32 VEC4 __attribute__((vector_size(16)));
typedef struct { UINT64 EpochTicks, TicksPer10ms, LastUs; } CLOCK;
typedef struct { UINT64 Timestamp; UINT32 DrawUs, PresentUs, Pixels; INT32 FocusX; UINT32 Episode, CarouselIndex; } FRAME_STAT;
typedef struct { UINT32 SizeOfEdid; UINT8 *Edid; } EDID_PROTOCOL;
typedef struct PCI_IO PCI_IO;
typedef EFI_STATUS (EFIAPI *PCI_READ)(PCI_IO *, UINT32, UINT32, UINTN, void *);
typedef EFI_STATUS (EFIAPI *PCI_GET_LOCATION)(PCI_IO *, UINTN *, UINTN *, UINTN *, UINTN *);
struct PCI_IO {
    void *PollMem, *PollIo, *MemRead, *MemWrite, *IoRead, *IoWrite;
    PCI_READ PciRead; void *PciWrite;
    void *CopyMem, *Map, *Unmap, *AllocateBuffer, *FreeBuffer, *Flush;
    PCI_GET_LOCATION GetLocation;
};

typedef struct {
    EFI_SYSTEM_TABLE *System;
    EFI_BOOT_SERVICES *Boot;
    EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *ConInEx;
    EFI_EVENT KeyWait;
    EFI_FILE_PROTOCOL *Root;
    EFI_GRAPHICS_OUTPUT_PROTOCOL *Gop;
    EFI_HANDLE GopHandle;
    EFI_EVENT Timer;
    UINT8 *AssetBytes;
    UINTN AssetLength;
    ASSET Assets[17];
    SURFACE Background, Frame, Saved;
    SURFACE CarouselTile[2][MAX_TILE_COUNT];
    SURFACE Tint[2][MAX_TILE_COUNT][TINT_LEVELS];
    TILE_ROW *TileRows[2][MAX_TILE_COUNT];
    SURFACE Glass, MiniGlass, Tool, Glyphs[10], Status[TBUI_STATUS_COUNT];
    SURFACE Labels[TBUI_LABEL_COUNT];
#if TRIBOOT_SCREEN_DIAGNOSTICS
    SURFACE DebugText[TBUI_DEBUG_COUNT];
#endif
    SURFACE SnapShape[SNAP_SHAPES];
    TBUI_SNAP Snap;
    RECT SnapBounds;
    UINT64 CacheBytes, OwnedBytes, PeakOwnedBytes, CacheBuildUs, StartupUs, FirstPresentUs;
    UINT64 StartupTicks, CacheBuildStartTicks, CacheBuildEndTicks;
    void *OwnedPools[1024];
    UINTN OwnedSizes[1024];
    BOOLEAN LastTools, NeedsRedraw, NeedsFooterRedraw;
    RECT Row, CircleBand, LabelBand, MotionRect, RingRect, ToolRect, MiniRect, CounterRect;
    DIRTY PendingDirty;
    EFI_STATUS DirtyStatus;
    DIRTY LastVisual;
    RECT TileBounds[2][MAX_TILE_COUNT][2];
    BOOLEAN PendingAnimation;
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
    UINT32 Selection, DefaultSelection;
    BOOLEAN Tools, Countdown, DefaultSaved;
    UINT32 Notice; /* 0 default, 1 saved, 2 unconfirmed, 3 OS-only */
    INT32 LastCounter;
    UINT64 DeadlineUs, NextFrameStart;
    TBUI_MOTION MainX, ToolsX, ToolWeight;
    BOOLEAN Diagnostic;
    UINT32 StatCount, StatDropped, Episode;
#if TRIBOOT_SCREEN_DIAGNOSTICS
    BOOLEAN ScreenDebug, DebugRedraw, PendingStatsExcluded;
    BOOLEAN ProbeDone, ProbePciKnown, ProbeLocationKnown;
    UINT32 ProbePciId, ProbeClassRevision, ProbeAssociation;
    UINTN ProbeSegment, ProbeBus, ProbeDevice, ProbeFunction;
    EFI_STATUS ProbeStatus;
    UINT32 AnimationFrames, LastRects, MaxRects, LastPixels;
    UINT64 DrawTotalUs, PresentTotalUs, MaxDrawUs, MaxPresentUs;
    UINT64 LastDrawUs, LastPresentUs;
#endif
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
static EFI_GUID simple_text_input_ex_guid = {0xdd9e7534U,0x7762U,0x4698U,{0x8c,0x14,0xf5,0x85,0x17,0xa6,0x25,0xaa}};
static CHAR16 assets_path[] = u"\\EFI\\TribootSnap\\assets.bin";
static CHAR16 choice_path[] = u"\\EFI\\TribootSnap\\choice.env";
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
/* Account exactly the pools explicitly owned by this image. QueryMode pools
 * are returned by firmware and are freed normally without entering this table. */
static EFI_STATUS app_allocate(APP *a,UINTN bytes,void **out)
{
    UINT32 i;
    EFI_STATUS status;
    for(i=0;i<1024;++i) if(!a->OwnedPools[i]) break;
    if(i==1024) return EFI_OUT_OF_RESOURCES;
    status=a->Boot->AllocatePool(EFI_LOADER_DATA,bytes,out);
    if(!EFI_ERROR(status)) {
        a->OwnedPools[i]=*out; a->OwnedSizes[i]=bytes; a->OwnedBytes+=bytes;
        if(a->OwnedBytes>a->PeakOwnedBytes) a->PeakOwnedBytes=a->OwnedBytes;
    }
    return status;
}
static EFI_STATUS app_free(APP *a,void *pool)
{
    EFI_STATUS status=a->Boot->FreePool(pool);
    UINT32 i;
    if(!EFI_ERROR(status)) for(i=0;i<1024;++i) if(a->OwnedPools[i]==pool) {
        a->OwnedBytes-=a->OwnedSizes[i]; a->OwnedPools[i]=EFI_NULL; a->OwnedSizes[i]=0;
        break;
    }
    return status;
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
/* An exact union of disjoint rectangles. Never bridge a clean gap with a hull. */
static RECT dirty_at(const DIRTY *d,UINT32 i)
{ return i<DIRTY_INLINE?d->R[i]:d->Extra[i-DIRTY_INLINE]; }
static void dirty_set(DIRTY *d,UINT32 i,RECT r)
{ if(i<DIRTY_INLINE)d->R[i]=r;else d->Extra[i-DIRTY_INLINE]=r; }
static BOOLEAN dirty_append(APP *a,DIRTY *d,RECT r)
{
    if(d->Count>=DIRTY_INLINE+d->ExtraCapacity) {
        UINT32 cap=d->ExtraCapacity?d->ExtraCapacity*2:DIRTY_INLINE;
        RECT *more=EFI_NULL;
        if(cap<d->ExtraCapacity || cap>65536 || !a->Boot || !a->Boot->AllocatePool) {
            a->DirtyStatus=EFI_OUT_OF_RESOURCES;return EFI_FALSE;
        }
        a->DirtyStatus=app_allocate(a,(UINTN)cap*sizeof(RECT),(void **)&more);
        if(EFI_ERROR(a->DirtyStatus))return EFI_FALSE;
        if(d->Extra) {
            memcpy(more,d->Extra,(UINTN)d->ExtraCapacity*sizeof(RECT));
            a->DirtyStatus=app_free(a,d->Extra);
            if(EFI_ERROR(a->DirtyStatus))return EFI_FALSE;
        }
        d->Extra=more;d->ExtraCapacity=cap;
    }
    dirty_set(d,d->Count++,r);return EFI_TRUE;
}
static void dirty_subtract(APP *a,DIRTY *d,RECT r,UINT32 first,UINT32 existing)
{
    UINT32 i;
    if(!nonempty(r) || EFI_ERROR(a->DirtyStatus))return;
    for(i=first;i<existing;++i) {
        RECT overlap=intersection(r,dirty_at(d,i));
        if(nonempty(overlap)) {
            dirty_subtract(a,d,(RECT){r.X,r.Y,r.W,overlap.Y-r.Y},i+1,existing);
            dirty_subtract(a,d,(RECT){r.X,overlap.Y+overlap.H,r.W,r.Y+r.H-overlap.Y-overlap.H},i+1,existing);
            dirty_subtract(a,d,(RECT){r.X,overlap.Y,overlap.X-r.X,overlap.H},i+1,existing);
            dirty_subtract(a,d,(RECT){overlap.X+overlap.W,overlap.Y,r.X+r.W-overlap.X-overlap.W,overlap.H},i+1,existing);
            return;
        }
    }
    (void)dirty_append(a,d,r);
}
static void dirty_add(APP *a,DIRTY *d,RECT r)
{
    INT64 left=r.X,top=r.Y,right=left+r.W,bottom=top+r.H;
    UINT32 i,j;
    if(r.W<=0 || r.H<=0 || EFI_ERROR(a->DirtyStatus))return;
    if(left<0)left=0;if(top<0)top=0;
    if(right>a->Frame.Width)right=a->Frame.Width;if(bottom>a->Frame.Height)bottom=a->Frame.Height;
    if(right<=left || bottom<=top)return;
    r=(RECT){(INT32)left,(INT32)top,(INT32)(right-left),(INT32)(bottom-top)};
    dirty_subtract(a,d,r,0,d->Count);
    /* Only exact, gap-free rectangles sharing a whole edge may coalesce. */
    for(i=0;i<d->Count;++i)for(j=i+1;j<d->Count;) {
        RECT x=dirty_at(d,i),y=dirty_at(d,j);BOOLEAN merge=EFI_FALSE;
        if(x.X==y.X && x.W==y.W && (x.Y+x.H==y.Y || y.Y+y.H==x.Y)) {
            x.Y=minimum(x.Y,y.Y);x.H+=y.H;merge=EFI_TRUE;
        } else if(x.Y==y.Y && x.H==y.H && (x.X+x.W==y.X || y.X+y.W==x.X)) {
            x.X=minimum(x.X,y.X);x.W+=y.W;merge=EFI_TRUE;
        }
        if(merge) {dirty_set(d,i,x);dirty_set(d,j,dirty_at(d,--d->Count));i=0;j=1;}
        else ++j;
    }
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
    status=app_allocate(a,capacity,(void **)&info);
    if (EFI_ERROR(status)) return status;
    status=f->GetInfo(f,&file_info_guid,&needed,info);
    if (!EFI_ERROR(status)) {
        if (needed<82 || needed>capacity || info->Size<82 || info->Size>needed ||
            (info->Attribute&EFI_FILE_DIRECTORY)) status=EFI_COMPROMISED_DATA;
        else *size=info->FileSize;
    }
    freed=app_free(a,info);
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
static EFI_STATUS read_default_choice(APP *a)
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
        else if(id==2) { if(w!=360 || h!=512) return EFI_COMPROMISED_DATA; seen|=2; }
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
        status=app_allocate(a,a->AssetLength,(void **)&a->AssetBytes);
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
    status=app_allocate(a,(UINTN)w*h*4,(void **)&s->Pixels);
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
    if(handles) status=keep_error(status,app_free(a,handles));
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
#include "gop_probe.h"
static BOOLEAN framebuffer_usable(const APP *a)
{
    const EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE *m;
    UINT64 required,rows;
    if(!a->Gop || !(m=a->Gop->Mode) || !m->Info || m->SizeOfInfo<sizeof(*m->Info))return EFI_FALSE;
    if(a->PixelFormat!=1 || m->Info->PixelFormat!=1 || !a->FrameBufferBase ||
       a->FrameBufferBase<4096 || (a->FrameBufferBase&3) || a->Stride<a->Frame.Width ||
       !dimensions_valid(a->Frame.Width,a->Frame.Height))return EFI_FALSE;
    if(m->Mode!=a->SelectedMode || m->FrameBufferBase!=a->FrameBufferBase ||
       m->FrameBufferSize!=a->FrameBufferSize || m->Info->PixelsPerScanLine!=a->Stride ||
       m->Info->HorizontalResolution!=a->Frame.Width || m->Info->VerticalResolution!=a->Frame.Height)return EFI_FALSE;
    rows=(UINT64)(a->Frame.Height-1)*a->Stride;
    if(rows>(~0ULL/4)-a->Frame.Width)return EFI_FALSE;
    required=(rows+a->Frame.Width)*4;
    if(a->FrameBufferSize<required || a->FrameBufferSize>~0ULL-a->FrameBufferBase)return EFI_FALSE;
    return required<=~0ULL-a->FrameBufferBase;
}
static void framebuffer_setup(APP *a)
{
    EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE *m=a->Gop->Mode;
    a->PixelFormat=m->Info->PixelFormat;a->Stride=m->Info->PixelsPerScanLine;
    a->FrameBufferBase=m->FrameBufferBase;a->FrameBufferSize=m->FrameBufferSize;
    a->SelectedMode=m->Mode;a->Direct=framebuffer_usable(a);
}
static EFI_STATUS setup_display(APP *a)
{
    /* Prefer the attached display's native timing, without resetting an
     * already active mode or blanking it before a redundant SetMode. */
    UINT32 widths[5]={0,2560,1920,1920,1280}, heights[5]={0,1600,1200,1080,800};
    UINT32 candidates[5]={~0U,~0U,~0U,~0U,~0U};
    UINT32 mode,p,w,h; UINTN size;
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
        if(!EFI_ERROR(status) && info && size>=sizeof(*info) && info->PixelFormat<=3)
            for(p=0;p<5;++p) if(widths[p] && info->HorizontalResolution==widths[p] &&
                info->VerticalResolution==heights[p] &&
                (candidates[p]==~0U || mode==a->OriginalMode)) candidates[p]=mode;
        if(info) { status=app_free(a,info); if(EFI_ERROR(status)) return status; }
    }
    for(p=0;p<5;++p) {
        UINT32 prior;
        BOOLEAN duplicate=EFI_FALSE;
        if(candidates[p]==~0U) continue;
        for(prior=0;prior<p;++prior) if(candidates[prior]==candidates[p]) {
            duplicate=EFI_TRUE; break;
        }
        if(duplicate) continue;
        if(a->Gop->Mode->Mode!=candidates[p]) {
            a->ModeChanged=EFI_TRUE; a->DisplayTouched=EFI_TRUE;
            status=a->Gop->SetMode(a->Gop,candidates[p]);
            if(EFI_ERROR(status)) continue;
        }
        if(valid_gop(a->Gop) && a->Gop->Mode->Info->HorizontalResolution==widths[p] &&
           a->Gop->Mode->Info->VerticalResolution==heights[p]) { selected=EFI_TRUE; break; }
    }
    if(!selected && (!valid_gop(a->Gop) || a->Gop->Mode->Mode!=a->OriginalMode)) {
        a->ModeChanged=EFI_TRUE; a->DisplayTouched=EFI_TRUE;
        status=a->Gop->SetMode(a->Gop,a->OriginalMode);
        if(EFI_ERROR(status)) return status;
        if(!valid_gop(a->Gop)) return EFI_DEVICE_ERROR;
    }
    a->ModeChanged=a->Gop->Mode->Mode!=a->OriginalMode;
    w=a->Gop->Mode->Info->HorizontalResolution; h=a->Gop->Mode->Info->VerticalResolution;
    if(w<640 || h<400) return EFI_UNSUPPORTED;
    status=allocate_surface(a,&a->Background,w,h); if(EFI_ERROR(status)) return status;
    status=allocate_surface(a,&a->Frame,w,h); if(EFI_ERROR(status)) return status;
    a->Scale=(UINT32)minimum((INT32)((UINT64)w*FP/1280),(INT32)((UINT64)h*FP/800));
    a->OriginX=((INT32)w-scaled(a,1280))/2; a->OriginY=((INT32)h-scaled(a,800))/2;
    /* Full non-clipping envelope: fade copies reach |dx|<360 and each tile extends96px; keep 1px rounding margin. */
    a->Row=logical_rect(a,183,275,914,226);
    a->RingRect=logical_rect(a,550,270,180,256);
    a->SnapBounds=logical_rect(a,508,248,264,224);
    a->MotionRect=a->Row;
    {
        INT32 right=maximum(a->MotionRect.X+a->MotionRect.W,a->SnapBounds.X+a->SnapBounds.W);
        INT32 bottom=maximum(a->MotionRect.Y+a->MotionRect.H,a->SnapBounds.Y+a->SnapBounds.H);
        a->MotionRect.X=minimum(a->MotionRect.X,a->SnapBounds.X);
        a->MotionRect.Y=minimum(a->MotionRect.Y,a->SnapBounds.Y);
        a->MotionRect.W=right-a->MotionRect.X; a->MotionRect.H=bottom-a->MotionRect.Y;
    }
    /* Covers the compact countdown caption, digits, and Chinese unit. */
    a->CounterRect=logical_rect(a,560,690,160,30);
    a->ToolRect.W=scaled(a,32); a->ToolRect.H=scaled(a,37);
    a->ToolRect.X=(INT32)w-scaled(a,60)-a->ToolRect.W/2;
    a->ToolRect.Y=(INT32)h-scaled(a,60)-a->ToolRect.H/2;
    a->MiniRect.W=scaled(a,52); a->MiniRect.H=scaled(a,74);
    a->MiniRect.X=a->ToolRect.X+a->ToolRect.W/2-scaled(a,26);
    a->MiniRect.Y=a->ToolRect.Y+scaled(a,14)-scaled(a,26);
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
/* Anchor the scaled source circle at the same physical carousel centre. */
static INT32 tile_anchor_x(const SURFACE *tile) { return (INT32)((tile->Width+1U)/2U); }
static INT32 tile_anchor_y(const SURFACE *tile) { return (INT32)(((UINT64)tile->Height*168U+224U)/448U); }
/* Startup alpha bounds are exact after scaling, one sparse span per row.
 * Empty tile margins never enter the runtime SSE2 loop. */
static EFI_STATUS index_tile_rows(APP *a,UINT32 page,UINT32 index)
{
    SURFACE *tile=&a->CarouselTile[page][index];
    TILE_ROW *rows=EFI_NULL;
    UINT32 x,y;
    EFI_STATUS status=app_allocate(a,(UINTN)tile->Height*sizeof(TILE_ROW),(void **)&rows);
    if(EFI_ERROR(status)) return status;
    a->TileRows[page][index]=rows;
    a->CacheBytes+=(UINTN)tile->Height*sizeof(TILE_ROW);
    a->TileBounds[page][index][0]=(RECT){(INT32)tile->Width,(INT32)tile->Height,0,0};
    a->TileBounds[page][index][1]=a->TileBounds[page][index][0];
    for(y=0;y<tile->Height;++y) {
        INT32 left=(INT32)tile->Width,right=0;
        for(x=0;x<tile->Width;++x) if(tile->Pixels[(UINTN)y*tile->Width+x].Reserved) {
            if((INT32)x<left) left=(INT32)x;
            right=(INT32)x+1;
        }
        rows[y].Left=left; rows[y].Right=right;
        if(right>left) {
            RECT *tight=&a->TileBounds[page][index][(INT32)y<scaled(a,150)?0:1];
            if(!tight->H)*tight=(RECT){left,(INT32)y,right-left,1};
            else {
                INT32 rightmost=maximum(tight->X+tight->W,right);
                tight->X=minimum(tight->X,left);tight->W=rightmost-tight->X;
                tight->H=(INT32)y-tight->Y+1;
            }
            RECT *band=(INT32)y<scaled(a,150)?&a->CircleBand:&a->LabelBand;
            INT32 top=screen_y(a,360)-tile_anchor_y(tile)+(INT32)y;
            if(!band->H) { band->Y=top; band->H=1; }
            else {
                INT32 bottom=maximum(band->Y+band->H,top+1);
                band->Y=minimum(band->Y,top); band->H=bottom-band->Y;
            }
        }
    }
    return EFI_SUCCESS;
}
static void composite_tile(APP *a,UINT32 page,UINT32 index,UINT32 level,INT32 x,INT32 y,UINT32 opacity,RECT clip)
{
    const SURFACE *tile=&a->Tint[page][index][level];
    const TILE_ROW *rows=a->TileRows[page][index];
    RECT sr={x,y,(INT32)tile->Width,(INT32)tile->Height};
    RECT bounds={0,0,(INT32)a->Frame.Width,(INT32)a->Frame.Height};
    RECT r=intersection(intersection(sr,clip),bounds);
    INT32 yy;
    if(!opacity || !nonempty(r)) return;
    for(yy=r.Y;yy<r.Y+r.H;++yy) {
        const TILE_ROW *row=rows+yy-y;
        INT32 left=maximum(r.X,x+row->Left),right=minimum(r.X+r.W,x+row->Right);
        if(right>left) blend_span(a->Frame.Pixels+(UINTN)yy*a->Frame.Width+left,
            tile->Pixels+(UINTN)(yy-y)*tile->Width+left-x,(UINTN)(right-left),opacity);
    }
}
/* Tiles are premultiplied/resampled once. Runtime position and brightness use the actual continuous Q16.16 motion, never a cached phase index. */
static UINT32 tint_level(INT64 dx)
{
    INT64 distance=dx<0?-dx:dx;
    INT64 range=(INT64)CAROUSEL_SPACING*FP;
    if(distance>=range) return 0;
    return (UINT32)((31*(range-distance)+range/2)/range);
}
static UINT32 edge_opacity(INT64 dx)
{
    INT64 distance=dx<0?-dx:dx;
    INT64 edge=(INT64)CAROUSEL_SPACING*FP;
    INT64 fade=(INT64)EDGE_FADE*FP;
    INT64 remain;
    if(distance<=edge) return 255;
    remain=edge+fade-distance;
    return remain>0?(UINT32)(remain*255/fade):0;
}
static UINT32 page_tile_count(const APP *a)
{ return a->Tools?TOOLS_TILE_COUNT:MAIN_TILE_COUNT; }
static INT64 page_period(const APP *a)
{ return (INT64)page_tile_count(a)*CAROUSEL_SPACING*FP; }
static INT64 periodic(const APP *a,INT64 value)
{
    INT64 period=page_period(a);
    value%=period; if(value<0) value+=period;
    return value;
}
static UINT64 read_tsc(void);
static EFI_STATUS build_tints(APP *a,UINT32 page,UINT32 index)
{
    SURFACE *source=&a->CarouselTile[page][index];
    UINTN count=(UINTN)source->Width*source->Height,p;
    UINT32 level;
    EFI_STATUS status;
    for(level=0;level<TINT_LEVELS;++level) {
        SURFACE *tint=&a->Tint[page][index][level];
        UINT32 factor=SIDE_OPACITY+(UINT32)((255U-SIDE_OPACITY)*level+15U)/31U;
        status=allocate_surface(a,tint,source->Width,source->Height);
        if(EFI_ERROR(status)) return status;
        a->CacheBytes+=count*4;
        for(p=0;p<count;++p) {
            PIXEL v=source->Pixels[p];
            v.Blue=(UINT8)div255((UINT32)v.Blue*factor);
            v.Green=(UINT8)div255((UINT32)v.Green*factor);
            v.Red=(UINT8)div255((UINT32)v.Red*factor);
            tint->Pixels[p]=v; /* source alpha is unchanged */
        }
    }
    return EFI_SUCCESS;
}
/* Decode trusted bounded RLE masks once, then reuse scaled premultiplied surfaces. */
static EFI_STATUS build_mask_surface(APP *a,const TBUI_STATUS_MASK *mask,SURFACE *out,PIXEL color)
{
    SURFACE raw={0}; ASSET source;
    UINTN pixels=(UINTN)mask->Width*mask->Height,position=0;
    UINT32 run; EFI_STATUS status=allocate_surface(a,&raw,mask->Width,mask->Height);
    if(EFI_ERROR(status)) return status;
    if(mask->RunBytes&1U) status=EFI_COMPROMISED_DATA;
    for(run=0;!EFI_ERROR(status) && run<mask->RunBytes;run+=2) {
        UINT32 count=mask->Runs[run],alpha=mask->Runs[run+1],j; PIXEL value;
        if(!count || count>pixels-position) { status=EFI_COMPROMISED_DATA; break; }
        value.Blue=(UINT8)div255((UINT32)color.Blue*alpha);
        value.Green=(UINT8)div255((UINT32)color.Green*alpha);
        value.Red=(UINT8)div255((UINT32)color.Red*alpha);
        value.Reserved=(UINT8)alpha;
        for(j=0;j<count;++j) raw.Pixels[position++]=value;
    }
    if(!EFI_ERROR(status) && position!=pixels) status=EFI_COMPROMISED_DATA;
    source=(ASSET){raw.Width,raw.Height,raw.Pixels};
    if(!EFI_ERROR(status)) status=resample(a,out,&source,0,0,raw.Width,raw.Height,
        (UINT32)scaled(a,(INT32)raw.Width/2),(UINT32)scaled(a,(INT32)raw.Height/2));
    status=keep_error(status,app_free(a,raw.Pixels));
    if(!EFI_ERROR(status)) a->CacheBytes+=(UINTN)out->Width*out->Height*4;
    return status;
}
static EFI_STATUS build_status_cache(APP *a)
{
    UINT32 i;
    for(i=0;i<TBUI_STATUS_COUNT;++i) {
        PIXEL color=i<3?(PIXEL){177,174,167,255}:
            (i<6?(PIXEL){154,221,161,255}:(PIXEL){122,176,241,255});
        EFI_STATUS status=build_mask_surface(a,&tbui_status[i],&a->Status[i],color);
        if(EFI_ERROR(status)) return status;
    }
    return EFI_SUCCESS;
}
static EFI_STATUS build_label_cache(APP *a)
{
    UINT32 i;
    const PIXEL color={198,207,222,255};
    for(i=0;i<TBUI_LABEL_COUNT;++i) {
        EFI_STATUS status=build_mask_surface(a,&tbui_label[i],&a->Labels[i],i==8?(PIXEL){190,194,200,255}:color);
        if(EFI_ERROR(status)) return status;
    }
    return EFI_SUCCESS;
}

#if TRIBOOT_SCREEN_DIAGNOSTICS
static EFI_STATUS build_debug_cache(APP *a)
{
    UINT32 i;
    const PIXEL color={226,231,238,255};
    for(i=0;i<TBUI_DEBUG_COUNT;++i) {
        EFI_STATUS status=build_mask_surface(a,&tbui_debug[i],&a->DebugText[i],color);
        if(EFI_ERROR(status)) return status;
    }
    return EFI_SUCCESS;
}
#endif

/* Replace the embedded label only. Brand logos and their original artwork remain. */
static void label_tile(APP *a,SURFACE *tile,UINT32 label)
{
    INT32 x,y,top=maximum(0,scaled(a,157)),bottom=minimum((INT32)tile->Height,scaled(a,191));
    RECT full={0,0,(INT32)tile->Width,(INT32)tile->Height};
    const SURFACE *text=&a->Labels[label];
    for(y=top;y<bottom;++y) for(x=0;x<(INT32)tile->Width;++x)
        tile->Pixels[(UINTN)y*tile->Width+x]=(PIXEL){0,0,0,0};
    composite(tile,text,((INT32)tile->Width-(INT32)text->Width)/2,scaled(a,164),255,full);
}
static EFI_STATUS build_caches(APP *a)
{
    static const UINT32 tile_assets[2][MAX_TILE_COUNT]={{10,11,12,16,13},{14,15,16,0,0}};
    SURFACE wallpaper={0};
    UINT32 x,y,page,i;
    EFI_STATUS status;

    a->CacheBuildStartTicks=read_tsc();
    premultiply_assets(a);
    status=resample(a,&wallpaper,&a->Assets[1],0,0,1280,800,(UINT32)scaled(a,1280),(UINT32)scaled(a,800));
    if(EFI_ERROR(status)) return status;
    for(y=0;y<a->Background.Height;++y) {
        INT32 sy=maximum(0,minimum((INT32)wallpaper.Height-1,(INT32)y-a->OriginY));
        for(x=0;x<a->Background.Width;++x) {
            INT32 sx=maximum(0,minimum((INT32)wallpaper.Width-1,(INT32)x-a->OriginX));
            PIXEL p=wallpaper.Pixels[(UINTN)sy*wallpaper.Width+sx];
            p.Reserved=255; a->Background.Pixels[(UINTN)y*a->Background.Width+x]=p;
        }
    }
    status=app_free(a,wallpaper.Pixels); if(EFI_ERROR(status)) return status;
    status=resample(a,&a->Glass,&a->Assets[2],0,0,360,512,(UINT32)a->RingRect.W,(UINT32)a->RingRect.H);
    if(EFI_ERROR(status)) return status;
    /* Source centre(180,180) -> logical(640,360), arrow(180,422)
     * -> logical(640,481). This location never depends on carousel focus. */
    /* Keep only the arrow in the static background. The ring is composited
     * after the moving icons, from cached antialiased deformed surfaces. */
    composite(&a->Background,&a->Glass,a->RingRect.X,a->RingRect.Y,255,
        logical_rect(a,550,450,180,76));
    for(i=0;i<SNAP_SHAPES;++i) {
        INT64 q=((INT64)i-8)*FP/32;
        INT32 w=scaled(a,(INT32)((180*(FP+25*q/1000)+FP/2)/FP));
        INT32 h=scaled(a,(INT32)((180*(FP-14*q/1000)+FP/2)/FP));
        status=resample(a,&a->SnapShape[i],&a->Assets[2],0,0,360,360,(UINT32)w,(UINT32)h);
        if(EFI_ERROR(status)) return status;
        a->CacheBytes+=(UINTN)w*h*4;
    }
    for(i=0;i<10;++i) {
        status=build_mask_surface(a,&tbui_counter[i],&a->Glyphs[i],(PIXEL){190,194,200,255});
        if(EFI_ERROR(status)) return status;
    }
    status=build_status_cache(a); if(EFI_ERROR(status)) return status;
    status=build_label_cache(a); if(EFI_ERROR(status)) return status;
#if TRIBOOT_SCREEN_DIAGNOSTICS
    status=build_debug_cache(a); if(EFI_ERROR(status)) return status;
#endif
    a->CircleBand=(RECT){a->Row.X,screen_y(a,426),a->Row.W,0};
    a->LabelBand=(RECT){a->Row.X,screen_y(a,500),a->Row.W,0};
    for(page=0;page<2;++page) for(i=0;i<(page?TOOLS_TILE_COUNT:MAIN_TILE_COUNT);++i) {
        UINT32 id=tile_assets[page][i];
        status=resample(a,&a->CarouselTile[page][i],&a->Assets[id],0,0,384,448,
            (UINT32)scaled(a,192),(UINT32)scaled(a,224));
        if(EFI_ERROR(status)) return status;
        label_tile(a,&a->CarouselTile[page][i],page?(i==0?5U:(i==1?6U:3U)):i);
        status=index_tile_rows(a,page,i);
        if(EFI_ERROR(status)) return status;
        status=build_tints(a,page,i);
        if(EFI_ERROR(status)) return status;
    }
    a->CacheBuildEndTicks=read_tsc();
    memcpy(a->Frame.Pixels,a->Background.Pixels,(UINTN)a->Frame.Width*a->Frame.Height*4);
    return status;
}
static UINT64 read_tsc(void)
{
    UINT32 lo,hi;
    __asm__ volatile("lfence\n\trdtsc\n\tlfence" : "=a"(lo),"=d"(hi) : : "memory");
    return ((UINT64)hi<<32)|lo;
}
static UINT64 ticks_to_us(UINT64 ticks,UINT64 ticks_per_10ms)
{
    return ticks/ticks_per_10ms*10000ULL+(ticks%ticks_per_10ms)*10000ULL/ticks_per_10ms;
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
    if(a->CacheBuildEndTicks>=a->CacheBuildStartTicks)
        a->CacheBuildUs=ticks_to_us(a->CacheBuildEndTicks-a->CacheBuildStartTicks,best);
    if(a->Clock.EpochTicks>=a->StartupTicks)
        a->StartupUs=ticks_to_us(a->Clock.EpochTicks-a->StartupTicks,best);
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
static TBUI_MOTION *active_motion(APP *a) { return a->Tools?&a->ToolsX:&a->MainX; }
static void sample_motion(APP *a,UINT64 now)
{
    tbui_motion_sample(&a->MainX,now); tbui_motion_sample(&a->ToolsX,now);
    tbui_motion_sample(&a->ToolWeight,now);
    tbui_snap_sample(&a->Snap,active_motion(a),now);
}
static BOOLEAN moving(APP *a)
{ return active_motion(a)->Active || a->ToolWeight.Active || a->Snap.Active; }
static void visual_bounds(APP *a,DIRTY *out);
static void add_motion_dirty(APP *a,DIRTY *dirty,BOOLEAN was_carousel_moving,
                             BOOLEAN was_snap_moving,BOOLEAN was_tool_moving,UINT64 now)
{
    UINT32 i;DIRTY current={0};
    (void)was_tool_moving;(void)now;
    if(was_carousel_moving || active_motion(a)->Active || was_snap_moving || a->Snap.Active ||
       a->Tools!=a->LastTools || a->NeedsRedraw) {
        for(i=0;i<a->LastVisual.Count;++i)dirty_add(a,dirty,dirty_at(&a->LastVisual,i));
        visual_bounds(a,&current);
        for(i=0;i<current.Count;++i)dirty_add(a,dirty,dirty_at(&current,i));
        if(!current.Count)dirty_add(a,dirty,a->MotionRect); /* metadata-only tests/no cache */
        if(current.Extra)(void)app_free(a,current.Extra);
    }
    if(a->NeedsFooterRedraw)dirty_add(a,dirty,logical_rect(a,180,630,920,42));
}
static INT32 carousel_center(APP *a,INT64 dx)
{
    /* Round symmetric physical positions from the actual Q16.16 offset. */
    INT64 physical=dx*a->Scale;
    INT64 half=FP*FP/2;
    return screen_x(a,640)+(INT32)(physical>=0?(physical+half)/(FP*FP):-((-physical+half)/(FP*FP)));
}
static void draw_snap(APP *a,RECT clip)
{
    INT64 shape=8+(a->Snap.Gain*32+FP/2)/FP;
    INT64 physical=a->Snap.X*a->Scale;
    INT32 shift=(INT32)(physical/(FP*FP));
    INT32 index=maximum(0,minimum((INT32)SNAP_SHAPES-1,(INT32)shape));
    const SURFACE *ring=&a->SnapShape[index];
    INT32 x=screen_x(a,640)+shift-(INT32)ring->Width/2;
    INT32 y=screen_y(a,360)-(INT32)ring->Height/2;
    composite(&a->Frame,ring,x,y,255,clip);
}
static void visual_bounds(APP *a,DIRTY *out)
{
    INT64 offset=periodic(a,active_motion(a)->Current);UINT32 i,page=a->Tools?1:0;
    for(i=0;i<page_tile_count(a);++i) {
        INT32 copy;
        for(copy=-1;copy<=2;++copy) {
            INT64 dx=((INT64)i*CAROUSEL_SPACING+(INT64)copy*(INT32)page_tile_count(a)*CAROUSEL_SPACING)*FP-offset;
            UINT32 part;
            if(!edge_opacity(dx))continue;
            for(part=0;part<2;++part) {
                RECT r=a->TileBounds[page][i][part];
                r.X+=carousel_center(a,dx)-tile_anchor_x(&a->CarouselTile[page][i]);
                r.Y+=screen_y(a,360)-tile_anchor_y(&a->CarouselTile[page][i]);
                dirty_add(a,out,intersection(r,a->Row));
            }
        }
    }
    {
        INT32 index=maximum(0,minimum((INT32)SNAP_SHAPES-1,(INT32)(8+(a->Snap.Gain*32+FP/2)/FP)));
        const SURFACE *ring=&a->SnapShape[index];
        INT32 shift=(INT32)(a->Snap.X*a->Scale/(FP*FP));
        if(ring->Width && ring->Height)dirty_add(a,out,(RECT){screen_x(a,640)+shift-(INT32)ring->Width/2,
            screen_y(a,360)-(INT32)ring->Height/2,(INT32)ring->Width,(INT32)ring->Height});
    }
}
static void draw_region(APP *a,RECT clip)
{
    INT64 offset=periodic(a,active_motion(a)->Current);
    UINT32 i;
    RECT row=intersection(a->Row,clip);
    copy_rect(&a->Frame,&a->Background,clip);
    if(nonempty(row)) for(i=0;i<page_tile_count(a);++i) {
        INT32 copy;
        for(copy=-1;copy<=2;++copy) {
            INT64 dx=((INT64)i*CAROUSEL_SPACING+(INT64)copy*(INT32)page_tile_count(a)*CAROUSEL_SPACING)*FP-offset;
            UINT32 level=tint_level(dx),opacity=edge_opacity(dx);
            if(opacity) composite_tile(a,a->Tools?1:0,i,level,
                carousel_center(a,dx)-tile_anchor_x(&a->CarouselTile[a->Tools?1:0][i]),
                screen_y(a,360)-tile_anchor_y(&a->CarouselTile[a->Tools?1:0][i]),opacity,row);
        }
    }
    draw_snap(a,clip);
}
static INT32 selected_center(APP *a)
{
    INT64 period=page_period(a);
    INT64 dx=(INT64)a->Selection*CAROUSEL_SPACING*FP-periodic(a,active_motion(a)->Current);
    while(dx>period/2) dx-=period;
    while(dx<-(period/2)) dx+=period;
    return carousel_center(a,dx);
}
/* The only footer line is a small antialiased Chinese default/save status. */
static void draw_status(APP *a,RECT clip)
{
    UINT32 index=a->DefaultSelection<3?a->DefaultSelection:0;
    const SURFACE *line;
    if(a->Notice==1) index+=3;
    else if(a->Notice==2) index=6;
    else if(a->Notice==3) index=7;
    else if(!a->ConInEx) index=8;
    line=&a->Status[index];
    composite(&a->Frame,line,screen_x(a,640)-(INT32)line->Width/2,screen_y(a,642),255,clip);
}
static void draw_counter(APP *a,INT32 seconds,RECT clip)
{
    const SURFACE *suffix=&a->Labels[8];
    INT32 cell=scaled(a,TBUI_COUNTER_RAW_CELL_WIDTH/2),prefix=2*cell;
    INT32 space=scaled(a,4),width=prefix+space+(INT32)suffix->Width;
    INT32 x=screen_x(a,640)-width/2,y=screen_y(a,697);
    UINT32 tens,ones;
    if(seconds<0 || seconds>99)return;
    tens=(UINT32)seconds/10;ones=(UINT32)seconds%10;
    /* Fixed two-cell number column; the suffix never shifts at 10 -> 9. */
    if(tens)composite(&a->Frame,&a->Glyphs[tens],x,y,255,clip);
    composite(&a->Frame,&a->Glyphs[ones],x+(tens?cell:cell/2),y,255,clip);
    composite(&a->Frame,suffix,x+prefix+space,y,255,clip);
}
#include "screen_debug.h"
static EFI_STATUS present_region(APP *a,RECT r)
{
    INT32 y;
    if(!nonempty(r) || r.X<0 || r.Y<0 || (UINT64)(UINT32)r.X+(UINT32)r.W>a->Frame.Width ||
       (UINT64)(UINT32)r.Y+(UINT32)r.H>a->Frame.Height)return EFI_INVALID_PARAMETER;
    a->DisplayTouched=EFI_TRUE;
    if(a->Direct && framebuffer_usable(a)) {
        /* Compose only in RAM. One final contiguous row copy, no VRAM clear/read. */
        for(y=r.Y;y<r.Y+r.H;++y) {
            void *destination=(void *)(UINTN)(a->FrameBufferBase+((UINT64)(UINT32)y*a->Stride+(UINT32)r.X)*4);
            const void *source=a->Frame.Pixels+(UINTN)y*a->Frame.Width+r.X;
            memcpy(destination,source,(UINTN)r.W*4);
        }
        __asm__ volatile("sfence" : : : "memory");
        return EFI_SUCCESS;
    }
    return a->Gop->Blt(a->Gop,a->Frame.Pixels,EFI_BLT_BUFFER_TO_VIDEO,r.X,r.Y,r.X,r.Y,r.W,r.H,(UINTN)a->Frame.Width*4);
}
static EFI_STATUS render_frame(APP *a,DIRTY *dirty,INT32 seconds,BOOLEAN animation)
{
    UINT32 i,pixels=0,count;
    UINT64 start,draw_end,end;
    EFI_STATUS status;
    BOOLEAN record_animation;
    if(EFI_ERROR(a->DirtyStatus))return a->DirtyStatus;
    for(i=0;i<dirty->Count;++i)dirty_add(a,&a->PendingDirty,dirty_at(dirty,i));
    if(EFI_ERROR(a->DirtyStatus))return a->DirtyStatus;
    if(dirty->Count && animation)a->PendingAnimation=EFI_TRUE;
    if(!a->PendingDirty.Count)return EFI_SUCCESS;
    start=clock_us(a);
    if(start<a->NextFrameStart)return EFI_SUCCESS;
    count=a->PendingDirty.Count;
    /* Finish every RAM region BEFORE the first device-memory submission. */
    for(i=0;i<count;++i) {
        RECT r=dirty_at(&a->PendingDirty,i);
#if TRIBOOT_SCREEN_DIAGNOSTICS
        if(a->ScreenDebug)draw_screen_debug(a,r);else
#endif
        {draw_region(a,r);draw_counter(a,seconds,r);draw_status(a,r);}
        pixels+=(UINT32)r.W*(UINT32)r.H;
    }
    draw_end=clock_us(a);
    for(i=0;i<count;++i) {
        status=present_region(a,dirty_at(&a->PendingDirty,i));
        if(EFI_ERROR(status))return status; /* keep the whole exact union for retry */
    }
    end=clock_us(a);
    a->NextFrameStart=start>~0ULL-FRAME_INTERVAL_US?~0ULL:start+FRAME_INTERVAL_US;
    record_animation=a->PendingAnimation;
#if TRIBOOT_SCREEN_DIAGNOSTICS
    record_animation=record_animation && !a->ScreenDebug && !a->PendingStatsExcluded;
    if(record_animation) {
        ++a->AnimationFrames;a->LastDrawUs=draw_end-start;a->LastPresentUs=end-draw_end;
        a->DrawTotalUs+=a->LastDrawUs;a->PresentTotalUs+=a->LastPresentUs;
        if(a->LastDrawUs>a->MaxDrawUs)a->MaxDrawUs=a->LastDrawUs;
        if(a->LastPresentUs>a->MaxPresentUs)a->MaxPresentUs=a->LastPresentUs;
        a->LastRects=count;a->LastPixels=pixels;if(a->MaxRects<count)a->MaxRects=count;
    }
#endif
    if(a->Diagnostic && record_animation) {
        if(a->StatCount<DIAG_CAPACITY) {
            FRAME_STAT *stat=diagnostic_frames+a->StatCount++;
            stat->Timestamp=start;stat->DrawUs=(UINT32)(draw_end-start);stat->PresentUs=(UINT32)(end-draw_end);
            stat->Pixels=pixels;stat->FocusX=selected_center(a);stat->Episode=a->Episode;stat->CarouselIndex=a->Selection;
        } else ++a->StatDropped;
    }
    a->LastVisual.Count=0;visual_bounds(a,&a->LastVisual);
    a->PendingDirty.Count=0;a->PendingAnimation=EFI_FALSE;
#if TRIBOOT_SCREEN_DIAGNOSTICS
    a->PendingStatsExcluded=EFI_FALSE;
#endif
    return a->DirtyStatus;
}
static void rotate_selection(APP *a,INT32 direction,UINT64 now)
{
    TBUI_MOTION *motion=active_motion(a);
    UINT32 count=page_tile_count(a);
    INT64 target;
    /* Integrate the OLD curve and direction up to this event before replacing
     * them. Otherwise a queued reversal discards the preceding spring pull. */
    sample_motion(a,now);
    a->Selection=(a->Selection+(direction>0?1:count-1))%count;
    /* Keep an unwrapped target so every step advances one tile continuously. */
    target=motion->To+(INT64)direction*CAROUSEL_SPACING*FP;
    tbui_motion_retarget(motion,target,now);
    a->Snap.Direction=direction>0?1:-1; a->Snap.Active=EFI_TRUE;
}
static INT64 closest_slot_target(APP *a,UINT32 slot)
{
    INT64 period=(INT64)MAIN_TILE_COUNT*CAROUSEL_SPACING*FP;
    INT64 unit=(INT64)CAROUSEL_SPACING*FP;
    INT64 base=a->MainX.To/period;
    INT64 target=(INT64)slot*unit+base*period;
    INT64 best=target,distance=target-a->MainX.To;
    INT32 k;
    if(distance<0) distance=-distance;
    for(k=-1;k<=1;++k) {
        INT64 candidate=(INT64)slot*unit+(base+k)*period;
        INT64 d=candidate-a->MainX.To;
        if(d<0) d=-d;
        if(d<distance) { best=candidate; distance=d; }
    }
    return best;
}
static void focus_gear(APP *a,BOOLEAN gear,UINT64 now)
{
    UINT32 slot;
    INT64 target;
    if(a->Tools) return;
    if(!gear && a->Selection!=4U) return;
    sample_motion(a,now);
    slot=gear?4U:(a->DefaultSelection<3?a->DefaultSelection:0U);
    target=closest_slot_target(a,slot);
    a->Selection=slot;
    {
        INT64 from=a->MainX.Current;
        tbui_motion_retarget(&a->MainX,target,now);
        a->Snap.Direction=target>=from?1:-1; a->Snap.Active=EFI_TRUE;
    }
}
static void change_page(APP *a,BOOLEAN tools,UINT64 now)
{
    a->Tools=tools; a->NeedsRedraw=EFI_TRUE;
    tbui_snap_init(&a->Snap,now);
    if(tools) { a->Selection=0; tbui_motion_init(&a->ToolsX,0); }
    else {
        a->Selection=a->DefaultSelection;
        tbui_motion_init(&a->MainX,(INT64)a->Selection*CAROUSEL_SPACING*FP);
    }
    tbui_motion_retarget(&a->ToolWeight,0,now);
}
static const char *selection_value(APP *a)
{
    static const char *main_values[5]={"windows","macos","ubuntu","firpe",0};
    static const char *tools_values[3]={"install","safe","firpe"};
    return a->Tools?(a->Selection<TOOLS_TILE_COUNT?tools_values[a->Selection]:0):
        (a->Selection<MAIN_TILE_COUNT?main_values[a->Selection]:0);
}
static EFI_STATUS wait_active_frame(APP *a)
{
    UINT32 batch=0,i;
    EFI_STATUS status;
    while(clock_us(a)<a->NextFrameStart) {
        if((batch++&31U)==0U && a->Boot->CheckEvent) {
            status=a->Boot->CheckEvent(a->KeyWait);
            if(status==EFI_SUCCESS) return EFI_SUCCESS;
            if(EFI_ERROR(status) && status!=EFI_NOT_READY) return status;
            status=a->Boot->CheckEvent(a->Timer);
            if(EFI_ERROR(status) && status!=EFI_NOT_READY) return status;
        }
        for(i=0;i<32;++i) __asm__ volatile("pause" : : : "memory");
    }
    return EFI_SUCCESS;
}
static EFI_STATUS write_choice(APP *a,const char *choice,UINT32 default_selection)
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
#if TRIBOOT_SCREEN_DIAGNOSTICS
    if(key.ScanCode==SCREEN_DEBUG_SCAN_CODE || (a->ScreenDebug && (key.ScanCode==23 || key.UnicodeChar==27))) {
        a->ScreenDebug=!a->ScreenDebug; a->DebugRedraw=EFI_TRUE;
        a->PendingStatsExcluded=EFI_TRUE;
        a->Countdown=EFI_FALSE; a->Notice=0; a->NeedsRedraw=EFI_TRUE;
        if(a->ScreenDebug) probe_gop_identity(a);
        return EFI_NOT_READY;
    }
    if(a->ScreenDebug) return EFI_NOT_READY;
#endif
    /* Key activity cancels the countdown, but does not invalidate an unchanged
     * footer. Its old caption is cleared through CounterRect in the loop. */
    a->Countdown=EFI_FALSE;
    if(a->Notice) a->NeedsFooterRedraw=EFI_TRUE;
    a->Notice=0;
    if(key.ScanCode==4 || key.ScanCode==3) rotate_selection(a,key.ScanCode==3?1:-1,now);
    else if(key.ScanCode==2) focus_gear(a,EFI_TRUE,now);
    else if(key.ScanCode==1) focus_gear(a,EFI_FALSE,now);
    else if(key.UnicodeChar==9) {
        if(a->Tools) change_page(a,EFI_FALSE,now);
        else focus_gear(a,a->Selection!=4,now);
    } else if(key.ScanCode==23 || key.UnicodeChar==27) {
        if(!a->Tools) return EFI_ABORTED;
        change_page(a,EFI_FALSE,now);
    } else if(key.UnicodeChar==13 || key.UnicodeChar==10) {
        if(tbui_control_pressed(data)) {
            a->NeedsFooterRedraw=EFI_TRUE; /* save result/default changes only the footer */
            if(a->Tools || a->Selection>=3) a->Notice=3;
            else {
                status=write_choice(a,"none",a->Selection);
                if(EFI_ERROR(status)) a->Notice=2;
                else { a->DefaultSelection=a->Selection; a->DefaultSaved=EFI_TRUE; a->Notice=1; }
            }
        } else if(!a->Tools && a->Selection==4) change_page(a,EFI_TRUE,now);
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
    BOOLEAN got_key,was_moving,was_tool_moving,was_carousel_moving,was_snap_moving;
    DIRTY dirty={0};
    RECT full={0,0,(INT32)a->Frame.Width,(INT32)a->Frame.Height};
    a->Selection=a->DefaultSelection<3?a->DefaultSelection:0;
    tbui_motion_init(&a->MainX,(INT64)a->Selection*CAROUSEL_SPACING*FP);
    tbui_motion_init(&a->ToolsX,0); tbui_motion_init(&a->ToolWeight,0);
    tbui_snap_init(&a->Snap,clock_us(a));
    a->Tools=EFI_FALSE; a->Countdown=EFI_TRUE;
    a->LastCounter=TRIBOOT_TIMEOUT_SECONDS;
    a->NextFrameStart=0; a->PendingDirty.Count=0; a->PendingAnimation=EFI_FALSE;
    dirty_add(a,&dirty,full); status=render_frame(a,&dirty,a->LastCounter,EFI_FALSE);
    if(EFI_ERROR(status)) return status;
    a->FirstPresentUs=a->StartupUs+clock_us(a);
    /* Cache startup and the complete first presentation do not consume time. */
    a->DeadlineUs=clock_us(a)+(UINT64)TRIBOOT_TIMEOUT_SECONDS*1000000;
    a->LastTools=EFI_FALSE;
    events[0]=a->KeyWait; events[1]=a->Timer;
    for(;;) {
        dirty.Count=0; now=clock_us(a); was_moving=moving(a);
        /* Input handlers sample old trajectories too. Preserve their active
         * edges before firmware I/O can carry an event past the endpoint. */
        was_tool_moving=a->ToolWeight.Active;
        was_carousel_moving=active_motion(a)->Active; was_snap_moving=a->Snap.Active;
        status=read_picker_key(a,&key);
        got_key=status==EFI_SUCCESS && (key.Key.ScanCode || key.Key.UnicodeChar);
        if(EFI_ERROR(status) && status!=EFI_NOT_READY) return status;
        now=clock_us(a); /* use key availability time, after firmware input I/O */
        if(got_key) {
            status=handle_key(a,&key,now,choice);
            if(status!=EFI_NOT_READY) return status;
            now=clock_us(a); /* synchronous save must not move the clock backward */
        }
#if TRIBOOT_SCREEN_DIAGNOSTICS
        if(a->ScreenDebug) {
            if(a->DebugRedraw) {
                dirty_add(a,&dirty,full); status=render_frame(a,&dirty,-1,EFI_FALSE);
                if(EFI_ERROR(status)) return status;
                a->DebugRedraw=EFI_FALSE;
            } else if(a->PendingDirty.Count) {
                status=render_frame(a,&dirty,-1,EFI_FALSE);
                if(EFI_ERROR(status)) return status;
            }
            if(a->PendingDirty.Count) {
                status=wait_active_frame(a); if(EFI_ERROR(status)) return status;
                continue;
            }
            status=a->Boot->WaitForEvent(2,events,&event_index);
            if(EFI_ERROR(status)) return status;
            if(event_index>1) return EFI_DEVICE_ERROR;
            continue;
        }
#endif
        if(!was_moving && moving(a)) ++a->Episode;
        was_tool_moving=was_tool_moving || a->ToolWeight.Active;
        was_carousel_moving=was_carousel_moving || active_motion(a)->Active;
        was_snap_moving=was_snap_moving || a->Snap.Active;
        sample_motion(a,now);
        if(a->Countdown && now>=a->DeadlineUs) {
            *choice=tbui_choice_name(a->DefaultSelection); return EFI_SUCCESS;
        }
        seconds=a->Countdown?(INT32)((a->DeadlineUs-now+999999)/1000000):-1;
        add_motion_dirty(a,&dirty,was_carousel_moving,was_snap_moving,was_tool_moving,now);
        if(seconds!=a->LastCounter) dirty_add(a,&dirty,a->CounterRect);
#if TRIBOOT_SCREEN_DIAGNOSTICS
        if(a->DebugRedraw) dirty_add(a,&dirty,full);
        /* Page transitions are full uploads, not carousel timing samples. */
        status=render_frame(a,&dirty,seconds,(was_moving || moving(a)) && !a->DebugRedraw);
        a->DebugRedraw=EFI_FALSE;
#else
        status=render_frame(a,&dirty,seconds,was_moving || moving(a));
#endif
        if(EFI_ERROR(status)) return status;
        a->LastCounter=seconds; a->LastTools=a->Tools;
        a->NeedsRedraw=EFI_FALSE; a->NeedsFooterRedraw=EFI_FALSE;
        if(moving(a) || a->PendingDirty.Count) {
            status=wait_active_frame(a); if(EFI_ERROR(status)) return status;
        } else if(!got_key) {
            status=a->Boot->WaitForEvent(2,events,&event_index);
            if(EFI_ERROR(status)) return status;
            if(event_index>1) return EFI_DEVICE_ERROR;
        }
    }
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
    serial_text("TBUI_DEFAULT"); serial_field(a->DefaultSelection); serial_field(a->DefaultSaved);
    serial_field(a->ConInEx!=EFI_NULL); serial_field(a->Notice); serial_text("\r\n");
    serial_text("TBUI_SELECTION"); serial_field(a->Selection); serial_field(a->Tools); serial_text("\r\n");
    serial_text("TBUI_GOP"); serial_field(a->OriginalMode); serial_field(a->SelectedMode); serial_text("\r\n");
    serial_text("TBUI_EDID"); serial_field(a->NativeW); serial_field(a->NativeH); serial_text("\r\n");
    serial_text("TBUI_PCI");
    if(a->PciKnown) { serial_field(a->PciId&65535); serial_field(a->PciId>>16); }
    else serial_text(" unknown");
    serial_text("\r\n");
#if TRIBOOT_SCREEN_DIAGNOSTICS
    serial_text("TBUI_SCREEN"); serial_field(a->ProbeAssociation); serial_field(a->ProbePciKnown);
    serial_field(a->ProbePciId); serial_field(a->AnimationFrames); serial_field(a->MaxRects); serial_text("\r\n");
#endif
    serial_text("TBUI_MEMORY"); serial_field(a->PeakOwnedBytes); serial_field(a->CacheBytes); serial_text("\r\n");
    serial_text("TBUI_STARTUP"); serial_field(a->CacheBuildUs); serial_field(a->FirstPresentUs); serial_text("\r\n");
    for(i=0;i<a->StatCount;++i) {
        FRAME_STAT *s=diagnostic_frames+i;
        serial_text("TBUI_FRAME"); serial_field(s->Timestamp); serial_field(s->DrawUs); serial_field(s->PresentUs);
        serial_field(s->Pixels); serial_field((UINT32)s->FocusX); serial_field(s->Episode); serial_text("\r\n");
        serial_text("TBUI_CAROUSEL"); serial_field(i); serial_field(s->CarouselIndex); serial_text("\r\n");
    }
    serial_text("TBUI_STATS"); serial_field((UINT64)a->StatCount+a->StatDropped); serial_field(a->StatDropped); serial_text("\r\n");
    serial_text("TBUI_EXIT"); serial_field(status); serial_text("\r\n");
}
static EFI_STATUS free_surface(APP *a,SURFACE *s,EFI_STATUS status)
{ return s->Pixels?keep_error(status,app_free(a,s->Pixels)):status; }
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
    for(i=0;i<2;++i) {
        UINT32 j;
        for(j=0;j<MAX_TILE_COUNT;++j) {
            UINT32 level;
            status=free_surface(a,&a->CarouselTile[i][j],status);
            for(level=0;level<TINT_LEVELS;++level) status=free_surface(a,&a->Tint[i][j][level],status);
            if(a->TileRows[i][j]) status=keep_error(status,app_free(a,a->TileRows[i][j]));
        }

    }
    for(i=0;i<10;++i) status=free_surface(a,&a->Glyphs[i],status);
    for(i=0;i<TBUI_LABEL_COUNT;++i) status=free_surface(a,&a->Labels[i],status);
#if TRIBOOT_SCREEN_DIAGNOSTICS
    for(i=0;i<TBUI_DEBUG_COUNT;++i) status=free_surface(a,&a->DebugText[i],status);
#endif
    for(i=0;i<TBUI_STATUS_COUNT;++i) status=free_surface(a,&a->Status[i],status);
    for(i=0;i<SNAP_SHAPES;++i) status=free_surface(a,&a->SnapShape[i],status);
    status=free_surface(a,&a->Glass,status); status=free_surface(a,&a->MiniGlass,status); status=free_surface(a,&a->Tool,status);
    status=free_surface(a,&a->Background,status); status=free_surface(a,&a->Frame,status); status=free_surface(a,&a->Saved,status);
    if(a->AssetBytes) status=keep_error(status,app_free(a,a->AssetBytes));
    /* Any disjoint-rectangle spill allocations are also image-owned pools. */
    for(i=0;i<1024;++i)if(a->OwnedPools[i])status=keep_error(status,app_free(a,a->OwnedPools[i]));
    dump_diagnostics(a,status);
    return status;
}
UINT64 EFIAPI efi_main(EFI_HANDLE image,EFI_SYSTEM_TABLE *system)
{
    static APP app;
    EFI_STATUS status;
    const char *choice=EFI_NULL;
    memset(&app,0,sizeof(app));
    app.StartupTicks=read_tsc();
    if(!system || system->Hdr.Signature!=EFI_SYSTEM_TABLE_SIGNATURE || system->Hdr.HeaderSize<sizeof(EFI_SYSTEM_TABLE) ||
       !system->BootServices || system->BootServices->Hdr.Signature!=EFI_BOOT_SERVICES_SIGNATURE ||
       system->BootServices->Hdr.HeaderSize<TBUI_OFFSETOF(EFI_BOOT_SERVICES,LocateProtocol)+sizeof(void *) ||
       !system->ConIn || !system->ConIn->ReadKeyStroke || !system->ConIn->WaitForKey) return EFI_INVALID_PARAMETER;
    app.System=system; app.Boot=system->BootServices;
    if(!app.Boot->AllocatePool || !app.Boot->FreePool || !app.Boot->HandleProtocol || !app.Boot->LocateHandleBuffer ||
       !app.Boot->CreateEvent || !app.Boot->SetTimer || !app.Boot->CloseEvent || !app.Boot->WaitForEvent || !app.Boot->Stall)
        return EFI_UNSUPPORTED;
    status=open_own_volume(&app,image);
    if(!EFI_ERROR(status)) {
        (void)read_default_choice(&app); /* validated default or Windows fallback */
        setup_input(&app);
        status=load_assets(&app);
    }
    if(!EFI_ERROR(status)) status=setup_display(&app);
    if(!EFI_ERROR(status)) status=build_caches(&app);
    if(!EFI_ERROR(status)) status=calibrate_clock(&app);
    if(!EFI_ERROR(status)) status=app.Boot->CreateEvent(EVT_TIMER,TPL_APPLICATION,EFI_NULL,EFI_NULL,&app.Timer);
    if(!EFI_ERROR(status)) status=app.Boot->SetTimer(app.Timer,TIMER_PERIODIC,80000ULL);
    if(!EFI_ERROR(status)) status=run_picker(&app,&choice);
    if(!EFI_ERROR(status)) status=choice?write_choice(&app,choice,app.DefaultSelection):EFI_ABORTED;
    return cleanup(&app,status);
}
UINT64 EFIAPI EfiMain(EFI_HANDLE image,EFI_SYSTEM_TABLE *system) { return efi_main(image,system); }
