"""P1.4c3c: compare the exact previously qualified LTCG and expanded-PGO images."""
import argparse,contextlib,json,math,platform,shutil,subprocess,sys,time,traceback
from pathlib import Path
import P14PgoPipeline as pgo
import P14StableCpp23Timing as xt
import P14Cpp23Timing as at
import P14SignatureTimingIsolation as iso
import P14SignatureCacheStableControl as stable
from P12HistoricalTimingControl import VERSIONS,BLOCKS,plan,analyze,preflight as base_preflight
from P13NetworkDefinitionTiming import replay
from P12HistoricalBaseline import input_manifest
from P13NetworkPEDiagnosis import save,sha
import WindowsNativeBatchRegression as batch
ROOT=Path(__file__).resolve().parents[1]
RUNS={'x64':49271064830,'ARM64':49266287681}
SIZES={'x64':(4591616,4528128),'ARM64':(5405184,5159936)}
MODES=((False,1),(False,4),(True,4))
GUI_MODES=(1,128)
def load(p):return pgo.load(p)
def qualified(folder,verdict,arch,verdict_name='comparison.json'):
    source=pgo.gate(ROOT)
    v=load(verdict/verdict_name);q=load(folder/'pgo.json')
    assert v['status']=='PASS_EXPERIMENT' and v['decision']=='TIMING_TRIAL_ELIGIBLE' and not v['errors']
    assert v['source']==q['source']==source and q['architecture']==arch and q['status']=='PASS_EXPERIMENT'
    row=v['architectures'][arch]
    assert row['size']==q['size']==dict(zip(('reference','candidate'),SIZES[arch]))
    assert row['size_pass'] and q['size_pass'] and row['profile_pipeline']=='PASS'
    assert row['product_pgc']==3 and row['harness_pgc']==7
    images={};hashes={}
    for kind in ('product','harness'):
        z=q[kind]
        assert z['stage']=='PASS' and z['objects_unchanged'] and z['compiler_unchanged']
        assert z['profile_usage']==row['profile_usage'][kind]
        images[kind]={};hashes[kind]={}
        for label,mode in zip('CD',('reference','optimized')):
            paths=list((folder/kind/mode).glob('*.exe'))
            assert len(paths)==1
            exe=paths[0].resolve()
            info=pgo.fileinfo(exe)
            assert info=={'bytes':z[mode]['pe']['bytes'],'sha256':z[mode]['sha256']}
            assert pgo.machine(exe)==pgo.MACHINE[arch]
            images[kind][label]=exe;hashes[kind][label]=info['sha256']
    assert q['corpora']['holdout']==input_manifest(folder/'holdout-input')
    return q,images,hashes
def balanced(out,count,observe):
    out.mkdir(parents=True)
    report={'count':count,'blocks':[],'warmup':[],'invocations':0}
    for block in range(-1,BLOCKS):
        rows=[]
        for pos,version in enumerate(plan(block)):
            label='C' if version==VERSIONS[0] else 'D'
            observations=[]
            for sub in range(count):
                dest=out/f'b{block}-p{pos}-s{sub}'
                o=observe(label,dest)
                assert math.isfinite(o['seconds']) and o['seconds']>0
                o.update(version=version,subrun=sub)
                observations.append(o);report['invocations']+=1
                shutil.rmtree(dest)
            rows.append(xt.aggregate(version,pos,observations,count))
        if block<0:report['warmup']=rows
        else:report['blocks'].append(rows)
        save(out/'timing.json',report)
    report.update(analyze(report['blocks']))
    save(out/'timing.json',report)
    return report
