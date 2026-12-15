"""P2.1c3c1: fixed final ARM64 repeat of two noisy cases.
Retain and replay all 7904 prior observations. User explicitly accepted
the exact small EXE growth; do not relax timing or absolute size gates.
"""
import argparse,json,os,platform,sys,time
from pathlib import Path
import P21RegistryCompactPerformance as fresh
import P14PgoPerformance as perf
import P14PgoPipeline as pgo
from P12HistoricalTimingControl import fixture,LIMIT
from P12HistoricalVideoPerformance import photo_outputs
from P12HistoricalBaseline import input_manifest
from P13NetworkPEDiagnosis import save
import WindowsNativeBatchRegression as batch
from P11DependencyBaseline import PRODUCTION_PATHS
PRIOR=49490030505
PIN='170a81787c58b8c163d11aa1dd728108bfb06f88'
ARCH='ARM64'
COUNT=16
TOTAL=1152
BATCH='repair0-w1-24-input'
MIXED='0-4'
APPROVED={'x64':1536,'ARM64':1024}
def pinned(root):
    source=fresh.gate(root)
    assert not fresh.product.git('diff','--name-only',PIN,'HEAD','--',*PRODUCTION_PATHS)
    old=pgo.load(root/'previous-verdict/comparison.json')
    assert old['source']==source and old['status']=='PASS_EXPERIMENT' and old['decision']=='RETAIN_OR_REVIEW' and not old['errors']
    assert old['qualified_run']==fresh.RUN and old['native_runs']==fresh.RUNS
    assert tuple(old[k] for k in ('batch_invocations','signature_invocations','mixed_invocations','gui_invocations'))==(4248,1352,864,1440)
    for arch,a in old['architectures'].items():
        assert a['size_pass'] and a['gate_count']==15 and not a['benefit_batch'] and not a['eligible']
        assert a['product_delta_bytes']==APPROVED[arch]
        assert a['size']==dict(zip(('reference','candidate'),fresh.SIZES[arch]))
        for kind in ('product','harness'):
            assert a['hashes'][kind]=={'C':fresh.P1[arch][kind][1],'D':fresh.P2[arch][kind][1]}
        for group in ('batch','signature','mixed','gui'):
            for name,c in a[group].items():
                expected='REVIEW_CONTROL_BIAS' if arch==ARCH and (group,name) in (('batch',BATCH),('mixed',MIXED)) else 'PASS'
                assert c['status']==expected
                assert c['candidate_over_reference']<=1.05 and c['median_block_ratio']<=1.05
    return old

def batch_check(o,truth):
    assert o['outputs']==truth['files'] and o['inputs_unchanged'] is True
    assert o['worker_line']=='Batch workers: requested 1, started 1, input files 24'
    assert any(l.startswith('Batch summary:') for l in o['summary'])
    assert o['memory']['elapsed_seconds']>0

