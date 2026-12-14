"""P1.4c1b: cached native resource generator, transient native-host integration."""
import argparse,json,os,platform,re,shutil,subprocess,sys,time,traceback
from pathlib import Path
import P14NativeResourceTrial as resource
import P14StableCpp23Trial as trial
import P14SignatureCacheArmCompact as compact
from P13NetworkPEDiagnosis import save,sha
CAPS={'x64':4605440,'ARM64':5448704}
ORDER=('reference','candidate','candidate','reference')
def patch(raw):
    target=rb'''<Target Name="BuildNativeResourceGenerator"
    Inputs="$(MSBuildProjectDirectory)\tests\P14NativeResourceGenerator.cpp;$(MSBuildProjectDirectory)\source\EmbeddedImages.h;$(MSBuildProjectFullPath);$(NativeResourceCompiler)"
    Outputs="$(NativeResourceCache)\NativeResourceGenerator.exe">
    <Error Condition="'$(NativeResourceCompiler)' == '' Or '$(NativeResourceCache)' == ''" Text="Native resource trial requires explicit host compiler and cache paths" />
    <MakeDir Directories="$(NativeResourceCache)" />
    <Exec Command="&quot;$(NativeResourceCompiler)&quot; /nologo /std:c++23 /MT /O2 /EHsc /W4 /Bv /Fo:&quot;$(NativeResourceCache)\generator.obj&quot; /Fe:&quot;$(NativeResourceCache)\NativeResourceGenerator.exe&quot; &quot;$(MSBuildProjectDirectory)\tests\P14NativeResourceGenerator.cpp&quot;" />
    <Exec Command="&quot;$(NativeResourceCache)\NativeResourceGenerator.exe&quot; --self-test" />
  </Target>
  <Target Name="PrepareEmbeddedImages" BeforeTargets="ResourceCompile" DependsOnTargets="BuildNativeResourceGenerator">
    <Exec Command="&quot;$(NativeResourceCache)\NativeResourceGenerator.exe&quot; &quot;$(IntDir)embedded-images&quot;" />
  </Target>'''
    result,n=re.subn(rb'<UsingTask TaskName="ExpandEmbeddedImages"[\s\S]*?</Target>',lambda _:target,raw)
    assert n==1 and b'RoslynCodeTaskFactory' not in result
    return result
def load(p):return resource.load(p)
def state(exe):
    return {'mtime_ns':exe.stat().st_mtime_ns,'sha256':sha(exe.read_bytes()),'bytes':exe.stat().st_size,'pe':resource.console_pe(exe)}
