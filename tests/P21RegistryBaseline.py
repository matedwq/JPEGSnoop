"""P2.1a: build and run the actual legacy registry code, compare both native lanes."""
import argparse,hashlib,json,os,re,subprocess,sys
from pathlib import Path
from xml.sax.saxutils import escape
ROOT=Path(__file__).resolve().parents[1]
PIN='d6e3dca75ba847cddd4dc404a3ebddb8e32a0022'
from P11DependencyBaseline import PRODUCTION_PATHS
import P14PgoPipeline as pgo
from P13NetworkPEDiagnosis import save
def gate():
    cmd=['git','diff','--exit-code',PIN,'HEAD','--',*PRODUCTION_PATHS]
    subprocess.run(cmd,cwd=ROOT,check=True)
    subprocess.run(['git','diff','--exit-code','HEAD','--',*PRODUCTION_PATHS],cwd=ROOT,check=True)
    return pgo.gate(ROOT)
def schema():
    s=(ROOT/'source/SnoopConfig.cpp').read_text(encoding='utf-8-sig')
    s=s[s.index('void CSnoopConfig::RegistryStore()'):s.index('void CSnoopConfig::RegistryLoadStr')]
    rows=re.findall(r'RegistryStore(Str|Bool|Uint)\(\s*_T\("([^"]+)"\),\s*(\w+)\);',s)
    assert len(rows)==36 and len({k for _,k,_ in rows})==36
    expected=''.join(f'FIELD_{t}(L"{k}", {v})\n' for t,k,v in rows)
    assert (ROOT/'tests/P21RegistrySchema.inl').read_text()==expected
    return rows
def preflight():
    gate();schema()
    print('P2.1a 36 exact RegistryStore fields, frozen source PASS',flush=True)
def verify_log(s):
    lines=s.splitlines()
    cases=['defaults','legacy_limit','legacy_equal','new_override','invalid_0','invalid_129','invalid_4294967295','unicode_sentinels']
    assert [l[5:] for l in lines if l.startswith('CASE ')]==cases
    assert [l for l in lines if l.startswith('PASS ')]==['PASS dirty_skip','PASS cache_force_missing','PASS access_denied','PASS isolated_cleanup','PASS registry_baseline']
    assert [l for l in lines if l.startswith('OBS ')]==['OBS legacy_missing 1 731 200','OBS legacy_equal 1 731 200']
    rows=schema()
    expected=[(k.replace('\\\\','\\').encode('utf-16-le').hex(),'SZ' if t=='Str' else 'DWORD') for t,k,_ in rows]
    for case in cases:
        i=lines.index('CASE '+case)+1
        actual=[]
        for l in lines[i:i+36]:
            k,t,v=l.split()
            data=bytes.fromhex(v)
            assert (t=='DWORD' and len(data)==4) or (t=='SZ' and len(data)>=2 and len(data)%2==0 and data[-2:]==b'\0\0')
            if t=='SZ':data[:-2].decode('utf-16-le')
            actual.append((k,t))
        assert actual==expected
    return {'cases':len(cases),'fields':len(rows),'stored_values':len(cases)*len(rows),'extra_checks':5,'legacy_migration_observations':2}
