"""P2.1c4 exact Registry selection / P2.2a MD5 legacy compatibility oracle.
No product source, historical gate or default release entry changes.
"""
import argparse,hashlib,json,os,shutil,subprocess,sys
from pathlib import Path
from xml.sax.saxutils import escape
import P21RegistryCompactPerformance as fresh
import P21RegistryCompactFinalControl as final
import P14PgoPipeline as pgo
from P13NetworkPEDiagnosis import save
from P11DependencyBaseline import PRODUCTION_PATHS
ROOT=Path(__file__).resolve().parents[1]
PIN='c21788b0e4c52776245754cb8813cfd63303ad26'
FINAL_RUN=49506640079
FINAL_INFO={'bytes':15545,'sha256':'b981015a92b1b601d232a328923b95f171a8b0fc54b43837336e362c06e51382'}
def approval(root):
    source=fresh.gate(root)
    assert not fresh.product.git('diff','--name-only',PIN,'HEAD','--',*PRODUCTION_PATHS)
    f=root/'final/comparison.json';assert pgo.fileinfo(f)==FINAL_INFO
    q=pgo.load(f)
    assert q['status']=='PASS_EXPERIMENT' and q['decision']=='REGISTRY_ADOPTION_ELIGIBLE' and not q['errors']
    assert q['source']==source and q['qualified_run']==fresh.RUN and q['native_runs']==fresh.RUNS
    assert q['retained_run']==final.PRIOR and q['retained_invocations']==7904 and q['new_invocations']==1152
    assert q['size_policy']['approved_delta_bytes']==final.APPROVED and q['size_policy']['absolute_cap_unchanged']
    assert set(q['architectures'])==set(fresh.RUNS)
    for arch,a in q['architectures'].items():
        assert a['eligible'] and a['speed_pass'] and a['size_pass'] and a['size_exception_approved']
        assert a['product_delta_bytes']==final.APPROVED[arch]
        for group,count in (('batch',8),('signature',2),('mixed',3),('gui',2)):
            assert len(a[group])==count and all(v['status']=='PASS' for v in a[group].values())
        for kind in ('product','harness'):
            assert a['hashes'][kind]=={'C':fresh.P1[arch][kind][1],'D':fresh.P2[arch][kind][1]}
    return q

RFC=[(b'','d41d8cd98f00b204e9800998ecf8427e'),(b'a','0cc175b9c0f1b6a831c399e269772661'),
     (b'abc','900150983cd24fb0d6963f7d28e17f72'),(b'message digest','f96b697d7cb7938d525a2f31aaf161d0'),
     (b'abcdefghijklmnopqrstuvwxyz','c3fcd3d76192e4007dfb496cca67e13b'),
     (b'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789','d174ab98d277d9f5a5611c2c9f419d9f'),
     (b'1234567890'*8,'57edf4a22be3c955ac49da2e2107b67a')]
def cases():
    rows=[]
    for i,(data,digest) in enumerate(RFC):
        assert hashlib.md5(data,usedforsecurity=False).hexdigest()==digest
        for chunk in (1,7,64,1024):rows.append((f'rfc-{i}-{chunk}',0,chunk,1,data))
    for n in (0,1,2,3,31,32,54,55,56,57,63,64,65,119,120,121,127,128,129,255,256,257,1023,1024,1025,4095,4096,4097):
        data=bytes((i*131+(i>>3)*17+n)&255 for i in range(n))
        for seed in (0,1,0xffffffff):
            for chunk in (1,7,64,257):rows.append((f'bin-{n}-{seed}-{chunk}',seed,chunk,1,data))
    rows.append(('million-a',0,1000,1000,b'a'*1000))
    # 512 MiB + 1 MiB: exercises overflow of the low 32-bit bit counter.
    rows.append(('length-carry',0,1048576,513,bytes(range(256))*4096))
    return rows

def fixture(out):
    rows=cases()
    out.write_text(''.join(f'{i} {s} {c} {r} {d.hex() or "-"}\n' for i,s,c,r,d in rows),encoding='ascii',newline='\n')
    return rows
