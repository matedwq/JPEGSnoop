"""P2.1c2c: matched P1 adopted PGO vs exact new registry PGO.
No rebuilding, profile reuse, historical gate changes or silent fallback.
"""
from P14PgoPerformance import *
import P14PgoPerformance as perf
import P14PgoReleasePerformance as schedule
import P21RegistryPGO as registry
import P21RegistryProductQualification as product
RUN=49463845928
RUNS={a:RUN for a in ('x64','ARM64')}
VERDICT_SHA='09b36e29a1b1b8209cb180dc01e0c21e19cfc250fa07e880362c339c773b4b4c'
P2_COMMIT='b2e8064bbb873948da7561d6558301359607fd3e'
SIZES={'x64':(4528128,4530176),'ARM64':(5159936,5161472)}
P1={
 'x64':{'product':(4528128,'105116fa16fbecf68c2ba8386866bf064569a2b268c5b23fef32207481f5a3a9'),
        'harness':(4705792,'2373095ad524e87cffde5a3b6d6657afd226c484b71b0df47ee10a0046b120e3')},
 'ARM64':{'product':(5159936,'b6cbae7dd8a1d6414b35864b313fb46a0ffab09aaf0c26cb1aadbd4e6caaca9a'),
          'harness':(5317632,'ff30c645730ce7f526dc24bd79665649565ac70f23258bf2a01aee0c40ff46ac')}}
P2={
 'x64':{'product':(4530176,'387eccf1d47a6e0b0852e874500c60c00b4ec4a929729fbdc95459da2fb62b6a'),
        'harness':(4706304,'6e98c99b04ba1d934d8cffad9b221803cac38d0a7f0954895a429ce9edda9c73')},
 'ARM64':{'product':(5161472,'42d6e6c7d72560789e5e00b436604820bc3c6f1559569de55e7ed5b592adb2db'),
          'harness':(5317632,'f24e5710b7a695794f79d34f8a464f27756bca2f9b8fda9a65c0b6dbf4dca30f')}}
def gate(root):
    source=registry.gate(root/'settings',root/'ltcg-verdict')
    assert not product.git('diff','--name-only',P2_COMMIT,'HEAD','--',*__import__('P11DependencyBaseline').PRODUCTION_PATHS)
    f=root/'verdict/comparison.json'
    assert pgo.fileinfo(f)['sha256']==VERDICT_SHA
    v=load(f)
    assert v['status']=='PASS_EXPERIMENT' and v['decision']=='TIMING_TRIAL_ELIGIBLE' and not v['errors']
    assert v['fresh_both'] and v['source']==source and v['ltcg_run']==registry.LTCG_RUN
    assert set(v['architectures'])==set(P2)
    return source
def qualified(folder,verdict,arch):
    root=verdict.parent
    source=gate(root)
    assert folder==root/('qualified-'+arch)
    v=load(verdict/'comparison.json');fresh=load(folder/'pgo.json')
    prior=root/('p1-'+arch)
    old,_=product.reference(prior,arch)
    assert fresh['status']=='PASS_EXPERIMENT' and fresh['architecture']==arch and fresh['source']==source
    row=v['architectures'][arch]
    assert row['profile_pipeline']=='PASS' and row['size_pass'] and fresh['size_pass'] and row['size']==fresh['size']
    assert row['product_pgc']==3 and row['harness_pgc']==7
    assert row['size']=={'reference':registry.LTCG[arch]['product']['bytes'],'candidate':P2[arch]['product'][0]}
    assert fresh['corpora']==old['corpora']
    assert fresh['runtime']==old['runtime'] and fresh['db']==old['db'] and fresh['smoke']==old['smoke']
    images={};hashes={}
    for kind in ('product','harness'):
        assert fresh[kind]['training']==old[kind]['training'] and fresh[kind]['holdout']==old[kind]['holdout']
        assert fresh[kind]['stage']=='PASS' and fresh[kind]['objects_unchanged'] and fresh[kind]['compiler_unchanged']
        assert fresh[kind]['profile_usage']==row['profile_usage'][kind]
        images[kind]={};hashes[kind]={}
        for label,d,q,pins in (('C',prior,old,P1),('D',folder,fresh,P2)):
            files=list((d/kind/'optimized').glob('*.exe'));assert len(files)==1
            exe=files[0].resolve();size,digest=pins[arch][kind]
            info={'bytes':size,'sha256':digest}
            z=q[kind]['optimized']
            assert pgo.fileinfo(exe)==info=={'bytes':z['pe']['bytes'],'sha256':z['sha256']}
            assert pgo.machine(exe)==pgo.MACHINE[arch]
            images[kind][label]=exe;hashes[kind][label]=digest
    assert fresh['corpora']['holdout']==input_manifest(folder/'holdout-input')
    assert old['corpora']['holdout']==input_manifest(prior/'holdout-input')
    # Only this transient timing view uses P1 PGO as the size reference.
    # Preserve original build evidence unchanged.
    q={**fresh,'size':dict(zip(('reference','candidate'),SIZES[arch])),
       'size_pass':product.size_gate(P2[arch]['product'][0],arch)}
    return q,images,hashes
def preflight():
    base_preflight();xt.preflight();at.preflight()
    assert schedule.COUNTS=={'x64':4,'ARM64':16}
    assert sum(len(GUI_MODES)*4*(BLOCKS+1)*n for n in schedule.COUNTS.values())==schedule.GUI_TOTAL==1440
    assert 4248+1352+864+1440==7904
    # Deterministic synthetic test of the same polling mechanism, without
    # invoking the obsolete frozen P1 source preflight.
    clock=[0.]
    def now():return clock[0]
    def sleep(s):clock[0]+=s
    value,elapsed,polls=schedule.gui.poll_until(lambda:42 if now()>=.03 else None,'synthetic',1,now,sleep)
    assert value==42 and polls==4 and abs(elapsed-.03)<1e-8
    try:schedule.gui.poll_until(lambda:None,'synthetic timeout',.05,now,sleep)
    except AssertionError as e:assert 'synthetic timeout' in str(e)
    else:raise AssertionError('Missing completion accepted')
    print('Registry matched PGO timing preflight PASS',flush=True)
