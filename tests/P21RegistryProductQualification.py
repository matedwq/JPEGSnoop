"""P2.1c2a: real product LTCG and actual Batch harness, against exact P1 images.
No historical gate is rewritten; PGO re-training and timing are separate.
"""
import argparse,json,os,re,shutil,subprocess,sys
from pathlib import Path
import P14PgoPipeline as pgo
import P14StableCpp23Trial as trial
import P14SignatureCacheArmCompact as compact
import P14Cpp23CacheFullRegression as full
import P14LtcgAdoption as adoption
from P13NetworkPEDiagnosis import save,sha
from P11DependencyBaseline import PRODUCTION_PATHS
import P21RegistryIntegration as integration
ROOT=Path(__file__).resolve().parents[1]
PIN='c30e66fd2b8259e826bc7268221dbc22a3d3c3b6'
BASE='d6e3dca75ba847cddd4dc404a3ebddb8e32a0022'
RUN=49323085681
SETTINGS_RUN=49460163165
NAMES={'x64':'JPEGsnoop-1.8.6.8','ARM64':'JPEGsnoop-1.8.6.8-ARM64'}
PGO={'x64':4528128,'ARM64':5159936}
REF={
 'x64':{'product':'b0e04d3399deaaa1dd2cb373e0c9aaa1d4d7d9568f385386808d27ada711786d','harness':'065fb449743af70f9c8c82446107e0b268a8c4a259116b4477321b9c594d0118'},
 'ARM64':{'product':'bd7a5a165dbdac353ccff4fab2b2389387ccb152002e937de7e43bf052f3f5cb','harness':'017a4646699710806673ba29a559e219d00c5c80b6989c97fa84fc66513e4b66'}}
