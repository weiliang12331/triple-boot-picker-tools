/* TriBoot Motion: native x86_64 UEFI graphical picker, never an OS loader.
 * Build with Zig/Clang, target x86_64-windows-msvc, freestanding, no CRT.
 * Entry: UINT64 EFIAPI efi_main(EFI_HANDLE, EFI_SYSTEM_TABLE *).
 * The only writable file is the EXISTING same-device choice.env (1024 bytes).
 */
#include "efi_min.h"
#include "motion.h"

#ifndef TRIBOOT_TIMEOUT_SECONDS
#define TRIBOOT_TIMEOUT_SECONDS 15
#endif
_Static_assert(TRIBOOT_TIMEOUT_SECONDS >= 1 && TRIBOOT_TIMEOUT_SECONDS <= 99,
               "Countdown must fit two digits");

#define ASSET_LIMIT (16U * 1024U * 1024U)
#define ASSET_COUNT_LIMIT 64U
#define SCREEN_PIXEL_LIMIT (16ULL * 1024ULL * 1024ULL)
#define MENU_WIDTH 616
#define MENU_HEIGHT 448
#define ROW_STRIDE 112
#define COUNTER_WIDTH 112
#define COUNTER_HEIGHT 44

/* The compiler can emit these even for aggregate assignment in freestanding C. */
void *memcpy(void *destination, const void *source, UINTN n)
{
    UINT8 *d = (UINT8 *)destination;
    const UINT8 *s = (const UINT8 *)source;
    UINTN i;
    for (i = 0; i < n; ++i) d[i] = s[i];
    return destination;
}
void *memset(void *destination, int value, UINTN n)
{
    UINT8 *d = (UINT8 *)destination;
    UINTN i;
    for (i = 0; i < n; ++i) d[i] = (UINT8)value;
    return destination;
}
void *memmove(void *destination, const void *source, UINTN n)
{
    UINT8 *d = (UINT8 *)destination;
    const UINT8 *s = (const UINT8 *)source;
    UINTN i;
    if ((UINTN)d <= (UINTN)s) {
        for (i = 0; i < n; ++i) d[i] = s[i];
    } else {
        for (i = n; i != 0; --i) d[i - 1] = s[i - 1];
    }
    return destination;
}

