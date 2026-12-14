"""P1.4c3c2: final predeclared ARM64 control, no selective timing retries."""
import argparse,json,sys,traceback
from pathlib import Path
from unittest.mock import patch
import P14PgoGuiTiming as gui
import P14PgoPerformance as perf
import P14PgoPipeline as pgo
from P13NetworkPEDiagnosis import save
ROOT=Path(__file__).resolve().parents[1]
COUNT=16
PRIOR=49286275295
def load(p):return pgo.load(p)
def pinned(folder,source):
    q=load(folder/'comparison.json')
    assert q['status']=='PASS_EXPERIMENT' and q['decision']=='RETAIN_OR_REVIEW' and not q['errors']
    assert q['source']==source and q['retained_run']==49274128671
    assert q['retained_invocations']==6608 and q['new_gui_invocations']==576
    assert q['architectures']['x64']['eligible'] and not q['architectures']['ARM64']['eligible']
    assert q['architectures']['ARM64']['gui']['1']['status']=='PASS'
    assert q['architectures']['ARM64']['gui']['128']['status']=='REVIEW_CONTROL_BIAS'
    return q
def native(folder,verdict,prior,previous,out):
    source=pgo.gate(ROOT)
    old=pinned(previous,source)
    assert gui.COUNT==4
    # Fixed 16 complete, independent sessions per observation; both modes.
    # No early stopping, rejection of outliers, or change to the clock.
    with patch.object(gui,'COUNT',COUNT):
        gui.native(folder,verdict,prior,out,'ARM64')
    n=load(out/'gui-control.json')
    n['previous_gui_run']=PRIOR
    n['previous_gui_verdict']=pgo.fileinfo(previous/'comparison.json')
    save(out/'gui-control.json',n)
def cross(root,out):
    source=pgo.gate(ROOT)
    old=pinned(root/'previous-verdict',source)
    # Replay all 7184 previous observations including the two REVIEW results.
    # Original scripts are unchanged and COUNT remains four in their replay.
    replay=out.parent/'replayed-gui-control.json'
    gui.cross(root,replay)
    assert load(replay)==old
    result={'status':'REVIEW','source':source,'previous_gui_run':PRIOR,
            'retained_invocations':7184,'new_gui_invocations':0,
            'architectures':{'x64':old['architectures']['x64']},'errors':[]}
    try:
        q,images,hashes=perf.qualified(root/'qualified-ARM64',root/'verdict','ARM64')
        f=root/'final-ARM64';n=load(f/'gui-control.json')
        assert n['status']=='PASS_EXPERIMENT' and n['source']==source and n['architecture']=='ARM64'
        assert n['qualified_run']==perf.RUNS['ARM64'] and n['retained_run']==49274128671
        assert n['previous_gui_run']==PRIOR and n['previous_gui_verdict']==pgo.fileinfo(root/'previous-verdict'/'comparison.json')
        assert n['hashes']==hashes and n['count']==COUNT and n['poll_seconds']==gui.POLL
        a=old['architectures']['ARM64'];rows={}
        for w in perf.GUI_MODES:
            z=load(f/'gui'/str(w)/'timing.json')
            rows[str(w)]=perf.replay_balanced(z,COUNT,lambda o:gui.check(o,q['product']['training']['w128-n128'],w))
            result['new_gui_invocations']+=z['invocations']
        required=[c for key in ('batch','signature','mixed') for c in a[key].values()]+list(rows.values())
        speedpass=all(c['status']=='PASS' for c in required)
        sizepass=q['size_pass'] and a['size']==q['size'] and a['size_pass']
        benefit=any(c['status']=='PASS' and c['candidate_over_reference']<=.95 and c['median_block_ratio']<=.95
                    for c in list(a['batch'].values())+list(a['mixed'].values())+list(rows.values()))
        result['architectures']['ARM64']={**a,'previous_gui':a['gui'],'gui':rows,
            'speed_pass':speedpass,'benefit_batch':benefit,
            'eligible':sizepass and speedpass and (benefit or q['size']['candidate']<q['size']['reference'])}
    except Exception:result['errors'].append(traceback.format_exc())
    result['status']='PASS_EXPERIMENT' if not result['errors'] and result['new_gui_invocations']==1152 else 'REVIEW'
    if result['status']=='PASS_EXPERIMENT':
        result['decision']='INTEGRATION_TRIAL_ELIGIBLE' if result['architectures']['ARM64']['eligible'] else 'AMD64_ONLY_INTEGRATION_TRIAL_ELIGIBLE'
    else:result['decision']='RETAIN_OR_REVIEW'
    result['fallback']={'x64':'PGO integration trial' if result['status']=='PASS_EXPERIMENT' else 'retain pending evidence',
                        'ARM64':'PGO integration trial' if result['decision']=='INTEGRATION_TRIAL_ELIGIBLE' else 'retain qualified LTCG'}
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('PGO ARM64 final control cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS_EXPERIMENT'
def preflight():
    gui.preflight()
    assert COUNT==16 and gui.COUNT==4 and len(perf.GUI_MODES)*4*(perf.BLOCKS+1)*COUNT==1152
    print('ARM64 fixed final control preflight PASS',flush=True)
if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser()
        for k in ('qualified','verdict','prior','previous','out'):p.add_argument('--'+k,type=Path,required=True)
        a=p.parse_args();native(a.qualified.resolve(),a.verdict.resolve(),a.prior.resolve(),a.previous.resolve(),a.out.resolve())
