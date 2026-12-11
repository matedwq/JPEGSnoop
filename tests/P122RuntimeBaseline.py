"""P1.2.2b1: exercise the actual published GUI on disposable hosted Windows only."""
import argparse, ctypes as C, hashlib, json, os, re, struct, subprocess, time, winreg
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

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--exe',type=Path,required=True);p.add_argument('--source',type=Path,required=True)
    p.add_argument('--arch',choices=EXPECTED,required=True);p.add_argument('--out',type=Path,required=True)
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
            'scope':'real published GUI, empty document, direct WM_COMMAND only, hosted profile',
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
        assert post(h,0x10,0,0)
        proc.wait(timeout=25);assert proc.returncode==0,proc.returncode
        report['actions'].append({'command':'WM_CLOSE','status':'PASS'})
        report['status']='PASS'
    except Exception as exc:
        report['error']=repr(exc)
        if proc is not None and proc.poll() is None:
            try:report['failure_windows']=startup_windows(proc.pid)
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
                          'profile_cleanup':report.get('profile_cleanup'),
                          'captured_states':list(report['states'])},indent=2),flush=True)
    assert report['status']=='PASS'

if __name__=='__main__':main()
,header,re.M)}
    def control(parent,name):
        cid=ids[name] if isinstance(name,str) else name
        matches=[w for w in collect(enumchild,parent) if controlid(w)==cid]
        assert len(matches)==1,(name,len(matches))
        return matches[0]
    def dialog(caption):
        return next((w for w in owned(proc.pid) if visible(w) and txt(klass,w)=='#32770' and txt(title,w)==caption),None)
    def click(parent,name):
        w=control(parent,name);assert enabled(w),(name,'disabled')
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
    batch=wait(lambda:dialog('Batch Processing'),'Batch Processing')
    assert not enabled(h)
    defaults(batch)
    report['states']['batch-default']=snapshot(batch,out,'batch-default')
    report['actions'].append({'command':'Batch Process default controls','id':cid,'status':'PASS'})
    click(batch,'IDC_BTN_FORMATS')
    formats=wait(lambda:dialog('Recovery Formats'),'Recovery Formats')
    assert not enabled(batch)
    assert state(formats,'IDC_FORMAT_ALL',0x00F0)==1
    for name in ('IDC_LIST_FORMATS','IDC_LIST_RAW_FORMATS','IDC_LIST_VIDEO_FORMATS'):
        assert state(formats,name,0x018B)>0,name
    report['states']['batch-formats']=snapshot(formats,out,'batch-formats')
    cancel(formats,'Recovery Formats',batch)
    defaults(batch)
    report['actions'].append({'command':'Recovery Formats open/cancel','status':'PASS'})
    click(batch,'IDC_BTN_VIDEO_RANGE')
    video=wait(lambda:dialog('Video Export Range'),'Video Export Range')
    assert not enabled(batch)
    for name,value in [('IDC_VIDEO_MIN_VALUE','2048'),('IDC_VIDEO_MAX_VALUE','20')]:
        assert child_text(control(video,name))==value,name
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
    batch=wait(lambda:dialog('Batch Processing'),'Batch reopen')
    defaults(batch)
    cancel(batch,'Batch Processing',h)
    report['actions'].append({'command':'Batch cancel/reopen/cancel (no scan)','status':'PASS'})

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--exe',type=Path,required=True);p.add_argument('--source',type=Path,required=True)
    p.add_argument('--arch',choices=EXPECTED,required=True);p.add_argument('--out',type=Path,required=True)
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
            'scope':'real published GUI, empty document, direct WM_COMMAND only, hosted profile',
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
        assert post(h,0x10,0,0)
        proc.wait(timeout=25);assert proc.returncode==0,proc.returncode
        report['actions'].append({'command':'WM_CLOSE','status':'PASS'})
        report['status']='PASS'
    except Exception as exc:
        report['error']=repr(exc)
        if proc is not None and proc.poll() is None and 'startup_windows' not in report:
            try:report['startup_windows']=startup_windows(proc.pid)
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
                          'profile_cleanup':report.get('profile_cleanup'),
                          'captured_states':list(report['states'])},indent=2),flush=True)
    assert report['status']=='PASS'

if __name__=='__main__':main()
