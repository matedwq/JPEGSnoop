"""P1.4a7: only Debug C++ standard changes; Release qualification retained."""
import argparse,json,re,shutil,struct,subprocess,sys,traceback,random
from pathlib import Path
import xml.etree.ElementTree as ET
from PIL import Image
from P13UpdateStubTrial import git,tree,runtime,resources
from P14Cpp20Trial import checked_checkout,compiler_evidence
from P13NetworkPEDiagnosis import snapshot,compare,save,sha,detailed_pe
from Generate_Windows_Native_Batch import generate,NS
from P12HistoricalBaseline import input_manifest
from P12HistoricalVideoPerformance import photo_outputs
import WindowsNativeBatchRegression as native
PIN='7646f196fcdaa69378db907d5770a9770aca51f6'
FILE='JPEGsnoop.vcxproj'
SIG='ff186d28ce58a866f087265e20f1ad7bf3adffbedccb698dd0f8d4e41d3bab7b'
def expected(raw):
    pattern=rb'<ItemDefinitionGroup Condition="[^"]*Debug\|(x64|ARM64)\x27">[\s\S]*?</ItemDefinitionGroup>'
    def change(m):
        s=m.group();assert s.count(b'<LanguageStandard>stdcpp14</LanguageStandard>')==1
        return s.replace(b'<LanguageStandard>stdcpp14</LanguageStandard>',b'<LanguageStandard>stdcpp20</LanguageStandard>')
    out,n=re.subn(pattern,change,raw);assert n==2
    return out
def gate(base,current):
    assert git(base,'rev-parse','HEAD').decode().strip()==PIN
    a,b=tree(base),tree(current)
    assert len(a)==len(b)==135 and a.keys()==b.keys()
    assert {k for k in a if a[k]!=b[k]}=={FILE}
    raw=git(base,'show','HEAD:'+FILE);new=git(current,'show','HEAD:'+FILE)
    assert expected(raw)==new
    for root,blob in ((base,raw),(current,new)):
        checked_checkout(FILE,blob,(root/FILE).read_bytes())
    return {'changed':[FILE],'unchanged':134,'configurations':['Debug|x64','Debug|ARM64'],'release_source_identity':True}
def run(cmd,cwd,log):
    with log.open('wb') as f:
        cp=subprocess.run(cmd,cwd=cwd,stdout=f,stderr=subprocess.STDOUT,timeout=1200)
    if cp.returncode:
        for line in log.read_text(encoding='utf-8',errors='replace').splitlines():
            if re.search(r'error [A-Z]+\d+',line,re.I):print(line,flush=True)
        raise AssertionError(('Build failed',str(log),cp.returncode))
