"""P2.2b independent native MD5 core, exact legacy oracle on both Windows
architectures plus a portable Linux build. No product integration yet.
"""
import argparse,hashlib,json,os,subprocess,sys
from pathlib import Path
from xml.sax.saxutils import escape
import P22Md5Legacy as legacy
import P14PgoPipeline as pgo
from P13NetworkPEDiagnosis import save
from P11DependencyBaseline import PRODUCTION_PATHS
ROOT=Path(__file__).resolve().parents[1]
PIN='898cd90f711e2573b70658295c6ff6db02b6b18f'
RUN=49509207119
VERDICT={'bytes':39178,'sha256':'69120136725a13c7d81ee43889abac7a2cdb7536dbb10f5f17562b62f9c6d2d9'}
LOG={'bytes':29957,'sha256':'c057190e91296c91af5e2b61c9d6b83b8fe8f6c772d122c26ec6be4c2e192d18'}
FIXTURE={'bytes':2526475,'sha256':'064b7524738b4ef61af4ea6c2440776a0815b105aa423786459ef3acb8e49634'}
REPORTS={'x64':{'bytes':28772,'sha256':'dcaa4d9b9618291025e4ff47420bdf577926a6f43c58af9a2b6addb0dc2127af'},
         'ARM64':{'bytes':25678,'sha256':'32102576a494b3ee963bb8aab124c99e3e9918677dceb51c5acd1a0316dbac9e'}}
