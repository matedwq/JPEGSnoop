"""P1.4b4g: fixed repeat of the sole Zen4 single-CD control review."""
import argparse,json,os,platform,sys,subprocess
from pathlib import Path
PIN='1fc64a3d21f75cec12126cd22ee748ff27ed9c93'
LANES=(1,2,3,4,5,6)
REPEATS=(1,2)
def exact(cpu):
    return 'AuthenticAMD' in cpu and 'Family 25 Model 17 ' in cpu
def probe(out,lane):
    cpu=platform.processor()
    p={'lane':lane,'processor':cpu,'runner':os.environ.get('RUNNER_NAME',''),
       'image':os.environ.get('ImageVersion',''),'target':exact(cpu)}
    assert cpu and p['runner'] and lane in LANES
    out.mkdir(parents=True,exist_ok=True)
    (out/'cpu-probe.json').write_text(json.dumps(p,indent=2),encoding='utf-8')
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as f:f.write('target='+str(p['target']).lower()+'\n')
    print('Control repeat CPU '+json.dumps(p),flush=True)
def preflight():
    cache.preflight()
    assert exact('AMD64 Family 25 Model 17 Stepping 1, AuthenticAMD')
    assert not exact('AMD64 Family 25 Model 1 Stepping 1, AuthenticAMD')
    assert not exact('Intel64 Family 6 Model 207 Stepping 2, GenuineIntel')
    assert len(REPEATS)*36==72
def native(base,out,lane):
    root=base.resolve();out=out.resolve();cur=Path(__file__).resolve().parents[1]
    p=matched.load(out/'cpu-probe.json')
    assert p['target'] and p['lane']==lane and p['processor']==platform.processor()
    assert trial.git(cur,'diff','--name-only',PIN,'HEAD','--',*__import__('P11DependencyBaseline').PRODUCTION_PATHS)==b''
    trial.gate(root,cur)
    old=(root/trial.FILE).read_bytes();new=(cur/trial.FILE).read_bytes()
    src=root/cache.SOURCE;raw=src.read_bytes();candidate=cache.patch(raw)
    builds={};exes={}
    try:
        (root/trial.FILE).write_bytes(trial.v145(new))
        for label in ('CD' if lane%2 else 'DC'):
            src.write_bytes(candidate if label=='D' else raw)
            folder=out/('plain-'+label);folder.mkdir()
            identity=trial.toolset(root,'Release',folder,'v145')
            exe,evidence=trial.harness_build(root,'x64','Release','candidate',folder,out/'harness-release')
            dest=folder/'signature.bin'
            cp=subprocess.run([str(exe),'--signature-db',str(dest)],capture_output=True,timeout=300)
            assert cp.returncode==0 and sha(dest.read_bytes())==iso.SIG
            dest.unlink()
            exes[label]=exe
            builds[label]={'toolset':identity,'compiler':evidence,'sha256':sha(exe.read_bytes()),'source_sha256':sha(src.read_bytes())}
            save(out/'repeat-builds.json',builds)
        cache.same_commands(builds['C']['compiler'],builds['D']['compiler'])
    finally:
        (root/trial.FILE).write_bytes(old);src.write_bytes(raw)
        trial.gate(root,cur)
        assert src.read_bytes()==raw
    reports={}
    for rep in REPEATS:
        v=matched.unmodified(lambda:iso.measure(exes,'external','CD',out/'repeat'/str(rep)),'single')
        assert v['invocations']==36
        reports[str(rep)]=v['status']
    passed=all(v=='PASS' for v in reports.values())
    save(out/'repeat-summary.json',{'status':'PASS' if passed else 'REVIEW','invocations':72,'reports':reports})
    print('Control repeat native '+json.dumps({'probe':p,'reports':reports}),flush=True)
    assert passed
def cross(root,out):
    # Reuse the prior independent replay without modifying its decision.
    import P14SignatureCacheAmdCoverage as amd
    amd.cache=cache;amd.matched=matched;amd.iso=iso;amd.trial=trial;amd.save=save;amd.sha=sha
    prior_path=out.parent/'retained-amd.json'
    try:amd.cross(root,prior_path)
    except AssertionError:pass
    prior=matched.load(prior_path)
    pinned=matched.load(root/'prior-amd-cross'/'comparison.json')
    assert pinned==prior
    assert prior['status']=='REVIEW' and prior['fresh']==4860 and prior['exact_lanes']==1 and prior['amd_lanes']==5
    assert prior['errors']==['lane 2 timing review']
    assert prior['lanes']['2']['probe']['exact']
    reviews=[(lane,k,v['status']) for lane,x in prior['lanes'].items() for k,v in x.get('reports',{}).items() if not k.endswith('-AC') and v['status']!='PASS']
    assert reviews==[('2','single-CD','REVIEW_CONTROL_BIAS')]
    original=matched.load(root/'amd'/'p14b4f-amd-2'/'cache-builds.json')['plain']
    results={};observed=0;fresh=0;errors=[]
    for lane in LANES:
        folder=root/'repeat'/('p14b4g-control-'+str(lane))
        p=matched.load(folder/'cpu-probe.json')
        assert p['lane']==lane and p['runner'] and p['target']==exact(p['processor'])
        if not p['target']:
            assert not (folder/'repeat-summary.json').exists()
            results[str(lane)]={'probe':p,'status':'NON_TARGET'}
            continue
        observed+=1
        try:
            builds=matched.load(folder/'repeat-builds.json')
            cache.same_commands(builds['C']['compiler'],builds['D']['compiler'])
            for label in 'CD':
                assert builds[label]['source_sha256']==original[label]['source_sha256']
                assert builds[label]['toolset']['PlatformToolset']=='v145'
            summary=matched.load(folder/'repeat-summary.json')
            reports={}
            for rep in REPEATS:
                v=matched.load(folder/'repeat'/str(rep)/'timing.json')
                s=matched.unmodified(lambda:iso.replay_report(v,'external','CD'),'single')
                assert list(v['harnesses'].values())==[builds[label]['sha256'] for label in 'CD']
                assert v['invocations']==36
                reports[str(rep)]={k:s[k] for k in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread')}
            assert summary['reports']=={k:v['status'] for k,v in reports.items()} and summary['invocations']==72
            fresh+=72
            good=all(v['status']=='PASS' for v in reports.values())
            assert summary['status']==('PASS' if good else 'REVIEW')
            results[str(lane)]={'probe':p,'status':summary['status'],'reports':reports}
            if not good:errors.append('lane '+str(lane)+' timing review')
        except Exception:
            import traceback
            errors.append('lane '+str(lane)+' invalid evidence')
            results[str(lane)]={'probe':p,'status':'FAIL','error':traceback.format_exc()}
    status='REVIEW' if errors else 'PASS' if observed else 'BLOCKED_NO_EXACT_CPU'
    report={'status':status,'qualification':'TRIAL_ONLY','retained_amd':4860,'retained_intel':1944,
            'retained_review':prior['lanes']['2']['reports']['single-CD'],
            'target_lanes':observed,'fresh':fresh,'lanes':results,'errors':errors}
    save(out,report);print('Control repeat cross '+json.dumps(report),flush=True)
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
