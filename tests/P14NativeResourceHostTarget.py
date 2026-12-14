"""P1.4c1c: distinguish compiler host from application target; balanced cached Build trial."""
import argparse,json,math,os,re,shutil,sys,time,traceback
from pathlib import Path
import P14NativeResourceTrial as resource
import P14NativeResourceIntegration as integration
import P14StableCpp23Trial as trial
from P12HistoricalTimingControl import BLOCKS,VERSIONS,plan,analyze
from P13NetworkPEDiagnosis import save,sha
LANES={'x64-x64':('x64','x64'),'ARM64-ARM64':('ARM64','ARM64'),'x64-ARM64':('x64','ARM64')}
MACHINES={'x64':0x8664,'ARM64':0xaa64}
NAMES={'x64':'JPEGsnoop-1.8.6.8','ARM64':'JPEGsnoop-1.8.6.8-ARM64'}
COUNT=2
def load(p):return resource.load(p)
def patch(raw):
    m=re.search(rb'<UsingTask TaskName="ExpandEmbeddedImages"[\s\S]*?</Target>',raw)
    assert m
    old=m.group()
    anchor=b'<Target Name="PrepareEmbeddedImages" BeforeTargets="ResourceCompile">'
    assert old.count(anchor)==1
    old=old.replace(anchor,b'<Target Name="PrepareEmbeddedImagesRoslyn" Condition="&apos;$(ResourceTrialMode)&apos; != &apos;native&apos;">')
    new=integration.patch(raw)
    m2=re.search(rb'<Target Name="BuildNativeResourceGenerator"[\s\S]*?</Target>\s*<Target Name="PrepareEmbeddedImages"[\s\S]*?</Target>',new)
    assert m2
    native=m2.group()
    native=native.replace(b'<Target Name="BuildNativeResourceGenerator"',b'<Target Name="BuildNativeResourceGenerator" Condition="&apos;$(ResourceTrialMode)&apos; == &apos;native&apos;"')
    native=native.replace(b';$(NativeResourceCompiler)"',b';$(NativeResourceCompiler);$(NativeResourceHostCommand)"')
    native=native.replace(b'&quot;$(NativeResourceCompiler)&quot; /nologo',b'call &quot;$(NativeResourceHostCommand)&quot; /nologo')
    native=native.replace(b'<Target Name="PrepareEmbeddedImages" BeforeTargets="ResourceCompile" DependsOnTargets="BuildNativeResourceGenerator">',b'<Target Name="PrepareEmbeddedImagesNative" Condition="&apos;$(ResourceTrialMode)&apos; == &apos;native&apos;" DependsOnTargets="BuildNativeResourceGenerator">')
    assert b'call &quot;$(NativeResourceHostCommand)&quot;' in native and b';$(NativeResourceHostCommand)' in native
    dispatch=b'<Target Name="PrepareEmbeddedImages" BeforeTargets="ResourceCompile" DependsOnTargets="PrepareEmbeddedImagesRoslyn;PrepareEmbeddedImagesNative" />'
    return raw[:m.start()]+old+b'\n  '+native+b'\n  '+dispatch+raw[m.end():]
def capture_host(out):
    compiler=Path(shutil.which('cl')).resolve()
    keys=('INCLUDE','LIB','LIBPATH','PATH','VCToolsVersion','VSCMD_ARG_HOST_ARCH','VSCMD_ARG_TGT_ARCH')
    env={k:os.environ[k] for k in keys}
    assert env['VCToolsVersion'].startswith('14.52.')
    assert env['VSCMD_ARG_HOST_ARCH']==env['VSCMD_ARG_TGT_ARCH'] in ('x64','arm64','amd64')
    assert compiler.is_file()
    save(out,{'compiler':str(compiler),'environment':env})
def host_wrapper(envfile,wrapper,host):
    q=load(envfile);env=q['environment'];compiler=Path(q['compiler'])
    want='arm64' if host=='ARM64' else 'x64'
    assert env['VSCMD_ARG_HOST_ARCH'].replace('amd64','x64')==want
    assert env['VSCMD_ARG_TGT_ARCH'].replace('amd64','x64')==want
    assert env['VCToolsVersion'].startswith('14.52.') and compiler.is_file()
    # Explicit child environment: ARM64 target LIB must not leak into x64 host compilation.
    lines=['@echo off','setlocal DisableDelayedExpansion']
    for key in ('INCLUDE','LIB','LIBPATH','PATH'):
        value=env[key]
        assert not any(c in value for c in ('%','"','\r','\n'))
        lines.append(f'set "{key}={value}"')
    lines+=['set "CL="','set "_CL_="','set "LINK="',f'"{compiler}" %*','exit /b %errorlevel%']
    wrapper.write_bytes(('\r\n'.join(lines)+'\r\n').encode('utf-8'))
    return str(compiler)