def verify_build(row,other,arch):
    compact.same(row['compiler'],other['compiler'],'Release')
    assert row['dlls']==other['dlls']
    a,b=row['pe'],other['pe']
    assert a['machine']==b['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
    assert a['bytes']==b['bytes']<=CAPS[arch]
    assert a['resources']==b['resources'] and len(a['resources'])==129
    assert a['sections']==b['sections'] and a['map_symbols_sha256']==b['map_symbols_sha256']
def native(out,arch,name):
    root=Path(__file__).resolve().parents[1];out=out.resolve();out.mkdir(parents=True,exist_ok=True)
    source=resource.gate(root);oracle=resource.expected(root)
    project=root/'JPEGsnoop.vcxproj';original=project.read_bytes();candidate=patch(original)
    cache=out/'tool-cache';exe=cache/'NativeResourceGenerator.exe'
    assert not cache.exists()
    compiler=Path(shutil.which('cl')).resolve()
    assert compiler.is_file()
    assert os.environ.get('VCToolsVersion','').startswith('14.52.')
    os.environ['NativeResourceCompiler']=str(compiler)
    os.environ['NativeResourceCache']=str(cache)
    result={'status':'RUNNING','source':source,'architecture':arch,'host':platform.processor(),
            'compiler_path':str(compiler),'compiler_version':os.environ['VCToolsVersion'],
            'assets':resource.manifest(oracle),'builds':[],'checks':{}}
    save(out/'integration.json',result)
    target=['msbuild','JPEGsnoop.vcxproj','/nologo','/v:quiet','/t:PrepareEmbeddedImages','/p:Configuration=Release','/p:Platform='+arch]
    folder=root/arch/'Release'/'embedded-images'
    original_state=None
    products={}
    try:
        for i,label in enumerate(ORDER):
            data=original if label=='reference' else candidate
            if project.read_bytes()!=data:project.write_bytes(data)
            key=f'{i}-{label}'
            before=state(exe) if exe.exists() else None
            t=time.perf_counter()
            snap=trial.snapshot(root,arch,name,out,key)
            elapsed=time.perf_counter()-t
            f=out/key
            assert resource.actual(folder)==oracle
            evidence=f/'assets';evidence.mkdir()
            for filename,raw in resource.actual(folder).items():(evidence/filename).write_bytes(raw)
            current=state(exe) if exe.exists() else None
            if i==0:assert before is None and current is None
            elif i==1:
                assert before is None and current is not None
                assert current['pe']['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
                original_state=current
            else:assert before==current==original_state
            compiler_rows=trial.capture(root/arch/'Release','candidate','Release',f/'product-compiler')
            row={'label':label,'key':key,'rebuild_seconds_including_snapshot':elapsed,'pe':snap[0],
                 'dlls':trial.imports(f/'product.exe',f),'compiler':compiler_rows,'tool_before':before,'tool_after':current}
            product=f/(name+'.exe');shutil.copyfile(f/'product.exe',product);products[key]=product
            stamps=resource.stamps(folder)
            seconds=resource.timed(['msbuild','JPEGsnoop.sln','/nologo','/v:quiet','/t:Build','/p:Configuration=Release','/p:Platform='+arch],root,f/'incremental.log')
            assert resource.actual(folder)==oracle and resource.stamps(folder)==stamps
            assert (state(exe) if exe.exists() else None)==current
            row['incremental_seconds']=seconds
            row['incremental_assets_unchanged']=True
            result['builds'].append(row)
            if i:verify_build(result['builds'][0],row,arch)
            save(out/'integration.json',result)
            print('Native resource full build '+json.dumps({k:v for k,v in row.items() if k not in ('pe','compiler','dlls')}),flush=True)
            if i==2:
                # Tool cache persists across complete Rebuild; test both input invalidations.
                for label2,path in (('header',root/'source/EmbeddedImages.h'),('source',root/'tests/P14NativeResourceGenerator.cpp')):
                    old_stat=path.stat();old_hash=sha(path.read_bytes());prior=state(exe)
                    time.sleep(1.1)
                    try:
                        os.utime(path,None)
                        assert path.stat().st_mtime_ns>prior['mtime_ns']
                        resource.timed(target,root,out/('invalidate-'+label2+'.log'))
                        rebuilt=state(exe)
                        assert rebuilt['mtime_ns']>prior['mtime_ns']
                        assert resource.actual(folder)==oracle and resource.stamps(folder)==stamps
                    finally:os.utime(path,ns=(old_stat.st_atime_ns,old_stat.st_mtime_ns))
                    assert sha(path.read_bytes())==old_hash
                    resource.timed(target,root,out/('cached-'+label2+'.log'))
                    assert state(exe)==rebuilt and resource.actual(folder)==oracle and resource.stamps(folder)==stamps
                    result['checks'][label2]={'before':prior,'after':rebuilt,'cached_after':True}
                prior=state(exe)
                first=next(iter(resource.NAMES));bad=bytearray(oracle[first]);bad[0]^=1
                (folder/first).write_bytes(bad);(folder/'Toolbar.bmp').unlink()
                resource.timed(target,root,out/'repair-assets.log')
                assert resource.actual(folder)==oracle and state(exe)==prior
                result['checks']['repair_assets_without_tool_rebuild']=True
                exe.unlink()
                resource.timed(target,root,out/'missing-tool.log')
                assert resource.actual(folder)==oracle
                original_state=state(exe)
                assert original_state['pe']['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
                result['checks']['missing_tool_rebuilt']=original_state
                save(out/'integration.json',result)
        assert set(result['checks'])=={'header','source','repair_assets_without_tool_rebuild','missing_tool_rebuilt'}
        # Actual product smoke, using same path for fixtures, compare original/candidate.
        profiles={label:trial.runtime(products[key],root,out/('runtime-'+label)) for label,key in (('reference','0-reference'),('candidate','1-candidate'))}
        assert profiles['reference']==profiles['candidate']
        result['runtime']=profiles
        result['status']='PASS_EXPERIMENT'
        save(out/'integration.json',result)
        print('Native resource integration '+json.dumps({'status':result['status'],'arch':arch,'checks':list(result['checks']),'builds':[{k:x[k] for k in ('key','rebuild_seconds_including_snapshot','incremental_seconds')} for x in result['builds']]}),flush=True)
    finally:
        project.write_bytes(original)
        assert project.read_bytes()==original
        resource.gate(root)
def cross(root,out):
    cur=Path(__file__).resolve().parents[1];source=resource.gate(cur);oracle=resource.expected(cur)
    prior=load(root/'prior'/'comparison.json')
    assert prior['status']=='PASS_EXPERIMENT' and prior['decision']=='INTEGRATION_TRIAL_ELIGIBLE' and prior['source']==source and prior['invocations']==144
    result={'status':'REVIEW','source':source,'retained_timings':15056,'retained_resource_timings':144,'architectures':{},'errors':[]}
    for arch in ('x64','ARM64'):
        try:
            f=root/arch;q=load(f/'integration.json')
            assert q['status']=='PASS_EXPERIMENT' and q['source']==source and q['architecture']==arch
            assert q['assets']==resource.manifest(oracle) and q['compiler_version'].startswith('14.52.')
            assert [b['label'] for b in q['builds']]==list(ORDER)
            rows=q['builds']
            assert rows[0]['tool_before'] is None and rows[0]['tool_after'] is None and rows[1]['tool_before'] is None
            assert rows[1]['tool_after']==rows[2]['tool_before']==rows[2]['tool_after']
            assert rows[3]['tool_before']==rows[3]['tool_after']==q['checks']['missing_tool_rebuilt']
            for b in rows:
                verify_build(rows[0],b,arch)
                assert resource.actual(f/b['key']/'assets')==oracle
                assert b['incremental_assets_unchanged'] and b['rebuild_seconds_including_snapshot']>0 and b['incremental_seconds']>0
            for key in ('header','source'):
                check=q['checks'][key]
                assert check['after']['mtime_ns']>check['before']['mtime_ns'] and check['cached_after']
                assert check['after']['pe']['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
            assert q['checks']['repair_assets_without_tool_rebuild'] is True
            assert q['runtime']['reference']==q['runtime']['candidate']
            result['architectures'][arch]={'status':'PASS_EXPERIMENT','product_bytes':rows[0]['pe']['bytes'],'resources':129,'builds':[{k:b[k] for k in ('key','rebuild_seconds_including_snapshot','incremental_seconds')} for b in rows],'checks':q['checks']}
        except Exception:result['errors'].append(arch+' '+traceback.format_exc())
    result['status']='PASS_EXPERIMENT' if not result['errors'] else 'REVIEW'
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('Native resource integration cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS_EXPERIMENT'
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--arch',choices=('x64','ARM64'),required=True);p.add_argument('--name',required=True)
        a=p.parse_args();native(a.out,a.arch,a.name)
