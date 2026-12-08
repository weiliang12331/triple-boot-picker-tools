#ifndef TBUI_EFI_MIN_H
#define TBUI_EFI_MIN_H

/* Minimal UEFI 2.x declarations for x86_64, deliberately without SDK/libc. */
typedef unsigned char UINT8;
typedef unsigned short UINT16;
typedef unsigned int UINT32;
typedef unsigned long long UINT64;
typedef signed int INT32;
typedef signed long long INT64;
typedef UINT64 UINTN;
typedef UINT16 CHAR16;
typedef UINT8 BOOLEAN;
typedef UINT64 EFI_STATUS;
typedef void *EFI_HANDLE;
typedef void *EFI_EVENT;
typedef UINT64 EFI_PHYSICAL_ADDRESS;
typedef UINTN EFI_TPL;

#if defined(__clang__) || defined(__GNUC__)
#define EFIAPI __attribute__((ms_abi))
#else
#define EFIAPI
#endif
#define EFI_NULL ((void *)0)
#define EFI_FALSE ((BOOLEAN)0)
#define EFI_TRUE ((BOOLEAN)1)
#define EFI_ERROR_BIT 0x8000000000000000ULL
#define EFIERR(n) (EFI_ERROR_BIT | (UINT64)(n))
#define EFI_ERROR(s) (((EFI_STATUS)(s) & EFI_ERROR_BIT) != 0)
#define EFI_SUCCESS ((EFI_STATUS)0)
#define EFI_INVALID_PARAMETER EFIERR(2)
#define EFI_UNSUPPORTED EFIERR(3)
#define EFI_BAD_BUFFER_SIZE EFIERR(4)
#define EFI_BUFFER_TOO_SMALL EFIERR(5)
#define EFI_NOT_READY EFIERR(6)
#define EFI_DEVICE_ERROR EFIERR(7)
#define EFI_OUT_OF_RESOURCES EFIERR(9)
#define EFI_NOT_FOUND EFIERR(14)
#define EFI_ABORTED EFIERR(21)
#define EFI_COMPROMISED_DATA EFIERR(33)
#define EFI_LOADER_DATA 2U
#define EVT_TIMER 0x80000000U
#define TPL_APPLICATION 4U
#define TIMER_CANCEL 0U
#define TIMER_PERIODIC 1U
#define EFI_FILE_MODE_READ 0x0000000000000001ULL
#define EFI_FILE_MODE_WRITE 0x0000000000000002ULL
#define EFI_FILE_DIRECTORY 0x10ULL
#define EFI_SYSTEM_TABLE_SIGNATURE 0x5453595320494249ULL
#define EFI_BOOT_SERVICES_SIGNATURE 0x56524553544F4F42ULL
#define TBUI_OFFSETOF(t, m) __builtin_offsetof(t, m)

_Static_assert(sizeof(UINT8) == 1 && sizeof(UINT16) == 2 &&
               sizeof(UINT32) == 4 && sizeof(UINT64) == 8,
               "UEFI integer widths");
_Static_assert(sizeof(void *) == 8 && sizeof(UINTN) == 8,
               "This implementation requires an x86_64 target");

typedef struct {
    UINT32 Data1;
    UINT16 Data2;
    UINT16 Data3;
    UINT8 Data4[8];
} EFI_GUID;

typedef struct {
    UINT64 Signature;
    UINT32 Revision;
    UINT32 HeaderSize;
    UINT32 CRC32;
    UINT32 Reserved;
} EFI_TABLE_HEADER;

typedef struct {
    UINT16 ScanCode;
    CHAR16 UnicodeChar;
} EFI_INPUT_KEY;

#define EFI_SHIFT_STATE_VALID 0x80000000U
#define EFI_RIGHT_CONTROL_PRESSED 0x00000004U
#define EFI_LEFT_CONTROL_PRESSED 0x00000008U

typedef struct {
    UINT32 KeyShiftState;
    UINT8 KeyToggleState;
} EFI_KEY_STATE;

typedef struct {
    EFI_INPUT_KEY Key;
    EFI_KEY_STATE KeyState;
} EFI_KEY_DATA;

typedef struct EFI_SIMPLE_TEXT_INPUT_PROTOCOL EFI_SIMPLE_TEXT_INPUT_PROTOCOL;
struct EFI_SIMPLE_TEXT_INPUT_PROTOCOL {
    EFI_STATUS (EFIAPI *Reset)(EFI_SIMPLE_TEXT_INPUT_PROTOCOL *, BOOLEAN);
    EFI_STATUS (EFIAPI *ReadKeyStroke)(EFI_SIMPLE_TEXT_INPUT_PROTOCOL *, EFI_INPUT_KEY *);
    EFI_EVENT WaitForKey;
};

