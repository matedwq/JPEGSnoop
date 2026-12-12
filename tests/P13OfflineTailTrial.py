"""P1.3c2: exact HTTP-tail deletion and actual local database parity."""
import argparse, json, os, re, shutil, subprocess, traceback
from pathlib import Path
from P13UpdateStubTrial import git, tree, resources, runtime, sha
from P11DependencyBaseline import PRODUCTION_PATHS
from P13ReachabilityCensus import parse_map, read
from BinarySizeAudit import inspect

BASE='847d743e0be2db6c5c3b0377ee1633a7ebd2a4d3'
CLEAN='ca50c1e2a4a2a03eb1f98ccb378fdb78f009e9c9'
FILE='source/JfifDecode.cpp'
URL=re.compile(r'CUrlString|UrlString',re.I)
TRANSPORT=re.compile(r'Internet(?:Open|Connect|ReadFile|CloseHandle)\w*|Http(?:OpenRequest|SendRequest|QueryInfo)\w*|CInternet(?:Session|Exception)|CHttp(?:Connection|File)',re.I)
EMPTY='473a63a798a476691dba4bb64f2c72b3b1f772c150c4e65b9cb5452c6d6c938c'
RECORD='7f88b8889b6118957921fb0585c3df1cb2a32cb79db8c00435a459aae8e67e84'

def expected_source(raw):
    for h in (b'afxinet.h',b'UrlString.h'):
        pat=rb'^#include "'+re.escape(h)+rb'"\r?\n'
        raw,n=re.subn(pat,b'',raw,flags=re.M);assert n==1
    lo=raw.index(b'void CjfifDecode::SendSubmit(')
    hi=raw.index(b'// Parse the embedded JPEG thumbnail.',lo)
    body=raw[lo:hi]
    nl=b'\r\n' if b'\r\n' in body else b'\n'
    start=body.index(b'\tCUrlString curls;')
    keep=body.index(b'#ifndef BATCH_DO',start)
    end=body.index(b'\t// Is automatic internet update enabled?',keep)
    assert start<keep<end and body.endswith(b'}'+nl*3)
    local=body[keep:end].rstrip(b'\r\n')
    assert local.endswith(b'#endif') and local.count(b'DatabaseExtraAdd(')==1
    assert b'm_bSigExactInDB' in local and b'Added Compression signature to database' in local
    assert b'Compression signature already in database' in local
    return raw[:lo]+body[:start]+local+nl+b'}'+nl*3+raw[hi:]