static EFI_GUID loaded_image_guid = {0x5b1b31a1U, 0x9562U, 0x11d2U,
    {0x8e,0x3f,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static EFI_GUID file_system_guid = {0x964e5b22U, 0x6459U, 0x11d2U,
    {0x8e,0x39,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static EFI_GUID file_info_guid = {0x09576e92U, 0x6d3fU, 0x11d2U,
    {0x8e,0x39,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static EFI_GUID gop_guid = {0x9042a9deU, 0x23dcU, 0x4a38U,
    {0x96,0xfb,0x7a,0xde,0xd0,0x80,0x51,0x6a}};
static CHAR16 assets_path[] = u"\\EFI\\TribootMotion\\assets.bin";
static CHAR16 choice_path[] = u"\\EFI\\TribootMotion\\choice.env";

typedef struct {
    UINT32 Width, Height;
    const UINT8 *Rgba;
} ASSET;

typedef struct {
    EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Pixels;
    UINT32 Width, Height;
} SURFACE;

typedef struct {
    UINT64 EpochTicks;
    UINT64 TicksPer10ms;
    UINT64 LastUs;
} CLOCK;

typedef struct {
    EFI_SYSTEM_TABLE *System;
    EFI_BOOT_SERVICES *Boot;
    EFI_FILE_PROTOCOL *Root;
    EFI_GRAPHICS_OUTPUT_PROTOCOL *Gop;
    EFI_EVENT Timer;
    UINT8 *AssetBytes;
    UINTN AssetLength;
    ASSET Assets[17];
    SURFACE Base, Frame, Saved;
    UINT32 OriginalMode;
    BOOLEAN ModeChanged, DisplayTouched, CursorChanged, OriginalCursor;
    CLOCK Clock;
    INT32 MenuX, MenuY, CounterX, CounterY;
    UINT32 Selection;
    BOOLEAN Tools;
    BOOLEAN Countdown;
    INT32 LastCounter;
    UINT64 DeadlineUs;
    TBUI_MOTION Highlight, MenuFade;
} APP;

static EFI_STATUS keep_error(EFI_STATUS first, EFI_STATUS next)
{
    return EFI_ERROR(first) ? first : (EFI_ERROR(next) ? next : first);
}

static UINT32 le32(const UINT8 *p)
{
    return (UINT32)p[0] | ((UINT32)p[1] << 8) |
           ((UINT32)p[2] << 16) | ((UINT32)p[3] << 24);
}

static BOOLEAN bytes_equal(const void *a, const void *b, UINTN n)
{
    const UINT8 *x = (const UINT8 *)a, *y = (const UINT8 *)b;
    UINTN i;
    for (i = 0; i < n; ++i) if (x[i] != y[i]) return EFI_FALSE;
    return EFI_TRUE;
}

static EFI_STATUS get_file_size(APP *a, EFI_FILE_PROTOCOL *f, UINT64 *size)
{
    EFI_FILE_INFO *info = EFI_NULL;
    UINTN needed = 0, capacity;
    EFI_STATUS status, freed;
    status = f->GetInfo(f, &file_info_guid, &needed, EFI_NULL);
    if (status != EFI_BUFFER_TOO_SMALL) return EFI_ERROR(status) ? status : EFI_COMPROMISED_DATA;
    if (needed < 82 || needed > 65536) return EFI_COMPROMISED_DATA;
    capacity = needed;
    status = a->Boot->AllocatePool(EFI_LOADER_DATA, capacity, (void **)&info);
    if (EFI_ERROR(status)) return status;
    status = f->GetInfo(f, &file_info_guid, &needed, info);
    if (!EFI_ERROR(status)) {
        if (needed < 82 || needed > capacity || info->Size < 82 || info->Size > needed ||
            (info->Attribute & EFI_FILE_DIRECTORY) != 0) status = EFI_COMPROMISED_DATA;
        else *size = info->FileSize;
    }
    freed = a->Boot->FreePool(info);
    return keep_error(status, freed);
}

static EFI_STATUS read_exact(EFI_FILE_PROTOCOL *f, UINT8 *destination, UINTN length)
{
    UINTN offset = 0, amount;
    EFI_STATUS status;
    while (offset < length) {
        amount = length - offset;
        status = f->Read(f, &amount, destination + offset);
        if (EFI_ERROR(status)) return status;
        if (amount == 0 || amount > length - offset) return EFI_DEVICE_ERROR;
        offset += amount;
    }
    return EFI_SUCCESS;
}

static EFI_STATUS require_eof(EFI_FILE_PROTOCOL *f)
{
    UINT8 extra;
    UINTN amount = 1;
    EFI_STATUS status = f->Read(f, &amount, &extra);
    if (EFI_ERROR(status)) return status;
    return amount == 0 ? EFI_SUCCESS : EFI_COMPROMISED_DATA;
}

static EFI_STATUS open_own_volume(APP *a, EFI_HANDLE image)
{
    EFI_LOADED_IMAGE_PROTOCOL *loaded = EFI_NULL;
    EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *fs = EFI_NULL;
    EFI_STATUS status;
    status = a->Boot->HandleProtocol(image, &loaded_image_guid, (void **)&loaded);
    if (EFI_ERROR(status)) return status;
    if (!loaded || !loaded->DeviceHandle) return EFI_NOT_FOUND;
    /* Never locate an arbitrary filesystem: assets and choice are on this device. */
    status = a->Boot->HandleProtocol(loaded->DeviceHandle, &file_system_guid, (void **)&fs);
    if (EFI_ERROR(status)) return status;
    if (!fs || !fs->OpenVolume) return EFI_UNSUPPORTED;
    status = fs->OpenVolume(fs, &a->Root);
    if (!EFI_ERROR(status) && (!a->Root || !a->Root->Open || !a->Root->Close))
        return EFI_DEVICE_ERROR;
    return status;
}

static EFI_STATUS validate_assets(APP *a)
{
    static const UINT8 magic[8] = {'T','B','U','I','0','0','0','1'};
    UINT32 count, i, j, id, width, height, offset, length, seen = 0;
    UINT64 table_end, expected;
    if (a->AssetLength < 16 || !bytes_equal(a->AssetBytes, magic, 8))
        return EFI_COMPROMISED_DATA;
    count = le32(a->AssetBytes + 8);
    if (count < 10 || count > ASSET_COUNT_LIMIT || le32(a->AssetBytes + 12) != a->AssetLength)
        return EFI_COMPROMISED_DATA;
    table_end = 16ULL + (UINT64)count * 20ULL;
    if (table_end > a->AssetLength) return EFI_COMPROMISED_DATA;
    for (i = 0; i < count; ++i) {
        const UINT8 *record = a->AssetBytes + 16 + (UINTN)i * 20;
        id = le32(record); width = le32(record + 4); height = le32(record + 8);
        offset = le32(record + 12); length = le32(record + 16);
        expected = (UINT64)width * (UINT64)height * 4ULL;
        if (width == 0 || height == 0 || width > 4096 || height > 4096 ||
            expected != length || offset < table_end || offset > a->AssetLength ||
            length > a->AssetLength - offset) return EFI_COMPROMISED_DATA;
        for (j = 0; j < i; ++j) {
            const UINT8 *prior = a->AssetBytes + 16 + (UINTN)j * 20;
            UINT32 po = le32(prior + 12), pl = le32(prior + 16);
            if (id == le32(prior) || ((UINT64)offset < (UINT64)po + pl &&
                (UINT64)po < (UINT64)offset + length)) return EFI_COMPROMISED_DATA;
        }
        if (id == 1) {
            if (width != 660 || height != 620) return EFI_COMPROMISED_DATA;
            seen |= 1U;
        } else if (id == 2) {
            if (width != 490 || height != 360) return EFI_COMPROMISED_DATA;
            seen |= 2U;
        } else if (id == 3) {
            if (width != 448 || height != 56) return EFI_COMPROMISED_DATA;
            seen |= 4U;
        } else if (id >= 10 && id <= 16) {
            if (width != 448 || height != 80) return EFI_COMPROMISED_DATA;
            seen |= 1U << (id - 7U);
        } else continue;
        a->Assets[id].Width = width;
        a->Assets[id].Height = height;
        a->Assets[id].Rgba = a->AssetBytes + offset;
    }
    return seen == 1023U ? EFI_SUCCESS : EFI_COMPROMISED_DATA;
}

static EFI_STATUS load_assets(APP *a)
{
    EFI_FILE_PROTOCOL *f = EFI_NULL;
    UINT64 length = 0;
    EFI_STATUS status, closed;
    status = a->Root->Open(a->Root, &f, assets_path, EFI_FILE_MODE_READ, 0);
    if (EFI_ERROR(status)) return status;
    if (!f) return EFI_DEVICE_ERROR;
    status = get_file_size(a, f, &length);
    if (!EFI_ERROR(status) && (length < 16 || length > ASSET_LIMIT)) status = EFI_BAD_BUFFER_SIZE;
    if (!EFI_ERROR(status)) {
        a->AssetLength = (UINTN)length;
        status = a->Boot->AllocatePool(EFI_LOADER_DATA, a->AssetLength, (void **)&a->AssetBytes);
    }
    if (!EFI_ERROR(status)) status = f->SetPosition(f, 0);
    if (!EFI_ERROR(status)) status = read_exact(f, a->AssetBytes, a->AssetLength);
    if (!EFI_ERROR(status)) status = require_eof(f);
    closed = f->Close(f);
    status = keep_error(status, closed);
    return EFI_ERROR(status) ? status : validate_assets(a);
}

static BOOLEAN dimensions_valid(UINT32 w, UINT32 h)
{
    return w > 0 && h > 0 && w <= 8192 && h <= 8192 && (UINT64)w * h <= SCREEN_PIXEL_LIMIT;
}

static EFI_STATUS allocate_surface(APP *a, SURFACE *s, UINT32 w, UINT32 h)
{
    EFI_STATUS status;
    if (!dimensions_valid(w, h)) return EFI_UNSUPPORTED;
    status = a->Boot->AllocatePool(EFI_LOADER_DATA, (UINTN)w * h * 4, (void **)&s->Pixels);
    if (!EFI_ERROR(status)) { s->Width = w; s->Height = h; }
    return status;
}

static EFI_STATUS setup_display(APP *a)
{
    static const UINT32 wanted_width[3] = {1280, 1920, 2560};
    static const UINT32 wanted_height[3] = {800, 1200, 1600};
    UINT32 candidates[3] = {0xffffffffU, 0xffffffffU, 0xffffffffU};
    EFI_GRAPHICS_OUTPUT_MODE_INFORMATION *info;
    EFI_STATUS status;
    UINTN size;
    UINT32 mode, preference, w, h;
    status = a->Boot->LocateProtocol(&gop_guid, EFI_NULL, (void **)&a->Gop);
    if (EFI_ERROR(status)) return status;
    if (!a->Gop || !a->Gop->Blt || !a->Gop->QueryMode || !a->Gop->SetMode ||
        !a->Gop->Mode || !a->Gop->Mode->Info ||
        a->Gop->Mode->SizeOfInfo < sizeof(EFI_GRAPHICS_OUTPUT_MODE_INFORMATION)) return EFI_UNSUPPORTED;
    w = a->Gop->Mode->Info->HorizontalResolution;
    h = a->Gop->Mode->Info->VerticalResolution;
    a->OriginalMode = a->Gop->Mode->Mode;
    status = allocate_surface(a, &a->Saved, w, h);
    if (EFI_ERROR(status)) return status;
    status = a->Gop->Blt(a->Gop, a->Saved.Pixels, EFI_BLT_VIDEO_TO_BUFFER,
                         0, 0, 0, 0, w, h, (UINTN)w * 4);
    if (EFI_ERROR(status)) return status;
    /* Preserve a usable current mode, including PixelBltOnly. No framebuffer assumptions. */
    if (w < 1280 || h < 800) {
        if (a->Gop->Mode->MaxMode == 0 || a->Gop->Mode->MaxMode > 1024) return EFI_UNSUPPORTED;
        for (mode = 0; mode < a->Gop->Mode->MaxMode; ++mode) {
            size = 0; info = EFI_NULL;
            status = a->Gop->QueryMode(a->Gop, mode, &size, &info);
            if (!EFI_ERROR(status) && info && size >= sizeof(*info)) {
                for (preference = 0; preference < 3; ++preference) {
                    if (info->HorizontalResolution == wanted_width[preference] &&
                        info->VerticalResolution == wanted_height[preference] &&
                        candidates[preference] == 0xffffffffU) candidates[preference] = mode;
                }
            }
            if (info) {
                status = a->Boot->FreePool(info);
                if (EFI_ERROR(status)) return status;
            }
        }
        for (preference = 0; preference < 3 && candidates[preference] == 0xffffffffU; ++preference) { }
        if (preference == 3) return EFI_UNSUPPORTED; /* 1024x768 safely returns to GRUB. */
        a->ModeChanged = EFI_TRUE;
        a->DisplayTouched = EFI_TRUE;
        status = a->Gop->SetMode(a->Gop, candidates[preference]);
        if (EFI_ERROR(status)) return status;
        if (!a->Gop->Mode || !a->Gop->Mode->Info || a->Gop->Mode->SizeOfInfo < sizeof(*info))
            return EFI_DEVICE_ERROR;
        w = a->Gop->Mode->Info->HorizontalResolution;
        h = a->Gop->Mode->Info->VerticalResolution;
    }
    if (w < 1280 || h < 800 || !dimensions_valid(w, h)) return EFI_UNSUPPORTED;
    status = allocate_surface(a, &a->Base, w, h);
    if (EFI_ERROR(status)) return status;
    status = allocate_surface(a, &a->Frame, w, h);
    if (EFI_ERROR(status)) return status;
    a->MenuX = (INT32)(w / 2) - 24;
    a->MenuY = (INT32)(h / 2) - 194;
    a->CounterX = (INT32)(w / 2) - 16;
    a->CounterY = (INT32)(h / 2) + 263;
    if (a->System->ConOut && a->System->ConOut->Mode && a->System->ConOut->EnableCursor) {
        a->OriginalCursor = a->System->ConOut->Mode->CursorVisible;
        status = a->System->ConOut->EnableCursor(a->System->ConOut, EFI_FALSE);
        a->CursorChanged = !EFI_ERROR(status);
    }
    return EFI_SUCCESS;
}

static EFI_GRAPHICS_OUTPUT_BLT_PIXEL rgb(UINT8 r, UINT8 g, UINT8 b)
{
    EFI_GRAPHICS_OUTPUT_BLT_PIXEL p;
    p.Red = r; p.Green = g; p.Blue = b; p.Reserved = 0;
    return p;
}

static void rectangle(SURFACE *s, INT32 x, INT32 y, INT32 w, INT32 h,
                      EFI_GRAPHICS_OUTPUT_BLT_PIXEL color)
{
    INT32 left = x < 0 ? 0 : x, top = y < 0 ? 0 : y;
    INT32 right = x + w, bottom = y + h, xx, yy;
    if (right > (INT32)s->Width) right = (INT32)s->Width;
    if (bottom > (INT32)s->Height) bottom = (INT32)s->Height;
    for (yy = top; yy < bottom; ++yy)
        for (xx = left; xx < right; ++xx) s->Pixels[(UINTN)yy * s->Width + (UINTN)xx] = color;
}

static void rounded_rectangle(SURFACE *s, INT32 x, INT32 y, INT32 w, INT32 h,
                              INT32 radius, EFI_GRAPHICS_OUTPUT_BLT_PIXEL color)
{
    INT32 row, inset, distance;
    for (row = 0; row < h; ++row) {
        inset = 0;
        if (row < radius || row >= h - radius) {
            distance = row < radius ? radius - 1 - row : row - (h - radius);
            while (inset < radius && (radius - 1 - inset) * (radius - 1 - inset) +
                   distance * distance > radius * radius) ++inset;
        }
        rectangle(s, x + inset, y + row, w - inset * 2, 1, color);
    }
}

static void draw_asset(SURFACE *s, const ASSET *asset, INT32 x, INT32 y, UINT32 opacity)
{
    INT32 sx = x < 0 ? -x : 0, sy = y < 0 ? -y : 0;
    INT32 right = (INT32)asset->Width, bottom = (INT32)asset->Height, xx, yy;
    if (!asset->Rgba || opacity == 0) return;
    if (x + right > (INT32)s->Width) right = (INT32)s->Width - x;
    if (y + bottom > (INT32)s->Height) bottom = (INT32)s->Height - y;
    for (yy = sy; yy < bottom; ++yy) {
        const UINT8 *source = asset->Rgba + ((UINTN)yy * asset->Width + (UINTN)sx) * 4;
        if (sx >= right) continue;
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL *dest = s->Pixels + (UINTN)(y + yy) * s->Width + (UINTN)(x + sx);
        for (xx = sx; xx < right; ++xx, source += 4, ++dest) {
            UINT32 alpha = ((UINT32)source[3] * opacity + 127) / 255;
            UINT32 inverse = 255 - alpha;
            if (alpha == 0) continue;
            dest->Red = (UINT8)(((UINT32)source[0] * alpha + (UINT32)dest->Red * inverse + 127) / 255);
            dest->Green = (UINT8)(((UINT32)source[1] * alpha + (UINT32)dest->Green * inverse + 127) / 255);
            dest->Blue = (UINT8)(((UINT32)source[2] * alpha + (UINT32)dest->Blue * inverse + 127) / 255);
            dest->Reserved = 0;
        }
    }
}

static void draw_static(APP *a)
{
    UINT32 x, y, w = a->Base.Width, h = a->Base.Height;
    INT32 cx = (INT32)(w / 2), cy = (INT32)(h / 2);
    /* Bilinear pastel gradient, computed just once. */
    for (y = 0; y < h; ++y) {
        INT32 lr = 145 + (INT32)(65ULL * y / (h - 1));
        INT32 lg = 190 + (INT32)(49ULL * y / (h - 1));
        INT32 lb = 249 + (INT32)(3ULL * y / (h - 1));
        INT32 rr = 193 + (INT32)(54ULL * y / (h - 1));
        INT32 rg = 176 + (INT32)(34ULL * y / (h - 1));
        INT32 rb = 242 - (INT32)(12ULL * y / (h - 1));
        INT64 r = (INT64)lr * TBUI_FP_ONE, g = (INT64)lg * TBUI_FP_ONE, b = (INT64)lb * TBUI_FP_ONE;
        INT64 dr = (INT64)(rr - lr) * TBUI_FP_ONE / (w - 1);
        INT64 dg = (INT64)(rg - lg) * TBUI_FP_ONE / (w - 1);
        INT64 db = (INT64)(rb - lb) * TBUI_FP_ONE / (w - 1);
        for (x = 0; x < w; ++x, r += dr, g += dg, b += db)
            a->Base.Pixels[(UINTN)y * w + x] = rgb((UINT8)(r / TBUI_FP_ONE),
                (UINT8)(g / TBUI_FP_ONE), (UINT8)(b / TBUI_FP_ONE));
        a->Base.Pixels[(UINTN)y * w + w - 1] = rgb((UINT8)rr, (UINT8)rg, (UINT8)rb);
    }
    draw_asset(&a->Base, &a->Assets[1], cx - 48, cy - 308, 255);
    draw_asset(&a->Base, &a->Assets[2], cx - 584, cy - 164, 255);
    draw_asset(&a->Base, &a->Assets[3], cx - 16, cy - 276, 255);
    memcpy(a->Frame.Pixels, a->Base.Pixels, (UINTN)w * h * 4);
}

static void restore_region(APP *a, INT32 x, INT32 y, INT32 w, INT32 h)
{
    INT32 row;
    /* Every caller supplies one of the validated, fully on-screen UI rectangles. */
    for (row = 0; row < h; ++row) {
        UINTN offset = (UINTN)(y + row) * a->Frame.Width + (UINTN)x;
        memcpy(a->Frame.Pixels + offset, a->Base.Pixels + offset, (UINTN)w * 4);
    }
}

static EFI_STATUS present_region(APP *a, INT32 x, INT32 y, INT32 w, INT32 h)
{
    if (x < 0 || y < 0 || w <= 0 || h <= 0 ||
        (UINT64)(UINT32)x + (UINT32)w > a->Frame.Width ||
        (UINT64)(UINT32)y + (UINT32)h > a->Frame.Height) return EFI_INVALID_PARAMETER;
    a->DisplayTouched = EFI_TRUE;
    return a->Gop->Blt(a->Gop, a->Frame.Pixels, EFI_BLT_BUFFER_TO_VIDEO,
                       (UINTN)x, (UINTN)y, (UINTN)x, (UINTN)y, (UINTN)w, (UINTN)h,
                       (UINTN)a->Frame.Width * 4);
}

static void draw_rows(APP *a, BOOLEAN tools, UINT32 opacity, INT32 x_shift)
{
    UINT32 row, count = tools ? 3U : 4U, first = tools ? 14U : 10U;
    for (row = 0; row < count; ++row)
        draw_asset(&a->Frame, &a->Assets[first + row], a->MenuX + 8 + x_shift,
                   a->MenuY + (INT32)row * ROW_STRIDE + 16, opacity);
}

static void draw_menu(APP *a, UINT64 now)
{
    INT64 position = tbui_motion_sample(&a->Highlight, now);
    INT64 fade = tbui_motion_sample(&a->MenuFade, now);
    UINT32 opacity = (UINT32)(fade * 255 / TBUI_FP_ONE);
    INT32 main_offset = -(INT32)(fade * 8 / TBUI_FP_ONE);
    INT32 tools_offset = (INT32)((TBUI_FP_ONE - fade) * 12 / TBUI_FP_ONE);
    restore_region(a, a->MenuX, a->MenuY, MENU_WIDTH, MENU_HEIGHT);
    rounded_rectangle(&a->Frame, a->MenuX, a->MenuY + (INT32)((position + TBUI_FP_ONE / 2) / TBUI_FP_ONE),
                      MENU_WIDTH, ROW_STRIDE, 12, rgb(213, 232, 255));
    /* MenuFade always means the tools-page weight. Reversing a transition
     * samples its current weight instead of flashing either complete page. */
    draw_rows(a, EFI_FALSE, 255 - opacity, main_offset);
    draw_rows(a, EFI_TRUE, opacity, tools_offset);
}

static void draw_digit(SURFACE *s, INT32 x, INT32 y, UINT32 digit)
{
    static const UINT8 masks[10] = {0x3f,0x06,0x5b,0x4f,0x66,0x6d,0x7d,0x07,0x7f,0x6f};
    UINT8 mask = masks[digit % 10];
    EFI_GRAPHICS_OUTPUT_BLT_PIXEL color = rgb(20, 91, 158);
    if (mask & 0x01) rectangle(s, x + 4, y, 14, 4, color);
    if (mask & 0x02) rectangle(s, x + 18, y + 4, 4, 12, color);
    if (mask & 0x04) rectangle(s, x + 18, y + 20, 4, 12, color);
    if (mask & 0x08) rectangle(s, x + 4, y + 32, 14, 4, color);
    if (mask & 0x10) rectangle(s, x, y + 20, 4, 12, color);
    if (mask & 0x20) rectangle(s, x, y + 4, 4, 12, color);
    if (mask & 0x40) rectangle(s, x + 4, y + 16, 14, 4, color);
}

static void draw_counter(APP *a, INT32 seconds)
{
    restore_region(a, a->CounterX, a->CounterY, COUNTER_WIDTH, COUNTER_HEIGHT);
    if (seconds < 0) return;
    draw_digit(&a->Frame, a->CounterX + 2, a->CounterY, (UINT32)seconds / 10);
    draw_digit(&a->Frame, a->CounterX + 32, a->CounterY, (UINT32)seconds % 10);
    rectangle(&a->Frame, a->CounterX + 2, a->CounterY + 40,
              104 * seconds / TRIBOOT_TIMEOUT_SECONDS, 3, rgb(48, 149, 220));
}

static UINT64 read_tsc(void)
{
    UINT32 low, high;
    __asm__ volatile ("lfence\n\trdtsc\n\tlfence" : "=a"(low), "=d"(high) : : "memory");
    return ((UINT64)high << 32) | low;
}

static EFI_STATUS calibrate_clock(APP *a)
{
    UINT64 start, end, delta, best = ~0ULL;
    EFI_STATUS status;
    UINT32 sample;
    /* Stall is used only before the UI loop. Minimum of three 10ms samples
     * reduces calibration distortion from firmware interrupt latency. */
    for (sample = 0; sample < 3; ++sample) {
        start = read_tsc();
        status = a->Boot->Stall(10000);
        end = read_tsc();
        if (EFI_ERROR(status)) return status;
        if (end <= start) return EFI_DEVICE_ERROR;
        delta = end - start;
        if (delta < best) best = delta;
    }
    if (best < 10000 || best > 10000000000ULL) return EFI_UNSUPPORTED;
    a->Clock.TicksPer10ms = best;
    a->Clock.EpochTicks = read_tsc();
    a->Clock.LastUs = 0;
    return EFI_SUCCESS;
}

static UINT64 clock_us(APP *a)
{
    UINT64 ticks = read_tsc(), elapsed, now;
    if (ticks < a->Clock.EpochTicks) return a->Clock.LastUs;
    elapsed = ticks - a->Clock.EpochTicks;
    /* Quotient/remainder conversion avoids multiplying a long-running TSC. */
    now = (elapsed / a->Clock.TicksPer10ms) * 10000ULL +
          (elapsed % a->Clock.TicksPer10ms) * 10000ULL / a->Clock.TicksPer10ms;
    if (now < a->Clock.LastUs) now = a->Clock.LastUs;
    a->Clock.LastUs = now;
    return now;
}

static void change_menu(APP *a, BOOLEAN tools, UINT64 now)
{
    a->Tools = tools;
    a->Selection = tools ? 0U : 3U;
    tbui_motion_retarget(&a->Highlight, (INT64)a->Selection * ROW_STRIDE * TBUI_FP_ONE, now);
    tbui_motion_retarget(&a->MenuFade, tools ? TBUI_FP_ONE : 0, now);
}

static const char *selection_value(const APP *a)
{
    static const char *main_values[3] = {"windows", "macos", "ubuntu"};
    static const char *tool_values[3] = {"install", "safe", "firmware"};
    return a->Tools ? tool_values[a->Selection] : main_values[a->Selection];
}

/* Return a choice for persistence, or EFI_ABORTED for Esc from the main menu. */
static EFI_STATUS run_picker(APP *a, const char **choice)
{
    EFI_STATUS status;
    EFI_INPUT_KEY key;
    EFI_EVENT events[2];
    UINTN event_index;
    UINT64 now;
    INT32 seconds;
    BOOLEAN dirty, got_key;
    tbui_motion_init(&a->Highlight, 0);
    tbui_motion_init(&a->MenuFade, 0);
    a->Countdown = EFI_TRUE;
    a->LastCounter = TRIBOOT_TIMEOUT_SECONDS;
    now = clock_us(a);
    draw_menu(a, now);
    draw_counter(a, a->LastCounter);
    status = present_region(a, 0, 0, (INT32)a->Frame.Width, (INT32)a->Frame.Height);
    if (EFI_ERROR(status)) return status;
    a->DeadlineUs = clock_us(a) + (UINT64)TRIBOOT_TIMEOUT_SECONDS * 1000000ULL;
    events[0] = a->System->ConIn->WaitForKey;
    events[1] = a->Timer;
    for (;;) {
        now = clock_us(a);
        dirty = a->Highlight.Active || a->MenuFade.Active;
        status = a->System->ConIn->ReadKeyStroke(a->System->ConIn, &key);
        got_key = status == EFI_SUCCESS;
        if (EFI_ERROR(status) && status != EFI_NOT_READY) return status;
        if (got_key) {
            UINT32 count = a->Tools ? 3U : 4U;
            if (key.ScanCode >= 1 && key.ScanCode <= 4) {
                a->Countdown = EFI_FALSE;
                if (key.ScanCode == 1 || key.ScanCode == 4)
                    a->Selection = a->Selection == 0 ? count - 1 : a->Selection - 1;
                else a->Selection = a->Selection + 1 == count ? 0 : a->Selection + 1;
                /* Sampling happens inside retarget, not from a stale last frame. */
                tbui_motion_retarget(&a->Highlight, (INT64)a->Selection * ROW_STRIDE * TBUI_FP_ONE, now);
                dirty = EFI_TRUE;
            } else if (key.ScanCode == 23 || key.UnicodeChar == 27) {
                a->Countdown = EFI_FALSE;
                if (!a->Tools) return EFI_ABORTED;
                change_menu(a, EFI_FALSE, now);
                dirty = EFI_TRUE;
            } else if (key.UnicodeChar == 13 || key.UnicodeChar == 10) {
                a->Countdown = EFI_FALSE;
                if (!a->Tools && a->Selection == 3) {
                    change_menu(a, EFI_TRUE, now);
                    dirty = EFI_TRUE;
                } else {
                    *choice = selection_value(a);
                    return EFI_SUCCESS;
                }
            }
        }
        if (a->Countdown && now >= a->DeadlineUs) {
            *choice = "windows";
            return EFI_SUCCESS;
        }
        if (dirty) {
            draw_menu(a, now);
            status = present_region(a, a->MenuX, a->MenuY, MENU_WIDTH, MENU_HEIGHT);
            if (EFI_ERROR(status)) return status;
        }
        seconds = a->Countdown ? (INT32)((a->DeadlineUs - now + 999999ULL) / 1000000ULL) : -1;
        if (seconds != a->LastCounter) {
            draw_counter(a, seconds);
            status = present_region(a, a->CounterX, a->CounterY, COUNTER_WIDTH, COUNTER_HEIGHT);
            if (EFI_ERROR(status)) return status;
            a->LastCounter = seconds;
        }
        /* Drain queued keys without waiting, so auto-repeat never waits for an
         * animation to complete. Otherwise sleep on input OR a ~16ms timer. */
        if (!got_key) {
            status = a->Boot->WaitForEvent(2, events, &event_index);
            if (EFI_ERROR(status)) return status;
            if (event_index > 1) return EFI_DEVICE_ERROR;
        }
    }
}

static EFI_STATUS write_choice(APP *a, const char *choice)
{
    static const char prefix[] = "# GRUB Environment Block\ntriboot_choice=";
    UINT8 expected[1024], verified[1024];
    UINTN i, position = 0, amount;
    UINT64 length = 0;
    EFI_FILE_PROTOCOL *f = EFI_NULL;
    EFI_STATUS status, closed;
    for (i = 0; i < sizeof(expected); ++i) expected[i] = '#';
    for (i = 0; prefix[i]; ++i) expected[position++] = (UINT8)prefix[i];
    for (i = 0; choice[i]; ++i) {
        if (position >= sizeof(expected) - 1) return EFI_INVALID_PARAMETER;
        expected[position++] = (UINT8)choice[i];
    }
    expected[position] = '\n';
    /* Deliberately NO EFI_FILE_MODE_CREATE. Refuse to resize or create anything. */
    status = a->Root->Open(a->Root, &f, choice_path, EFI_FILE_MODE_READ | EFI_FILE_MODE_WRITE, 0);
    if (EFI_ERROR(status)) return status;
    if (!f) return EFI_DEVICE_ERROR;
    status = get_file_size(a, f, &length);
    if (!EFI_ERROR(status) && length != sizeof(expected)) status = EFI_BAD_BUFFER_SIZE;
    if (!EFI_ERROR(status)) status = f->SetPosition(f, 0);
    if (!EFI_ERROR(status)) {
        amount = sizeof(expected);
        status = f->Write(f, &amount, expected);
        if (!EFI_ERROR(status) && amount != sizeof(expected)) status = EFI_DEVICE_ERROR;
    }
    if (!EFI_ERROR(status)) status = f->Flush(f);
    closed = f->Close(f);
    status = keep_error(status, closed);
    if (EFI_ERROR(status)) return status;
    f = EFI_NULL;
    status = a->Root->Open(a->Root, &f, choice_path, EFI_FILE_MODE_READ, 0);
    if (EFI_ERROR(status)) return status;
    if (!f) return EFI_DEVICE_ERROR;
    status = get_file_size(a, f, &length);
    if (!EFI_ERROR(status) && length != sizeof(verified)) status = EFI_BAD_BUFFER_SIZE;
    if (!EFI_ERROR(status)) status = f->SetPosition(f, 0);
    if (!EFI_ERROR(status)) status = read_exact(f, verified, sizeof(verified));
    if (!EFI_ERROR(status)) status = require_eof(f);
    if (!EFI_ERROR(status) && !bytes_equal(expected, verified, sizeof(expected))) status = EFI_DEVICE_ERROR;
    closed = f->Close(f);
    return keep_error(status, closed);
}

static EFI_STATUS cleanup(APP *a, EFI_STATUS status)
{
    EFI_STATUS result;
    if (a->Timer) {
        status = keep_error(status, a->Boot->SetTimer(a->Timer, TIMER_CANCEL, 0));
        status = keep_error(status, a->Boot->CloseEvent(a->Timer));
    }
    if (a->ModeChanged) status = keep_error(status, a->Gop->SetMode(a->Gop, a->OriginalMode));
    if (a->DisplayTouched && a->Saved.Pixels && a->Gop->Mode && a->Gop->Mode->Info &&
        a->Gop->Mode->Info->HorizontalResolution == a->Saved.Width &&
        a->Gop->Mode->Info->VerticalResolution == a->Saved.Height) {
        result = a->Gop->Blt(a->Gop, a->Saved.Pixels, EFI_BLT_BUFFER_TO_VIDEO,
                            0, 0, 0, 0, a->Saved.Width, a->Saved.Height, (UINTN)a->Saved.Width * 4);
        status = keep_error(status, result);
    }
    if (a->CursorChanged)
        status = keep_error(status, a->System->ConOut->EnableCursor(a->System->ConOut, a->OriginalCursor));
    if (a->Root) status = keep_error(status, a->Root->Close(a->Root));
    if (a->Frame.Pixels) status = keep_error(status, a->Boot->FreePool(a->Frame.Pixels));
    if (a->Base.Pixels) status = keep_error(status, a->Boot->FreePool(a->Base.Pixels));
    if (a->Saved.Pixels) status = keep_error(status, a->Boot->FreePool(a->Saved.Pixels));
    if (a->AssetBytes) status = keep_error(status, a->Boot->FreePool(a->AssetBytes));
    return status;
}

UINT64 EFIAPI efi_main(EFI_HANDLE image, EFI_SYSTEM_TABLE *system)
{
    APP app;
    EFI_STATUS status;
    const char *choice = EFI_NULL;
    memset(&app, 0, sizeof(app));
    if (!system || system->Hdr.Signature != EFI_SYSTEM_TABLE_SIGNATURE ||
        system->Hdr.HeaderSize < sizeof(EFI_SYSTEM_TABLE) || !system->BootServices ||
        system->BootServices->Hdr.Signature != EFI_BOOT_SERVICES_SIGNATURE ||
        system->BootServices->Hdr.HeaderSize < TBUI_OFFSETOF(EFI_BOOT_SERVICES, LocateProtocol) + sizeof(void *) ||
        !system->ConIn || !system->ConIn->ReadKeyStroke || !system->ConIn->WaitForKey)
        return EFI_INVALID_PARAMETER;
    app.System = system;
    app.Boot = system->BootServices;
    if (!app.Boot->AllocatePool || !app.Boot->FreePool || !app.Boot->HandleProtocol ||
        !app.Boot->LocateProtocol || !app.Boot->CreateEvent || !app.Boot->SetTimer ||
        !app.Boot->CloseEvent || !app.Boot->WaitForEvent || !app.Boot->Stall) return EFI_UNSUPPORTED;
    status = open_own_volume(&app, image);
    if (!EFI_ERROR(status)) status = load_assets(&app);
    if (!EFI_ERROR(status)) status = setup_display(&app);
    if (!EFI_ERROR(status)) {
        draw_static(&app);
        status = calibrate_clock(&app);
    }
    if (!EFI_ERROR(status)) status = app.Boot->CreateEvent(EVT_TIMER, TPL_APPLICATION, EFI_NULL, EFI_NULL, &app.Timer);
    if (!EFI_ERROR(status)) status = app.Boot->SetTimer(app.Timer, TIMER_PERIODIC, 160000ULL);
    if (!EFI_ERROR(status)) status = run_picker(&app, &choice);
    if (!EFI_ERROR(status)) status = choice ? write_choice(&app, choice) : EFI_ABORTED;
    return cleanup(&app, status);
}

/* Zig's UEFI target uses the conventional EfiMain linker entry. */
UINT64 EFIAPI EfiMain(EFI_HANDLE image, EFI_SYSTEM_TABLE *system)
{
    return efi_main(image, system);
}
