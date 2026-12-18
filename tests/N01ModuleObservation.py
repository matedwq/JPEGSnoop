"""Read-only, bounded module snapshots of the controller's own ordinary child.

No injection, remote reads, loader hooks, debugger, or modification of the EXE.
A snapshot only proves presence at that instant; absence is not a load trace.
"""
import ctypes as C
from ctypes import wintypes as W
from pathlib import PureWindowsPath
import time

POLICY='N0.1b-owned-child-module-snapshots-v1'
CAP=512
MAX_SAMPLES=3005
INTERVAL=.1

class MODULEENTRY32W(C.Structure):
    _fields_=[('dwSize',W.DWORD),('th32ModuleID',W.DWORD),('th32ProcessID',W.DWORD),
        ('GlblcntUsage',W.DWORD),('ProccntUsage',W.DWORD),('modBaseAddr',C.c_void_p),
        ('modBaseSize',W.DWORD),('hModule',W.HMODULE),('szModule',W.WCHAR*256),('szExePath',W.WCHAR*260)]

def snapshot(process):
    assert process.poll() is None
    k=C.WinDLL('kernel32',use_last_error=True)
    create=k.CreateToolhelp32Snapshot; create.argtypes=[W.DWORD,W.DWORD];create.restype=W.HANDLE
    first=k.Module32FirstW;first.argtypes=[W.HANDLE,C.POINTER(MODULEENTRY32W)];first.restype=W.BOOL
    next_=k.Module32NextW;next_.argtypes=first.argtypes;next_.restype=W.BOOL
    close=k.CloseHandle;close.argtypes=[W.HANDLE];close.restype=W.BOOL
    invalid=C.c_void_p(-1).value
    errors=[]
    for attempt in range(4):
        handle=create(0x8|0x10,process.pid)
        if handle not in (None,0,invalid):break
        error=C.get_last_error();errors.append(error)
        if error!=24:raise C.WinError(error)  # ERROR_BAD_LENGTH is a documented transient.
        time.sleep(.01)
    else:raise RuntimeError(('module snapshot retry bound',errors))
    try:
        entry=MODULEENTRY32W();entry.dwSize=C.sizeof(entry)
        assert first(handle,C.byref(entry)),C.WinError(C.get_last_error())
        rows=[]
        while True:
            assert entry.th32ProcessID==process.pid and len(rows)<CAP
            name,path=entry.szModule,entry.szExePath
            assert name and path and PureWindowsPath(path).is_absolute()
            rows.append({'name':name,'path':path})
            entry.dwSize=C.sizeof(entry)
            if not next_(handle,C.byref(entry)):
                assert C.get_last_error()==18,C.WinError(C.get_last_error())
                break
        assert rows and process.poll() is None
        return sorted(rows,key=lambda x:(x['path'].casefold(),x['name'].casefold())),errors
    finally:assert close(handle)

class ModuleObservation:
    def __init__(self,process,exe,report):
        self.process=process; self.exe=str(exe.resolve()).casefold()
        self.started=time.monotonic();self.last=-1
        self.value={'policy':POLICY,'pid':process.pid,'interval_seconds':INTERVAL,'samples':[]}
        report['module_observation']=self.value
    def sample(self,stage):
        assert len(self.value['samples'])<MAX_SAMPLES
        rows,errors=snapshot(self.process)
        assert any(row['path'].casefold()==self.exe for row in rows), 'ordinary child EXE missing from module snapshot'
        now=time.monotonic();self.last=now
        self.value['samples'].append({'stage':stage,'elapsed_seconds':now-self.started,
            'modules':rows,'transient_snapshot_errors':errors})
    def poll(self):
        if time.monotonic()-self.last>=INTERVAL:self.sample('batch_poll')
