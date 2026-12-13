"""P1.4b4f: broaden AMD coverage without waiving original target CPU gate."""
import argparse,json,os,platform,sys
from pathlib import Path
PIN='febdc9d3f3eae9861733c1e2e00a0b5563ed782d'
VARIANTS='10f88988e48d65c877f642c1d9303a65aa8c4d93473d9bf4980be35899ccfc75'
LANES=(1,2,3,4,5,6)
def target(cpu):
    return 'AuthenticAMD' in cpu
def exact(cpu):
    return target(cpu) and 'Family 25 Model 17 ' in cpu
def probe(out,lane):
    cpu=platform.processor()
    assert cpu and lane in LANES
    report={'lane':lane,'processor':cpu,'runner':os.environ.get('RUNNER_NAME',''),
            'image':os.environ.get('ImageVersion',''),'target':target(cpu),'exact':exact(cpu)}
    assert report['runner']
    out.mkdir(parents=True,exist_ok=True)
    (out/'cpu-probe.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as f:
        f.write('target='+str(report['target']).lower()+'\n')
    print('CPU probe '+json.dumps(report),flush=True)
def preflight():
    cache.preflight()
    assert target('AMD64 Family 25 Model 17 Stepping 1, AuthenticAMD')
    assert target('AMD64 Family 26 Model 2 Stepping 1, AuthenticAMD')
    assert target('AMD64 Family 25 Model 1 Stepping 1, AuthenticAMD')
    assert exact('AMD64 Family 25 Model 17 Stepping 1, AuthenticAMD')
    assert not exact('AMD64 Family 25 Model 1 Stepping 1, AuthenticAMD')
    assert not exact('AMD64 Family 26 Model 2 Stepping 1, AuthenticAMD')
    assert not target('Intel64 Family 6 Model 207 Stepping 2, GenuineIntel')
    print('AMD coverage selection preflight PASS',flush=True)
def native(base,out,lane):
    p=matched.load(out/'cpu-probe.json')
    assert p['target'] and p['lane']==lane and p['processor']==platform.processor()
    cur=Path(__file__).resolve().parents[1]
    assert trial.git(cur,'diff','--name-only',PIN,'HEAD','--',*__import__('P11DependencyBaseline').PRODUCTION_PATHS)==b''
    cache.native(base,out,lane)
def cross(root,out):
    # Replay the two complete Intel lanes, including their retained coverage failure.
    prior_path=out.parent/'retained-cache.json'
    try:cache.cross(root,prior_path)
    except AssertionError:pass
    prior=matched.load(prior_path)
    assert prior['status']=='REVIEW' and prior['qualification']=='TRIAL_ONLY'
    assert prior['zen4_observed'] is False and prior['fresh']==1944
    assert set(prior['lanes'])=={'1','2'}
    for v in prior['lanes'].values():
        assert v['variants_sha256']==VARIANTS and v['queries']==cache.QUERY_COUNT
        assert all(s['status']=='PASS' for k,s in v['reports'].items() if not k.endswith('-AC'))
    pinned=matched.load(root/'opt-1'/'cache-builds.json')
    pinned2=matched.load(root/'opt-2'/'cache-builds.json')
    for kind in pinned:
        for label in pinned[kind]:
            assert pinned[kind][label]['source_sha256']==pinned2[kind][label]['source_sha256']
    # Retain and independently check the preceding blocked CPU probes.
    blocked=matched.load(root/'blocked-zen4'/'comparison.json')
    assert blocked['status']=='BLOCKED_NO_TARGET_CPU' and blocked['target_lanes']==0 and blocked['fresh']==0 and not blocked['errors']
    assert set(blocked['lanes'])=={'1','2','3','4'}
    for lane in (1,2,3,4):
        p=matched.load(root/'zen4'/('p14b4e-zen4-'+str(lane))/'cpu-probe.json')
        assert p['lane']==lane and not p['target'] and not exact(p['processor'])
        assert blocked['lanes'][str(lane)]=={'probe':p,'status':'NON_TARGET'}
    result={};observed=0;exact_count=0;total=0;errors=[]
    for lane in LANES:
        folder=root/'amd'/('p14b4f-amd-'+str(lane))
        p=matched.load(folder/'cpu-probe.json')
        assert p['lane']==lane and p['runner'] and p['target']==target(p['processor']) and p['exact']==exact(p['processor'])
        if not p['target']:
            assert not (folder/'cache-summary.json').exists()
            result[str(lane)]={'probe':p,'status':'NON_TARGET'}
            continue
        observed+=1
        exact_count+=int(p['exact'])
        try:
            builds=matched.load(folder/'cache-builds.json');summary=matched.load(folder/'cache-summary.json')
            cache.same_commands(builds['plain']['C']['compiler'],builds['plain']['D']['compiler'])
            host=matched.load(folder/'cache-host.json')
            assert host['processor']==p['processor'] and host['runner']==p['runner'] and host['lane']==lane
            for kind in pinned:
                for label in pinned[kind]:
                    assert builds[kind][label]['source_sha256']==pinned[kind][label]['source_sha256']
            a=(folder/'variants-A.bin').read_bytes();d=(folder/'variants-D.bin').read_bytes()
            assert a==d and len(a)==cache.QUERY_COUNT and sha(a)==VARIANTS
            assert summary['variants_sha256']==VARIANTS and summary['queries']==cache.QUERY_COUNT
            reports={}
            for pair in cache.PAIRS:
                for kind in ('grouped','single'):
                    v=matched.load(folder/'cache'/kind/pair/'timing.json')
                    s=matched.unmodified(lambda:iso.replay_report(v,'external',pair),kind)
                    assert list(v['harnesses'].values())==[builds['plain'][label]['sha256'] for label in pair]
                    reports[kind+'-'+pair]={k:s[k] for k in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread')}
            assert summary['reports']=={k:v['status'] for k,v in reports.items()} and summary['invocations']==cache.TOTAL
            total+=cache.TOTAL
            good=all(v['status']=='PASS' for k,v in reports.items() if not k.endswith('-AC'))
            assert summary['status']==('PASS' if good else 'REVIEW')
            result[str(lane)]={'probe':p,'status':summary['status'],'reports':reports}
            if not good:errors.append('lane '+str(lane)+' timing review')
        except Exception as exc:
            import traceback
            errors.append('lane '+str(lane)+' incomplete or invalid evidence')
            result[str(lane)]={'probe':p,'status':'FAIL','error':traceback.format_exc()}
    status='REVIEW' if errors else 'PASS' if exact_count else 'BLOCKED_NO_EXACT_CPU'
    coverage='PASS' if observed and not errors else 'REVIEW' if errors else 'NO_AMD_CPU'
    report={'status':status,'qualification':'TRIAL_ONLY','amd_coverage':coverage,'amd_lanes':observed,'exact_lanes':exact_count,'fresh':total,
            'retained_blocked_probes':4,
            'retained_intel':1944,'variants_sha256':VARIANTS,'lanes':result,'errors':errors}
    save(out,report);print('AMD cache qualification '+json.dumps(report),flush=True)
    assert status=='PASS'
if __name__=='__main__':
    if '--probe' not in sys.argv:
        import P14SignatureCompareCacheTrial as cache
        import P14SignatureMatchedRequalification as matched
        import P14SignatureTimingIsolation as iso
        import P14StableCpp23Trial as trial
        from P13NetworkPEDiagnosis import save,sha
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser()
        p.add_argument('--base',type=Path)
        p.add_argument('--out',type=Path,required=True)
        p.add_argument('--lane',type=int,choices=LANES,required=True)
        p.add_argument('--probe',action='store_true')
        a=p.parse_args()
        if a.probe:probe(a.out,a.lane)
        else:
            assert a.base
            native(a.base,a.out,a.lane)
