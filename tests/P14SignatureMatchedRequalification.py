"""P1.4b4c: matched unmodified and profiled harnesses on two independent hosts."""
import argparse,json,os,platform,sys
from pathlib import Path
import P14SignatureTimingIsolation as iso
import P14SignaturePhaseDiagnosis as phase
import P14StableCpp23Trial as trial
from P13NetworkPEDiagnosis import save,sha

PIN='a7b86253c7a5f547037d0fedf54ed0e17437b241'
PAIRS=('AB','BC','AC')
COUNTS={'grouped':288,'single':36,'profile':36}
TOTAL=3*sum(COUNTS.values())
def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))
def order(lane):
    assert lane in (1,2)
    return ('grouped','single','profile') if lane==1 else ('profile','single','grouped')
def unmodified(fn,kind):
    assert iso.COUNT['external']==8
    try:
        iso.COUNT['external']=8 if kind=='grouped' else 1
        return fn()
    finally:iso.COUNT['external']=8
def preflight():
    phase.preflight()
    assert TOTAL==1080 and order(1)==tuple(reversed(order(2)))
    assert unmodified(lambda:iso.COUNT['external'],'single')==1
    assert iso.COUNT['external']==8
    print('Matched signature requalification preflight PASS',flush=True)
def native(base,out,lane):
    root=base.resolve();out=out.resolve();cur=Path(__file__).resolve().parents[1]
    out.mkdir(parents=True,exist_ok=True)
    assert trial.git(cur,'diff','--name-only',PIN,'HEAD','--',*__import__('P11DependencyBaseline').PRODUCTION_PATHS)==b''
    trial.gate(root,cur)
    old=(root/trial.FILE).read_bytes();new=(cur/trial.FILE).read_bytes()
    original=trial.generate
    def instrumented(base,work,arch):
        project=original(base,work,arch)
        app=work/'NativeBatchApp.cpp'
        app.write_text(phase.patch(app.read_text(encoding='utf-8-sig')),encoding='utf-8-sig')
        return project
    exes={};builds={}
    try:
        for kind in ('plain','profile'):
            trial.generate=original if kind=='plain' else instrumented
            exes[kind]={};builds[kind]={}
            for label,data,tool,mode in (('A',old,'v143','reference'),('B',trial.v145(old),'v145','reference'),('C',trial.v145(new),'v145','candidate')):
                (root/trial.FILE).write_bytes(data)
                folder=out/(kind+'-'+label);folder.mkdir()
                identity=trial.toolset(root,'Release',folder,tool)
                exe,evidence=trial.harness_build(root,'x64','Release',mode,folder,out/'harness-release')
                exes[kind][label]=exe
                builds[kind][label]={'toolset':identity,'compiler':evidence,'sha256':sha(exe.read_bytes())}
                save(out/'matched-builds.json',builds)
            assert trial.command_compare(builds[kind]['B']['compiler'],builds[kind]['C']['compiler'])['status']=='PASS'
    finally:
        trial.generate=original
        (root/trial.FILE).write_bytes(old)
        trial.gate(root,cur)
    host={'lane':lane,'runner':os.environ.get('RUNNER_NAME',''),'image':os.environ.get('ImageVersion',''),
          'os':platform.platform(),'processor':platform.processor(),'cpu_count':os.cpu_count()}
    save(out/'matched-host.json',host)
    reports={}
    schedule=[]
    for pair in (PAIRS if lane==1 else PAIRS[::-1]):
        for kind in order(lane):
            schedule.append(kind+'-'+pair)
            folder=out/'matched'/kind/pair
            if kind=='profile':
                v=phase.measure(exes['profile'],pair,folder)
                status=v['analysis']['wall']['status']
            else:
                v=unmodified(lambda:iso.measure(exes['plain'],'external',pair,folder),kind)
                status=v['status']
            assert v['invocations']==COUNTS[kind]
            reports[kind+'-'+pair]=status
    status='PASS' if all(v=='PASS' for k,v in reports.items() if not k.startswith('profile-')) else 'REVIEW'
    save(out/'matched-summary.json',{'status':status,'invocations':TOTAL,'schedule':schedule,'reports':reports})
    print('Matched host '+json.dumps({'host':host,'status':status,'reports':reports}),flush=True)
    assert status=='PASS','Unmodified signature qualification requires review'
def cross(root,out):
    # Independently replay all historical measurements, retaining their failures.
    retained=out.parent/'retained-phase.json'
    phase.cross(root,retained)
    prior=load(retained)
    assert prior['qualification']=='BLOCKED_EXTERNAL_SLOWDOWN' and prior['fresh']==108
    assert all(v['wall']['status']=='PASS' for v in prior['pairs'].values())
    lanes={};all_pass=True
    for lane in (1,2):
        folder=root/('matched-'+str(lane))
        host=load(folder/'matched-host.json');assert host['lane']==lane and host['runner']
        builds=load(folder/'matched-builds.json')
        summary=load(folder/'matched-summary.json')
        expected=[kind+'-'+pair for pair in (PAIRS if lane==1 else PAIRS[::-1]) for kind in order(lane)]
        assert summary['schedule']==expected and summary['invocations']==TOTAL
        for kind in ('plain','profile'):
            assert trial.command_compare(builds[kind]['B']['compiler'],builds[kind]['C']['compiler'])['status']=='PASS'
            for label in 'ABC':
                assert builds[kind][label]['toolset']['PlatformToolset']==('v143' if label=='A' else 'v145')
        reports={}
        for pair in PAIRS:
            for kind in order(lane):
                v=load(folder/'matched'/kind/pair/'timing.json')
                if kind=='profile':
                    s=phase.replay(v,pair);assert s==v['analysis']
                    hkind='profile';s=s['wall']
                else:
                    s=unmodified(lambda:iso.replay_report(v,'external',pair),kind)
                    hkind='plain'
                assert list(v['harnesses'].values())==[builds[hkind][label]['sha256'] for label in pair]
                assert v['invocations']==COUNTS[kind]
                reports[kind+'-'+pair]={k:s[k] for k in ('status','median_seconds','candidate_over_reference','median_block_ratio','same_binary_median_spread')}
        assert summary['reports']=={k:v['status'] for k,v in reports.items()}
        passed=all(v['status']=='PASS' for k,v in reports.items() if not k.startswith('profile-'))
        assert summary['status']==('PASS' if passed else 'REVIEW')
        all_pass=all_pass and passed
        lanes[str(lane)]={'host':host,'reports':reports,'status':summary['status']}
    result={'status':'PASS' if all_pass else 'REVIEW','qualification':'FRESH_ORIGINAL_PASS_PRIOR_REVIEW_RETAINED' if all_pass else 'BLOCKED_EXTERNAL_SLOWDOWN',
            'retained_batch':7992,'retained_signature':972,'retained_phase':108,'fresh':TOTAL*2,'lanes':lanes}
    save(out,result);print('Matched signature cross '+json.dumps(result),flush=True)
    assert all_pass
if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser()
        for k in ('base','out'):p.add_argument('--'+k,type=Path,required=True)
        p.add_argument('--lane',type=int,choices=(1,2),required=True)
        a=p.parse_args();native(a.base,a.out,a.lane)
