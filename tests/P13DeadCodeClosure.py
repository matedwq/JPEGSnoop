"""P1.3d cumulative dead-code closure audit; no deletion authorization."""
import argparse,json,re,sys
from pathlib import Path
import P13PrintNetworkReview as previous
from P13UpdateStubTrial import git,tree
from P11DependencyBaseline import PRODUCTION_PATHS
from P13ReachabilityCensus import read,parse_map

PIN='944ad4541fa40c52508d3d7d320396d9c553b46f'
FROZEN='941dc68b7c2b74b283e867c8e57e04f6bca5258a'
REMOVED={'source/ModelessDlg.cpp','source/ModelessDlg.h','source/UpdateAvailDlg.cpp','source/UpdateAvailDlg.h','source/UrlString.cpp','source/UrlString.h'}
CHANGED={'JPEGsnoop.vcxproj','JPEGsnoop.vcxproj.filters','source/JPEGsnoop.cpp','source/JPEGsnoop.h','source/JPEGsnoop.rc','source/JfifDecode.cpp','source/resource.h','source/snoop.h'}
COUNTS={'WWW_WININET':0,'WWW_WINHTTP':0,'IA_HOST':0,'IA_DB_SUBMIT_PAGE':0,'BATCH_DO_DBSUBMIT':2,'BATCH_DO_DBSUBMIT_ALL':2,'DEBUG_SIG':3,'BATCH_DO':1,'bDbSubmitNet':6,'CUrlString':0}
DEAD=re.compile(r'\b(?:CUpdateAvailDlg|UpdateAvailDlg|CModelessDlg|ModelessDlg|CheckUpdatesWww|CheckUpdates|OnOptionsCheckforupdates|CUrlString|UrlString)\b')
DECISIONS={'update':'REMOVED_QUALIFIED','network':'REMOVED_QUALIFIED_OFFLINE_ONLY','url':'REMOVED_QUALIFIED',
           'print':'RETAIN_INHERITED_MFC_ROUTING_UNPROVEN','local_db':'RETAIN_DB001_OPEN',
           'legacy_registry':'RETAIN_MIGRATION','debug_batch':'RETAIN_CONDITIONALS',
           'hyperlink':'DEFER_P2_3','folder':'DEFER_P2_3','registry':'DEFER_P2_1',
           'dynamic_dispatch':'RETAIN_UNPROVEN','mfc_atl_ole':'DEFER_P4',
           'codecs':'DEFER_P5_P6','other_unknown':'RETAIN_UNPROVEN'}

def frozen_tree(root):
    rows=git(root,'ls-tree','-r','-z',FROZEN,'--',*PRODUCTION_PATHS).split(b'\0')
    return {r.split(b'\t',1)[1].decode():r.split(b'\t',1)[0] for r in rows if r}

