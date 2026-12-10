"""Compare native Windows resource icon rendering in qualified and optimized EXEs."""
import argparse
import ctypes as C
from ctypes import wintypes as W
import json
from pathlib import Path
import struct
import hashlib
u=C.WinDLL('user32',use_last_error=True)
k=C.WinDLL('kernel32',use_last_error=True)
g=C.WinDLL('gdi32',use_last_error=True)
def fn(lib,name,restype,*args):
    f=getattr(lib,name); f.restype=restype; f.argtypes=args; return f
P=C.c_void_p; I=C.c_int; U=C.c_uint; D=W.DWORD
load=fn(k,'LoadLibraryExW',P,W.LPCWSTR,P,D)
free=fn(k,'FreeLibrary',W.BOOL,P)
find=fn(k,'FindResourceW',P,P,P,P)
size=fn(k,'SizeofResource',D,P,P)
lr=fn(k,'LoadResource',P,P,P)
lock=fn(k,'LockResource',P,P)
create=fn(u,'CreateIconFromResourceEx',P,P,D,W.BOOL,D,I,I,U)
loadimg=fn(u,'LoadImageW',P,P,P,U,I,I,U)
destroy=fn(u,'DestroyIcon',W.BOOL,P)
draw=fn(u,'DrawIconEx',W.BOOL,P,I,I,P,I,I,U,P,U)
dcnew=fn(g,'CreateCompatibleDC',P,P)
dcdel=fn(g,'DeleteDC',W.BOOL,P)
select=fn(g,'SelectObject',P,P,P)
delete=fn(g,'DeleteObject',W.BOOL,P)
dib=fn(g,'CreateDIBSection',P,P,P,U,C.POINTER(P),P,D)
flush=fn(g,'GdiFlush',W.BOOL)
def resource(h,t,n):
    r=find(h,n,t)
    assert r,(t,n,C.get_last_error())
    return C.string_at(lock(lr(h,r)),size(h,r))
def render(icon,w,h):
    assert icon
    dc=dcnew(None); assert dc
    info=C.create_string_buffer(struct.pack('<IiiHHIIiiII',40,w,-h,1,32,0,0,0,0,0,0))
    ptr=P(); bmp=dib(dc,info,0,C.byref(ptr),None,0); assert bmp and ptr
    original=select(dc,bmp)
    try:
        result=[]
        for bg in (0,255,97):
            for flag in (3,1,2):
                C.memset(ptr,bg,w*h*4)
                assert draw(dc,0,0,icon,w,h,0,None,flag)
                flush()
                # RGB rendering, not the unused destination alpha byte.
                data=C.string_at(ptr,w*h*4)
                result.append(hashlib.sha256(bytes(v for i,v in enumerate(data) if i%4!=3)).hexdigest())
        return result
    finally:
        select(dc,original); delete(bmp); dcdel(dc)
def group(h,id):
    b=resource(h,14,id)
    return [struct.unpack_from('<BBBBHHIH',b,6+i*14) for i in range(struct.unpack_from('<H',b,4)[0])]
def main():
    p=argparse.ArgumentParser()
    for n in ('reference','candidate','report'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    handles=[load(str(v.resolve()),None,0x22) for v in (a.reference,a.candidate)]
    assert all(handles)
    results=[]
    try:
        for id in (128,129):
            groups=[group(h,id) for h in handles]
            assert len(groups[0])==len(groups[1])
            for i,(old,new) in enumerate(zip(*groups)):
                w,h=old[0] or 256,old[1] or 256
                assert old[:2]==new[:2]
                frames=[resource(mod,3,entry[-1]) for mod,entry in zip(handles,(old,new))]
                icons=[]
                try:
                    for frame in frames:
                        buf=C.create_string_buffer(frame)
                        icon=create(buf,len(frame),True,0x30000,w,h,0)
                        assert icon,(id,i)
                        icons.append(icon)
                    assert render(icons[0],w,h)==render(icons[1],w,h),(id,i,w,h,'native render differs')
                finally:
                    for icon in icons:destroy(icon)
                results.append({'group':id,'frame':i,'size':[w,h],'before':len(frames[0]),'after':len(frames[1])})
            for w in (16,32,48,64,96,128,256):
                icons=[loadimg(mod,id,1,w,w,0) for mod in handles]
                try:
                    assert all(icons)
                    assert render(icons[0],w,w)==render(icons[1],w,w),(id,w,'group render differs')
                finally:
                    for icon in icons:
                        if icon:destroy(icon)
        assert resource(handles[0],2,128)==resource(handles[1],2,128),'toolbar bitmap changed'
        report={'status':'PASS','frames':results,'group_sizes':[16,32,48,64,96,128,256],'toolbar_exact':True}
        a.report.write_text(json.dumps(report,indent=2))
        print(json.dumps(report,indent=2))
    finally:
        for h in handles:free(h)
if __name__=='__main__':main()
