"""P2.2f1: native MD5 fresh product and Batch PGO, with independent evidence replay.
Historical P1 source gates and reports are unchanged. This gate admits only
the exact functionally qualified native MD5 source and LTCG trial.
"""
import re
from P14PgoPipeline import *
import P22Md5Exclusion as product
ROOT=Path(__file__).resolve().parents[1]
LTCG_RUN=49521366573
LTCG_COMMIT='3e44bcd8e5a9c22cc2a4154adc8e27af2c538c7a'
REGISTRY_PGO={'x64':4529664,'ARM64':5160960}
LTCG={
 'x64':{'product':{'bytes':4594176,'sha256':'86ee0a0a714c98807ccd5fecf772a69ae1a32d0ef9432eb2e7c9a6410b0bfa21'},
        'harness':{'bytes':4767232,'sha256':'8ce13584e56f6f2a708c1aa2937bf95326e21293d08e03060b1c74b34587f3f9'}},
 'ARM64':{'product':{'bytes':5408256,'sha256':'7bc9dbd1106ec83e1ddb1eaf0871117c429019265cb4171f192bf0f0e3bceb65'},
          'harness':{'bytes':5557248,'sha256':'74d9be441fe2488bf839a865ce4ad5962b6750441a7c29493116ce2c6bd805a2'}}
}
def gate(settings,verdict):
    source=product.gate(settings)
    assert not product.git('diff','--name-only',LTCG_COMMIT,'HEAD','--',*product.PRODUCTION_PATHS)
    v=load(verdict/'comparison.json')
    assert v['status']=='PASS_LTCG_TRIAL' and v['decision']=='MD5_EXCLUSION_PGO_TRIAL_REQUIRED' and not v['errors']
    assert v['source']==source and v['reference_run']==product.RUN
    assert v['previous_run']==product.PREVIOUS_RUN and v['fresh_native_architectures']==list(product.NAMES)
    assert set(v['architectures'])==set(LTCG)
    _,expected=product.db_truth(settings.parent)
    for arch,row in v['architectures'].items():
        assert row['size_pass'] and row['product']==LTCG[arch]['product'] and row['harness']==LTCG[arch]['harness']
        assert row['historical']==7 and row['repair']==33 and row['ycc']==48 and row['signature_variants']==33470
        assert row['audit']==product.audit() and row['md5_audit']==product.md5_audit()
        assert row['legacy_obj_absent'] and row['legacy_md5_obj_absent'] and row['delta_vs_db001_ltcg']==0
        assert row['md5_cases']==366 and row['md5_log']==product.md5.LOG and row['db001_status']=='PASS'
        assert row['db_persistence']==expected['restart']['immediate-add']
    return {**source,'new_project':source['project'],'ltcg_run':LTCG_RUN,
            'ltcg_commit':LTCG_COMMIT,'ltcg_verdict':fileinfo(verdict/'comparison.json')}
def size_gate(n,arch,reference):
    return product.size_gate(n,arch) and 10*n<=11*reference and 10*n<=11*REGISTRY_PGO[arch]
def verify_db(q,ltcg,folder):
    expected=ltcg['db']['candidate']
    assert q['db']['status']=='PASS_PARITY_ONLY' and q['db']['db001_status']=='PASS'
    for phase in ('reference','candidate'):
        d=q['db'][phase]
        product.strict_db(d)
        assert d==expected
        for name,key in (('local-db-search-added-analysis.txt','search-added'),('local-db-search-restored-analysis.txt','search-restored')):
            f=folder/('db-'+phase)/name
            assert {'sha256':sha(f.read_bytes()),'length':f.stat().st_size}==d['local']['observations'][key]
def admission(prior,ltcg,arch,settings,verdict):
    source=gate(settings,verdict)
    old,_=product.reference(prior,arch)
    q=load(ltcg/'product-qualification.json')
    assert q['source']==product.gate(settings)
    _,expected=product.db_truth(settings.parent)
    product.verify_result(q,old,arch,ltcg,expected)
    product.check_core(ltcg/'md5-check',settings.parent,arch)
    assert q['prior_timing']==product.timing_admission(settings.parent/'_timing'/'comparison.json',arch)
    product.check_registry(ltcg/'registry-checks',settings.parent,arch)
    full.historical(ltcg/'regression',prior/'regression',
        {'C':{'sha256':product.REF[arch]['harness']},'D':q['builds']['harness']['file']},'CD')
    for kind in ('product','harness'):
        assert q['builds'][kind]['file']==LTCG[arch][kind]
    return source,q,old
