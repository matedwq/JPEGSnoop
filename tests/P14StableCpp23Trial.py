"""P1.4b3 AMD64 stable C++23; transient v145 toolset experiment only."""
import argparse,json,re,shutil,subprocess,sys,traceback
from collections import Counter
from pathlib import Path
import xml.etree.ElementTree as ET
from P13UpdateStubTrial import git,tree,runtime
from P13OfflineTailTrial import db_gate
from P14Cpp20Trial import checked_checkout
from P13NetworkPEDiagnosis import snapshot,compare,save,sha,detailed_pe
from P14DebugQualification import run,smoke
from Generate_Windows_Native_Batch import generate,NS
from P14SizeIdctDiagnosis import probe,table_diff
PIN='43dadb6032c2340740bf54ed5c82c4dd43ab46ba'
TRIAL_PIN='d93ac3106984671b2fffb8fb9c44c4a132dc5e47'
FILE='JPEGsnoop.vcxproj'
IDCT='efb79ecdbb84fc5be5af9904843bbbe5d34a699a357ff7f98be503a4c5db344f'
CONFIGS=['Debug|x64','Debug|ARM64','Release|x64','Release|ARM64']
STD=re.compile(r'(?i)(?<!\S)/std:c\+\+(20|23preview|23)(?!\S)')
def expected(raw):
    pattern=rb'<ItemDefinitionGroup Condition="[^"]*(Debug|Release)\|(x64|ARM64)\x27">[\s\S]*?</ItemDefinitionGroup>'
    def change(m):
        s=m.group();assert s.count(b'<LanguageStandard>stdcpp20</LanguageStandard>')==1
        return s.replace(b'<LanguageStandard>stdcpp20</LanguageStandard>',b'<LanguageStandard>stdcpp23</LanguageStandard>')
    result,n=re.subn(pattern,change,raw);assert n==4
    return result
def gate(base,current):
    assert git(base,'rev-parse','HEAD').decode().strip()==PIN
    a,b=tree(base),tree(current)
    assert len(a)==len(b)==135 and a.keys()==b.keys()
    assert {k for k in a if a[k]!=b[k]}=={FILE}
    assert git(current,'diff','--name-only',TRIAL_PIN,'HEAD','--',*__import__('P11DependencyBaseline').PRODUCTION_PATHS)==b''
    old=git(base,'show','HEAD:'+FILE);new=git(current,'show','HEAD:'+FILE)
    assert expected(old)==new
    for root,raw in ((base,old),(current,new)):checked_checkout(FILE,raw,(root/FILE).read_bytes())
    return {'changed':[FILE],'unchanged':134,'standard':'stdcpp23','configurations':CONFIGS}
def v145(raw):
    pattern=rb'<PropertyGroup Condition="[^"]*(Debug|Release)\|x64\x27" Label="Configuration">[\s\S]*?</PropertyGroup>'
    def change(m):
        s=m.group();assert s.count(b'<PlatformToolset>v143</PlatformToolset>')==1
        return s.replace(b'<PlatformToolset>v143</PlatformToolset>',b'<PlatformToolset>v145</PlatformToolset>')
    result,n=re.subn(pattern,change,raw);assert n==2
    return result
def toolset(root,config,folder,expected):
    folder.mkdir(parents=True,exist_ok=True)
    cp=subprocess.run(['msbuild','JPEGsnoop.vcxproj','/nologo','/p:Configuration='+config,'/p:Platform=x64','/getProperty:PlatformToolset,VCToolsInstallDir,VCToolsVersion,WindowsTargetPlatformVersion'],cwd=root,capture_output=True,text=True,check=True,timeout=120)
    (folder/'toolset.json').write_text(cp.stdout,encoding='utf-8')
    value=json.loads(cp.stdout)['Properties']
    assert value['PlatformToolset']==expected,value
    assert value['VCToolsVersion'].startswith('14.44.' if expected=='v143' else '14.52.'),value
    cl=Path(value['VCToolsInstallDir'])/'bin/Hostx64/x64/cl.exe'
    assert cl.is_file(),cl
    # /Bv identifies the executable; without a source CL may return nonzero.
    cp=subprocess.run([str(cl),'/Bv'],capture_output=True,text=True,timeout=30)
    evidence=cp.stdout+cp.stderr
    (folder/'compiler-version.txt').write_text(evidence,encoding='utf-8')
    assert re.search(r'19\.'+('44' if expected=='v143' else '52')+r'\.',evidence),evidence
    print('Toolset identity '+json.dumps(value),flush=True)
    return value