def cross(root,out,qualification=qualified,runs=RUNS,gui_replay=schedule.gui_replay,gui_total=1440):
    source=gate(root)
    result={'status':'REVIEW','source':source,'architectures':{},'errors':[],
            'batch_invocations':0,'signature_invocations':0,'mixed_invocations':0,'gui_invocations':0}
    for arch in ('x64','ARM64'):
        try:
            folder=root/('qualified-'+arch);f=root/arch;prior=root/('prior-'+arch)
            q,images,hashes=qualification(folder,root/'verdict',arch)
            n=load(f/'performance.json')
            assert n['status']=='PASS_EXPERIMENT' and n['source']==source and n['architecture']==arch
            assert n['qualified_run']==runs[arch] and n['hashes']==hashes
            assert n['affinity']['signature']==n['affinity']['original'] & -n['affinity']['original']
            oracle=xt if arch=='x64' else at
            truth=oracle.checked_prior(prior,arch);t=load(f/'timing-control.json')
            assert list(t['harnesses'].values())==[hashes['harness'][k] for k in 'CD']
            assert t['prior_report_sha256']==sha((prior/'timing-control.json').read_bytes())
            reviews={k for k,v in t['cases'].items() if v['status']!='PASS'}
            v=replay(t,arch,lambda r,w:oracle.subruns(arch,r,w),oracle.INVOCATIONS[arch],reviews)
            for k,c in v['cases'].items():
                for field in ('inputs','files'):assert c[field]==truth['cases'][k][field]
            result['batch_invocations']+=v['invocations']
            cases={k:{x:c[x] for x in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread')} for k,c in v['cases'].items()}
            sig={}
            for kind in ('single','grouped'):
                s=load(f/'signature'/kind/'timing.json')
                s=stable.sized(lambda:iso.replay_report(s,'external','CD'),kind)
                assert list(s['harnesses'].values())==[hashes['harness'][k] for k in 'CD']
                sig[kind]={k:s[k] for k in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread','invocations')}
                result['signature_invocations']+=s['invocations']
            mixed={}
            for repair,w in MODES:
                name=f'{int(repair)}-{w}';s=load(f/'mixed'/name/'timing.json')
                mixed[name]=replay_balanced(s,4,lambda o:mixed_check(o,q['harness']['holdout']['outputs'][name],w))
                result['mixed_invocations']+=s['invocations']
            gui={}
            for w in GUI_MODES:
                s=load(f/'gui'/str(w)/'timing.json')
                gui[str(w)]=(gui_replay(s,q,w,arch) if gui_replay is not None else
                             replay_balanced(s,1,lambda o:gui_check(o,q['product']['training']['w128-n128'],w)))
                result['gui_invocations']+=s['invocations']
            all_cases=list(cases.values())+list(sig.values())+list(mixed.values())+list(gui.values())
            speedpass=all(c['status']=='PASS' for c in all_cases)
            benefit=any(c['status']=='PASS' and c['candidate_over_reference']<=.95 and c['median_block_ratio']<=.95 for c in list(cases.values())+list(mixed.values())+list(gui.values()))
            size=q['size'];sizepass=q['size_pass']
            result['architectures'][arch]={'size':size,'size_pass':sizepass,'batch':cases,'signature':sig,'mixed':mixed,'gui':gui,
                'speed_pass':speedpass,'benefit_batch':benefit,'eligible':sizepass and speedpass and (benefit or size['candidate']<=size['reference'])}
        except Exception:result['errors'].append(arch+' '+traceback.format_exc())
    totals=(result['batch_invocations'],result['signature_invocations'],result['mixed_invocations'],result['gui_invocations'])
    result['status']='PASS_EXPERIMENT' if not result['errors'] and totals==(4248,1352,864,gui_total) else 'REVIEW'
    result['decision']='INTEGRATION_TRIAL_ELIGIBLE' if result['status']=='PASS_EXPERIMENT' and all(v['eligible'] for v in result['architectures'].values()) else 'RETAIN_OR_REVIEW'
    result['qualified_run']=RUN
    result['reference_run']=product.RUN
    result['verdict_sha256']=VERDICT_SHA
    for arch,a in result['architectures'].items():
        q,images,hashes=qualification(root/('qualified-'+arch),root/'verdict',arch)
        a['hashes']=hashes
        a['product_delta_bytes']=a['size']['candidate']-a['size']['reference']
        a['gate_count']=len(a['batch'])+len(a['signature'])+len(a['mixed'])+len(a['gui'])
        assert a['gate_count']==15
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('P2.1c2c Registry matched PGO cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS_EXPERIMENT'

if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]).resolve(),Path(sys.argv[3]))
    else:
        a=argparse.ArgumentParser()
        for k in ('inputs','out'):a.add_argument('--'+k,type=Path,required=True)
        a.add_argument('--arch',choices=tuple(P2),required=True)
        v=a.parse_args();root=v.inputs.resolve()
        assert __import__('os').name=='nt' and __import__('os').environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
        assert __import__('os').environ.get('RUNNER_ARCH','').upper()==v.arch.upper()
        preflight()
        perf.native(root/('qualified-'+v.arch),root/'verdict',root/('prior-'+v.arch),v.out,v.arch,
                    qualification=qualified,runs=RUNS,gui_runner=schedule.gui_runner)
