"""P1.4c1d: actual committed native resource project, no host wrapper or manual properties."""
import argparse,json,math,os,re,shutil,subprocess,sys,time,traceback
from pathlib import Path
import P14NativeResourceTrial as resource
import P14NativeResourceIntegration as integration
import P14NativeResourceHostTarget as host
import P14StableCpp23Trial as trial
import P14SignatureCacheArmCompact as compact
from P14Cpp20Trial import checked_checkout
from P14DebugQualification import run
from P13NetworkPEDiagnosis import save,sha
from P12HistoricalTimingControl import BLOCKS,VERSIONS,plan,analyze
PIN='0843470a89eda34c3de3e210296fec114d2a056f'
CPP='source/build-tools/NativeResourceGenerator.cpp'
PROJ='source/build-tools/NativeResourceGenerator.vcxproj'
FILE='JPEGsnoop.vcxproj'
LANES=host.LANES
MACHINES=host.MACHINES
COUNTS={'x64-x64':4,'ARM64-ARM64':4,'x64-ARM64':16}
def gate(root):
    before=resource.git(root,'ls-tree','-r','-z',PIN,'--',*__import__('P11DependencyBaseline').PRODUCTION_PATHS).split(b'\0')
    a={r.split(b'\t',1)[1].decode():r.split(b'\t',1)[0] for r in before if r}
    b=resource.tree(root)
    assert len(a)==135 and len(b)==137 and set(b)-set(a)=={CPP,PROJ} and set(a)<=set(b)
    assert {k for k in a if a[k]!=b[k]}=={FILE}
    old,new=(resource.git(root,'show',rev+':'+FILE) for rev in (PIN,'HEAD'))
    anchor=b'<Target Name="PrepareEmbeddedImages" BeforeTargets="ResourceCompile">'
    legacy=old.replace(anchor,b'<Target Name="PrepareEmbeddedImagesLegacy" Condition="\'$(Platform)\' != \'x64\' And \'$(Platform)\' != \'ARM64\'">')
    assert legacy!=old
    at=legacy.index(b'</Project>')
    assert new.startswith(legacy[:at]) and new.endswith(legacy[at:])
    expected=resource.git(root,'show',PIN+':tests/P14NativeResourceGenerator.cpp').replace(b'// Build-time experiment only. The production resource generator is untouched.',b'// Native build-time artwork generator; never linked into JPEGsnoop.').replace(b'#include "../source/EmbeddedImages.h"',b'#include "../EmbeddedImages.h"')
    assert resource.git(root,'show','HEAD:'+CPP)==expected
    return {'changed':[FILE],'added':[CPP,PROJ],'unchanged':134,'old_project':sha(old),'new_project':sha(new),'generator':sha(expected),'generator_project':sha(resource.git(root,'show','HEAD:'+PROJ))}
def properties(root,arch,config):
    cp=subprocess.run(['msbuild',FILE,'/nologo','/p:Configuration='+config,'/p:Platform='+arch,'/getProperty:ResourceHostPlatform,ResourceToolExe,ResourceToolStamp,ResourceToolCache,VCToolsVersion,WindowsTargetPlatformVersion'],cwd=root,capture_output=True,text=True,check=True,timeout=120)
    return json.loads(cp.stdout)['Properties']
def check_pair(a,b,arch,config):
    if config=='Release':integration.verify_build(a,b,arch)
    else:
        compact.same(a['compiler'],b['compiler'],config)
        assert a['dlls']==b['dlls']
        x,y=a['pe'],b['pe']
        assert x['machine']==y['machine']==MACHINES[arch]
        assert x['bytes']==y['bytes'] and x['sections']==y['sections'] and x['resources']==y['resources'] and len(x['resources'])==129