typedef struct EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL;
struct EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL {
    EFI_STATUS (EFIAPI *Reset)(EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *, BOOLEAN);
    EFI_STATUS (EFIAPI *ReadKeyStrokeEx)(EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL *, EFI_KEY_DATA *);
    EFI_EVENT WaitForKeyEx;
    void *SetState;
    void *RegisterKeyNotify;
    void *UnregisterKeyNotify;
};

typedef struct {
    INT32 MaxMode;
    INT32 Mode;
    INT32 Attribute;
    INT32 CursorColumn;
    INT32 CursorRow;
    BOOLEAN CursorVisible;
    UINT8 Padding[3];
} EFI_SIMPLE_TEXT_OUTPUT_MODE;

typedef struct EFI_SIMPLE_TEXT_OUTPUT_PROTOCOL EFI_SIMPLE_TEXT_OUTPUT_PROTOCOL;
struct EFI_SIMPLE_TEXT_OUTPUT_PROTOCOL {
    void *Reset;
    EFI_STATUS (EFIAPI *OutputString)(EFI_SIMPLE_TEXT_OUTPUT_PROTOCOL *, CHAR16 *);
    void *TestString;
    void *QueryMode;
    void *SetMode;
    void *SetAttribute;
    void *ClearScreen;
    void *SetCursorPosition;
    EFI_STATUS (EFIAPI *EnableCursor)(EFI_SIMPLE_TEXT_OUTPUT_PROTOCOL *, BOOLEAN);
    EFI_SIMPLE_TEXT_OUTPUT_MODE *Mode;
};

typedef struct EFI_BOOT_SERVICES EFI_BOOT_SERVICES;
struct EFI_BOOT_SERVICES {
    EFI_TABLE_HEADER Hdr;                         /* 0x000 */
    void *RaiseTPL;                                /* 0x018 */
    void *RestoreTPL;                              /* 0x020 */
    void *AllocatePages;                           /* 0x028 */
    void *FreePages;                               /* 0x030 */
    void *GetMemoryMap;                            /* 0x038 */
    EFI_STATUS (EFIAPI *AllocatePool)(UINT32, UINTN, void **); /* 0x040 */
    EFI_STATUS (EFIAPI *FreePool)(void *);           /* 0x048 */
    EFI_STATUS (EFIAPI *CreateEvent)(UINT32, EFI_TPL, void *, void *, EFI_EVENT *); /* 0x050 */
    EFI_STATUS (EFIAPI *SetTimer)(EFI_EVENT, UINT32, UINT64); /* 0x058 */
    EFI_STATUS (EFIAPI *WaitForEvent)(UINTN, EFI_EVENT *, UINTN *); /* 0x060 */
    void *SignalEvent;                             /* 0x068 */
    EFI_STATUS (EFIAPI *CloseEvent)(EFI_EVENT);      /* 0x070 */
    EFI_STATUS (EFIAPI *CheckEvent)(EFI_EVENT);      /* 0x078 */
    void *InstallProtocolInterface;                /* 0x080 */
    void *ReinstallProtocolInterface;              /* 0x088 */
    void *UninstallProtocolInterface;              /* 0x090 */
    EFI_STATUS (EFIAPI *HandleProtocol)(EFI_HANDLE, EFI_GUID *, void **); /* 0x098 */
    void *Reserved;                                /* 0x0a0 */
    void *RegisterProtocolNotify;                  /* 0x0a8 */
    void *LocateHandle;                            /* 0x0b0 */
    void *LocateDevicePath;                        /* 0x0b8 */
    void *InstallConfigurationTable;               /* 0x0c0 */
    void *LoadImage;                               /* 0x0c8 */
    void *StartImage;                              /* 0x0d0: intentionally never used */
    void *Exit;                                    /* 0x0d8 */
    void *UnloadImage;                             /* 0x0e0 */
    void *ExitBootServices;                        /* 0x0e8: intentionally never used */
    void *GetNextMonotonicCount;                    /* 0x0f0 */
    EFI_STATUS (EFIAPI *Stall)(UINTN);              /* 0x0f8 */
    void *SetWatchdogTimer;                        /* 0x100 */
    void *ConnectController;                       /* 0x108 */
    void *DisconnectController;                    /* 0x110 */
    void *OpenProtocol;                            /* 0x118 */
    void *CloseProtocol;                           /* 0x120 */
    void *OpenProtocolInformation;                 /* 0x128 */
    void *ProtocolsPerHandle;                      /* 0x130 */
    EFI_STATUS (EFIAPI *LocateHandleBuffer)(UINT32, EFI_GUID *, void *, UINTN *, EFI_HANDLE **); /* 0x138 */
    EFI_STATUS (EFIAPI *LocateProtocol)(EFI_GUID *, void *, void **); /* 0x140 */
    void *InstallMultipleProtocolInterfaces;       /* 0x148 */
    void *UninstallMultipleProtocolInterfaces;     /* 0x150 */
    void *CalculateCrc32;                          /* 0x158 */
    void *CopyMem;                                 /* 0x160 */
    void *SetMem;                                  /* 0x168 */
    void *CreateEventEx;                           /* 0x170 */
};