def verify(log):
    lines=log.splitlines();rows=cases()
    assert len(lines)==len(rows)
    observed={};standard=0;seeded=0
    for line,(i,s,c,r,d) in zip(lines,rows):
        ident,digest,words=line.split()
        assert ident==i and len(digest)==32 and bytes.fromhex(digest).hex()==digest
        assert words==digest # legacy digest32 words are big-endian display order
        if s==0:
            h=hashlib.md5(usedforsecurity=False)
            for _ in range(r):h.update(d)
            assert digest==h.hexdigest(),i
            standard+=1
        else:seeded+=1
        key=(s,r,d)
        if key in observed:assert observed[key]==digest
        observed[key]=digest
    assert next(l.split()[1] for l in lines if l.startswith('million-a '))=='7707d6ae4e027c70eea2a935c2296f21'
    return {'cases':len(rows),'standard':standard,'legacy_seeded':seeded,'length_carry_bytes':513*1048576,'digest32_display_parity':True}

def build_md5(out,arch):
    out.mkdir()
    rows=fixture(out/'fixture.txt')
    files=[ROOT/'tests/P22Md5Legacy.cpp',ROOT/'source/Md5.cpp']
    paths=''.join('<ClCompile Include="'+escape(str(p))+'"/>' for p in files)
    project=rf'''<?xml version="1.0" encoding="utf-8"?>
<Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
<ItemGroup Label="ProjectConfigurations"><ProjectConfiguration Include="Release|{arch}"><Configuration>Release</Configuration><Platform>{arch}</Platform></ProjectConfiguration></ItemGroup>
<PropertyGroup Label="Globals"><ProjectGuid>{{9EA6012B-11F1-4C62-A47D-0EC6642B37B2}}</ProjectGuid><WindowsTargetPlatformVersion>10.0</WindowsTargetPlatformVersion></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.Default.props"/>
<PropertyGroup Label="Configuration"><ConfigurationType>Application</ConfigurationType><PlatformToolset>v145</PlatformToolset><UseOfMfc>Static</UseOfMfc><CharacterSet>Unicode</CharacterSet><UseDebugLibraries>false</UseDebugLibraries></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.props"/>
<PropertyGroup><OutDir>$(ProjectDir)bin\</OutDir><IntDir>$(ProjectDir)obj\</IntDir><TargetName>Md5Legacy</TargetName></PropertyGroup>
<ItemDefinitionGroup><ClCompile><PrecompiledHeader>NotUsing</PrecompiledHeader><RuntimeLibrary>MultiThreaded</RuntimeLibrary><LanguageStandard>stdcpp23</LanguageStandard><Optimization>MaxSpeed</Optimization><ExceptionHandling>Sync</ExceptionHandling><PreprocessorDefinitions>NDEBUG;_CONSOLE;%(PreprocessorDefinitions)</PreprocessorDefinitions><AdditionalIncludeDirectories>{escape(str(ROOT/'source'))};%(AdditionalIncludeDirectories)</AdditionalIncludeDirectories></ClCompile><Link><SubSystem>Console</SubSystem></Link></ItemDefinitionGroup>
<ItemGroup>{paths}</ItemGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.targets"/>
</Project>'''
    vc=out/'Md5Legacy.vcxproj';vc.write_text(project,encoding='utf-8')
    with (out/'build.log').open('wb') as log:
        subprocess.run(['msbuild',str(vc),'/m','/p:Configuration=Release','/p:Platform='+arch,'/v:minimal'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
    exe=out/'bin/Md5Legacy.exe';assert pgo.machine(exe)==pgo.MACHINE[arch]
    cp=subprocess.run([str(exe),str(out/'fixture.txt')],capture_output=True,timeout=180,cwd=out)
    (out/'md5.log').write_bytes(cp.stdout);(out/'stderr.log').write_bytes(cp.stderr)
    assert cp.returncode==0 and not cp.stderr,cp.stderr
    return {'log':pgo.fileinfo(out/'md5.log'),'fixture':pgo.fileinfo(out/'fixture.txt'),'exe':pgo.fileinfo(exe),'schema':verify(cp.stdout.decode('ascii'))}

def native(root,out,arch):
    assert os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    assert os.environ.get('RUNNER_ARCH','').upper()==arch.upper()
    finalq=approval(root);q,images,hashes=fresh.qualified(root/('qualified-'+arch),root/'verdict',arch)
    assert hashes==finalq['architectures'][arch]['hashes']
    out.mkdir(parents=True)
    dest=out/'adopted';dest.mkdir()
    exe=dest/images['product']['D'].name;shutil.copyfile(images['product']['D'],exe)
    assert pgo.fileinfo(exe)=={'bytes':fresh.P2[arch]['product'][0],'sha256':fresh.P2[arch]['product'][1]}
    check=pgo.product_check(exe,ROOT,out/'adopted-check')
    assert check==q['product']['holdout']
    assert pgo.fileinfo(exe)=={'bytes':fresh.P2[arch]['product'][0],'sha256':fresh.P2[arch]['product'][1]}
    for mode,expected,filename in (('--signature-db',pgo.compact.SIG,'signature-db.bin'),('--signature-variants',pgo.compact.VARIANTS,'signature-variants.bin')):
        f=out/filename;cp=subprocess.run([str(images['harness']['D']),mode,str(f)],capture_output=True,timeout=300)
        assert cp.returncode==0 and pgo.fileinfo(f)['sha256']==expected
    md5=build_md5(out/'md5',arch)
    assert fresh.qualified(root/('qualified-'+arch),root/'verdict',arch)[2]==hashes and approval(root)==finalq
    result={'status':'PASS','architecture':arch,'source':q['source'],'final_verdict':FINAL_INFO,'selected':pgo.fileinfo(exe),'name':exe.name,
            'native_run':fresh.RUNS[arch],'holdout':check,'md5':md5,'signature_db':pgo.fileinfo(out/'signature-db.bin'),
            'signature_variants':pgo.fileinfo(out/'signature-variants.bin'),'db001_status':q['db']['status'],'legacy_db_evidence':q['db']}
    save(out/'baseline.json',result)
    print('P2.2a legacy MD5 native '+json.dumps({'arch':arch,'md5':md5,'selected':result['selected']}),flush=True)

def cross(root,out):
    v=approval(root);result={'status':'PASS','decision':'MD5_NATIVE_TRIAL_ELIGIBLE','registry_decision':'REGISTRY_ADOPTED_EXACT_PGO',
        'final_run':FINAL_RUN,'final_verdict':FINAL_INFO,'source':v['source'],'architectures':{},'errors':[]}
    logs=[]
    for arch in fresh.RUNS:
        f=root/arch;n=pgo.load(f/'baseline.json')
        q,images,hashes=fresh.qualified(root/('qualified-'+arch),root/'verdict',arch)
        assert n['status']=='PASS' and n['architecture']==arch and n['source']==v['source'] and n['final_verdict']==FINAL_INFO
        assert n['native_run']==fresh.RUNS[arch] and n['holdout']==q['product']['holdout']
        exe=f/'adopted'/n['name'];assert list(exe.parent.iterdir())==[exe]
        assert n['selected']==pgo.fileinfo(exe)=={'bytes':fresh.P2[arch]['product'][0],'sha256':fresh.P2[arch]['product'][1]}
        assert pgo.machine(exe)==pgo.MACHINE[arch]
        m=f/'md5';log=(m/'md5.log').read_bytes();logs.append(log)
        assert n['md5']['log']==pgo.fileinfo(m/'md5.log') and n['md5']['schema']==verify(log.decode('ascii'))
        assert n['md5']['fixture']==pgo.fileinfo(m/'fixture.txt') and not (m/'stderr.log').read_bytes()
        assert (m/'fixture.txt').read_text(encoding='ascii')==''.join(f'{i} {s} {c} {r} {d.hex() or "-"}\n' for i,s,c,r,d in cases())
        assert n['md5']['exe']==pgo.fileinfo(m/'bin/Md5Legacy.exe') and pgo.machine(m/'bin/Md5Legacy.exe')==pgo.MACHINE[arch]
        assert n['signature_db']==pgo.fileinfo(f/'signature-db.bin') and n['signature_db']['sha256']==pgo.compact.SIG
        assert int.from_bytes((f/'signature-db.bin').read_bytes()[:4],'little')==3347
        assert n['signature_variants']==pgo.fileinfo(f/'signature-variants.bin') and n['signature_variants']['sha256']==pgo.compact.VARIANTS
        assert n['legacy_db_evidence']==q['db']
        result['architectures'][arch]={'selected':n['selected'],'native_run':n['native_run'],'md5':n['md5']['schema'],'log':n['md5']['log'],
            'signature_db':n['signature_db'],'signature_variants':n['signature_variants'],'legacy_db_evidence':n['legacy_db_evidence']}
    assert logs[0]==logs[1]
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('P2.2a legacy MD5 cross '+json.dumps(result),flush=True)

if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]).resolve(),Path(sys.argv[3]).resolve())
    else:
        p=argparse.ArgumentParser()
        for k in ('inputs','out'):p.add_argument('--'+k,type=Path,required=True)
        p.add_argument('--arch',choices=tuple(fresh.RUNS),required=True)
        a=p.parse_args();native(a.inputs.resolve(),a.out.resolve(),a.arch)
