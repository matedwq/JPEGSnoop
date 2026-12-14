"""P1.4c3c1: lower-jitter real GUI timing on pinned PGO and LTCG images."""
import argparse,json,math,platform,sys,time,traceback
from pathlib import Path
from unittest.mock import patch
import P14PgoPerformance as perf
import P14PgoPipeline as pgo
from P13NetworkPEDiagnosis import save
ROOT=Path(__file__).resolve().parents[1]
COUNT=4
POLL=.010
PRIOR_RUN=49274128671
def load(p):return pgo.load(p)
def poll_until(predicate,desc,seconds,clock=time.perf_counter,sleep=time.sleep):
    start=clock();polls=0
    while clock()-start<seconds:
        polls+=1
        value=predicate()
        if value:return value,clock()-start,polls
        sleep(POLL)
    raise AssertionError('timeout: '+desc)
def fast_observer(gui,proc,work,out,original_wait):
    # No filesystem sampling, hashing, screenshots or log writes in the
    # measured wait loop. Preserve the original completion predicate.
    state={}
    def wait(predicate,desc,seconds=25):
        if desc not in ('real Batch setup closed','real Batch completion notice'):
            return original_wait(predicate,desc,seconds)
        key='setup' if desc=='real Batch setup closed' else 'completion'
        assert key not in state
        try:
            value,elapsed,polls=poll_until(predicate,desc,seconds)
            state[key]={'seconds':elapsed,'polls':polls}
            if key=='completion':
                assert 'setup' in state
                save(out/'batch-observation.json',{'status':'PASS','sampling':'completion-poll-only',
                    'poll_seconds':POLL,'limits':{'setup':30,'completion':seconds},**state})
            return value
        except Exception as exc:
            save(out/'batch-observation.json',{'status':'FAIL','sampling':'completion-poll-only',
                'poll_seconds':POLL,'failed_wait':desc,'error':repr(exc),**state})
            raise
    return wait
def check(o,truth,w):
    perf.gui_check(o,truth,w)
    assert o['poll_seconds']==POLL and o['final_process_exit']==0
    assert o['final_report_count']==128 and o['final_export_count']==256
    for key in ('setup','completion'):
        a=o[key]
        assert math.isfinite(a['seconds']) and a['seconds']>=0
        assert isinstance(a['polls'],int) and a['polls']>=1
    assert o['setup']['seconds']+o['completion']['seconds']<=o['seconds']+.00001
def pinned_old(folder,source):
    q=load(folder/'comparison.json')
    assert q['status']=='PASS_EXPERIMENT' and q['decision']=='RETAIN_OR_REVIEW' and not q['errors'] and q['source']==source
    assert (q['batch_invocations'],q['signature_invocations'],q['mixed_invocations'],q['gui_invocations'])==(4248,1352,864,144)
    for arch,w in (('x64','1'),('ARM64','128')):
        a=q['architectures'][arch]
        assert a['size_pass'] and not a['eligible']
        assert a['gui'][w]['status']=='REVIEW_CONTROL_BIAS'
        assert all(c['status']=='PASS' for key in ('batch','signature','mixed') for c in a[key].values())
    return q
def native(folder,verdict,prior,out,arch):
    out=out.resolve();out.mkdir(parents=True)
    q,images,hashes=perf.qualified(folder,verdict,arch)
    old=pinned_old(prior,q['source'])
    result={'status':'RUNNING','source':q['source'],'architecture':arch,
            'qualified_run':perf.RUNS[arch],'retained_run':PRIOR_RUN,'hashes':hashes,
            'host':platform.platform(),'count':COUNT,'poll_seconds':POLL}
    save(out/'gui-control.json',result)
    truth=q['product']['training']['w128-n128']
    with patch.object(pgo,'batch_observer',fast_observer):
        for w in perf.GUI_MODES:
            def observe(label,dest):
                start=time.perf_counter()
                evidence=pgo.product_work(images['product'][label],ROOT,dest,w,128)
                wall=time.perf_counter()-start
                detail=load(dest/'gui-evidence.json')['stress_batch_'+str(w)]
                obs=load(dest/'batch-observation.json')
                assert obs['status']=='PASS' and obs['sampling']=='completion-poll-only'
                assert obs['final_exports']==evidence['exports'] and obs['final_reports']==detail['logs']
                o={'seconds':detail['observed_completion_seconds'],'wall_seconds':wall,'evidence':evidence,
                   'poll_seconds':obs['poll_seconds'],'setup':obs['setup'],'completion':obs['completion'],
                   'final_process_exit':obs['final_process_exit'],'final_report_count':len(obs['final_reports']),
                   'final_export_count':len(obs['final_exports'])}
                check(o,truth,w);return o
            z=perf.balanced(out/'gui'/str(w),COUNT,observe)
            print('PGO GUI control '+json.dumps({'workers':w,'ratio':z['candidate_over_reference'],
                'block_ratio':z['median_block_ratio'],'spread':z['same_binary_median_spread'],
                'status':z['status'],'invocations':z['invocations']}),flush=True)
    assert perf.qualified(folder,verdict,arch)[2]==hashes
    result['status']='PASS_EXPERIMENT';save(out/'gui-control.json',result)
