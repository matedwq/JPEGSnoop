"""P2.1c3b2a: repeat only failed AMD64 native lane; retain exact ARM64.
No change to production, profile pipeline, corpus, timeout or acceptance gate.
"""
import json,sys
from pathlib import Path
import P21RegistryCompactPGO as compact
import P14PgoPipeline as pgo
from P13NetworkPEDiagnosis import save
from P11DependencyBaseline import PRODUCTION_PATHS
PREVIOUS_RUN=49482378211
PREVIOUS_COMMIT='4fdbf4e57a39dae5e3806b502a87211ebb45e457'
FAILURE={'bytes':214593,'sha256':'01c04f650672523037e68292416146575989ab202d2e877fbf08adc74918f964'}
ARM_REPORT={'bytes':376002,'sha256':'43716c39b494c4fcbb9f496cbfdc120475b8c40e7f1907a94c154968054c2d44'}
PREVIOUS={'bytes':3609,'sha256':'8e5ddd49b3dac05695e2542a1edbacee4ed29d07f52b19ba9e1a32e1ed336a90'}
def cross(root,out):
    assert not compact.product.git('diff','--name-only',PREVIOUS_COMMIT,'HEAD','--',*PRODUCTION_PATHS)
    source=compact.gate(root/'settings',root/'verdict')
    f=root/'previous'/'comparison.json'
    assert pgo.fileinfo(f)==PREVIOUS
    old=pgo.load(f)
    assert old['source']==source and old['status']=='REVIEW' and old['decision']=='RETAIN_OR_REVIEW'
    assert set(old['architectures'])=={'ARM64'} and len(old['errors'])==1 and old['errors'][0].startswith('x64 ')
    failed=root/'failed-x64'
    f=failed/'product/training/w128-n128/batch-observation.json'
    assert pgo.fileinfo(f)==FAILURE
    q=pgo.load(f)
    assert q['status']=='TIMEOUT' and q['diagnostic_limit_seconds']==600
    last=q['samples'][-1]
    assert len(last['reports'])==128 and len(last['exports'])==256 and last['process_exit'] is None
    assert any('Batch 0/128' in w['title'] for w in last['windows'])
    assert pgo.load(failed/'pgo.json')['status']=='RUNNING'
    arm=root/'ARM64'
    assert pgo.fileinfo(arm/'pgo.json')==ARM_REPORT
    q=pgo.load(arm/'pgo.json')
    assert q['status']=='PASS_EXPERIMENT' and q['source']==source and q['architecture']=='ARM64'
    for kind in ('product','harness'):
        for mode in ('reference','optimized'):
            exe=list((arm/kind/mode).glob('*.exe'));assert len(exe)==1
            assert pgo.fileinfo(exe[0])==old['architectures']['ARM64']['images'][kind][mode]
    # Execute unchanged, complete qualification against both native artifacts.
    replay=out.parent/'full-replay.json'
    compact.cross(root,replay)
    result=pgo.load(replay)
    assert result['architectures']['ARM64']==old['architectures']['ARM64']
    assert result['status']=='PASS_EXPERIMENT' and not result['errors']
    result['fresh_both']=False
    result['retained_ARM64_run']=PREVIOUS_RUN
    result['retained_ARM64_artifact']=16853395653
    result['retained_ARM64_report']=ARM_REPORT
    result['previous_cross']=PREVIOUS
    result['previous_failed_observation']=FAILURE
    result['fresh_native_architectures']=['x64']
    save(out,result)
    print('P2.1c3b2a compact PGO retry cross '+json.dumps(result),flush=True)
if __name__=='__main__':
    assert len(sys.argv)==4 and sys.argv[1]=='--cross'
    cross(Path(sys.argv[2]).resolve(),Path(sys.argv[3]))
