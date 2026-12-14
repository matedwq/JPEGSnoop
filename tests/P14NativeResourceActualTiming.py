"""P1.4c1da: balanced same-path warm Build comparison of exact old/new committed projects."""
import argparse,json,math,os,sys,traceback
from pathlib import Path
import P14NativeResourceAdoption as adoption
import P14NativeResourceTrial as resource
import P14NativeResourceIntegration as integration
import P14StableCpp23Trial as trial
from P12HistoricalTimingControl import BLOCKS,VERSIONS,plan,analyze
from P13NetworkPEDiagnosis import save,sha
PIN='be215be468f121a839de80f07319cf505b977cdc'
COUNT=8
LANES=adoption.LANES
def gate(root):
    source=adoption.gate(root)
    prior=resource.git(root,'ls-tree','-r','-z',PIN,'--',*__import__('P11DependencyBaseline').PRODUCTION_PATHS).split(b'\0')
    a={r.split(b'\t',1)[1].decode():r.split(b'\t',1)[0] for r in prior if r}
    assert a==resource.tree(root) and len(a)==137
    return source
def state(p):return {'sha256':sha(p.read_bytes()),'mtime_ns':p.stat().st_mtime_ns}
def native(out,lane):
    root=Path(__file__).resolve().parents[1];out=out.resolve();out.mkdir(parents=True,exist_ok=True)
    source=gate(root);oracle=resource.expected(root);h,arch=LANES[lane];name=adoption.host.NAMES[arch]
    assert os.environ['RUNNER_ARCH'].upper()==h.upper()
    project=root/adoption.FILE;committed=project.read_bytes()
    old=resource.git(root,'show',adoption.PIN+':'+adoption.FILE)
    assert sha(committed)==source['new_project'] and sha(old)==source['old_project']
    initial=project.stat()
    props=adoption.properties(root,arch,'Release')
    assert props['ResourceHostPlatform']==h
    exe=Path(props['ResourceToolExe']);stamp=Path(props['ResourceToolStamp'])
    assert not exe.exists() and not stamp.exists()
    folder=root/arch/'Release'/'embedded-images';product=root/arch/'Release'/(name+'.exe')
    cmd=['msbuild','JPEGsnoop.sln','/nologo','/v:quiet','/t:Build','/p:Configuration=Release','/p:Platform='+arch]
    result={'status':'RUNNING','source':source,'lane':lane,'host':h,'target':arch,'assets':resource.manifest(oracle),'builds':[],'invocations':0,'settling_invocations':0,'blocks':[]}
    save(out/'timing.json',result)
    def switch(data):
        if project.read_bytes()!=data:
            project.write_bytes(data)
            # Only the trial switches project content; prevent the artificial
            # mtime change from invalidating the already qualified warm tool.
            # MSBuild is a fresh process on every invocation.
            os.utime(project,ns=(initial.st_atime_ns,initial.st_mtime_ns))
        assert project.read_bytes()==data
    try:
        for label,data in (('reference',old),('candidate',committed)):
            switch(data)
            snap=trial.snapshot(root,arch,name,out,label);f=out/label
            assert resource.actual(folder)==oracle
            assets=f/'assets';assets.mkdir()
            for k,v in resource.actual(folder).items():(assets/k).write_bytes(v)
            tool=integration.state(exe) if exe.exists() else None
            if label=='reference':assert tool is None
            else:assert tool['pe']['machine']==adoption.MACHINES[h] and stamp.is_file()
            result['builds'].append({'label':label,'pe':snap[0],'dlls':trial.imports(f/'product.exe',f),'compiler':trial.capture(root/arch/'Release','candidate','Release',f/'product-compiler'),'tool':tool})
            save(out/'timing.json',result)
        integration.verify_build(*result['builds'],arch)
        tool=integration.state(exe);qualified=state(stamp);stamps=resource.stamps(folder)
        assert stamp.stat().st_mtime_ns>project.stat().st_mtime_ns
        baseline=result['builds'][0]['pe']
        for b in range(-1,BLOCKS):
            rows=[]
            for i,v in enumerate(plan(b)):
                data=old if v==VERSIONS[0] else committed
                switch(data)
                settle=resource.timed(cmd,root,out/f'settle-{b}-{i}.log')
                result['settling_invocations']+=1
                assert integration.state(exe)==tool and state(stamp)==qualified
                assert resource.actual(folder)==oracle and resource.stamps(folder)==stamps
                pe=trial.detailed_pe(product)
                assert pe['machine']==baseline['machine'] and pe['bytes']==baseline['bytes']
                assert pe['resources']==baseline['resources'] and pe['sections']==baseline['sections']
                before=state(product)
                times=[]
                for sub in range(COUNT):
                    times.append(resource.timed(cmd,root,out/f'timing-{b}-{i}-{sub}.log'))
                    assert state(product)==before and integration.state(exe)==tool and state(stamp)==qualified
                    assert resource.actual(folder)==oracle and resource.stamps(folder)==stamps
                    assert project.read_bytes()==data
                    result['invocations']+=1
                rows.append({'version':v,'seconds':sum(times),'subruns':times,'settle_seconds':settle,'project_sha256':sha(data),'product':before,'tool_unchanged':True,'assets_unchanged':True})
            if b<0:result['warmup']=rows
            else:result['blocks'].append(rows)
            save(out/'timing.json',result)
        assert result['invocations']==36*COUNT and result['settling_invocations']==36
        result['timing']=analyze(result['blocks'])
        result['status']='PASS_EXPERIMENT'
        save(out/'timing.json',result)
        print('Actual resource build timing '+json.dumps({'lane':lane,'invocations':result['invocations'],'settling_invocations':36,'timing':result['timing']}),flush=True)
    finally:
        project.write_bytes(committed)
        os.utime(project,ns=(initial.st_atime_ns,initial.st_mtime_ns))
        assert project.read_bytes()==committed
        gate(root)
