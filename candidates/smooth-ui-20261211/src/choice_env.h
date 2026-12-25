#ifndef TBUI_CHOICE_ENV_H
#define TBUI_CHOICE_ENV_H
#include "efi_min.h"

#define TBUI_ENV_SIZE 1024U
#define TBUI_CHOICE_NONE 3U
#define TBUI_CHOICE_INVALID 7U

typedef struct {
    UINT32 Choice, DefaultSelection;
    BOOLEAN HasDefault;
} TBUI_ENV;

static inline BOOLEAN tbui_text_equal(const char *a,const char *b)
{
    while(*a && *b) if(*a++!=*b++) return EFI_FALSE;
    return *a==*b;
}
static inline const char *tbui_choice_name(UINT32 index)
{
    static const char *const names[7]={"windows","macos","ubuntu","none","install","safe","firpe"};
    return index<7?names[index]:"none";
}
static inline UINT32 tbui_choice_index(const char *name)
{
    UINT32 i;
    if(name) for(i=0;i<7;++i) if(tbui_text_equal(name,tbui_choice_name(i))) return i;
    return TBUI_CHOICE_INVALID;
}
static inline BOOLEAN tbui_bytes_equal(const UINT8 *bytes,const char *text,UINTN size)
{
    UINTN i;
    for(i=0;i<size;++i) if(bytes[i]!=(UINT8)text[i]) return EFI_FALSE;
    return EFI_TRUE;
}
static inline BOOLEAN tbui_env_key(const UINT8 *line,UINTN size,const char *key)
{
    UINTN n=0;
    while(key[n]) ++n;
    return size>=n && tbui_bytes_equal(line,key,n);
}
static inline UINT32 tbui_env_value(const UINT8 *bytes,UINTN size,UINT32 limit)
{
    UINT32 i;
    UINTN n;
    for(i=0;i<limit;++i) {
        const char *name=tbui_choice_name(i);
        for(n=0;name[n];++n) { }
        if(size==n && tbui_bytes_equal(bytes,name,n)) return i;
    }
    return TBUI_CHOICE_INVALID;
}
/* Validate a fixed-size GRUB block before any write. Only the two owned keys
 * affect behavior. Other well-formed records are kept byte-for-byte on update.
 * Invalid/missing persistent values select Windows, just like the GRUB wrapper. */
static inline EFI_STATUS tbui_env_parse(const UINT8 *block,UINTN size,TBUI_ENV *env)
{
    static const char header[]="# GRUB Environment Block\n";
    UINTN pos=sizeof(header)-1,start,end,eq,i;
    UINT32 index;
    BOOLEAN seen_choice=EFI_FALSE,seen_default=EFI_FALSE;
    if(!block || !env || size!=TBUI_ENV_SIZE) return EFI_BAD_BUFFER_SIZE;
    env->Choice=TBUI_CHOICE_NONE; env->DefaultSelection=0; env->HasDefault=EFI_FALSE;
    if(!tbui_bytes_equal(block,header,sizeof(header)-1)) return EFI_COMPROMISED_DATA;
    while(pos<size && block[pos]!='#') {
        start=pos; eq=size;
        while(pos<size && block[pos]!='\n') {
            if(block[pos]<32 || block[pos]>126) return EFI_COMPROMISED_DATA;
            if(block[pos]=='=' && eq==size) eq=pos;
            ++pos;
        }
        if(pos==size || eq==size || eq==start) return EFI_COMPROMISED_DATA;
        end=pos++;
        for(i=start;i<eq;++i) {
            UINT8 c=block[i];
            if(!((c>='a' && c<='z') || (c>='A' && c<='Z') || c=='_' ||
                 (i>start && c>='0' && c<='9'))) return EFI_COMPROMISED_DATA;
        }
        if(tbui_env_key(block+start,end-start,"triboot_choice=")) {
            if(seen_choice) return EFI_COMPROMISED_DATA;
            env->Choice=tbui_env_value(block+eq+1,end-eq-1,7); seen_choice=EFI_TRUE;
        } else if(tbui_env_key(block+start,end-start,"triboot_default=")) {
            if(seen_default) return EFI_COMPROMISED_DATA;
            seen_default=EFI_TRUE;
            index=tbui_env_value(block+eq+1,end-eq-1,3);
            if(index<3) { env->DefaultSelection=index; env->HasDefault=EFI_TRUE; }
        }
    }
    if(!seen_choice) return EFI_COMPROMISED_DATA;
    for(;pos<size;++pos) if(block[pos]!='#') return EFI_COMPROMISED_DATA;
    return EFI_SUCCESS;
}
static inline EFI_STATUS tbui_env_build(UINT8 *block,UINTN size,UINT32 choice,UINT32 selection)
{
    static const char prefix[]="# GRUB Environment Block\ntriboot_choice=";
    static const char default_key[]="\ntriboot_default=";
    const char *parts[4];
    UINTN i,j,pos=0;
    if(!block || size!=TBUI_ENV_SIZE || choice>=7 || selection>=3) return EFI_INVALID_PARAMETER;
    parts[0]=prefix; parts[1]=tbui_choice_name(choice); parts[2]=default_key; parts[3]=tbui_choice_name(selection);
    for(i=0;i<size;++i) block[i]='#';
    for(i=0;i<4;++i) for(j=0;parts[i][j];++j) {
        if(pos>=size-1) return EFI_BAD_BUFFER_SIZE;
        block[pos++]=(UINT8)parts[i][j];
    }
    block[pos]='\n';
    return EFI_SUCCESS;
}
static inline EFI_STATUS tbui_env_update(UINT8 *output,const UINT8 *current,UINTN size,UINT32 choice,UINT32 selection)
{
    TBUI_ENV env;
    UINTN pos=sizeof("# GRUB Environment Block\n")-1,start,end,dest=pos,i;
    EFI_STATUS status=tbui_env_parse(current,size,&env);
    if(EFI_ERROR(status)) return status;
    if(output==current) return EFI_INVALID_PARAMETER;
    status=tbui_env_build(output,size,choice,selection);
    if(EFI_ERROR(status)) return status;
    while(dest<size && output[dest]!='#') ++dest;
    while(pos<size && current[pos]!='#') {
        start=pos;
        while(pos<size && current[pos]!='\n') ++pos;
        end=++pos;
        if(tbui_env_key(current+start,end-start,"triboot_choice=") ||
           tbui_env_key(current+start,end-start,"triboot_default=")) continue;
        if(end-start>size-dest) return EFI_BAD_BUFFER_SIZE;
        for(i=start;i<end;++i) output[dest++]=current[i];
    }
    return EFI_SUCCESS;
}

/* Only a reported-valid control state denotes the shortcut. */
static inline BOOLEAN tbui_control_pressed(const EFI_KEY_DATA *key)
{
    UINT32 state=key->KeyState.KeyShiftState;
    return (state&EFI_SHIFT_STATE_VALID) && (state&(EFI_LEFT_CONTROL_PRESSED|EFI_RIGHT_CONTROL_PRESSED));
}
#endif
