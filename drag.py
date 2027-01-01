"""Windows diagnostic, an ordinary OLE file source and an independent receiver."""
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import sys,os,subprocess
from types import SimpleNamespace
import P122RuntimeBaseline as g
from P44ProductEditing import physical_file_drop
assert os.environ['RUNNER_ENVIRONMENT']=='github-hosted'
count=12
base=Path('drops').resolve()
items=[base/'test-a.jpg',base/'test-b.jpg']
if len(sys.argv)>1:
    make=g.api(g.U,'CreateWindowExW',w.HWND,w.DWORD,w.LPCWSTR,w.LPCWSTR,w.DWORD,c.c_int,c.c_int,c.c_int,c.c_int,w.HWND,w.HMENU,w.HINSTANCE,c.c_void_p)
    handle=make(0,'STATIC','Owned test target',0x10cf0000,40,80,600,480,None,None,None,None)
    assert handle
    shell=c.WinDLL('shell32')
    g.api(shell,'DragAcceptFiles',None,w.HWND,w.BOOL)(handle,True)
    receive=g.api(shell,'DragQueryFileW',w.UINT,w.HANDLE,w.UINT,w.LPWSTR,w.UINT)
    done=g.api(shell,'DragFinish',None,w.HANDLE)
    get=g.api(g.U,'GetMessageW',w.BOOL,c.POINTER(w.MSG),w.HWND,w.UINT,w.UINT)
    dispatch=g.api(g.U,'DispatchMessageW',c.c_ssize_t,c.POINTER(w.MSG))
    (base/'ready').write_text(str(handle))
    i=0
    while True:
        m=w.MSG()
        assert get(c.byref(m),None,0,0)>0
        if m.message==0x233:
            result=[]
            for j in range(receive(m.wParam,0xffffffff,None,0)):
                buf=c.create_unicode_buffer(1024)
                assert receive(m.wParam,j,buf,len(buf))
                result.append(Path(buf.value))
            done(m.wParam)
            assert result==items[:1+i%2]
            (base/str(i)).write_text('received')
            i+=1
        elif m.message==0x10 and m.hWnd==handle:
            assert i==count
            break
        else:
            dispatch(c.byref(m))
else:
    base.mkdir()
    for f in items: f.write_bytes(f.name.encode())
    with subprocess.Popen([sys.executable,'-B',__file__,'target']) as proc:
        try:
            target=int(g.wait(lambda:(base/'ready').read_text() if (base/'ready').exists() else None,'target',10))
            test=SimpleNamespace(g=g,process=proc,folder=base,report={})
            for i in range(count):
                event=physical_file_drop(test,target,target,items[:1+i%2],Path('source.exe').resolve(),'send'+str(i))
                assert event['press_acknowledged'] and event['source_positioned']
                g.wait(lambda:(base/str(i)).exists(),'receipt',5)
            assert g.api(g.U,'PostMessageW',w.BOOL,w.HWND,w.UINT,w.WPARAM,w.LPARAM)(target,16,0,0)
            assert proc.wait(5)==0
            print('Confirmed every press, release and list of files in',count,'real OLE drops')
        finally:
            if proc.poll() is None:
                proc.kill()