def native(out,arch):
    assert os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    assert os.environ.get('RUNNER_ARCH','').upper()==arch.upper()
    preflight()
    out=out.resolve();out.mkdir(parents=True)
    # Minimal native MFC console harness; uses original translation units.
    # Same v145/stdcpp23/static runtime as product, no production or PGO changes.
    files=[ROOT/'tests/P21RegistryBaseline.cpp',ROOT/'source/Registry.cpp',ROOT/'source/SnoopConfig.cpp']
    paths=''.join('<ClCompile Include="'+escape(str(p))+'"/>' for p in files)
    project=rf'''<?xml version="1.0" encoding="utf-8"?>
<Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
<ItemGroup Label="ProjectConfigurations"><ProjectConfiguration Include="Release|{arch}"><Configuration>Release</Configuration><Platform>{arch}</Platform></ProjectConfiguration></ItemGroup>
<PropertyGroup Label="Globals"><ProjectGuid>{{1F5A0C77-80C0-4860-94E3-20E95CF7C256}}</ProjectGuid><WindowsTargetPlatformVersion>10.0</WindowsTargetPlatformVersion></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.Default.props"/>
<PropertyGroup Label="Configuration"><ConfigurationType>Application</ConfigurationType><PlatformToolset>v145</PlatformToolset><UseOfMfc>Static</UseOfMfc><CharacterSet>Unicode</CharacterSet><UseDebugLibraries>false</UseDebugLibraries></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.props"/>
<PropertyGroup><OutDir>$(ProjectDir)bin\</OutDir><IntDir>$(ProjectDir)obj\</IntDir><TargetName>RegistryBaseline</TargetName></PropertyGroup>
<ItemDefinitionGroup><ClCompile><PrecompiledHeader>NotUsing</PrecompiledHeader><RuntimeLibrary>MultiThreaded</RuntimeLibrary><LanguageStandard>stdcpp23</LanguageStandard><Optimization>MaxSpeed</Optimization><ExceptionHandling>Sync</ExceptionHandling><PreprocessorDefinitions>NDEBUG;_CONSOLE;%(PreprocessorDefinitions)</PreprocessorDefinitions><AdditionalIncludeDirectories>{escape(str(ROOT/'source'))};{escape(str(ROOT/'tests'))};%(AdditionalIncludeDirectories)</AdditionalIncludeDirectories></ClCompile><Link><SubSystem>Console</SubSystem><AdditionalDependencies>Shlwapi.lib;Shell32.lib;Advapi32.lib;%(AdditionalDependencies)</AdditionalDependencies></Link></ItemDefinitionGroup>
<ItemGroup>{paths}</ItemGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.targets"/>
</Project>'''
    vc=out/'RegistryBaseline.vcxproj';vc.write_text(project,encoding='utf-8')
    with (out/'build.log').open('wb') as log:
        subprocess.run(['msbuild',str(vc),'/m','/p:Configuration=Release','/p:Platform='+arch,'/v:minimal'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
    exe=out/'bin/RegistryBaseline.exe';assert pgo.machine(exe)==pgo.MACHINE[arch]
    run=subprocess.run([str(exe)],cwd=out,capture_output=True,timeout=120)
    (out/'registry.log').write_bytes(run.stdout)
    (out/'stderr.log').write_bytes(run.stderr)
    assert run.returncode==0,run.stderr
    log=run.stdout.decode('ascii')
    info=verify_log(log)
    assert gate()
    save(out/'report.json',{'status':'PASS','arch':arch,'source':gate(),'schema':info,'log':pgo.fileinfo(out/'registry.log'),'harness':pgo.fileinfo(exe)})
    print('P2.1a native '+json.dumps(info),flush=True)
def cross(root,out):
    source=gate();results={}
    for arch in ('x64','ARM64'):
        f=root/arch;q=pgo.load(f/'report.json')
        assert q['status']=='PASS' and q['arch']==arch and q['source']==source
        assert q['log']==pgo.fileinfo(f/'registry.log')
        assert q['schema']==verify_log((f/'registry.log').read_text(encoding='ascii'))
        results[arch]=q
    assert (root/'x64/registry.log').read_bytes()==(root/'ARM64/registry.log').read_bytes()
    out.parent.mkdir(parents=True,exist_ok=True)
    result={'status':'PASS','decision':'NATIVE_REGISTRY_SERVICE_TRIAL_ELIGIBLE','source':source,'architectures':results,'errors':[]}
    save(out,result)
    print('P2.1a registry cross '+json.dumps(result),flush=True)
if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        a=argparse.ArgumentParser();a.add_argument('--arch',choices=('x64','ARM64'),required=True);a.add_argument('--out',type=Path,required=True)
        v=a.parse_args();native(v.out,v.arch)
