"""Observe Windows-generated 16px icons in isolated, disposable processes."""
import ctypes as c
from ctypes import wintypes as w
import sys, pathlib, json, hashlib, time, subprocess, os, struct
from contextlib import ExitStack
from pathlib import Path
import N02ShellNavigation as nav

assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
assert os.environ.get('RUNNER_ARCH') == 'X64'
class FileInfo(c.Structure):
    _fields_=[('icon',w.HANDLE),('index',c.c_int),('attr',w.DWORD),
              ('display',w.WCHAR*260),('kind',w.WCHAR*80)]
class IconInfo(c.Structure):
    _fields_=[('icon',w.BOOL),('x',w.DWORD),('y',w.DWORD),('mask',w.HANDLE),('color',w.HANDLE)]
def bind(lib, method, result, *args):
    f=getattr(c.WinDLL(lib),method)
    f.restype=result
    f.argtypes=args
    return f
handle=w.HANDLE
init=bind('ole32','CoInitializeEx',c.c_long,w.LPVOID,w.DWORD)
uninit=bind('ole32','CoUninitialize',None)
sh=bind('shell32','SHGetFileInfoW',c.c_size_t,w.LPCWSTR,w.DWORD,c.POINTER(FileInfo),w.UINT,w.UINT)
get=bind('user32','GetIconInfo',w.BOOL,handle,c.POINTER(IconInfo))
destroy=bind('user32','DestroyIcon',w.BOOL,handle)
dc=bind('gdi32','CreateCompatibleDC',handle,handle)
dcdel=bind('gdi32','DeleteDC',w.BOOL,handle)
delete=bind('gdi32','DeleteObject',w.BOOL,handle)
bits=bind('gdi32','GetDIBits',c.c_int,handle,handle,w.UINT,w.UINT,w.LPVOID,w.LPVOID,w.UINT)
def check(func, value):
    if not func(value): raise RuntimeError('native cleanup')
def capture(folder):
    maps={}
    with ExitStack() as stack:
        assert init(None,2) in (0,1)
        stack.callback(uninit)
        dest=dc(None)
        assert dest
        stack.callback(check,dcdel,dest)
        for kind,path in [('folder',folder),('jpeg',folder/'p44-fixture.jpg'),('jpeg2',folder/'p44-concatenated.jpg')]:
            value=FileInfo()
            assert sh(str(path),0,c.byref(value),c.sizeof(value),0x4101) and value.icon
            stack.callback(check,destroy,value.icon)
            h=IconInfo()
            assert get(value.icon,c.byref(h))
            for item in (h.mask,h.color):
                assert item
                stack.callback(check,delete,item)
            bitmap=c.create_string_buffer(16*16*4)
            header=c.create_string_buffer(struct.pack('<IiiHHIIIIII',40,16,-16,1,32,0,1024,0,0,0,0),44)
            assert bits(dest,h.color,0,16,bitmap,header,0)==16
            maps[kind]=dict(index=value.index,digest=hashlib.sha256(bitmap.raw).hexdigest(),data=bitmap.raw.hex())
    return maps

if __name__=='__main__':
    if len(sys.argv)==2:
        print(json.dumps(capture(Path(sys.argv[1]))))
        sys.exit(0)
    folder=Path(os.environ['TEST_DIR'])
    from P44NativeProductGui import fixtures
    expected=fixtures(folder)
    receipt={}
    def worker():
        return json.loads(subprocess.check_output([sys.executable,'-B',__file__,folder],timeout=20))
    def observed():
        def run():
            t=time.monotonic()
            rows=[]
            for phase in range(32):
                result=worker()
                print('Raw',phase,round(time.monotonic()-t,1),*(v['digest'][:9] for v in result.values()),flush=True)
                rows.append(dict(phase=phase,seconds=time.monotonic()-t,results=result))
                time.sleep(1)
            nav.save(Path('captures/icon.json'),rows)
            subprocess.run(['pwsh','-NoProfile','-File','./pairs.ps1'],check=True)
        if os.environ['MODE']=='settled':
            time.sleep(45)
        return nav.with_icons(run,receipt)
    nav.run_owned(nav.Explorer('x64'),observed,receipt,nav.configuration('x64'))
    receipt['icons_released']=True
    nav.verify_icons(receipt)
    assert fixtures(folder)==expected
    nav.save(Path('captures/root.json'),receipt)
