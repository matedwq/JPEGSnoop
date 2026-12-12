"""P1.3c3: remove unreferenced UrlString project inputs; preserve all remaining product code."""
import argparse,json,re,traceback
from pathlib import Path
from P13UpdateStubTrial import git,tree,resources,runtime
from P11DependencyBaseline import PRODUCTION_PATHS
from P13ReachabilityCensus import parse_map,read
from P13OfflineTailTrial import db_gate,URL,TRANSPORT
from BinarySizeAudit import inspect

BASE='a876663d1a8d2e63f8cad1c3ec04dec80a8d39dc'
CLEAN='bffdde9d7ae6d86d66b151edba2f6d4f4951fb1e'
DELETED={'source/UrlString.cpp','source/UrlString.h'}
CHANGED={'JPEGsnoop.vcxproj','JPEGsnoop.vcxproj.filters'}

def expected_project(raw,filters):
    for tag,ext,folder in ((b'ClCompile',b'cpp',b'Source Files'),(b'ClInclude',b'h',b'Header Files')):
        stem=b'    <'+tag+b' Include="source\\UrlString.'+ext+b'"'
        if filters:
            pat=re.escape(stem+b'>')+rb'\r?\n'+re.escape(b'      <Filter>'+folder+b'</Filter>')+rb'\r?\n'+re.escape(b'    </'+tag+b'>')+rb'\r?\n'
        else:pat=re.escape(stem+b' />')+rb'\r?\n'
        raw,n=re.subn(pat,b'',raw);assert n==1,(tag,n)
    return raw

def preflight():
    for nl in (b'\n',b'\r\n'):
        p=nl.join([b'prefix',b'    <ClCompile Include="source\\UrlString.cpp" />',
                   b'    <ClInclude Include="source\\UrlString.h" />',b'suffix',b''])
        assert expected_project(p,False)==nl.join([b'prefix',b'suffix',b''])
        for bad in (p.replace(b'UrlString.cpp',b'Other.cpp'),p+p):
            try:expected_project(bad,False)
            except AssertionError:pass
            else:raise AssertionError('Invalid deletion accepted')
        f=nl.join([b'prefix',b'    <ClCompile Include="source\\UrlString.cpp">',
            b'      <Filter>Source Files</Filter>',b'    </ClCompile>',
            b'    <ClInclude Include="source\\UrlString.h">',
            b'      <Filter>Header Files</Filter>',b'    </ClInclude>',b'suffix',b''])
        assert expected_project(f,True)==nl.join([b'prefix',b'suffix',b''])
    print('URL project deletion positive and negative fixtures PASS',flush=True)

def source_gate(base,clean):
    current=Path(__file__).resolve().parents[1]
    assert git(base,'rev-parse','HEAD').decode().strip()==BASE
    assert git(clean,'rev-parse','HEAD').decode().strip()==CLEAN
    a,b,c=tree(base),tree(current),tree(clean)
    assert len(a)==137 and a==c and len(b)==135
    assert set(a)-set(b)==DELETED and not set(b)-set(a)
    assert {k for k in b if a[k]!=b[k]}==CHANGED
    for root in (base,current,clean):
        assert not git(root,'status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS)
    for p in CHANGED:
        assert expected_project(git(base,'show','HEAD:'+p),p.endswith('.filters'))==git(current,'show','HEAD:'+p)
    for p in b:
        if Path(p).suffix.lower() in ('.cpp','.c','.h','.hpp','.inl','.rc','.rc2','.vcxproj','.filters','.props','.targets','.sln'):
            assert not URL.search(read(current/p)),('retained URL reference',p)
    deleted=sum(len(git(base,'show','HEAD:'+p).splitlines()) for p in DELETED)
    print('Exact two-file removal, two project edits, 133 unchanged blobs, no remaining production URL references PASS',flush=True)
    return {'deleted_files':sorted(DELETED),'deleted_source_lines':deleted,'unchanged':133}

def pe_gate(old,new,oldmap,newmap,arch):
    a,b=inspect(old),inspect(new)
    assert a['machine']==b['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
    r1,r2=resources(old),resources(new);assert len(r1)==129 and r1==r2
    metrics={}
    for label,p in (('reference',oldmap),('candidate',newmap)):
        _,rows=parse_map(read(p));assert len(rows)>10000
        matches=lambda rx:[r for r in rows if rx.search(r['symbol']) or rx.search(r['module'])]
        url=matches(URL);transport=matches(TRANSPORT)
        submit=[r for r in matches(re.compile(r'SendSubmit|DbSubmitDlg|DatabaseExtraAdd',re.I)) if r['code']]
        assert not any(r['code'] for r in url+transport) and submit
        if label=='candidate':assert not url,('remaining URL MAP rows',url)
        metrics[label]={'url_rows':len(url),'url_code_rows':sum(r['code'] for r in url),'transport_code_rows':sum(r['code'] for r in transport),'local_submit_code_rows':len(submit)}
    delta=b['bytes']-a['bytes']
    result={'old':a,'new':b,'resource_count':len(r1),'resources':r1,'map':metrics,'size_delta':delta,
        'section_deltas':{k:{f:b['sections'].get(k,{}).get(f,0)-a['sections'].get(k,{}).get(f,0) for f in ('raw','virtual')} for k in sorted(set(a['sections'])|set(b['sections']))}}
    print('URL PE diagnostic '+json.dumps({'size_delta':delta,'map':metrics,'section_deltas':result['section_deltas']}),flush=True)
    assert delta<=0,'EXE growth requires review'
    return result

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
    print('URL cleanup trial '+json.dumps({'status':report['status'],'errors':report['errors'],'source':report.get('source'),
        'size_delta':report.get('pe',{}).get('size_delta'),'map':report.get('pe',{}).get('map'),
        'db001_status':report.get('local_db',{}).get('db001_status'),'db_parity':report.get('local_db',{}).get('status')}),flush=True)
    assert report['status']=='PASS'

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--preflight']:preflight()
    else:main()