def cross(root,out):
    source=pgo.gate(ROOT);prior=pinned_old(root/'old-verdict',source)
    # Recompute every original timing gate from original raw observations.
    replay=out.parent/'replayed-original.json'
    perf.cross(root,replay)
    assert load(replay)==prior
    result={'status':'REVIEW','source':source,'retained_run':PRIOR_RUN,'retained_original':prior,
            'retained_invocations':6608,'new_gui_invocations':0,'architectures':{},'errors':[]}
    for arch in ('x64','ARM64'):
        try:
            q,images,hashes=perf.qualified(root/('qualified-'+arch),root/'verdict',arch)
            f=root/('new-'+arch);n=load(f/'gui-control.json')
            assert n['status']=='PASS_EXPERIMENT' and n['source']==source and n['architecture']==arch
            assert n['qualified_run']==perf.RUNS[arch] and n['retained_run']==PRIOR_RUN and n['hashes']==hashes
            assert n['count']==COUNT and n['poll_seconds']==POLL
            old=prior['architectures'][arch]
            gui={}
            for w in perf.GUI_MODES:
                z=load(f/'gui'/str(w)/'timing.json')
                gui[str(w)]=perf.replay_balanced(z,COUNT,lambda o:check(o,q['product']['training']['w128-n128'],w))
                result['new_gui_invocations']+=z['invocations']
            required=[c for key in ('batch','signature','mixed') for c in old[key].values()]+list(gui.values())
            speedpass=all(c['status']=='PASS' for c in required)
            sizepass=q['size_pass'] and old['size']==q['size'] and old['size_pass']
            benefit=any(c['status']=='PASS' and c['candidate_over_reference']<=.95 and c['median_block_ratio']<=.95
                        for c in list(old['batch'].values())+list(old['mixed'].values())+list(gui.values()))
            result['architectures'][arch]={'size':q['size'],'size_pass':sizepass,'batch':old['batch'],
                'signature':old['signature'],'mixed':old['mixed'],'original_gui':old['gui'],'gui':gui,
                'speed_pass':speedpass,'benefit_batch':benefit,
                'eligible':sizepass and speedpass and (benefit or q['size']['candidate']<q['size']['reference'])}
        except Exception:result['errors'].append(arch+' '+traceback.format_exc())
    result['status']='PASS_EXPERIMENT' if not result['errors'] and result['new_gui_invocations']==576 else 'REVIEW'
    result['decision']='INTEGRATION_TRIAL_ELIGIBLE' if result['status']=='PASS_EXPERIMENT' and all(v['eligible'] for v in result['architectures'].values()) else 'RETAIN_OR_REVIEW'
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('PGO GUI control cross '+json.dumps({k:v for k,v in result.items() if k!='retained_original'}),flush=True)
    assert result['status']=='PASS_EXPERIMENT'
def preflight():
    perf.base_preflight();perf.xt.preflight();perf.at.preflight();pgo.preflight()
    assert COUNT==4 and 2*len(perf.GUI_MODES)*4*(perf.BLOCKS+1)*COUNT==576
    now=[0.]
    def clock():return now[0]
    def sleep(seconds):now[0]+=seconds
    value,elapsed,polls=poll_until(lambda:42 if now[0]>=.03 else None,'synthetic',1,clock,sleep)
    assert value==42 and polls==4 and abs(elapsed-.03)<1e-8
    try:poll_until(lambda:None,'synthetic timeout',.05,clock,sleep)
    except AssertionError as e:assert 'synthetic timeout' in str(e)
    else:raise AssertionError('Missing completion accepted')
    print('PGO GUI low-jitter preflight PASS',flush=True)
if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser()
        for k in ('qualified','verdict','prior','out'):p.add_argument('--'+k,type=Path,required=True)
        p.add_argument('--arch',choices=('x64','ARM64'),required=True)
        a=p.parse_args();native(a.qualified.resolve(),a.verdict.resolve(),a.prior.resolve(),a.out,a.arch)
