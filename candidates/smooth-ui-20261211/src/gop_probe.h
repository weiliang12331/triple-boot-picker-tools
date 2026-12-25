#ifndef TBUI_GOP_PROBE_H
#define TBUI_GOP_PROBE_H
#if TRIBOOT_SCREEN_DIAGNOSTICS
/* Metadata-only probe. No BAR/MMIO, I/O ports, attributes or device writes. */
_Static_assert(TBUI_OFFSETOF(PCI_IO,PciRead)==48, "PCI config Read ABI");
_Static_assert(TBUI_OFFSETOF(PCI_IO,GetLocation)==112, "PCI GetLocation ABI");
typedef EFI_STATUS (EFIAPI *TBUI_LOCATE_DEVICE_PATH)(EFI_GUID *,void **,EFI_HANDLE *);
static EFI_GUID tbui_device_path_guid={0x09576e91U,0x6d3fU,0x11d2U,{0x8e,0x39,0x00,0xa0,0xc9,0x69,0x72,0x3b}};
static UINTN probe_path_size(const UINT8 *path)
{
    UINTN offset=0;
    if(!path) return 0;
    while(offset<=4092) {
        UINTN length=(UINTN)path[offset+2]+((UINTN)path[offset+3]<<8);
        if(length<4 || length>4096-offset) return 0;
        if(path[offset]==0x7f) return path[offset+1]==0xff && length==4?offset+4:0;
        offset+=length;
    }
    return 0;
}
static BOOLEAN probe_path_boundary(const UINT8 *path,UINTN size,const void *remaining)
{
    UINTN offset=0,target;
    if((UINTN)remaining<=(UINTN)path || (UINTN)remaining>=(UINTN)path+size) return EFI_FALSE;
    target=(UINTN)remaining-(UINTN)path;
    while(offset<size) {
        if(offset==target) return EFI_TRUE;
        offset+=(UINTN)path[offset+2]+((UINTN)path[offset+3]<<8);
    }
    return EFI_FALSE;
}
static void probe_handle_identity(APP *a,EFI_HANDLE gop_handle)
{
    PCI_IO *pci=EFI_NULL;
    EFI_HANDLE controller=gop_handle;
    UINT8 *path=EFI_NULL;
    void *remaining;
    UINTN path_size;
    EFI_STATUS status;
    status=a->Boot->HandleProtocol(controller,&pci_io_guid,(void **)&pci);
    if(!EFI_ERROR(status) && pci) a->ProbeAssociation=1;
    else {
        if(!a->Boot->LocateDevicePath) { a->ProbeStatus=EFI_UNSUPPORTED; return; }
        status=a->Boot->HandleProtocol(gop_handle,&tbui_device_path_guid,(void **)&path);
        if(EFI_ERROR(status) || !path) { a->ProbeStatus=EFI_ERROR(status)?status:EFI_NOT_FOUND; return; }
        path_size=probe_path_size(path);
        if(!path_size) { a->ProbeStatus=EFI_COMPROMISED_DATA; return; }
        remaining=path; controller=EFI_NULL;
        status=((TBUI_LOCATE_DEVICE_PATH)a->Boot->LocateDevicePath)(&pci_io_guid,&remaining,&controller);
        if(EFI_ERROR(status) || !controller || !probe_path_boundary(path,path_size,remaining)) {
            a->ProbeStatus=EFI_ERROR(status)?status:EFI_NOT_FOUND; return;
        }
        pci=EFI_NULL;
        status=a->Boot->HandleProtocol(controller,&pci_io_guid,(void **)&pci);
        if(!EFI_ERROR(status) && pci) a->ProbeAssociation=2;
    }
    if(EFI_ERROR(status) || !pci || !pci->PciRead) {
        a->ProbeStatus=EFI_ERROR(status)?status:EFI_UNSUPPORTED; return;
    }
    status=pci->PciRead(pci,2,0,1,&a->ProbePciId);
    if(EFI_ERROR(status) || !(a->ProbePciId&65535U) || (a->ProbePciId&65535U)==65535U) {
        a->ProbeStatus=EFI_ERROR(status)?status:EFI_NOT_FOUND; return;
    }
    status=pci->PciRead(pci,2,8,1,&a->ProbeClassRevision);
    if(EFI_ERROR(status) || (a->ProbeClassRevision>>24)!=3U) {
        a->ProbeStatus=EFI_ERROR(status)?status:EFI_UNSUPPORTED; return;
    }
    a->ProbePciKnown=EFI_TRUE; a->ProbeStatus=EFI_SUCCESS;
    if(pci->GetLocation && !EFI_ERROR(pci->GetLocation(pci,&a->ProbeSegment,&a->ProbeBus,&a->ProbeDevice,&a->ProbeFunction)))
        a->ProbeLocationKnown=EFI_TRUE;
}
static BOOLEAN probe_same_framebuffer(EFI_GRAPHICS_OUTPUT_PROTOCOL *selected,EFI_GRAPHICS_OUTPUT_PROTOCOL *other)
{
    EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE *m,*n;
    EFI_GRAPHICS_OUTPUT_MODE_INFORMATION *x,*y;
    if(!valid_gop(selected) || !valid_gop(other)) return EFI_FALSE;
    m=selected->Mode; n=other->Mode; x=m->Info; y=n->Info;
    if(!m->FrameBufferBase || x->PixelFormat==3 || m->FrameBufferSize<(UINT64)x->PixelsPerScanLine*x->VerticalResolution*4)
        return EFI_FALSE;
    return m->FrameBufferBase==n->FrameBufferBase && m->FrameBufferSize==n->FrameBufferSize &&
        x->HorizontalResolution==y->HorizontalResolution && x->VerticalResolution==y->VerticalResolution &&
        x->PixelsPerScanLine==y->PixelsPerScanLine && x->PixelFormat==y->PixelFormat &&
        bytes_equal(&x->PixelInformation,&y->PixelInformation,sizeof(x->PixelInformation));
}
static void probe_gop_identity(APP *a)
{
    EFI_HANDLE *handles=EFI_NULL,match=EFI_NULL;
    EFI_GRAPHICS_OUTPUT_PROTOCOL *g=EFI_NULL;
    EFI_STATUS status;
    UINTN count=0,i,matches=0;
    BOOLEAN complete=EFI_TRUE;
    if(a->ProbeDone) return;
    a->ProbeDone=EFI_TRUE;
    probe_handle_identity(a,a->GopHandle);
    if(a->ProbePciKnown || !a->Boot->LocateHandleBuffer || !valid_gop(a->Gop)) return;
    /* Console splitters may publish a proxy GOP with no device path. Only an
     * unambiguous GOP alias of the very same current framebuffer is a candidate.
     * This proves an association, never a physical pipe or panel route. */
    status=a->Boot->LocateHandleBuffer(BY_PROTOCOL,&gop_guid,EFI_NULL,&count,&handles);
    if(!EFI_ERROR(status) && handles && count && count<=1024) {
        for(i=0;i<count;++i) {
            if(handles[i]==a->GopHandle) continue;
            g=EFI_NULL;
            status=a->Boot->HandleProtocol(handles[i],&gop_guid,(void **)&g);
            if(EFI_ERROR(status) || !valid_gop(g)) { complete=EFI_FALSE; continue; }
            if(probe_same_framebuffer(a->Gop,g)) { match=handles[i];++matches; }
        }
    }
    if(handles) {
        status=app_free(a,handles);
        if(EFI_ERROR(status)) { a->ProbeStatus=status; return; }
    }
    if(!complete || matches!=1) return;
    a->ProbeAssociation=0;
    probe_handle_identity(a,match);
    if(a->ProbePciKnown) a->ProbeAssociation=3;
    else { a->ProbeAssociation=0; a->ProbeLocationKnown=EFI_FALSE; }
}
#endif
#endif
