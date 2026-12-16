"""P1.2.2b1: exercise the actual published GUI on disposable hosted Windows only."""
import argparse, ctypes as C, difflib, hashlib, json, os, re, struct, subprocess, time, winreg
from ctypes import wintypes as W
from pathlib import Path
from PIL import Image
from P122CommandBaseline import EXPECTED, inventory

U=C.WinDLL('user32',use_last_error=True)
G=C.WinDLL('gdi32',use_last_error=True)
H=W.HANDLE
L=C.c_ssize_t
P=C.c_size_t
CB=C.WINFUNCTYPE(W.BOOL,W.HWND,L)
def api(lib,name,restype,*args):
    f=getattr(lib,name);f.restype=restype;f.argtypes=args;return f
enum=api(U,'EnumWindows',W.BOOL,CB,L)
enumchild=api(U,'EnumChildWindows',W.BOOL,W.HWND,CB,L)
pidof=api(U,'GetWindowThreadProcessId',W.DWORD,W.HWND,C.POINTER(W.DWORD))
visible=api(U,'IsWindowVisible',W.BOOL,W.HWND)
enabled=api(U,'IsWindowEnabled',W.BOOL,W.HWND)
title=api(U,'GetWindowTextW',C.c_int,W.HWND,W.LPWSTR,C.c_int)
klass=api(U,'GetClassNameW',C.c_int,W.HWND,W.LPWSTR,C.c_int)
rect=api(U,'GetWindowRect',W.BOOL,W.HWND,C.POINTER(W.RECT))
client=api(U,'GetClientRect',W.BOOL,W.HWND,C.POINTER(W.RECT))
menu=api(U,'GetMenu',H,W.HWND)
count=api(U,'GetMenuItemCount',C.c_int,H)
submenu=api(U,'GetSubMenu',H,H,C.c_int)
itemid=api(U,'GetMenuItemID',W.UINT,H,C.c_int)
itemstate=api(U,'GetMenuState',W.UINT,H,W.UINT,W.UINT)
itemtext=api(U,'GetMenuStringW',C.c_int,H,W.UINT,W.LPWSTR,C.c_int,W.UINT)
controlid=api(U,'GetDlgCtrlID',C.c_int,W.HWND)
dpi=api(U,'GetDpiForWindow',W.UINT,W.HWND)
post=api(U,'PostMessageW',W.BOOL,W.HWND,W.UINT,P,L)
send=api(U,'SendMessageTimeoutW',L,W.HWND,W.UINT,P,L,W.UINT,W.UINT,C.POINTER(P))
move=api(U,'SetWindowPos',W.BOOL,W.HWND,W.HWND,C.c_int,C.c_int,C.c_int,C.c_int,W.UINT)
show=api(U,'ShowWindow',W.BOOL,W.HWND,C.c_int)
isiconic=api(U,'IsIconic',W.BOOL,W.HWND)
printwindow=api(U,'PrintWindow',W.BOOL,W.HWND,H,W.UINT)
compatible=api(G,'CreateCompatibleDC',H,H)
select=api(G,'SelectObject',H,H,H)
delete=api(G,'DeleteObject',W.BOOL,H)
deletedc=api(G,'DeleteDC',W.BOOL,H)
flush=api(G,'GdiFlush',W.BOOL)
class BI(C.Structure):
    _fields_=[('size',W.DWORD),('width',W.LONG),('height',W.LONG),('planes',W.WORD),('bits',W.WORD),
              ('compression',W.DWORD),('imagesize',W.DWORD),('xpels',W.LONG),('ypels',W.LONG),
              ('used',W.DWORD),('important',W.DWORD)]
dib=api(G,'CreateDIBSection',H,H,C.POINTER(BI),W.UINT,C.POINTER(C.c_void_p),H,W.DWORD)
REG=r'Software\ImpulseAdventure\JPEGsnoop'
ROOTS=['&File','&Edit','&View','&Tools','&Options','&Help']

def txt(fn,h):
    b=C.create_unicode_buffer(1024);fn(h,b,len(b));return b.value
def coords(fn,h):
    r=W.RECT();assert fn(h,C.byref(r)),C.get_last_error()
    return [r.left,r.top,r.right,r.bottom]
def collect(fn,*args):
    result=[]
    @CB
    def cb(h,_):
        result.append(h);return True
    fn(*args,cb,0);return result
def owned(pid):
    out=[]
    for h in collect(enum):
        p=W.DWORD();pidof(h,C.byref(p))
        if p.value==pid:out.append(h)
    return out
def wait(predicate,desc,seconds=25):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        value=predicate()
        if value:return value
        time.sleep(.1)
    raise AssertionError('timeout: '+desc)
def message(h,m,w=0,l=0):
    result=P()
    assert send(h,m,w,l,2,5000,C.byref(result)),('message failed',m,w,C.get_last_error())
    return result.value
def menurows(m):
    out=[]
    for i in range(count(m)):
        b=C.create_unicode_buffer(1024)
        itemtext(m,i,b,len(b),0x400)
        sub=submenu(m,i)
        row={'text':b.value,'id':None if sub else itemid(m,i),'state':itemstate(m,i,0x400)}
        if sub:row['children']=menurows(sub)
        out.append(row)
    return out
def flatten(rows):
    for r in rows:
        yield r
        yield from flatten(r.get('children',[]))
def lookup(rows,label):
    matches=[r for r in flatten(rows) if r['text']==label and r['id'] is not None]
    assert len(matches)==1,(label,matches)
    return matches[0]['id']
def child_text(h):
    # WM_GETTEXT is a system-marshalled cross-process message; bounded wait.
    buf=C.create_unicode_buffer(2048);result=P()
    ok=send(h,0x000D,len(buf),C.addressof(buf),2,1000,C.byref(result))
    return buf.value if ok else txt(title,h)

def startup_windows(pid):
    result=[]
    for h in owned(pid):
        row={'hwnd':h,'title':txt(title,h),'class':txt(klass,h),
             'visible':bool(visible(h)),'enabled':bool(enabled(h)),
             'rect':coords(rect,h),'menu':menurows(menu(h)) if menu(h) else [],
             'children':[]}
        for c in collect(enumchild,h):
            # Read actual diagnostic dialog text, not only window captions.
            row['children'].append({'id':controlid(c),'class':txt(klass,c),
                                    'text':child_text(c),'visible':bool(visible(c))})
        result.append(row)
    return result

def seed_database(source,db):
    # Match DatabaseExtraStore() for zero extra signatures, no BOM.
    header=(source/'source/DbSigs.h').read_text(encoding='utf-8-sig',errors='replace')
    snoop=(source/'source/snoop.h').read_text(encoding='utf-8-sig',errors='replace')
    version=re.search(r'#define\s+DB_VER_STR\s+"([^"]+)"',header).group(1)
    name=re.search(r'#define\s+DAT_FILE\s+_T\("([^"]+)"\)',snoop).group(1)
    assert (version,name)==('03','JPEGsnoop_db.dat'),(version,name)
    z=lambda s:(s+'\0').encode('utf-16le')
    payload=z('JPEGsnoop')+z(version)+z('*DB*')+struct.pack('<I',0)+z('*Z*')
    assert len(payload)==48,len(payload)
    target=db/name
    target.write_bytes(payload)
    assert target.read_bytes()==payload
    return {'name':name,'version':version,'entries':0,'bytes':len(payload),
            'sha256':hashlib.sha256(payload).hexdigest()}

def children(h):
    return [{'id':controlid(c),'class':txt(klass,c),'text':child_text(c),
             'rect':coords(rect,c),'visible':bool(visible(c)),'enabled':bool(enabled(c))}
            for c in collect(enumchild,h)]
def bar(h,cid):
    matches=[c for c in children(h) if c['id']==cid]
    assert len(matches)==1,(cid,matches)
    return matches[0]
def capture(h,out,name):
    x,y,r,b=coords(rect,h);w=r-x;ht=b-y
    assert 100<w<10000 and 60<ht<10000,(name,w,ht)
    dc=compatible(None);assert dc
    bits=C.c_void_p();info=BI(C.sizeof(BI),w,-ht,1,32,0,0,0,0,0,0)
    bm=None;old=None
    try:
        bm=dib(dc,C.byref(info),0,C.byref(bits),None,0);assert bm and bits.value
        old=select(dc,bm);assert old and old!=C.c_void_p(-1).value
        C.memset(bits,0,w*ht*4)
        assert printwindow(h,dc,0),('PrintWindow failed',name)
        flush()
        image=Image.frombytes('RGB',(w,ht),C.string_at(bits,w*ht*4),'raw','BGRX')
        image.save(out/(name+'.png'))
        assert image.getcolors(8) is None,('blank capture',name)
        return {'dimensions':[w,ht],'pixel_sha256':hashlib.sha256(image.tobytes()).hexdigest(),'method':'PrintWindow'}
    finally:
        if old and old!=C.c_void_p(-1).value:select(dc,old)
        if bm:delete(bm)
        deletedc(dc)
def snapshot(h,out,name):
    return {'title':txt(title,h),'class':txt(klass,h),'rect':coords(rect,h),
            'client':coords(client,h),'dpi':dpi(h),'menu':menurows(menu(h)) if menu(h) else [],
            'children':children(h),'capture':capture(h,out,name)}
def erase(path):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,path,0,winreg.KEY_READ|winreg.KEY_WRITE) as key:
        while True:
            try:child=winreg.EnumKey(key,0)
            except OSError:break
            erase(path+'\\'+child)
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER,path)

