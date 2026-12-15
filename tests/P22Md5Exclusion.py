"""P2.2e: exclude legacy MD5 from product and harness; retain all strict DB and regression gates."""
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
import P22NativeMd5 as md5
import P21RegistryCompact as registry
from P13OfflineTailTrial import local_db, EMPTY, RECORD
import P22Md5Integration as md5_integration
ROOT=Path(__file__).resolve().parents[1]
PIN='f55c6c8ec85cc6b33acf8d669f2d354fd85e3b92'
TIMING_RUN=49465768667
PROJECTS={'JPEGsnoop.vcxproj','JPEGsnoop.vcxproj.filters'}
BASE='d6e3dca75ba847cddd4dc404a3ebddb8e32a0022'
RUN=49323085681
SETTINGS_RUN=49460163165
NAMES={'x64':'JPEGsnoop-1.8.6.8','ARM64':'JPEGsnoop-1.8.6.8-ARM64'}
PGO={'x64':4528128,'ARM64':5159936}
REF={
 'x64':{'product':'b0e04d3399deaaa1dd2cb373e0c9aaa1d4d7d9568f385386808d27ada711786d','harness':'065fb449743af70f9c8c82446107e0b268a8c4a259116b4477321b9c594d0118'},
 'ARM64':{'product':'bd7a5a165dbdac353ccff4fab2b2389387ccb152002e937de7e43bf052f3f5cb','harness':'017a4646699710806673ba29a559e219d00c5c80b6989c97fa84fc66513e4b66'}}
def git(*args):return subprocess.check_output(['git','-C',str(ROOT),*args])
COMPACT_BASE='556baa738072c28355d307e0f315f4d6168a67d9'
EXCLUSION_RUN=49479455812
CHANGED={'source/NativeRegistry.h','source/SnoopConfig.cpp'}
MD5_CHANGED={'source/NativeMd5.h','source/JfifDecode.cpp'}
DB_PIN='de70caade3b9e3977dbe4fc05e809f066611314e'
DB_PATH='source/DbSigs.cpp'
DB_RUN=49514467402
DB_CROSS={'bytes':3962,'sha256':'aed1ca3be352c992d2db915b4906dd8faae626a485805137694c4d178eb54fd4'}
DB_X64_REPORT={'bytes':176211,'sha256':'8ca1e0b4c013bc2bbd63943a06ddfb0252f4a2e100210158195c24fc5e3f388a'}
DB_LTCG={'x64':4594176,'ARM64':5408256}
def db_truth(root):
    v=root/'_db-verdict/comparison.json'
    assert pgo.fileinfo(v)==DB_CROSS
    q=pgo.load(v)
    assert q['status']=='PASS_LTCG_TRIAL' and q['decision']=='MD5_LTCG_INTEGRATION_PASS' and not q['errors']
    assert set(q['architectures'])==set(NAMES)
    assert all(row['size_pass'] and row['md5_cases']==366 and row['md5_log']==md5.LOG for row in q['architectures'].values())
    f=root/'_db-x64/product-qualification.json'
    assert pgo.fileinfo(f)==DB_X64_REPORT
    n=pgo.load(f)
    assert n['status']=='PASS_LTCG_TRIAL' and n['architecture']=='x64' and n['source']==q['source']
    assert n['builds']['product']['file']==q['architectures']['x64']['product']
    assert n['db']['status']=='PASS_PARITY_ONLY' and n['db']['db001_status']=='PASS'
    assert n['db']['reference']==n['db']['candidate']
    expected=n['db']['candidate']
    strict_db(expected)
    return q,expected

def strict_db(a):
    assert a['db001_status']=='PASS' and a['local']['status']=='PASS' and a['local']['add_persistence']=='PASS'
    obs=a['local']['observations']
    for k in ('added-before-ack','added','remove-cancel','manage-roundtrip'):
        assert obs[k]['sha256']==RECORD and obs[k]['bytes']==252 and len(obs[k]['rows'])==1
        assert obs[k]['rows']==[a['local']['expected']]
    for k in ('cancelled','removed','final'):
        assert obs[k]['sha256']==EMPTY and obs[k]['bytes']==48 and obs[k]['rows']==[]
    r=a['restart']['immediate-add']
    assert r['status']=='PASS' and r['expected_user_count']==1 and r['input_db_sha256']==RECORD and r['input_db_bytes']==252
    assert len(r['matching_rows'])==len(r['manage_rows'])==1 and r['final_db_sha256']==RECORD and r['exit_code']==0
    assert a['restart']['managed']['status']==a['restart']['removed']['status']=='PASS'
    assert a['local']['db_restored'] and a['local']['other_files_unchanged']

def db_compare(old,new,source,out,arch,expected):
    work=out.resolve()/'db-isolated'
    a=local_db(old,source,work,out/'db-reference',arch)
    b=local_db(new,source,work,out/'db-candidate',arch)
    return {'status':'PASS_DB001_FIXED' if b==expected else 'FAIL_DB001','db001_status':b['db001_status'],'reference':a,'candidate':b}