def debug_evidence(root,arch,std):
    rows=[]
    for p in (root/arch/'Debug').rglob('CL.command.1.tlog'):
        data=p.read_bytes()
        for line in data.decode('utf-16' if data.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig',errors='replace').splitlines():
            if line.startswith('^') or not re.search(r'(?i)/std:c\+\+',line):continue
            assert re.search(r'(?i)/std:c\+\+'+std+r'(?:\s|$)',line)
            assert re.search(r'(?i)(?:^|\s)/MTd(?:\s|$)',line)
            assert not re.search(r'(?i)(?:^|\s)/(?:Os|O2|Ob1)(?:\s|$)',line)
            rows.append(line)
    assert rows,'Missing Debug compile commands'
    return {'standard':std,'command_rows':rows}
def debug_build(root,arch,std,folder,harness):
    folder.mkdir()
    run(['msbuild','JPEGsnoop.sln','/m','/t:Rebuild','/p:Configuration=Debug','/p:Platform='+arch,'/verbosity:minimal'],root,folder/'build.log')
    evidence=debug_evidence(root,arch,std)
    exes=list((root/arch/'Debug').glob('*.exe'));assert len(exes)==1,exes
    exe=folder/exes[0].name;shutil.copyfile(exes[0],exe)
    pe=detailed_pe(exe);assert pe['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
    run(['dumpbin','/imports',str(exe)],root,folder/'imports.txt')
    dlls=sorted(set(re.findall(r'(?im)^\s+([\w.-]+\.dll)\s*$',(folder/'imports.txt').read_text(encoding='utf-8',errors='replace'))))
    assert dlls
    if harness.exists():shutil.rmtree(harness)
    project=generate(root,harness,arch)
    xml=ET.parse(project)
    groups=[g for g in xml.getroot().findall(f'{{{NS}}}PropertyGroup') if g.findtext(f'{{{NS}}}TargetName')=='NativeBatchHarness']
    assert len(groups)==1
    groups[0].set('Condition',f"'$(Configuration)|$(Platform)'=='Debug|{arch}'")
    xml.write(project,encoding='utf-8',xml_declaration=True)
    run(['msbuild',str(project),'/m','/t:Rebuild','/p:Configuration=Debug','/p:Platform='+arch,'/verbosity:minimal'],root,folder/'harness-build.log')
    target=folder/'NativeBatchHarness.exe';shutil.copyfile(harness/'out'/'NativeBatchHarness.exe',target)
    assert detailed_pe(target)['machine']==pe['machine']
    return exe,target,{'pe':pe,'imports':dlls,'compiler':evidence}
def invoke(exe,args):
    cp=subprocess.run([str(exe),*map(str,args)],capture_output=True,timeout=90)
    assert cp.returncode==0,(exe,args,cp.returncode,cp.stdout,cp.stderr)
def smoke(exes,work):
    work.mkdir()
    sig={}
    for label,exe in exes.items():
        path=work/(label+'-signatures.bin');invoke(exe,['--signature-db',path])
        raw=path.read_bytes();assert struct.unpack_from('<I',raw)[0]==3347 and sha(raw)==SIG
        sig[label]=sha(raw)
    rng=random.Random(1869056);files={}
    for i in range(48):
        sub=i%3;w,h=(32+16*(i%5),32+16*((i//5)%5))
        src=work/f'{i:02}.jpg'
        Image.frombytes('RGB',(w,h),rng.randbytes(w*h*3)).save(src,'JPEG',quality=45+(i*11)%53,subsampling=sub,progressive=False)
        before=sha(src.read_bytes());outputs=[]
        for label,exe in exes.items():
            dest=work/f'{i:02}-{label}.bin';invoke(exe,['--legacy-ycc',src,dest])
            raw=dest.read_bytes();assert struct.unpack_from('<II',raw)==(w,h) and len(raw)==8+6*w*h
            outputs.append(raw)
        assert outputs[0]==outputs[1] and sha(src.read_bytes())==before,('Debug YCC mismatch',i)
        files[src.name]={'input_sha256':before,'ycc_sha256':sha(outputs[0]),'width':w,'height':h,'sampling':sub}
    source=work/'batch';source.mkdir();expected={}
    for i in range(4):
        path=work/f'batch-{i}.jpg'
        Image.frombytes('RGB',(256,192),rng.randbytes(256*192*3)).save(path,'JPEG',quality=90)
        raw=path.read_bytes();name=f'photo{i:02}.bin';(source/name).write_bytes(raw+b'GAP'+raw)
        expected[name]={'bytes':len(raw),'sha256':sha(raw)}
    before=input_manifest(source);batch={}
    for repair in (False,True):
        results=[]
        for label,exe in exes.items():
            out,_,status=native.invoke(exe,source,work/f'batch-{label}-{int(repair)}',formats='JPG',workers=1,auto_repair=repair,timeout=300)
            results.append(photo_outputs(out,expected))
            assert input_manifest(source)==before
        assert results[0]==results[1] and len(results[0])==16
        batch[str(int(repair))]=results[0]
    return {'signature_rows':3347,'signature_sha256':SIG,'ycc_cases':48,'files':files,'batch':batch}
def main():
    p=argparse.ArgumentParser()
    for k in ('base','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True);p.add_argument('--name',required=True)
    a=p.parse_args();root=a.base.resolve();out=a.out.resolve();current=Path(__file__).resolve().parents[1]
    out.mkdir(parents=True,exist_ok=True)
    result={'status':'FAIL','architecture':a.arch,'errors':{}}
    old=(root/FILE).read_bytes();new=(current/FILE).read_bytes()
    def record(key,fn):
        try:result[key]=fn()
        except Exception:result['errors'][key]=traceback.format_exc()
    record('source',lambda:gate(root,current))
    def builds():
        release={};debug={};products={};exes={}
        try:
            for label,std,data in [('reference','14',old),('candidate','20',new)]:
                (root/FILE).write_bytes(data)
                release[label]=snapshot(root,a.arch,a.name,out,'release-'+label)
                compiler_evidence(root,a.arch,'20')
                products[label],exes[label],debug[label]=debug_build(root,a.arch,std,out/'debug-'+label,out/'harness-work')
        finally:
            (root/FILE).write_bytes(old)
            gate(root,current)
        delta=compare(release['reference'],release['candidate'])
        assert delta['delta_bytes']==0 and delta['exact_sections'] and delta['exact_resources']
        assert not delta['added_symbols'] and not delta['removed_symbols']
        assert release['reference'][0]['bytes']==(4636672 if a.arch=='x64' else 5448704)
        result['release']={'bytes':release['reference'][0]['bytes'],'comparison':delta}
        assert debug['reference']['pe']['resources']==debug['candidate']['pe']['resources']
        assert debug['reference']['imports']==debug['candidate']['imports']
        result['debug']=debug
        record('runtime',lambda:{label:runtime(exe,root,out/('profile-'+label)) for label,exe in products.items()})
        if 'runtime' in result and result['runtime']['reference']!=result['runtime']['candidate']:
            result['errors']['runtime']='Debug runtime difference'
        record('smoke',lambda:smoke(exes,out/'smoke-work'))
        return {'status':'PASS'}
    if not result['errors']:record('builds',builds)
    result['status']='PASS' if not result['errors'] else 'FAIL'
    save(out/'debug-trial.json',result)
    print('Debug qualification '+json.dumps({'status':result['status'],'architecture':a.arch,'errors':result['errors'],'source':result.get('source'),'release_bytes':result.get('release',{}).get('bytes'),'debug_bytes':{k:v['pe']['bytes'] for k,v in result.get('debug',{}).items()},'ycc_cases':result.get('smoke',{}).get('ycc_cases'),'signature_rows':result.get('smoke',{}).get('signature_rows')}),flush=True)
    assert result['status']=='PASS'
if __name__=='__main__':main()