def git(*args):return subprocess.check_output(['git','-C',str(ROOT),*args])
def gate(verdict):
    assert not git('diff','--name-only',PIN,'HEAD','--',*PRODUCTION_PATHS)
    assert not git('diff','--name-only','HEAD','--',*PRODUCTION_PATHS)
    assert not git('status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS)
    changed=git('diff','--name-only',BASE,'HEAD','--',*PRODUCTION_PATHS).decode().splitlines()
    assert set(changed)=={'source/NativeRegistry.h','source/SnoopConfig.cpp'}
    q=pgo.load(verdict/'comparison.json')
    assert q['status']=='PASS' and q['decision']=='REGISTRY_SETTINGS_FUNCTIONAL_PASS' and not q['errors']
    assert q['native_run']==integration.NATIVE_RUN and q['native_commit']==integration.NATIVE_COMMIT
    assert q['native_source']['sha256']==integration.NATIVE_SHA
    assert set(q['architectures'])==set(NAMES)
    for a in q['architectures'].values():
        assert a['status']=='PASS' and a['log']==integration.NATIVE_LOG and a['schema']['stored_values']==288
    rows={}
    for path in changed:
        raw=git('show',PIN+':'+path);cur=(ROOT/path).read_bytes()
        norm=lambda b:b.replace(b'\r\n',b'\n')
        assert norm(raw)==norm(cur)
        assert sha(raw)==q['source_evidence'][path]['git_blob_sha256']
        assert sha(norm(raw))==q['source_evidence'][path]['canonical_lf_sha256']
        rows[path]=sha(raw)
    assert git('show',BASE+':JPEGsnoop.vcxproj')==git('show','HEAD:JPEGsnoop.vcxproj')
    assert len(trial.tree(ROOT))==138
    return {'pin':PIN,'baseline':BASE,'blobs':rows,'project':sha(git('show','HEAD:JPEGsnoop.vcxproj')),'settings_run':SETTINGS_RUN,'settings_verdict':pgo.fileinfo(verdict/'comparison.json')}
def audit():
    # Source census, not a reachability claim. Retain legacy wrapper pending
    # explicit review of every consumer and linked-symbol evidence.
    names=re.findall(r'\bclass\s+(CReg\w+)',(ROOT/'source/Registry.h').read_text(encoding='utf-8-sig'))
    assert 'CRegDWORD' in names and 'CRegString' in names
    pattern=re.compile(r'\b(?:'+ '|'.join(sorted(set(names)))+r')\b|#\s*include\s*["<]Registry\.h[">]',re.I)
    hits={}
    for p in sorted((ROOT/'source').rglob('*')):
        if p.suffix.lower() not in ('.h','.hpp','.cpp','.c','.inl') or p.name.lower() in ('registry.h','registry.cpp'):continue
        lines=[{'line':i,'text':l.strip()} for i,l in enumerate(p.read_text(encoding='utf-8-sig',errors='replace').splitlines(),1) if pattern.search(l)]
        if lines:hits[p.relative_to(ROOT).as_posix()]=lines
    assert 'source/SnoopConfig.cpp' not in hits
    return {'classes':sorted(set(names)),'other_source_references':hits,'method':'lexical census, comments included; not proof of dead code'}
def reference(folder,arch):
    q=pgo.load(folder/'pgo.json')
    assert q['status']=='PASS_EXPERIMENT' and q['architecture']==arch and q['size_pass']
    assert q['source']['new_project']==sha(git('show',BASE+':JPEGsnoop.vcxproj'))
    assert q['size']=={'reference':adoption.QUALIFIED[arch],'candidate':PGO[arch]}
    images={}
    for kind in ('product','harness'):
        z=q[kind];assert z['stage']=='PASS' and z['objects_unchanged'] and z['compiler_unchanged']
        p=list((folder/kind/'reference').glob('*.exe'));assert len(p)==1
        p=p[0].resolve()
        info=pgo.fileinfo(p)
        assert info=={'bytes':z['reference']['pe']['bytes'],'sha256':REF[arch][kind]} and z['reference']['sha256']==info['sha256']
        assert pgo.machine(p)==pgo.MACHINE[arch]
        images[kind]=p
    assert q['corpora']['holdout']==pgo.input_manifest(folder/'holdout-input')
    return q,images
def size_gate(n,arch):
    return n<=adoption.CAP[arch] and 10*n<=11*PGO[arch] and 10*n<=11*adoption.QUALIFIED[arch]
def verify_result(q,old,arch,folder):
    assert q['status']=='PASS_LTCG_TRIAL' and q['architecture']==arch
    assert q['reference_run']==RUN and q['reference_hashes']==REF[arch]
    for kind in ('product','harness'):
        z=q['builds'][kind]
        p=folder/kind/(NAMES[arch]+'.exe' if kind=='product' else 'NativeBatchHarness.exe')
        assert pgo.fileinfo(p)==z['file'] and pgo.machine(p)==pgo.MACHINE[arch]
        pe=trial.detailed_pe(p);assert pe==z['pe']
        assert pe['resources']==old[kind]['reference']['pe']['resources'] and len(pe['resources'])==129
        assert z['dlls']==old[kind]['reference']['dlls'] and not any('pgort' in d.lower() for d in z['dlls'])
        text=(folder/kind/'link-reference.txt').read_text(encoding='utf-8')
        assert re.search(r'(?i)(?<!\S)/LTCG(?!\S)',text) and '/GENPROFILE:' not in text.upper() and '/USEPROFILE:' not in text.upper()
    assert q['size']=={'reference':adoption.QUALIFIED[arch],'candidate':q['builds']['product']['file']['bytes'],'p1_pgo':PGO[arch],'cap':min(adoption.CAP[arch],PGO[arch]*11//10)}
    assert q['size_pass']==size_gate(q['size']['candidate'],arch)
    assert q['runtime']['C']==q['runtime']['D']==old['runtime']['C']
    assert q['db']['status']=='PASS_PARITY_ONLY' and q['db']['reference']==q['db']['candidate'], 'DB candidate/reference parity'
    assert q['db']['reference']==old['db']['reference'], 'DB historical exact replay (including DB-001 state)'
    assert q['db']['db001_status']==old['db']['db001_status']
    for phase in ('reference','candidate'):
        for name,key in (('local-db-search-added-analysis.txt','search-added'),('local-db-search-restored-analysis.txt','search-restored')):
            f=folder/('db-'+phase)/name
            actual={'sha256':sha(f.read_bytes()),'length':f.stat().st_size}
            assert actual==q['db'][phase]['local']['observations'][key]==old['db']['reference']['local']['observations'][key],(phase,key,actual)
    assert q['product_check']['C']==q['product_check']['D']==old['product']['holdout'], 'GUI Batch historical parity'
    assert q['harness_check']['C']==q['harness_check']['D']==old['harness']['holdout'], 'Mixed harness historical parity'
    assert q['smoke']==old['smoke'], 'Historical signature/YCC/Batch smoke parity'
    for label in 'CD':
        assert pgo.fileinfo(folder/(label+'-variants.bin'))['sha256']==compact.VARIANTS
        assert (folder/(label+'-variants.bin')).stat().st_size==compact.cache.QUERY_COUNT
    for label in 'CD':
        for case in ('w1-n2','w1-n8'):
            obs=pgo.load(folder/('product-check-'+label)/case/'batch-observation.json')
            assert obs['status']=='PASS' and obs['final_process_exit']==0
            assert obs['final_exports']==q['product_check'][label][case]['exports']
    assert q['audit']==audit()
def native(out,arch,prior,verdict):
    assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    assert os.environ.get('RUNNER_ARCH','').upper()==arch.upper() and not os.environ.get('VCPROFILE_PATH')
    out=out.resolve();prior=prior.resolve();verdict=verdict.resolve()
    # The legacy report includes the absolute source JPEG path. Preserve the
    # historical work directory exactly, not a normalization or ignored field.
    assert out==ROOT/'_pgo_report',('DB oracle path must match P1',str(out))
    out.mkdir(parents=True)
    source=gate(verdict);old,ref=reference(prior,arch)
    result={'status':'RUNNING','architecture':arch,'source':source,'reference_run':RUN,'reference_hashes':REF[arch],'builds':{},'audit':audit()}
    save(out/'product-qualification.json',result)
    for kind in ('product','harness'):(out/kind).mkdir()
    obj=ROOT/arch/'Release';exe=obj/(NAMES[arch]+'.exe')
    pgo.run(['msbuild',str(ROOT/trial.FILE),'/nologo','/m','/t:Rebuild','/p:Configuration=Release','/p:Platform='+arch,'/verbosity:minimal'],ROOT,out/'product/build.log')
    product=out/'product'/exe.name;shutil.copyfile(exe,product)
    pgo.commands(obj,out/'product','reference')
    trial.capture(obj,'candidate','Release',out/'product/compiler')
    generate=trial.generate
    def harness_generate(root,work,platform):
        hp=generate(root,work,platform)
        raw=hp.read_text(encoding='utf-8')
        anchor=r'$(MSBuildProjectDirectory)\source';assert anchor in raw
        hp.write_text(raw.replace(anchor,str(root/'source')),encoding='utf-8')
        app=work/'NativeBatchApp.cpp'
        app.write_text(compact.cache.app_patch(app.read_text(encoding='utf-8-sig')),encoding='utf-8-sig')
        return hp
    try:
        trial.generate=harness_generate
        harness,_=trial.harness_build(ROOT,arch,'Release','candidate',out/'harness',out/'harness-work')
    finally:trial.generate=generate
    pgo.commands(out/'harness-work/obj',out/'harness','reference')
    images={'product':product,'harness':harness}
    for kind,p in images.items():
        pe=trial.detailed_pe(p);dlls=trial.imports(p,out/kind)
        assert pe['machine']==pgo.MACHINE[arch] and pe['resources']==old[kind]['reference']['pe']['resources'] and len(pe['resources'])==129
        assert dlls==old[kind]['reference']['dlls']
        result['builds'][kind]={'file':pgo.fileinfo(p),'pe':pe,'dlls':dlls}
    n=product.stat().st_size
    result['size']={'reference':adoption.QUALIFIED[arch],'candidate':n,'p1_pgo':PGO[arch],'cap':min(adoption.CAP[arch],PGO[arch]*11//10)}
    result['size_pass']=size_gate(n,arch)
    save(out/'product-qualification.json',result)
    products={'C':ref['product'],'D':product};exes={'C':ref['harness'],'D':harness}
    result['runtime']={k:trial.runtime(e,ROOT,out/('runtime-'+k)) for k,e in products.items()}
    result['db']=pgo.db_gate(products['C'],products['D'],ROOT,out,arch)
    save(out/'product-qualification.json',result)
    # Persist and verify the exact report bytes rather than silently allowing
    # a different path or historical DB-001 outcome.
    for phase in ('reference','candidate'):
        for name,key in (('local-db-search-added-analysis.txt','search-added'),('local-db-search-restored-analysis.txt','search-restored')):
            f=out/('db-'+phase)/name
            actual={'sha256':sha(f.read_bytes()),'length':f.stat().st_size}
            assert actual==result['db'][phase]['local']['observations'][key]==old['db']['reference']['local']['observations'][key],(phase,key,actual)
    print('Registry DB exact oracle '+json.dumps({'arch':arch,'db001_status':result['db']['db001_status'],'exact_historical_report_hashes':True}),flush=True)
    result['product_check']={k:pgo.product_check(e,ROOT,out/('product-check-'+k)) for k,e in products.items()}
    result['harness_check']={k:pgo.harness_work(e,prior/'holdout-input',out/('harness-check-'+k)) for k,e in exes.items()}
    result['smoke']=pgo.smoke({'reference':exes['C'],'candidate':exes['D']},out/'smoke')
    for label,e in exes.items():
        dest=out/(label+'-variants.bin')
        cp=subprocess.run([str(e),'--signature-variants',str(dest)],capture_output=True,timeout=300)
        assert cp.returncode==0 and sha(dest.read_bytes())==compact.VARIANTS
    reg=out/'regression';reg.mkdir()
    common=['--reference-exe',exes['C'],'--candidate-exe',exes['D'],'--arch',arch]
    save(reg/'provenance.json',{'reference_commit':BASE,'candidate_commit':PIN,'comparison':'P1 LTCG versus native registry LTCG','note':'Historical version labels are harness aliases'})
    for script,extra in (('P12HistoricalBaseline.py',['--root',out/'extract','--report',reg/'historical.json','--provenance',reg/'provenance.json']),('P12HistoricalRepair.py',['--root',out/'repair','--report',reg/'repair.json'])):
        subprocess.run([sys.executable,str(ROOT/'tests'/script),*map(str,common+extra)],cwd=ROOT,check=True)
    full.historical(reg,prior/'regression',{k:{'sha256':sha(e.read_bytes())} for k,e in exes.items()},'CD')
    assert gate(verdict)==source
    # Retain the full assembled evidence even if any final assertion fails.
    result['status']='REVIEW_FINAL'
    save(out/'product-qualification.json',result)
    result['status']='PASS_LTCG_TRIAL'
    try:
        verify_result(result,old,arch,out)
    except Exception:
        result['status']='FAIL_FINAL'
        result['verification_error']=__import__('traceback').format_exc()
        save(out/'product-qualification.json',result)
        raise
    save(out/'product-qualification.json',result)
    print('P2.1c2a native '+json.dumps({'arch':arch,'size':result['size'],'size_pass':result['size_pass'],'audit':result['audit']}),flush=True)
def cross(root,out):
    source=gate(root/'settings');rows={}
    for arch in NAMES:
        f=root/arch;prior=root/('p1-'+arch);old,ref=reference(prior,arch)
        q=pgo.load(f/'product-qualification.json')
        assert q['source']==source
        verify_result(q,old,arch,f)
        full.historical(f/'regression',prior/'regression',
            {'C':{'sha256':REF[arch]['harness']},'D':q['builds']['harness']['file']},'CD')
        rows[arch]={'size':q['size'],'size_pass':q['size_pass'],'historical':7,'repair':33,'ycc':48,'signature_variants':compact.cache.QUERY_COUNT,'product':q['builds']['product']['file'],'harness':q['builds']['harness']['file'],'audit':q['audit']}
    result={'status':'PASS_LTCG_TRIAL','decision':'PGO_REQUALIFICATION_REQUIRED' if all(v['size_pass'] for v in rows.values()) else 'SIZE_REVIEW','source':source,'reference_run':RUN,'architectures':rows,'errors':[]}
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('P2.1c2a product cross '+json.dumps(result),flush=True)
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]).resolve(),Path(sys.argv[3]))
    else:
        a=argparse.ArgumentParser()
        for k in ('out','prior','settings'):a.add_argument('--'+k,type=Path,required=True)
        a.add_argument('--arch',choices=tuple(NAMES),required=True)
        v=a.parse_args();native(v.out,v.arch,v.prior,v.settings)