SOURCES=('tests/P22NativeMd5.h','tests/P22NativeMd5.cpp')
def gate(root):
    git=legacy.fresh.product.git
    assert not git('diff','--name-only',PIN,'HEAD','--',*PRODUCTION_PATHS)
    assert not git('status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS,*SOURCES)
    assert pgo.fileinfo(root/'verdict/comparison.json')==VERDICT
    q=pgo.load(root/'verdict/comparison.json')
    assert q['status']=='PASS' and q['decision']=='MD5_NATIVE_TRIAL_ELIGIBLE'
    assert q['registry_decision']=='REGISTRY_ADOPTED_EXACT_PGO' and not q['errors']
    assert set(q['architectures'])==set(REPORTS)
    for a,v in q['architectures'].items():
        assert v['log']==LOG and v['md5']=={'cases':366,'standard':142,'legacy_seeded':224,'length_carry_bytes':537919488,'digest32_display_parity':True}
        assert v['selected']=={'bytes':legacy.fresh.P2[a]['product'][0],'sha256':legacy.fresh.P2[a]['product'][1]}
    result={}
    for path in SOURCES:
        raw=git('show','HEAD:'+path)
        assert raw.replace(b'\r\n',b'\n')==(ROOT/path).read_bytes().replace(b'\r\n',b'\n')
        result[path]=hashlib.sha256(raw).hexdigest()
    return q,result

def prior(root,arch,q):
    f=root/('old-'+arch);n=pgo.load(f/'baseline.json')
    assert pgo.fileinfo(f/'baseline.json')==REPORTS[arch]
    row=q['architectures'][arch]
    assert n['status']=='PASS' and n['architecture']==arch and n['source']==q['source']
    assert n['selected']==row['selected'] and n['md5']['schema']==row['md5']
    assert pgo.fileinfo(f/'md5/md5.log')==LOG==n['md5']['log']
    assert pgo.fileinfo(f/'md5/fixture.txt')==FIXTURE==n['md5']['fixture']
    assert n['md5']['schema']==legacy.verify((f/'md5/md5.log').read_text(encoding='ascii'))
    for key,name in (('signature_db','signature-db.bin'),('signature_variants','signature-variants.bin')):
        assert pgo.fileinfo(f/name)==n[key]==row[key]
    return f/'md5'

def build(out,arch):
    out.mkdir(parents=True)
    source=ROOT/SOURCES[1]
    if arch=='linux':
        exe=out/'Md5Native'
        cmd=['g++','-std=c++23','-O2','-Wall','-Wextra','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',str(source),'-o',str(exe)]
    else:
        vc=out/'Md5Native.vcxproj'
        vc.write_text(rf'''<?xml version="1.0" encoding="utf-8"?>
<Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
<ItemGroup Label="ProjectConfigurations"><ProjectConfiguration Include="Release|{arch}"><Configuration>Release</Configuration><Platform>{arch}</Platform></ProjectConfiguration></ItemGroup>
<PropertyGroup Label="Globals"><ProjectGuid>{{7DE48088-5AE7-433B-B90A-EED5608A6D21}}</ProjectGuid><WindowsTargetPlatformVersion>10.0</WindowsTargetPlatformVersion></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.Default.props"/>
<PropertyGroup Label="Configuration"><ConfigurationType>Application</ConfigurationType><PlatformToolset>v145</PlatformToolset><UseDebugLibraries>false</UseDebugLibraries></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.props"/>
<PropertyGroup><OutDir>$(ProjectDir)</OutDir><IntDir>$(ProjectDir)obj\</IntDir><TargetName>Md5Native</TargetName></PropertyGroup>
<ItemDefinitionGroup><ClCompile><PrecompiledHeader>NotUsing</PrecompiledHeader><RuntimeLibrary>MultiThreaded</RuntimeLibrary><LanguageStandard>stdcpp23</LanguageStandard><Optimization>MaxSpeed</Optimization><ExceptionHandling>Sync</ExceptionHandling><WarningLevel>Level4</WarningLevel><TreatWarningAsError>true</TreatWarningAsError><PreprocessorDefinitions>NDEBUG;_CONSOLE;%(PreprocessorDefinitions)</PreprocessorDefinitions></ClCompile><Link><SubSystem>Console</SubSystem></Link></ItemDefinitionGroup>
<ItemGroup><ClCompile Include="{escape(str(source))}"/></ItemGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.targets"/>
</Project>''',encoding='utf-8')
        exe=out/'Md5Native.exe'
        cmd=['msbuild',str(vc),'/m','/p:Configuration=Release','/p:Platform='+arch,'/v:minimal']
    with (out/'build.log').open('wb') as log:
        subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
    assert exe.is_file()
    if arch!='linux':
        assert pgo.machine(exe)==pgo.MACHINE[arch]
        # dumpbin is available in the native MSVC environment.
        cp=subprocess.run(['dumpbin','/dependents',str(exe)],capture_output=True,check=True)
        (out/'imports.txt').write_bytes(cp.stdout)
        imports=cp.stdout.decode('ascii',errors='replace').lower()
        assert not any(x in imports for x in ('mfc','atl.dll','vcruntime','msvcp','pgort'))
    return exe

def execute(exe,out,old,arch):
    legacy.fixture(out/'fixture.txt')
    assert pgo.fileinfo(out/'fixture.txt')==FIXTURE
    cp=subprocess.run([str(exe),str(out/'fixture.txt')],capture_output=True,timeout=240,cwd=out)
    (out/'md5.log').write_bytes(cp.stdout);(out/'stderr.log').write_bytes(cp.stderr)
    assert cp.returncode==0 and not cp.stderr,cp.stderr
    truth=(old/'md5.log').read_bytes()
    if arch=='linux':assert cp.stdout==truth.replace(b'\r\n',b'\n')
    else:assert cp.stdout==truth and pgo.fileinfo(out/'md5.log')==LOG
    return legacy.verify(cp.stdout.decode('ascii'))

def native(root,out,arch):
    assert os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    assert os.environ.get('RUNNER_ARCH','').upper()==arch.upper()
    q,source=gate(root);old=prior(root,arch,q)
    exe=build(out,arch);schema=execute(exe,out,old,arch)
    result={'status':'PASS','architecture':arch,'source':source,'legacy_verdict':VERDICT,'legacy_report':REPORTS[arch],
        'schema':schema,'log':pgo.fileinfo(out/'md5.log'),'fixture':pgo.fileinfo(out/'fixture.txt'),
        'exe':pgo.fileinfo(exe),'imports':pgo.fileinfo(out/'imports.txt')}
    assert gate(root)==(q,source)
    save(out/'native.json',result)
    print('P2.2b native MD5 '+json.dumps(result),flush=True)

def cross(root,out):
    q,source=gate(root);rows={};logs=[]
    for arch in REPORTS:
        old=prior(root,arch,q);f=root/arch;n=pgo.load(f/'native.json')
        assert n['status']=='PASS' and n['architecture']==arch and n['source']==source
        assert n['legacy_verdict']==VERDICT and n['legacy_report']==REPORTS[arch]
        log=(f/'md5.log').read_bytes();logs.append(log)
        assert log==(old/'md5.log').read_bytes() and n['log']==pgo.fileinfo(f/'md5.log')==LOG
        assert n['schema']==legacy.verify(log.decode('ascii'))
        assert n['fixture']==pgo.fileinfo(f/'fixture.txt')==FIXTURE and not (f/'stderr.log').read_bytes()
        exe=f/'Md5Native.exe'
        assert n['exe']==pgo.fileinfo(exe) and pgo.machine(exe)==pgo.MACHINE[arch]
        assert n['imports']==pgo.fileinfo(f/'imports.txt')
        assert not any(x in (f/'imports.txt').read_text(errors='replace').lower() for x in ('mfc','atl.dll','vcruntime','msvcp','pgort'))
        rows[arch]=n
    assert logs[0]==logs[1]
    linux=out.parent/'linux';exe=build(linux,'linux')
    schema=execute(exe,linux,root/'old-x64/md5','linux')
    assert schema==rows['x64']['schema']==rows['ARM64']['schema']
    result={'status':'PASS','decision':'MD5_INTEGRATION_TRIAL_ELIGIBLE','legacy_run':RUN,
            'legacy_verdict':VERDICT,'source':source,'architectures':rows,
            'linux':{'status':'PASS','ubsan':True,'schema':schema,'log':pgo.fileinfo(linux/'md5.log'),'exe':pgo.fileinfo(exe)},'errors':[]}
    save(out,result);print('P2.2b native MD5 cross '+json.dumps(result),flush=True)

if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]).resolve(),Path(sys.argv[3]).resolve())
    else:
        p=argparse.ArgumentParser()
        for k in ('inputs','out'):p.add_argument('--'+k,type=Path,required=True)
        p.add_argument('--arch',choices=tuple(REPORTS),required=True)
        a=p.parse_args();native(a.inputs.resolve(),a.out.resolve(),a.arch)