def batch_actions(h,proc,roots,source,out,report):
    header=(source/'source/resource.h').read_text(encoding='utf-8-sig',errors='replace')
    ids={k:int(v) for k,v in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$',header,re.M)}
    def control(parent,name):
        cid=ids[name] if isinstance(name,str) else name
        matches=[w for w in collect(enumchild,parent) if controlid(w)==cid]
        assert len(matches)==1,(name,len(matches))
        return matches[0]
    def dialog(caption):
        return next((w for w in owned(proc.pid) if visible(w) and txt(klass,w)=='#32770' and txt(title,w)==caption),None)
    def open_dialog(caption):
        w=wait(lambda:dialog(caption),caption)
        message(w,0)
        return w
    def click(parent,name):
        w=control(parent,name)
        assert enabled(w),(name,'disabled')
        assert post(w,0x00F5,0,0),('BM_CLICK',name)
    def cancel(parent,caption,owner):
        click(parent,2)
        wait(lambda:not dialog(caption) and enabled(owner),caption+' cancel')
    def state(parent,name,m):
        return message(control(parent,name),m)
    def defaults(batch):
        assert state(batch,'IDC_CHECK_SUBDIRS',0x00F0)==1
        for name in ('IDC_CHECK_JPEG_AUTO_REPAIR','IDC_CHECK_REPAIR_EXISTING'):
            assert state(batch,name,0x00F0)==0,name
        for name,value in [('IDC_EDIT_WORKERS','1'),('IDC_EDIT_MIN_EXPORT_VALUE','2048'),('IDC_EDIT_EXPORT_LIMIT_MB','200'),('IDC_EDIT_FORMATS','*')]:
            actual=child_text(control(batch,name))
            assert actual==value,(name,actual,value)
        assert state(batch,'IDC_COMBO_MIN_EXPORT_UNIT',0x0147)==0
        assert state(batch,'IDC_COMBO_MAX_EXPORT_UNIT',0x0147)==2
    cid=lookup(roots,'Batch Process...')
    assert post(h,0x111,cid,0)
    batch=open_dialog('Batch Processing')
    assert not enabled(h)
    defaults(batch)
    report['states']['batch-default']=snapshot(batch,out,'batch-default')
    report['actions'].append({'command':'Batch Process default controls','id':cid,'status':'PASS'})
    click(batch,'IDC_BTN_FORMATS')
    formats=open_dialog('Recovery Formats')
    assert not enabled(batch)
    assert state(formats,'IDC_FORMAT_ALL',0x00F0)==1
    for name in ('IDC_LIST_FORMATS','IDC_LIST_RAW_FORMATS','IDC_LIST_VIDEO_FORMATS'):
        assert state(formats,name,0x018B)>0,name
    report['states']['batch-formats']=snapshot(formats,out,'batch-formats')
    cancel(formats,'Recovery Formats',batch)
    defaults(batch)
    report['actions'].append({'command':'Recovery Formats open/cancel','status':'PASS'})
    click(batch,'IDC_BTN_VIDEO_RANGE')
    video=open_dialog('Video Export Range')
    assert not enabled(batch)
    for name,value in [('IDC_VIDEO_MIN_VALUE','2048'),('IDC_VIDEO_MAX_VALUE','20')]:
        actual=child_text(control(video,name))
        assert actual==value,(name,actual,value)
    assert state(video,'IDC_VIDEO_MIN_UNIT',0x0147)==0
    assert state(video,'IDC_VIDEO_MAX_UNIT',0x0147)==3
    report['states']['batch-video-range']=snapshot(video,out,'batch-video-range')
    cancel(video,'Video Export Range',batch)
    report['actions'].append({'command':'Video Export Range open/cancel','status':'PASS'})
    controlled=('IDC_BTN_FORMATS','IDC_BTN_VIDEO_RANGE','IDC_CHECK_JPEG_AUTO_REPAIR',
                'IDC_EDIT_FORMATS','IDC_EDIT_EXPORT_LIMIT_MB','IDC_EDIT_MIN_EXPORT_VALUE',
                'IDC_COMBO_MIN_EXPORT_UNIT','IDC_COMBO_MAX_EXPORT_UNIT')
    assert all(enabled(control(batch,name)) for name in controlled)
    click(batch,'IDC_CHECK_REPAIR_EXISTING')
    wait(lambda:state(batch,'IDC_CHECK_REPAIR_EXISTING',0x00F0)==1,'repair checked')
    wait(lambda:all(not enabled(control(batch,name)) for name in controlled),'repair disabled controls')
    report['states']['batch-repair']=snapshot(batch,out,'batch-repair')
    click(batch,'IDC_CHECK_REPAIR_EXISTING')
    wait(lambda:state(batch,'IDC_CHECK_REPAIR_EXISTING',0x00F0)==0,'repair unchecked')
    wait(lambda:all(enabled(control(batch,name)) for name in controlled),'repair restored controls')
    defaults(batch)
    report['actions'].append({'command':'Standalone repair toggle/restore','status':'PASS'})
    cancel(batch,'Batch Processing',h)
    assert post(h,0x111,cid,0)
    batch=open_dialog('Batch Processing')
    defaults(batch)
    cancel(batch,'Batch Processing',h)
    report['actions'].append({'command':'Batch cancel/reopen/cancel (no scan)','status':'PASS'})

class KEYBDINPUT(C.Structure):
    _fields_=[('vk',W.WORD),('scan',W.WORD),('flags',W.DWORD),('time',W.DWORD),('extra',P)]
class MOUSEINPUT(C.Structure):
    _fields_=[('dx',W.LONG),('dy',W.LONG),('data',W.DWORD),('flags',W.DWORD),('time',W.DWORD),('extra',P)]
class HARDWAREINPUT(C.Structure):
    _fields_=[('msg',W.DWORD),('low',W.WORD),('high',W.WORD)]
class INPUTUNION(C.Union):
    _fields_=[('keyboard',KEYBDINPUT),('mouse',MOUSEINPUT),('hardware',HARDWAREINPUT)]
class INPUT(C.Structure):
    _fields_=[('type',W.DWORD),('payload',INPUTUNION)]
sendinput=api(U,'SendInput',W.UINT,W.UINT,C.POINTER(INPUT),C.c_int)
foreground=api(U,'GetForegroundWindow',W.HWND)
setforeground=api(U,'SetForegroundWindow',W.BOOL,W.HWND)
getancestor=api(U,'GetAncestor',W.HWND,W.HWND,W.UINT)
window_at=api(U,'WindowFromPoint',W.HWND,W.POINT)
setcursor=api(U,'SetCursorPos',W.BOOL,C.c_int,C.c_int)
getcursor=api(U,'GetCursorPos',W.BOOL,C.POINTER(W.POINT))
iswindow=api(U,'IsWindow',W.BOOL,W.HWND)

def foreground_info():
    w=foreground()
    if not w:return {'hwnd':None}
    p=W.DWORD();pidof(w,C.byref(p))
    return {'hwnd':w,'pid':p.value,'class':txt(klass,w),'title':txt(title,w)}

def caption_click(h):
    # Only a verified HTCAPTION point belonging to the intended top-level
    # window may be clicked. Never send input to an unrelated application.
    assert C.sizeof(INPUT)==40
    x,y,r,b=coords(rect,h)
    scale=dpi(h) or 96
    for dy in (12,18,24,30):
        for dx in ((r-x)//3,(r-x)//2,(r-x)//4):
            px,py=x+dx,y+round(dy*scale/96)
            if not (x<px<r and y<py<b):continue
            hit=window_at(W.POINT(px,py))
            if not hit or getancestor(hit,2)!=h:continue
            packed=(px&0xffff)|((py&0xffff)<<16)
            if message(h,0x0084,0,packed)!=2:continue
            old=W.POINT()
            assert getcursor(C.byref(old))
            try:
                assert setcursor(px,py)
                hit=window_at(W.POINT(px,py))
                assert hit and getancestor(hit,2)==h,'caption covered before input'
                events=(INPUT*2)()
                for i,flag in enumerate((2,4)):
                    events[i].type=0
                    events[i].payload.mouse=MOUSEINPUT(0,0,0,flag,0,0)
                sent=sendinput(2,events,C.sizeof(INPUT))
                assert sent==2,('caption SendInput',sent,C.get_last_error())
                return [px,py]
            finally:
                setcursor(old.x,old.y)
    raise AssertionError('no verified exposed caption point')

def activate(h,report):
    assert visible(h) and enabled(h)
    record={'target':h,'target_title':txt(title,h),'before':foreground_info()}
    report.setdefault('activation_attempts',[]).append(record)
    try:
        if foreground()!=h:
            record['setforeground_result']=bool(setforeground(h))
            end=time.monotonic()+1
            while foreground()!=h and time.monotonic()<end:time.sleep(.05)
        if foreground()!=h:
            # Disposable hosted desktop only. Temporarily expose target;
            # do not change system foreground-lock settings or other processes.
            assert move(h,C.c_void_p(-1),0,0,0,0,0x0001|0x0002|0x0010)
            try:
                record['caption_click']=caption_click(h)
                wait(lambda:foreground()==h,'caption activation',5)
            finally:
                assert move(h,C.c_void_p(-2),0,0,0,0,0x0001|0x0002|0x0010)
        wait(lambda:foreground()==h,'foreground target',5)
        record['status']='PASS'
    finally:
        record['after']=foreground_info()
        print('Foreground activation '+json.dumps(record,ensure_ascii=True),flush=True)

def common_dialog_snapshot(h,out,name,report):
    # Explorer-backed controls can be destroyed/recreated during enumeration.
    # Retry a complete strict snapshot, not a partial inventory or a weaker
    # image predicate. Other errors remain fatal, as do repeated churn/timeouts.
    attempts=[]
    report.setdefault('common_dialog_capture_attempts',{})[name]=attempts
    for i in range(8):
        assert iswindow(h) and visible(h),('dialog disappeared',name)
        message(h,0)
        try:
            result=snapshot(h,out,name)
        except AssertionError as exc:
            if exc.args!=(1400,):raise
            attempts.append({'attempt':i+1,'status':'RETRY_INVALID_HWND'})
            time.sleep(.35)
        else:
            attempts.append({'attempt':i+1,'status':'PASS'})
            return result
    raise AssertionError(('common dialog inventory did not stabilize',name,attempts))

def keyboard(h,events):
    # No synthetic WM_COMMAND or direct dialog field assignment.
    assert foreground()==h,('wrong foreground window',foreground(),h)
    assert C.sizeof(INPUT)==40,('unexpected native INPUT layout',C.sizeof(INPUT))
    inputs=(INPUT*len(events))()
    for i,(vk,scan,flags) in enumerate(events):
        inputs[i].type=1
        inputs[i].payload.keyboard=KEYBDINPUT(vk,scan,flags,0,0)
    sent=sendinput(len(inputs),inputs,C.sizeof(INPUT))
    assert sent==len(inputs),('SendInput',sent,len(inputs),C.get_last_error())

def chord(h,*keys):
    keyboard(h,[(k,0,0) for k in keys]+[(k,0,2) for k in reversed(keys)])

def type_unicode(h,value):
    units=struct.unpack('<'+'H'*(len(value.encode('utf-16le'))//2),value.encode('utf-16le'))
    keyboard(h,[(0,u,f) for u in units for f in (4,6)])

getdlgitem=api(U,'GetDlgItem',W.HWND,W.HWND,C.c_int)

parentwindow=api(U,'GetParent',W.HWND,W.HWND)

def filename_edit(w):
    # Both native common-dialog layouts are observed in the frozen EXE.
    # Standard common-dialog file name field: cmb13 (1148) or edt1 (1152).
    # Never choose the address/search Edit by text similarity.
    result=set()
    for cid in (1148,1152):
        root=getdlgitem(w,cid)
        if not root:continue
        for e in [root]+collect(enumchild,root):
            if iswindow(e) and visible(e) and enabled(e) and txt(klass,e).lower()=='edit':
                result.add(e)
    # Save dialog uses an Edit 1001 under ComboBox (ID 0), unlike Open.
    # Distinguish it from the address toolbar (also ID 1001) and from search.
    if txt(title,w) in ('Save JPEGsnoop Log File','Save Exported JPEG file as','Output TIFF Filename','Save As'):
        for e in collect(enumchild,w):
            if not iswindow(e) or not visible(e) or not enabled(e):continue
            if controlid(e)!=1001 or txt(klass,e).lower()!='edit':continue
            p=parentwindow(e)
            if p and txt(klass,p).lower()=='combobox' and controlid(p)==0 and getancestor(e,2)==w:
                result.add(e)
    if len(result)==1:return next(iter(result))
    return None

def full_analysis_text(h,allow_missing=False):
    views=[e for e in collect(enumchild,h) if iswindow(e) and visible(e)
           and txt(klass,e).upper()=='RICHEDIT50W' and controlid(e)==59648]
    # Only an explicit polling caller may wait for zero visible views.
    # Multiple views, invalid text length, and message errors remain fatal.
    if not views and allow_missing:return None
    assert len(views)==1,('analysis view count',len(views))
    e=views[0]
    # WM_GETTEXTLENGTH and WM_GETTEXT are system-marshalled across processes.
    length=message(e,0x000E)
    assert 0<length<4*1024*1024,('analysis text length',length)
    buf=C.create_unicode_buffer(length+2)
    copied=message(e,0x000D,len(buf),C.addressof(buf))
    assert 0<copied<=length+1,('analysis text copied',copied,length)
    return buf.value

def accept_default_decode_note(h,proc,out,report):
    # Qualify the real first-image coach dialog rather than disabling it.
    caption='JPEGsnoop - Note'
    expected='Currently only decoding low-res view (DC-only). Full-resolution image decode can be enabled in [Options->Scan Segment->Full IDCT], but it is slower.'
    def find():
        return next((w for w in owned(proc.pid) if visible(w) and
                     txt(klass,w)=='#32770' and txt(title,w)==caption),None)
    note=wait(find,'first image DC-only coach note',30)
    message(note,0)
    assert not enabled(h),'coach must be modal'
    msg=getdlgitem(note,1014)
    check=getdlgitem(note,1013)
    ok=getdlgitem(note,1)
    assert msg and check and ok,('coach control IDs',msg,check,ok)
    actual=child_text(msg)
    assert actual==expected,('unexpected coach text',actual)
    assert child_text(check)=='In the future, do not show this message'
    # Frozen NoteDlg.cpp initializes bCoachOff(TRUE), not FALSE.
    checked=message(check,0x00F0)
    assert checked==1,('coach default suppression must be checked',checked)
    assert enabled(ok) and child_text(ok)=='OK'
    report['states']['first-image-coach']=snapshot(note,out,'first-image-coach')
    report['decode_coach']={'text':actual,'suppress_future':True,'initial_check_state':checked,'status':'OBSERVED'}
    assert post(note,0x111,1,ok),'coach OK notification'
    wait(lambda:not find() and enabled(h),'coach dismissed and main enabled',30)
    message(h,0)
    report['decode_coach']['status']='PASS'
    print('Default decode coach verified and dismissed',flush=True)
    report['actions'].append({'command':'First image DC-only coach OK','status':'PASS'})

def enter_save_filename(edit,path):
    # The Vista-style Save dialog may cache its filename separately from
    # WM_SETTEXT. Exercise the actual Edit character handling (not SendInput)
    # so edit/combobox change notifications are delivered by the control.
    assert iswindow(edit) and enabled(edit) and visible(edit)
    assert controlid(edit)==1001 and txt(klass,edit).lower()=='edit'
    message(edit,0x00B1,0,-1) # EM_SETSEL all
    for unit in struct.unpack('<'+'H'*(len(str(path).encode('utf-16le'))//2),
                              str(path).encode('utf-16le')):
        message(edit,0x0102,unit,1) # WM_CHAR, repeat count 1
    message(edit,0)
    assert child_text(edit)==str(path),('save edit text',child_text(edit),str(path))

def output_inventory(out):
    # Report only test-owned files under the isolated output tree.
    rows=[]
    for p in sorted(out.rglob('*')):
        if p.is_file():
            rows.append({'path':p.relative_to(out).as_posix(),'bytes':p.stat().st_size})
    return rows

def write_analysis_evidence(path,text):
    # Preserve the exact RichEdit text. Path.write_text on Windows translates
    # existing CRLF into CRCRLF; read_text then interprets these as two lines.
    raw=text.encode('utf-8')
    path.write_bytes(raw)
    assert path.read_bytes()==raw
    return hashlib.sha256(raw).hexdigest()

def verify_analysis_equal(actual,expected,out,name,normalize=False):
    def canonical(s):
        return s.replace('\r\n','\n').replace('\r','\n') if normalize else s
    a,b=canonical(actual),canonical(expected)
    if a!=b:
        write_analysis_evidence(out/(name+'-actual.txt'),actual)
        write_analysis_evidence(out/(name+'-expected.txt'),expected)
        diff=''.join(difflib.unified_diff(b.splitlines(keepends=True),a.splitlines(keepends=True),
                                         fromfile='expected',tofile='actual',n=3))
        write_analysis_evidence(out/(name+'-diff.txt'),diff)
        print('Analysis mismatch '+json.dumps({'name':name,'actual_chars':len(a),'expected_chars':len(b),
              'actual_sha256':hashlib.sha256(a.encode('utf-8')).hexdigest(),
              'expected_sha256':hashlib.sha256(b.encode('utf-8')).hexdigest(),
              'diff_excerpt':diff[:4000]},ensure_ascii=True),flush=True)
        raise AssertionError(name+' analysis differs')
    return True

def file_actions(h,proc,work,out,report,mode):
    # Both input and output belong to this disposable test. No real user files.
    source=work/'p122-fixture.jpg'
    target=out/'p122-saved-log.txt'
    assert not source.exists() and not target.exists()
    image=Image.new('RGB',(64,48))
    image.putdata([((x*3)%256,(y*5)%256,((x+y)*2)%256) for y in range(48) for x in range(64)])
    image.save(source,format='JPEG',quality=90,subsampling=0,progressive=False)
    original=hashlib.sha256(source.read_bytes()).hexdigest()
    assert original=='19bcaa9c56b61f56caff21f19bb216e3bb0bf09db2459e8449968353f917461b','frozen JPEG fixture mismatch'
    expected=('JPEGsnoop 1.8.6.8',source.name,'Marker: SOI','Marker: SOF0','Marker: EOI','Image Size = 64 x 48')
    report['file_fixture']={'name':source.name,'width':64,'height':48,'sha256_before':original}
    def dialog(caption):
        return next((w for w in owned(proc.pid) if visible(w) and txt(title,w)==caption),None)
    def choose(caption,key,path,capture_name,cmd):
        if mode=='keyboard':
            activate(h,report)
            chord(h,0x11,key)
        else:
            assert enabled(h) and post(h,0x111,cmd,0),('WM_COMMAND',cmd)
        w=wait(lambda:dialog(caption),caption)
        message(w,0)
        assert not enabled(h),('file dialog not modal',caption)
        route={'mode':mode,'key':key if mode=='keyboard' else None,
               'command_id':cmd,'caption':caption,'status':'OPENED'}
        report.setdefault('file_dialog_routes',[]).append(route)
        if mode=='keyboard':activate(w,report)
        report['states'][capture_name]=common_dialog_snapshot(w,out,capture_name,report)
        edit=wait(lambda:filename_edit(w),caption+' filename control',10)
        route['filename_control']={'id':controlid(edit),'class':txt(klass,edit),'initial_text':child_text(edit),'parent_class':txt(klass,parentwindow(edit))}
        print('Filename control '+json.dumps(route['filename_control'],ensure_ascii=True),flush=True)
        if mode=='keyboard':
            activate(w,report)
            chord(w,0x12,0x4E)
            time.sleep(.15)
            chord(w,0x11,0x41)
            type_unicode(w,str(path))
        elif key==0x53:
            route['path_input']='addressed WM_CHAR to verified Save Edit'
            enter_save_filename(edit,path)
        else:
            route['path_input']='WM_SETTEXT to verified Open Edit'
            buf=C.create_unicode_buffer(str(path))
            assert message(edit,0x000C,0,C.addressof(buf)),('WM_SETTEXT',caption)
        wait(lambda:filename_edit(w) and child_text(filename_edit(w))==str(path),
             caption+' exact filename text',10)
        route['path_verified']=True
        field=filename_edit(w)
        route['final_filename_text']=child_text(field)
        route['final_combobox_text']=child_text(parentwindow(field))
        print('Verified dialog path '+json.dumps(route,ensure_ascii=True),flush=True)
        # Enter may be consumed by the Explorer autocomplete popup. Invoke
        # the actual common-dialog IDOK command with its own button handle.
        ok=getdlgitem(w,1)
        assert ok and iswindow(ok) and visible(ok) and enabled(ok),('IDOK not ready',caption)
        assert txt(klass,ok).lower()=='button',('unexpected IDOK class',txt(klass,ok))
        route['confirmation']='WM_COMMAND IDOK with actual button HWND'
        assert post(w,0x111,1,ok),('IDOK notification',caption)
        wait(lambda:not dialog(caption),caption+' closed',45)
        route['status']='DIALOG_CLOSED'
        if key==0x4F:
            accept_default_decode_note(h,proc,out,report)
        wait(lambda:enabled(h),caption+' main enabled',45)
        message(h,0)
        route['status']='COMPLETED'
    choose('Open Image / Video file',0x4F,source,'file-open-dialog',lookup(report['states']['initial']['menu'],'&Open Image...\tCtrl+O'))
    # Both exact forms are observed on hosted Windows with the frozen EXE.
    # Record the variation rather than claiming the titles are pixel-identical.
    expected_titles=(source.stem+' - JPEGsnoop',source.name+' - JPEGsnoop')
    wait(lambda:txt(title,h) in expected_titles,'opened JPEG title')
    report['opened_document_title']=txt(title,h)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced') as key:
            report['host_hide_file_ext']=winreg.QueryValueEx(key,'HideFileExt')[0]
    except OSError:
        report['host_hide_file_ext']=None
    print('Document title '+json.dumps({'actual':report['opened_document_title'],
          'host_hide_file_ext':report['host_hide_file_ext']},ensure_ascii=True),flush=True)
    report['states']['opened-jpeg']=snapshot(h,out,'opened-jpeg')
    analysis=full_analysis_text(h)
    analysis_digest=write_analysis_evidence(out/'p122-analysis-view.txt',analysis)
    assert 'Filename: ['+str(source)+']' in analysis,'exact analyzed source path missing'
    missing=[s for s in expected if s not in analysis]
    assert not missing,('missing on-screen JPEG evidence',missing)
    assert hashlib.sha256(source.read_bytes()).hexdigest()==original,'source changed during open'
    report['file_fixture']['analysis_view_evidence']=list(expected)
    report['file_fixture']['sha256_after_open']=original
    report['file_fixture']['analysis_text_sha256']=analysis_digest
    print('Verified on-screen analysis '+json.dumps({'input_sha256':original,'characters':len(analysis),'evidence':list(expected)}),flush=True)
    report['actions'].append({'command':'Ctrl+O open generated JPEG' if mode=='keyboard' else 'WM_COMMAND open generated JPEG','status':'PASS'})
    report['save_files_before']=output_inventory(out)
    try:
        choose('Save JPEGsnoop Log File',0x53,target,'file-save-dialog',lookup(report['states']['initial']['menu'],'&Save Log...\tCtrl+S'))
        wait(lambda:target.is_file() and target.stat().st_size>0,'saved analysis log')
    finally:
        report['save_files_after']=output_inventory(out)
        report['file_fixture']['sha256_after_save_attempt']=hashlib.sha256(source.read_bytes()).hexdigest() if source.is_file() else None
        print('Save attempt evidence '+json.dumps({'files_before':report['save_files_before'],
              'files_after':report['save_files_after'],'expected_path':str(target),
              'input_sha256_before':original,'input_sha256_after':report['file_fixture']['sha256_after_save_attempt']},ensure_ascii=True),flush=True)
        assert report['file_fixture']['sha256_after_save_attempt']==original,'source changed during save attempt'
    raw=target.read_bytes()
    if raw.startswith((b'\xff\xfe',b'\xfe\xff')):log=raw.decode('utf-16')
    elif raw.count(b'\0')>len(raw)//4:log=raw.decode('utf-16le')
    else:log=raw.decode('utf-8-sig',errors='replace')
    missing=[s for s in expected if s not in log]
    assert not missing,('missing JPEG log evidence',missing)
    assert hashlib.sha256(source.read_bytes()).hexdigest()==original,'source changed'
    report['file_fixture']['saved_text_matches_view_normalized']=(log.replace('\r\n','\n')==analysis.replace('\r\n','\n'))
    # b5d produced identical raw TXT on three independent lanes.
    if str(source).lower()==r'd:\a\jpegsnoop\jpegsnoop\_runtime_report\isolated\p122-fixture.jpg':
        # Exact path spelling is part of the report bytes; only assert for the
        # exact reference path, not a different checkout root/case.
        if str(source)==r'D:\a\JPEGSnoop\JPEGSnoop\_runtime_report\isolated\p122-fixture.jpg':
            assert len(raw)==16638 and hashlib.sha256(raw).hexdigest()=='616a69020138ebea5b037561cdc08631c8966b5ed592336a2cbb63b4eeb3bb76','frozen file log mismatch'
            report['file_fixture']['frozen_log_hash']='PASS'
        else:report['file_fixture']['frozen_log_hash']='NOT_COMPARABLE_PATH'
    else:report['file_fixture']['frozen_log_hash']='NOT_COMPARABLE_PATH'
    print('Verified file log '+json.dumps({'input_sha256':original,'log_sha256':hashlib.sha256(raw).hexdigest(),'log_bytes':len(raw),'evidence':list(expected)}),flush=True)
    report['file_fixture'].update({'sha256_after':hashlib.sha256(source.read_bytes()).hexdigest(),
                            'log_bytes':len(raw),'log_sha256':hashlib.sha256(raw).hexdigest(),
                            'required_log_evidence':list(expected)})
    report['actions'].append({'command':'Ctrl+S save verified analysis log' if mode=='keyboard' else 'WM_COMMAND save verified analysis log','status':'PASS'})

def preview_actions(h,work,out,report):
    """Qualify loaded-document View commands using real MFC menu update routing."""
    channels=('RGB\tAlt+1','YCC\tAlt+2','R\tAlt+3','G\tAlt+4','B\tAlt+5',
              'Y (grayscale)\tAlt+6','Cb\tAlt+7','Cr\tAlt+8')
    zooms=('12.5 %','25 %','50 %','100 %','150 %','200 %','300 %','400 %','800 %')
    grid='MCU Grid\tCtrl+G'
    def popup(*labels):
        m=menu(h)
        for label in labels:
            rows=menurows(m)
            indices=[i for i,r in enumerate(rows) if r['text']==label and 'children' in r]
            assert len(indices)==1,(label,indices)
            i=indices[0]
            m=submenu(m,i)
            assert m,(label,'submenu unavailable')
            message(h,0x117,m,i) # WM_INITMENUPOPUP, not a synthetic checkmark
        return menurows(m)
    def entries(group,labels):
        rows=popup('&View',group)
        result=[]
        for label in labels:
            matches=[r for r in rows if r['text']==label and r['id'] is not None]
            assert len(matches)==1,(group,label,matches)
            row=matches[0]
            assert not row['state']&3,(group,label,'disabled')
            result.append(row)
        return result
    def selected(group,labels):
        rows=entries(group,labels)
        checked=[r['text'] for r in rows if r['state']&8]
        assert len(checked)==1,(group,'expected exactly one checked item',checked)
        return checked[0]
    def invoke(group,label):
        row=entries(group,(label,))[0]
        assert enabled(h)
        message(h,0x111,row['id'])
        message(h,0)
        return row['id']
    def capture_state(name):
        report['states'][name]=snapshot(h,out,name)
    def select(group,labels,label,name):
        cid=invoke(group,label)
        actual=selected(group,labels)
        assert actual==label,(group,label,actual)
        capture_state(name)
        report['actions'].append({'command':group+' '+label,'id':cid,'status':'PASS'})
        print('Preview selection '+json.dumps({'group':group,'selected':actual,'id':cid},ensure_ascii=True),flush=True)
    # Source: CimgDecode initializes RGB, 12.5%, grid off. Record current
    # post-open zoom separately because loading may select another zoom.
    initial_channel=selected('Image Chan',channels)
    initial_zoom=selected('Image Zoom',zooms)
    initial_grid=bool(entries('Overlays',(grid,))[0]['state']&8)
    assert initial_channel==channels[0],('initial channel',initial_channel)
    assert not initial_grid,('initial MCU grid',initial_grid)
    report['preview_initial']={'channel':initial_channel,'zoom':initial_zoom,'grid':initial_grid}
    # Use 100% while exercising all channel commands, so the image is visible.
    select('Image Zoom',zooms,'100 %','preview-zoom-100-setup')
    for i,label in enumerate(channels):
        select('Image Chan',channels,label,'preview-channel-'+str(i+1))
    select('Image Chan',channels,initial_channel,'preview-channel-restored')
    for i,label in enumerate(zooms):
        select('Image Zoom',zooms,label,'preview-zoom-'+str(i+1))
    select('Image Zoom',zooms,'100 %','preview-zoom-relative-setup')
    for label,want,name in [('Zoom In\tCtrl++','150 %','preview-zoom-in'),
                            ('Zoom Out\tCtrl+-','100 %','preview-zoom-out')]:
        cid=invoke('Image Zoom',label)
        assert selected('Image Zoom',zooms)==want,(label,want)
        capture_state(name)
        report['actions'].append({'command':label,'id':cid,'status':'PASS'})
    for want,name in [(True,'preview-grid-on'),(False,'preview-grid-off')]:
        cid=invoke('Overlays',grid)
        actual=bool(entries('Overlays',(grid,))[0]['state']&8)
        assert actual==want,('MCU Grid',actual,want)
        capture_state(name)
        report['actions'].append({'command':'MCU Grid '+('on' if want else 'off'),'id':cid,'status':'PASS'})
    select('Image Zoom',zooms,initial_zoom,'preview-zoom-restored')
    final={'channel':selected('Image Chan',channels),'zoom':selected('Image Zoom',zooms),
           'grid':bool(entries('Overlays',(grid,))[0]['state']&8)}
    assert final==report['preview_initial'],('preview restore',final,report['preview_initial'])
    source=work/'p122-fixture.jpg'
    digest=hashlib.sha256(source.read_bytes()).hexdigest()
    assert digest==report['file_fixture']['sha256_before'],'source changed during preview'
    report['preview_final']=final
    report['file_fixture']['sha256_after_preview']=digest
    report['actions'].append({'command':'Preview restore and source immutability','status':'PASS'})
    print('Preview restore PASS '+json.dumps(final,ensure_ascii=True),flush=True)

OPTION_REGISTRY_DEFAULTS={
    'ReprocessAuto':0,'DumpDHTExpand':0,'ExifHideUnk':1,'DecMaker':0,
    'SigSearch':1,'RelaxedParsing':0,'DecScanImg':1,'DecScanImgAc':0,
    'DumpScan':0,'DecScanHisto':0,'DumpHistoY':0
}

def analysis_option_actions(h,work,out,report,mode):
    # Frozen SnoopConfig.cpp and JPEGsnoop.cpp: no registry edits.
    options={'DHT Expand':False,'Hide Unknown EXIF Tags':True,
             'Maker Notes':False,'Signature Search':True,'Relaxed Parsing':False}
    scan={'Decode Image':True,'Full IDCT (AC+DC - slow)':False,
          'No IDCT (DC only - fast)':True,'Histogram RGB':False,
          'Histogram Y':False,'Dump':False}
    def popup(*labels):
        m=menu(h)
        for label in labels:
            indices=[i for i,r in enumerate(menurows(m)) if r['text']==label and 'children' in r]
            assert len(indices)==1,(label,indices)
            i=indices[0];m=submenu(m,i);assert m
            message(h,0x117,m,i)
        return menurows(m)
    def entry(path,label):
        matches=[r for r in popup(*path) if r['text']==label and r['id'] is not None]
        assert len(matches)==1,(path,label,matches)
        row=matches[0]
        return {'id':row['id'],'checked':bool(row['state']&8),'enabled':not bool(row['state']&3)}
    op=('&Options',);sc=('&Options','Scan Segment')
    def expect(path,label,checked=None,active=None):
        actual=entry(path,label)
        if checked is not None:assert actual['checked']==checked,(label,'check',actual,checked)
        if active is not None:assert actual['enabled']==active,(label,'enabled',actual,active)
        return actual
    def invoke(path,label):
        row=expect(path,label,active=True)
        assert enabled(h)
        message(h,0x111,row['id']);message(h,0)
        return row['id']
    def record(label,**evidence):
        report['actions'].append({'command':label,'status':'PASS',**evidence})
        print('Analysis option '+json.dumps({'command':label,**evidence},ensure_ascii=True),flush=True)
    def state():
        return {**{label:entry(op,label) for label in options},
                **{label:entry(sc,label) for label in scan}}
    before=state()
    for label,want in options.items():expect(op,label,want,True)
    for label,want in scan.items():expect(sc,label,want,label!='Histogram Y')
    report['analysis_options_initial']=before
    record('Analysis option defaults')
    for label,want in options.items():
        if label=='DHT Expand':continue
        cid=invoke(op,label);expect(op,label,not want,True)
        invoke(op,label);expect(op,label,want,True)
        record(label+' toggle and restore',id=cid)
    cid=invoke(sc,'Dump');expect(sc,'Dump',True,True)
    invoke(sc,'Dump');expect(sc,'Dump',False,True)
    record('Scan Dump toggle and restore',id=cid)
    cid=invoke(sc,'Full IDCT (AC+DC - slow)')
    expect(sc,'Full IDCT (AC+DC - slow)',True,True)
    expect(sc,'No IDCT (DC only - fast)',False,True)
    invoke(sc,'No IDCT (DC only - fast)')
    expect(sc,'Full IDCT (AC+DC - slow)',False,True)
    expect(sc,'No IDCT (DC only - fast)',True,True)
    record('Full IDCT and No IDCT toggle and restore',id=cid)
    cid=invoke(sc,'Histogram RGB')
    expect(sc,'Histogram RGB',True,True);expect(sc,'Histogram Y',False,True)
    invoke(sc,'Histogram Y');expect(sc,'Histogram Y',True,True)
    report['states']['analysis-histograms-enabled']=snapshot(h,out,'analysis-histograms-enabled')
    invoke(sc,'Histogram Y');expect(sc,'Histogram Y',False,True)
    invoke(sc,'Histogram RGB');expect(sc,'Histogram RGB',False,True)
    expect(sc,'Histogram Y',False,False)
    record('Histogram RGB/Y dependency and restore',id=cid)
    cid=invoke(sc,'Decode Image');expect(sc,'Decode Image',False,True)
    for label in ('Full IDCT (AC+DC - slow)','No IDCT (DC only - fast)','Histogram RGB','Histogram Y'):
        expect(sc,label,active=False)
    report['states']['analysis-decode-disabled']=snapshot(h,out,'analysis-decode-disabled')
    invoke(sc,'Decode Image');expect(sc,'Decode Image',True,True)
    for label in ('Full IDCT (AC+DC - slow)','No IDCT (DC only - fast)','Histogram RGB'):
        expect(sc,label,active=True)
    expect(sc,'Histogram Y',active=False)
    record('Decode Image dependencies and restore',id=cid)
    original=full_analysis_text(h)
    expanded_marker='Expanded Form of Codes:'
    assert expanded_marker not in original
    baseline_raw=(out/'p122-analysis-view.txt').read_bytes()
    assert hashlib.sha256(baseline_raw).hexdigest()==report['file_fixture']['analysis_text_sha256'],'analysis artifact hash mismatch'
    baseline=baseline_raw.decode('utf-8')
    verify_analysis_equal(original,baseline,out,'analysis-before-reprocess')
    print('Exact pre-reprocess analysis baseline PASS',flush=True)
    def reprocess(want,name):
        row=expect(('&File',),'Reprocess File\tCtrl+R',active=True)
        if mode=='keyboard':
            activate(h,report);chord(h,0x11,0x52)
        else:
            message(h,0x111,row['id'])
        def read_expected():
            if not enabled(h):return None
            message(h,0)
            text=full_analysis_text(h)
            return text if (expanded_marker in text)==want and 'Marker: EOI' in text else None
        text=wait(read_expected,'reprocess '+name,30)
        message(h,0)
        assert all(s in text for s in ('Marker: SOI','Marker: SOF0','Marker: EOI','Image Size = 64 x 48'))
        write_analysis_evidence(out/(name+'.txt'),text)
        report['states'][name]=snapshot(h,out,name)
        return text
    cid=invoke(op,'DHT Expand');expect(op,'DHT Expand',True,True)
    assert full_analysis_text(h)==original,'unexpected automatic reprocess'
    expanded=reprocess(True,'analysis-dht-expanded')
    assert len(expanded)>len(original),(len(expanded),len(original))
    record('DHT Expand and explicit reprocess',id=cid,characters=len(expanded),
           route='Ctrl+R' if mode=='keyboard' else 'WM_COMMAND')
    invoke(op,'DHT Expand');expect(op,'DHT Expand',False,True)
    restored=reprocess(False,'analysis-dht-restored')
    verify_analysis_equal(restored,original,out,'analysis-restored-baseline',normalize=True)
    record('DHT restore and exact normalized analysis',characters=len(restored))
    final=state()
    assert final==before,('analysis option restore',before,final)
    report['analysis_options_final']=final
    digest=hashlib.sha256((work/'p122-fixture.jpg').read_bytes()).hexdigest()
    assert digest==report['file_fixture']['sha256_before'],'source changed during analysis option tests'
    report['file_fixture']['sha256_after_analysis_options']=digest
    record('Analysis options restore and source immutability')

def verify_analysis_option_registry(report):
    actual={}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,REG+r'\General') as key:
        for name,want in OPTION_REGISTRY_DEFAULTS.items():
            value,kind=winreg.QueryValueEx(key,name)
            actual[name]=value
            assert (value,kind)==(want,winreg.REG_DWORD),(name,value,kind,want)
    report['analysis_options_persisted']=actual
    report['actions'].append({'command':'Analysis option defaults persisted','status':'PASS'})
    print('Analysis options persisted '+json.dumps(actual),flush=True)

def document_dialog_actions(h,proc,work,out,report):
    # Actual frozen product dialogs. Only isolated fixtures/profile are used.
    def dialog(caption):
        return next((w for w in owned(proc.pid) if visible(w) and
                     txt(klass,w)=='#32770' and txt(title,w)==caption),None)
    def open_dialog(label,caption):
        assert enabled(h)
        cid=lookup(menurows(menu(h)),label)
        assert post(h,0x111,cid,0)
        w=wait(lambda:dialog(caption),caption)
        message(w,0)
        assert not enabled(h),('dialog not modal',caption)
        return w
    def control(w,cid,kind):
        matches=[e for e in collect(enumchild,w) if controlid(e)==cid and
                 txt(klass,e).lower()==kind.lower() and visible(e)]
        assert len(matches)==1,(cid,kind,len(matches))
        return matches[0]
    def set_edit(w,cid,value):
        e=control(w,cid,'Edit');assert enabled(e)
        buf=C.create_unicode_buffer(value)
        assert message(e,0x000C,0,C.addressof(buf))
        assert child_text(e)==value,(cid,child_text(e),value)
    def click(w,cid):
        e=control(w,cid,'Button');assert enabled(e)
        assert post(e,0x00F5,0,0),('BM_CLICK',cid)
    def close(w,caption,cid):
        click(w,cid)
        wait(lambda:not dialog(caption) and enabled(h),caption+' closed')
        message(h,0)
    def record(label,**evidence):
        report['actions'].append({'command':label,'status':'PASS',**evidence})
        print('Document dialog '+json.dumps({'command':label,**evidence},ensure_ascii=True),flush=True)
    def shot(w,name):
        report['states'][name]=snapshot(w,out,name)
    source=work/'p122-fixture.jpg'
    db=work/'db'/'JPEGsnoop_db.dat'
    digest=hashlib.sha256(source.read_bytes()).hexdigest()
    db_original=db.read_bytes()
    assert len(db_original)==48,'unexpected initial test database'
    before=full_analysis_text(h)
    def check_analysis(name):
        verify_analysis_equal(full_analysis_text(h),before,out,name)
        assert hashlib.sha256(source.read_bytes()).hexdigest()==digest
    # OffsetDlg.cpp initializes hex mode. Frozen RC puts Decimal before
    # Hex, while Hex starts WS_GROUP. Preserve and report the observed
    # nonexclusive radio behavior instead of silently fixing the product.
    def offset_radio(w,name,want_text,selected_id):
        actual={'hex':message(control(w,1007,'Button'),0x00F0),
                'decimal':message(control(w,1008,'Button'),0x00F0),
                'text':child_text(control(w,1009,'Edit'))}
        report.setdefault('offset_radio_states',{})[name]=actual
        shot(w,name)
        print('Offset radio state '+json.dumps({'name':name,**actual}),flush=True)
        assert actual['text']==want_text,(name,actual,want_text)
        assert actual['hex'] in (0,1) and actual['decimal'] in (0,1),(name,actual)
        assert actual['hex' if selected_id==1007 else 'decimal']==1,(name,actual)
        return actual
    caption='Starting File Offset'
    w=open_dialog('Offset...',caption)
    initial_radio=offset_radio(w,'offset-default','0x00000000',1007)
    assert initial_radio['decimal']==0,initial_radio
    record('Offset dialog defaults')
    set_edit(w,1009,'0x00000010')
    click(w,1008)
    wait(lambda:child_text(control(w,1009,'Edit'))=='16','offset decimal conversion')
    decimal_radio=offset_radio(w,'offset-decimal','16',1008)
    assert decimal_radio['hex']==1,('frozen b8 observed nonexclusive state changed',decimal_radio)
    set_edit(w,1009,'31')
    click(w,1007)
    wait(lambda:child_text(control(w,1009,'Edit'))=='0x0000001F','offset hexadecimal conversion')
    hex_radio=offset_radio(w,'offset-hexadecimal','0x0000001F',1007)
    assert hex_radio['decimal']==1,('frozen b8a observed nonexclusive state changed',hex_radio)
    report['offset_radio_qualification']='OBSERVED_NONEXCLUSIVE_BASELINE_REQUIRES_VISUAL_REVIEW'
    record('Offset hexadecimal and decimal conversion',decimal_state=decimal_radio,hex_state=hex_radio)
    close(w,caption,2)
    check_analysis('offset-cancel-analysis')
    w=open_dialog('Offset...',caption)
    reopened_radio=offset_radio(w,'offset-reopened','0x00000000',1007)
    assert reopened_radio==initial_radio,('offset reopen state',reopened_radio,initial_radio)
    close(w,caption,2)
    record('Offset cancel and reopen preserves zero')
    # RegistryLoadUint uses 999 as an absence sentinel, leaving the
    # constructor's 20 unchanged. Verify before/after exact type.
    def report_limit():
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,REG+r'\Report') as key:
            v,t=winreg.QueryValueEx(key,'ErrMaxDecodeScan')
        assert t==winreg.REG_DWORD
        return v
    def db_path():
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,REG+r'\General') as key:
            v,t=winreg.QueryValueEx(key,'UserDbPath')
        assert t==winreg.REG_SZ
        return v
    original_limit=report_limit()
    original_db=db_path()
    assert original_limit==20,('fresh profile Report ErrMaxDecodeScan',original_limit)
    assert Path(original_db)==db.parent,('unexpected database directory',original_db)
    report['configuration_initial']={'error_limit':original_limit,'db_path':original_db}
    caption='JPEGsnoop Configuration'
    def configuration():
        return open_dialog('Configuration...',caption)
    def values(w,limit):
        assert child_text(control(w,1000,'Edit'))==original_db
        assert child_text(control(w,1028,'Edit'))==str(limit)
    w=configuration();values(w,original_limit)
    shot(w,'configuration-default')
    set_edit(w,1028,'37')
    close(w,caption,2)
    assert report_limit()==original_limit and db_path()==original_db
    w=configuration();values(w,original_limit)
    record('Configuration cancel and reopen')
    set_edit(w,1028,'37')
    shot(w,'configuration-modified')
    close(w,caption,1)
    assert report_limit()==37 and db_path()==original_db
    w=configuration();values(w,37)
    shot(w,'configuration-saved')
    record('Configuration Save and registry round-trip',error_limit=37)
    set_edit(w,1028,str(original_limit))
    close(w,caption,1)
    assert report_limit()==original_limit and db_path()==original_db
    w=configuration();values(w,original_limit)
    close(w,caption,2)
    report['configuration_restored']={'error_limit':report_limit(),'db_path':db_path()}
    record('Configuration restored and reopened',error_limit=original_limit)
    # Empty seeded user DB only. No actual user signatures, no deletion.
    caption='Manage User Database'
    w=open_dialog('Manage Local DB...',caption)
    assert message(control(w,1020,'ListBox'),0x018B)==0
    shot(w,'user-database-empty')
    close(w,caption,2)
    assert db.read_bytes()==db_original
    w=open_dialog('Manage Local DB...',caption)
    assert message(control(w,1020,'ListBox'),0x018B)==0
    close(w,caption,1)
    assert db.read_bytes()==db_original
    record('Empty user database cancel and OK byte-exact',bytes=len(db_original),
           sha256=hashlib.sha256(db_original).hexdigest())
    check_analysis('document-dialogs-analysis')
    assert report_limit()==original_limit and db_path()==original_db
    report['file_fixture']['sha256_after_document_dialogs']=digest
    record('Document dialogs preserve analysis and source')

def verify_document_dialog_registry(report):
    expected=report['configuration_initial']
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,REG+r'\Report') as key:
        assert winreg.QueryValueEx(key,'ErrMaxDecodeScan')==(expected['error_limit'],winreg.REG_DWORD)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,REG+r'\General') as key:
        assert winreg.QueryValueEx(key,'UserDbPath')==(expected['db_path'],winreg.REG_SZ)
    report['actions'].append({'command':'Restored configuration persisted after exit','status':'PASS'})
    print('Restored configuration persisted after exit PASS',flush=True)