def exclusion_proof(folder):
    objects=load(folder/'objects-before.json')
    assert objects==load(folder/'objects-after.json')
    assert any(Path(p).stem.casefold()=='snoopconfig' for p in objects)
    assert not any(Path(p).stem.casefold()in ('registry','md5') for p in objects)
    evidence={}
    for mode in ('reference','instrument','optimized'):
        f=folder/('link-'+mode+'.txt')
        assert not re.search(r'(?i)(?<![a-z0-9_])(?:Registry|Md5)\.obj(?![a-z0-9_])',f.read_text(encoding='utf-8'))
        evidence[mode]=fileinfo(f)
    return {'objects':len(objects),'legacy_registry_obj_absent':True,'legacy_md5_obj_absent':True,'links':evidence}
def check_parity(q,ltcg,old,arch):
    assert q['runtime']['C']==q['runtime']['D']==ltcg['runtime']['D']==old['runtime']['C']
    assert q['db']['reference']==q['db']['candidate']==ltcg['db']['candidate']
    assert ltcg['db']['reference']==old['db']['reference']
    product.strict_db(q['db']['candidate'])
    assert q['smoke']==ltcg['smoke']==old['smoke']
    assert q['product']['holdout']==ltcg['product_check']['D']==old['product']['holdout']
    assert q['product']['training']==old['product']['training']
    assert q['harness']['holdout']==ltcg['harness_check']['D']==old['harness']['holdout']
    assert q['harness']['training']==old['harness']['training']
    assert q['corpora']==old['corpora']
    for kind in ('product','harness'):
        p=q[kind]
        assert p['reference']['pe']['bytes']==LTCG[arch][kind]['bytes']
        for label in ('reference','optimized'):
            assert p[label]['pe']['resources']==ltcg['builds'][kind]['pe']['resources']
            assert p[label]['dlls']==ltcg['builds'][kind]['dlls']
    assert q['size']['reference']==LTCG[arch]['product']['bytes']
    n=q['size']['candidate']
    assert q['size_pass']==(size_gate(n,arch,q['size']['reference']))