def ledger(base):
    current=Path(__file__).resolve().parents[1]
    assert git(base,'rev-parse','HEAD').decode().strip()==PIN
    a,b,c=frozen_tree(current),tree(base),tree(current)
    assert len(a)==141 and len(b)==len(c)==135 and b==c
    assert set(a)-set(b)==REMOVED and not set(b)-set(a)
    assert {k for k in a.keys()&b.keys() if a[k]!=b[k]}==CHANGED
    for root in (base,current):
        assert not git(root,'status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS)
    return {'frozen':FROZEN,'candidate':PIN,'original_paths':141,'current_paths':135,
            'removed':sorted(REMOVED),'changed':sorted(CHANGED),'unchanged':127,'added':[],
            'retention':DECISIONS,'deletion_authorized':False}

def verify_source(base):
    print('P1.3 cumulative source ledger '+json.dumps(ledger(base)),flush=True)

def inventory(root):
    net={k:[] for k in previous.NETWORK};pr=[];dead=[]
    paths=[p for p in sorted(tree(root)) if Path(p).suffix.lower() in previous.SUFFIX]
    for p in paths:
        for i,line in enumerate(read(root/p).splitlines(),1):
            for k,rx in previous.RX.items():
                if rx.search(line):net[k].append({'path':p,'line':i,'text':line.strip()})
            if previous.PRINT.search(line):pr.append({'path':p,'line':i,'text':line.strip()})
            if DEAD.search(line):dead.append({'path':p,'line':i,'text':line.strip()})
    assert {k:len(v) for k,v in net.items()}==COUNTS
    assert not dead,dead
    assert any('OnPreparePrinting' in r['text'] for r in pr)
    assert any('SetMargins(CRect(720, 720, 720, 720))' in r['text'] for r in pr)
    return {'network':net,'print':pr,'definitions':{k:'REMOVED' if not net[k] else 'RETAIN' for k in previous.NETWORK},
            'scanned_paths':len(paths),'retired_mentions':dead}

def review(a):
    previous.verify_source=verify_source
    previous.inventory=inventory
    previous.review(a)
    r=json.loads(read(a.report))
    _,rows=parse_map(read(a.map))
    retired=[x for x in rows if DEAD.search(x['symbol']) or DEAD.search(x['module']) or
             re.search(r'CheckUpdates|OnOptionsCheckforupdates|UpdateAvailDlg|ModelessDlg|UrlString',x['symbol']+' '+x['module'],re.I)]
    r['ledger']=ledger(a.source)
    r['retired_map_rows']=retired
    r['decisions']=DECISIONS
    r['status']='PASS' if not retired else 'FAIL'
    a.report.write_text(json.dumps(r,indent=2,ensure_ascii=True),encoding='utf-8')
    print('P1.3 closure '+json.dumps({'status':r['status'],'retired_map_rows':len(retired),'ledger':r['ledger']}),flush=True)
    assert r['status']=='PASS'

def cross(root,out):
    def load(arch,name):return json.loads(read(root/arch/name))
    previous.cross(root,out)
    result=json.loads(read(out))
    evidence=load('retained','replay.json')
    assert evidence['status']=='PASS_EVIDENCE_ONLY' and not evidence['errors']
    assert len(evidence['checks'])==16 and all(evidence['checks'].values())
    expected={'x64':(1008,'787f0b0ee4153a2a8c807d76f5a591a8d5403fbb07584968b14e02c6244b8499'),
              'ARM64':(1584,'75edff30e5005e4fe3787b35fce9a30b96b7505825ba5dc81f13286e09a1fe0f')}
    for arch,(count,digest) in expected.items():
        e=evidence['lanes'][arch]
        assert (e['invocations'],e['timing_sha256'],e['original_trial'])==(count,digest,'FAIL_PE_RETAINED')
        dia=load('diagnosis-'+arch,'pe-diagnosis/diagnosis.json')
        assert dia['architecture']==arch and dia['candidate_commit']==PIN and dia['status']=='DIAGNOSTIC_COMPLETE'
        assert dia['verdict']=='SAME_PATH_STRICT_PASS_CROSS_PATH_DIFF'
        for label in ('AA','BB','AB1','AB2'):
            v=dia['comparisons'][label]
            assert v['delta_bytes']==0 and v['exact_sections'] and v['exact_resources'] and not v['added_symbols'] and not v['removed_symbols']
        old=load('prior-'+arch,'print-network-review.json')
        new=load(arch,'print-network-review.json')
        assert old['status']==new['status']=='PASS' and not new['retired_map_rows']
        assert new['resources']['manifest']==old['resources']['manifest']
        assert new['resources']['typed_ids']==old['resources']['typed_ids']
        assert not new['linked_network_rows'] and not new['network_import_matches']
        assert new['ledger']['candidate']==PIN and new['ledger']['unchanged']==127
        assert new['decisions']==DECISIONS
    assert load('x64','print-network-review.json')['ledger']==load('ARM64','print-network-review.json')['ledger']
    result.update({'retained_invocations':2592,'retained_cross_checks':16,'same_path_controls':8,
                   'cumulative_ledger':load('x64','print-network-review.json')['ledger'],
                   'prior_resource_identity':True,'scope':'P1.3 scoped closure; no authorization for further removal'})
    out.write_text(json.dumps(result,indent=2,ensure_ascii=True),encoding='utf-8')
    print('P1.3 closure cross '+json.dumps(result),flush=True)

if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:
        previous.preflight()
        assert len(REMOVED)==6 and len(CHANGED)==8 and not REMOVED&CHANGED
        assert DEAD.search('CUrlString') and not DEAD.search('bDbSubmitNet')
    elif len(sys.argv)==3 and sys.argv[1]=='--verify-source':verify_source(Path(sys.argv[2]))
    elif len(sys.argv)==4 and sys.argv[1]=='--cross-arch':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser()
        for k in ('source','map','trace','pe','exe','census','report','mfc'):p.add_argument('--'+k,type=Path,required=True)
        p.add_argument('--arch',choices=('x64','ARM64'),required=True)
        review(p.parse_args())
