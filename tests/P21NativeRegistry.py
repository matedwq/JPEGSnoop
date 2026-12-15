"""P2.1b: exact legacy fixture replay and independent native service qualification."""
import argparse,json,os,subprocess,sys
from pathlib import Path
from xml.sax.saxutils import escape
import P21RegistryBaseline as legacy
import P14PgoPipeline as pgo
from P13NetworkPEDiagnosis import save
ROOT=Path(__file__).resolve().parents[1]
RUN=49448160936
LOG={'bytes':31965,'sha256':'ac91439c7cf455de1c8e4ef451ccd0aca9ecb5e26467fa2bd221d3056e19c73a'}
CHECKS=['missing_no_create','dword_boundaries','unicode_empty_long','wrong_type_dword_length','malformed_strings','invalid_arguments_size','access_denied_no_mutation','distinguish_missing_equal_zero','isolated_cleanup','native_registry']
def reference(folder,verdict,arch):
    v=pgo.load(verdict/'comparison.json')
    assert v['status']=='PASS' and v['decision']=='NATIVE_REGISTRY_SERVICE_TRIAL_ELIGIBLE' and not v['errors']
    assert v['source']==legacy.gate() and set(v['architectures'])=={'x64','ARM64'}
    q=pgo.load(folder/'report.json')
    assert q==v['architectures'][arch] and q['status']=='PASS' and q['arch']==arch
    assert q['log']==LOG==pgo.fileinfo(folder/'registry.log')
    s=(folder/'registry.log').read_text(encoding='ascii')
    assert legacy.verify_log(s)==q['schema']
    rows=[];lines=s.splitlines()
    for i,l in enumerate(lines):
        if l.startswith('CASE '):rows.extend(lines[i:i+37])
    assert len(rows)==296
    return '\n'.join(rows)+'\n'
def verify_log(s,fixture):
    assert s==fixture+''.join('PASS '+k+'\n' for k in CHECKS)
    return {'cases':8,'fields':36,'stored_values':288,'edge_checks':len(CHECKS)}
def preflight():
    legacy.preflight()
    assert len(CHECKS)==10
    header=(ROOT/'tests/P21NativeRegistry.h').read_text()
    assert '#include <windows.h>' in header and 'afx' not in header.lower() and 'CString' not in header
    print('P2.1b frozen production and independent Win32 service preflight PASS',flush=True)