def real_batch_actions(h,proc,work,out,report,source_root,workers=1,fixture_count=2,previous_workers=1):
    """Real GUI batch with independent output roots and explicit worker count."""
    assert workers in (1,4,128) and fixture_count in (2,8,128)
    baseline=(fixture_count==2)
    stress=(fixture_count==128)
    assert not baseline or workers==1
    assert not stress or workers in (1,128)
    group='stress' if stress else 'parallel'
    key='real_batch' if baseline else group+'_batch_'+str(workers)
    prefix='batch-real' if baseline else 'batch-'+group+'-'+str(workers)
    root_name='batch-test' if baseline else prefix
    import random
    root=work/root_name
    inp=root/'input';logs=root/'logs';exports=root/'recovered'
    for p in (inp/'nested',logs,exports):p.mkdir(parents=True)
    fixtures={}
    specs=[('root.jpg',12209),('nested/child.jpg',12210)]
    if not baseline:
        specs.extend((('nested/' if i%2 else '')+'extra-'+str(i)+'.jpg',12211+i) for i in range(fixture_count-2))
    for rel,seed in specs:
        rng=random.Random(seed)
        image=Image.frombytes('RGB',(128,96),rng.randbytes(128*96*3))
        p=inp/rel
        image.save(p,format='JPEG',quality=90,subsampling=0,progressive=False)
        raw=p.read_bytes()
        assert len(raw)>=2048 and raw[:2]==b'\xff\xd8' and raw[-2:]==b'\xff\xd9'
        with Image.open(p) as check:check.load();assert check.size==(128,96)
        fixtures[rel]={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
    (inp/'empty.jpg').write_bytes(b'')
    fixtures['empty.jpg']={'bytes':0,'sha256':hashlib.sha256(b'').hexdigest()}
    report[key]={'inputs':fixtures,'status':'RUNNING','requested_workers':workers,'expected_started_workers':min(workers,fixture_count),'root':root_name}
    def manifest(folder):
        return {p.relative_to(folder).as_posix():{'bytes':p.stat().st_size,
                'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
                for p in sorted(folder.rglob('*')) if p.is_file()}
    assert manifest(inp)==fixtures
    header=(source_root/'source/resource.h').read_text(encoding='utf-8-sig',errors='replace')
    ids={k:int(v) for k,v in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$',header,re.M)}
    def control(w,name,kind):
        cid=ids[name] if isinstance(name,str) else name
        matches=[e for e in collect(enumchild,w) if visible(e) and controlid(e)==cid
                 and txt(klass,e).lower()==kind.lower()]
        assert len(matches)==1,(name,kind,len(matches))
        return matches[0]
    def modal(caption):
        return next((w for w in owned(proc.pid) if visible(w) and
                     txt(klass,w)=='#32770' and txt(title,w)==caption),None)
    def set_path(w,name,path):
        e=control(w,name,'Edit');assert enabled(e)
        buf=C.create_unicode_buffer(str(path))
        assert message(e,0x000C,0,C.addressof(buf)),name
        assert child_text(e)==str(path),(name,child_text(e),str(path))
    def record(label,**extra):
        label=label if baseline else f'{group.capitalize()} {workers}: '+label
        report['actions'].append({'command':label,'status':'PASS',**extra})
        print('Real batch '+json.dumps({'command':label,**extra},ensure_ascii=True),flush=True)
    def batch():
        cid=lookup(menurows(menu(h)),'Batch Process...')
        assert post(h,0x111,cid,0)
        w=wait(lambda:modal('Batch Processing'),'real Batch dialog')
        message(w,0);assert not enabled(h)
        return w
    w=batch()
    for name,value in [('IDC_EDIT_WORKERS',str(previous_workers)),('IDC_EDIT_FORMATS','*'),
                       ('IDC_EDIT_MIN_EXPORT_VALUE','2048'),('IDC_EDIT_EXPORT_LIMIT_MB','200')]:
        assert child_text(control(w,name,'Edit'))==value,(name,value)
    for name,value in [('IDC_CHECK_SUBDIRS',1),('IDC_CHECK_JPEG_AUTO_REPAIR',0),
                       ('IDC_CHECK_REPAIR_EXISTING',0)]:
        assert message(control(w,name,'Button'),0x00F0)==value,(name,value)
    for name,value in [('IDC_COMBO_MIN_EXPORT_UNIT',0),('IDC_COMBO_MAX_EXPORT_UNIT',2)]:
        assert message(control(w,name,'ComboBox'),0x0147)==value,(name,value)
    bindings=(('IDC_EDIT_DIR_SRC',inp),('IDC_EDIT_DIR_DST',logs),('IDC_EDIT_DIR_EXTRACT',exports))
    for name,path in bindings:set_path(w,name,path)
    set_path(w,'IDC_EDIT_WORKERS',workers)
    report['states'][prefix+'-configured']=snapshot(w,out,prefix+'-configured')
    record('Real batch isolated paths and default controls')
    previous_title=txt(title,h)
    ok=control(w,1,'Button');assert enabled(ok)
    start=time.perf_counter()
    assert post(ok,0x00F5,0,0)
    # A tiny batch may finish before the first poll. Completion must be
    # proven by the actual owned message box AND the finished log.
    wait(lambda:not modal('Batch Processing'),'real Batch setup closed',30)
    def completed():
        assert proc.poll() is None,('batch exited',proc.returncode)
        for e in owned(proc.pid):
            if not visible(e) or txt(klass,e)!='#32770':continue
            texts=[child_text(c) for c in collect(enumchild,e)
                   if visible(c) and txt(klass,c)=='Static']
            if 'Batch Processing Complete!' in texts and txt(title,e)=='JPEGsnoop':return e
            if 'Batch processing failed. Check the log.' in texts:
                raise AssertionError('real batch failed')
        return None
    try:
        done=wait(completed,'real Batch completion notice',180 if stress else 120)
        report[key]['observed_completion_seconds']=round(time.perf_counter()-start,6)
        report['states'][prefix+'-complete']=snapshot(done,out,prefix+'-complete')
        assert not enabled(h),'completion notice must be modal'
        text=full_analysis_text(h)
        write_analysis_evidence(out/(prefix+'-analysis.txt'),text)
        assert 'Batch processing started...' in text and 'Batch processing complete' in text
        assert 'Batch processing failed:' not in text and 'Batch processing stopped:' not in text
        worker_line=f'Batch workers: requested {workers}, started {min(workers,fixture_count)}, input files {fixture_count}'
        assert worker_line in text,worker_line
        report[key]['worker_line']=worker_line
        assert f'files {fixture_count}, modern JPEG {fixture_count}, legacy JPEG {fixture_count}, repaired 0' in text
        print('Verified worker counts '+worker_line,flush=True)
        assert 'empty.jpg' not in text
        button=control(done,2,'Button');assert child_text(button)=='OK' and enabled(button)
        report[key]['completion_button']={'id':2,'text':'OK'}
        # Source names and nested report paths are derived from
        # RunBatchChild (modernLog) and the independent legacy export route.
        observed_logs=manifest(logs);observed_exports=manifest(exports)
        report[key]['logs']=observed_logs
        report[key]['exports']=observed_exports
        if stress:
            print('Stress inventory counts '+json.dumps({'logs':len(observed_logs),'exports':len(observed_exports)}),flush=True)
        else:
            print('Real batch output inventory '+json.dumps({'logs':observed_logs,'exports':observed_exports},ensure_ascii=True),flush=True)
        expected_reports={rel+'_report.txt' for rel,_ in specs}
        assert set(observed_logs)==expected_reports,('per-input reports',observed_logs)
        assert all(row['bytes']>0 for row in observed_logs.values()),'empty report'
        report[key]['report_details']={}
        for i,rel in enumerate(sorted(expected_reports)):
            raw=(logs/rel).read_bytes()
            (out/(prefix+'-report-'+str(i)+'.txt')).write_bytes(raw)
            lines=raw.decode('ascii').splitlines()
            size=fixtures[rel.removesuffix('_report.txt')]['bytes']
            assert len(lines)==5,('report lines',lines)
            assert lines[0]=='JPEGsnoop Modern 64-bit JPEG recovery'
            assert lines[1]==f'Input size: {size} bytes'
            assert lines[2] in ('CPU scan: AVX2','CPU scan: SSE2/scalar'),lines[2]
            match=re.fullmatch(r'EOI_FOUND_NOT_PIXEL_VERIFIED start=0 end=(\d+) bytes=(\d+) size=128x96 segments=(\d+) scans=(\d+)',lines[3])
            assert match and tuple(map(int,match.groups()[:2]))==(size,size),lines[3]
            assert int(match.group(3))==9 and int(match.group(4))==1,lines[3]
            summary=re.fullmatch(r'Candidates=(\d+) Rejected=(\d+) Complete=1 Truncated=0',lines[4])
            assert summary and int(summary.group(1))==int(summary.group(2))+1,lines[4]
            canonical=raw.replace(lines[2].encode('ascii'),b'CPU scan: <architecture>',1)
            report[key]['report_details'][rel]={'cpu':lines[2],
                'canonical_sha256':hashlib.sha256(canonical).hexdigest(),'lines':lines}
        # Frozen b9a canonical SHA-256: only CPU scan label is replaced.
        frozen={'nested/child.jpg_report.txt':'9a71340850a49013eb0a4c3734cb8c1ff2a5b5be76781e15cd23648228cdc59f',
                'root.jpg_report.txt':'5dcdf21c081f8753be45ea92671099775d5120311fbc0c4e90b036c7a52fa5cb'}
        for rel,want in frozen.items():
            assert report[key]['report_details'][rel]['canonical_sha256']==want,(rel,'frozen report mismatch')
        if not stress:print('Real batch report details '+json.dumps(report[key]['report_details']),flush=True)
        record('Real batch recursive per-input reports and zero-size skip')
        jpg={k:v for k,v in observed_exports.items() if k.lower().endswith('.jpg')}
        assert len(jpg)==2*fixture_count and set(jpg)==set(observed_exports),('expected exact JPG output count',observed_exports)
        for rel,_ in specs:
            wanted=fixtures[rel]
            matches=[name for name,row in jpg.items() if row==wanted]
            modern=[name for name in matches if '.carver.export' in name and name.startswith('JPG/')]
            legacy=[name for name in matches if '.legacy.export' in name and name.startswith('JPG/')]
            assert len(modern)==len(legacy)==1,('missing or duplicated decoder output',rel,matches,observed_exports)
            for name in matches:
                with Image.open(exports/name) as im:im.load();assert im.size==(128,96)
        assert all(row in [fixtures[rel] for rel,_ in specs] for row in jpg.values()),('unexpected recovered JPEG bytes',jpg)
        record('Real batch modern and legacy byte-exact JPEG outputs')
        assert manifest(inp)==fixtures,'batch modified inputs'
        assert hashlib.sha256((work/'p122-fixture.jpg').read_bytes()).hexdigest()==report['file_fixture']['sha256_before']
        record('Real batch source integrity')
        for i,name in enumerate(sorted(jpg)):
            (out/(prefix+'-recovered-'+str(i)+'.jpg')).write_bytes((exports/name).read_bytes())
        assert post(button,0x00F5,0,0)
        wait(lambda:not iswindow(done) and enabled(h),'batch completion dismissed',30)
        message(h,0)
        assert txt(title,h)==previous_title,('batch title restore',txt(title,h),previous_title)
        report['states'][prefix+'-restored']=snapshot(h,out,prefix+'-restored')
        record('Real batch completes and restores main window')
        w=batch()
        for name,path in bindings:
            assert child_text(control(w,name,'Edit'))==str(path),(name,child_text(control(w,name,'Edit')),str(path))
        assert message(control(w,'IDC_CHECK_SUBDIRS','Button'),0x00F0)==1
        assert child_text(control(w,'IDC_EDIT_WORKERS','Edit'))==str(workers)
        cancel=control(w,2,'Button');assert post(cancel,0x00F5,0,0)
        wait(lambda:not modal('Batch Processing') and enabled(h),'Batch reopen cancel')
        record('Real batch saved paths reopen')
        report[key]['status']='PASS'
    except Exception as exc:
        report[key]['status']='FAIL'
        report[key]['error']=repr(exc)
        raise
    finally:
        report[key]['inputs_after']=manifest(inp)
        report[key]['logs']=manifest(logs)
        report[key]['exports']=manifest(exports)
        (out/(prefix+'-inventory.json')).write_text(json.dumps(report[key],indent=2),encoding='utf-8')
        if stress:
            print('Stress final evidence '+json.dumps({'status':report[key]['status'],'requested':workers,
                  'worker_line':report[key].get('worker_line'),'reports':len(report[key]['logs']),
                  'exports':len(report[key]['exports']),'elapsed_seconds':report[key].get('observed_completion_seconds'),
                  'source_unchanged':report[key]['inputs_after']==fixtures,'error':report[key].get('error')}),flush=True)
        else:
            print('Real batch final evidence '+json.dumps(report[key],ensure_ascii=True),flush=True)
        assert report[key]['inputs_after']==fixtures,'batch modified inputs'

def parallel_batch_actions(h,proc,work,out,report,source_root):
    for workers,previous in [(1,1),(4,1),(128,4)]:
        real_batch_actions(h,proc,work,out,report,source_root,workers,8,previous)
    reference=report['parallel_batch_1']
    parity={}
    for workers in (1,4,128):
        actual=report['parallel_batch_'+str(workers)]
        assert actual['status']=='PASS'
        assert actual['inputs']==reference['inputs'],(workers,'fixture mismatch')
        assert actual['inputs_after']==reference['inputs'],(workers,'source modified')
        # Catalog index filenames are part of the frozen product contract.
        assert actual['exports']==reference['exports'],(workers,'export manifest mismatch')
        assert actual['logs']==reference['logs'],(workers,'raw report manifest mismatch')
        assert actual['report_details']==reference['report_details'],(workers,'report detail mismatch')
        parity[str(workers)]={'started':actual['expected_started_workers'],
                             'inputs':8,'outputs':16,'reports':8}
    report['parallel_parity']={'status':'PASS','modes':parity}
    (out/'batch-parallel-parity.json').write_text(json.dumps(report['parallel_parity'],indent=2),encoding='utf-8')
    print('Parallel batch exact parity PASS '+json.dumps(parity),flush=True)
    report['actions'].append({'command':'Parallel batch exact 1/4/128-request parity','status':'PASS'})

def stress_batch_actions(h,proc,work,out,report,source_root):
    # 128 nonempty distinct files: the source clamps concurrency to the
    # catalog size, so this time it must actually start all 128 workers.
    real_batch_actions(h,proc,work,out,report,source_root,1,128,128)
    real_batch_actions(h,proc,work,out,report,source_root,128,128,1)
    one=report['stress_batch_1']
    many=report['stress_batch_128']
    assert one['status']==many['status']=='PASS'
    assert len(one['inputs'])==129 and len(many['inputs'])==129
    assert len({v['sha256'] for v in one['inputs'].values()})==129,'fixtures must be distinct'
    for field in ('inputs','inputs_after','logs','exports','report_details'):
        assert one[field]==many[field],('128 worker parity',field)
    assert len(many['exports'])==256 and len(many['logs'])==128
    assert many['worker_line']=='Batch workers: requested 128, started 128, input files 128'
    # Exact byte/hash parity across worker counts is the acceptance gate.
    # Polling-inclusive elapsed values are evidence, not speedup targets.
    result={'status':'PASS','requested_workers':[1,128],'started_workers':[1,128],
            'nonempty_inputs':128,'empty_inputs':1,'outputs_per_run':256,
            'reports_per_run':128,'elapsed_seconds':{
                '1':one['observed_completion_seconds'],'128':many['observed_completion_seconds']},
            'timing_scope':'GUI OK to observed completion notice, not a benchmark',
            'parity_fields':['inputs','inputs_after','logs','exports','report_details']}
    report['stress_parity']=result
    (out/'batch-stress-parity.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Stress batch exact parity PASS '+json.dumps(result),flush=True)
    report['actions'].append({'command':'Stress batch exact 1/128-started parity','status':'PASS'})

def active_stop_actions(h,proc,work,out,report,source_root):
    """Stop a real, deliberately longer batch on test-owned JPEG inputs."""
    import random, shutil
    root=work/'batch-stop'
    inp=root/'input';logs=root/'logs';exports=root/'recovered'
    for p in (inp,logs,exports):p.mkdir(parents=True)
    total=64
    width,height=3072,2048
    # One complete deterministic noise image, copied to distinct paths.
    # No private files, synthetic padding, or malformed media.
    rng=random.Random(122110)
    sample=root/'fixture.jpg'
    image=Image.frombytes('RGB',(width,height),rng.randbytes(width*height*3))
    image.save(sample,format='JPEG',quality=90,subsampling=0,progressive=False)
    del image
    def file_digest(p):
        with p.open('rb') as f:
            return {'bytes':p.stat().st_size,'sha256':hashlib.file_digest(f,'sha256').hexdigest()}
    wanted=file_digest(sample)
    assert 2048<=wanted['bytes']<=200*1024*1024
    assert wanted['bytes']*total<=2*1024**3,'bounded fixture storage'
    with Image.open(sample) as im:im.load();assert im.size==(width,height)
    assert shutil.disk_usage(root).free>3*wanted['bytes']*total+256*1024**2,'insufficient disk for isolated stop fixture'
    for i in range(total):shutil.copyfile(sample,inp/f'input-{i:03d}.jpg')
    def manifest(folder):
        return {p.relative_to(folder).as_posix():file_digest(p)
                for p in sorted(folder.rglob('*')) if p.is_file()}
    original=manifest(inp)
    assert len(original)==total and all(v==wanted for v in original.values())
    state={'status':'RUNNING','fixture':wanted,'width':width,'height':height,
           'input_count':total,'input_manifest':original,'transitions':[]}
    report['active_stop']=state
    header=(source_root/'source/resource.h').read_text(encoding='utf-8-sig',errors='replace')
    ids={k:int(v) for k,v in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$',header,re.M)}
    def control(w,name,kind):
        cid=ids[name] if isinstance(name,str) else name
        matches=[e for e in collect(enumchild,w) if visible(e) and controlid(e)==cid
                 and txt(klass,e).lower()==kind.lower()]
        assert len(matches)==1,(name,kind,len(matches))
        return matches[0]
    def modal(caption):
        return next((w for w in owned(proc.pid) if visible(w) and txt(klass,w)=='#32770'
                     and txt(title,w)==caption),None)
    def batch():
        assert enabled(h)
        assert post(h,0x111,lookup(menurows(menu(h)),'Batch Process...'),0)
        w=wait(lambda:modal('Batch Processing'),'stop Batch dialog')
        message(w,0);assert not enabled(h)
        return w
    def set_edit(w,name,value):
        e=control(w,name,'Edit');assert enabled(e)
        buf=C.create_unicode_buffer(str(value))
        assert message(e,0x000C,0,C.addressof(buf))
        assert child_text(e)==str(value),(name,child_text(e),str(value))
    def record(label,**extra):
        report['actions'].append({'command':label,'status':'PASS',**extra})
        print('Active stop '+json.dumps({'command':label,**extra}),flush=True)
    def stop_menu():
        m=menu(h)
        roots=menurows(m)
        indices=[i for i,r in enumerate(roots) if r['text']=='&File' and 'children' in r]
        assert len(indices)==1
        i=indices[0];sub=submenu(m,i);assert sub
        message(h,0x117,sub,i)
        rows=[r for r in menurows(sub) if r['text']=='Stop Batch Process']
        assert len(rows)==1 and rows[0]['id']==ids['ID_FILE_STOPBATCHPROCESS']
        return not bool(rows[0]['state']&3)
    def probe(label,require_active=True):
        assert proc.poll() is None and enabled(h)
        begin=time.perf_counter();message(h,0)
        elapsed=time.perf_counter()-begin
        caption=txt(title,h)
        active=stop_menu()
        evidence={'phase':label,'title':caption,'stop_enabled':active,
                  'minimized':bool(isiconic(h)),'wm_null_seconds':round(elapsed,6)}
        state['transitions'].append(evidence)
        print('Active stop transition '+json.dumps(evidence),flush=True)
        assert elapsed<=5.0,('UI response exceeded bound',evidence)
        if require_active:
            assert active and caption.startswith('JPEGsnoop - Batch'),('not actively processing',evidence)
        else:assert not active,('Stop still enabled',evidence)
        return evidence
    bindings=(('IDC_EDIT_DIR_SRC',inp),('IDC_EDIT_DIR_DST',logs),('IDC_EDIT_DIR_EXTRACT',exports))
    prior_title=txt(title,h)
    try:
        w=batch()
        assert child_text(control(w,'IDC_EDIT_WORKERS','Edit'))=='128'
        for name,path in bindings:set_edit(w,name,path)
        set_edit(w,'IDC_EDIT_WORKERS',1)
        for name,value in [('IDC_CHECK_SUBDIRS',1),('IDC_CHECK_JPEG_AUTO_REPAIR',0),
                           ('IDC_CHECK_REPAIR_EXISTING',0)]:
            assert message(control(w,name,'Button'),0x00F0)==value
        assert child_text(control(w,'IDC_EDIT_FORMATS','Edit'))=='*'
        report['states']['batch-stop-configured']=snapshot(w,out,'batch-stop-configured')
        record('Active stop isolated sustained fixture configured',bytes_per_input=wanted['bytes'],inputs=total)
        assert post(control(w,1,'Button'),0x00F5,0,0)
        wait(lambda:not modal('Batch Processing'),'stop Batch setup closed',30)
        def processing():
            assert proc.poll() is None
            if txt(title,h).startswith('JPEGsnoop - Batch') and enabled(h):
                text=full_analysis_text(h)
                return text if f'Batch workers: requested 1, started 1, input files {total}' in text and re.search(r'Batch processed file \d+ of '+str(total),text) else None
            if modal('JPEGsnoop'):raise AssertionError('Batch completed or failed before active test')
            return None
        started=wait(processing,'active Batch with at least one completed input',60)
        write_analysis_evidence(out/'batch-stop-before.txt',started)
        probe('running')
        record('Active Batch progress and UI message response')
        # Post normal system window commands and prove actual minimized and
        # restored state while Stop is still available.
        assert post(h,0x112,0xF020,0)
        wait(lambda:isiconic(h),'active Batch minimized',5)
        probe('minimized')
        assert post(h,0x112,0xF120,0)
        wait(lambda:not isiconic(h) and visible(h),'active Batch restored',5)
        probe('restored')
        record('Active Batch minimize and restore while running')
        before_stop=full_analysis_text(h)
        write_analysis_evidence(out/'batch-stop-pre-command.txt',before_stop)
        progress=[int(v) for v in re.findall(r'Batch processed file (\d+) of '+str(total),before_stop)]
        assert progress and 1<=max(progress)<total,('not a partial running batch',progress)
        assert stop_menu()
        stop_time=time.perf_counter()
        # Synchronous bounded WM_COMMAND proves the real handler returned.
        message(h,0x111,ids['ID_FILE_STOPBATCHPROCESS'])
        assert not stop_menu(),'Stop remains enabled after request'
        record('Active Batch Stop command accepted',completed_before=max(progress))
        def stopped():
            assert proc.poll() is None
            if modal('JPEGsnoop'):raise AssertionError('unexpected modal after Stop')
            if txt(title,h)==prior_title and enabled(h):
                text=full_analysis_text(h)
                return text if 'Batch processing stopped:' in text else None
            return None
        final=wait(stopped,'active Batch stopped and title restored',120)
        state['stop_elapsed_seconds']=round(time.perf_counter()-stop_time,6)
        write_analysis_evidence(out/'batch-stop-final.txt',final)
        assert 'Stop requested: no new input files will start. Active files will finish safely.' in final
        match=re.search(r'Batch processing stopped: Stopped by user after (\d+) of (\d+) input files\. Existing exports and reports were preserved\.',final)
        assert match,('missing stopped summary',final[-2000:])
        completed,count=map(int,match.groups())
        assert count==total and 1<=completed<total and completed>=max(progress)
        assert 'Batch processing failed:' not in final and 'Batch processing complete' not in final
        state['completed_before_stop']=max(progress);state['completed_final']=completed
        probe('stopped',False)
        statusbars=[e for e in collect(enumchild,h) if visible(e) and controlid(e)==59393
                    and txt(klass,e)=='msctls_statusbar32']
        assert len(statusbars)==1 and child_text(statusbars[0])=='Batch processing stopped by user'
        report['states']['batch-stop-restored']=snapshot(h,out,'batch-stop-restored')
        record('Active Batch stopped without success modal and restored UI',completed=completed,total=total)
        # Every finished input must have one report and two exact JPEG copies;
        # no outputs for any input outside the completed subset.
        observed_logs=manifest(logs);observed_exports=manifest(exports)
        state['logs']=observed_logs;state['exports']=observed_exports
        assert len(observed_logs)==completed and len(observed_exports)==2*completed
        finished_names=set()
        for rel in observed_logs:
            assert rel.endswith('_report.txt')
            name=rel.removesuffix('_report.txt')
            assert name in original
            finished_names.add(name)
            text=(logs/rel).read_bytes().decode('ascii')
            assert f'Input size: {wanted["bytes"]} bytes' in text
            assert f'bytes={wanted["bytes"]} size={width}x{height}' in text
            assert 'Complete=1 Truncated=0' in text
        counts={name:{'carver':0,'legacy':0} for name in finished_names}
        for rel,row in observed_exports.items():
            assert row==wanted,('stop output not byte exact',rel,row)
            match=re.fullmatch(r'JPG/\d+_(input-\d{3}\.jpg)\.(carver|legacy)\.export\.\d+\.jpg',rel)
            assert match and match.group(1) in counts,('unexpected stop output',rel)
            counts[match.group(1)][match.group(2)]+=1
        assert all(v=={'carver':1,'legacy':1} for v in counts.values()),counts
        state['completed_names']=sorted(finished_names)
        record('Active Batch completed outputs preserved exactly',completed=completed,outputs=len(observed_exports))
        assert manifest(inp)==original
        assert file_digest(sample)==wanted
        assert hashlib.sha256((work/'p122-fixture.jpg').read_bytes()).hexdigest()==report['file_fixture']['sha256_before']
        record('Active Batch all source files unchanged')
        w=batch()
        for name,path in bindings:
            assert child_text(control(w,name,'Edit'))==str(path)
        assert child_text(control(w,'IDC_EDIT_WORKERS','Edit'))=='1'
        assert post(control(w,2,'Button'),0x00F5,0,0)
        wait(lambda:not modal('Batch Processing') and enabled(h),'stopped Batch reopen cancel')
        record('Active Batch dialog reopens after Stop')
        state['status']='PASS'
    except Exception as exc:
        state['status']='FAIL';state['error']=repr(exc)
        raise
    finally:
        state['input_manifest_after']=manifest(inp)
        state['logs']=manifest(logs);state['exports']=manifest(exports)
        (out/'batch-stop-inventory.json').write_text(json.dumps(state,indent=2),encoding='utf-8')
        print('Active stop final evidence '+json.dumps({k:v for k,v in state.items()
              if k not in ('input_manifest','input_manifest_after','logs','exports','completed_names')}),flush=True)
        assert state['input_manifest_after']==original,'stop test input modified'

def standalone_repair_actions(h,proc,work,out,report,source_root):
    # Same real baseline JPEG damage cases as JpegRepairRealSmoke.py.
    from JpegRepairRealSmoke import remove_dht
    root=work/'batch-repair'
    inp=root/'input';logs=root/'logs';exports=root/'recovered'
    for p in (inp,logs,exports):p.mkdir(parents=True)
    reference=root/'reference.jpg'
    photo=Image.new('RGB',(93,71))
    pixels=photo.load()
    for y in range(71):
        for x in range(93):
            pixels[x,y]=((x*3+y*2)%256,(x*11+y*5)%256,(x+19*y)%256)
    photo.save(reference,'JPEG',quality=91,subsampling=0,progressive=False)
    original=reference.read_bytes()
    assert original.endswith(b'\xff\xd9')
    with Image.open(reference) as im:expected=im.convert('RGB').tobytes()
    cases={'valid.jpg':original,'missing_eoi.jpg':original[:-2],
           'missing_dht.jpg':remove_dht(original),'missing_both.jpg':remove_dht(original)[:-2]}
    for name,raw in cases.items():(inp/name).write_bytes(raw)
    def manifest(folder):
        return {p.relative_to(folder).as_posix():{'bytes':p.stat().st_size,
                'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
                for p in sorted(folder.rglob('*')) if p.is_file()}
    before=manifest(inp)
    state={'status':'RUNNING','inputs':before,'reference_sha256':hashlib.sha256(original).hexdigest(),
           'reference_pixel_sha256':hashlib.sha256(expected).hexdigest(),'runs':[]}
    report['standalone_repair']=state
    header=(source_root/'source/resource.h').read_text(encoding='utf-8-sig',errors='replace')
    ids={k:int(v) for k,v in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$',header,re.M)}
    def control(w,name,kind):
        cid=ids[name] if isinstance(name,str) else name
        matches=[e for e in collect(enumchild,w) if visible(e) and controlid(e)==cid
                 and txt(klass,e).lower()==kind.lower()]
        assert len(matches)==1,(name,kind,len(matches))
        return matches[0]
    def modal(caption):
        return next((w for w in owned(proc.pid) if visible(w) and
                     txt(klass,w)=='#32770' and txt(title,w)==caption),None)
    def record(label,**extra):
        report['actions'].append({'command':label,'status':'PASS',**extra})
        print('Standalone repair '+json.dumps({'command':label,**extra}),flush=True)
    def open_batch():
        assert enabled(h)
        assert post(h,0x111,lookup(menurows(menu(h)),'Batch Process...'),0)
        w=wait(lambda:modal('Batch Processing'),'repair Batch dialog')
        message(w,0);assert not enabled(h)
        return w
    def set_edit(w,name,value):
        e=control(w,name,'Edit');assert enabled(e)
        buf=C.create_unicode_buffer(str(value))
        assert message(e,0x000C,0,C.addressof(buf))
        assert child_text(e)==str(value)
    def run(number):
        w=open_batch()
        assert message(control(w,'IDC_CHECK_REPAIR_EXISTING','Button'),0x00F0)==0
        assert message(control(w,'IDC_CHECK_JPEG_AUTO_REPAIR','Button'),0x00F0)==0
        assert child_text(control(w,'IDC_EDIT_WORKERS','Edit'))=='1'
        for name,path in [('IDC_EDIT_DIR_SRC',inp),('IDC_EDIT_DIR_DST',logs),('IDC_EDIT_DIR_EXTRACT',exports)]:
            set_edit(w,name,path)
        check=control(w,'IDC_CHECK_REPAIR_EXISTING','Button')
        assert post(check,0x00F5,0,0)
        wait(lambda:message(check,0x00F0)==1,'standalone repair checked')
        assert not enabled(control(w,'IDC_CHECK_JPEG_AUTO_REPAIR','Button'))
        assert not enabled(control(w,'IDC_EDIT_FORMATS','Edit'))
        assert not enabled(control(w,'IDC_EDIT_MIN_EXPORT_VALUE','Edit'))
        prefix='batch-repair-'+str(number)
        report['states'][prefix+'-configured']=snapshot(w,out,prefix+'-configured')
        previous_title=txt(title,h)
        assert post(control(w,1,'Button'),0x00F5,0,0)
        wait(lambda:not modal('Batch Processing'),'repair setup closed',30)
        def finished():
            assert proc.poll() is None
            w=modal('JPEGsnoop')
            if not w:return None
            texts=[child_text(e) for e in collect(enumchild,w) if visible(e) and txt(klass,e)=='Static']
            assert 'Batch processing failed. Check the log.' not in texts
            return w if 'Batch Processing Complete!' in texts else None
        done=wait(finished,'standalone repair completion',120)
        text=full_analysis_text(h)
        write_analysis_evidence(out/(prefix+'-analysis.txt'),text)
        assert 'Batch workers: requested 1, started 1, input files 4' in text
        assert 'files 4, modern JPEG 0, legacy JPEG 0, repaired 3' in text
        assert 'Batch processing complete' in text
        assert 'Batch processing failed:' not in text and 'Batch processing stopped:' not in text
        report['states'][prefix+'-complete']=snapshot(done,out,prefix+'-complete')
        button=control(done,2,'Button')
        assert child_text(button)=='OK' and enabled(button)
        assert post(button,0x00F5,0,0)
        wait(lambda:not iswindow(done) and enabled(h),'repair completion dismissed')
        assert txt(title,h)==previous_title
        message(h,0)
        state['runs'].append({'number':number,'outputs':manifest(exports),'logs':manifest(logs)})
        return state['runs'][-1]['outputs']
    def verify_new(rows,number):
        assert len(rows)==3,('expected three repaired copies',rows)
        found={}
        suffixes={'missing_eoi.jpg':'eoi','missing_dht.jpg':'dht','missing_both.jpg':'dht_eoi'}
        for name,row in rows.items():
            assert name.startswith('JPG_RECOVERED/') and name.endswith('.jpg')
            assert '.unverified' not in name
            matches=[src for src in suffixes if '_'+src+'.recovered.export.'+suffixes[src] in name]
            assert len(matches)==1,(name,matches)
            src=matches[0];assert src not in found
            raw=(exports/name).read_bytes()
            assert raw.startswith(b'\xff\xd8') and raw.endswith(b'\xff\xd9')
            if src=='missing_eoi.jpg':assert raw==original,'EOI-only repair must restore exact bytes'
            with Image.open(exports/name) as im:
                assert im.size==(93,71)
                assert im.convert('RGB').tobytes()==expected,('repaired pixels differ',src)
            (out/('batch-repair-'+str(number)+'-'+src)).write_bytes(raw)
            found[src]=row
        assert set(found)==set(suffixes)
        return found
    try:
        first=run(1)
        record('Standalone repair completes with three verified repairs')
        first_payloads=verify_new(first,1)
        record('Standalone repair EOI DHT and combined pixel equality')
        assert manifest(logs)=={},'standalone repair must not create decoder logs'
        assert manifest(inp)==before
        record('Standalone repair valid JPEG unchanged and no extra reports')
        second=run(2)
        assert len(second)==6 and all(second.get(k)==v for k,v in first.items())
        new={k:v for k,v in second.items() if k not in first}
        assert verify_new(new,2)==first_payloads
        record('Standalone repair second run preserves prior outputs')
        assert manifest(logs)=={} and manifest(inp)==before
        assert reference.read_bytes()==original
        assert hashlib.sha256((work/'p122-fixture.jpg').read_bytes()).hexdigest()==report['file_fixture']['sha256_before']
        record('Standalone repair source integrity')
        w=open_batch()
        for name,path in [('IDC_EDIT_DIR_SRC',inp),('IDC_EDIT_DIR_DST',logs),('IDC_EDIT_DIR_EXTRACT',exports)]:
            assert child_text(control(w,name,'Edit'))==str(path)
        assert message(control(w,'IDC_CHECK_REPAIR_EXISTING','Button'),0x00F0)==0
        assert post(control(w,2,'Button'),0x00F5,0,0)
        wait(lambda:not modal('Batch Processing') and enabled(h),'repair reopen cancel')
        record('Standalone repair paths reopen and mode resets')
        state['status']='PASS'
    except Exception as exc:
        state['status']='FAIL';state['error']=repr(exc)
        raise
    finally:
        state['inputs_after']=manifest(inp)
        state['outputs']=manifest(exports);state['logs']=manifest(logs)
        (out/'batch-repair-inventory.json').write_text(json.dumps(state,indent=2),encoding='utf-8')
        print('Standalone repair final evidence '+json.dumps(state),flush=True)
        assert state['inputs_after']==before,'repair modified input'

def automatic_repair_actions(h,proc,work,out,report,source_root):
    """Compare actual extraction with automatic repair off and on."""
    import shutil
    previous=work/'batch-repair'
    original=(previous/'reference.jpg').read_bytes()
    assert hashlib.sha256(original).hexdigest()=='c9c58698d0d62dae063f7f489725cdfad4a13212dd5d63af0dc363c70d7fc8c6'
    with Image.open(previous/'reference.jpg') as im:expected=im.convert('RGB').tobytes()
    cases={p.name:p.read_bytes() for p in (previous/'input').glob('*.jpg')}
    assert set(cases)=={'valid.jpg','missing_eoi.jpg','missing_dht.jpg','missing_both.jpg'}
    repaired_dht='ef8e192979d93bcfca3b8e967a02fe2a2ff2618806598f12c73198b19d86e538'
    fixed_hash={'missing_eoi.jpg':hashlib.sha256(original).hexdigest(),
                'missing_dht.jpg':repaired_dht,'missing_both.jpg':repaired_dht}
    def manifest(folder):
        return {p.relative_to(folder).as_posix():{'bytes':p.stat().st_size,
                'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
                for p in sorted(folder.rglob('*')) if p.is_file()}
    state={'status':'RUNNING','runs':{}}
    report['automatic_repair']=state
    header=(source_root/'source/resource.h').read_text(encoding='utf-8-sig',errors='replace')
    ids={k:int(v) for k,v in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$',header,re.M)}
    def control(w,name,kind):
        cid=ids[name] if isinstance(name,str) else name
        matches=[e for e in collect(enumchild,w) if visible(e) and controlid(e)==cid
                 and txt(klass,e).lower()==kind.lower()]
        assert len(matches)==1,(name,kind,len(matches))
        return matches[0]
    def modal(caption):
        return next((w for w in owned(proc.pid) if visible(w) and
                     txt(klass,w)=='#32770' and txt(title,w)==caption),None)
    def open_batch():
        assert enabled(h)
        assert post(h,0x111,lookup(menurows(menu(h)),'Batch Process...'),0)
        w=wait(lambda:modal('Batch Processing'),'auto repair setup')
        message(w,0);assert not enabled(h)
        return w
    def record(label,**extra):
        report['actions'].append({'command':label,'status':'PASS',**extra})
        print('Automatic repair '+json.dumps({'command':label,**extra}),flush=True)
    def set_edit(w,name,value):
        e=control(w,name,'Edit');assert enabled(e)
        buf=C.create_unicode_buffer(str(value))
        assert message(e,0x000C,0,C.addressof(buf))
        assert child_text(e)==str(value),(name,child_text(e))
    def run(on):
        mode='on' if on else 'off'
        prefix='batch-auto-'+mode
        root=work/prefix
        inp=root/'input';logs=root/'logs';exports=root/'recovered'
        for p in (inp,logs,exports):p.mkdir(parents=True)
        for name,raw in cases.items():(inp/name).write_bytes(raw)
        before=manifest(inp)
        evidence={'inputs':before,'status':'RUNNING'}
        state['runs'][mode]=evidence
        try:
            w=open_batch()
            for name,path in [('IDC_EDIT_DIR_SRC',inp),('IDC_EDIT_DIR_DST',logs),('IDC_EDIT_DIR_EXTRACT',exports)]:
                set_edit(w,name,path)
            assert child_text(control(w,'IDC_EDIT_WORKERS','Edit'))=='1'
            assert child_text(control(w,'IDC_EDIT_FORMATS','Edit'))=='*'
            assert child_text(control(w,'IDC_EDIT_MIN_EXPORT_VALUE','Edit'))=='2048'
            assert message(control(w,'IDC_CHECK_REPAIR_EXISTING','Button'),0x00F0)==0
            assert message(control(w,'IDC_CHECK_SUBDIRS','Button'),0x00F0)==1
            check=control(w,'IDC_CHECK_JPEG_AUTO_REPAIR','Button')
            assert enabled(check) and message(check,0x00F0)==0
            if on:
                assert post(check,0x00F5,0,0)
                wait(lambda:message(check,0x00F0)==1,'automatic repair checked')
            report['states'][prefix+'-configured']=snapshot(w,out,prefix+'-configured')
            previous_title=txt(title,h)
            assert post(control(w,1,'Button'),0x00F5,0,0)
            wait(lambda:not modal('Batch Processing'),'automatic repair setup closed',30)
            def finished():
                assert proc.poll() is None
                w=modal('JPEGsnoop')
                if not w:return None
                texts=[child_text(e) for e in collect(enumchild,w) if visible(e) and txt(klass,e)=='Static']
                assert 'Batch processing failed. Check the log.' not in texts
                return w if 'Batch Processing Complete!' in texts else None
            done=wait(finished,'automatic repair completion',120)
            text=full_analysis_text(h)
            write_analysis_evidence(out/(prefix+'-analysis.txt'),text)
            assert 'Batch workers: requested 1, started 1, input files 4' in text
            assert 'Batch processing complete' in text
            assert 'Batch processing failed:' not in text and 'Batch processing stopped:' not in text
            match=re.search(r'files 4, modern JPEG (\d+), legacy JPEG (\d+), repaired (\d+)',text)
            assert match,('missing batch summary',text[-3000:])
            evidence['counts']=dict(zip(('modern','legacy','repaired'),map(int,match.groups())))
            report['states'][prefix+'-complete']=snapshot(done,out,prefix+'-complete')
            button=control(done,2,'Button');assert child_text(button)=='OK' and enabled(button)
            assert post(button,0x00F5,0,0)
            wait(lambda:not iswindow(done) and enabled(h),'automatic repair completion dismissed')
            message(h,0);assert txt(title,h)==previous_title
            evidence['outputs']=manifest(exports);evidence['logs']=manifest(logs)
            assert set(evidence['logs'])=={name+'_report.txt' for name in cases}
            assert all(v['bytes']>0 for v in evidence['logs'].values())
            for i,rel in enumerate(sorted(evidence['logs'])):
                (out/(prefix+'-report-'+str(i)+'.txt')).write_bytes((logs/rel).read_bytes())
            for i,rel in enumerate(sorted(evidence['outputs'])):
                assert rel.endswith('.jpg') and rel.startswith(('JPG/','JPG_RECOVERED/')),rel
                (out/(prefix+'-output-'+str(i)+'.jpg')).write_bytes((exports/rel).read_bytes())
            assert manifest(inp)==before
            evidence['status']='PASS'
            record('Automatic repair '+mode+' actual batch completes',counts=evidence['counts'])
            return evidence
        except Exception as exc:
            evidence['status']='FAIL';evidence['error']=repr(exc)
            raise
        finally:
            evidence['inputs_after']=manifest(inp)
            evidence['outputs']=manifest(exports);evidence['logs']=manifest(logs)
            print('Automatic repair run evidence '+json.dumps({'mode':mode,**evidence}),flush=True)
            assert evidence['inputs_after']==before
    try:
        off=run(False);on=run(True)
        def extraction(run):
            return {k:v for k,v in run['outputs'].items() if k.startswith('JPG/')}
        assert off['inputs']==on['inputs']
        assert off['logs']==on['logs'],'repair changed modern input reports'
        assert extraction(off)==extraction(on),'repair changed original extraction bytes or names'
        assert off['counts']=={'modern':4,'legacy':2,'repaired':0}
        assert on['counts']=={'modern':4,'legacy':2,'repaired':4}
        assert off['counts']['repaired']==0
        assert all(k.startswith('JPG/') for k in off['outputs'])
        for run in (off,on):
            assert len(extraction(run))==run['counts']['modern']+run['counts']['legacy']
            assert run['counts']['modern']>=4 and run['counts']['legacy']>=1
        record('Automatic repair leaves original extraction and reports byte exact')
        # Identify the real outputs by source name. Do not presume legacy
        # extraction of truncated inputs: prove every available repairable
        # export has its own repaired copy and compare to the frozen repair.
        parents={}
        for rel,row in extraction(on).items():
            name=rel.split('/')[-1]
            matches=[src for src in cases if '_'+src+'.' in name]
            assert len(matches)==1,(name,matches)
            src=matches[0]
            if row['sha256']==fixed_hash.get(src) or row['sha256']==hashlib.sha256(original).hexdigest():
                # A decoder may already produce a valid EOI-complete stream.
                # DHT-free candidates must still be repaired if applicable.
                if row['sha256']==hashlib.sha256(original).hexdigest():continue
            if src!='valid.jpg':
                # The repair engine consumes the actual export, not the raw
                # input. Require repair only for exact known damaged payloads.
                if row['sha256']==hashlib.sha256(cases[src]).hexdigest():parents[name]=src
        assert set(parents.values())==set(fixed_hash),('missing repairable damage cases',parents)
        recovered={k:v for k,v in on['outputs'].items() if k.startswith('JPG_RECOVERED/')}
        assert len(recovered)==on['counts']['repaired']==len(parents),(recovered,parents,on['counts'])
        seen=set()
        for rel,row in recovered.items():
            assert '.unverified' not in rel
            matches=[name for name in parents if rel.startswith('JPG_RECOVERED/'+name+'.recovered.export.')]
            assert len(matches)==1,(rel,matches)
            parent=matches[0];assert parent not in seen;seen.add(parent)
            src=parents[parent]
            assert row['sha256']==fixed_hash[src],('automatic vs standalone repair bytes',src,rel,row)
            with Image.open(work/'batch-auto-on'/'recovered'/rel) as im:
                assert im.size==(93,71) and im.convert('RGB').tobytes()==expected
        assert seen==set(parents)
        state['repairable_exports']=parents
        record('Automatic repair verified output bytes and RGB pixels',repaired=len(recovered))
        assert all(run['inputs']==run['inputs_after'] for run in (off,on))
        assert manifest(previous/'input')==report['standalone_repair']['inputs']
        record('Automatic repair source immutability and no extra report files')
        w=open_batch()
        for name,path in [('IDC_EDIT_DIR_SRC',work/'batch-auto-on'/'input'),
                          ('IDC_EDIT_DIR_DST',work/'batch-auto-on'/'logs'),
                          ('IDC_EDIT_DIR_EXTRACT',work/'batch-auto-on'/'recovered')]:
            assert child_text(control(w,name,'Edit'))==str(path)
        assert message(control(w,'IDC_CHECK_JPEG_AUTO_REPAIR','Button'),0x00F0)==1
        assert message(control(w,'IDC_CHECK_REPAIR_EXISTING','Button'),0x00F0)==0
        assert post(control(w,2,'Button'),0x00F5,0,0)
        wait(lambda:not modal('Batch Processing') and enabled(h),'auto repair reopen cancel')
        record('Automatic repair setting and paths reopen')
        state['status']='PASS'
    except Exception as exc:
        state['status']='FAIL';state['error']=repr(exc);raise
    finally:
        (out/'batch-auto-inventory.json').write_text(json.dumps(state,indent=2),encoding='utf-8')
        print('Automatic repair final evidence '+json.dumps(state),flush=True)

def dialog_repeatability_actions(h,proc,source,out,report):
    """A/A on the same published EXE and desktop; no DPI or theme changes."""
    from PIL import ImageChops
    header=(source/'source/resource.h').read_text(encoding='utf-8-sig',errors='replace')
    ids={k:int(v) for k,v in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$',header,re.M)}
    awareness_context=api(U,'GetWindowDpiAwarenessContext',H,W.HWND)
    awareness=api(U,'GetAwarenessFromDpiAwarenessContext',C.c_int,H)
    system_dpi=api(U,'GetDpiForSystem',W.UINT)
    getlong=api(U,'GetWindowLongW',W.LONG,W.HWND,C.c_int)
    class GUIINFO(C.Structure):
        _fields_=[('cbSize',W.DWORD),('flags',W.DWORD),
                  ('active',W.HWND),('focus',W.HWND),('capture',W.HWND),
                  ('menu_owner',W.HWND),('move_size',W.HWND),('caret',W.HWND),
                  ('caret_rect',W.RECT)]
    guiinfo=api(U,'GetGUIThreadInfo',W.BOOL,W.DWORD,C.POINTER(GUIINFO))
    cursor_pos=api(U,'GetCursorPos',W.BOOL,C.POINTER(W.POINT))
    foreground_window=api(U,'GetForegroundWindow',W.HWND)
    def control(w,name):
        cid=ids[name] if isinstance(name,str) else name
        matches=[e for e in collect(enumchild,w) if controlid(e)==cid]
        assert len(matches)==1,(name,len(matches))
        return matches[0]
    def dialog(caption):
        return next((w for w in owned(proc.pid) if visible(w) and
                     txt(klass,w)=='#32770' and txt(title,w)==caption),None)
    def open_dialog(caption):
        w=wait(lambda:dialog(caption),caption)
        message(w,0);return w
    def click(w,name):
        e=control(w,name);assert enabled(e)
        assert post(e,0x00F5,0,0)
    def cancel(w,caption,parent):
        click(w,2)
        wait(lambda:not dialog(caption) and enabled(parent),caption+' cancel')
        message(parent,0)
    def capture_one(w,name):
        message(w,0)
        snap=snapshot(w,out,name)
        x,y,_,_=snap['rect']
        # Compare positions relative to the dialog, retaining absolute
        # rectangles in the raw snapshot. No screenshot pixel normalization.
        rows=[]
        for e in collect(enumchild,w):
            r=coords(rect,e)
            kind=txt(klass,e)
            row={'id':controlid(e),'class':kind,'text':child_text(e),
                 'rect':[r[0]-x,r[1]-y,r[2]-x,r[3]-y],
                 'visible':bool(visible(e)),'enabled':bool(enabled(e)),
                 'style':getlong(e,-16)&0xffffffff,'exstyle':getlong(e,-20)&0xffffffff}
            if kind=='Button':row['check']=message(e,0x00F0)
            if kind=='ComboBox':row['selection']=message(e,0x0147)
            if kind=='ListBox':row['count']=message(e,0x018B)
            rows.append(row)
        info=GUIINFO();info.cbSize=C.sizeof(info)
        owner=W.DWORD();tid=pidof(w,C.byref(owner))
        assert owner.value==proc.pid and guiinfo(tid,C.byref(info))
        focus=info.focus
        evidence={'dpi':dpi(w),'awareness':awareness(awareness_context(w)),
                  'client':snap['client'],'dimensions':snap['capture']['dimensions'],
                  'controls':rows,'focus':{'id':controlid(focus),'class':txt(klass,focus)}
                     if focus and (focus==w or getancestor(focus,2)==w) else None}
        assert evidence['dpi']>0
        snap['repeatability_metadata']=evidence
        point=W.POINT()
        assert cursor_pos(C.byref(point))
        fg=foreground_window()
        fg_owner=W.DWORD()
        if fg:pidof(fg,C.byref(fg_owner))
        buttons=[{'id':controlid(e),'text':child_text(e),'state':message(e,0x00F2),
                  'enabled':bool(enabled(e))} for e in collect(enumchild,w) if txt(klass,e)=='Button']
        snap['temporal_diagnostics']={'cursor_relative':[point.x-x,point.y-y],
            'foreground_is_dialog':fg==w,'foreground_is_product':fg_owner.value==proc.pid,
            'default_id_raw':message(w,0x0400),'gui_flags':info.flags,'buttons':buttons}
        report['states'][name]=snap
        return evidence
    state={'status':'RUNNING','main_dpi':dpi(h),'system_dpi':system_dpi(),
           'main_awareness':awareness(awareness_context(h)),'comparisons':{},
           'temporal_comparisons':{},'temporal_samples':{}}
    report['dialog_repeatability']=state
    names=('about','batch','formats','video-range','batch-repair')
    samples={}
    for cycle in (1,2,3):
        def sample(w,name):
            assert visible(w)
            label=f'aa-{cycle}-{name}'
            # Same delays for each fresh open. Two samples without closing
            # help distinguish temporal repaint from reopen differences.
            started=time.monotonic()
            def timed(tag,target):
                capture_start=time.monotonic()
                result=capture_one(w,label+'-'+tag)
                details=report['states'][label+'-'+tag]['temporal_diagnostics']
                details.update(target_seconds=target,elapsed_seconds=round(capture_start-started,6),
                               capture_finished_seconds=round(time.monotonic()-started,6))
                if name in ('about','formats','batch-repair'):
                    state['temporal_samples'][label+'-'+tag]={
                        **details,'pixel_sha256':report['states'][label+'-'+tag]['capture']['pixel_sha256']}
                samples[(cycle,name,tag)]=(label+'-'+tag,result)
            time.sleep(.25)
            timed('a',.25)
            time.sleep(.25)
            timed('b',None)
            # Predetermined samples, not retries until matching.
            if name in ('about','formats','batch-repair'):
                for tag,target in [('t075',.75),('t125',1.25),('t200',2.0),('t300',3.0)]:
                    time.sleep(max(0,target-(time.monotonic()-started)))
                    timed(tag,target)
        assert post(h,0x111,lookup(menurows(menu(h)),'&About JPEGsnoop...'),0)
        about=open_dialog('About JPEGsnoop');assert not enabled(h)
        sample(about,'about')
        assert post(about,0x111,1,0)
        wait(lambda:not dialog('About JPEGsnoop') and enabled(h),'repeat About closed')
        assert post(h,0x111,lookup(menurows(menu(h)),'Batch Process...'),0)
        w=open_dialog('Batch Processing');assert not enabled(h)
        assert message(control(w,'IDC_CHECK_REPAIR_EXISTING'),0x00F0)==0
        assert message(control(w,'IDC_CHECK_JPEG_AUTO_REPAIR'),0x00F0)==0
        sample(w,'batch')
        click(w,'IDC_BTN_FORMATS')
        f=open_dialog('Recovery Formats');assert not enabled(w)
        sample(f,'formats');cancel(f,'Recovery Formats',w)
        click(w,'IDC_BTN_VIDEO_RANGE')
        v=open_dialog('Video Export Range');assert not enabled(w)
        sample(v,'video-range');cancel(v,'Video Export Range',w)
        click(w,'IDC_CHECK_REPAIR_EXISTING')
        wait(lambda:message(control(w,'IDC_CHECK_REPAIR_EXISTING'),0x00F0)==1,'repeat repair checked')
        assert not enabled(control(w,'IDC_CHECK_JPEG_AUTO_REPAIR'))
        sample(w,'batch-repair')
        cancel(w,'Batch Processing',h)
    def compare(key,left,right,bucket='comparisons'):
        an,am=samples[left];bn,bm=samples[right]
        with Image.open(out/(an+'.png')) as im:a=im.convert('RGB')
        with Image.open(out/(bn+'.png')) as im:b=im.convert('RGB')
        row={'first':an,'second':bn,'dpi':[am['dpi'],bm['dpi']],
             'metadata_exact':am==bm,'dimensions':[list(a.size),list(b.size)],
             'pixel_sha256':[hashlib.sha256(a.tobytes()).hexdigest(),hashlib.sha256(b.tobytes()).hexdigest()]}
        row['pixels_exact']=False
        if a.size==b.size:
            diff=ImageChops.difference(a,b)
            r,g,blue=diff.split()
            mask=ImageChops.lighter(ImageChops.lighter(r,g),blue).point(lambda x:255 if x else 0)
            changed=mask.histogram()[255];bbox=mask.getbbox()
            row.update(pixels_exact=changed==0,changed_pixels=changed,
                       changed_fraction=changed/(a.width*a.height),difference_bbox=bbox)
            if changed:
                overlaps=[]
                for control_row in am['controls']:
                    l,t,rgt,bot=control_row['rect']
                    clipped=(max(0,l),max(0,t),min(a.width,rgt),min(a.height,bot))
                    if clipped[2]<=clipped[0] or clipped[3]<=clipped[1]:continue
                    n=mask.crop(clipped).histogram()[255]
                    if n:
                        overlaps.append({'id':control_row['id'],'class':control_row['class'],
                            'text':control_row['text'],'rect':control_row['rect'],'changed_pixels':n})
                row['changed_control_intersections']=overlaps
                row['first_diagnostics']=report['states'][an]['temporal_diagnostics']
                row['second_diagnostics']=report['states'][bn]['temporal_diagnostics']
                diff.save(out/('aa-diff-'+key+'.png'))
                mask.save(out/('aa-mask-'+key+'.png'))
                a.crop(bbox).save(out/('aa-first-region-'+key+'.png'))
                b.crop(bbox).save(out/('aa-second-region-'+key+'.png'))
        row['status']='EXACT' if row['pixels_exact'] and row['metadata_exact'] else 'DIFFERENT'
        state[bucket][key]=row
        print(('Dialog A/A ' if bucket=='comparisons' else 'Dialog temporal A/A ')+json.dumps({'comparison':key,**row}),flush=True)
    for name in names:
        for cycle in (1,2,3):
            compare(f'{name}-within-{cycle}',(cycle,name,'a'),(cycle,name,'b'))
        for cycle in (2,3):
            compare(f'{name}-reopen-{cycle}',(1,name,'a'),(cycle,name,'a'))
    for name in ('about','formats','batch-repair'):
        for cycle in (1,2,3):
            for tag in ('t075','t125','t200','t300'):
                compare(f'{name}-temporal-{cycle}-{tag}',(1,name,'a'),(cycle,name,tag),'temporal_comparisons')
    assert len(state['comparisons'])==25 and len(state['temporal_comparisons'])==36
    assert len(state['temporal_samples'])==54
    state['temporal_status']='PASS' if all(r['status']=='EXACT' for r in state['temporal_comparisons'].values()) else 'FAIL'
    print('Dialog temporal summary '+json.dumps({'status':state['temporal_status'],
          'exact':sum(r['status']=='EXACT' for r in state['temporal_comparisons'].values()),
          'total':len(state['temporal_comparisons'])}),flush=True)
    state['actual_dialog_dpis']=sorted({meta['dpi'] for _,meta in samples.values()})
    state['missing_requested_dpis']=sorted(set((96,120,144,192))-set(state['actual_dialog_dpis']))
    state['status']='PASS' if all(r['status']=='EXACT' for r in state['comparisons'].values()) else 'FAIL'
    (out/'dialog-aa.json').write_text(json.dumps(state,indent=2),encoding='utf-8')
    print('Dialog A/A summary '+json.dumps({'status':state['status'],'main_dpi':state['main_dpi'],
          'system_dpi':state['system_dpi'],'actual_dialog_dpis':state['actual_dialog_dpis'],
          'missing_requested_dpis':state['missing_requested_dpis'],
          'exact':sum(r['status']=='EXACT' for r in state['comparisons'].values()),
          'total':len(state['comparisons'])}),flush=True)

# Exact first-state RGB hashes from both independent hosted lanes of
# P1.2.3a, run 48731409578, at measured DPI 96. OS families differ;
# never compare across architecture/OS family as if they were identical.
DIALOG_AA_REFERENCE={
    'x64':{
        'about':'9b050a72707e26041b4f00fa5038ccf64370002f6b04300adf26f8d9a7894dff',
        'batch':'b30c437dc3fcbfc287dc09c50a929a6c869ae01d5ac5e714a253d39f40526949',
        'formats':'90419f0cdb7368aa8aee2fc2333ddd1f2e93ba876b7c370c08463971326a576f',
        'video-range':'5d4a307f38bbac16012e042651f9fbed811b97aaabdaf6a8042b2931064f4984',
        'batch-repair':'9aa6c51ac9962f986bfc07bf8fe807541918a38c26c3355e58ad70ef2ae0c899'},
    'ARM64':{
        'about':'7f4b59c7ba81f2d6eb3ddc40c9d6fba8024f159285dccbd2fdee8ad50bbfe155',
        'batch':'28b9437dac3b7fad5f2530f7cd53a7d348939acfef532698412b811240367d66',
        'formats':'9c592e28d35cb89840f7e7619e649460b77a3bb20121b60c4452d6fe8c38367e',
        'video-range':'09581291c202aac3cafe8370a6fb2638121138cd9b1b52de15d67274c4a14198',
        'batch-repair':'146524ed89e40dfbecda66fb9f23b285b051f72b6120a62f6a4a96dfeb3ff12d'}}
DIALOG_AA_DIMENSIONS={'about':[556,442],'batch':[466,579],'formats':[721,497],
                      'video-range':[466,228],'batch-repair':[466,579]}

def compare_dialog_reference(report,out):
    import sys
    state=report['dialog_repeatability']
    v=sys.getwindowsversion()
    rows={}
    for name,want in DIALOG_AA_REFERENCE[report['arch']].items():
        actual=state['comparisons'][name+'-within-1']
        match=(actual['dpi']==[96,96] and actual['dimensions'][0]==DIALOG_AA_DIMENSIONS[name]
               and actual['pixel_sha256'][0]==want)
        rows[name]={'expected_sha256':want,'actual_sha256':actual['pixel_sha256'][0],
                    'dpi':actual['dpi'][0],'dimensions':actual['dimensions'][0],
                    'status':'EXACT' if match else 'DIFFERENT'}
    result={'reference_run':48731409578,'arch':report['arch'],
            'host':{'windows_build':v.build,'image_os':os.environ.get('ImageOS'),
                    'image_version':os.environ.get('ImageVersion')},
            'rows':rows,'status':'PASS' if all(r['status']=='EXACT' for r in rows.values()) else 'FAIL'}
    report['cross_run_dialog_reference']=result
    (out/'dialog-cross-run.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Dialog cross-run reference '+json.dumps(result),flush=True)

def additional_dialog_actions(h,proc,work,out,report,source_root):
    # Actual reachable dialogs on the already analyzed, test-owned JPEG.
    # No overlay commit, external submission, export, or executable search.
    header=(source_root/'source/resource.h').read_text(encoding='utf-8-sig',errors='replace')
    ids={k:int(v) for k,v in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$',header,re.M)}
    source=work/'p122-fixture.jpg'
    raw=source.read_bytes()
    initial=full_analysis_text(h)
    db=work/'db'/'JPEGsnoop_db.dat'
    db_before=db.read_bytes()
    def manifest():
        return {p.relative_to(work).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(work.rglob('*')) if p.is_file()}
    before=manifest()
    def control(w,name,kind):
        cid=ids[name] if isinstance(name,str) else name
        matches=[e for e in collect(enumchild,w) if visible(e) and controlid(e)==cid
                 and txt(klass,e).lower()==kind.lower()]
        assert len(matches)==1,(name,kind,len(matches))
        return matches[0]
    def text(w,name,kind):
        return child_text(control(w,name,kind))
    def click(w,name):
        e=control(w,name,'Button');assert enabled(e)
        assert post(e,0x00F5,0,0),name
    def check(w,name):
        return message(control(w,name,'Button'),0x00F0)
    def dialog(caption):
        return next((w for w in owned(proc.pid) if visible(w) and
                     txt(klass,w)=='#32770' and txt(title,w)==caption),None)
    def opened(caption):
        w=wait(lambda:dialog(caption),caption,30)
        message(w,0);assert not enabled(h),caption
        return w
    def open_command(label,caption):
        assert enabled(h)
        cid=lookup(menurows(menu(h)),label)
        assert post(h,0x111,cid,0)
        return opened(caption)
    def cancel(w,caption,frame_enabled=True):
        click(w,2)
        wait(lambda:not dialog(caption) and (enabled(h) if frame_enabled else True),caption+' cancel',30)
        if frame_enabled:message(h,0)
    def shot(w,name,common=False):
        report['states'][name]=(common_dialog_snapshot(w,out,name,report) if common else snapshot(w,out,name))
    def record(label,**extra):
        report['actions'].append({'command':label,'status':'PASS',**extra})
        print('Additional dialog '+json.dumps({'command':label,**extra}),flush=True)
    caption='Lookup File Offset of MCU'
    w=open_command('Lookup MCU Offset...',caption)
    assert text(w,'IDC_X','Edit')==text(w,'IDC_Y','Edit')=='0'
    assert text(w,'IDC_RNGX','Static')=='(0..63)'
    assert text(w,'IDC_RNGY','Static')=='(0..47)'
    assert text(w,'IDC_OFFSET','Static')=='Not Calculated'
    shot(w,'lookup-mcu-default')
    click(w,'IDC_BTN_CALC')
    value=wait(lambda:(s if re.fullmatch(r'0x[0-9A-F]{8} : [0-7]',s:=text(w,'IDC_OFFSET','Static')) else None),
               'MCU calculated offset')
    assert 0<int(value[2:10],16)<len(raw),value
    assert value=='0x0000026F : 0',('frozen MCU offset changed',value)
    shot(w,'lookup-mcu-calculated')
    cancel(w,caption)
    w=open_command('Lookup MCU Offset...',caption)
    assert text(w,'IDC_OFFSET','Static')=='Not Calculated'
    click(w,'IDC_BTN_CALC')
    wait(lambda:text(w,'IDC_OFFSET','Static')==value,'repeated MCU lookup')
    cancel(w,caption)
    record('MCU lookup bounds, calculation, repeat and cancel',offset=value)
    caption='File Overlay Test'
    w=open_command('File Overlay...',caption)
    assert check(w,'IDC_OVREN')==0
    assert text(w,'IDC_OVRPOS','Edit')=='0x00000000'
    assert text(w,'IDC_OVRLEN','Edit')=='0'
    expected_hex='0x '+' '.join(f'{n:02X}' for n in raw[:8])+' ...'
    expected_bin='0b '+' '.join(f'{n:08b}' for n in raw[:8])+' ...'
    assert text(w,'IDC_OVRCUR','Static')==expected_hex
    assert text(w,'IDC_OVRCURBIN','Static')==expected_bin
    shot(w,'file-overlay-default')
    click(w,'IDC_OVR_LOAD')
    message(w,0)
    assert text(w,'IDC_OVRCUR','Static')==expected_hex
    assert text(w,'IDC_OVRCURBIN','Static')==expected_bin
    cancel(w,caption)
    record('File Overlay Load Original and cancel',hex=expected_hex,binary=expected_bin)
    caption='Detailed Scan Decode Options'
    w=open_command('Detailed Decode...',caption)
    assert check(w,'IDC_CHECK1')==0
    defaults=[text(w,k,'Edit') for k in ('IDC_EDIT1','IDC_EDIT2','IDC_EDIT3')]
    assert defaults==['0','0','1'],defaults
    shot(w,'detailed-decode-default')
    click(w,'IDC_BTN_LOAD')
    wait(lambda:check(w,'IDC_CHECK1')==1,'detailed decode load coordinates')
    assert [text(w,k,'Edit') for k in ('IDC_EDIT1','IDC_EDIT2','IDC_EDIT3')]==['0','0','0']
    shot(w,'detailed-decode-load')
    cancel(w,caption)
    w=open_command('Detailed Decode...',caption)
    assert check(w,'IDC_CHECK1')==0
    assert [text(w,k,'Edit') for k in ('IDC_EDIT1','IDC_EDIT2','IDC_EDIT3')]==defaults
    cancel(w,caption)
    record('Detailed Decode Load Coords and cancel restores defaults')
    caption='Submit Compression Signature to Database'
    w=open_command('Add Camera/SW to DB...\tAlt+S',caption)
    signature=text(w,'IDC_SIG','Edit')
    assert signature=='013BA18D5561625796E986FDBC09F846',('frozen signature changed',signature)
    shot(w,'signature-submit-cancel-only')
    cancel(w,caption)
    assert db.read_bytes()==db_before
    record('Signature dialog opens and cancels without submission',signature=signature)
    verify_analysis_equal(full_analysis_text(h),initial,out,'additional-dialogs-before-export')
    caption='Export JPEG Settings'
    w=open_command('Export JPEG...',caption)
    for name in ('IDC_OVERLAY','IDC_DHTAVI','IDC_FORCE_EOI','IDC_IGNORE_EOI','IDC_FORCE_SOI','IDC_EXT_ALL'):
        assert check(w,name)==0,name
    shot(w,'export-jpeg-settings')
    # Frozen DoGuiExtractEmbeddedJPEG opens a filename dialog even after
    # Settings Cancel. Never accept that second modal: bAllOk is not used
    # as an export guard. Record this existing behavior rather than fix it.
    cancel(w,caption,False)
    caption='Save Exported JPEG file as'
    w=opened(caption)
    shot(w,'export-jpeg-cancel-followup',True)
    cancel(w,caption)
    assert manifest()==before
    record('Export JPEG settings cancel and required filename cancel')
    # TIFF format dialog is deliberately deferred: source does not check
    # its DoModal result before writing. Cancel the safe earlier filename.
    caption='Output TIFF Filename'
    w=open_command('Export TIFF...',caption)
    shot(w,'export-tiff-filename-cancel',True)
    cancel(w,caption)
    assert manifest()==before
    record('Export TIFF filename cancel without output')
    caption='Open Executable file for Search'
    w=open_command('Search Executable for DQT...',caption)
    shot(w,'dqt-search-filename-cancel',True)
    cancel(w,caption)
    assert manifest()==before
    record('DQT executable selection cancel without search')
    # Restore the exact original report after the observed JPEG-cancel log.
    message(h,0x111,lookup(menurows(menu(h)),'Reprocess File\tCtrl+R'))
    message(h,0)
    current=full_analysis_text(h)
    verify_analysis_equal(current,initial,out,'additional-dialogs-restored-analysis',normalize=True)
    assert manifest()==before and db.read_bytes()==db_before and source.read_bytes()==raw
    record('Additional dialogs preserve input, DB and restored analysis')

def diagnose_ycbcr_tiff(target,payload,out):
    """Compare Pillow raw TIFF and libtiff backends on real and control TIFFs."""
    import io
    from PIL import ImageFile, TiffImagePlugin, features
    assert not ImageFile.LOAD_TRUNCATED_IMAGES
    assert features.check('libtiff'),'alternate libtiff backend unavailable'
    saved=TiffImagePlugin.READ_LIBTIFF
    def decode(data,force):
        TiffImagePlugin.READ_LIBTIFF=force
        row={'force_libtiff':force}
        with Image.open(io.BytesIO(data)) as im:
            row.update(mode=im.mode,size=list(im.size),tiles=repr(im.tile),
                       use_libtiff=bool(im.use_load_libtiff))
            try:
                im.load()
                rgb=im.convert('RGB').tobytes()
                row.update(status='PASS',rgb_sha256=hashlib.sha256(rgb).hexdigest())
                return row,rgb
            except OSError as exc:
                row.update(status='FAIL',error=str(exc))
                return row,None
    try:
        # Independently generated neutral 4:4:4 YCbCr TIFF with known pixel
        # values; not a rewritten copy of the product export.
        TiffImagePlugin.READ_LIBTIFF=False
        control=io.BytesIO()
        Image.frombytes('YCbCr',(8,8),bytes((90,128,128))*64).save(
            control,format='TIFF',compression='raw')
        control_data=control.getvalue()
        (out/'tiff-ycbcr-control.tif').write_bytes(control_data)
        with Image.open(io.BytesIO(control_data)) as im:
            assert im.tag_v2[262]==6 and tuple(im.tag_v2[530])==(1,1)
            assert tuple(im.tag_v2[279])==(192,)
        control_raw,_=decode(control_data,False)
        control_alt,control_rgb=decode(control_data,True)
        data=target.read_bytes()
        actual_raw,raw_rgb=decode(data,False)
        actual_alt,alt_rgb=decode(data,True)
        result={'libtiff_version':features.version('libtiff'),
                'control_raw':control_raw,'control_libtiff':control_alt,
                'actual_raw':actual_raw,'actual_libtiff':actual_alt,
                'payload_sha256':hashlib.sha256(payload).hexdigest(),
                'raw_ycbcr_rgb_sha256':hashlib.sha256(
                    Image.frombytes('YCbCr',(64,48),payload).convert('RGB').tobytes()).hexdigest()}
        (out/'tiff-ycbcr-decode.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        print('YCbCr decoder evidence '+json.dumps(result),flush=True)
        assert control_alt['use_libtiff'] and control_rgb==bytes((90,90,90))*64
        assert actual_alt['use_libtiff'] and actual_alt['status']=='PASS'
        assert actual_alt['size']==[64,48] and len(alt_rgb)==64*48*3
        assert len(set(alt_rgb))>8,'alternate decoder blank'
        Image.frombytes('RGB',(64,48),alt_rgb).save(out/'tiff-ycbcr-libtiff.png')
        if actual_raw['status']=='FAIL':
            assert actual_raw['error']=='image file is truncated (0 bytes not processed)',actual_raw
            assert control_raw['status']=='FAIL' and control_raw['error']==actual_raw['error'],control_raw
            assert 'RGBX' in actual_raw['tiles'] and 'RGBX' in control_raw['tiles']
        else:
            assert raw_rgb==alt_rgb,'default and alternate decoded pixels differ'
        return result
    finally:
        TiffImagePlugin.READ_LIBTIFF=saved

def verify_export_decoder_compatibility(report):
    # Known baseline compatibility failure remains a separate mandatory
    # gate, after all functional regression and normal shutdown evidence.
    result=report['manual_exports']['ycbcr_decoder']
    assert result['actual_raw']['status']=='PASS','frozen YCbCr TIFF default Pillow decoder compatibility remains open'
    report['actions'].append({'command':'YCbCr TIFF default decoder compatibility','status':'PASS'})

def actual_export_actions(h,proc,work,out,report,source_root):
    """Exercise real JPEG/TIFF export, including the frozen cancel quirks."""
    root=work/'manual-exports'
    root.mkdir()
    src=work/'p122-fixture.jpg'
    raw=src.read_bytes()
    db=work/'db'/'JPEGsnoop_db.dat'
    db_raw=db.read_bytes()
    initial=full_analysis_text(h)
    state={'status':'RUNNING','outputs':{},'cancel_behavior':{}}
    report['manual_exports']=state
    header=(source_root/'source/resource.h').read_text(encoding='utf-8-sig',errors='replace')
    ids={k:int(v) for k,v in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$',header,re.M)}
    def manifest():
        return {p.relative_to(work).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(work.rglob('*')) if p.is_file() and root not in p.parents}
    before=manifest()
    def control(w,name,kind):
        cid=ids[name] if isinstance(name,str) else name
        found=[e for e in collect(enumchild,w) if visible(e) and controlid(e)==cid
               and txt(klass,e).lower()==kind.lower()]
        assert len(found)==1,(name,kind,len(found))
        return found[0]
    def dialog(caption):
        return next((w for w in owned(proc.pid) if visible(w) and
                     txt(klass,w)=='#32770' and txt(title,w)==caption),None)
    def opened(caption):
        w=wait(lambda:dialog(caption),caption,30)
        message(w,0);assert not enabled(h)
        return w
    def command(label,caption):
        assert enabled(h)
        assert post(h,0x111,lookup(menurows(menu(h)),label),0)
        return opened(caption)
    def click(w,cid):
        e=control(w,cid,'Button');assert enabled(e)
        assert post(e,0x00F5,0,0)
    def shot(w,name,common=False):
        report['states'][name]=(common_dialog_snapshot(w,out,name,report)
                                if common else snapshot(w,out,name))
    def record(label,**kwargs):
        report['actions'].append({'command':label,'status':'PASS',**kwargs})
        print('Manual export '+json.dumps({'command':label,**kwargs}),flush=True)
    def save(w,caption,target,label):
        assert target.parent==root and not target.exists()
        shot(w,label,True)
        e=wait(lambda:filename_edit(w),caption+' verified filename edit',15)
        # The qualified Vista Save Edit 1001 route also applies to these
        # exact Save captions. Other layouts remain explicitly unqualified.
        enter_save_filename(e,target)
        assert child_text(e)==str(target)
        assert child_text(parentwindow(e))==str(target)
        ok=control(w,1,'Button')
        assert enabled(ok)
        assert post(w,0x111,1,ok)
        wait(lambda:not dialog(caption),caption+' closed',45)
    def completed(target):
        wait(lambda:enabled(h) and target.is_file() and target.stat().st_size>0,
             'manual export completed '+target.name,45)
        message(h,0)
        assert not [w for w in owned(proc.pid) if visible(w) and txt(klass,w)=='#32770']
        data=target.read_bytes()
        (out/('manual-'+target.name)).write_bytes(data)
        state['outputs'][target.name]={'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
        return data
    def restore_analysis(label):
        message(h,0x111,lookup(menurows(menu(h)),'Reprocess File\tCtrl+R'))
        message(h,0)
        verify_analysis_equal(full_analysis_text(h),initial,out,label,normalize=True)
    def jpeg(cancel):
        tag='jpeg-cancel-settings' if cancel else 'jpeg-ok'
        target=root/(tag+'.jpg')
        w=command('Export JPEG...','Export JPEG Settings')
        for name in ('IDC_OVERLAY','IDC_DHTAVI','IDC_FORCE_EOI','IDC_IGNORE_EOI','IDC_FORCE_SOI','IDC_EXT_ALL'):
            assert message(control(w,name,'Button'),0x00F0)==0
        shot(w,tag+'-settings')
        click(w,2 if cancel else 1)
        wait(lambda:not dialog('Export JPEG Settings'),'JPEG settings closed')
        # The frozen code opens Save even after Cancel. Deliberately accept
        # only a new, test-owned path to establish the observed behavior.
        caption='Save Exported JPEG file as'
        w=opened(caption)
        save(w,caption,target,tag+'-filename')
        data=completed(target)
        assert data==raw,('single JPEG output not byte exact',state['outputs'][target.name])
        assert 'Export done: ['+str(target)+']' in full_analysis_text(h)
        with Image.open(target) as im:
            im.load();assert im.size==(64,48)
        restore_analysis(tag+'-restored')
        if cancel:state['cancel_behavior']['jpeg_settings']='CANCEL_THEN_SAVE_WRITES_EXACT_JPEG'
        record('Manual JPEG '+('settings Cancel then Save' if cancel else 'normal export')+
               ' byte-exact output',**state['outputs'][target.name])
    def tiff(tag,radio,bits,photometric,cancel=False):
        target=root/(tag+'.tif')
        caption='Output TIFF Filename'
        w=command('Export TIFF...',caption)
        save(w,caption,target,tag+'-filename')
        caption='Export as TIFF'
        w=opened(caption)
        assert child_text(control(w,'IDC_EDIT_FNAME','Edit'))==str(target)
        for name,want in [('IDC_RAD_RGB8',1),('IDC_RAD_RGB16',0),('IDC_RAD_YCC8',0)]:
            assert message(control(w,name,'Button'),0x00F0)==want
        if radio!='IDC_RAD_RGB8':
            click(w,radio)
            wait(lambda:message(control(w,radio,'Button'),0x00F0)==1,'TIFF selected format')
        shot(w,tag+'-format')
        click(w,2 if cancel else 1)
        wait(lambda:not dialog(caption),'TIFF format closed')
        data=completed(target)
        # Inspect actual uncompressed strip bytes as well as independently
        # decoded dimensions. Do not compare DC-only preview to full JPEG.
        assert data[:8]==b'MM\x00\x2a\x00\x00\x00\x08'
        with Image.open(target) as im:
            assert im.format=='TIFF' and im.size==(64,48)
            tags=im.tag_v2
            assert tuple(tags[258])==(bits,bits,bits)
            assert tags[259]==1 and tags[262]==photometric
            assert tags[277]==3 and tags[284]==1
            offsets=tuple(tags[273]);sizes=tuple(tags[279])
            assert len(offsets)==len(sizes)==1
            offset=offsets[0];length=sizes[0]
            assert length==64*48*3*(bits//8) and offset+length==len(data)
            payload=data[offset:offset+length]
            if photometric==6:
                assert tuple(tags[530])==(1,1) and tags[531]==1
                assert tuple(float(v) for v in tags[529])==(.299,.587,.114)
                assert tuple(float(v) for v in tags[532])==(0.,255.,0.,255.,0.,255.)
                state['outputs'][target.name]['ycbcr_tags']={
                    'subsampling':list(tags[530]),'positioning':tags[531],
                    'coefficients':[float(v) for v in tags[529]],
                    'reference_black_white':[float(v) for v in tags[532]]}
            else:
                im.load()
                assert len(im.convert('RGB').tobytes())==64*48*3
        assert len(set(payload))>8,'constant or blank TIFF image'
        state['outputs'][target.name].update(bits=bits,photometric=photometric,
              strip_offset=offset,strip_bytes=length,strip_sha256=hashlib.sha256(payload).hexdigest())
        frozen={'rgb8':'7f22c9177a7918ebb6fa6a226cd3f9878af3850eab98a681767b6580f47965f3',
                'rgb16':'a9682a1e1409f13443e226a41ed64556db34f4ec29fac08c5dd325bb6a9d6159',
                'ycbcr8':'07af4c1afd0a7e604bb23c37e0d2f8262d2da5250a91aa0cb4995f89c325da2b',
                'tiff-cancel-format':'7f22c9177a7918ebb6fa6a226cd3f9878af3850eab98a681767b6580f47965f3'}
        assert state['outputs'][target.name]['sha256']==frozen[tag],('frozen TIFF bytes changed',tag)
        if photometric==6:
            state['ycbcr_decoder']=diagnose_ycbcr_tiff(target,payload,out)
            record('Manual TIFF '+tag+' structure and libtiff decode',**state['outputs'][target.name])
        else:
            record('Manual TIFF '+tag+' structure and image decode',**state['outputs'][target.name])
        return data,payload
    try:
        jpeg(False)
        jpeg(True)
        rgb8,p8=tiff('rgb8','IDC_RAD_RGB8',8,2)
        rgb16,p16=tiff('rgb16','IDC_RAD_RGB16',16,2)
        assert p16[::2]==p8 and not any(p16[1::2]),'RGB16 does not equal RGB8 shifted by eight bits'
        record('Manual TIFF RGB8/RGB16 exact sample relationship')
        _,pycc=tiff('ycbcr8','IDC_RAD_YCC8',8,6)
        assert pycc!=p8,'YCbCr unexpectedly identical to RGB'
        canceled,pc=tiff('tiff-cancel-format','IDC_RAD_RGB8',8,2,cancel=True)
        assert canceled==rgb8 and pc==p8
        state['cancel_behavior']['tiff_format']='CANCEL_WRITES_DEFAULT_RGB8'
        record('Frozen TIFF format Cancel writes identical default RGB8')
        assert set(p.name for p in root.iterdir())==set(state['outputs'])
        assert len(state['outputs'])==6
        assert manifest()==before and src.read_bytes()==raw and db.read_bytes()==db_raw
        verify_analysis_equal(full_analysis_text(h),initial,out,'manual-exports-analysis-unchanged',normalize=True)
        record('Manual exports exact source and database integrity')
        state['status']='PASS'
    except Exception as exc:
        state['status']='FAIL';state['error']=repr(exc)
        raise
    finally:
        state['actual_files']=[{'name':p.name,'bytes':p.stat().st_size,
                               'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
                               for p in sorted(root.iterdir()) if p.is_file()]
        state['source_unchanged']=manifest()==before
        (out/'manual-export-inventory.json').write_text(json.dumps(state,indent=2),encoding='utf-8')
        print('Manual export final evidence '+json.dumps(state),flush=True)
        assert state['source_unchanged'],'manual export changed files outside designated output'

def dqt_search_patterns(reference):
    """Independent expected patterns, natural-order tables as input."""
    standard=(16,11,10,16,24,40,51,61,12,12,14,19,26,58,60,55,
              14,13,16,24,40,57,69,56,14,17,22,29,51,87,80,62,
              18,22,37,56,68,109,103,77,24,35,55,64,81,104,113,92,
              49,64,78,87,103,121,120,101,72,92,95,98,112,100,103,99)
    zigzag=(0,1,8,16,9,2,3,10,17,24,32,25,18,11,4,5,
            12,19,26,33,40,48,41,34,27,20,13,6,7,14,21,28,
            35,42,49,56,57,50,43,36,29,22,15,23,30,37,44,51,
            58,59,52,45,38,31,39,46,53,60,61,54,47,55,62,63)
    assert len(reference)==64 and all(0<v<256 for v in reference)
    patterns={}
    # These ordering labels reflect the existing UI, not a new convention.
    for order,indices in [('pre-zigzag',zigzag),('post-zigzag',range(64))]:
        for kind,table in [('standard',standard),('reference',reference)]:
            for width,endian in ((1,'big'),(2,'big'),(2,'little'),(4,'big'),(4,'little')):
                key=f'{order}|{kind}|{width}|{endian}'
                patterns[key]=b''.join(table[i].to_bytes(width,endian) for i in indices)
    assert len(patterns)==20 and len(set(patterns.values()))==20
    return patterns

def dqt_expected_offsets(data,patterns):
    result={}
    for key,pattern in patterns.items():
        offsets=[]
        pos=data.find(pattern)
        while pos>=0:
            offsets.append(pos)
            pos=data.find(pattern,pos+1)
        result[key]=offsets
    return result

def parse_dqt_search_log(text,source):
    rows={}
    order=kind=key=None
    complete=False
    for line in text.splitlines():
        line=line.strip()
        if line.startswith('DQT Ordering: '):
            order=line.removeprefix('DQT Ordering: ')
            assert order in ('pre-zigzag','post-zigzag')
            kind=key=None
        elif line.startswith('Matching ['):
            assert order and line.endswith(']'),line
            match=line[len('Matching ['):-1]
            assert match in ('JPEG Standard',str(source)),line
            kind='standard' if match=='JPEG Standard' else 'reference'
            key=None
        elif line.startswith('Searching patterns with '):
            m=re.fullmatch(r'Searching patterns with ([124])-byte DQT entries(, endian byteswap)?',line)
            assert m and order and kind,line
            width,swap=m.groups()
            assert width!='1' or not swap
            key=f'{order}|{kind}|{width}|'+('little' if swap else 'big')
            assert key not in rows,('duplicate search section',key)
            rows[key]=[]
        elif line.startswith('Found @ '):
            m=re.fullmatch(r'Found @ 0x([0-9A-Fa-f]{8})',line)
            assert m and key and not complete,line
            rows[key].append(int(m.group(1),16))
        elif line=='Done Search':
            assert not complete
            complete=True
    assert complete and len(rows)==20,('incomplete search log',rows)
    return rows

def dqt_legacy_bound_prediction(data,patterns,expected):
    """Predict frozen forward BufSearchX boundary losses, not an oracle.
    It increments before reading and tests EOF even while matching;
    caller resumes from found+1, which is incremented again.
    The cutoff byte is still compared in the C++ loop.
    """
    result={}
    for key,pattern in patterns.items():
        earliest=1
        last_start=len(data)-2*len(pattern)+2
        found=[]
        for offset in expected[key]:
            if earliest<=offset<=last_start:
                found.append(offset)
                earliest=offset+2
        result[key]=found
    return result

def verify_dqt_search_accuracy(report):
    state=report['dqt_search']
    failed=[name for name,row in state['runs'].items() if row['actual']!=row['expected']]
    print('DQT strict truth gate '+json.dumps({'status':'FAIL' if failed else 'PASS',
          'failed_cases':failed,'total_cases':len(state['runs'])}),flush=True)
    assert not failed,('DQT exact offsets remain unqualified',failed)

def actual_dqt_search_actions(h,proc,work,out,report):
    """Run the frozen DQT command on inert synthetic byte files only."""
    root=work/'dqt-search'
    root.mkdir()
    source=work/'p122-fixture.jpg'
    db=work/'db'/'JPEGsnoop_db.dat'
    before_source=source.read_bytes()
    before_db=db.read_bytes()
    initial=full_analysis_text(h)
    initial_title=txt(title,h)
    with Image.open(source) as im:
        reference=tuple(im.quantization[0])
    patterns=dqt_search_patterns(reference)
    # No executable headers or machine code. Extension only selects the
    # existing Open file filter; the frozen handler opens read-only.
    positive=bytearray(b'\xa5'*97)
    for repeat in range(2):
        for key,pattern in patterns.items():
            positive.extend(pattern)
            positive.extend(b'\xa5'*(67+repeat))
    positive=bytes(positive)
    negative=b'\xa5'*len(positive)
    expected=dqt_expected_offsets(positive,patterns)
    assert hashlib.sha256(positive).hexdigest()=='0e9c279023e1ef714c0c33ac6a4f6f4321b29b31b5e1ec68469fff7083e75e65'
    assert all(len(v)==2 for v in expected.values()),expected
    assert all(not v for v in dqt_expected_offsets(negative,patterns).values())
    target='post-zigzag|reference|4|little'
    pattern=patterns[target]
    assert len(pattern)==256
    fixtures={'positive':positive,'negative':negative}
    for name,prefix,suffix in (
        ('offset-zero',0,512),('offset-one',1,512),
        ('eof-exact',97,0),('eof-tail253',97,253),
        ('eof-tail254',97,254),('eof-tail255',97,255),
        ('window-cross',131072-128,512)):
        data=b'\xa5'*prefix+pattern+b'\xa5'*suffix
        truth=dqt_expected_offsets(data,patterns)
        assert truth[target]==[prefix] and sum(map(len,truth.values()))==1,(name,truth)
        fixtures[name]=data
    prediction=dqt_legacy_bound_prediction(positive,patterns,expected)
    assert prediction[target]==[4442] and sum(map(len,prediction.values()))==39
    state={'status':'RUNNING','pattern_count':20,'runs':{}}
    report['dqt_search']=state
    def record(label,**kw):
        report['actions'].append({'command':label,'status':'PASS',**kw})
        print('DQT search '+json.dumps({'command':label,**kw}),flush=True)
    def modal():
        return next((w for w in owned(proc.pid) if visible(w) and
                    txt(klass,w)=='#32770' and txt(title,w)=='Open Executable file for Search'),None)
    def run(name,data):
        path=root/(name+'.exe')
        assert not path.exists() and not data.startswith(b'MZ')
        path.write_bytes(data)
        original=hashlib.sha256(data).hexdigest()
        expected=dqt_expected_offsets(data,patterns)
        predicted=dqt_legacy_bound_prediction(data,patterns,expected)
        row={'status':'RUNNING','bytes':len(data),'sha256':original,'expected':expected,
             'legacy_prediction':predicted}
        state['runs'][name]=row
        try:
            assert enabled(h)
            assert post(h,0x111,lookup(menurows(menu(h)),'Search Executable for DQT...'),0)
            w=wait(modal,'DQT search filename dialog',30)
            message(w,0);assert not enabled(h)
            report['states']['dqt-'+name+'-open']=common_dialog_snapshot(w,out,'dqt-'+name+'-open',report)
            e=wait(lambda:filename_edit(w),'DQT verified Open filename field',10)
            buf=C.create_unicode_buffer(str(path))
            assert message(e,0x000C,0,C.addressof(buf))
            assert child_text(e)==str(path)
            ok=getdlgitem(w,1)
            assert ok and visible(ok) and enabled(ok) and txt(klass,ok).lower()=='button'
            assert post(w,0x111,1,ok)
            wait(lambda:not modal(),'DQT filename accepted',45)
            poll={'attempts':0,'disabled':0,'missing_view':0,
                  'no_marker':0,'wrong_path':0,'incomplete':0,'elapsed_seconds':None}
            row['analysis_poll']=poll
            started=time.monotonic()
            def finished():
                poll['attempts']+=1
                assert proc.poll() is None and iswindow(h)
                if not enabled(h):
                    poll['disabled']+=1;return None
                # Barrier on the actual main window, then enumerate. A zero
                # view count alone is a bounded transient, never a success.
                message(h,0)
                if not enabled(h):
                    poll['disabled']+=1;return None
                current=full_analysis_text(h,allow_missing=True)
                if current is None:
                    poll['missing_view']+=1
                    if poll['missing_view']==1:
                        print('DQT analysis view temporarily absent '+json.dumps({'case':name,
                              'elapsed_seconds':round(time.monotonic()-started,6)}),flush=True)
                    return None
                marker='*** Searching Executable for DQT ***'
                if marker not in current:
                    poll['no_marker']+=1;return None
                section=current.rsplit(marker,1)[1]
                if 'Filename: ['+str(path)+']' not in section:
                    poll['wrong_path']+=1;return None
                if 'Done Search' not in section:
                    poll['incomplete']+=1;return None
                return section
            try:
                section=wait(finished,'actual DQT search complete with current path and visible analysis view',60)
            finally:
                poll['elapsed_seconds']=round(time.monotonic()-started,6)
                print('DQT analysis readiness '+json.dumps({'case':name,**poll}),flush=True)
            write_analysis_evidence(out/('dqt-'+name+'-analysis.txt'),section)
            assert 'Filename: ['+str(path)+']' in section
            assert 'Size:     ['+str(len(data))+']' in section
            actual=parse_dqt_search_log(section,source)
            row['actual']=actual
            row['missing']={k:sorted(set(expected[k])-set(actual[k])) for k in expected if expected[k]!=actual[k]}
            row['unexpected']={k:sorted(set(actual[k])-set(expected[k])) for k in expected if expected[k]!=actual[k]}
            row['legacy_prediction_exact']=actual==predicted
            assert actual==expected or actual==predicted,('unexplained DQT result',name,actual,expected,predicted)
            assert txt(title,h)==initial_title
            assert not [w for w in owned(proc.pid) if visible(w) and txt(klass,w)=='#32770']
            assert path.read_bytes()==data
            # Explicit reprocess clears appended search output and restores
            # the previously qualified image analysis, not the searched file.
            message(h,0x111,lookup(menurows(menu(h)),'Reprocess File\tCtrl+R'))
            message(h,0)
            verify_analysis_equal(full_analysis_text(h),initial,out,'dqt-'+name+'-restored',normalize=True)
            row['status']='PASS' if actual==expected else 'FAIL_KNOWN_BOUNDARY'
            print('DQT case evidence '+json.dumps({'case':name,'status':row['status'],
                  'expected_matches':sum(map(len,expected.values())),
                  'actual_matches':sum(map(len,actual.values())),
                  'missing':row['missing'],'unexpected':row['unexpected'],
                  'legacy_prediction_exact':row['legacy_prediction_exact']}),flush=True)
            if actual==expected:
                record('Actual DQT '+name+' exact 20 search sections',
                       matches=sum(map(len,actual.values())),sha256=original)
        except Exception as exc:
            row['status']='FAIL';row['error']=repr(exc);raise
        finally:
            row['sha256_after']=hashlib.sha256(path.read_bytes()).hexdigest()
            assert row['sha256_after']==original
    try:
        for name,data in fixtures.items():run(name,data)
        assert source.read_bytes()==before_source and db.read_bytes()==before_db
        assert set(p.name for p in root.iterdir())=={name+'.exe' for name in fixtures}
        assert txt(title,h)==initial_title
        assert all(row['sha256_after']==row['sha256'] for row in state['runs'].values())
        record('DQT source, database and search fixture integrity')
        assert all(row['actual']==row['expected'] or row['legacy_prediction_exact']
                   for row in state['runs'].values())
        record('DQT boundary diagnostic accounts for every observed result',cases=len(fixtures))
        state['status']='PASS' if all(row['status']=='PASS' for row in state['runs'].values()) else 'FAIL_KNOWN_BOUNDARY'
    except Exception as exc:
        state['status']='FAIL';state['error']=repr(exc);raise
    finally:
        (out/'dqt-search-inventory.json').write_text(json.dumps(state,indent=2),encoding='utf-8')
        print('DQT search final evidence '+json.dumps(state),flush=True)
        assert source.read_bytes()==before_source and db.read_bytes()==before_db

def overlay_modal_ready(find_modal, inventory, report_ready, previous):
    """Read the new report first, then acquire a stable, complete modal."""
    if not report_ready():
        return None
    candidate=find_modal()
    if not candidate:
        return None
    token=inventory(candidate)
    if token is None or token==previous:
        return None
    # The report read can pump the GUI message loop. Never retain an HWND
    # obtained before that read, or accept a half-created/destroyed dialog.
    if find_modal()!=candidate or inventory(candidate)!=token:
        return None
    return candidate


def verify_overlay_analysis_text(current,minor):
    """Require the frozen decoder's actual full EOI header and JFIF version."""
    marker=f'  version    = [1.{minor}]'
    assert current.count(marker)==1,('overlay JFIF version count',minor,current.count(marker))
    assert '  version    = [1.1]' not in current or minor==1,('stale original JFIF version',minor)
    assert 'Image Size = 64 x 48' in current,('overlay image size',minor)
    assert '*** Marker: EOI (End of Image) (xFFD9) ***' in current,('overlay exact EOI header',minor)


def actual_file_overlay_actions(h,proc,work,out,report,source_root):
    """Qualify reversible in-memory overlay of the JFIF minor-version byte."""
    source=work/'p122-fixture.jpg'
    db=work/'db'/'JPEGsnoop_db.dat'
    raw=source.read_bytes()
    db_raw=db.read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='19bcaa9c56b61f56caff21f19bb216e3bb0bf09db2459e8449968353f917461b'
    # APP0 JFIF identifier and version at bytes 6..12. No entropy or
    # structural length edits, and never write to the original JPEG.
    assert raw[:13]==b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01'
    offset=12
    initial=full_analysis_text(h)
    write_analysis_evidence(out/'overlay-initial-analysis.txt',initial)
    verify_overlay_analysis_text(initial,1)
    initial_title=txt(title,h)
    header=(source_root/'source/resource.h').read_text(encoding='utf-8-sig',errors='replace')
    ids={k:int(v) for k,v in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$',header,re.M)}
    state={'status':'RUNNING','offset':offset,'original_byte':raw[offset],
           'source_sha256':hashlib.sha256(raw).hexdigest(),'observations':{}}
    report['actual_overlay']=state
    caption='File Overlay Test'
    def manifest():
        return {p.relative_to(work).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(work.rglob('*')) if p.is_file()}
    before=manifest()
    def control(w,name,kind):
        cid=ids[name] if isinstance(name,str) else name
        rows=[e for e in collect(enumchild,w) if iswindow(e) and visible(e) and
              controlid(e)==cid and txt(klass,e).lower()==kind.lower()]
        assert len(rows)==1,(name,kind,len(rows))
        return rows[0]
    def text(w,name,kind='Edit'):
        return child_text(control(w,name,kind))
    def check(w):
        return message(control(w,'IDC_OVREN','Button'),0x00F0)
    def modal():
        return next((w for w in owned(proc.pid) if visible(w) and
                     txt(klass,w)=='#32770' and txt(title,w)==caption),None)
    def open_dialog():
        assert enabled(h)
        assert post(h,0x111,lookup(menurows(menu(h)),'File Overlay...'),0)
        w=wait(modal,'actual file overlay dialog',30)
        message(w,0);assert not enabled(h)
        return w
    def click(w,name):
        e=control(w,name,'Button');assert enabled(e)
        assert post(e,0x00F5,0,0)
    def set_edit(w,name,value):
        e=control(w,name,'Edit');assert enabled(e)
        buf=C.create_unicode_buffer(str(value))
        assert message(e,0x000C,0,C.addressof(buf))
        assert child_text(e)==str(value)
    def shot(w,name):
        report['states']['overlay-'+name]=snapshot(w,out,'overlay-'+name)
    def record(label,**extra):
        report['actions'].append({'command':label,'status':'PASS',**extra})
        print('Actual overlay '+json.dumps({'command':label,**extra}),flush=True)
    def unchanged():
        assert source.read_bytes()==raw and db.read_bytes()==db_raw and manifest()==before
    def closed():
        wait(lambda:not modal() and enabled(h),'overlay dialog closed',30)
        message(h,0)
        assert txt(title,h)==initial_title
    def clean_original(w):
        expected_hex='0x '+' '.join(f'{v:02X}' for v in raw[offset:offset+8])+' ...'
        expected_bin='0b '+' '.join(f'{v:08b}' for v in raw[offset:offset+8])+' ...'
        click(w,'IDC_OVR_LOAD')
        message(w,0)
        assert text(w,'IDC_OVRCUR','Static')==expected_hex
        assert text(w,'IDC_OVRCURBIN','Static')==expected_bin
        return expected_hex
    def configure(w,minor):
        assert check(w)==0
        assert text(w,'IDC_OVRPOS')=='0x00000000'
        assert text(w,'IDC_OVRLEN')=='0'
        set_edit(w,'IDC_OVRPOS','0x0000000C')
        set_edit(w,'IDC_OVRLEN','1')
        set_edit(w,'IDC_OVRNEW',f'{minor:02X}')
        click(w,'IDC_OVREN')
        wait(lambda:check(w)==1,'overlay checkbox checked')
        clean_original(w)
        assert text(w,'IDC_OVRNEW')==f'{minor:02X}'
    def verify_current(w,minor):
        assert check(w)==1
        assert text(w,'IDC_OVRPOS')=='0x0000000C'
        assert text(w,'IDC_OVRLEN')=='1'
        assert text(w,'IDC_OVRNEW')==f'{minor:02X}'
        return clean_original(w)
    def analysis(minor,label):
        # Wait for the actual updated view, not just completion of BM_CLICK.
        # All non-readiness failures and exact content checks remain strict.
        def ready():
            assert proc.poll() is None and iswindow(h)
            message(h,0)
            current=full_analysis_text(h,allow_missing=True)
            if current is None:return None
            return current if f'  version    = [1.{minor}]' in current else None
        current=wait(ready,'overlay updated JFIF report '+label,30)
        digest=write_analysis_evidence(out/('overlay-'+label+'-analysis.txt'),current)
        observation={'minor':minor,'sha256':digest,'length':len(current),'status':'CAPTURED'}
        state['observations'][label]=observation
        verify_overlay_analysis_text(current,minor)
        unchanged()
        observation['status']='PASS'
        return current
    def disable(w,label):
        assert check(w)==1
        click(w,'IDC_OVREN')
        wait(lambda:check(w)==0,'overlay checkbox cleared')
        click(w,1)
        closed()
        actual=analysis(1,label)
        verify_analysis_equal(actual,initial,out,'overlay-'+label+'-exact',normalize=True)
        # Exact raw text is also required; normalization is retained only
        # for useful diff evidence if this stricter check fails.
        assert actual==initial,'restored raw analysis differs'
        w=open_dialog()
        assert check(w)==0 and text(w,'IDC_OVRPOS')=='0x00000000'
        assert text(w,'IDC_OVRLEN')=='0' and text(w,'IDC_OVRNEW')==''
        click(w,2);closed()
    try:
        w=open_dialog()
        configure(w,2)
        shot(w,'apply-configured')
        # The old dialog is destroyed by OnOK and a new one is created
        # after Reprocess. Identify the complete visible control set, not
        # just the dialog HWND; no field values are waived by readiness.
        required=(('IDC_OVREN','Button'),('IDC_OVRPOS','Edit'),
                  ('IDC_OVRLEN','Edit'),('IDC_OVRNEW','Edit'),
                  ('IDC_OVR_LOAD','Button'),('IDC_OVRCUR','Static'),
                  ('IDC_OVRCURBIN','Static'),('IDC_APPLY','Button'),
                  (1,'Button'),(2,'Button'))
        transition={'attempts':0,'missing_controls':0,'report_not_ready':0,
                    'previous':None,'reopened':None}
        state['apply_transition']=transition
        def inventory(candidate):
            if not iswindow(candidate) or not visible(candidate):
                return None
            children=[e for e in collect(enumchild,candidate)
                      if iswindow(e) and visible(e)]
            token=[candidate]
            for name,kind in required:
                cid=ids[name] if isinstance(name,str) else name
                rows=[e for e in children if controlid(e)==cid and
                      txt(klass,e).lower()==kind.lower()]
                assert len(rows)<=1,('duplicate overlay control',name,kind,len(rows))
                if not rows:
                    transition['missing_controls']+=1
                    return None
                token.append(rows[0])
            return tuple(token)
        previous=inventory(w)
        assert previous is not None
        transition['previous']=previous
        click(w,'IDC_APPLY')
        def report_ready():
            assert proc.poll() is None and iswindow(h)
            message(h,0)
            current=full_analysis_text(h,allow_missing=True)
            ready=bool(current and '  version    = [1.2]' in current)
            if not ready:transition['report_not_ready']+=1
            return ready
        def applied():
            transition['attempts']+=1
            candidate=overlay_modal_ready(modal,inventory,report_ready,previous)
            if candidate:
                transition['reopened']=inventory(candidate)
                if transition['reopened'] is None:
                    return None
            return candidate
        w=wait(applied,'overlay Apply reopens after reprocess',30)
        assert not enabled(h)
        original_hex=verify_current(w,2)
        shot(w,'apply-reopened')
        changed=analysis(2,'applied')
        record('File Overlay Apply changes analysis and reopens modal',original_hex=original_hex)
        set_edit(w,'IDC_OVRNEW','03')
        click(w,2);closed()
        assert analysis(2,'cancel-uncommitted')==changed
        w=open_dialog()
        verify_current(w,2)
        record('File Overlay Cancel discards edit and Load Original stays clean')
        disable(w,'apply-disabled')
        record('File Overlay disable restores exact original report')
        w=open_dialog()
        configure(w,3)
        shot(w,'ok-configured')
        click(w,1);closed()
        changed=analysis(3,'ok-committed')
        w=open_dialog()
        verify_current(w,3)
        click(w,2);closed()
        assert analysis(3,'ok-reopen-cancel')==changed
        record('File Overlay OK commits one-byte overlay and persists in document')
        w=open_dialog()
        verify_current(w,3)
        disable(w,'ok-disabled')
        unchanged()
        record('File Overlay final exact report, original file and database integrity')
        state['status']='PASS'
    except Exception as exc:
        state['status']='FAIL';state['error']=repr(exc);raise
    finally:
        state['source_unchanged']=source.read_bytes()==raw
        state['database_unchanged']=db.read_bytes()==db_raw
        state['manifest_unchanged']=manifest()==before
        (out/'actual-overlay-inventory.json').write_text(json.dumps(state,indent=2),encoding='utf-8')
        print('Actual overlay final evidence '+json.dumps(state),flush=True)
        assert state['source_unchanged'] and state['database_unchanged'] and state['manifest_unchanged']

def parse_local_signature_db(raw):
    """Strict v03 UTF-16LE/NUL strings, LE count, nine fields."""
    pos=0
    def string():
        nonlocal pos
        start=pos
        while pos+2<=len(raw):
            pos+=2
            if raw[pos-2:pos]==b'\0\0':
                return raw[start:pos-2].decode('utf-16le',errors='strict')
        raise AssertionError('unterminated database string')
    assert [string() for _ in range(3)]==['JPEGsnoop','03','*DB*']
    assert pos+4<=len(raw),'missing database count'
    count=int.from_bytes(raw[pos:pos+4],'little');pos+=4
    assert count<=300,('database entry count',count)
    fields=('make','model','editor','quality','signature','rotated','subsampling','software_trim','software_display')
    rows=[dict(zip(fields,[string() for _ in fields])) for _ in range(count)]
    assert string()=='*Z*' and pos==len(raw),'invalid database terminator or trailing bytes'
    return rows


def local_db_add_persistence(raw,initial_db,expected):
    """Classify observed disk truth without treating a missing row as success."""
    rows=parse_local_signature_db(raw)
    if rows==[expected]:
        return 'PASS'
    if rows==[] and raw==initial_db:
        return 'FAIL_MISSING_PERSISTED_ENTRY'
    raise AssertionError(('unexpected local database contents',rows,[expected]))


def verify_local_db_persistence(report):
    state=report['actual_local_signature_db']
    assert state['status']=='PASS',('local signature database qualification',state['status'])


def actual_local_signature_db_actions(h,proc,work,out,report,source_root):
    """Actual local-only submission, search, manage cancel and delete."""
    db=work/'db'/'JPEGsnoop_db.dat'
    initial_db=db.read_bytes()
    assert parse_local_signature_db(initial_db)==[]
    initial=full_analysis_text(h)
    normal=re.search(r'(?m)^  Signature: +([0-9A-F]{32})\r?$',initial)
    rotated=re.search(r'(?m)^  Signature \(Rotated\): +([0-9A-F]{32})\r?$',initial)
    css=re.search(r'(?m)^  Chroma subsampling: +([^\r\n]+)\r?$',initial)
    assert normal and rotated and css,'baseline signature report missing'
    assert normal[1]=='013BA18D5561625796E986FDBC09F846'
    assert 'Searching Compression Signatures: (3347 built-in, 0 user(*) )' in initial
    software='P123F Local Test'
    quality='Q90-local'
    first,second=sorted((normal[1],rotated[1]))
    expected={'make':'','model':'','editor':'2','quality':quality,
              'signature':first,'rotated':second,'subsampling':css[1],
              'software_trim':'','software_display':software}
    state={'status':'RUNNING','expected':expected,'observations':{}}
    report['actual_local_signature_db']=state
    def manifest():
        return {p.relative_to(work).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(work.rglob('*')) if p.is_file() and p!=db}
    original_files=manifest()
    ids={k:int(v) for k,v in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$',
         (source_root/'source/resource.h').read_text(encoding='utf-8-sig',errors='replace'),re.M)}
    submit_caption='Submit Compression Signature to Database'
    manage_caption='Manage User Database'
    def offline():
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,REG+r'\General') as key:
            assert winreg.QueryValueEx(key,'DbSubmitNet')==(0,winreg.REG_DWORD)
            path,kind=winreg.QueryValueEx(key,'UserDbPath')
            assert kind==winreg.REG_SZ and Path(path)==db.parent
    def modal(caption):
        return next((w for w in owned(proc.pid) if visible(w) and
                     txt(klass,w)=='#32770' and txt(title,w)==caption),None)
    def control(w,name,kind):
        cid=ids[name] if isinstance(name,str) else name
        rows=[e for e in collect(enumchild,w) if iswindow(e) and visible(e)
              and controlid(e)==cid and txt(klass,e).lower()==kind.lower()]
        assert len(rows)==1,(name,kind,len(rows))
        return rows[0]
    def click(w,name):
        e=control(w,name,'Button');assert enabled(e)
        assert post(e,0x00F5,0,0),name
    def set_edit(w,name,value):
        e=control(w,name,'Edit');assert enabled(e)
        buf=C.create_unicode_buffer(value)
        assert message(e,0x000C,0,C.addressof(buf))
        assert child_text(e)==value
    def open_command(label,caption):
        offline()
        assert enabled(h)
        assert post(h,0x111,lookup(menurows(menu(h)),label),0)
        w=wait(lambda:modal(caption),caption,30)
        message(w,0);assert not enabled(h)
        return w
    def close(w,caption,button):
        click(w,button)
        wait(lambda:not modal(caption) and enabled(h),caption+' closed',30)
        message(h,0)
    def shot(w,label):
        report['states']['local-db-'+label]=snapshot(w,out,'local-db-'+label)
    def record(label):
        report['actions'].append({'command':label,'status':'PASS'})
        print('Actual local DB '+label,flush=True)
    def capture_disk(label):
        raw=db.read_bytes()
        (out/('local-db-'+label+'.dat')).write_bytes(raw)
        observation={'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}
        state['observations'][label]=observation
        observation['rows']=parse_local_signature_db(raw)
        assert manifest()==original_files,'non-DB file changed'
        offline()
        return raw
    def disk(label,want):
        raw=capture_disk(label)
        rows=state['observations'][label]['rows']
        assert rows==want,(label,rows,want)
        return raw
    def submit():
        w=open_command('Add Camera/SW to DB...\tAlt+S',submit_caption)
        assert child_text(control(w,'IDC_SIG','Edit'))==normal[1]
        click(w,'IDC_RADIO_SW')
        wait(lambda:message(control(w,'IDC_RADIO_SW','Button'),0x00F0)==1,'software radio')
        set_edit(w,'IDC_USER_SOFTWARE',software)
        set_edit(w,'IDC_QUAL',quality)
        return w
    def manage():
        return open_command('Manage Local DB...',manage_caption)
    def list_rows(w):
        e=control(w,'IDC_LIST','ListBox')
        n=message(e,0x018B)
        assert 0<=n<=300,('list count',n)
        rows=[]
        for i in range(n):
            length=message(e,0x018A,i)
            assert 0<length<4096,('local DB row length',i,n,length,message(e,0x018B))
            buf=C.create_unicode_buffer(length+1)
            actual=message(e,0x0189,i,C.addressof(buf))
            assert actual==length,('local DB row text length',i,n,length,actual)
            rows.append(buf.value)
        return rows
    expected_list=[f'Make: [{software}]\tModel: []\tQual: [{quality}]']
    def reprocess(label,n):
        assert enabled(h)
        message(h,0x111,lookup(menurows(menu(h)),'Reprocess File\tCtrl+R'))
        message(h,0)
        text=full_analysis_text(h)
        digest=write_analysis_evidence(out/('local-db-'+label+'-analysis.txt'),text)
        state['observations'][label]={'sha256':digest,'length':len(text)}
        assert f'Searching Compression Signatures: (3347 built-in, {n} user(*) )' in text
        matches=[line for line in text.splitlines() if '*SW :' in line and software in line and quality in line]
        assert len(matches)==n,(label,matches)
        return text
    try:
        offline()
        w=submit();shot(w,'submit-cancel')
        close(w,submit_caption,2)
        assert disk('cancelled',[])==initial_db
        record('Local signature configured submission Cancel preserves empty DB')
        w=submit();shot(w,'submit-configured')
        offline();click(w,1)
        def notice():
            for candidate in owned(proc.pid):
                if visible(candidate) and txt(klass,candidate)=='#32770' and txt(title,candidate)!=submit_caption:
                    return candidate
            return None
        msg=wait(notice,'local signature result notice',30)
        message(msg,0)
        texts=[child_text(e) for e in collect(enumchild,msg) if visible(e)]
        state['submission_notice']=texts
        shot(msg,'submit-result')
        assert 'Added Compression signature to database' in texts,texts
        assert txt(title,msg)=='JPEGsnoop'
        # Capture the bytes while the success notice is still open.
        before_ack=capture_disk('added-before-ack')
        buttons=[e for e in collect(enumchild,msg) if iswindow(e) and visible(e)
                 and txt(klass,e).lower()=='button']
        assert len(buttons)==1,('success notice button count',len(buttons))
        ok=buttons[0]
        assert child_text(ok)=='OK' and controlid(ok)==2 and enabled(ok)
        state['notice_ok_id']=controlid(ok)
        assert post(ok,0x00F5,0,0)
        wait(lambda:enabled(h) and not modal(submit_caption) and not notice(),'local submission complete',30)
        message(h,0)
        saved=capture_disk('added')
        assert saved==before_ack,'DB changed after notice acknowledgement'
        persistence=local_db_add_persistence(saved,initial_db,expected)
        state['add_persistence']=persistence
        if persistence=='PASS':
            record('Local signature actual offline Add and exact v03 record')
        else:
            # Continue only for the specifically observed empty-file defect.
            # Still require the real in-memory match and actual Manage actions.
            # The separate mandatory final gate keeps this lane FAIL.
            print('Local signature Add persistence FAIL: success notice with unchanged empty DB',flush=True)
        reprocess('search-added',1)
        w=manage()
        assert list_rows(w)==expected_list
        shot(w,'manage-one')
        e=control(w,'IDC_LIST','ListBox')
        assert message(e,0x0186,0)==0
        click(w,'IDC_REMOVE')
        # A posted Remove may delete a row between LB_GETCOUNT and LB_GETTEXTLEN.
        # Poll only the count during mutation, then verify the final list.
        wait(lambda:message(e,0x018B)==0,'pending remove')
        assert list_rows(w)==[]
        shot(w,'manage-remove-pending')
        close(w,manage_caption,2)
        persisted_rows=[expected] if persistence=='PASS' else []
        assert disk('remove-cancel',persisted_rows)==saved
        w=manage()
        assert list_rows(w)==expected_list
        close(w,manage_caption,1)
        # Manage OK explicitly revalidates remaining rows before Store/Load.
        roundtrip=disk('manage-roundtrip',[expected])
        if persistence=='PASS':
            assert roundtrip==saved
        else:
            assert roundtrip!=saved
            state['manage_revalidates_missing_entry']=True
        record('Local signature search and Manage Remove Cancel / OK roundtrip')
        w=manage()
        assert list_rows(w)==expected_list
        e=control(w,'IDC_LIST','ListBox')
        click(w,'IDC_REMOVEALL')
        wait(lambda:message(e,0x018B)==0,'pending remove all')
        assert list_rows(w)==[]
        close(w,manage_caption,1)
        assert disk('removed',[])==initial_db
        w=manage()
        assert list_rows(w)==[]
        shot(w,'manage-empty')
        close(w,manage_caption,2)
        record('Local signature Remove All OK persists exact empty DB')
        restored=reprocess('search-restored',0)
        verify_analysis_equal(restored,initial,out,'local-db-restored-exact',normalize=True)
        assert restored==initial,'restored local DB raw report differs'
        assert disk('final',[])==initial_db
        record('Local signature final exact report and source integrity')
        state['status']=persistence
    except Exception as exc:
        state['status']='FAIL';state['error']=repr(exc);raise
    finally:
        state['other_files_unchanged']=manifest()==original_files
        final_raw=db.read_bytes()
        state['db_restored']=final_raw==initial_db
        state['final_disk_sha256']=hashlib.sha256(final_raw).hexdigest()
        state['final_disk_bytes']=len(final_raw)
        (out/'local-db-final-observed.dat').write_bytes(final_raw)
        (out/'actual-local-db-inventory.json').write_text(json.dumps(state,indent=2),encoding='utf-8')
        print('Actual local DB final evidence '+json.dumps(state),flush=True)
        assert state['other_files_unchanged']


def local_db_restart_actions(exe,work,out,report,source_root):
    """Replay actual captured disk bytes in fresh processes after main exit."""
    db=work/'db'/'JPEGsnoop_db.dat'
    source=work/'p122-fixture.jpg'
    empty=db.read_bytes()
    initial_add=(out/'local-db-added.dat').read_bytes()
    managed=(out/'local-db-manage-roundtrip.dat').read_bytes()
    prior=report['actual_local_signature_db']
    expected=prior['expected']
    assert parse_local_signature_db(empty)==[]
    assert hashlib.sha256(empty).hexdigest()=='473a63a798a476691dba4bb64f2c72b3b1f772c150c4e65b9cb5452c6d6c938c'
    assert hashlib.sha256(managed).hexdigest()=='7f88b8889b6118957921fb0585c3df1cb2a32cb79db8c00435a459aae8e67e84'
    assert parse_local_signature_db(managed)==[expected]
    assert local_db_add_persistence(initial_add,empty,expected)==prior['add_persistence']
    for label,raw in (('added',initial_add),('manage-roundtrip',managed)):
        assert hashlib.sha256(raw).hexdigest()==prior['observations'][label]['sha256']
    def manifest():
        return {p.relative_to(work).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(work.rglob('*')) if p.is_file() and p!=db}
    initial_files=manifest()
    assert initial_files[source.name]=='19bcaa9c56b61f56caff21f19bb216e3bb0bf09db2459e8449968353f917461b'
    ids={k:int(v) for k,v in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$',
         (source_root/'source/resource.h').read_text(encoding='utf-8-sig',errors='replace'),re.M)}
    state={'status':'RUNNING','observations':{},'mode':'replay captured actual DAT after original process exit'}
    report['local_db_restart']=state
    proc=None
    def offline():
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,REG+r'\General') as key:
            assert winreg.QueryValueEx(key,'DbSubmitNet')==(0,winreg.REG_DWORD)
            path,kind=winreg.QueryValueEx(key,'UserDbPath')
            assert kind==winreg.REG_SZ and Path(path)==db.parent
    def record(label):
        report['actions'].append({'command':label,'status':'PASS'})
        print('Local DB restart '+label,flush=True)
    def close_process(h):
        assert post(h,0x10,0,0)
        proc.wait(timeout=25)
        assert proc.returncode==0,proc.returncode
    def start_and_check(label,raw,remove=False):
        nonlocal proc
        assert proc is None or proc.poll()==0
        offline()
        assert db.read_bytes()==raw
        count=len(parse_local_signature_db(raw))
        proc=subprocess.Popen([str(exe),str(source)],cwd=work)
        obs={'pid':proc.pid,'expected_user_count':count,
             'input_db_sha256':hashlib.sha256(raw).hexdigest(),'input_db_bytes':len(raw)}
        state['observations'][label]=obs
        def ready():
            assert proc.poll() is None,('restart exited',proc.returncode)
            h=next((w for w in owned(proc.pid) if visible(w) and enabled(w) and menu(w)
                    and txt(title,w) in (source.stem+' - JPEGsnoop',source.name+' - JPEGsnoop')),None)
            if h is None:return None
            message(h,0)
            current=full_analysis_text(h,allow_missing=True)
            if current is None:return None
            if 'Filename: ['+str(source)+']' not in current or '*** Marker: EOI (End of Image) (xFFD9) ***' not in current:return None
            return h,current
        h,current=wait(ready,'fresh process analysis '+label,60)
        obs['analysis_sha256']=write_analysis_evidence(out/('local-db-restart-'+label+'-analysis.txt'),current)
        assert '  Signature:           '+expected['signature'] in current
        assert f'Searching Compression Signatures: (3347 built-in, {count} user(*) )' in current
        matches=[line for line in current.splitlines() if '*SW :' in line and
                 expected['software_display'] in line and expected['quality'] in line]
        assert len(matches)==count,(label,matches)
        obs['matching_rows']=matches
        # Observe the actual list loaded from disk; never inject an in-memory row.
        caption='Manage User Database'
        assert post(h,0x111,lookup(menurows(menu(h)),'Manage Local DB...'),0)
        def modal():
            return next((w for w in owned(proc.pid) if visible(w) and txt(klass,w)=='#32770'
                         and txt(title,w)==caption),None)
        w=wait(modal,'restart Manage '+label,30)
        message(w,0);assert not enabled(h)
        def control(name,kind):
            cid=ids[name] if isinstance(name,str) else name
            rows=[e for e in collect(enumchild,w) if iswindow(e) and visible(e)
                  and controlid(e)==cid and txt(klass,e).lower()==kind.lower()]
            assert len(rows)==1,(name,kind,len(rows))
            return rows[0]
        def click(name):
            e=control(name,'Button');assert enabled(e)
            assert post(e,0x00F5,0,0)
        box=control('IDC_LIST','ListBox')
        assert message(box,0x018B)==count
        rows=[]
        for i in range(count):
            n=message(box,0x018A,i)
            assert 0<n<4096
            buf=C.create_unicode_buffer(n+1)
            assert message(box,0x0189,i,C.addressof(buf))==n
            rows.append(buf.value)
        want=[f"Make: [{expected['software_display']}]\tModel: []\tQual: [{expected['quality']}]"] if count else []
        assert rows==want
        obs['manage_rows']=rows
        report['states']['local-db-restart-'+label]=snapshot(w,out,'local-db-restart-'+label)
        if remove:
            assert count==1
            assert message(box,0x0186,0)==0
            click('IDC_REMOVE')
            wait(lambda:message(box,0x018B)==0,'restart single Remove')
            click(1)
        else:click(2)
        wait(lambda:not modal() and enabled(h),'restart Manage closed',30)
        message(h,0)
        after=empty if remove else raw
        assert db.read_bytes()==after
        close_process(h)
        assert db.read_bytes()==after
        obs['exit_code']=proc.returncode
        obs['final_db_sha256']=hashlib.sha256(after).hexdigest()
        (out/('local-db-restart-'+label+'.dat')).write_bytes(after)
        assert manifest()==initial_files
        offline()
        obs['status']='PASS'
    try:
        # Explicit replay, not a claim of direct restart of the original
        # Add process: the original complete GUI suite already exited.
        assert db.read_bytes()==empty
        db.write_bytes(initial_add)
        start_and_check('immediate-add',initial_add)
        record('Fresh process loads exact captured immediate Add disk contents')
        db.write_bytes(managed)
        start_and_check('managed',managed,remove=True)
        record('Fresh process loads persisted signature and commits single Remove')
        start_and_check('removed',empty)
        record('Fresh process after committed Remove loads exact empty database')
        state['status']='PASS'
    except Exception as exc:
        state['status']='FAIL';state['error']=repr(exc)
        if proc is not None and proc.poll() is None:
            try:
                state['failure_windows']=startup_windows(proc.pid)
                print('Local DB restart failure windows '+json.dumps(state['failure_windows'],ensure_ascii=True)[:12000],flush=True)
            except Exception as diagnostic_error:state['diagnostic_error']=repr(diagnostic_error)
        raise
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill();proc.wait(timeout=10)
        observed=db.read_bytes()
        state['final_db_sha256']=hashlib.sha256(observed).hexdigest()
        state['db_restored']=observed==empty
        state['other_files_unchanged']=manifest()==initial_files
        (out/'local-db-restart-final-observed.dat').write_bytes(observed)
        (out/'local-db-restart-inventory.json').write_text(json.dumps(state,indent=2),encoding='utf-8')
        print('Local DB restart final evidence '+json.dumps({k:v for k,v in state.items() if k!='failure_windows'}),flush=True)
        assert state['other_files_unchanged']


def verify_dialog_repeatability(report):
    state=report['dialog_repeatability']
    checks=(
        ('same_desktop',state['status']=='PASS','Same-desktop dialog A/A exact pixels and metadata'),
        ('cross_run',report['cross_run_dialog_reference']['status']=='PASS','Cross-run frozen 96 DPI dialog pixel hashes'),
        ('temporal',state['temporal_status']=='PASS','Dialog temporal samples exact pixels and metadata'))
    results={}
    for key,ok,label in checks:
        results[key]='PASS' if ok else 'FAIL'
        if ok:report['actions'].append({'command':label,'status':'PASS'})
    report['visual_gate_results']=results
    print('Independent visual gates '+json.dumps(results),flush=True)
    assert all(v=='PASS' for v in results.values()),results

def verify_batch_registry(report,work):
    base=work/'batch-auto-on'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,REG+r'\General') as key:
        assert winreg.QueryValueEx(key,'BatchAutoRepair')==(1,winreg.REG_DWORD),'automatic repair setting not persisted'
        assert winreg.QueryValueEx(key,'BatchWorkersV2')==(1,winreg.REG_DWORD),'repair worker setting not persisted'
        for name,folder in [('BatchLastInput','input'),('BatchLastOutput','logs'),('BatchExtractOutput','recovered')]:
            value,kind=winreg.QueryValueEx(key,name)
            assert kind==winreg.REG_SZ and Path(value)==base/folder,(name,value,kind)
    report['actions'].append({'command':'Real batch paths and automatic repair setting persisted after exit','status':'PASS'})
    print('Real batch paths and automatic repair setting persisted after exit PASS',flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--exe',type=Path,required=True);p.add_argument('--source',type=Path,required=True)
    p.add_argument('--arch',choices=EXPECTED,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--mode',choices=('command','keyboard'),required=True)
    a=p.parse_args()
    assert os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','disposable hosted runner required'
    assert os.environ.get('RUNNER_ARCH')==('X64' if a.arch=='x64' else 'ARM64')
    a.out=a.out.resolve();a.out.mkdir(parents=True,exist_ok=True)
    exe=a.exe.resolve()
    frozen=inventory(exe,a.arch,a.source)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,REG):pass
    except FileNotFoundError:pass
    else:raise AssertionError('existing profile: refuse to touch')
    work=a.out/'isolated';work.mkdir()
    db=work/'db';db.mkdir()
    report={'status':'FAIL','arch':a.arch,'stable_sha256':frozen['stable_sha256'],
            'scope':'real published GUI, hosted profile, explicit separate file route', 'file_mode':a.mode,
            'states':{},'actions':[]}
    proc=None;created=False
    try:
        report['database_fixture']=seed_database(a.source,db)
        print('Empty local signature database fixture:',json.dumps(report['database_fixture']),flush=True)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,REG) as key:created=True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,REG+r'\General') as key:
            for name,v in [('EulaAccepted',1),('UpdateAuto',0),('DbSubmitNet',0)]:
                winreg.SetValueEx(key,name,0,winreg.REG_DWORD,v)
            winreg.SetValueEx(key,'UserDbPath',0,winreg.REG_SZ,str(db)+'\\')
        proc=subprocess.Popen([str(exe)],cwd=work)
        def frame():
            assert proc.poll() is None,('unexpected exit',proc.returncode)
            return next((h for h in owned(proc.pid) if visible(h) and menu(h) and
                         [r['text'] for r in menurows(menu(h))]==ROOTS),None)
        try:
            h=wait(frame,'main frame',45)
        except Exception:
            report['startup_windows']=startup_windows(proc.pid)
            report['startup_process_exit_code']=proc.poll()
            print('STARTUP WINDOW DIAGNOSTICS '+json.dumps(report['startup_windows'],ensure_ascii=True),flush=True)
            # Preserve screenshots of visible owned windows if available.
            for i,w in enumerate(owned(proc.pid)):
                if visible(w):
                    try:capture(w,a.out,f'startup-window-{i}')
                    except Exception as exc:print('Startup capture unavailable:',repr(exc),flush=True)
            raise
        report['startup_windows']=startup_windows(proc.pid)
        assert move(h,None,40,40,900,700,0x0004|0x0010)
        time.sleep(.4)
        report['states']['initial']=snapshot(h,a.out,'main-initial')
        roots=report['states']['initial']['menu']
        # Query actual MFC menu update routing; do not invoke destructive commands.
        for i in range(count(menu(h))):
            sub=submenu(menu(h),i)
            if sub:message(h,0x117,sub,i)
        report['menu_after_init']=menurows(menu(h))
        # MFC control-bar IDs match their View command IDs.
        for label in ('&Toolbar','&Status Bar'):
            cid=lookup(roots,label)
            before=bar(h,cid)['visible']
            assert before,(label,'not initially visible')
            message(h,0x111,cid)
            wait(lambda:not bar(h,cid)['visible'],label+' hidden')
            report['states'][label.replace('&','').replace(' ','-')+'-hidden']=snapshot(h,a.out,label.replace('&','').replace(' ','-')+'-hidden')
            message(h,0x111,cid)
            wait(lambda:bar(h,cid)['visible'],label+' restored')
            report['actions'].append({'command':label,'id':cid,'status':'PASS'})
        show(h,6);wait(lambda:isiconic(h),'minimized')
        show(h,9);wait(lambda:not isiconic(h) and visible(h),'restored')
        message(h,0,0,0)
        report['states']['restored']=snapshot(h,a.out,'main-restored')
        report['actions'].append({'command':'minimize/restore','status':'PASS'})
        aboutid=lookup(roots,'&About JPEGsnoop...')
        assert post(h,0x111,aboutid,0)
        about=wait(lambda:next((w for w in owned(proc.pid) if visible(w) and txt(title,w)=='About JPEGsnoop'),None),'About command')
        report['states']['about']=snapshot(about,a.out,'about')
        assert not enabled(h),'modal About did not disable frame'
        assert post(about,0x111,1,0)
        wait(lambda:enabled(h) and not any(visible(w) and txt(title,w)=='About JPEGsnoop' for w in owned(proc.pid)),'About dismissed')
        report['actions'].append({'command':'About','id':aboutid,'status':'PASS'})
        batch_actions(h,proc,roots,a.source,a.out,report)
        dialog_repeatability_actions(h,proc,a.source,a.out,report)
        compare_dialog_reference(report,a.out)
        file_actions(h,proc,work,a.out,report,a.mode)
        preview_actions(h,work,a.out,report)
        analysis_option_actions(h,work,a.out,report,a.mode)
        document_dialog_actions(h,proc,work,a.out,report)
        additional_dialog_actions(h,proc,work,a.out,report,a.source)
        actual_export_actions(h,proc,work,a.out,report,a.source)
        actual_dqt_search_actions(h,proc,work,a.out,report)
        actual_file_overlay_actions(h,proc,work,a.out,report,a.source)
        actual_local_signature_db_actions(h,proc,work,a.out,report,a.source)
        real_batch_actions(h,proc,work,a.out,report,a.source)
        parallel_batch_actions(h,proc,work,a.out,report,a.source)
        stress_batch_actions(h,proc,work,a.out,report,a.source)
        active_stop_actions(h,proc,work,a.out,report,a.source)
        standalone_repair_actions(h,proc,work,a.out,report,a.source)
        automatic_repair_actions(h,proc,work,a.out,report,a.source)
        assert post(h,0x10,0,0)
        proc.wait(timeout=25);assert proc.returncode==0,proc.returncode
        report['actions'].append({'command':'WM_CLOSE','status':'PASS'})
        # The original checked coach choice is persisted by the app destructor.
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,REG+r'\Coach') as key:
            value,kind=winreg.QueryValueEx(key,'DecodeIdct')
        assert (value,kind)==(0,winreg.REG_DWORD),('coach preference persistence',value,kind)
        report['decode_coach']['persisted_decode_idct']=value
        report['actions'].append({'command':'Default coach suppression persisted','status':'PASS'})
        print('Default coach suppression registry persistence PASS',flush=True)
        verify_analysis_option_registry(report)
        verify_document_dialog_registry(report)
        verify_batch_registry(report,work)
        local_db_restart_actions(exe,work,a.out,report,a.source)
        # Independent final gates: known failures must not suppress evidence
        # from another gate or convert the overall result to PASS.
        failures={}
        for gate in (verify_dialog_repeatability,verify_export_decoder_compatibility,verify_dqt_search_accuracy,verify_local_db_persistence):
            try:gate(report)
            except AssertionError as exc:failures[gate.__name__]=repr(exc)
        report['final_gate_failures']=failures
        print('Independent final gate failures '+json.dumps(failures),flush=True)
        assert not failures,failures
        report['status']='PASS'
    except Exception as exc:
        report['error']=repr(exc)
        if proc is not None and proc.poll() is None:
            try:
                report['failure_windows']=startup_windows(proc.pid)
                brief=[{'title':w['title'],'class':w['class'],'visible':w['visible'],
                        'children':[c for c in w['children'] if c['text']][:40]} for w in report['failure_windows'] if w['visible']]
                print('Failure windows '+json.dumps(brief,ensure_ascii=True),flush=True)
            except Exception as diagnostic_error:report['diagnostic_error']=repr(diagnostic_error)
        raise
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill();proc.wait(timeout=10)
        if created:
            try:erase(REG);report['profile_cleanup']='PASS'
            except Exception as exc:report['profile_cleanup']=str(exc);report['status']='FAIL'
        (a.out/'main-window.json').write_text(json.dumps(report,indent=2,ensure_ascii=True),encoding='utf-8')
        print(json.dumps({'status':report['status'],'actions':report['actions'],
                          'decode_coach':report.get('decode_coach'),
                          'profile_cleanup':report.get('profile_cleanup'),
                          'captured_states':list(report['states'])},indent=2),flush=True)
    assert report['status']=='PASS'

if __name__=='__main__':main()
