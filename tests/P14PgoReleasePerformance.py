"""P1.4c3d2: time the exact fresh Release PGO/LTCG pairs, no rebuild.
Retain all historical timing gates and the qualified per-architecture GUI schedule.
"""
import argparse,json,sys,time
from pathlib import Path
from unittest.mock import patch
import P14PgoPerformance as perf
import P14PgoGuiTiming as gui
import P14PgoPipeline as pgo
from P13NetworkPEDiagnosis import save
ROOT=Path(__file__).resolve().parents[1]
RUN=49323085681
RUNS={'x64':RUN,'ARM64':RUN}
COUNTS={'x64':4,'ARM64':16}
PACKAGES={'x64':{'bytes':4528128,'sha256':'105116fa16fbecf68c2ba8386866bf064569a2b268c5b23fef32207481f5a3a9'},
          'ARM64':{'bytes':5159936,'sha256':'b6cbae7dd8a1d6414b35864b313fb46a0ffab09aaf0c26cb1aadbd4e6caaca9a'}}
FALLBACK={'x64':{'bytes':4591616,'sha256':'8733459462305e7f3be85cd4e91808e70ffd0ce83315760344a1ab70ef59af74'},
          'ARM64':{'bytes':5405184,'sha256':'0f54382714cc0039d19ae5f4eb512f3183c9d8f317f151b397157a9612b4de33'}}
GUI_TOTAL=1440

def qualified(folder,verdict,arch):
    q,images,hashes=perf.qualified(folder,verdict,arch,'fresh-pipelines.json')
    full=pgo.load(verdict/'fresh-pipelines.json')
    v=pgo.load(verdict/'comparison.json')
    assert full['fresh_both'] and full['retained_ARM64_run'] is None
    assert v['status']=='PASS_BUILD_TRIAL' and v['decision']=='FRESH_TIMING_REQUIRED' and not v['errors']
    assert v['source']==q['source']==full['source'] and v['admission_run']==49290371732
    assert set(v['architectures'])==set(RUNS)
    row=v['architectures'][arch];r=pgo.load(folder/'release-build.json')
    assert row['fresh_pipeline']==full['architectures'][arch] and row['size']==q['size']
    assert row['package']==PACKAGES[arch] and row['fallback']==FALLBACK[arch]
    assert r['status']=='PASS_BUILD_TRIAL' and r['architecture']==arch and r['mode']=='PGO'
    assert r['source']==q['source'] and r['admission']==v['admission'] and r['admission_run']==v['admission_run']
    assert r['file']==row['package']==pgo.fileinfo(images['product']['D'])
    assert r['proof']=={'pipeline':pgo.fileinfo(folder/'product'/'pipeline.json'),'profile_usage':q['product']['profile_usage']}
    f=folder/'release'/r['name']
    assert list(f.parent.iterdir())==[f] and pgo.fileinfo(f)==r['file']
    assert pgo.machine(f)==pgo.MACHINE[arch]
    return q,images,hashes

def gui_runner(q,images,out,arch):
    truth=q['product']['training']['w128-n128']
    with patch.object(pgo,'batch_observer',gui.fast_observer):
        for w in perf.GUI_MODES:
            def observe(label,dest):
                start=time.perf_counter()
                evidence=pgo.product_work(images['product'][label],ROOT,dest,w,128)
                wall=time.perf_counter()-start
                detail=pgo.load(dest/'gui-evidence.json')['stress_batch_'+str(w)]
                obs=pgo.load(dest/'batch-observation.json')
                assert obs['status']=='PASS' and obs['sampling']=='completion-poll-only'
                assert obs['final_exports']==evidence['exports'] and obs['final_reports']==detail['logs']
                o={'seconds':detail['observed_completion_seconds'],'wall_seconds':wall,'evidence':evidence,
                   'poll_seconds':obs['poll_seconds'],'setup':obs['setup'],'completion':obs['completion'],
                   'final_process_exit':obs['final_process_exit'],'final_report_count':len(obs['final_reports']),
                   'final_export_count':len(obs['final_exports'])}
                gui.check(o,truth,w);return o
            z=perf.balanced(out/'gui'/str(w),COUNTS[arch],observe)
            print('Fresh PGO GUI '+json.dumps({'arch':arch,'workers':w,'ratio':z['candidate_over_reference'],
                 'block_ratio':z['median_block_ratio'],'spread':z['same_binary_median_spread'],
                 'status':z['status'],'invocations':z['invocations']}),flush=True)

def gui_replay(s,q,w,arch):
    return perf.replay_balanced(s,COUNTS[arch],lambda o:gui.check(o,q['product']['training']['w128-n128'],w))

def preflight():
    gui.preflight()
    assert COUNTS=={'x64':4,'ARM64':16}
    assert sum(len(perf.GUI_MODES)*4*(perf.BLOCKS+1)*n for n in COUNTS.values())==GUI_TOTAL
    assert 4248+1352+864+GUI_TOTAL==7904
    print('Fresh Release PGO timing preflight PASS',flush=True)

def cross(root,out):
    raw=out.parent/'timing-replay.json'
    perf.cross(root,raw,qualification=qualified,runs=RUNS,gui_replay=gui_replay,gui_total=GUI_TOTAL)
    result=pgo.load(raw)
    assert result['status']=='PASS_EXPERIMENT' and not result['errors']
    assert result['batch_invocations']+result['signature_invocations']+result['mixed_invocations']+result['gui_invocations']==7904
    result['qualified_run']=RUN
    result['build_verdict']=pgo.fileinfo(root/'verdict'/'comparison.json')
    result['fresh_pipeline_verdict']=pgo.fileinfo(root/'verdict'/'fresh-pipelines.json')
    result['gui_counts']=COUNTS
    for arch in RUNS:
        q,images,hashes=qualified(root/('qualified-'+arch),root/'verdict',arch)
        result['architectures'][arch]['hashes']=hashes
        result['architectures'][arch]['package']=PACKAGES[arch]
    result['decision']='ADOPTION_TRIAL_ELIGIBLE' if all(a['eligible'] for a in result['architectures'].values()) else 'RETAIN_OR_REVIEW'
    save(out,result)
    print('Fresh Release PGO timing cross '+json.dumps(result),flush=True)

if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        a=argparse.ArgumentParser()
        for k in ('qualified','verdict','prior','out'):a.add_argument('--'+k,type=Path,required=True)
        a.add_argument('--arch',choices=tuple(RUNS),required=True)
        v=a.parse_args()
        perf.native(v.qualified.resolve(),v.verdict.resolve(),v.prior.resolve(),v.out,v.arch,
                    qualification=qualified,runs=RUNS,gui_runner=gui_runner)