def preflight(settings,verdict):
    root=Path(__file__).resolve().parents[1]
    source=gate(settings,verdict)
    raw=(root/trial.FILE).read_bytes()
    assert sha(raw)==source['new_project']
    ns={'m':'http://schemas.microsoft.com/developer/msbuild/2003'}
    with tempfile.TemporaryDirectory(prefix='pgo preflight ') as tmp:
        folder=Path(tmp);logs=folder/'obj';logs.mkdir();dest=folder/'reports';dest.mkdir()
        fresh=folder/'fresh-report'
        actual=init_report_dir(fresh)
        assert actual.is_dir() and fresh.is_dir() and actual.samefile(fresh),(str(actual),str(fresh))
        # The CI workflow creates this directory before starting native().
        existing=folder/'existing-report';existing.mkdir()
        log=existing/'preflight.log';log.write_bytes(b'preflight evidence')
        actual=init_report_dir(existing)
        assert actual.samefile(existing) and log.read_bytes()==b'preflight evidence',(str(actual),str(existing))
        # Equivalent paths need not have identical spelling (8.3 aliases, junctions).
        alias=existing/'..'/'existing-report'
        assert init_report_dir(alias).samefile(existing)
        stale=existing/'pgo.json';stale.write_bytes(b'{}')
        try:init_report_dir(existing)
        except AssertionError:pass
        else:raise AssertionError('Stale result accepted')
        assert stale.read_bytes()==b'{}'
        observer_preflight(folder/'observer-test')
        pgd=folder/'profile data.pgd'
        ref='^A.OBJ|B.RES\n/LTCG /OUT:product.exe A.OBJ\nB.RES\n'
        inst=ref.replace(' A.OBJ\n',' /GENPROFILE:EXACT,PGD="'+str(pgd)+'" A.OBJ\n')
        n,opt,rsp=relink_command(ref,inst)
        assert n==str(pgd) and opt==inst.replace('/GENPROFILE:EXACT,PGD=','/USEPROFILE:PGD=')
        assert rsp==opt.split('\n',1)[1] and 'B.RES\n' in rsp
        assert profile_usage('294 of 294 functions (100.0%) were optimized using profile data')=={'used':294,'total':294}
        for a,b in ((ref,inst.replace('/LTCG','/DEBUG /LTCG')),(ref,ref),(ref,inst.replace(' A.OBJ\n',' C.OBJ\n'))):
            try:relink_command(a,b)
            except AssertionError:pass
            else:raise AssertionError('Bad relink command accepted')
        for mode,flag in (('reference',''),('instrument','/GENPROFILE:EXACT,PGD="'+str(pgd)+'"'),('optimized','/USEPROFILE:PGD="'+str(pgd)+'"')):
            expected=raw if mode=='reference' else patch(raw,mode,pgd)
            xml=ET.fromstring(expected)
            groups=xml.findall('m:ItemDefinitionGroup',ns)
            modern=[g for g in groups if any(('Release|'+a+"'") in g.attrib.get('Condition','') for a in ('x64','ARM64'))]
            assert len(modern)==2
            for g in modern:
                assert g.findtext('m:ClCompile/m:WholeProgramOptimization',namespaces=ns)=='true'
                assert g.findtext('m:Link/m:LinkTimeCodeGeneration',namespaces=ns)=='UseLinkTimeCodeGeneration'
                opts=g.findtext('m:Link/m:AdditionalOptions',default='',namespaces=ns)
                assert opts==(flag+' %(AdditionalOptions)' if flag else '')
            for g in groups:
                if g not in modern:
                    assert not any('/GENPROFILE:' in (e.text or '') or '/USEPROFILE:' in (e.text or '') for e in g.iter())
            text='^OBJECT.OBJ\n/LTCG /OUT:product.exe '+flag+'\n'
            for encoding in ('utf-8','utf-8-sig','utf-16'):
                for newline in ('\n','\r\n'):
                    # Explicit bytes emulate both Windows and Linux on every host.
                    (logs/'link.command.1.tlog').write_bytes(text.replace('\n',newline).encode(encoding))
                    assert commands(logs,dest,mode)==text,(mode,encoding,repr(newline))
                    assert (dest/('link-'+mode+'.txt')).read_bytes()==text.encode('utf-8')
        for text,mode in (('/LTCG /USEPROFILE:PGD=a.pgd','instrument'),('/LTCG /GENPROFILE:EXACT','reference'),('/GENPROFILE:EXACT','instrument')):
            (logs/'link.command.1.tlog').write_text(text,encoding='utf-8')
            try:commands(logs,dest,mode)
            except AssertionError:pass
            else:raise AssertionError('wrong linker mode accepted')
    print('PGO preflight PASS: XML flags, 18 encoding/newline/mode combinations, three negative flag cases, report-directory identity checks, nonintrusive observer, frozen source',flush=True)
