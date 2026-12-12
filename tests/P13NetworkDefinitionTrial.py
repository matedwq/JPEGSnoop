"""P1.3c5: exact deletion of isolated obsolete network definitions."""
import argparse,json,re,traceback
from pathlib import Path
from P13UpdateStubTrial import git,tree,resources,runtime
from P11DependencyBaseline import PRODUCTION_PATHS
from P13ReachabilityCensus import parse_map,read
from P13OfflineTailTrial import db_gate,URL,TRANSPORT
from BinarySizeAudit import inspect

BASE='fcee66d361f85b293d71fdf674982793103dc5d8'
CLEAN='b16bcdf6bc59661f07e1507b179fa9cc35b6a555'
FILE='source/snoop.h'
TOKENS=('WWW_WININET','WWW_WINHTTP','IA_HOST','IA_DB_SUBMIT_PAGE')
SUFFIX={'.cpp','.c','.h','.hpp','.inl','.rc','.rc2','.vcxproj','.filters','.props','.targets','.sln'}

def expected_header(raw):
    # Independently reconstruct just the three approved contiguous deletions.
    patterns=(
        rb'^// Define the type of Internet support\r?\n// - WINHTTP is only supported in newer OS versions\r?\n',
        rb'^//#define WWW_WININET\r?\n//#define WWW_WINHTTP\r?\n',
        rb'^// Internet access parameters\r?\n(?:^// [^\r\n]*\r?\n){5}^#define IA_HOST[ \t]+_T\("www\.impulseadventure\.com"\)\r?\n#define IA_DB_SUBMIT_PAGE[ \t]+_T\("/photo/jpeg-snoop-submit\.php"\)\r?\n\r?\n')
    for pat in patterns:
        raw,n=re.subn(pat,b'',raw,flags=re.M);assert n==1,(pat,n)
    return raw

def preflight():
    from P13PrintNetworkReview import preflight as review_fixtures
    review_fixtures()
    print('Network cleanup resource fixtures PASS',flush=True)

def source_gate(base,clean):
    from P13PrintNetworkReview import inventory
    current=Path(__file__).resolve().parents[1]
    assert git(base,'rev-parse','HEAD').decode().strip()==BASE
    assert git(clean,'rev-parse','HEAD').decode().strip()==CLEAN
    a,b,c=tree(base),tree(current),tree(clean)
    assert len(a)==135 and a==c and a.keys()==b.keys()
    assert {k for k in b if a[k]!=b[k]}=={FILE}
    for root in (base,current,clean):
        assert not git(root,'status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS)
    old=git(base,'show','HEAD:'+FILE);new=git(current,'show','HEAD:'+FILE)
    assert expected_header(old)==new
    inv=inventory(base)
    assert all(inv['definitions'][k]=='ISOLATED_DEFINITION_CANDIDATE' and len(inv['network'][k])==1 for k in TOKENS)
    rx=re.compile(r'\b(?:'+'|'.join(TOKENS)+r')\b')
    for p in b:
        if Path(p).suffix.lower() in SUFFIX:assert not rx.search(read(current/p)),p
    assert len(old.splitlines())-len(new.splitlines())==13
    print('Exact13-line network definition/comment deletion,134 other blobs unchanged PASS',flush=True)
    return {'deleted_lines':13,'unchanged':134,'removed_definitions':list(TOKENS)}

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
    assert metrics['reference']==metrics['candidate'],metrics
    assert a['sections']==b['sections'],'PE section sizes changed'
    delta=b['bytes']-a['bytes']
    result={'old':a,'new':b,'resource_count':len(r1),'resources':r1,'map':metrics,'size_delta':delta,
        'section_deltas':{k:{f:b['sections'].get(k,{}).get(f,0)-a['sections'].get(k,{}).get(f,0) for f in ('raw','virtual')} for k in sorted(set(a['sections'])|set(b['sections']))}}
    print('Network PE diagnostic '+json.dumps({'size_delta':delta,'map':metrics,'section_deltas':result['section_deltas']}),flush=True)
    assert delta==0,'Unexpected EXE size change'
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
    print('Network definitions trial '+json.dumps({'status':report['status'],'errors':report['errors'],'source':report.get('source'),
        'size_delta':report.get('pe',{}).get('size_delta'),'map':report.get('pe',{}).get('map'),
        'db001_status':report.get('local_db',{}).get('db001_status'),'db_parity':report.get('local_db',{}).get('status')}),flush=True)
    assert report['status']=='PASS'

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--preflight']:preflight()
    else:main()
