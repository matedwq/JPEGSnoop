"""P1.4b7: commit exactly the qualified effective v145 project configuration."""
import argparse,json,re,shutil,subprocess,sys,traceback
from pathlib import Path
import P14StableCpp23Trial as trial
import P14SignatureCacheArmCompact as compact
import P14Cpp23CacheFullRegression as full
from P14Cpp20Trial import checked_checkout
from P13NetworkPEDiagnosis import save,sha
from P14DebugQualification import smoke,run
from P13OfflineTailTrial import db_gate
PIN='280b726d38209b4c87eeacf514ab718ca99738f5'
CAPS={'x64':4605440,'ARM64':5448704}
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def patch(raw):
    raw=trial.v145(raw)
    pattern=rb'<PropertyGroup Condition="[^"]*(Debug|Release)\|ARM64\x27" Label="Configuration">[\s\S]*?</PropertyGroup>'
    old=rb'    <PlatformToolset Condition="\x27\$\(VisualStudioVersion\)\x27 != \x2718\.0\x27">v143</PlatformToolset>\r?\n    <PlatformToolset Condition="\x27\$\(VisualStudioVersion\)\x27 == \x2718\.0\x27">v145</PlatformToolset>'
    def change(m):
        s,n=re.subn(old,b'    <PlatformToolset>v145</PlatformToolset>',m.group())
        assert n==1
        return s
    raw,n=re.subn(pattern,change,raw)
    assert n==2 and raw.count(b'<PlatformToolset>v145</PlatformToolset>')==4
    return raw
def gate(base,cur):
    assert trial.git(base,'rev-parse','HEAD').decode().strip()==PIN
    a,b=trial.tree(base),trial.tree(cur)
    assert len(a)==len(b)==135 and a.keys()==b.keys()
    assert {k for k in a if a[k]!=b[k]}=={trial.FILE}
    old,new=(trial.git(p,'show','HEAD:'+trial.FILE) for p in (base,cur))
    assert patch(old)==new
    for p,raw in ((base,old),(cur,new)):
        checked_checkout(trial.FILE,raw,(p/trial.FILE).read_bytes())
    sig=trial.git(cur,'show','HEAD:'+compact.cache.SOURCE)
    assert sha(sig)==full.SOURCES['new']
    return {'changed':[trial.FILE],'unchanged':134,'project_old_sha256':sha(old),'project_new_sha256':sha(new),'cache_sha256':sha(sig)}
def identity(root,arch,config,folder):
    if arch=='x64':return trial.toolset(root,config,folder,'v145')
    folder.mkdir(parents=True,exist_ok=True)
    cp=subprocess.run(['msbuild','JPEGsnoop.vcxproj','/nologo','/p:Configuration='+config,'/p:Platform=ARM64','/getProperty:PlatformToolset,VCToolsInstallDir,VCToolsVersion,WindowsTargetPlatformVersion'],cwd=root,capture_output=True,text=True,check=True,timeout=120)
    value=json.loads(cp.stdout)['Properties']
    save(folder/'toolset.json',value)
    assert value['PlatformToolset']=='v145' and value['VCToolsVersion'].startswith('14.52.'),value
    print('ARM64 toolset identity '+json.dumps(value),flush=True)
    return value