def native(root,out):
    assert os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    assert os.environ.get('RUNNER_ARCH','').upper()==ARCH
    old=pinned(root)
    folder=root/'qualified-ARM64'
    q,images,hashes=fresh.qualified(folder,root/'verdict',ARCH)
    assert old['architectures'][ARCH]['hashes']==hashes
    truth=perf.at.checked_prior(root/'prior-ARM64',ARCH)['cases'][BATCH]
    out.mkdir(parents=True)
    result={'status':'RUNNING','architecture':ARCH,'source':q['source'],'hashes':hashes,
            'qualified_run':fresh.RUN,'retained_run':PRIOR,'retained_verdict':pgo.fileinfo(root/'previous-verdict/comparison.json'),
            'count':COUNT,'host':platform.platform()}
    save(out/'control.json',result)
    work=out/'fixture';work.mkdir()
    short,expected,_,_=fixture(work)
    before=input_manifest(short);assert before==truth['inputs'] and len(before)==24
    exes=images['harness']
    def observe(label,dest):
        metrics={};start=time.perf_counter()
        exports,logs,status=batch.invoke(exes[label],short,dest,formats='JPG',workers=1,
            auto_repair=False,timeout=300,memory_metrics=metrics,private_limit=LIMIT)
        elapsed=time.perf_counter()-start
        files=photo_outputs(exports,expected)
        assert len(files)==96 and input_manifest(short)==before
        line=next(l for l in status.splitlines() if l.startswith('Batch workers: requested '))
        o={'seconds':elapsed,'outputs':files,'inputs_unchanged':True,'worker_line':line,
           'summary':[l for l in status.splitlines() if l.startswith(('Batch summary:','Batch stages','Legacy stages'))],
           'memory':metrics}
        batch_check(o,truth);return o
    z=perf.balanced(out/'batch',COUNT,observe)
    print('Final ARM64 batch '+json.dumps({k:z[k] for k in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread','invocations')}),flush=True)
    hold=folder/'holdout-input';before=q['corpora']['holdout']
    assert input_manifest(hold)==before
    def mixed_observe(label,dest):
        start=time.perf_counter()
        exports,logs,status=batch.invoke(exes[label],hold,dest,formats='*',workers=4,auto_repair=False,timeout=300)
        elapsed=time.perf_counter()-start
        assert input_manifest(hold)==before
        line=next(l for l in status.splitlines() if l.startswith('Batch workers: requested '))
        o={'seconds':elapsed,'outputs':input_manifest(exports),'worker_line':line,'inputs_unchanged':True}
        perf.mixed_check(o,q['harness']['holdout']['outputs'][MIXED],4);return o
    z=perf.balanced(out/'mixed',COUNT,mixed_observe)
    print('Final ARM64 mixed '+json.dumps({k:z[k] for k in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread','invocations')}),flush=True)
    assert fresh.qualified(folder,root/'verdict',ARCH)[2]==hashes and input_manifest(hold)==before
    result['status']='PASS_EXPERIMENT';save(out/'control.json',result)

def cross(root,out):
    old=pinned(root)
    replay=out.parent/'original-replay.json'
    fresh.cross(root,replay)
    assert pgo.load(replay)==old
    q,images,hashes=fresh.qualified(root/'qualified-ARM64',root/'verdict',ARCH)
    f=root/'final-ARM64';n=pgo.load(f/'control.json')
    assert n['status']=='PASS_EXPERIMENT' and n['source']==old['source'] and n['architecture']==ARCH
    assert n['qualified_run']==fresh.RUN and n['retained_run']==PRIOR and n['count']==COUNT
    assert n['retained_verdict']==pgo.fileinfo(root/'previous-verdict/comparison.json')
    assert n['hashes']==hashes==old['architectures'][ARCH]['hashes']
    truth=perf.at.checked_prior(root/'prior-ARM64',ARCH)['cases'][BATCH]
    b=perf.replay_balanced(pgo.load(f/'batch/timing.json'),COUNT,lambda o:batch_check(o,truth))
    m=perf.replay_balanced(pgo.load(f/'mixed/timing.json'),COUNT,lambda o:perf.mixed_check(o,q['harness']['holdout']['outputs'][MIXED],4))
    assert b['invocations']+m['invocations']==TOTAL
    result={'status':'PASS_EXPERIMENT','source':old['source'],'qualified_run':fresh.RUN,'native_runs':fresh.RUNS,
        'retained_run':PRIOR,'retained_invocations':7904,'new_invocations':TOTAL,
        'retained_verdict':n['retained_verdict'],'architectures':{},'errors':[],
        'size_policy':{'approved_delta_bytes':APPROVED,'absolute_cap_unchanged':True,'scope':'exact qualified Compact Registry PGO images only','user_approval':'2026-12-15'},
        'previous_ARM64_reviews':{'batch':old['architectures'][ARCH]['batch'][BATCH],'mixed':old['architectures'][ARCH]['mixed'][MIXED]}}
    for arch,prior in old['architectures'].items():
        a={**prior,'batch':dict(prior['batch']),'mixed':dict(prior['mixed'])}
        if arch==ARCH:
            a['batch'][BATCH]=b;a['mixed'][MIXED]=m
        cases=[c for group in ('batch','signature','mixed','gui') for c in a[group].values()]
        assert len(cases)==15
        a['speed_pass']=all(c['status']=='PASS' for c in cases)
        a['benefit_batch']=any(c['status']=='PASS' and c['candidate_over_reference']<=.95 and c['median_block_ratio']<=.95 for group in ('batch','mixed','gui') for c in a[group].values())
        a['size_exception_approved']=a['product_delta_bytes']==APPROVED[arch]
        assert a['size_pass'] and fresh.product.size_gate(a['size']['candidate'],arch)
        a['eligible']=a['speed_pass'] and a['size_pass'] and a['size_exception_approved']
        result['architectures'][arch]=a
    result['decision']='REGISTRY_ADOPTION_ELIGIBLE' if all(a['eligible'] for a in result['architectures'].values()) else 'RETAIN_OR_REVIEW'
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('P2.1c3c1 final ARM64 control cross '+json.dumps(result),flush=True)

def preflight():
    fresh.preflight()
    assert COUNT==16 and 2*4*(perf.BLOCKS+1)*COUNT==TOTAL

if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]).resolve(),Path(sys.argv[3]).resolve())
    else:
        p=argparse.ArgumentParser()
        for k in ('inputs','out'):p.add_argument('--'+k,type=Path,required=True)
        a=p.parse_args();preflight();native(a.inputs.resolve(),a.out.resolve())
