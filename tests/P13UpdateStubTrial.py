"""P1.3b2: narrow update stub trial; same-host actual PE and GUI comparison."""
import argparse, hashlib, json, os, re, subprocess, traceback
from pathlib import Path
from P11DependencyBaseline import PRODUCTION_PATHS
from P121UiResourceBaseline import pe_resources
from BinarySizeAudit import inspect
from P13ReachabilityCensus import parse_map, read

BASE='0232e1f21df4c2198af237955f0e6620620dd16a'
FROZEN='941dc68b7c2b74b283e867c8e57e04f6bca5258a'
REMOVED=re.compile(r'CheckUpdates(?:Www)?|OnOptionsCheckforupdates',re.I)
ALLOWED={'source/JPEGsnoop.cpp','source/JPEGsnoop.h'}

def git(root,*args):
    return subprocess.check_output(['git','-C',str(root),*args])

def tree(root):
    rows=git(root,'ls-tree','-r','-z','HEAD','--',*PRODUCTION_PATHS).split(b'\0')
    return {r.split(b'\t',1)[1].decode():r.split(b'\t',1)[0] for r in rows if r}

def source_gate(base,clean):
    assert git(base,'rev-parse','HEAD').decode().strip()==BASE
    assert git(clean,'rev-parse','HEAD').decode().strip()==FROZEN
    current=Path(__file__).resolve().parents[1]
    a,b,c=tree(base),tree(current),tree(clean)
    assert a==c and a.keys()==b.keys() and len(a)==141
    assert {k for k in a if a[k]!=b[k]}==ALLOWED
    for root in (base,current,clean):
        assert not git(root,'status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS)
    # Independently derive the exact approved deletion from the original.
    p='source/JPEGsnoop.cpp'
    text=(base/p).read_text(encoding='utf-8-sig')
    for lo,hi in (('// If it has been more than "nUpdateAutoDays"','// Check the End-User License Agreement status'),
                  ('// Menu item to check for JPEGsnoop updates','// Manage Local Signature Database')):
        i,j=text.index(lo),text.index(hi)
        assert i<j
        text=text[:i]+text[j:]
    for name in ('UpdateAvailDlg','ModelessDlg'):
        line='#include "'+name+'.h"\n'
        assert text.count(line)==1
        text=text.replace(line,'')
    assert text==(current/p).read_text(encoding='utf-8-sig')
    p='source/JPEGsnoop.h'
    text=(base/p).read_text(encoding='utf-8-sig')
    for pattern in (r'^[ \t]*void\s+CheckUpdates\(bool bForceNow\);\n',r'^[ \t]*bool\s+CheckUpdatesWww\(\);\n',r'^[ \t]*afx_msg void\s+OnOptionsCheckforupdates\(\);\n'):
        text,n=re.subn(pattern,'',text,flags=re.M)
        assert n==1
    assert text==(current/p).read_text(encoding='utf-8-sig')
    for p in ALLOWED:
        assert not REMOVED.search(read(current/p))
    print('Exact two-file deletion and 139 other production blobs unchanged PASS',flush=True)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def resources(exe):
    rows=pe_resources(exe.read_bytes())
    result={json.dumps(path,ensure_ascii=True):{'sha256':sha(payload),'bytes':len(payload),'codepage':cp} for path,payload,cp in rows}
    assert len(result)==len(rows) and rows
    return result

def pe_gate(old,new,oldmap,newmap,arch):
    a,b=inspect(old),inspect(new)
    assert a['machine']==b['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
    r1,r2=resources(old),resources(new)
    assert r1==r2, 'Compiled resource payload difference'
    for p in (oldmap,newmap):
        _,rows=parse_map(read(p))
        assert len(rows)>10000
        assert not any(REMOVED.search(r['symbol']) for r in rows)
    return {'old':a,'new':b,'resources':r1,'resource_count':len(r1),
            'old_sha256':sha(old.read_bytes()),'new_sha256':sha(new.read_bytes()),
            'size_delta':new.stat().st_size-old.stat().st_size}

def runtime(exe,source,work):
    import winreg
    import P122RuntimeBaseline as gui
    assert os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,gui.REG):pass
    except FileNotFoundError:pass
    else:raise AssertionError('existing profile: refuse to touch')
    work.mkdir(parents=True)
    db=work/'db';db.mkdir()
    gui.seed_database(source,db)
    proc=None;created=False
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,gui.REG):created=True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,gui.REG+r'\General') as key:
            for name,v in [('EulaAccepted',1),('UpdateAuto',1),('UpdateAutoDays',37),('DbSubmitNet',1)]:
                winreg.SetValueEx(key,name,0,winreg.REG_DWORD,v)
            winreg.SetValueEx(key,'UpdateLastChk',0,winreg.REG_SZ,'20000101')
            winreg.SetValueEx(key,'UserDbPath',0,winreg.REG_SZ,str(db.resolve())+'\\')
        proc=subprocess.Popen([str(exe.resolve())],cwd=work)
        def frame():
            assert proc.poll() is None,proc.returncode
            return next((h for h in gui.owned(proc.pid) if gui.visible(h) and gui.menu(h)
                and [r['text'] for r in gui.menurows(gui.menu(h))]==gui.ROOTS),None)
        h=gui.wait(frame,'main frame',45)
        menu=gui.menurows(gui.menu(h))
        assert all(r['id']!=32799 for r in gui.flatten(menu))
        assert not any('Check for Updates' in r['text'] for r in gui.flatten(menu))
        # Probe the retired command explicitly; baseline and candidate must
        # both leave no new visible window or disabled main frame.
        before={w for w in gui.owned(proc.pid) if gui.visible(w)}
        gui.message(h,0x111,32799)
        gui.message(h,0)
        assert before=={w for w in gui.owned(proc.pid) if gui.visible(w)} and gui.enabled(h)
        aid=gui.lookup(menu,'&About JPEGsnoop...')
        assert gui.post(h,0x111,aid,0)
        about=gui.wait(lambda:next((w for w in gui.owned(proc.pid) if gui.visible(w) and gui.txt(gui.title,w)=='About JPEGsnoop'),None),'About')
        assert gui.post(about,0x111,1,0)
        gui.wait(lambda:gui.enabled(h) and not gui.visible(about),'About closed')
        assert gui.post(h,0x10,0,0)
        proc.wait(timeout=30);assert proc.returncode==0
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,gui.REG+r'\General') as key:
            values={name:list(winreg.QueryValueEx(key,name)) for name in ('UpdateAuto','UpdateAutoDays','UpdateLastChk','DbSubmitNet')}
        assert values['UpdateAuto']==[0,winreg.REG_DWORD] and values['DbSubmitNet']==[0,winreg.REG_DWORD]
        return {'menu':menu,'retired_command_no_visible_change':True,'about':True,'exit':0,'registry':values}
    finally:
        if proc is not None and proc.poll() is None:proc.kill();proc.wait(timeout=10)
        if created:gui.erase(gui.REG)