typedef struct EFI_SYSTEM_TABLE EFI_SYSTEM_TABLE;
struct EFI_SYSTEM_TABLE {
    EFI_TABLE_HEADER Hdr;
    CHAR16 *FirmwareVendor;
    UINT32 FirmwareRevision;
    UINT32 Padding;
    EFI_HANDLE ConsoleInHandle;
    EFI_SIMPLE_TEXT_INPUT_PROTOCOL *ConIn;
    EFI_HANDLE ConsoleOutHandle;
    EFI_SIMPLE_TEXT_OUTPUT_PROTOCOL *ConOut;
    EFI_HANDLE StandardErrorHandle;
    EFI_SIMPLE_TEXT_OUTPUT_PROTOCOL *StdErr;
    void *RuntimeServices;                         /* Intentionally never used. */
    EFI_BOOT_SERVICES *BootServices;
    UINTN NumberOfTableEntries;
    void *ConfigurationTable;
};

typedef struct {
    UINT32 Revision;
    UINT32 Padding;
    EFI_HANDLE ParentHandle;
    EFI_SYSTEM_TABLE *SystemTable;
    EFI_HANDLE DeviceHandle;
    void *FilePath;
    void *Reserved;
    UINT32 LoadOptionsSize;
    UINT32 Padding2;
    void *LoadOptions;
    void *ImageBase;
    UINT64 ImageSize;
    UINT32 ImageCodeType;
    UINT32 ImageDataType;
    void *Unload;
} EFI_LOADED_IMAGE_PROTOCOL;

typedef struct EFI_FILE_PROTOCOL EFI_FILE_PROTOCOL;
struct EFI_FILE_PROTOCOL {
    UINT64 Revision;
    EFI_STATUS (EFIAPI *Open)(EFI_FILE_PROTOCOL *, EFI_FILE_PROTOCOL **, CHAR16 *, UINT64, UINT64);
    EFI_STATUS (EFIAPI *Close)(EFI_FILE_PROTOCOL *);
    void *Delete;
    EFI_STATUS (EFIAPI *Read)(EFI_FILE_PROTOCOL *, UINTN *, void *);
    EFI_STATUS (EFIAPI *Write)(EFI_FILE_PROTOCOL *, UINTN *, void *);
    void *GetPosition;
    EFI_STATUS (EFIAPI *SetPosition)(EFI_FILE_PROTOCOL *, UINT64);
    EFI_STATUS (EFIAPI *GetInfo)(EFI_FILE_PROTOCOL *, EFI_GUID *, UINTN *, void *);
    void *SetInfo;
    EFI_STATUS (EFIAPI *Flush)(EFI_FILE_PROTOCOL *);
    void *OpenEx;
    void *ReadEx;
    void *WriteEx;
    void *FlushEx;
};

typedef struct EFI_SIMPLE_FILE_SYSTEM_PROTOCOL EFI_SIMPLE_FILE_SYSTEM_PROTOCOL;
struct EFI_SIMPLE_FILE_SYSTEM_PROTOCOL {
    UINT64 Revision;
    EFI_STATUS (EFIAPI *OpenVolume)(EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *, EFI_FILE_PROTOCOL **);
};

typedef struct {
    UINT16 Year;
    UINT8 Month, Day, Hour, Minute, Second, Pad1;
    UINT32 Nanosecond;
    short TimeZone;
    UINT8 Daylight, Pad2;
} EFI_TIME;

typedef struct {
    UINT64 Size;
    UINT64 FileSize;
    UINT64 PhysicalSize;
    EFI_TIME CreateTime;
    EFI_TIME LastAccessTime;
    EFI_TIME ModificationTime;
    UINT64 Attribute;
    CHAR16 FileName[1];
} EFI_FILE_INFO;

typedef struct {
    UINT8 Blue;
    UINT8 Green;
    UINT8 Red;
    UINT8 Reserved;
} EFI_GRAPHICS_OUTPUT_BLT_PIXEL;

typedef struct {
    UINT32 RedMask, GreenMask, BlueMask, ReservedMask;
} EFI_PIXEL_BITMASK;

typedef struct {
    UINT32 Version;
    UINT32 HorizontalResolution;
    UINT32 VerticalResolution;
    UINT32 PixelFormat;
    EFI_PIXEL_BITMASK PixelInformation;
    UINT32 PixelsPerScanLine;
} EFI_GRAPHICS_OUTPUT_MODE_INFORMATION;

