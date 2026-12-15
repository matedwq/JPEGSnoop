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
    changed=subprocess.check_output(['git','diff','--name-only',PIN,'HEAD','--',*PRODUCTION_PATHS],cwd=ROOT,text=True).splitlines()
    assert set(changed)=={'source/SnoopConfig.cpp','source/NativeRegistry.h'},changed
    subprocess.run(['git','diff','--exit-code','HEAD','--',*PRODUCTION_PATHS],cwd=ROOT,check=True)
    assert (ROOT/'source/NativeRegistry.h').read_bytes()==(ROOT/'tests/P21NativeRegistry.h').read_bytes()
    return {'baseline':PIN,'changed':sorted(changed),'sha256':{p:pgo.fileinfo(ROOT/p)['sha256'] for p in changed}}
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
    print('P2.1c1 exact RegistryStore schema and scoped source change PASS',flush=True)
def verify_log(s):
    lines=s.splitlines()
    cases=['defaults','legacy_limit','legacy_equal','new_override','invalid_0','invalid_129','invalid_4294967295','unicode_sentinels']
    assert [l[5:] for l in lines if l.startswith('CASE ')]==cases
    assert [l for l in lines if l.startswith('PASS ')]==['PASS dirty_skip','PASS cache_force_missing','PASS missing_max_mib_pair','PASS explicit_equal_units','PASS zero_unlimited','PASS malformed_config','PASS access_denied','PASS isolated_cleanup','PASS registry_baseline']
    obs=[l for l in lines if l.startswith('OBS ')]
    assert len(obs)==5 and obs[:2]==['OBS legacy_missing 1 731 731','OBS legacy_equal 1 731 731']
    assert obs[2] in ('OBS short_string 4100 rejected','OBS short_string 41000000 normalized')
    assert obs[3:]==['OBS embedded_nul 4100000042000000 rejected','OBS wrong_type 2a000000 rejected']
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
    return {'cases':len(cases),'fields':len(rows),'stored_values':len(cases)*len(rows),'extra_checks':9,'legacy_migration_observations':2,'malformed_observations':3,'short_string':obs[2]}
def native(out,arch,reference,verdict,service):
    assert os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    assert os.environ.get('RUNNER_ARCH','').upper()==arch.upper()
    preflight()
    old=reference_log(reference,verdict,service,arch)
    out=out.resolve();out.mkdir(parents=True)
    # Minimal native MFC console harness; uses original translation units.
    # Same v145/stdcpp23/static runtime as product, no production or PGO changes.
    files=[ROOT/'tests/P21RegistryIntegration.cpp',ROOT/'source/Registry.cpp',ROOT/'source/SnoopConfig.cpp']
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
    compare_cases(old,log)
    assert gate()
    save(out/'report.json',{'status':'PASS','arch':arch,'source':gate(),'schema':info,'reference_log':pgo.fileinfo(reference/'registry.log'),'log':pgo.fileinfo(out/'registry.log'),'harness':pgo.fileinfo(exe)})
    print('P2.1a native '+json.dumps(info),flush=True)
def reference_log(folder,verdict,service,arch):
    v=pgo.load(verdict/'comparison.json');s=pgo.load(service/'comparison.json')
    q=pgo.load(folder/'report.json')
    assert v['status']=='PASS' and v['decision']=='NATIVE_REGISTRY_SERVICE_TRIAL_ELIGIBLE' and not v['errors']
    assert s['status']=='PASS' and s['decision']=='REGISTRY_INTEGRATION_TRIAL_ELIGIBLE' and not s['errors']
    assert s['reference_run']==49448160936 and s['source']==v['source']
    assert q==v['architectures'][arch] and q['status']=='PASS'
    assert q['log']==pgo.fileinfo(folder/'registry.log')=={'bytes':31965,'sha256':'ac91439c7cf455de1c8e4ef451ccd0aca9ecb5e26467fa2bd221d3056e19c73a'}
    assert s['architectures'][arch]['reference_log']==q['log']
    return (folder/'registry.log').read_text(encoding='ascii')
def compare_cases(old,new):
    def extract(s):
        lines=s.splitlines()
        return {l[5:]:lines[i+1:i+37] for i,l in enumerate(lines) if l.startswith('CASE ')}
    a,b=extract(old),extract(new);assert a.keys()==b.keys()
    changes=[]
    maxkey='General\\BatchMaxExportValue'.encode('utf-16-le').hex()
    for case in a:
        for i,(x,y) in enumerate(zip(a[case],b[case])):
            if x!=y:
                assert case in ('legacy_limit','legacy_equal') and x==maxkey+' DWORD c8000000' and y==maxkey+' DWORD db020000',(case,x,y)
                changes.append(case)
    assert changes==['legacy_limit','legacy_equal'],changes