def native(out,arch,name,prior,ltcg,settings,verdict):
    root=ROOT;out=out.resolve();prior=prior.resolve();ltcg=ltcg.resolve();settings=settings.resolve();verdict=verdict.resolve()
    assert out==ROOT/'_pgo_report'
    assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    assert os.environ.get('RUNNER_ARCH','').upper()==arch.upper() and not os.environ.get('VCPROFILE_PATH')
    assert name==product.NAMES[arch]
    source,lq,old=admission(prior,ltcg,arch,settings,verdict)
    preflight(settings,verdict)
    out=init_report_dir(out)
    project=root/trial.FILE;raw=project.read_bytes()
    assert sha(raw)==source['new_project']
    product_dir=root/arch/'Release';product_exe=product_dir/(name+'.exe')
    result={'status':'RUNNING','source':source,'architecture':arch}
    save(out/'pgo.json',result)
    # GUI product profile: actual Batch supervisor, normal shutdown.
    a,b,q=pipeline(root,project,raw,product_exe,product_dir,out/'product',arch,
        lambda e,f:product_training(e,root,f),
        lambda e,f:product_check(e,root,f))
    result['product']=q
    profiles={k:trial.runtime(e,root,out/('runtime-'+k)) for k,e in (('C',a),('D',b))}
    assert profiles['C']==profiles['D'];result['runtime']=profiles
    result['db']=db_gate(a,b,root,out,arch)
    verify_db(result,lq,out)
    save(out/'pgo.json',result)
    work=out/'harness-work';hp=trial.generate(root,work,arch)
    hraw=hp.read_text(encoding='utf-8').replace(r'$(MSBuildProjectDirectory)\source',str(root/'source')).encode('utf-8')
    app=work/'NativeBatchApp.cpp';app.write_text(compact.cache.app_patch(app.read_text(encoding='utf-8-sig')),encoding='utf-8-sig')
    train=out/'train-input';train_manifest=expanded_fixture(train,TRAIN_SEED,6)
    hold=out/'holdout-input';hold_manifest=expanded_fixture(hold,HOLD_SEED,2)
    # Empty inputs intentionally have the same hash; all nonempty inputs differ.
    assert len(train_manifest)==36 and len(hold_manifest)==16
    assert not ({v['sha256'] for v in train_manifest.values() if v['bytes']} &
                {v['sha256'] for v in hold_manifest.values() if v['bytes']})
    result['corpora']={'train':train_manifest,'holdout':hold_manifest,'seeds':[TRAIN_SEED,HOLD_SEED]}
    save(out/'pgo.json',result)
    ha,hb,q=pipeline(root,hp,hraw,work/'out'/'NativeBatchHarness.exe',work/'obj',out/'harness',arch,
        lambda e,f:harness_work(e,train,f,True),lambda e,f:harness_work(e,hold,f))
    result['harness']=q
    for label,e in (('C',ha),('D',hb)):
        dest=out/(label+'-variants.bin')
        cp=subprocess.run([str(e),'--signature-variants',str(dest)],capture_output=True,timeout=300)
        assert cp.returncode==0 and sha(dest.read_bytes())==compact.VARIANTS and dest.stat().st_size==compact.cache.QUERY_COUNT
    result['smoke']=smoke({'reference':ha,'candidate':hb},out/'smoke')
    reg=out/'regression';reg.mkdir()
    common=['--reference-exe',ha,'--candidate-exe',hb,'--arch',arch]
    save(reg/'provenance.json',{'reference_commit':LTCG_COMMIT,'candidate_commit':LTCG_COMMIT,'comparison':'Native MD5 LTCG vs fresh native MD5 PGO','note':'Historical version labels are harness aliases'})
    for script,extra in (('P12HistoricalBaseline.py',['--root',out/'extract','--report',reg/'historical.json','--provenance',reg/'provenance.json']),('P12HistoricalRepair.py',['--root',out/'repair','--report',reg/'repair.json'])):
        assert subprocess.run([sys.executable,str(root/'tests'/script),*map(str,common+extra)],cwd=root).returncode==0
    builds={'C':{'sha256':sha(ha.read_bytes())},'D':{'sha256':sha(hb.read_bytes())}}
    full.historical(reg,prior/'regression',builds,'CD')
    size={'reference':result['product']['reference']['pe']['bytes'],'candidate':result['product']['optimized']['pe']['bytes']}
    assert size['reference']==LTCG[arch]['product']['bytes']
    result['size']=size;result['size_pass']=size_gate(size['candidate'],arch,size['reference'])
    result['ltcg_report']=fileinfo(ltcg/'product-qualification.json')
    result['legacy_exclusion']={k:exclusion_proof(out/k) for k in ('product','harness')}
    result['registry_logs']={k:fileinfo(ltcg/'registry-checks'/k/'registry.log') for k in ('service','integration')}
    result['delta_vs_p1_pgo']=size['candidate']-product.PGO[arch]
    result['delta_vs_registry_pgo']=size['candidate']-REGISTRY_PGO[arch]
    result['md5_log']=fileinfo(ltcg/'md5-check/md5.log')
    assert result['md5_log']==product.md5.LOG
    save(out/'pgo.json',result)
    check_parity(result,lq,old,arch)
    assert project.read_bytes()==raw and gate(settings,verdict)==source
    result['status']='PASS_EXPERIMENT'
    save(out/'pgo.json',result)
    print('PGO pipeline native '+json.dumps({'arch':arch,'size':size,'size_pass':result['size_pass'],'product_pgc':len(result['product']['pgc']),'harness_pgc':len(result['harness']['pgc'])}),flush=True)