def native(out,lane,envfile):
    root=Path(__file__).resolve().parents[1];out=out.resolve();out.mkdir(parents=True,exist_ok=True)
    host,arch=LANES[lane];name=NAMES[arch]
    assert os.environ['RUNNER_ARCH'].upper()==host.upper()
    assert os.environ['VSCMD_ARG_TGT_ARCH'].replace('amd64','x64')==arch.lower()
    source=resource.gate(root);oracle=resource.expected(root)
    project=root/'JPEGsnoop.vcxproj';original=project.read_bytes();candidate=patch(original)
    cache=out/'tool cache';exe=cache/'NativeResourceGenerator.exe'
    wrapper=out/'native host compiler.cmd'
    compiler=host_wrapper(envfile,wrapper,host)
    os.environ.update(NativeResourceCompiler=compiler,NativeResourceHostCommand=str(wrapper),NativeResourceCache=str(cache))
    assert not cache.exists()
    folder=root/arch/'Release'/'embedded-images'
    product=root/arch/'Release'/(name+'.exe')
    result={'status':'RUNNING','lane':lane,'host':host,'target':arch,'source':source,'assets':resource.manifest(oracle),'builds':[],'invocations':0}
    save(out/'host-target.json',result)
    try:
        project.write_bytes(candidate)
        for label in ('reference','candidate'):
            os.environ['ResourceTrialMode']='native' if label=='candidate' else 'roslyn'
            snap=trial.snapshot(root,arch,name,out,label);f=out/label
            assert resource.actual(folder)==oracle
            assets=f/'assets';assets.mkdir()
            for k,v in resource.actual(folder).items():(assets/k).write_bytes(v)
            info=integration.state(exe) if exe.exists() else None
            if label=='reference':assert info is None
            else:assert info['pe']['machine']==MACHINES[host]
            row={'label':label,'pe':snap[0],'dlls':trial.imports(f/'product.exe',f),
                 'compiler':trial.capture(root/arch/'Release','candidate','Release',f/'product-compiler'),'tool':info}
            result['builds'].append(row)
            save(out/'host-target.json',result)
        integration.verify_build(*result['builds'],arch)
        tool=integration.state(exe);stamps=resource.stamps(folder)
        product_stamp=product.stat().st_mtime_ns
        product_sha=sha(product.read_bytes())
        cmd=['msbuild','JPEGsnoop.sln','/nologo','/v:quiet','/t:Build','/p:Configuration=Release','/p:Platform='+arch]
        blocks=[]
        for b in range(-1,BLOCKS):
            rows=[]
            for i,v in enumerate(plan(b)):
                os.environ['ResourceTrialMode']='roslyn' if v==VERSIONS[0] else 'native'
                times=[]
                for sub in range(COUNT):
                    times.append(resource.timed(cmd,root,out/f'timing-{b}-{i}-{sub}.log'))
                    assert integration.state(exe)==tool
                    assert resource.actual(folder)==oracle and resource.stamps(folder)==stamps
                    assert product.stat().st_mtime_ns==product_stamp and sha(product.read_bytes())==product_sha
                    result['invocations']+=1
                rows.append({'version':v,'seconds':sum(times),'subruns':times})
            if b<0:result['warmup']=rows
            else:blocks.append(rows)
            result['blocks']=blocks
            save(out/'host-target.json',result)
        result['timing']=analyze(blocks)
        result['tool']=tool
        result['product_unchanged']=True
        result['status']='PASS_EXPERIMENT'
        assert result['invocations']==36*COUNT
        save(out/'host-target.json',result)
        print('Resource host target '+json.dumps({k:v for k,v in result.items() if k not in ('builds','warmup','blocks')}),flush=True)
    finally:
        project.write_bytes(original)
        assert project.read_bytes()==original
        resource.gate(root)
def cross(root,out):
    cur=Path(__file__).resolve().parents[1];source=resource.gate(cur);oracle=resource.expected(cur)
    prior=load(root/'prior'/'comparison.json')
    assert prior['status']=='PASS_EXPERIMENT' and not prior['errors'] and prior['source']==source
    assert prior['retained_timings']==15056 and prior['retained_resource_timings']==144
    result={'status':'REVIEW','source':source,'retained_timings':15056,'retained_resource_timings':144,'lanes':{},'invocations':0,'errors':[]}
    for lane,(host,arch) in LANES.items():
        try:
            f=root/lane;q=load(f/'host-target.json')
            assert q['status']=='PASS_EXPERIMENT' and q['source']==source and q['lane']==lane and (q['host'],q['target'])==(host,arch)
            assert q['assets']==resource.manifest(oracle) and q['invocations']==72
            a,b=q['builds'];assert a['label']=='reference' and b['label']=='candidate'
            integration.verify_build(a,b,arch)
            assert a['tool'] is None and b['tool']==q['tool'] and q['tool']['pe']['machine']==MACHINES[host]
            for label in ('reference','candidate'):assert resource.actual(f/label/'assets')==oracle
            assert q['product_unchanged'] and len(q['blocks'])==BLOCKS
            for i,rows in enumerate([q['warmup']]+q['blocks'],-1):
                assert [r['version'] for r in rows]==list(plan(i))
                for row in rows:
                    t=row['subruns'];assert len(t)==COUNT and all(math.isfinite(x) and x>0 for x in t) and row['seconds']==sum(t)
                    result['invocations']+=COUNT
            timing=analyze(q['blocks']);assert timing==q['timing']
            eligible=timing['status']=='PASS' and timing['candidate_over_reference']<=.95 and timing['median_block_ratio']<=.95
            result['lanes'][lane]={'host':host,'target':arch,'host_machine':q['tool']['pe']['machine'],'product_machine':b['pe']['machine'],'product_bytes':b['pe']['bytes'],'timing':timing,'eligible':eligible}
        except Exception:result['errors'].append(lane+' '+traceback.format_exc())
    result['status']='PASS_EXPERIMENT' if not result['errors'] and result['invocations']==216 else 'REVIEW'
    result['decision']='ADOPTION_TRIAL_ELIGIBLE' if result['status']=='PASS_EXPERIMENT' and all(v['eligible'] for v in result['lanes'].values()) else 'RETAIN_OR_REVIEW'
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('Resource host target cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS_EXPERIMENT'
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--capture-host':capture_host(Path(sys.argv[2]))
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--lane',choices=tuple(LANES),required=True);p.add_argument('--host-env',type=Path,required=True)
        a=p.parse_args();native(a.out,a.lane,a.host_env)