def replay_balanced(report,count,check):
    assert report['count']==count and report['invocations']==4*(BLOCKS+1)*count
    assert len(report['blocks'])==BLOCKS and len(report['warmup'])==4
    for block,rows in enumerate([report['warmup']]+report['blocks'],-1):
        assert [r['version'] for r in rows]==list(plan(block))
        for pos,row in enumerate(rows):
            assert row==xt.aggregate(row['version'],pos,row['subruns'],count)
            for o in row['subruns']:check(o)
    assert all(report[k]==v for k,v in analyze(report['blocks']).items())
    return {k:report[k] for k in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread','median_seconds','invocations')}
def mixed_check(o,truth,workers):
    assert o['outputs']==truth and o['worker_line'].startswith(f'Batch workers: requested {workers}, started ')
    assert o['inputs_unchanged'] is True
def gui_check(o,truth,workers):
    assert o['evidence']['inputs']==o['evidence']['inputs_after']==truth['inputs']
    assert o['evidence']['exports']==truth['exports']
    assert o['evidence']['status']=='PASS' and o['evidence']['worker_line']==f'Batch workers: requested {workers}, started {workers}, input files 128'
    assert 0<o['seconds']<=180 and o['wall_seconds']>=o['seconds']
def native(folder,verdict,prior,out,arch,qualification=qualified,runs=RUNS,gui_runner=None):
    out=out.resolve();out.mkdir(parents=True)
    q,images,hashes=qualification(folder,verdict,arch)
    oracle=xt if arch=='x64' else at
    oracle.checked_prior(prior,arch)
    result={'status':'RUNNING','architecture':arch,'source':q['source'],'qualified_run':runs[arch],
            'hashes':hashes,'host':platform.platform()}
    save(out/'performance.json',result)
    exes=images['harness']
    old,system,selected,set_mask=stable.affinity()
    result['affinity']={'original':old,'system':system,'signature':selected}
    try:
        set_mask(selected)
        for kind in ('single','grouped'):
            stable.sized(lambda:iso.measure(exes,'external','CD',out/'signature'/kind),kind)
    finally:set_mask(old)
    script='P14StableCpp23Timing.py' if arch=='x64' else 'P14Cpp23Timing.py'
    args=['--reference-exe',exes['C'],'--candidate-exe',exes['D'],'--arch',arch,'--root',out/'batch-work',
          '--report',out/'timing-control.json','--prior',prior]
    if arch=='x64':args+=['--pair','CD']
    rc=subprocess.run([sys.executable,str(ROOT/'tests'/script),*map(str,args)],cwd=ROOT).returncode
    t=load(out/'timing-control.json')
    assert rc==0 or (t['status']=='REVIEW' and t['invocations']==oracle.INVOCATIONS[arch])
    hold=folder/'holdout-input';before=q['corpora']['holdout']
    for repair,workers in MODES:
        name=f'{int(repair)}-{workers}';truth=q['harness']['holdout']['outputs'][name]
        def observe(label,dest):
            start=time.perf_counter()
            exports,logs,status=batch.invoke(exes[label],hold,dest,formats='*',workers=workers,auto_repair=repair,timeout=300)
            elapsed=time.perf_counter()-start
            assert input_manifest(hold)==before
            line=next(l for l in status.splitlines() if l.startswith('Batch workers: requested '))
            o={'seconds':elapsed,'outputs':input_manifest(exports),'worker_line':line,'inputs_unchanged':True}
            mixed_check(o,truth,workers);return o
        z=balanced(out/'mixed'/name,4,observe)
        print('PGO mixed '+json.dumps({'mode':name,'ratio':z['candidate_over_reference'],'status':z['status']}),flush=True)
    if gui_runner is not None:
        gui_runner(q,images,out,arch)
    else:
        truth=q['product']['training']['w128-n128']
        for workers in GUI_MODES:
            def observe(label,dest):
                start=time.perf_counter()
                with contextlib.redirect_stdout(sys.stdout):
                    evidence=pgo.product_work(images['product'][label],ROOT,dest,workers,128)
                wall=time.perf_counter()-start
                details=load(dest/'gui-evidence.json')['stress_batch_'+str(workers)]
                o={'seconds':details['observed_completion_seconds'],'wall_seconds':wall,'evidence':evidence}
                gui_check(o,truth,workers);return o
            z=balanced(out/'gui'/str(workers),1,observe)
            print('PGO GUI '+json.dumps({'workers':workers,'ratio':z['candidate_over_reference'],'status':z['status']}),flush=True)
    assert qualification(folder,verdict,arch)[2]==hashes
    result['status']='PASS_EXPERIMENT';save(out/'performance.json',result)
def cross(root,out,qualification=qualified,runs=RUNS,gui_replay=None,gui_total=144):
    source=pgo.gate(ROOT)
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
                'speed_pass':speedpass,'benefit_batch':benefit,'eligible':sizepass and speedpass and (benefit or size['candidate']<size['reference'])}
        except Exception:result['errors'].append(arch+' '+traceback.format_exc())
    totals=(result['batch_invocations'],result['signature_invocations'],result['mixed_invocations'],result['gui_invocations'])
    result['status']='PASS_EXPERIMENT' if not result['errors'] and totals==(4248,1352,864,gui_total) else 'REVIEW'
    result['decision']='INTEGRATION_TRIAL_ELIGIBLE' if result['status']=='PASS_EXPERIMENT' and all(v['eligible'] for v in result['architectures'].values()) else 'RETAIN_OR_REVIEW'
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('PGO performance cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS_EXPERIMENT'
if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:
        base_preflight();xt.preflight();at.preflight();pgo.preflight()
        assert sum(4*(BLOCKS+1)*4 for _ in MODES)==432
        assert sum(4*(BLOCKS+1) for _ in GUI_MODES)==72
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser()
        for k in ('qualified','verdict','prior','out'):p.add_argument('--'+k,type=Path,required=True)
        p.add_argument('--arch',choices=('x64','ARM64'),required=True)
        a=p.parse_args();native(a.qualified.resolve(),a.verdict.resolve(),a.prior.resolve(),a.out,a.arch)
