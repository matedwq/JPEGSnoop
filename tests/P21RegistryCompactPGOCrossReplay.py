"""P2.1c3b2b: retain both successful native lanes after HTTP 429.
Replay the original complete cross architecture oracle without rebuilding.
"""
import json,sys
from pathlib import Path
import P21RegistryCompactPGORetry as retry
import P14PgoPipeline as pgo
from P11DependencyBaseline import PRODUCTION_PATHS
from P13NetworkPEDiagnosis import save

AMD_RUN=49486143881
AMD_COMMIT='8715ca2114a87f1324430917e1c14a22cb8fe042'
AMD_REPORT={'bytes':378973,'sha256':'7b60ebca5a4749a223c61e60addf9823fb1e932f2ac7b5da30390d6ea75341b9'}
AMD_OBSERVATION={'bytes':124148,'sha256':'e277869646f0449885b2dec3c33da739ca02410dfac19a5cded0e578ccf959fb'}
AMD_IMAGES={
    'product':{
        'reference':{'bytes':4596224,'sha256':'87a00984f17555561b83192b3fc2f61dc7b60b20110b3be4279eab3e7e57d7a9'},
        'optimized':{'bytes':4529664,'sha256':'ab1c1ab5e1210ada7b4a459fa258746a452b3b5f7d7554554b3bd982918d5806'}},
    'harness':{
        'reference':{'bytes':4769280,'sha256':'c9370880debf7dba645578c7fbac2289cbeaecec1df3eb61949286bbe4887c78'},
        'optimized':{'bytes':4706304,'sha256':'e9ac1a6566d848649d7ac7cd77d6f2496a89bd1cf5011953f55119a2b2ff032d'}}}

def cross(root,out):
    assert not retry.compact.product.git('diff','--name-only',AMD_COMMIT,'HEAD','--',*PRODUCTION_PATHS)
    amd=root/'x64'
    assert pgo.fileinfo(amd/'pgo.json')==AMD_REPORT
    q=pgo.load(amd/'pgo.json')
    assert q['status']=='PASS_EXPERIMENT' and q['architecture']=='x64'
    assert q['source']==retry.compact.gate(root/'settings',root/'verdict')
    for kind,images in AMD_IMAGES.items():
        for mode,info in images.items():
            exe=list((amd/kind/mode).glob('*.exe'))
            assert len(exe)==1 and pgo.fileinfo(exe[0])==info
    f=amd/'product/training/w128-n128/batch-observation.json'
    assert pgo.fileinfo(f)==AMD_OBSERVATION
    o=pgo.load(f)
    assert o['status']=='PASS' and o['diagnostic_limit_seconds']==600
    assert len(o['samples'][-1]['reports'])==128 and len(o['samples'][-1]['exports'])==256
    # The original retry validates the failed observation, retained ARM64
    # provenance and full unmodified cross oracle on BOTH native artifacts.
    replay=out.parent/'retry-replay.json'
    retry.cross(root,replay)
    result=pgo.load(replay)
    assert result['status']=='PASS_EXPERIMENT' and not result['errors']
    assert result['architectures']['x64']['images']==AMD_IMAGES
    result['retained_x64_run']=AMD_RUN
    result['retained_x64_artifact']=16854117928
    result['retained_x64_report']=AMD_REPORT
    result['retained_x64_observation']=AMD_OBSERVATION
    result['fresh_native_architectures']=[]
    result['native_runs']={'x64':AMD_RUN,'ARM64':retry.PREVIOUS_RUN}
    save(out,result)
    print('P2.1c3b2b compact PGO cross replay '+json.dumps(result),flush=True)

if __name__=='__main__':
    assert len(sys.argv)==4 and sys.argv[1]=='--cross'
    cross(Path(sys.argv[2]).resolve(),Path(sys.argv[3]))
