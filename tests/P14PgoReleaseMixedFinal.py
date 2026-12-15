"""P1.4c3d3: final fixed AMD64 mixed timing control on the exact fresh images.
All three modes, no early stopping or outlier removal. If still REVIEW,
retain LTCG on AMD64; ARM64 already passed. No publication.
"""
import argparse,json,platform,sys,time,traceback
from pathlib import Path
import P14PgoReleasePerformance as fresh
import P14PgoPerformance as perf
import P14PgoPipeline as pgo
from P12HistoricalBaseline import input_manifest
from P13NetworkPEDiagnosis import save
import WindowsNativeBatchRegression as batch
ROOT=Path(__file__).resolve().parents[1]
PRIOR=49328418542
COUNT=16
TOTAL=1728
ARCH='x64'

def pinned(folder):
    q=pgo.load(folder/'comparison.json')
    assert q['status']=='PASS_EXPERIMENT' and q['decision']=='RETAIN_OR_REVIEW' and not q['errors']
    assert q['source']==pgo.gate(ROOT) and q['qualified_run']==fresh.RUN
    assert tuple(q[k] for k in ('batch_invocations','signature_invocations','mixed_invocations','gui_invocations'))==(4248,1352,864,1440)
    assert set(q['architectures'])==set(fresh.RUNS)
    a=q['architectures'][ARCH];b=q['architectures']['ARM64']
    assert a['size_pass'] and not a['eligible'] and b['eligible'] and b['speed_pass']
    assert {k:v['status'] for k,v in a['mixed'].items()}=={'0-1':'PASS','0-4':'REVIEW_CONTROL_BIAS','1-4':'REVIEW_CONTROL_BIAS'}
    assert all(v['status']=='PASS' for k in ('batch','signature','gui') for v in a[k].values())
    assert all(v['candidate_over_reference']<=1.05 and v['median_block_ratio']<=1.05 for v in a['mixed'].values())
    return q

def native(folder,verdict,previous,out):
    old=pinned(previous)
    q,images,hashes=fresh.qualified(folder,verdict,ARCH)
    assert old['architectures'][ARCH]['hashes']==hashes
    assert old['build_verdict']==pgo.fileinfo(verdict/'comparison.json')
    assert old['fresh_pipeline_verdict']==pgo.fileinfo(verdict/'fresh-pipelines.json')
    out.mkdir(parents=True)
    result={'status':'RUNNING','source':q['source'],'architecture':ARCH,'qualified_run':fresh.RUN,
            'retained_run':PRIOR,'retained_verdict':pgo.fileinfo(previous/'comparison.json'),
            'hashes':hashes,'count':COUNT,'host':platform.platform()}
    save(out/'mixed-control.json',result)
    hold=folder/'holdout-input';before=q['corpora']['holdout'];exes=images['harness']
    assert input_manifest(hold)==before
    for repair,workers in perf.MODES:
        name=f'{int(repair)}-{workers}';truth=q['harness']['holdout']['outputs'][name]
        def observe(label,dest):
            start=time.perf_counter()
            exports,logs,status=batch.invoke(exes[label],hold,dest,formats='*',workers=workers,auto_repair=repair,timeout=300)
            elapsed=time.perf_counter()-start
            assert input_manifest(hold)==before
            line=next(l for l in status.splitlines() if l.startswith('Batch workers: requested '))
            o={'seconds':elapsed,'outputs':input_manifest(exports),'worker_line':line,'inputs_unchanged':True}
            perf.mixed_check(o,truth,workers)
            return o
        z=perf.balanced(out/'mixed'/name,COUNT,observe)
        print('PGO final AMD64 mixed '+json.dumps({'mode':name,'ratio':z['candidate_over_reference'],
               'block_ratio':z['median_block_ratio'],'spread':z['same_binary_median_spread'],
               'status':z['status'],'invocations':z['invocations']}),flush=True)
    assert fresh.qualified(folder,verdict,ARCH)[2]==hashes and input_manifest(hold)==before
    result['status']='PASS_EXPERIMENT';save(out/'mixed-control.json',result)