def cross(root,out):
    cur=Path(__file__).resolve().parents[1];source=gate(cur);oracle=resource.expected(cur)
    out.parent.mkdir(parents=True,exist_ok=True)
    adoption.cross(root/'retained',out.parent/'adoption-replay.json')
    old=resource.load(out.parent/'adoption-replay.json')
    assert old==resource.load(root/'adoption-cross'/'comparison.json')
    assert old['status']=='PASS' and old['source']==source and not old['errors']
    result={'status':'REVIEW','source':source,'retained_host_target_invocations':792,'retained_resource_timings':144,'retained_application_timings':15056,'retained_actual_cached_invocations':48,'lanes':{},'invocations':0,'settling_invocations':0,'errors':[]}
    for lane,(h,arch) in LANES.items():
        try:
            f=root/lane;q=resource.load(f/'timing.json')
            assert q['status']=='PASS_EXPERIMENT' and q['source']==source and q['lane']==lane and (q['host'],q['target'])==(h,arch)
            assert q['assets']==resource.manifest(oracle) and q['invocations']==36*COUNT and q['settling_invocations']==36
            a,b=q['builds'];assert a['label']=='reference' and b['label']=='candidate'
            integration.verify_build(a,b,arch)
            assert a['tool'] is None and b['tool']['pe']['machine']==adoption.MACHINES[h]
            assert b['pe']['bytes']==old['lanes'][lane]['Release']['bytes']
            for label in ('reference','candidate'):assert resource.actual(f/label/'assets')==oracle
            assert len(q['blocks'])==BLOCKS
            for i,rows in enumerate([q['warmup']]+q['blocks'],-1):
                assert [r['version'] for r in rows]==list(plan(i))
                for row in rows:
                    t=row['subruns'];assert len(t)==COUNT and all(math.isfinite(x) and x>0 for x in t) and row['seconds']==sum(t)
                    assert row['project_sha256']==source['old_project' if row['version']==VERSIONS[0] else 'new_project']
                    assert row['tool_unchanged'] and row['assets_unchanged'] and len(row['product']['sha256'])==64
                    assert math.isfinite(row['settle_seconds']) and row['settle_seconds']>0
                    result['invocations']+=COUNT;result['settling_invocations']+=1
            timing=analyze(q['blocks']);assert timing==q['timing']
            eligible=timing['status']=='PASS' and timing['candidate_over_reference']<=.95 and timing['median_block_ratio']<=.95
            result['lanes'][lane]={'timing':timing,'eligible':eligible,'product_bytes':b['pe']['bytes']}
        except Exception:result['errors'].append(lane+' '+traceback.format_exc())
    result['status']='PASS_EXPERIMENT' if not result['errors'] and result['invocations']==864 and result['settling_invocations']==108 else 'REVIEW'
    result['decision']='ADOPTION_QUALIFIED' if result['status']=='PASS_EXPERIMENT' and all(x['eligible'] for x in result['lanes'].values()) else 'RETAIN_OR_REVIEW'
    save(out,result)
    print('Actual resource build cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS_EXPERIMENT'
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--lane',choices=tuple(LANES),required=True)
        a=p.parse_args();native(a.out,a.lane)
