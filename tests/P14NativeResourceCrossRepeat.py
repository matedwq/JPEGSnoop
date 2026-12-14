"""P1.4c1ca: preserve original experiment, repeat cross target with fixed 16-build aggregates."""
import argparse,json,math,sys,traceback
from pathlib import Path
import P14NativeResourceHostTarget as host
import P14NativeResourceTrial as resource
import P14NativeResourceIntegration as integration
from P12HistoricalTimingControl import BLOCKS,VERSIONS,plan,analyze
from P13NetworkPEDiagnosis import save
COUNT=16
LANE='x64-ARM64'
def cross(root,out):
    cur=Path(__file__).resolve().parents[1]
    source=resource.gate(cur);oracle=resource.expected(cur)
    out.parent.mkdir(parents=True,exist_ok=True)
    # Original report independently replayed from all three pinned native artifacts.
    assert host.COUNT==2
    host.cross(root/'retained',out.parent/'retained-replay.json')
    old=resource.load(out.parent/'retained-replay.json')
    pinned=resource.load(root/'original-cross'/'comparison.json')
    assert old==pinned
    assert old['status']=='PASS_EXPERIMENT' and old['decision']=='RETAIN_OR_REVIEW' and old['invocations']==216
    assert old['lanes']['x64-x64']['eligible'] and old['lanes']['ARM64-ARM64']['eligible']
    previous=old['lanes'][LANE]
    assert previous['timing']['status']=='REVIEW_CONTROL_BIAS' and previous['timing']['slowdown_gate_pass'] and not previous['eligible']
    result={'status':'REVIEW','source':source,'retained_invocations':216,'retained_resource_timings':144,'retained_timings':15056,'previous_cross_target':previous,'errors':[]}
    try:
        f=root/'fresh';q=resource.load(f/'host-target.json')
        assert q['status']=='PASS_EXPERIMENT' and q['source']==source and q['lane']==LANE
        assert (q['host'],q['target'])==('x64','ARM64') and q['assets']==resource.manifest(oracle)
        assert q['invocations']==36*COUNT
        a,b=q['builds'];assert a['label']=='reference' and b['label']=='candidate'
        integration.verify_build(a,b,'ARM64')
        assert a['tool'] is None and b['tool']==q['tool'] and q['tool']['pe']['machine']==0x8664
        for label in ('reference','candidate'):assert resource.actual(f/label/'assets')==oracle
        assert q['product_unchanged'] and len(q['blocks'])==BLOCKS
        n=0
        for i,rows in enumerate([q['warmup']]+q['blocks'],-1):
            assert [r['version'] for r in rows]==list(plan(i))
            for row in rows:
                t=row['subruns'];assert len(t)==COUNT and all(math.isfinite(x) and x>0 for x in t) and row['seconds']==sum(t)
                n+=len(t)
        assert n==576
        timing=analyze(q['blocks']);assert timing==q['timing']
        result['fresh_invocations']=n
        result['fresh_cross_target']={'host':'x64','target':'ARM64','host_machine':q['tool']['pe']['machine'],'product_machine':b['pe']['machine'],'product_bytes':b['pe']['bytes'],'timing':timing}
        assert timing['status']=='PASS' and timing['candidate_over_reference']<=.95 and timing['median_block_ratio']<=.95,('strict fresh timing review',timing)
        result['status']='PASS'
    except Exception:result['errors'].append(traceback.format_exc())
    result['decision']='ADOPTION_TRIAL_ELIGIBLE' if result['status']=='PASS' else 'RETAIN_OR_REVIEW'
    save(out,result)
    print('Resource cross target repeat '+json.dumps(result),flush=True)
    assert result['status']=='PASS'
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--capture-host':host.capture_host(Path(sys.argv[2]))
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--host-env',type=Path,required=True)
        a=p.parse_args();host.COUNT=COUNT;host.native(a.out,LANE,a.host_env)