def main():
    p=argparse.ArgumentParser()
    for k in ('base','clean','old','new','oldmap','newmap','out'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    report={'status':'FAIL','architecture':a.arch,'errors':{}}
    for label,fn in (('source',lambda:source_gate(a.base,a.clean)),('pe',lambda:pe_gate(a.old,a.new,a.oldmap,a.newmap,a.arch)),
                     ('runtime',lambda:{'reference':runtime(a.old,a.base,a.out/'old-profile'),'candidate':runtime(a.new,a.base,a.out/'new-profile')})):
        try:
            report[label]=fn()
            if label=='runtime':
                assert report[label]['reference']==report[label]['candidate'],'runtime command/registry difference'
        except Exception:report['errors'][label]=traceback.format_exc()
    report['status']='PASS' if not report['errors'] else 'FAIL'
    (a.out/'trial.json').write_text(json.dumps(report,indent=2,ensure_ascii=True),encoding='utf-8')
    print('Update stub trial '+json.dumps({'status':report['status'],'errors':report['errors'],'resource_count':report.get('pe',{}).get('resource_count'),'size_delta':report.get('pe',{}).get('size_delta'),'registry':report.get('runtime',{}).get('candidate',{}).get('registry')}),flush=True)
    assert report['status']=='PASS'

if __name__=='__main__':main()