def native(out,lane):
    root=Path(__file__).resolve().parents[1];out=out.resolve();out.mkdir(parents=True,exist_ok=True)
    source=gate(root);oracle=resource.expected(root);h,arch=LANES[lane];name=host.NAMES[arch]
    assert os.environ['RUNNER_ARCH'].upper()==h.upper()
    assert not any(k in os.environ for k in ('NativeResourceCompiler','NativeResourceCache','NativeResourceHostCommand','ResourceTrialMode'))
    project=root/FILE;committed=project.read_bytes();old=resource.git(root,'show',PIN+':'+FILE)
    checked_checkout(FILE,resource.git(root,'show','HEAD:'+FILE),committed)
    result={'status':'RUNNING','source':source,'lane':lane,'host':h,'target':arch,'assets':resource.manifest(oracle),'builds':{},'checks':{},'invocations':0}
    save(out/'adoption.json',result)
    products={}
    try:
        for config in ('Release','Debug'):
            folder=root/arch/config/'embedded-images'
            props=properties(root,arch,config)
            assert props['ResourceHostPlatform']==h and props['VCToolsVersion'].startswith('14.52.')
            exe=Path(props['ResourceToolExe']);stamp=Path(props['ResourceToolStamp'])
            assert not exe.exists() and not stamp.exists()
            for label,data in (('reference',old),('candidate',committed)):
                project.write_bytes(data)
                key=config.lower()+'-'+label;f=out/key
                if config=='Release':
                    snap=trial.snapshot(root,arch,name,out,key);pe=snap[0]
                else:
                    f.mkdir()
                    run(['msbuild','JPEGsnoop.sln','/m','/t:Rebuild','/p:Configuration=Debug','/p:Platform='+arch,'/verbosity:minimal'],root,f/'build.log')
                    files=list((root/arch/'Debug').glob('*.exe'));assert len(files)==1
                    shutil.copyfile(files[0],f/'product.exe');pe=trial.detailed_pe(f/'product.exe')
                assert resource.actual(folder)==oracle
                assets=f/'assets';assets.mkdir()
                for k,v in resource.actual(folder).items():(assets/k).write_bytes(v)
                tool=integration.state(exe) if exe.exists() else None
                if label=='reference':assert tool is None
                else:assert tool['pe']['machine']==MACHINES[h] and stamp.is_file()
                row={'pe':pe,'dlls':trial.imports(f/'product.exe',f),'compiler':trial.capture(root/arch/config,'candidate',config,f/'product-compiler'),'tool':tool}
                result['builds'][key]=row
                named=f/(name+'.exe');shutil.copyfile(f/'product.exe',named);products[key]=named
                if label=='candidate':check_pair(result['builds'][config.lower()+'-reference'],row,arch,config)
                save(out/'adoption.json',result)
            # Verify cache hit and resource repair in both configurations.
            cmd=['msbuild',FILE,'/nologo','/v:quiet','/t:PrepareEmbeddedImages','/p:Configuration='+config,'/p:Platform='+arch]
            before=integration.state(exe);stamps=resource.stamps(folder);stamp_time=stamp.stat().st_mtime_ns
            resource.timed(cmd,root,out/(config+'-cached.log'))
            assert integration.state(exe)==before and resource.stamps(folder)==stamps and stamp.stat().st_mtime_ns==stamp_time
            first=next(iter(resource.NAMES));bad=bytearray(oracle[first]);bad[0]^=1
            (folder/first).write_bytes(bad);(folder/'Toolbar.bmp').unlink()
            resource.timed(cmd,root,out/(config+'-repair.log'))
            assert resource.actual(folder)==oracle and integration.state(exe)==before
            # Missing stamp forces qualification even if the executable exists.
            stamp.unlink()
            resource.timed(cmd,root,out/(config+'-missing-stamp.log'))
            assert stamp.is_file() and integration.state(exe)['pe']['machine']==MACHINES[h] and resource.actual(folder)==oracle
            result['checks'][config]={'cached':True,'repair':True,'missing_stamp':True,'properties':props}
            save(out/'adoption.json',result)
        # Native products can run here; cross target runtime covered by native ARM64 lane.
        if h==arch:
            for config in ('release','debug'):
                profiles={label:trial.runtime(products[config+'-'+label],root,out/(config+'-runtime-'+label)) for label in ('reference','candidate')}
                assert profiles['reference']==profiles['candidate'];result[config+'_runtime']=profiles
        # Measure real incremental solution builds on the same path. Switch project
        # bytes once per observation and perform an unmeasured settling build first.
        # The candidate cache is restored to a timestamp newer than the project,
        # so the measured cached case does not charge a synthetic rewrite rebuild.
        # Instead compare two fixed paths via project mode from the qualified prior
        # run; here we require actual committed no-op builds without timing claims.
        project.write_bytes(committed)
        for config in ('Release','Debug'):
            props=properties(root,arch,config);exe=Path(props['ResourceToolExe']);stamp=Path(props['ResourceToolStamp'])
            cmd=['msbuild','JPEGsnoop.sln','/nologo','/v:quiet','/t:Build','/p:Configuration='+config,'/p:Platform='+arch]
            resource.timed(cmd,root,out/(config+'-settle.log'))
            folder=root/arch/config/'embedded-images';stamps=resource.stamps(folder);tool=integration.state(exe)
            product_dir=root/arch/config
            product_files=list(product_dir.glob('*.exe'));assert len(product_files)==1
            product=product_files[0];product_state=(sha(product.read_bytes()),product.stat().st_mtime_ns)
            times=[]
            for i in range(8):
                times.append(resource.timed(cmd,root,out/f'{config}-actual-{i}.log'))
                assert resource.actual(folder)==oracle and resource.stamps(folder)==stamps and integration.state(exe)==tool
                assert (sha(product.read_bytes()),product.stat().st_mtime_ns)==product_state
                result['invocations']+=1
            result['checks'][config]['actual_cached_seconds']=times
        result['status']='PASS';save(out/'adoption.json',result)
        print('Native resource adoption '+json.dumps({'status':'PASS','lane':lane,'invocations':result['invocations'],'checks':result['checks']}),flush=True)
    finally:
        project.write_bytes(committed);assert project.read_bytes()==committed;gate(root)