def native(folder,verdict,out,arch):
    assert os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    assert os.environ.get('RUNNER_ARCH','').upper()==arch.upper()
    preflight();fixture=reference(folder,verdict,arch)
    out=out.resolve();out.mkdir(parents=True)
    (out/'fixture.txt').write_text(fixture,encoding='ascii',newline='\n')
    file=escape(str(ROOT/'tests/P21NativeRegistryTest.cpp'))
    project=rf'''<?xml version="1.0" encoding="utf-8"?>
<Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
<ItemGroup Label="ProjectConfigurations"><ProjectConfiguration Include="Release|{arch}"><Configuration>Release</Configuration><Platform>{arch}</Platform></ProjectConfiguration></ItemGroup>
<PropertyGroup Label="Globals"><ProjectGuid>{{4DD84DC7-05CA-4DCC-B52B-75EED4A0CB13}}</ProjectGuid><WindowsTargetPlatformVersion>10.0</WindowsTargetPlatformVersion></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.Default.props"/>
<PropertyGroup Label="Configuration"><ConfigurationType>Application</ConfigurationType><PlatformToolset>v145</PlatformToolset><UseOfMfc>false</UseOfMfc><CharacterSet>Unicode</CharacterSet><UseDebugLibraries>false</UseDebugLibraries></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.props"/>
<PropertyGroup><OutDir>$(ProjectDir)bin\</OutDir><IntDir>$(ProjectDir)obj\</IntDir><TargetName>NativeRegistryTest</TargetName></PropertyGroup>
<ItemDefinitionGroup><ClCompile><PrecompiledHeader>NotUsing</PrecompiledHeader><RuntimeLibrary>MultiThreaded</RuntimeLibrary><LanguageStandard>stdcpp23</LanguageStandard><Optimization>MaxSpeed</Optimization><ExceptionHandling>Sync</ExceptionHandling><PreprocessorDefinitions>NDEBUG;_CONSOLE;%(PreprocessorDefinitions)</PreprocessorDefinitions></ClCompile><Link><SubSystem>Console</SubSystem><AdditionalDependencies>Advapi32.lib;%(AdditionalDependencies)</AdditionalDependencies></Link></ItemDefinitionGroup>
<ItemGroup><ClCompile Include="{file}"/></ItemGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.targets"/>
</Project>'''
    vc=out/'NativeRegistryTest.vcxproj';vc.write_text(project,encoding='utf-8')
    with (out/'build.log').open('wb') as log:
        subprocess.run(['msbuild',str(vc),'/m','/p:Configuration=Release','/p:Platform='+arch,'/v:minimal'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
    exe=out/'bin/NativeRegistryTest.exe';assert pgo.machine(exe)==pgo.MACHINE[arch]
    imports=subprocess.check_output(['dumpbin','/nologo','/dependents',str(exe)],text=True)
    (out/'imports.txt').write_text(imports,encoding='utf-8')
    assert not any(x in imports.lower() for x in ('mfc','atl','vcruntime','msvcp','pgort'))
    run=subprocess.run([str(exe),str(out/'fixture.txt')],cwd=out,capture_output=True,timeout=120)
    (out/'registry.log').write_bytes(run.stdout);(out/'stderr.log').write_bytes(run.stderr)
    assert run.returncode==0,run.stderr
    info=verify_log((out/'registry.log').read_text(encoding='ascii'),fixture)
    save(out/'report.json',{'status':'PASS','arch':arch,'source':legacy.gate(),'reference_run':RUN,'reference_log':LOG,'reference_verdict':pgo.fileinfo(verdict/'comparison.json'),'schema':info,'log':pgo.fileinfo(out/'registry.log'),'fixture':pgo.fileinfo(out/'fixture.txt'),'harness':pgo.fileinfo(exe),'imports':pgo.fileinfo(out/'imports.txt')})
    print('P2.1b native '+json.dumps(info),flush=True)
def cross(root,out):
    preflight();rows={}
    for arch in ('x64','ARM64'):
        f=root/arch;q=pgo.load(f/'report.json')
        fixture=reference(root/('legacy-'+arch),root/'verdict',arch)
        assert q['status']=='PASS' and q['arch']==arch and q['source']==legacy.gate()
        assert q['reference_run']==RUN and q['reference_log']==LOG and q['reference_verdict']==pgo.fileinfo(root/'verdict'/'comparison.json')
        assert q['fixture']==pgo.fileinfo(f/'fixture.txt') and (f/'fixture.txt').read_text(encoding='ascii')==fixture
        assert q['log']==pgo.fileinfo(f/'registry.log') and q['schema']==verify_log((f/'registry.log').read_text(encoding='ascii'),fixture)
        assert q['imports']==pgo.fileinfo(f/'imports.txt')
        assert not any(x in (f/'imports.txt').read_text().lower() for x in ('mfc','atl','vcruntime','msvcp','pgort'))
        rows[arch]=q
    assert (root/'x64/registry.log').read_bytes()==(root/'ARM64/registry.log').read_bytes()
    out.parent.mkdir(parents=True,exist_ok=True)
    result={'status':'PASS','decision':'REGISTRY_INTEGRATION_TRIAL_ELIGIBLE','source':legacy.gate(),'reference_run':RUN,'architectures':rows,'errors':[]}
    save(out,result);print('P2.1b registry cross '+json.dumps(result),flush=True)
if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        a=argparse.ArgumentParser();a.add_argument('--arch',choices=('x64','ARM64'),required=True)
        for k in ('reference','verdict','out'):a.add_argument('--'+k,type=Path,required=True)
        v=a.parse_args();native(v.reference,v.verdict,v.out,v.arch)