def cross(root,out):
    source=gate(root/'settings',root/'verdict')
    result={'status':'REVIEW','source':source,'architectures':{},'errors':[],'fresh_both':True,'ltcg_run':LTCG_RUN}
    for arch in ('x64','ARM64'):
        try:
            f=root/arch;q=load(f/'pgo.json');assert q['status']=='PASS_EXPERIMENT' and q['source']==source and q['architecture']==arch
            prior=root/('p1-'+arch);ltcg=root/('ltcg-'+arch)
            s,lq,old=admission(prior,ltcg,arch,root/'settings',root/'verdict')
            assert s==source and q['ltcg_report']==fileinfo(ltcg/'product-qualification.json')
            check_parity(q,lq,old,arch)
            verify_db(q,lq,f)
            assert q['md5_log']==fileinfo(ltcg/'md5-check/md5.log')==product.md5.LOG
            assert q['delta_vs_registry_pgo']==q['size']['candidate']-REGISTRY_PGO[arch]
            assert q['legacy_exclusion']=={k:exclusion_proof(f/k) for k in ('product','harness')}
            assert q['registry_logs']=={k:fileinfo(ltcg/'registry-checks'/k/'registry.log') for k in ('service','integration')}
            assert q['delta_vs_p1_pgo']==q['size']['candidate']-product.PGO[arch]
            for kind in ('product','harness'):
                z=q[kind];assert z==load(f/kind/'pipeline.json')
                assert z['initial_pgd']!=z['merged_pgd'] and z['pgc'] and z['objects']>0 and z['objects_unchanged'] and z['compiler_unchanged']
                assert z['stage']=='PASS' and fileinfo(f/kind/'merged.pgd.evidence')==z['merged_pgd']
                assert fileinfo(f/kind/'profile-detail.log')==z['summary'] and z['summary']['bytes']>0
                assert z['summary_pgd_before']==z['link_pgd_before']==z['merged_pgd']
                assert fileinfo(f/kind/'summary-copy'/z['profile_name'])==z['summary_pgd_after']
                assert z['summary_pgd_after']['bytes']>0
                assert z['summary_modified_copy']==(z['summary_pgd_after']!=z['merged_pgd'])
                k=f/kind
                n,opt,rsp=relink_command((k/'link-reference.txt').read_text(encoding='utf-8'),(k/'link-instrument.txt').read_text(encoding='utf-8'))
                assert (k/'link-optimized.txt').read_text(encoding='utf-8')==opt
                assert (k/'optimized.rsp').read_bytes().decode('utf-16')==rsp
                inv=load(k/'relink-invocation.json')
                assert inv['response']==fileinfo(k/'optimized.rsp') and inv['profile']==z['merged_pgd']
                assert load(k/'objects-before.json')==load(k/'objects-after.json') and len(load(k/'objects-before.json'))==z['objects']
                assert z['profile_usage']==profile_usage((k/'optimized-link.log').read_text(encoding='utf-8',errors='replace'))
                compact.same(load(k/'instrument-compiler'/'commands.json'),load(k/'optimized-compiler'/'commands.json'),'Release')
                retained=sorted((f/kind/'merged-pgc').glob('*.pgc.evidence'))
                assert len(retained)==len(z['pgc'])
                assert sorted((fileinfo(p)['sha256'],fileinfo(p)['bytes']) for p in retained)==sorted((v['sha256'],v['bytes']) for v in z['pgc'].values())
                a,b=z['reference'],z['optimized']
                assert a['pe']['machine']==b['pe']['machine']==MACHINE[arch]
                assert a['pe']['resources']==b['pe']['resources'] and len(a['pe']['resources'])==129
                assert a['dlls']==b['dlls'] and not any('pgort' in n.lower() for n in b['dlls'])
                assert z['holdout'] and z['training']
            assert q['product']['profile_name']!=q['harness']['profile_name']
            p=q['product'];h=q['harness']
            assert set(p['training'])=={'w1-n8','w4-n8','w128-n128'} and len(p['pgc'])==3
            for name,workers,count in (('w1-n8',1,8),('w4-n8',4,8),('w128-n128',128,128)):
                z=p['training'][name]
                assert z['status']=='PASS' and z['inputs']==z['inputs_after'] and len(z['inputs'])==count+1 and len(z['exports'])==2*count
                assert z['worker_line']==f'Batch workers: requested {workers}, started {workers}, input files {count}'
            if arch in ('x64','ARM64'):
                assert p['holdout']['w1-n8']==p['training']['w1-n8']
                for path,expect in (('reference-check/w1-n2',4),('reference-check/w1-n8',16),
                                    ('training/w1-n8',16),('training/w4-n8',16),('training/w128-n128',256),
                                    ('optimized-check/w1-n2',4),('optimized-check/w1-n8',16)):
                    obs=load(f/'product'/path/'batch-observation.json')
                    assert obs['status']=='PASS' and obs['diagnostic_limit_seconds']==600
                    assert obs['sampling']=='directory-names-only' and obs['samples']
                    assert obs['samples'][-1]['process_exit'] is None and obs['final_process_exit']==0
                    assert len(obs['final_exports'])==expect and len(obs['final_reports'])==expect//2
                    phase,name=path.split('/')
                    target=p['training'][name] if phase=='training' else p['holdout'][name]
                    assert obs['final_exports']==target['exports']
                    assert set(obs['samples'][-1]['exports'])==set(obs['final_exports'])
                    assert not obs['samples'][-1]['temporary_exports'] and not obs['samples'][-1]['temporary_reports']
                    assert not obs['samples'][-1]['enumeration_errors']
            corp=q['corpora']
            assert corp['seeds']==[TRAIN_SEED,HOLD_SEED]
            assert corp['train']==input_manifest(f/'train-input') and len(corp['train'])==36
            assert corp['holdout']==input_manifest(f/'holdout-input') and len(corp['holdout'])==16
            assert not ({v['sha256'] for v in corp['train'].values() if v['bytes']} & {v['sha256'] for v in corp['holdout'].values() if v['bytes']})
            assert h['training']['inputs']==corp['train'] and h['holdout']['inputs']==corp['holdout']
            assert set(h['training']['outputs'])=={'0-1','0-4','0-16','1-4','1-16'} and len(h['pgc'])==7
            assert set(h['holdout']['outputs'])=={'0-1','0-4','1-4'} and not h['holdout']['signatures']
            assert h['training']['signatures']['--signature-db']['sha256']==compact.SIG
            assert h['training']['signatures']['--signature-variants']['sha256']==compact.VARIANTS
            for kind in ('product','harness'):
                for label in ('reference','optimized'):
                    z=q[kind][label]
                    files=list((f/kind/label).glob('*.exe'))
                    assert len(files)==1 and fileinfo(files[0])=={'sha256':z['sha256'],'bytes':z['pe']['bytes']}
                    assert machine(files[0])==MACHINE[arch]
            assert q['runtime']['C']==q['runtime']['D'] and q['db']['status']=='PASS_PARITY_ONLY'
            assert q['smoke']['signature_sha256']==compact.SIG and q['smoke']['ycc_cases']==48
            for label in 'CD':assert sha((f/(label+'-variants.bin')).read_bytes())==compact.VARIANTS
            h=q['harness'];builds={'C':{'sha256':h['reference']['sha256']},'D':{'sha256':h['optimized']['sha256']}}
            full.historical(f/'regression',prior/'regression',builds,'CD')
            size=q['size'];assert size=={'reference':q['product']['reference']['pe']['bytes'],'candidate':q['product']['optimized']['pe']['bytes']}
            assert size['reference']==LTCG[arch]['product']['bytes']
            assert q['size_pass']==(size_gate(size['candidate'],arch,size['reference']))
            result['architectures'][arch]={'size':size,'size_pass':q['size_pass'],'product_pgc':len(q['product']['pgc']),'harness_pgc':len(q['harness']['pgc']),'gui_training_inputs':144,'gui_training_outputs':288,'harness_train_inputs':36,'harness_holdout_inputs':16,'historical':7,'repair':33,'profile_pipeline':'PASS','p1_pgo_size':product.PGO[arch],'delta_vs_p1_pgo':q['delta_vs_p1_pgo'],'legacy_obj_absent':True,'legacy_md5_obj_absent':True,'db001_status':q['db']['db001_status'],'db_persistence':q['db']['candidate']['restart']['immediate-add'],'md5_log':q['md5_log'],'md5_cases':366,'registry_pgo_size':REGISTRY_PGO[arch],'delta_vs_registry_pgo':q['delta_vs_registry_pgo'],'registry_logs':q['registry_logs'],'images':{k:{m:{'bytes':q[k][m]['pe']['bytes'],'sha256':q[k][m]['sha256']} for m in ('reference','optimized')} for k in ('product','harness')},'profile_usage':{k:q[k]['profile_usage'] for k in ('product','harness')}}
        except Exception:result['errors'].append(arch+' '+traceback.format_exc())
    result['status']='PASS_EXPERIMENT' if not result['errors'] else 'REVIEW'
    result['decision']='TIMING_TRIAL_ELIGIBLE' if result['status']=='PASS_EXPERIMENT' and all(v['size_pass'] for v in result['architectures'].values()) else 'RETAIN_OR_REVIEW'
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('P2.2f1 native MD5 PGO cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS_EXPERIMENT'

if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]).resolve(),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser()
        for k in ('out','prior','ltcg','settings','verdict'):p.add_argument('--'+k,type=Path,required=True)
        p.add_argument('--arch',choices=tuple(product.NAMES),required=True)
        a=p.parse_args();native(a.out,a.arch,product.NAMES[a.arch],a.prior,a.ltcg,a.settings,a.verdict)
