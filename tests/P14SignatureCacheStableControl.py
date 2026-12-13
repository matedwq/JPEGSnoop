"""P1.4b4h: fixed longer, affinity-controlled single and grouped timing."""
import argparse,json,os,platform,sys,subprocess
from pathlib import Path
PIN='5bc68ffe163edc76c96ddb77061c806ccd1bafb3'
LANES=(1,2,3,4,5,6)
SCHEDULE={'single':(32,1),'grouped':(16,8)}
TOTAL=sum(4*(blocks+1)*count for blocks,count in SCHEDULE.values())
def order(lane):
    return ('single','grouped') if lane%2 else ('grouped','single')
def sized(fn,kind):
    import P12HistoricalTimingControl as oracle
    assert iso.BLOCKS==oracle.BLOCKS==8 and iso.COUNT['external']==8
    blocks,count=SCHEDULE[kind]
    try:
        iso.BLOCKS=oracle.BLOCKS=blocks
        iso.COUNT['external']=count
        return fn()
    finally:
        iso.BLOCKS=oracle.BLOCKS=8
        iso.COUNT['external']=8
def affinity():
    import ctypes
    from ctypes import wintypes
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.GetCurrentProcess.restype=wintypes.HANDLE
    k.GetProcessAffinityMask.argtypes=[wintypes.HANDLE,ctypes.POINTER(ctypes.c_size_t),ctypes.POINTER(ctypes.c_size_t)]
    k.GetProcessAffinityMask.restype=wintypes.BOOL
    k.SetProcessAffinityMask.argtypes=[wintypes.HANDLE,ctypes.c_size_t]
    k.SetProcessAffinityMask.restype=wintypes.BOOL
    handle=k.GetCurrentProcess()
    def masks():
        p,s=ctypes.c_size_t(),ctypes.c_size_t()
        if not k.GetProcessAffinityMask(handle,ctypes.byref(p),ctypes.byref(s)):raise ctypes.WinError(ctypes.get_last_error())
        return p.value,s.value
    old,system=masks()
    assert old and old & system==old
    selected=old & -old
    def set_mask(mask):
        if not k.SetProcessAffinityMask(handle,mask):raise ctypes.WinError(ctypes.get_last_error())
        assert masks()[0]==mask
    return old,system,selected,set_mask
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
    assert TOTAL==676
    assert sized(lambda:(iso.BLOCKS,iso.COUNT['external']),'single')==(32,1)
    assert iso.BLOCKS==8 and iso.COUNT['external']==8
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
    original_mask,system_mask,selected,set_mask=affinity()
    save(out/'affinity.json',{'original_mask':original_mask,'system_mask':system_mask,'selected_mask':selected})
    try:
        set_mask(selected)
        for kind in order(lane):
            v=sized(lambda:iso.measure(exes,'external','CD',out/'repeat'/kind),kind)
            blocks,count=SCHEDULE[kind]
            assert v['invocations']==4*(blocks+1)*count
            reports[kind]=v['status']
    finally:set_mask(original_mask)
    passed=all(v=='PASS' for v in reports.values())
    save(out/'repeat-summary.json',{'status':'PASS' if passed else 'REVIEW','invocations':TOTAL,'reports':reports})
    print('Stable control native '+json.dumps({'probe':p,'reports':reports}),flush=True)
    assert passed
def cross(root,out):
    # Replay the failed fixed repeat, which itself replays all earlier evidence.
    import P14SignatureCacheControlRepeat as previous
    previous.cache=cache;previous.matched=matched;previous.iso=iso;previous.trial=trial;previous.save=save;previous.sha=sha
    prior_path=out.parent/'retained-repeat.json'
    try:previous.cross(root,prior_path)
    except AssertionError:pass
    prior=matched.load(prior_path)
    pinned=matched.load(root/'prior-repeat-cross'/'comparison.json')
    assert pinned==prior
    assert prior['status']=='REVIEW' and prior['fresh']==72 and prior['target_lanes']==1
    assert prior['errors']==['lane 2 timing review']
    assert all(v['status']=='REVIEW_CONTROL_BIAS' for v in prior['lanes']['2']['reports'].values())
    original=matched.load(root/'amd'/'p14b4f-amd-2'/'cache-builds.json')['plain']
    results={};observed=0;fresh=0;errors=[]
    for lane in LANES:
        folder=root/'stable-control'/('p14b4h-stable-'+str(lane))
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
            a=matched.load(folder/'affinity.json')
            assert a['original_mask']>0 and a['original_mask'] & a['system_mask']==a['original_mask']
            assert a['selected_mask']==a['original_mask'] & -a['original_mask']
            summary=matched.load(folder/'repeat-summary.json')
            reports={}
            for kind in order(lane):
                v=matched.load(folder/'repeat'/kind/'timing.json')
                s=sized(lambda:iso.replay_report(v,'external','CD'),kind)
                assert list(v['harnesses'].values())==[builds[label]['sha256'] for label in 'CD']
                blocks,count=SCHEDULE[kind]
                assert v['invocations']==4*(blocks+1)*count
                reports[kind]={k:s[k] for k in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread')}
            assert summary['reports']=={k:v['status'] for k,v in reports.items()} and summary['invocations']==TOTAL
            fresh+=TOTAL
            good=all(v['status']=='PASS' for v in reports.values())
            assert summary['status']==('PASS' if good else 'REVIEW')
            results[str(lane)]={'probe':p,'status':summary['status'],'reports':reports,'affinity':a}
            if not good:errors.append('lane '+str(lane)+' timing review')
        except Exception:
            import traceback
            errors.append('lane '+str(lane)+' invalid evidence')
            results[str(lane)]={'probe':p,'status':'FAIL','error':traceback.format_exc()}
    status='REVIEW' if errors else 'PASS' if observed else 'BLOCKED_NO_EXACT_CPU'
    report={'status':status,'qualification':'TRIAL_ONLY','retained_amd':4860,'retained_intel':1944,
            'retained_review':prior['retained_review'],'retained_repeat':72,
            'retained_repeat_reviews':prior['lanes']['2']['reports'],
            'target_lanes':observed,'fresh':fresh,'lanes':results,'errors':errors}
    save(out,report);print('Stable control cross '+json.dumps(report),flush=True)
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