def cross(root,out):
    cur=Path(__file__).resolve().parents[1];source=gate(cur);oracle=resource.expected(cur)
    prior=resource.load(root/'prior'/'comparison.json')
    assert prior['status']=='PASS' and prior['decision']=='ADOPTION_TRIAL_ELIGIBLE' and not prior['errors']
    assert prior['source']['project_sha256']==source['old_project'] and prior['retained_invocations']==216 and prior['fresh_invocations']==576
    result={'status':'REVIEW','source':source,'retained_host_target_invocations':792,'retained_resource_timings':144,'retained_application_timings':15056,'lanes':{},'errors':[]}
    for lane,(h,arch) in LANES.items():
        try:
            f=root/lane;q=resource.load(f/'adoption.json')
            assert q['status']=='PASS' and q['source']==source and q['lane']==lane and (q['host'],q['target'])==(h,arch)
            assert q['assets']==resource.manifest(oracle) and q['invocations']==16
            lane_result={}
            for config in ('Release','Debug'):
                prefix=config.lower();a,b=(q['builds'][prefix+'-'+label] for label in ('reference','candidate'))
                check_pair(a,b,arch,config)
                assert a['tool'] is None and b['tool']['pe']['machine']==MACHINES[h]
                for label in ('reference','candidate'):assert resource.actual(f/(prefix+'-'+label)/'assets')==oracle
                checks=q['checks'][config]
                assert checks['cached'] and checks['repair'] and checks['missing_stamp'] and checks['properties']['ResourceHostPlatform']==h
                assert len(checks['actual_cached_seconds'])==8 and all(math.isfinite(x) and x>0 for x in checks['actual_cached_seconds'])
                if h==arch:assert q[prefix+'_runtime']['reference']==q[prefix+'_runtime']['candidate']
                lane_result[config]={'bytes':b['pe']['bytes'],'resources':129,'host_machine':b['tool']['pe']['machine'],'product_machine':b['pe']['machine'],'actual_cached_seconds':checks['actual_cached_seconds']}
            result['lanes'][lane]=lane_result
        except Exception:result['errors'].append(lane+' '+traceback.format_exc())
    result['status']='PASS' if not result['errors'] else 'REVIEW'
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('Native resource adoption cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS'
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--lane',choices=tuple(LANES),required=True)
        a=p.parse_args();native(a.out,a.lane)