# Retain native reports unchanged. Their old gate hashed checkout bytes,
# which may have CRLF on Windows and LF on Linux. Prove those exact native
# bytes from the pinned Git blobs, rather than dropping source verification.
NATIVE_RUN=49459651876
NATIVE_COMMIT='f94321c6db5d2e77541e0daf26a62433d3c4cbb1'
NATIVE_SHA={
    'source/NativeRegistry.h':'149057ceebbd3a5ef9ce57f19bdaa494a368fa1b53331b65a5b1737bea79ecf5',
    'source/SnoopConfig.cpp':'ed0ce10d01fa14ba3877324eabcd5d24998636f798dd44a0b156536af16cbd49',
}
NATIVE_LOG={'bytes':32173,'sha256':'e07382997e81a116bde41b115456317eb1d6530bfaf4b6523eeb1465765f0933'}
NATIVE_HARNESS={
    'x64':{'bytes':6520320,'sha256':'baab940ca1b51ca652dc99f72273e3fe65d01ecd83a11b5e298cadc1eda6d0a7'},
    'ARM64':{'bytes':9302528,'sha256':'da73f5ef6e31a10a3c33d1b25006dce0bff9cb7e793c8cc51330348586454e2b'},
}
def source_evidence():
    local=gate()
    subprocess.run(['git','diff','--exit-code',NATIVE_COMMIT,'HEAD','--',*PRODUCTION_PATHS],cwd=ROOT,check=True)
    def lf(b):
        n=b.replace(b'\r\n',b'\n')
        assert b'\r' not in n
        return n
    def sha(b):return hashlib.sha256(b).hexdigest()
    proof={}
    for p in local['changed']:
        raw=subprocess.check_output(['git','show',NATIVE_COMMIT+':'+p],cwd=ROOT)
        current=(ROOT/p).read_bytes()
        canonical=lf(raw)
        assert lf(current)==canonical,(p,'non-EOL difference')
        assert sha(current)==local['sha256'][p]
        crlf=canonical.replace(b'\n',b'\r\n')
        assert sha(crlf)==NATIVE_SHA[p],(p,'native hash not reproduced',sha(crlf),NATIVE_SHA[p])
        proof[p]={'git_blob_sha256':sha(raw),'canonical_lf_sha256':sha(canonical),
                  'windows_crlf_sha256':sha(crlf),'checkout_sha256':sha(current)}
    assert any(v['checkout_sha256']!=v['windows_crlf_sha256'] for v in proof.values()),'Expected Linux/Windows EOL distinction absent'
    native={'baseline':PIN,'changed':local['changed'],'sha256':NATIVE_SHA}
    return local,native,proof
def cross(root,out):
    source,native_source,proof=source_evidence();results={}
    for arch in ('x64','ARM64'):
        f=root/arch;q=pgo.load(f/'report.json')
        assert q['status']=='PASS' and q['arch']==arch and q['source']==native_source
        assert q['harness']==NATIVE_HARNESS[arch]
        assert q['log']==NATIVE_LOG
        assert not (f/'stderr.log').read_bytes()
        assert q['log']==pgo.fileinfo(f/'registry.log')
        log=(f/'registry.log').read_text(encoding='ascii')
        assert q['schema']==verify_log(log)
        old=reference_log(root/('legacy-'+arch),root/'verdict',root/'service',arch)
        assert q['reference_log']==pgo.fileinfo(root/('legacy-'+arch)/'registry.log')
        compare_cases(old,log)
        results[arch]=q
    # Only the documented OS normalization observation may differ. Verify
    # raw bytes/status per lane first; all remaining observations must match.
    def comparable(arch):
        return [l for l in (root/arch/'registry.log').read_text(encoding='ascii').splitlines()
                if not l.startswith('OBS short_string ')]
    assert comparable('x64')==comparable('ARM64')
    assert (root/'x64/registry.log').read_bytes()==(root/'ARM64/registry.log').read_bytes()
    out.parent.mkdir(parents=True,exist_ok=True)
    result={'status':'PASS','decision':'REGISTRY_SETTINGS_FUNCTIONAL_PASS','source':source,'native_source':native_source,'native_run':NATIVE_RUN,'native_commit':NATIVE_COMMIT,'source_evidence':proof,'architectures':results,'errors':[]}
    save(out,result)
    print('P2.1c1b registry cross '+json.dumps(result),flush=True)
if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        a=argparse.ArgumentParser();a.add_argument('--arch',choices=('x64','ARM64'),required=True);a.add_argument('--out',type=Path,required=True)
        for k in ('reference','verdict','service'):a.add_argument('--'+k,type=Path,required=True)
        v=a.parse_args();native(v.out,v.arch,v.reference,v.verdict,v.service)