typedef struct {
    UINT32 MaxMode;
    UINT32 Mode;
    EFI_GRAPHICS_OUTPUT_MODE_INFORMATION *Info;
    UINTN SizeOfInfo;
    EFI_PHYSICAL_ADDRESS FrameBufferBase;
    UINTN FrameBufferSize;
} EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE;

typedef struct EFI_GRAPHICS_OUTPUT_PROTOCOL EFI_GRAPHICS_OUTPUT_PROTOCOL;
struct EFI_GRAPHICS_OUTPUT_PROTOCOL {
    EFI_STATUS (EFIAPI *QueryMode)(EFI_GRAPHICS_OUTPUT_PROTOCOL *, UINT32, UINTN *, EFI_GRAPHICS_OUTPUT_MODE_INFORMATION **);
    EFI_STATUS (EFIAPI *SetMode)(EFI_GRAPHICS_OUTPUT_PROTOCOL *, UINT32);
    EFI_STATUS (EFIAPI *Blt)(EFI_GRAPHICS_OUTPUT_PROTOCOL *, EFI_GRAPHICS_OUTPUT_BLT_PIXEL *, UINT32,
                           UINTN, UINTN, UINTN, UINTN, UINTN, UINTN, UINTN);
    EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE *Mode;
};
#define EFI_BLT_VIDEO_TO_BUFFER 1U
#define EFI_BLT_BUFFER_TO_VIDEO 2U

_Static_assert(sizeof(EFI_TABLE_HEADER) == 24, "UEFI table header");
_Static_assert(sizeof(EFI_GUID) == 16, "UEFI GUID");
_Static_assert(sizeof(EFI_KEY_STATE) == 8, "EFI key state ABI");
_Static_assert(sizeof(EFI_KEY_DATA) == 12 && TBUI_OFFSETOF(EFI_KEY_DATA, KeyState) == 4, "EFI key data ABI");
_Static_assert(TBUI_OFFSETOF(EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL, WaitForKeyEx) == 16 &&
               sizeof(EFI_SIMPLE_TEXT_INPUT_EX_PROTOCOL) == 48, "Simple Text Input Ex ABI");
_Static_assert(TBUI_OFFSETOF(EFI_SYSTEM_TABLE, ConIn) == 48, "SystemTable.ConIn");
_Static_assert(TBUI_OFFSETOF(EFI_SYSTEM_TABLE, BootServices) == 96, "SystemTable.BootServices");
_Static_assert(sizeof(EFI_SYSTEM_TABLE) == 120, "SystemTable size");
_Static_assert(TBUI_OFFSETOF(EFI_BOOT_SERVICES, AllocatePool) == 64, "BootServices.AllocatePool");
_Static_assert(TBUI_OFFSETOF(EFI_BOOT_SERVICES, CreateEvent) == 80, "BootServices.CreateEvent");
_Static_assert(TBUI_OFFSETOF(EFI_BOOT_SERVICES, SetTimer) == 88, "BootServices.SetTimer");
_Static_assert(TBUI_OFFSETOF(EFI_BOOT_SERVICES, WaitForEvent) == 96, "BootServices.WaitForEvent");
_Static_assert(TBUI_OFFSETOF(EFI_BOOT_SERVICES, HandleProtocol) == 152, "BootServices.HandleProtocol");
_Static_assert(TBUI_OFFSETOF(EFI_BOOT_SERVICES, Stall) == 248, "BootServices.Stall");
_Static_assert(TBUI_OFFSETOF(EFI_BOOT_SERVICES, LocateProtocol) == 320, "BootServices.LocateProtocol");
_Static_assert(sizeof(EFI_BOOT_SERVICES) == 376, "BootServices size");
_Static_assert(TBUI_OFFSETOF(EFI_LOADED_IMAGE_PROTOCOL, DeviceHandle) == 24, "LoadedImage.DeviceHandle");
_Static_assert(TBUI_OFFSETOF(EFI_FILE_PROTOCOL, Read) == 32, "File.Read");
_Static_assert(TBUI_OFFSETOF(EFI_FILE_PROTOCOL, SetPosition) == 56, "File.SetPosition");
_Static_assert(TBUI_OFFSETOF(EFI_FILE_PROTOCOL, Flush) == 80, "File.Flush");
_Static_assert(sizeof(EFI_TIME) == 16, "EFI_TIME size");
_Static_assert(TBUI_OFFSETOF(EFI_FILE_INFO, FileName) == 80, "FileInfo.FileName");
_Static_assert(TBUI_OFFSETOF(EFI_GRAPHICS_OUTPUT_PROTOCOL, Mode) == 24, "GOP.Mode");
_Static_assert(sizeof(EFI_GRAPHICS_OUTPUT_MODE_INFORMATION) == 36, "GOP mode info size");
_Static_assert(sizeof(EFI_GRAPHICS_OUTPUT_BLT_PIXEL) == 4, "GOP BLT pixel size");

#endif