def cross(root,out):
    old=pinned(root/'previous-verdict')
    # Replay the full prior 7904 launches, including both REVIEWs, unchanged.
    replay=out.parent/'replayed'/'comparison.json'
    replay.parent.mkdir(parents=True,exist_ok=True)
    fresh.cross(root,replay)
    assert pgo.load(replay)==old
    result={'status':'REVIEW','source':old['source'],'qualified_run':fresh.RUN,
            'retained_run':PRIOR,'retained_invocations':7904,'new_mixed_invocations':0,
            'retained_verdict':pgo.fileinfo(root/'previous-verdict'/'comparison.json'),
            'architectures':{'ARM64':old['architectures']['ARM64']},'errors':[]}
    try:
        q,images,hashes=fresh.qualified(root/'qualified-x64',root/'verdict',ARCH)
        f=root/'final-x64';n=pgo.load(f/'mixed-control.json');a=old['architectures'][ARCH]
        assert n['status']=='PASS_EXPERIMENT' and n['source']==old['source'] and n['architecture']==ARCH
        assert n['qualified_run']==fresh.RUN and n['retained_run']==PRIOR and n['retained_verdict']==result['retained_verdict']
        assert n['hashes']==hashes==a['hashes'] and n['count']==COUNT
        rows={}
        for repair,w in perf.MODES:
            name=f'{int(repair)}-{w}';z=pgo.load(f/'mixed'/name/'timing.json')
            rows[name]=perf.replay_balanced(z,COUNT,lambda o:perf.mixed_check(o,q['harness']['holdout']['outputs'][name],w))
            result['new_mixed_invocations']+=z['invocations']
        required=[c for k in ('batch','signature','gui') for c in a[k].values()]+list(rows.values())
        speedpass=all(c['status']=='PASS' for c in required)
        sizepass=q['size_pass'] and a['size']==q['size'] and a['size_pass']
        benefit=any(c['status']=='PASS' and c['candidate_over_reference']<=.95 and c['median_block_ratio']<=.95
                    for c in list(a['batch'].values())+list(a['gui'].values())+list(rows.values()))
        result['architectures'][ARCH]={**a,'previous_mixed':a['mixed'],'mixed':rows,
            'speed_pass':speedpass,'benefit_batch':benefit,
            'eligible':sizepass and speedpass and (benefit or q['size']['candidate']<q['size']['reference'])}
    except Exception:result['errors'].append(traceback.format_exc())
    result['status']='PASS_EXPERIMENT' if not result['errors'] and result['new_mixed_invocations']==TOTAL else 'REVIEW'
    if result['status']=='PASS_EXPERIMENT':
        result['decision']='ADOPTION_TRIAL_ELIGIBLE' if result['architectures'][ARCH]['eligible'] else 'ARM64_ONLY_ADOPTION_TRIAL_ELIGIBLE'
        result['selection']={'x64':'PGO' if result['architectures'][ARCH]['eligible'] else 'LTCG','ARM64':'PGO'}
    else:
        result['decision']='RETAIN_OR_REVIEW';result['selection']={}
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('PGO AMD64 final mixed cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS_EXPERIMENT'

def preflight():
    fresh.preflight()
    assert COUNT==16 and len(perf.MODES)*4*(perf.BLOCKS+1)*COUNT==TOTAL
    assert TOTAL+7904==9632
    print('AMD64 fixed final mixed control preflight PASS',flush=True)

if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        a=argparse.ArgumentParser()
        for k in ('qualified','verdict','previous','out'):a.add_argument('--'+k,type=Path,required=True)
        v=a.parse_args();native(v.qualified.resolve(),v.verdict.resolve(),v.previous.resolve(),v.out.resolve())
