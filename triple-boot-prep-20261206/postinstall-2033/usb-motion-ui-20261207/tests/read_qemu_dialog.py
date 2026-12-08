import ctypes,json
from ctypes import wintypes as W
u=ctypes.WinDLL('user32',use_last_error=True);kernel=ctypes.WinDLL('kernel32');CB=ctypes.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
u.GetWindowThreadProcessId.argtypes=[W.HWND,ctypes.POINTER(W.DWORD)];u.GetWindowTextW.argtypes=[W.HWND,W.LPWSTR,ctypes.c_int]
result=[]
def text(h):
 b=ctypes.create_unicode_buffer(4096);u.GetWindowTextW(h,b,len(b));return b.value
@CB
def enum(h,param):
 pid=W.DWORD();u.GetWindowThreadProcessId(h,ctypes.byref(pid))
 if pid.value!=26108:return True
 children=[]
 @CB
 def child(c,p):
  value=text(c)
  if value:children.append(value)
  return True
 u.EnumChildWindows(h,child,0);result.append({'pid':pid.value,'title':text(h),'text':children});return True
u.EnumWindows(enum,0);print(json.dumps(result,ensure_ascii=False,indent=2))
