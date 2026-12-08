"""Read actual UEFI boot variables once; never set firmware variables."""
from pathlib import Path
from datetime import datetime
from ctypes import wintypes
import ctypes, hashlib, json, struct, uuid
BASE=Path(__file__).resolve().parent
OUT=BASE/'boot-final-20261207'
GLOBAL='{8BE4DF61-93CA-11D2-AA0D-00E098032B8C}'
class LUID(ctypes.Structure):
    _fields_=[('LowPart',wintypes.DWORD),('HighPart',wintypes.LONG)]
class LA(ctypes.Structure):
    _fields_=[('Luid',LUID),('Attributes',wintypes.DWORD)]
class TP(ctypes.Structure):
    _fields_=[('PrivilegeCount',wintypes.DWORD),('Privileges',LA*1)]
kernel=ctypes.WinDLL('kernel32',use_last_error=True)
advapi=ctypes.WinDLL('advapi32',use_last_error=True)
kernel.GetCurrentProcess.restype=wintypes.HANDLE
kernel.CloseHandle.argtypes=[wintypes.HANDLE]
advapi.OpenProcessToken.argtypes=[wintypes.HANDLE,wintypes.DWORD,ctypes.POINTER(wintypes.HANDLE)]
advapi.OpenProcessToken.restype=wintypes.BOOL
advapi.LookupPrivilegeValueW.argtypes=[wintypes.LPCWSTR,wintypes.LPCWSTR,ctypes.POINTER(LUID)]
advapi.LookupPrivilegeValueW.restype=wintypes.BOOL
advapi.AdjustTokenPrivileges.argtypes=[wintypes.HANDLE,wintypes.BOOL,ctypes.POINTER(TP),wintypes.DWORD,ctypes.POINTER(TP),ctypes.POINTER(wintypes.DWORD)]
advapi.AdjustTokenPrivileges.restype=wintypes.BOOL
reader=kernel.GetFirmwareEnvironmentVariableExW
reader.argtypes=[wintypes.LPCWSTR,wintypes.LPCWSTR,wintypes.LPVOID,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)]
reader.restype=wintypes.DWORD

def read(name):
    value=ctypes.create_string_buffer(65536);attrs=wintypes.DWORD()
    ctypes.set_last_error(0)
    count=reader(name,GLOBAL,value,len(value),ctypes.byref(attrs))
    if count==0:return {'present':False,'winError':ctypes.get_last_error()},b''
    data=value.raw[:count]
    return {'present':True,'length':count,'attributes':attrs.value,'hex':data.hex()},data

def loadoption(data):
    if len(data)<8: raise RuntimeError('Short EFI load option')
    attrs,pathlength=struct.unpack_from('<IH',data,0)
    end=6
    while end+2<=len(data) and data[end:end+2]!=b'\0\0':end+=2
    if end+2>len(data): raise RuntimeError('Unterminated EFI description')
    description=data[6:end].decode('utf-16le')
    paths=data[end+2:end+2+pathlength]
    if len(paths)!=pathlength:raise RuntimeError('Short EFI device path')
    position=0;nodes=[]
    while position<len(paths):
        if position+4>len(paths):raise RuntimeError('Short EFI device-path node')
        kind,subkind,length=struct.unpack_from('<BBH',paths,position)
        if length<4 or position+length>len(paths):raise RuntimeError('Invalid EFI device-path length')
        node=paths[position:position+length]
        entry={'type':kind,'subtype':subkind,'length':length}
        if kind==4 and subkind==1 and length==42:
            part,start,size=struct.unpack_from('<IQQ',node,4)
            entry.update(partitionNumber=part,startLBA=start,sizeLBA=size,signatureType=node[41])
            if node[41]==2:entry['partitionGUID']=str(uuid.UUID(bytes_le=node[24:40]))
        elif kind==4 and subkind==4:
            entry['filePath']=node[4:].decode('utf-16le').rstrip('\0')
        else:entry['hex']=node.hex()
        nodes.append(entry);position+=length
    return {'active':bool(attrs&1),'loadOptionAttributes':attrs,'description':description,'devicePath':nodes}

def main():
    token=wintypes.HANDLE();previous=TP();previouslen=wintypes.DWORD();enabled=False
    if not advapi.OpenProcessToken(kernel.GetCurrentProcess(),0x20|0x8,ctypes.byref(token)):raise ctypes.WinError(ctypes.get_last_error())
    try:
        desired=TP();desired.PrivilegeCount=1
        if not advapi.LookupPrivilegeValueW(None,'SeSystemEnvironmentPrivilege',ctypes.byref(desired.Privileges[0].Luid)):raise ctypes.WinError(ctypes.get_last_error())
        desired.Privileges[0].Attributes=2
        ctypes.set_last_error(0)
        ok=advapi.AdjustTokenPrivileges(token,False,ctypes.byref(desired),ctypes.sizeof(previous),ctypes.byref(previous),ctypes.byref(previouslen))
        error=ctypes.get_last_error()
        if not ok or error:raise ctypes.WinError(error)
        enabled=True
        report={'observedAt':datetime.now().astimezone().isoformat(),'sourceSystemModified':False,'firmwareVariablesWritten':False,'restartRequested':False,'variables':{}}
        raw={}
        for name in ('BootOrder','BootCurrent','BootNext'):
            record,data=read(name);report['variables'][name]=record;raw[name]=data
        order=list(struct.unpack('<'+'H'*(len(raw['BootOrder'])//2),raw['BootOrder'])) if raw['BootOrder'] else []
        current=struct.unpack('<H',raw['BootCurrent'])[0] if len(raw['BootCurrent'])==2 else None
        report['BootOrder']=order;report['BootCurrent']=current
        report['bootEntries']={}
        for number in sorted(set(order+([current] if current is not None else []))):
            name=f'Boot{number:04X}';record,data=read(name)
            if data:record['decoded']=loadoption(data)
            report['bootEntries'][name]=record
        report['physicalMenuObserved']=False
        report['wholeThreeSystemAcceptancePassed']=False
    finally:
        if enabled and previous.PrivilegeCount:
            if not advapi.AdjustTokenPrivileges(token,False,ctypes.byref(previous),0,None,None):raise ctypes.WinError(ctypes.get_last_error())
        kernel.CloseHandle(token)
    report['temporaryProcessPrivilegeRestored']=True
    out=OUT/('nvram-manual-usb-test-return-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex+'.json')
    with out.open('x',encoding='utf-8') as handle:json.dump(report,handle,ensure_ascii=False,indent=2);handle.write('\n')
    summary={name:{'description':record.get('decoded',{}).get('description'),'partitionGUIDs':[node['partitionGUID'] for node in record.get('decoded',{}).get('devicePath',[]) if 'partitionGUID' in node],'paths':[node['filePath'] for node in record.get('decoded',{}).get('devicePath',[]) if 'filePath' in node]} for name,record in report['bootEntries'].items()}
    print(json.dumps({'report':str(out),'BootOrder':order,'BootCurrent':current,'entries':summary,'physicalBootNotInferred':True,'firmwareVariablesWritten':False},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