def native(base,out,arch,name):
    root=Path(__file__).resolve().parents[1];base=base.resolve();out=out.resolve()
    source=gate(base,root);out.mkdir(parents=True,exist_ok=True)
    project=root/trial.FILE
    committed=project.read_bytes()
    reference=(base/trial.FILE).read_bytes()
    assert patch(reference)==committed
    # Only the reference needs transient x64 toolset substitution, as in b5/b6.
    if arch=='x64':reference=trial.v145(reference)
    product={};harness={};rows={};snaps={}
    result={'status':'RUNNING','architecture':arch,'source':source,'builds':rows}
    save(out/'adoption.json',result)
    original=trial.generate
    def variants(base,work,arch):
        p=original(base,work,arch);app=work/'NativeBatchApp.cpp'
        app.write_text(compact.cache.app_patch(app.read_text(encoding='utf-8-sig')),encoding='utf-8-sig')
        return p
    try:
        for label,data in (('reference',reference),('candidate',committed)):
            project.write_bytes(data)
            if label=='candidate':
                # Build the actual committed configuration without a toolset override.
                gate(base,root)
            for config in ('Release','Debug'):
                key=config.lower()+'-'+label;folder=out/key
                ident=identity(root,arch,config,out/('identity-'+key))
                if config=='Release':
                    snaps[label]=trial.snapshot(root,arch,name,out,key)
                    exe=folder/'product.exe'
                else:
                    folder.mkdir()
                    run(['msbuild','JPEGsnoop.sln','/m','/t:Rebuild','/p:Configuration=Debug','/p:Platform='+arch,'/verbosity:minimal'],root,folder/'build.log')
                    files=list((root/arch/'Debug').glob('*.exe'));assert len(files)==1
                    exe=folder/'product.exe';shutil.copyfile(files[0],exe)
                pe=trial.detailed_pe(exe)
                assert pe['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
                dlls=trial.imports(exe,folder)
                named=folder/(name+'.exe');shutil.copyfile(exe,named);product[key]=named
                compiler=trial.capture(root/arch/config,'candidate',config,folder/'product-compiler')
                h,hc=trial.harness_build(root,arch,config,'candidate',folder,out/('harness-'+config.lower()))
                harness[key]=h
                rows[key]={'pe':pe,'dlls':dlls,'compiler':compiler,'harness_compiler':hc,'toolset':ident,'harness_sha256':sha(h.read_bytes())}
                save(out/'adoption.json',result)
        trial.generate=variants
        folder=out/'semantic-candidate';folder.mkdir()
        h,hc=trial.harness_build(root,arch,'Release','candidate',folder,out/'harness-release')
        dest=out/'variants-candidate.bin'
        cp=subprocess.run([str(h),'--signature-variants',str(dest)],capture_output=True,timeout=300)
        assert cp.returncode==0 and dest.stat().st_size==compact.cache.QUERY_COUNT and sha(dest.read_bytes())==compact.VARIANTS
        result['semantic_sha256']=sha(dest.read_bytes())
    finally:
        trial.generate=original;project.write_bytes(committed);gate(base,root)
    for config in ('Release','Debug'):
        prefix=config.lower();a,b=(rows[prefix+'-'+label] for label in ('reference','candidate'))
        compact.same(a['compiler'],b['compiler'],config)
        compact.same(a['harness_compiler'],b['harness_compiler'],config)
        assert a['toolset']==b['toolset'] and a['dlls']==b['dlls'] and a['pe']['resources']==b['pe']['resources']
        assert a['pe']['sections']==b['pe']['sections']
        result[prefix+'_smoke']=smoke({label:harness[prefix+'-'+label] for label in ('reference','candidate')},out/(prefix+'-smoke'))
        profiles={label:trial.runtime(product[prefix+'-'+label],root,out/(prefix+'-profile-'+label)) for label in ('reference','candidate')}
        assert profiles['reference']==profiles['candidate'];result[prefix+'_runtime']=profiles
        save(out/'adoption.json',result)
    pe=trial.compare(snaps['reference'],snaps['candidate']);result['release_pe']=pe
    assert pe['exact_sections'] and pe['exact_resources'] and not pe['removed_symbols'] and not pe['added_symbols']
    try:
        result['local_db']=db_gate(product['release-reference'],product['release-candidate'],root,out,arch)
    except Exception:
        result['local_db']={'status':'REVIEW','error':traceback.format_exc()}
        print('Local DB adoption review '+json.dumps(result['local_db']),flush=True)
    save(out/'adoption.json',result)
    result['language']=trial.feature_probe(root,'23',out/'language-probe')
    assert 'MSC_VER=1952' in result['language']['evidence']
    result['size']={label:rows['release-'+label]['pe']['bytes'] for label in ('reference','candidate')}
    result['status']='PASS' if result['size']['candidate']==result['size']['reference'] and result['size']['candidate']<=CAPS[arch] and result['local_db']['status']=='PASS_PARITY_ONLY' else 'REVIEW'
    save(out/'adoption.json',result)
    print('Stable toolset adoption '+json.dumps({'status':result['status'],'arch':arch,'size':result['size'],'source':source,'semantic_sha256':result['semantic_sha256']}),flush=True)
def cross(root,out):
    cur=Path(__file__).resolve().parents[1]
    source=gate(cur/'_baseline',cur)
    prior=load(root/'prior-cross'/'comparison.json')
    assert prior['status']=='PASS' and not prior['errors'] and prior['source']['new_sha256']==source['cache_sha256']
    assert prior['fresh_batch']+prior['retained']['batch']==9648 and prior['fresh_signature']+prior['retained']['signature']==5408
    pinned=load(root/'adoption-prior'/'comparison.json')
    assert pinned['status']=='REVIEW' and pinned['source']==source
    assert set(pinned['architectures'])=={'ARM64'} and pinned['architectures']['ARM64']['status']=='PASS'
    assert len(pinned['errors'])==1 and pinned['errors'][0].startswith('x64 ')
    incomplete=load(root/'adoption-prior-x64'/'adoption.json')
    assert incomplete['source']==source and incomplete['status']=='RUNNING' and incomplete['architecture']=='x64'
    assert set(incomplete['builds'])=={config+'-'+label for config in ('release','debug') for label in ('reference','candidate')}
    result={'status':'REVIEW','source':source,'retained_batch':9648,'retained_signature':5408,'retained_adoption_review':pinned['errors'],'architectures':{},'errors':[]}
    for arch in ('x64','ARM64'):
        try:
            f=root/arch;q=load(f/'adoption.json');p=root/('compact-'+arch);old=load(p/'integration.json')
            assert q['status']=='PASS' and q['source']==source and q['architecture']==arch
            assert old['status']=='PASS' and old['source']['new_sha256']==source['cache_sha256']
            raw=(f/'variants-candidate.bin').read_bytes()
            assert raw==(p/'variants-candidate.bin').read_bytes() and len(raw)==compact.cache.QUERY_COUNT and sha(raw)==compact.VARIANTS
            assert q['semantic_sha256']==compact.VARIANTS
            for config in ('Release','Debug'):
                prefix=config.lower();x,y=(q['builds'][prefix+'-'+label] for label in ('reference','candidate'))
                compact.same(x['compiler'],y['compiler'],config);compact.same(x['harness_compiler'],y['harness_compiler'],config)
                assert x['toolset']==y['toolset'] and x['toolset']['PlatformToolset']=='v145'
                assert x['toolset']['VCToolsVersion'].startswith('14.52.')
                assert x['dlls']==y['dlls']==old['builds'][prefix+'-candidate']['dlls']
                assert x['pe']['resources']==y['pe']['resources']==old['builds'][prefix+'-candidate']['pe']['resources']
                assert x['pe']['sections']==y['pe']['sections']
                assert q[prefix+'_smoke']['signature_sha256']==compact.SIG and q[prefix+'_smoke']['ycc_cases']==48
                assert q[prefix+'_runtime']['reference']==q[prefix+'_runtime']['candidate']
            pe=q['release_pe'];assert pe['exact_sections'] and pe['exact_resources'] and not pe['removed_symbols'] and not pe['added_symbols']
            assert q['local_db']['status']=='PASS_PARITY_ONLY' and q['local_db']['reference']==q['local_db']['candidate']
            assert q['language']['mode']=='23' and 'MSC_VER=1952' in q['language']['evidence']
            assert q['size']['reference']==q['size']['candidate']<=CAPS[arch]
            builds={label:{'sha256':q['builds']['release-'+key]['harness_sha256']} for label,key in (('C','reference'),('D','candidate'))}
            full.historical(f,p,builds,'CD')
            result['architectures'][arch]={'status':'PASS','size':q['size'],'historical':7,'repair':33,'variants':sha(raw),'toolset':'v145','same_compiler_commands':True,'same_sections':True}
        except Exception:result['errors'].append(arch+' '+traceback.format_exc())
    assert result['architectures'].get('ARM64')==pinned['architectures']['ARM64']
    result['status']='PASS' if not result['errors'] else 'REVIEW'
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('Stable toolset adoption cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS'
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser()
        for k in ('base','out'):p.add_argument('--'+k,type=Path,required=True)
        p.add_argument('--arch',choices=('x64','ARM64'),required=True);p.add_argument('--name',required=True)
        a=p.parse_args();native(a.base,a.out,a.arch,a.name)