def source_gate(base,clean):
    assert git(base,'rev-parse','HEAD').decode().strip()==BASE
    assert git(clean,'rev-parse','HEAD').decode().strip()==CLEAN
    current=Path(__file__).resolve().parents[1]
    a,b,c=tree(base),tree(current),tree(clean)
    assert len(a)==137 and a==c and a.keys()==b.keys()
    assert {k for k in a if a[k]!=b[k]}=={FILE}
    for root in (base,current,clean):
        assert not git(root,'status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS)
    old=git(base,'show','HEAD:'+FILE);new=git(current,'show','HEAD:'+FILE)
    assert expected_source(old)==new
    assert not re.search(rb'UrlString|WWW_WININET|WWW_WINHTTP|IA_DB_SUBMIT_PAGE|IA_HOST|DB_SUBMIT_WWW_VER|afxinet',new,re.I)
    print('Exact one-file HTTP-only deletion, 136 other production blobs unchanged PASS',flush=True)
    return {'deleted_lines':len(old.splitlines())-len(new.splitlines()),'unchanged':136}

def pe_gate(old,new,oldmap,newmap,arch):
    a,b=inspect(old),inspect(new)
    assert a['machine']==b['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
    r1,r2=resources(old),resources(new)
    assert len(r1)==129 and r1==r2
    metrics={}
    for label,p in (('reference',oldmap),('candidate',newmap)):
        _,rows=parse_map(read(p));assert len(rows)>10000
        match=lambda rx:[r for r in rows if r['code'] and (rx.search(r['symbol']) or rx.search(r['module']))]
        urls=match(URL);transport=match(TRANSPORT)
        submit=match(re.compile(r'SendSubmit|DbSubmitDlg|DatabaseExtraAdd',re.I))
        assert not transport and submit
        metrics[label]={'url_rows':len(urls),'url_addresses':len({(r['segment'],r['offset']) for r in urls}),
                        'transport_rows':len(transport),'local_submit_rows':len(submit)}
    assert metrics['reference']['url_rows']==10 and metrics['candidate']['url_rows']==0,metrics
    return {'old':a,'new':b,'resource_count':len(r1),'resources':r1,'map':metrics,'size_delta':b['bytes']-a['bytes'],
            'section_deltas':{k:{f:b['sections'].get(k,{}).get(f,0)-a['sections'].get(k,{}).get(f,0) for f in ('raw','virtual')} for k in sorted(set(a['sections'])|set(b['sections']))}}

def local_db(exe,source,work,out,arch):
    import winreg
    import P122RuntimeBaseline as gui
    assert os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    exe=exe.resolve();work=work.resolve();out=out.resolve()
    assert not work.exists()
    out.mkdir(parents=True)
    work.mkdir();db=work/'db';db.mkdir()
    report={'states':{},'actions':[],'status':'FAIL'}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,gui.REG):pass
    except FileNotFoundError:pass
    else:raise AssertionError('existing profile: refuse to touch')
    proc=None;created=False
    try:
        report['database_fixture']=gui.seed_database(source,db)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,gui.REG):created=True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,gui.REG+r'\General') as key:
            for name,v in [('EulaAccepted',1),('UpdateAuto',1),('UpdateAutoDays',37),('DbSubmitNet',1)]:
                winreg.SetValueEx(key,name,0,winreg.REG_DWORD,v)
            winreg.SetValueEx(key,'UpdateLastChk',0,winreg.REG_SZ,'20000101')
            winreg.SetValueEx(key,'UserDbPath',0,winreg.REG_SZ,str(db)+'\\')
        proc=subprocess.Popen([str(exe)],cwd=work)
        def frame():
            assert proc.poll() is None,proc.returncode
            return next((h for h in gui.owned(proc.pid) if gui.visible(h) and gui.menu(h)
                and [r['text'] for r in gui.menurows(gui.menu(h))]==gui.ROOTS),None)
        h=gui.wait(frame,'main frame',45)
        assert gui.move(h,None,40,40,900,700,0x0004|0x0010)
        report['states']['initial']=gui.snapshot(h,out,'main-initial')
        gui.file_actions(h,proc,work,out,report,'command')
        gui.actual_local_signature_db_actions(h,proc,work,out,report,source)
        assert gui.post(h,0x10,0,0);proc.wait(timeout=30);assert proc.returncode==0
        gui.local_db_restart_actions(exe,work,out,report,source)
        local=report['actual_local_signature_db'];restart=report['local_db_restart']
        assert local['status'] in ('PASS','FAIL_MISSING_PERSISTED_ENTRY')
        assert local['db_restored'] and local['other_files_unchanged']
        assert restart['status']=='PASS' and restart['db_restored'] and restart['other_files_unchanged']
        assert local['observations']['manage-roundtrip']['sha256']==RECORD
        assert local['observations']['final']['sha256']==EMPTY
        # Known DB-001 is not a success; compare actual result strictly within architecture.
        report['db001_status']=local['status']
        report['status']='PASS_SCOPED_PARITY_EVIDENCE'
        obs={k:{x:y for x,y in v.items() if x!='pid'} for k,v in restart['observations'].items()}
        return {'local':local,'restart':obs,'db001_status':local['status'],
                'file_fixture':report['file_fixture'],'actions':report['actions']}
    finally:
        if proc is not None and proc.poll() is None:proc.kill();proc.wait(timeout=10)
        if created:gui.erase(gui.REG)
        (out/'session.json').write_text(json.dumps(report,indent=2,ensure_ascii=True),encoding='utf-8')
        # Reuse the identical absolute input path for exact log comparison.
        shutil.rmtree(work)

def db_gate(old,new,source,out,arch):
    work=out.resolve()/'db-isolated'
    a=local_db(old,source,work,out/'db-reference',arch)
    b=local_db(new,source,work,out/'db-candidate',arch)
    assert a==b,'Actual local DB behavior differs (including DB-001 state); inspect both session reports'
    return {'status':'PASS_PARITY_ONLY','db001_status':a['db001_status'],'reference':a,'candidate':b}

def main():
    p=argparse.ArgumentParser()
    for k in ('base','clean','old','new','oldmap','newmap','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    report={'status':'FAIL','architecture':a.arch,'errors':{}}
    for label,fn in (('source',lambda:source_gate(a.base,a.clean)),('pe',lambda:pe_gate(a.old,a.new,a.oldmap,a.newmap,a.arch)),
        ('runtime',lambda:{'reference':runtime(a.old,a.base,a.out/'old-profile'),'candidate':runtime(a.new,a.base,a.out/'new-profile')}),
        ('local_db',lambda:db_gate(a.old,a.new,a.base,a.out,a.arch))):
        try:
            report[label]=fn()
            if label=='runtime':assert report[label]['reference']==report[label]['candidate']
        except Exception:report['errors'][label]=traceback.format_exc()
    report['status']='PASS' if not report['errors'] else 'FAIL'
    (a.out/'trial.json').write_text(json.dumps(report,indent=2,ensure_ascii=True),encoding='utf-8')
    print('Offline tail trial '+json.dumps({'status':report['status'],'errors':report['errors'],'source':report.get('source'),
        'size_delta':report.get('pe',{}).get('size_delta'),'map':report.get('pe',{}).get('map'),
        'section_deltas':report.get('pe',{}).get('section_deltas'),'db001_status':report.get('local_db',{}).get('db001_status'),
        'db_parity':report.get('local_db',{}).get('status')}),flush=True)
    assert report['status']=='PASS'

if __name__=='__main__':main()
