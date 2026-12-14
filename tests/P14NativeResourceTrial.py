"""P1.4c1: compare actual MSBuild resource target and a transient native generator."""
import argparse,base64,hashlib,json,math,platform,re,shutil,struct,subprocess,sys,time
from pathlib import Path
from P13UpdateStubTrial import git,tree
from P13NetworkPEDiagnosis import save,sha
from P12HistoricalTimingControl import BLOCKS,VERSIONS,plan,analyze
PIN='51c1b44316125027b3b88a9c64531268a9dceb08'
NAMES={'JPEGsnoopDoc.ico':1078,'Toolbar.bmp':1078,'jpegsnoop-prog-icon1-novista.ico':17206}
SCENARIOS=('clean','unchanged')
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def gate(root):
    assert git(root,'diff','--name-only',PIN,'HEAD','--',*__import__('P11DependencyBaseline').PRODUCTION_PATHS)==b''
    assert len(tree(root))==135
    return {'production_blobs':135,'project_sha256':sha(git(root,'show','HEAD:JPEGsnoop.vcxproj')),'header_sha256':sha(git(root,'show','HEAD:source/EmbeddedImages.h'))}
def expected(root):
    entries=re.findall(r'\{"([A-Za-z0-9.-]+)", (\d+), "([A-Za-z0-9+/=]+)"\}',(root/'source/EmbeddedImages.h').read_text(encoding='utf-8-sig'))
    assert {name:int(n) for name,n,_ in entries}==NAMES and len(entries)==3
    result={}
    for name,n,packed in entries:
        raw=base64.b64decode(packed,validate=True);pos=0;out=bytearray();size=int(n)
        while len(out)<size:
            flags=raw[pos];pos+=1
            for bit in range(8):
                if len(out)==size:break
                if not flags&(1<<bit):
                    out.append(raw[pos]);pos+=1
                else:
                    lo,hi=raw[pos:pos+2];pos+=2
                    distance=lo|((hi>>4)<<8);length=(hi&15)+3
                    assert 0<distance<=len(out) and length<=size-len(out)
                    for _ in range(length):out.append(out[-distance])
        assert pos==len(raw)
        result[name]=bytes(out)
    return result
def manifest(data):return {name:{'bytes':len(raw),'sha256':sha(raw)} for name,raw in data.items()}
def actual(folder):
    assert folder.is_dir()
    assert {p.name for p in folder.iterdir()}==set(NAMES)
    return {name:(folder/name).read_bytes() for name in NAMES}
def stamps(folder):return {name:(folder/name).stat().st_mtime_ns for name in NAMES}
def timed(cmd,root,log):
    start=time.perf_counter()
    with log.open('wb') as f:
        rc=subprocess.run(cmd,cwd=root,stdout=f,stderr=subprocess.STDOUT,timeout=180).returncode
    elapsed=time.perf_counter()-start
    if rc:
        print(log.read_text(encoding='utf-8',errors='replace')[-8000:],flush=True)
    assert rc==0,(cmd,rc,log)
    return elapsed
def console_pe(path):
    # A build-time console utility has no obligation to contain .rsrc.
    # Validate PE32+, machine, executable characteristics and console subsystem.
    data=path.read_bytes()
    assert len(data)>=64 and data[:2]==b'MZ'
    pe=struct.unpack_from('<I',data,0x3c)[0]
    assert 64<=pe<=len(data)-24 and data[pe:pe+4]==b'PE\0\0'
    machine,sections,_,_,_,size,flags=struct.unpack_from('<HHIIIHH',data,pe+4)
    opt=pe+24
    assert size>=112 and opt+size+40*sections<=len(data) and sections>0
    assert struct.unpack_from('<H',data,opt)[0]==0x20b
    assert flags&2 and not flags&0x2000
    subsystem=struct.unpack_from('<H',data,opt+68)[0]
    assert subsystem==3
    directories=struct.unpack_from('<I',data,opt+108)[0]
    assert directories>=3 and size>=112+8*directories
    resource=struct.unpack_from('<II',data,opt+128)
    assert (resource[0]==0)==(resource[1]==0)
    return {'machine':machine,'sections':sections,'subsystem':subsystem,'resource_rva':resource[0],'resource_size':resource[1]}