MD5_RUN=49510227866
MD5_VERDICT={'bytes':3591,'sha256':'ff2bd39b942f93c1414c851b5e68c65da6118f5d346c43da1489c1d264a2b585'}
def source_oracle():
    # Compare original raw bytes; legacy JfifDecode.cpp is not UTF-8.
    before_raw=git('show',PIN+':source/JfifDecode.cpp')
    actual_raw=git('show','HEAD:source/JfifDecode.cpp')
    before=before_raw.replace(b'\r\n',b'\n')
    actual=actual_raw.replace(b'\r\n',b'\n')
    include=b'// Preserve the Windows/MFC macros outside the portable MD5 header.\n#pragma push_macro("min")\n#pragma push_macro("max")\n#undef min\n#undef max\n#include "NativeMd5.h"\n#pragma pop_macro("max")\n#pragma pop_macro("min")'
    pairs=((b'#include "Md5.h"',include,1),(b'MD5_CTX',b'jpeg_md5::Context',2),
        (b'MD5Init(&sMd5, 0);',b'jpeg_md5::init(sMd5);',2),
        (b'MD5Update(&sMd5, pHashIn, nLenHashIn);',b'jpeg_md5::update(sMd5, pHashIn, nLenHashIn);',2),
        (b'MD5Final(&sMd5);',b'jpeg_md5::finish(sMd5);',2))
    expected=before
    for a,b,n in pairs:
        assert expected.count(a)==n
        expected=expected.replace(a,b)
    if actual!=expected:
        offset=next((i for i,(x,y) in enumerate(zip(actual,expected)) if x!=y),min(len(actual),len(expected)))
        raise AssertionError({'offset':offset,'actual_bytes':len(actual),'expected_bytes':len(expected),
            'actual_hex':actual[max(0,offset-16):offset+32].hex(),
            'expected_hex':expected[max(0,offset-16):offset+32].hex(),
            'actual_sha256':sha(actual),'expected_sha256':sha(expected)})
    assert bytes(x for x in before if x>=128)==bytes(x for x in actual if x>=128)
    assert len(before_raw)==263949 and len(actual_raw)==264206
    assert git('rev-parse',PIN+':source/JfifDecode.cpp').strip()==b'bc30a113a1e4c8f6707ce0bfd900c55ad386faec'
    assert git('rev-parse','HEAD:source/JfifDecode.cpp').strip()==b'cb0687ac3895e984de7ae8e8120101c0be110556'
    assert actual_raw==before_raw.replace(b'#include "Md5.h"',include.replace(b'\n',b'\r\n')).replace(b'MD5_CTX',b'jpeg_md5::Context').replace(b'MD5Init(&sMd5, 0);',b'jpeg_md5::init(sMd5);').replace(b'MD5Update(&sMd5, pHashIn, nLenHashIn);',b'jpeg_md5::update(sMd5, pHashIn, nLenHashIn);').replace(b'MD5Final(&sMd5);',b'jpeg_md5::finish(sMd5);')
    assert sha(actual)=='9979d7fd06a7b7de3bfdcf4a2344062a45ed4d52cbc3ca1677795e06640704d0'
    print('MD5 source byte oracle '+json.dumps({'original_raw_bytes':len(before_raw),'candidate_raw_bytes':len(actual_raw),
        'original_crlf':before_raw.count(b'\r\n'),'candidate_crlf':actual_raw.count(b'\r\n'),
        'original_sha256':sha(before_raw),'candidate_sha256':sha(actual_raw),'canonical_sha256':sha(actual),
        'exact_canonical_match':True,'non_ascii_bytes_preserved':True}),flush=True)
    assert expected.count(b'jpeg_md5::finish(sMd5);')==2