def tokens(line,label,config):
    std=STD.findall(line)
    assert len(std)==1 and std[0].lower() in (('20',) if label=='reference' else ('23',)),line
    assert re.search(r'(?i)(?<!\S)/'+('MTd' if config=='Debug' else 'MT')+r'(?!\S)',line),line
    return std[0].lower()
def parse(text,label,config):
    rows=[];sources=[]
    for line in text.splitlines():
        if not line.strip():continue
        if line.startswith('^'):
            sources=line[1:].split('|');assert sources and all(sources),line
        else:
            assert sources,line
            tokens(line,label,config)
            rows.extend([source,line] for source in sources)
    assert rows
    return rows
def capture(objroot,label,config,out):
    out.mkdir(parents=True,exist_ok=True)
    rows=[]
    for i,p in enumerate(sorted(objroot.rglob('CL.command.1.tlog'))):
        raw=p.read_bytes();(out/f'{i:02}-CL.command.1.tlog').write_bytes(raw)
        rows.extend(parse(raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'),label,config))
    assert rows
    modes={tokens(line,label,config) for _,line in rows};assert len(modes)==1
    value={'mode':modes.pop(),'config':config,'rows':rows}
    save(out/'commands.json',value)
    print('C++23 compiler '+json.dumps({'label':label,'config':config,'mode':value['mode'],'source_commands':len(rows),'path':str(out)}),flush=True)
    return value
def command_compare(a,b):
    assert a['config']==b['config']
    def normalize(value,label):
        result=Counter()
        for source,line in value['rows']:
            assert tokens(line,label,value['config'])==value['mode']
            result[(source,STD.sub('/std:c++MODE',line))]+=1
        assert result
        return result
    x,y=normalize(a,'reference'),normalize(b,'candidate')
    return {'status':'PASS' if x==y else 'FAIL','source_commands':sum(x.values()),
        'missing':[[s,l,n] for (s,l),n in sorted((x-y).items())],
        'added':[[s,l,n] for (s,l),n in sorted((y-x).items())]}
def feature_probe(root,mode,out):
    out.mkdir()
    src=out/'language.cpp'
    src.write_text('''#include <cstdio>
#include <utility>
#if !defined(_MSVC_LANG) || _MSVC_LANG <= 202002L
#error C++23 mode not enabled
#endif
#if !defined(__cpp_if_consteval) || __cpp_if_consteval < 202106L
#error C++23 if consteval not available
#endif
constexpr int eval() { if consteval { return 1; } else { return 2; } }
enum class Number : unsigned { one = 1 };
static_assert(eval()==1);
static_assert(std::to_underlying(Number::one)==1);
int main() { printf("MSVC_LANG=%ld MSC_VER=%d MSC_FULL_VER=%ld IF_CONSTEVAL=%ld\\n",long(_MSVC_LANG),int(_MSC_VER),long(_MSC_FULL_VER),long(__cpp_if_consteval)); return 0; }
''',encoding='ascii')
    run(['cl','/nologo','/we9002','/MT','/EHsc','/std:c++'+mode,str(src),'/Fe:language.exe'],out,out/'build.log')
    cp=subprocess.run([str(out/'language.exe')],cwd=out,capture_output=True,text=True,check=True,timeout=30)
    text=cp.stdout.strip();assert 'MSVC_LANG=' in text
    print('C++23 language probe '+text,flush=True)
    return {'mode':mode,'evidence':text,'if_consteval':True,'to_underlying':True}
def imports(exe,folder):
    run(['dumpbin','/imports',str(exe)],folder,folder/'imports.txt')
    dlls=sorted(set(re.findall(r'(?im)^\s+([\w.-]+\.dll)\s*$',(folder/'imports.txt').read_text(encoding='utf-8',errors='replace'))))
    assert dlls
    return dlls
def harness_build(root,arch,config,label,folder,work):
    if work.exists():shutil.rmtree(work)
    project=generate(root,work,arch)
    if config=='Debug':
        app=work/'NativeBatchApp.cpp';text=app.read_text(encoding='utf-8-sig')
        anchor='#ifdef _DEBUG\n#define new DEBUG_NEW\n#endif';assert text.count(anchor)==1
        app.write_text(text.replace(anchor,'#include <memory>\n#include <cstdio>\n'+anchor),encoding='utf-8-sig')
        xml=ET.parse(project)
        groups=[g for g in xml.getroot().findall(f'{{{NS}}}PropertyGroup') if g.findtext(f'{{{NS}}}TargetName')=='NativeBatchHarness']
        assert len(groups)==1
        groups[0].set('Condition',f"'$(Configuration)|$(Platform)'=='Debug|{arch}'")
        xml.write(project,encoding='utf-8',xml_declaration=True)
    run(['msbuild',str(project),'/m','/t:Rebuild','/p:Configuration='+config,'/p:Platform='+arch,'/verbosity:minimal'],root,folder/'harness-build.log')
    exe=folder/'NativeBatchHarness.exe';shutil.copyfile(work/'out'/'NativeBatchHarness.exe',exe)
    assert detailed_pe(exe)['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
    return exe,capture(work/'obj',label,config,folder/'harness-compiler')
def preflight():
    for config,rt in [('Debug','/MTd'),('Release','/MT')]:
        text=f'^A.CPP|B.CPP\n{rt} /O2 /std:c++20'
        a={'mode':'20','config':config,'rows':parse(text,'reference',config)}
        for mode in ('23',):
            b={'mode':mode,'config':config,'rows':parse(text.replace('c++20','c++'+mode),'candidate',config)}
            assert command_compare(a,b)['status']=='PASS'
            c={**b,'rows':parse(text.replace('c++20','c++'+mode).replace('/O2','/Os'),'candidate',config)}
            assert command_compare(a,c)['status']=='FAIL'
        try:parse(text.replace('c++20','c++latest'),'candidate',config)
        except AssertionError:pass
        else:raise AssertionError('Unbounded latest mode accepted')
    sample=b'<PropertyGroup Condition="xDebug|x64\x27" Label="Configuration"><PlatformToolset>v143</PlatformToolset></PropertyGroup><PropertyGroup Condition="xRelease|x64\x27" Label="Configuration"><PlatformToolset>v143</PlatformToolset></PropertyGroup>'
    assert v145(sample).count(b'v145')==2
    print('Stable C++23 strict mode and exact toolset patch preflight PASS',flush=True)
def main():
    p=argparse.ArgumentParser()
    for k in ('base','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--arch',choices=('x64',),required=True);p.add_argument('--name',required=True)
    a=p.parse_args();root=a.base.resolve();out=a.out.resolve();cur=Path(__file__).resolve().parents[1]
    out.mkdir(parents=True,exist_ok=True)
    result={'status':'FAIL','architecture':a.arch,'errors':{},'variants':{},'comparisons':{}}
    def record(k,fn,target=None):
        try:(result if target is None else target)[k]=fn()
        except Exception:result['errors'][k]=traceback.format_exc()
        save(out/'cpp23-trial.json',result)
    record('source',lambda:gate(root,cur))
    if result['errors']:raise AssertionError(result['errors'])
    old=(root/FILE).read_bytes();new=(cur/FILE).read_bytes()
    product={};harness={};release={}
    legacy={}
    try:
        def legacy_build():
            # Same Windows Server 2025 host and SDK; only toolset differs in the next variant.
            info=toolset(root,'Release',out/'legacy-toolset','v143')
            snap=snapshot(root,a.arch,a.name,out,'legacy-release')
            legacy['snapshot']=snap
            exe=out/'legacy-release'/(a.name+'.exe');shutil.copyfile(out/'legacy-release/product.exe',exe)
            dlls=imports(exe,out/'legacy-release')
            evidence=capture(root/a.arch/'Release','reference','Release',out/'legacy-release/product-compiler')
            legacy['product']=exe
            # Use the very same generated harness path as B/C, and archive
            # the binary before the next variant rebuilds it.
            target,harness_evidence=harness_build(root,a.arch,'Release','reference',out/'legacy-release',out/'harness-release')
            return {'toolset':info,'pe':snap[0],'compiler':evidence,'dlls':dlls,
                    'harness_compiler':harness_evidence,'harness_sha256':sha(target.read_bytes())}
        record('legacy_v143',legacy_build)
        if 'legacy_v143' in result['errors']:
            log=out/'legacy-release'/'build.log'
            if log.exists():
                lines=log.read_text(encoding='utf-8',errors='replace').splitlines()
                errors=[line for line in lines if re.search(r'(?i)error|MSB[0-9]{4}|LNK[0-9]{4}|fatal',line)]
                print('v143 control diagnostics '+json.dumps(errors[-40:] or lines[-30:]),flush=True)
                result['legacy_build_diagnostics']=errors[-40:] or lines[-30:]
                save(out/'cpp23-trial.json',result)
        for label,data in [('reference',v145(old)),('candidate',v145(new))]:
            (root/FILE).write_bytes(data)
            for config in ('Release','Debug'):
                key=config.lower()+'-'+label;folder=out/key;value={}
                result['variants'][key]=value
                def build_product():
                    identity=toolset(root,config,out/(key+'-toolset'),'v145')
                    if config=='Release':
                        release[label]=snapshot(root,a.arch,a.name,out,key)
                        exe=folder/(a.name+'.exe')
                        shutil.copyfile(folder/'product.exe',exe)
                    else:
                        folder.mkdir()
                        run(['msbuild','JPEGsnoop.sln','/m','/t:Rebuild','/p:Configuration=Debug','/p:Platform='+a.arch,'/verbosity:minimal'],root,folder/'build.log')
                        exes=list((root/a.arch/'Debug').glob('*.exe'));assert len(exes)==1,exes
                        exe=folder/exes[0].name;shutil.copyfile(exes[0],exe)
                    info=detailed_pe(exe);assert info['machine']=={'x64':0x8664,'ARM64':0xaa64}[a.arch]
                    product[key]=exe
                    return {'pe':info,'toolset':identity,'dlls':imports(exe,folder),'compiler':capture(root/a.arch/config,label,config,folder/'product-compiler')}
                record(key+'-product',build_product,value)
                if key+'-product' not in value:continue
                def build_harness():
                    exe,evidence=harness_build(root,a.arch,config,label,folder,out/('harness-'+config.lower()))
                    harness[key]=exe
                    assert evidence['mode']==value[key+'-product']['compiler']['mode']
                    return evidence
                record(key+'-harness',build_harness,value)
    finally:
        (root/FILE).write_bytes(old)
        gate(root,cur)
    for config in ('Release','Debug'):
        prefix=config.lower();k1=prefix+'-reference';k2=prefix+'-candidate'
        x,y=result['variants'][k1],result['variants'][k2]
        def comparisons():
            left,right=x[k1+'-product'],y[k2+'-product']
            checks={'product':command_compare(left['compiler'],right['compiler']),
                    'harness':command_compare(x[k1+'-harness'],y[k2+'-harness'])}
            result['comparisons'][prefix]=checks
            assert all(v['status']=='PASS' for v in checks.values()),'Compiler commands differ beyond standard'
            assert left['pe']['resources']==right['pe']['resources'] and left['dlls']==right['dlls']
            if config=='Release':
                delta=compare(release['reference'],release['candidate'])
                result['release_pe']=delta
                assert len(left['pe']['resources'])==129
                result['stable_vs_qualified_bytes']=right['pe']['bytes']-4636672
                # Preserve both deltas even on size review; do not accept growth.
                assert delta['delta_bytes']<=0,'REVIEW_LANGUAGE_MODE_SIZE_GROWTH'
                assert right['pe']['bytes']<=4636672,'REVIEW_TOOLSET_SIZE_GROWTH'
            return {'old_bytes':left['pe']['bytes'],'new_bytes':right['pe']['bytes'],'mode':right['compiler']['mode']}
        record(prefix+'_comparison',comparisons)
        if all(k in product for k in (k1,k2)):
            def runtime_pair():
                pair={label:runtime(product[k],root,out/(prefix+'-profile-'+label)) for label,k in [('reference',k1),('candidate',k2)]}
                assert pair['reference']==pair['candidate'];return pair
            record(prefix+'_runtime',runtime_pair)
        if all(k in harness for k in (k1,k2)):
            record(prefix+'_smoke',lambda:smoke({'reference':harness[k1],'candidate':harness[k2]},out/(prefix+'-smoke')))
    if 'snapshot' in legacy and 'reference' in release:
        def toolset_compare():
            a0=legacy['snapshot'];b0=release['reference'];delta=compare(a0,b0)
            result['toolset_pe']=delta
            assert a0[0]['resources']==b0[0]['resources']
            assert result['legacy_v143']['dlls']==result['variants']['release-reference']['release-reference-product']['dlls']
            pair={'v143':runtime(legacy['product'],root,out/'legacy-profile'),'v145':runtime(product['release-reference'],root,out/'toolset-profile')}
            assert pair['v143']==pair['v145']
            return {'old_bytes':a0[0]['bytes'],'new_bytes':b0[0]['bytes'],'delta_bytes':delta['delta_bytes'],'runtime':pair}
        record('toolset_comparison',toolset_compare)
    if all(k in product for k in ('release-reference','release-candidate')):
        record('local_db',lambda:db_gate(product['release-reference'],product['release-candidate'],root,out,a.arch))
    def mode_check():
        modes={v[k+'-product']['compiler']['mode'] for k,v in result['variants'].items() if k.endswith('-candidate')}
        assert modes=={'23'}
        v=feature_probe(root,modes.pop(),out/'language-probe')
        assert re.search(r'MSC_VER=1952\b',v['evidence']),v
        return v
    record('language',mode_check)
    if 'language' in result:
        mode=result['language']['mode']
        def idct():
            flags=['/Os'] if a.arch=='x64' else []
            x,_=probe(root,out/'idct-reference','20',extra_flags=flags)
            y,_=probe(cur,out/'idct-candidate',mode,extra_flags=flags)
            diff=table_diff(x,y);assert diff['equal'] and sha(x)==IDCT
            return {'words':12288,'sha256':sha(y),'comparison':diff}
        record('idct',idct)
        def integrity():
            run([sys.executable,str(cur/'tests/P14Cpp23Integrity.py'),'--base',str(root),'--current',str(cur),'--work',str(out/'integrity-work'),'--report',str(out/'integrity-parity.json'),'--candidate-standard',mode],cur,out/'integrity.log')
            value=json.loads((out/'integrity-parity.json').read_text())
            assert value['status']=='PASS' and value['cases']==126 and value['semantic_sha256']=='62d3900e8ca51f09fbfb5c9dfaecda61ea4c8dbf7c538086e02a630c741a5c5b'
            return value
        record('integrity',integrity)
    result['status']='PASS' if not result['errors'] else 'FAIL'
    save(out/'cpp23-trial.json',result)
    print('C++23 isolated qualification '+json.dumps({'status':result['status'],'arch':a.arch,'errors':result['errors'],'release':result.get('release_comparison'),'debug':result.get('debug_comparison'),'language':result.get('language'),'release_delta':result.get('release_pe',{}).get('delta_bytes'),'toolset_delta':result.get('toolset_pe',{}).get('delta_bytes'),'stable_vs_qualified_bytes':result.get('stable_vs_qualified_bytes'),'idct':result.get('idct',{}).get('sha256'),'integrity':result.get('integrity',{}).get('semantic_sha256'),'comparisons':{k:{n:v['status'] for n,v in c.items()} for k,c in result['comparisons'].items()}}),flush=True)
    assert result['status']=='PASS'
if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    else:main()