def native(out,arch):
    root=Path(__file__).resolve().parents[1];out=out.resolve();out.mkdir(parents=True,exist_ok=True)
    source=gate(root);oracle=expected(root);project=root/'JPEGsnoop.vcxproj';original=project.read_bytes()
    pattern=rb'<UsingTask TaskName="ExpandEmbeddedImages"[\s\S]*?</Target>'
    replacement=b'<Target Name="PrepareEmbeddedImages" BeforeTargets="ResourceCompile">\n    <Exec Command="&quot;$(NativeResourceGenerator)&quot; &quot;$(IntDir)embedded-images&quot;" />\n  </Target>'
    candidate,n=re.subn(pattern,replacement,original);assert n==1 and b'RoslynCodeTaskFactory' not in candidate
    exe=out/'NativeResourceGenerator.exe'
    compile_seconds=timed(['cl','/nologo','/std:c++23','/MT','/O2','/EHsc','/W4','/Bv',str(root/'tests/P14NativeResourceGenerator.cpp'),'/Fo:'+str(out/'generator.obj'),'/Fe:'+str(exe)],root,out/'compile.log')
    info=console_pe(exe)
    save(out/'generator-pe.json',info)
    print('Native generator PE '+json.dumps(info),flush=True)
    assert info['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
    timed([str(exe),'--self-test'],root,out/'self-test.log')
    # Test actual native output before involving MSBuild target dispatch.
    direct=out/'direct-assets'
    timed([str(exe),str(direct)],root,out/'direct.log')
    assert actual(direct)==oracle
    intdir=out/'target';folder=intdir/'embedded-images'
    cmd=['msbuild','JPEGsnoop.vcxproj','/nologo','/v:quiet','/t:PrepareEmbeddedImages','/p:Configuration=Release','/p:Platform='+arch,'/p:IntDir='+intdir.as_posix()+'/', '/p:NativeResourceGenerator='+str(exe)]
    result={'status':'RUNNING','architecture':arch,'host':platform.processor(),'source':source,'assets':manifest(oracle),'compile_seconds':compile_seconds,'generator_bytes':exe.stat().st_size,'generator_sha256':sha(exe.read_bytes()),'generator_pe':info,'direct_parity':'PASS','cases':{},'invocations':0}
    try:
        for v,data in zip(VERSIONS,(original,candidate)):
            project.write_bytes(data)
            if folder.exists():shutil.rmtree(folder)
            timed(cmd,root,out/('parity-'+v+'.log'))
            assert actual(folder)==oracle
            evidence=out/('assets-'+v);evidence.mkdir()
            for name,raw in actual(folder).items():(evidence/name).write_bytes(raw)
            before=stamps(folder)
            timed(cmd,root,out/('unchanged-'+v+'.log'))
            assert actual(folder)==oracle and stamps(folder)==before
            # Repair both wrong same-size bytes and a missing file.
            name=next(iter(NAMES));bad=bytearray(oracle[name]);bad[0]^=1
            (folder/name).write_bytes(bad);(folder/'Toolbar.bmp').unlink()
            timed(cmd,root,out/('repair-'+v+'.log'))
            assert actual(folder)==oracle
        result['parity']='PASS'
        for scenario in SCENARIOS:
            case={'blocks':[],'warmup':[]};result['cases'][scenario]=case
            for b in range(-1,BLOCKS):
                rows=[]
                for pos,v in enumerate(plan(b)):
                    project.write_bytes(original if v==VERSIONS[0] else candidate)
                    if scenario=='clean':
                        if folder.exists():shutil.rmtree(folder)
                        before=None
                    else:
                        folder.mkdir(parents=True,exist_ok=True)
                        for name,raw in oracle.items():
                            p=folder/name
                            if not p.exists() or p.read_bytes()!=raw:p.write_bytes(raw)
                        before=stamps(folder)
                    seconds=timed(cmd,root,out/f'{scenario}-{b}-{pos}.log')
                    assert actual(folder)==oracle
                    if before is not None:assert stamps(folder)==before
                    rows.append({'version':v,'seconds':seconds,'assets':manifest(actual(folder)),'mtime_unchanged':None if before is None else True})
                    result['invocations']+=1
                if b<0:case['warmup']=rows
                else:case['blocks'].append(rows)
                save(out/'trial.json',result)
            case.update(analyze(case['blocks']))
            print('Native resource target timing '+json.dumps({'scenario':scenario,**{k:v for k,v in case.items() if k not in ('blocks','warmup')}}),flush=True)
        assert result['invocations']==72
        result['status']='PASS_EXPERIMENT'
        # Precompiled speed excludes compilation; the cost is reported separately.
        result['decision']='CANDIDATE_FOR_INTEGRATION' if all(c['status']=='PASS' and c['candidate_over_reference']<=.95 and c['median_block_ratio']<=.95 for c in result['cases'].values()) else 'RETAIN_ORIGINAL_OR_REVIEW'
        save(out/'trial.json',result)
        print('Native resource trial '+json.dumps({k:v for k,v in result.items() if k!='cases'}),flush=True)
    finally:
        project.write_bytes(original);assert project.read_bytes()==original;gate(root)
def cross(root,out):
    cur=Path(__file__).resolve().parents[1];source=gate(cur);oracle=expected(cur)
    prior=load(root/'prior'/'comparison.json')
    assert prior['status']=='PASS' and not prior['errors'] and prior['source']['project_new_sha256']==source['project_sha256']
    assert prior['retained_batch']==9648 and prior['retained_signature']==5408
    result={'status':'PASS_EXPERIMENT','source':source,'architectures':{},'invocations':0,'retained_timings':15056}
    for arch in ('x64','ARM64'):
        f=root/arch;q=load(f/'trial.json')
        assert q['architecture']==arch and q['status']=='PASS_EXPERIMENT' and q['source']==source
        assert q['assets']==manifest(oracle) and q['parity']=='PASS' and q['invocations']==72
        info=load(f/'generator-pe.json')
        assert info==q['generator_pe'] and info['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch] and info['subsystem']==3
        assert q['direct_parity']=='PASS' and actual(f/'direct-assets')==oracle
        assert q['compile_seconds']>0 and q['generator_bytes']>0 and set(q['cases'])==set(SCENARIOS)
        for v in VERSIONS:assert actual(f/('assets-'+v))==oracle
        lane={}
        for scenario in SCENARIOS:
            case=q['cases'][scenario];assert len(case['warmup'])==4 and len(case['blocks'])==BLOCKS
            for b,rows in enumerate([case['warmup']]+case['blocks'],-1):
                assert [r['version'] for r in rows]==list(plan(b))
                for row in rows:
                    assert row['assets']==manifest(oracle) and math.isfinite(row['seconds']) and row['seconds']>0
                    assert row['mtime_unchanged']==(True if scenario=='unchanged' else None)
                    result['invocations']+=1
            rebuilt=analyze(case['blocks']);assert all(case[k]==v for k,v in rebuilt.items())
            lane[scenario]=rebuilt
        verdict='CANDIDATE_FOR_INTEGRATION' if all(c['status']=='PASS' and c['candidate_over_reference']<=.95 and c['median_block_ratio']<=.95 for c in lane.values()) else 'RETAIN_ORIGINAL_OR_REVIEW'
        assert q['decision']==verdict
        result['architectures'][arch]={'timing':lane,'compile_seconds':q['compile_seconds'],'generator_bytes':q['generator_bytes'],'decision':verdict}
    assert result['invocations']==144
    result['decision']='INTEGRATION_TRIAL_ELIGIBLE' if all(a['decision']=='CANDIDATE_FOR_INTEGRATION' for a in result['architectures'].values()) else 'RETAIN_ORIGINAL_OR_REVIEW'
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('Native resource cross '+json.dumps(result),flush=True)
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--arch',choices=('x64','ARM64'),required=True)
        a=p.parse_args();native(a.out,a.arch)