def gate(verdict):
    assert set(git('diff','--name-only',COMPACT_BASE,'HEAD','--',*PRODUCTION_PATHS).decode().splitlines())==CHANGED|MD5_CHANGED|{DB_PATH}|PROJECTS
    assert set(git('diff','--name-only',PIN,'HEAD','--',*PRODUCTION_PATHS).decode().splitlines())==MD5_CHANGED|{DB_PATH}|PROJECTS
    assert set(git('diff','--name-only',DB_PIN,'HEAD','--',*PRODUCTION_PATHS).decode().splitlines())=={DB_PATH}|PROJECTS
    assert not git('status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS)
    old=pgo.load(verdict/'comparison.json')
    assert old['status']=='PASS' and old['decision']=='REGISTRY_SETTINGS_FUNCTIONAL_PASS' and not old['errors']
    assert old['native_source']['sha256']==integration.NATIVE_SHA
    ex=verdict.parent/'_exclusion'/'comparison.json'
    q=pgo.load(ex)
    assert q['status']=='PASS_LTCG_TRIAL' and q['decision']=='EXCLUSION_PGO_TRIAL_REQUIRED' and not q['errors']
    assert q['source']['settings_verdict']==pgo.fileinfo(verdict/'comparison.json')
    assert q['source']['blobs']=={p:sha(git('show',COMPACT_BASE+':'+p)) for p in CHANGED}
    projects={p:sha(git('show','HEAD:'+p)) for p in sorted(PROJECTS)}
    old_projects=project_oracle()
    assert old_projects==q['source']['projects']
    assert set(q['architectures'])==set(NAMES)
    assert all(v['legacy_obj_absent'] and v['size_pass'] and v['delta_vs_registry_ltcg']==0 for v in q['architectures'].values())
    rows={}
    for path in sorted(CHANGED):
        raw=git('show','HEAD:'+path)
        assert (ROOT/path).read_bytes().replace(b'\r\n',b'\n')==raw.replace(b'\r\n',b'\n')
        rows[path]=sha(raw)
    assert len(trial.tree(ROOT))==139
    root=verdict.parent
    v=root/'_md5'/'comparison.json';assert pgo.fileinfo(v)==MD5_VERDICT
    m=pgo.load(v)
    assert m['status']=='PASS' and m['decision']=='MD5_INTEGRATION_TRIAL_ELIGIBLE' and not m['errors']
    assert m['legacy_run']==md5.RUN and m['legacy_verdict']==md5.VERDICT and m['linux']['ubsan'] and m['linux']['status']=='PASS'
    assert set(m['architectures'])==set(NAMES)
    for arch,z in m['architectures'].items():
        assert z['status']=='PASS' and z['log']==md5.LOG and z['source']==m['source']
    assert sha(git('show','HEAD:source/NativeMd5.h'))==m['source']['tests/P22NativeMd5.h']
    assert git('show','HEAD:source/NativeMd5.h')==git('show',PIN+':tests/P22NativeMd5.h')
    for path in MD5_CHANGED:
        raw=git('show','HEAD:'+path)
        assert (ROOT/path).read_bytes().replace(b'\r\n',b'\n')==raw.replace(b'\r\n',b'\n')
        rows[path]=sha(raw)
    source_oracle()
    previous,expected=db_truth(root)
    before=git('show',DB_PIN+':'+DB_PATH)
    after=git('show','HEAD:'+DB_PATH)
    anchor=b'\t\t// Now append it to the local database and resave\r\n\t\tm_sSigListExtra[m_nSigListExtraNum].strXMake'
    assert before.count(anchor)==1
    assert after==before.replace(anchor,b'\t\t// Now append it to the local database and resave\r\n\t\tm_sSigListExtra[m_nSigListExtraNum].bValid      = true;\r\n\t\tm_sSigListExtra[m_nSigListExtraNum].strXMake')
    assert (ROOT/DB_PATH).read_bytes().replace(b'\r\n',b'\n')==after.replace(b'\r\n',b'\n')
    assert previous['source']['blobs']==rows and previous['source']['projects']==old_projects
    rows[DB_PATH]=sha(after)
    prior=admit_previous(root)
    assert prior['source']['blobs']==rows and prior['source']['projects']==old_projects
    return {'db001_qualification_run':PREVIOUS_RUN,'db001_qualification_report':pgo.fileinfo(root/'_db-fixed/comparison.json'),'previous_projects':old_projects,'pin':COMPACT_BASE,'baseline':BASE,'blobs':rows,'project':projects['JPEGsnoop.vcxproj'],
        'settings_run':SETTINGS_RUN,'settings_verdict':pgo.fileinfo(verdict/'comparison.json'),
        'projects':projects,'exclusion_run':EXCLUSION_RUN,'exclusion_verdict':pgo.fileinfo(ex),'md5_run':MD5_RUN,'md5_verdict':MD5_VERDICT,'db_fix_run':DB_RUN,'db_fix_verdict':DB_CROSS}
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
    assert not hits, hits
    return {'classes':sorted(set(names)),'other_source_references':hits,'method':'lexical census, comments included; legacy files retained solely for historical test builds'}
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
def exclusion(obj,folder):
    # Actual compiled object inventory plus exact linker command; not just XML.
    objects=sorted(p.relative_to(obj).as_posix() for p in obj.rglob('*.obj'))
    assert objects and any(Path(p).stem.casefold()=='snoopconfig' for p in objects)
    assert not any(Path(p).stem.casefold()in ('registry','md5') for p in objects),objects
    link=(folder/'link-reference.txt').read_text(encoding='utf-8')
    assert not re.search(r'(?i)(?<![a-z0-9_])(?:Registry|Md5)\.obj(?![a-z0-9_])',link)
    return {'objects':objects,'link_sha256':pgo.fileinfo(folder/'link-reference.txt'),'legacy_registry_obj_absent':True,'legacy_md5_obj_absent':True}
def verify_result(q,old,arch,folder,expected):
    assert q['status']=='PASS_LTCG_TRIAL' and q['architecture']==arch
    assert q['reference_run']==RUN and q['reference_hashes']==REF[arch]
    for kind in ('product','harness'):
        z=q['builds'][kind]
        p=folder/kind/(NAMES[arch]+'.exe' if kind=='product' else 'NativeBatchHarness.exe')
        assert pgo.fileinfo(p)==z['file'] and pgo.machine(p)==pgo.MACHINE[arch]
        pe=trial.detailed_pe(p);assert pe==z['pe']
        assert pe['resources']==old[kind]['reference']['pe']['resources'] and len(pe['resources'])==129
        assert z['dlls']==old[kind]['reference']['dlls'] and not any('pgort' in d.lower() for d in z['dlls'])
        proof=z['exclusion'];assert proof['legacy_registry_obj_absent'] is True and proof['legacy_md5_obj_absent'] is True
        assert proof['objects'] and any(Path(p).stem.casefold()=='snoopconfig' for p in proof['objects'])
        assert not any(Path(p).stem.casefold() in ('registry','md5') for p in proof['objects'])
        assert proof['link_sha256']==pgo.fileinfo(folder/kind/'link-reference.txt')
        text=(folder/kind/'link-reference.txt').read_text(encoding='utf-8')
        assert not re.search(r'(?i)(?<![a-z0-9_])(?:Registry|Md5)\.obj(?![a-z0-9_])',text)
        assert re.search(r'(?i)(?<!\S)/LTCG(?!\S)',text) and '/GENPROFILE:' not in text.upper() and '/USEPROFILE:' not in text.upper()
    assert q['size']=={'reference':adoption.QUALIFIED[arch],'candidate':q['builds']['product']['file']['bytes'],'p1_pgo':PGO[arch],'cap':min(adoption.CAP[arch],PGO[arch]*11//10)}
    assert q['size_pass']==size_gate(q['size']['candidate'],arch)
    assert q['runtime']['C']==q['runtime']['D']==old['runtime']['C']
    assert q['db']['status']=='PASS_DB001_FIXED' and q['db']['db001_status']=='PASS'
    assert q['db']['reference']==old['db']['reference'], 'historical reference must not change'
    assert q['db']['candidate']==expected, 'both architectures must match exact successful AMD64 oracle'
    strict_db(q['db']['candidate'])
    assert old['db']['db001_status']==('PASS' if arch=='x64' else 'FAIL_MISSING_PERSISTED_ENTRY')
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
    assert q['audit']==audit() and q['md5_audit']==md5_audit()
def native(out,arch,prior,verdict):
    assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    assert os.environ.get('RUNNER_ARCH','').upper()==arch.upper() and not os.environ.get('VCPROFILE_PATH')
    out=out.resolve();prior=prior.resolve();verdict=verdict.resolve()
    # The legacy report includes the absolute source JPEG path. Preserve the
    # historical work directory exactly, not a normalization or ignored field.
    assert out==ROOT/'_pgo_report',('DB oracle path must match P1',str(out))
    out.mkdir(parents=True)
    source=gate(verdict);old,ref=reference(prior,arch)
    _,expected=db_truth(verdict.parent)
    registry_checks(out/'registry-checks',verdict.parent,arch)
    core_test(out/'md5-check',verdict.parent,arch)
    timing=timing_admission(verdict.parent/'_timing'/'comparison.json',arch)
    result={'status':'RUNNING','architecture':arch,'source':source,'reference_run':RUN,'reference_hashes':REF[arch],'builds':{},'audit':audit(),'md5_audit':md5_audit(),'prior_timing':timing}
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
        result['builds'][kind]={'file':pgo.fileinfo(p),'pe':pe,'dlls':dlls,'exclusion':exclusion(obj if kind=='product' else out/'harness-work/obj',out/kind)}
    n=product.stat().st_size
    result['size']={'reference':adoption.QUALIFIED[arch],'candidate':n,'p1_pgo':PGO[arch],'cap':min(adoption.CAP[arch],PGO[arch]*11//10)}
    result['size_pass']=size_gate(n,arch)
    save(out/'product-qualification.json',result)
    products={'C':ref['product'],'D':product};exes={'C':ref['harness'],'D':harness}
    result['runtime']={k:trial.runtime(e,ROOT,out/('runtime-'+k)) for k,e in products.items()}
    result['db']=db_compare(products['C'],products['D'],ROOT,out,arch,expected)
    save(out/'product-qualification.json',result)
    # Persist and verify the exact report bytes rather than silently allowing
    # a different path or historical DB-001 outcome.
    for phase in ('reference','candidate'):
        for name,key in (('local-db-search-added-analysis.txt','search-added'),('local-db-search-restored-analysis.txt','search-restored')):
            f=out/('db-'+phase)/name
            actual={'sha256':sha(f.read_bytes()),'length':f.stat().st_size}
            assert actual==result['db'][phase]['local']['observations'][key]==old['db']['reference']['local']['observations'][key],(phase,key,actual)
    strict_db(result['db']['candidate'])
    assert result['db']['candidate']==expected and result['db']['reference']==old['db']['reference']
    print('DB001 strict oracle '+json.dumps({'arch':arch,'db001_status':result['db']['db001_status'],'exact_historical_report_hashes':True}),flush=True)
    result['product_check']={k:pgo.product_check(e,ROOT,out/('product-check-'+k)) for k,e in products.items()}
    result['harness_check']={k:pgo.harness_work(e,prior/'holdout-input',out/('harness-check-'+k)) for k,e in exes.items()}
    result['smoke']=pgo.smoke({'reference':exes['C'],'candidate':exes['D']},out/'smoke')
    for label,e in exes.items():
        dest=out/(label+'-variants.bin')
        cp=subprocess.run([str(e),'--signature-variants',str(dest)],capture_output=True,timeout=300)
        assert cp.returncode==0 and sha(dest.read_bytes())==compact.VARIANTS
    reg=out/'regression';reg.mkdir()
    common=['--reference-exe',exes['C'],'--candidate-exe',exes['D'],'--arch',arch]
    save(reg/'provenance.json',{'reference_commit':BASE,'candidate_commit':git('rev-parse','HEAD').decode().strip(),'comparison':'P1 LTCG versus native MD5 after legacy object exclusion','note':'Historical version labels are harness aliases'})
    for script,extra in (('P12HistoricalBaseline.py',['--root',out/'extract','--report',reg/'historical.json','--provenance',reg/'provenance.json']),('P12HistoricalRepair.py',['--root',out/'repair','--report',reg/'repair.json'])):
        subprocess.run([sys.executable,str(ROOT/'tests'/script),*map(str,common+extra)],cwd=ROOT,check=True)
    full.historical(reg,prior/'regression',{k:{'sha256':sha(e.read_bytes())} for k,e in exes.items()},'CD')
    assert gate(verdict)==source
    # Retain the full assembled evidence even if any final assertion fails.
    result['status']='REVIEW_FINAL'
    save(out/'product-qualification.json',result)
    result['status']='PASS_LTCG_TRIAL'
    try:
        verify_result(result,old,arch,out,expected)
    except Exception:
        result['status']='FAIL_FINAL'
        result['verification_error']=__import__('traceback').format_exc()
        save(out/'product-qualification.json',result)
        raise
    save(out/'product-qualification.json',result)
    print('P2.2d DB001 native '+json.dumps({'arch':arch,'size':result['size'],'size_pass':result['size_pass'],'audit':result['audit']}),flush=True)
def timing_admission(path,arch):
    v=pgo.load(path)
    assert v['status']=='PASS_EXPERIMENT' and v['decision']=='RETAIN_OR_REVIEW' and not v['errors']
    assert v['qualified_run']==49463845928 and v['reference_run']==RUN
    assert [v[k] for k in ('batch_invocations','signature_invocations','mixed_invocations','gui_invocations')]==[4248,1352,864,1440]
    a=v['architectures'][arch]
    assert a['gate_count']==15 and a['size_pass'] and not a['eligible'] and not a['benefit_batch']
    assert a['speed_pass']==(arch=='x64')
    assert v['architectures']['ARM64']['signature']['single']['status']=='REVIEW_CONTROL_BIAS'
    return {'run':TIMING_RUN,'report':pgo.fileinfo(path),'size':a['size'],'speed_pass':a['speed_pass'],'eligible':a['eligible']}
PREVIOUS_RUN=49519598829
PREVIOUS_COMMIT='0854a7ddb2d4842f70f02f6124fed1f315c8b57c'
PREVIOUS={
 'x64':{'product':{'bytes':4594176,'sha256':'fb075ed71abb6228f6a475b5c25c9aaf13f4985adcd8dddabec0a0398c06902a'},'harness':{'bytes':4767232,'sha256':'b5ffb2dace5d02495b21633f1cc5ececd28c6d7d01c484a300f0bf0f3b9dd8d0'}},
 'ARM64':{'product':{'bytes':5408256,'sha256':'afaecf9bf48ede6419aa5281bfe290b3b1e635bf07702a627f04145f9b2555a3'},'harness':{'bytes':5557248,'sha256':'1bf317a031851e197698654bf60b0024fa4684d69144de9e4625779deb676071'}}}
def project_oracle():
    assert set(git('diff','--name-only',PREVIOUS_COMMIT,'HEAD','--',*PRODUCTION_PATHS).decode().splitlines())==PROJECTS
    previous={}
    for p in sorted(PROJECTS):
        raw=git('show',PREVIOUS_COMMIT+':'+p)
        if p.endswith('.filters'):
            remove=b'    <ClCompile Include="source\\Md5.cpp">\r\n      <Filter>Source Files</Filter>\r\n    </ClCompile>\r\n'
            old=b'<ClInclude Include="source\\Md5.h">'
            new=b'<ClInclude Include="source\\NativeMd5.h">'
        else:
            remove=b'    <ClCompile Include="source\\Md5.cpp" />\r\n'
            old=b'<ClInclude Include="source\\Md5.h" />'
            new=b'<ClInclude Include="source\\NativeMd5.h" />'
        assert raw.count(remove)==raw.count(old)==1
        expected=raw.replace(remove,b'').replace(old,new)
        assert git('show','HEAD:'+p)==expected
        assert (ROOT/p).read_bytes().replace(b'\r\n',b'\n')==expected.replace(b'\r\n',b'\n')
        previous[p]=sha(raw)
    return previous
def md5_audit():
    pattern=re.compile(r'\b(?:MD5_CTX|MD5Init|MD5Update|MD5Final|MD5_Transform)\b|#\s*include\s*["<](?:[^">]*[\\/])?Md5\.h[">]',re.I)
    hits={}
    for p in sorted((ROOT/'source').rglob('*')):
        if p.suffix.lower() not in ('.h','.hpp','.cpp','.c','.inl') or p.name.lower() in ('md5.h','md5.cpp'):continue
        lines=[{'line':i,'text':l.strip()} for i,l in enumerate(p.read_text(encoding='utf-8-sig',errors='replace').splitlines(),1) if pattern.search(l)]
        if lines:hits[p.relative_to(ROOT).as_posix()]=lines
    assert not hits,hits
    legacy={p:sha(git('show','HEAD:'+p)) for p in ('source/Md5.cpp','source/Md5.h')}
    assert legacy=={p:sha(git('show',PREVIOUS_COMMIT+':'+p)) for p in legacy}
    return {'legacy_blobs':legacy,'other_source_references':hits,'method':'lexical census; historical legacy oracle retained'}
def admit_previous(root):
    q=pgo.load(root/'_db-fixed/comparison.json')
    assert q['status']=='PASS_LTCG_TRIAL' and q['decision']=='DB001_FIXED_LTCG_PASS' and not q['errors']
    assert q['reference_run']==RUN and q['fresh_native_architectures']==['x64']
    assert q['retained_ARM64_run']==49516750845 and q['retained_ARM64_artifact']==16867885519
    assert q['previous_retry_run']==49518415404 and q['previous_retry_artifact']==16869015272
    assert q['source']['projects']==project_oracle()
    assert set(q['architectures'])==set(NAMES)
    for arch,row in q['architectures'].items():
        assert row['size_pass'] and row['db001_status']=='PASS' and row['legacy_obj_absent']
        assert all(row[k]==v for k,v in PREVIOUS[arch].items())
        assert row['md5_log']==md5.LOG and row['md5_cases']==366
        assert row['historical']==7 and row['repair']==33 and row['ycc']==48 and row['signature_variants']==compact.cache.QUERY_COUNT
        d=row['db_persistence']
        assert d['status']=='PASS' and d['expected_user_count']==1 and d['input_db_bytes']==252 and d['input_db_sha256']==RECORD and d['final_db_sha256']==RECORD
    return q
def cross(root,out):
    source=gate(root/'settings')
    previous=admit_previous(root)
    _,expected=db_truth(root)
    rows={}
    for arch in NAMES:
        f=root/arch;prior=root/('p1-'+arch);old,ref=reference(prior,arch)
        q=pgo.load(f/'product-qualification.json')
        assert q['source']==source and q['prior_timing']==timing_admission(root/'_timing'/'comparison.json',arch)
        check_registry(f/'registry-checks',root,arch)
        check_core(f/'md5-check',root,arch)
        verify_result(q,old,arch,f,expected)
        full.historical(f/'regression',prior/'regression',
            {'C':{'sha256':REF[arch]['harness']},'D':q['builds']['harness']['file']},'CD')
        assert q['db']['candidate']['restart']['immediate-add']==previous['architectures'][arch]['db_persistence']
        rows[arch]={'size':q['size'],'size_pass':q['size_pass'],'historical':7,'repair':33,'ycc':48,'signature_variants':compact.cache.QUERY_COUNT,
            'product':q['builds']['product']['file'],'harness':q['builds']['harness']['file'],'audit':q['audit'],'md5_audit':q['md5_audit'],
            'legacy_obj_absent':True,'legacy_md5_obj_absent':True,'md5_log':md5.LOG,'md5_cases':366,
            'db001_status':q['db']['db001_status'],'db_persistence':q['db']['candidate']['restart']['immediate-add'],
            'previous_ltcg_bytes':PREVIOUS[arch]['product']['bytes'],'delta_vs_db001_ltcg':q['size']['candidate']-PREVIOUS[arch]['product']['bytes']}
    result={'status':'PASS_LTCG_TRIAL','decision':'MD5_EXCLUSION_PGO_TRIAL_REQUIRED' if all(v['size_pass'] for v in rows.values()) else 'SIZE_REVIEW','source':source,'reference_run':RUN,'architectures':rows,'errors':[],'previous_run':PREVIOUS_RUN,'fresh_native_architectures':list(NAMES)}
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('P2.2e MD5 exclusion cross '+json.dumps(result),flush=True)

from xml.sax.saxutils import escape
import P21NativeRegistry as service
SERVICE_LOG={'bytes':31428,'sha256':'4dd164b59ed2a357032f67e403b91c30e7fdeec0956b558af50609032bf8cb6f'}
def service_test(out,prior,arch):
    out.mkdir(parents=True)
    assert pgo.fileinfo(prior/'registry.log')==SERVICE_LOG
    fixture=(prior/'fixture.txt').read_text(encoding='ascii')
    assert service.verify_log((prior/'registry.log').read_text(encoding='ascii'),fixture)
    (out/'fixture.txt').write_text(fixture,encoding='ascii',newline='\n')
    source=out/'NativeRegistryTest.cpp'
    old_source=(ROOT/'tests/P21NativeRegistryTest.cpp').read_text(encoding='utf-8-sig')
    assert old_source.count('#include "P21NativeRegistry.h"')==1
    # Preserve historical source and stdout; construct exact malformed values in the generated test only.
    include='#include <sddl.h>'
    assert old_source.count(include)==1
    old_source=old_source.replace(include,include+'\n#include <winternl.h>')
    original=r'''    for(auto b:{std::vector<BYTE>{},std::vector<BYTE>{65},std::vector<BYTE>{65,0},std::vector<BYTE>{65,0,0,0,66,0,0,0}}){
        raw_write(root,p,REG_SZ,b);
        CHECK(reg::read_string(root,p,s)==ERROR_INVALID_DATA&&s==L"unchanged");
    }'''
    exact=r'''    // Test-only exact writer: bypass RegSetValueExW's optional SZ terminator
    // insertion. Verify actual stored bytes before judging read_string.
    auto split=p.find_last_of(L'\\');
    CHECK(split!=std::wstring::npos);
    reg::Key exact_key;
    CHECK(RegOpenKeyExW(root,p.substr(0,split).c_str(),0,KEY_SET_VALUE,exact_key.receive())==ERROR_SUCCESS);
    auto value_name=p.substr(split+1);
    UNICODE_STRING name{};
    name.Length=static_cast<USHORT>(value_name.size()*sizeof(wchar_t));
    name.MaximumLength=static_cast<USHORT>(name.Length+sizeof(wchar_t));
    name.Buffer=value_name.data();
    using SetExact=LONG (NTAPI*)(HANDLE,PUNICODE_STRING,ULONG,ULONG,PVOID,ULONG);
    const auto module=GetModuleHandleW(L"ntdll.dll");
    CHECK(module!=nullptr);
    const auto set_exact=reinterpret_cast<SetExact>(GetProcAddress(module,"NtSetValueKey"));
    CHECK(set_exact!=nullptr);
    for(auto b:{std::vector<BYTE>{},std::vector<BYTE>{65},std::vector<BYTE>{65,0},std::vector<BYTE>{65,0,0,0,66,0,0,0}}){
        BYTE empty=0;
        CHECK(set_exact(exact_key.get(),&name,0,REG_SZ,b.empty()?&empty:b.data(),static_cast<ULONG>(b.size()))==0);
        const auto stored=raw_read(root,p,REG_SZ);
        CHECK(stored==b);
        CHECK(reg::read_string(root,p,s)==ERROR_INVALID_DATA&&s==L"unchanged");
    }
    // Positive control: the exact normalized bytes seen in the failed run.
    raw_write(root,p,REG_SZ,{65,0,0,0});
    CHECK(raw_read(root,p,REG_SZ)==std::vector<BYTE>({65,0,0,0}));
    CHECK(reg::read_string(root,p,s)==ERROR_SUCCESS&&s==L"A");
    s=L"unchanged";'''
    assert old_source.count(original)==1
    old_source=old_source.replace(original,exact)
    source.write_text(old_source.replace('#include "P21NativeRegistry.h"','#include "'+(ROOT/'source/NativeRegistry.h').as_posix()+'"'),encoding='utf-8-sig')
    file=escape(str(source))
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
    info=service.verify_log((out/'registry.log').read_text(encoding='ascii'),fixture)
    assert pgo.fileinfo(out/'registry.log')==SERVICE_LOG and not run.stderr
    save(out/'proof.json',{'log':pgo.fileinfo(out/'registry.log'),'schema':info,'exe':pgo.fileinfo(exe),'imports':pgo.fileinfo(out/'imports.txt'),'exact_fixture_source':pgo.fileinfo(source)})

def integration_test(out,prior,arch):
    out.mkdir(parents=True)
    assert pgo.fileinfo(prior/'registry.log')==integration.NATIVE_LOG
    old=(prior/'registry.log').read_bytes().decode('ascii')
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
    info=integration.verify_log(log)
    assert pgo.fileinfo(out/'registry.log')==integration.NATIVE_LOG
    assert log==old
    assert not run.stderr
    save(out/'proof.json',{'log':pgo.fileinfo(out/'registry.log'),'schema':info,'exe':pgo.fileinfo(exe)})

def check_registry(folder,root,arch):
    for mode,expected in (('service',SERVICE_LOG),('integration',integration.NATIVE_LOG)):
        f=folder/mode
        assert pgo.fileinfo(f/'registry.log')==expected==pgo.load(f/'proof.json')['log']
        assert not (f/'stderr.log').read_bytes()
        oracle=root/('old-'+mode+'-'+arch)
        assert (f/'registry.log').read_bytes()==(oracle/'registry.log').read_bytes()
        if mode=='service':
            fixture=(oracle/'fixture.txt').read_text(encoding='ascii')
            assert pgo.load(f/'proof.json')['schema']==service.verify_log((f/'registry.log').read_text(encoding='ascii'),fixture)
            assert pgo.load(f/'proof.json')['imports']==pgo.fileinfo(f/'imports.txt')
            generated=f/'NativeRegistryTest.cpp'
            assert pgo.load(f/'proof.json')['exact_fixture_source']==pgo.fileinfo(generated)
            code=generated.read_text(encoding='utf-8-sig')
            assert all(x in code for x in ('NtSetValueKey','CHECK(stored==b)','CHECK(reg::read_string(root,p,s)==ERROR_INVALID_DATA&&s==L"unchanged")','CHECK(reg::read_string(root,p,s)==ERROR_SUCCESS&&s==L"A")'))
            assert not any(x in (f/'imports.txt').read_text().lower() for x in ('mfc','atl','vcruntime','msvcp','pgort'))
        else:
            assert pgo.load(f/'proof.json')['schema']==integration.verify_log((f/'registry.log').read_text(encoding='ascii'))
def registry_checks(folder,root,arch):
    service_test(folder/'service',root/('old-service-'+arch),arch)
    integration_test(folder/'integration',root/('old-integration-'+arch),arch)
    check_registry(folder,root,arch)
    print('Compact Registry exact service and settings logs PASS '+arch,flush=True)


def core_test(out,root,arch):
    old=root/('md5-'+arch)
    v=pgo.load(root/'_md5/comparison.json')
    assert pgo.load(old/'native.json')==v['architectures'][arch]
    assert pgo.fileinfo(old/'md5.log')==md5.LOG
    # Rebuild the original oracle against the exact production header.
    source=out.parent/'Md5ProductionOracle.cpp'
    text=(ROOT/'tests/P22NativeMd5.cpp').read_text(encoding='utf-8-sig')
    assert text.count('#include "P22NativeMd5.h"')==1
    source.write_text(text.replace('#include "P22NativeMd5.h"','#include "'+(ROOT/'source/NativeMd5.h').as_posix()+'"'),encoding='utf-8')
    original=md5.SOURCES
    try:
        md5.SOURCES=(original[0],str(source))
        exe=md5.build(out,arch)
    finally:md5.SOURCES=original
    schema=md5.execute(exe,out,old,arch)
    save(out/'proof.json',{'log':pgo.fileinfo(out/'md5.log'),'schema':schema,'exe':pgo.fileinfo(exe),'imports':pgo.fileinfo(out/'imports.txt')})
    check_core(out,root,arch)
def check_core(out,root,arch):
    old=root/('md5-'+arch)
    v=pgo.load(root/'_md5/comparison.json')
    assert pgo.load(old/'native.json')==v['architectures'][arch]
    p=pgo.load(out/'proof.json')
    assert p['log']==pgo.fileinfo(out/'md5.log')==pgo.fileinfo(old/'md5.log')==md5.LOG
    assert (out/'md5.log').read_bytes()==(old/'md5.log').read_bytes()
    assert p['schema']==md5.legacy.verify((out/'md5.log').read_text(encoding='ascii'))==v['architectures'][arch]['schema']
    assert pgo.fileinfo(out/'fixture.txt')==md5.FIXTURE and not (out/'stderr.log').read_bytes()
    exe=out/'Md5Native.exe';assert p['exe']==pgo.fileinfo(exe) and pgo.machine(exe)==pgo.MACHINE[arch]
    assert p['imports']==pgo.fileinfo(out/'imports.txt')
    assert not any(x in (out/'imports.txt').read_text(errors='replace').lower() for x in ('mfc','atl.dll','vcruntime','msvcp','pgort'))

if __name__=='__main__':
    if sys.argv[1:]==['--source-oracle']:
        source_oracle();project_oracle();md5_audit()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]).resolve(),Path(sys.argv[3]))
    else:
        a=argparse.ArgumentParser()
        for k in ('out','prior','settings'):a.add_argument('--'+k,type=Path,required=True)
        a.add_argument('--arch',choices=tuple(NAMES),required=True)
        v=a.parse_args();native(v.out,v.arch,v.prior,v.settings)
