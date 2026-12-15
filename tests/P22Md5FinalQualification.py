"""P2.2g: adopt only the exact measured native MD5 PGO images.
Fresh native functional replay; independent full timing replay. No product rebuild.
"""
import argparse,json,os,re,shutil,subprocess,sys
from pathlib import Path
import P22Md5FilterControl as control
import P22Md5Performance as timing
import P22Md5Exclusion as product
import P14PgoPipeline as pgo
from P13NetworkPEDiagnosis import save,sha
from P12HistoricalBaseline import input_manifest
ROOT=product.ROOT
PIN='1eea0a10c959c227777e22c14fb25247b8cd2fb1'
ADOPTION_RUN=49545622657
PGO_RUN=49523442812
ADOPTION=json.loads(r'''{"status":"PASS_EXPERIMENT","source":{"db001_qualification_run":49519598829,"db001_qualification_report":{"bytes":6628,"sha256":"d6d120cddfeb1df6d89fa6797d4e9c88c0f329502e8cc4628200f570988db00d"},"previous_projects":{"JPEGsnoop.vcxproj":"b1b7e72e1eb24cdf3148b843a465b67b76087459c6a353b1b49406a27cac8356","JPEGsnoop.vcxproj.filters":"e05e416eae1a6e99b64975b1dbf21a3d3efed74fd917969060e12cb38f127e04"},"pin":"556baa738072c28355d307e0f315f4d6168a67d9","baseline":"d6e3dca75ba847cddd4dc404a3ebddb8e32a0022","blobs":{"source/NativeRegistry.h":"aacbebefb932aad38142f9b900eefc12d7305b8b4ccf45419082675bd2808456","source/SnoopConfig.cpp":"dd2140cd6208f5890e48f18c20b93c1c4deb17e040b5adff53d8d908ef56b56a","source/JfifDecode.cpp":"ad5e37396ab694b704578c9b44cf428e77c6662c8dd11dd3e10823226157b534","source/NativeMd5.h":"dc5f8dd030130a69da54179fc9287f7957b521053c21daae1fd72016e0b9e50f","source/DbSigs.cpp":"937c5bf689eb0676f81cba5279ff9f18b7be0189ea97dfac3ba2d402a81eb9b4"},"project":"2d3925a49d44dc14c760d7de0df9028cd6d85b2c93b72b9e4863ee42eb335410","settings_run":49460163165,"settings_verdict":{"bytes":4211,"sha256":"d5d6a70cd7e40f32b069320a1a281125248a010d5f0381a6956c5cafbf1f062a"},"projects":{"JPEGsnoop.vcxproj":"2d3925a49d44dc14c760d7de0df9028cd6d85b2c93b72b9e4863ee42eb335410","JPEGsnoop.vcxproj.filters":"57315988f3296b520212416655431ef67a1051c15c1624f1a4462501aa9f4eed"},"exclusion_run":49479455812,"exclusion_verdict":{"bytes":3108,"sha256":"5452352fb27cdd5709129c2569ed5e8bac3ade3d62dc0fae15616105178122e7"},"md5_run":49510227866,"md5_verdict":{"bytes":3591,"sha256":"ff2bd39b942f93c1414c851b5e68c65da6118f5d346c43da1489c1d264a2b585"},"db_fix_run":49514467402,"db_fix_verdict":{"bytes":3962,"sha256":"aed1ca3be352c992d2db915b4906dd8faae626a485805137694c4d178eb54fd4"},"new_project":"2d3925a49d44dc14c760d7de0df9028cd6d85b2c93b72b9e4863ee42eb335410","ltcg_run":49521366573,"ltcg_commit":"3e44bcd8e5a9c22cc2a4154adc8e27af2c538c7a","ltcg_verdict":{"bytes":6981,"sha256":"ffbf1e553dad79cefff94aabfe54818245c2a88d3a1f2cbd13e05212556249c4"},"md5_pgo_run":49523442812,"md5_pgo_verdict":{"bytes":7961,"sha256":"d498460c17d3762dad770c092de0d268ca9ea547a84b9399073d7400f698bf09"},"registry_adoption_run":49506640079,"registry_adoption_verdict":{"bytes":15545,"sha256":"b981015a92b1b601d232a328923b95f171a8b0fc54b43837336e362c06e51382"}},"qualified_run":49523442812,"native_runs":{"x64":49523442812,"ARM64":49523442812},"reference_run":49506640079,"reference_native_runs":{"x64":49486143881,"ARM64":49482378211},"retained_run":49526779903,"retained_invocations":7904,"new_invocations":576,"retained_verdict":{"bytes":15843,"sha256":"e1ad35cb409c53c5902e97a336f4b51d8ac5e158ce030f46b073a47d0be2bce1"},"architectures":{"x64":{"size":{"reference":4529664,"candidate":4528640},"size_pass":true,"batch":{"repair0-w1-24-input":{"status":"PASS","candidate_over_reference":1.0122417300242146,"median_block_ratio":1.017466993156054,"same_binary_median_spread":{"1.8.6.6":1.0157837704239836,"1.8.6.8":1.0056899582938645}},"repair0-w1-96-input":{"status":"PASS","candidate_over_reference":1.0205898240738498,"median_block_ratio":1.0190554856793728,"same_binary_median_spread":{"1.8.6.6":1.0075562187864473,"1.8.6.8":1.0023107188300724}},"repair0-w4-24-input":{"status":"PASS","candidate_over_reference":1.0016492591466546,"median_block_ratio":1.0082143519351752,"same_binary_median_spread":{"1.8.6.6":1.0115420811054354,"1.8.6.8":1.012990553439571}},"repair0-w4-96-input":{"status":"PASS","candidate_over_reference":1.0076295140393405,"median_block_ratio":1.0074865583966235,"same_binary_median_spread":{"1.8.6.6":1.0080359274478896,"1.8.6.8":1.0078472422483626}},"repair0-w16-24-input":{"status":"PASS","candidate_over_reference":1.0048602553199337,"median_block_ratio":1.0057915296843167,"same_binary_median_spread":{"1.8.6.6":1.0066994238134983,"1.8.6.8":1.007885990266414}},"repair0-w16-96-input":{"status":"PASS","candidate_over_reference":1.0072820943711247,"median_block_ratio":1.0057002308279528,"same_binary_median_spread":{"1.8.6.6":1.0115713564493536,"1.8.6.8":1.0079255368071003}},"repair1-w4-24-input":{"status":"PASS","candidate_over_reference":1.010872655710428,"median_block_ratio":1.0017299824234023,"same_binary_median_spread":{"1.8.6.6":1.017654185641553,"1.8.6.8":1.0170774744885953}},"repair1-w4-96-input":{"status":"PASS","candidate_over_reference":1.0056484856176282,"median_block_ratio":1.0069728084346614,"same_binary_median_spread":{"1.8.6.6":1.0106939395266217,"1.8.6.8":1.0079049382769631}}},"signature":{"single":{"status":"PASS","candidate_over_reference":0.9997698767323109,"median_block_ratio":0.9993039024985789,"same_binary_median_spread":{"1.8.6.6":1.0140376387107763,"1.8.6.8":1.0081288307971794},"invocations":132},"grouped":{"status":"PASS","candidate_over_reference":1.0116543696123799,"median_block_ratio":1.0072239724318477,"same_binary_median_spread":{"1.8.6.6":1.02847579629305,"1.8.6.8":1.0319207738385416},"invocations":544}},"mixed":{"0-1":{"status":"PASS","candidate_over_reference":1.0110980280585837,"median_block_ratio":1.0076888298296351,"same_binary_median_spread":{"1.8.6.6":1.0093661153947184,"1.8.6.8":1.008154592323133},"median_seconds":{"1.8.6.6":0.4827704500000891,"1.8.6.8":0.4881282500000452},"invocations":144},"0-4":{"status":"PASS","candidate_over_reference":0.9998875103114365,"median_block_ratio":1.0064890562621827,"same_binary_median_spread":{"1.8.6.6":1.0302272920695295,"1.8.6.8":1.0327310804913385},"median_seconds":{"1.8.6.6":0.3631444000002375,"1.8.6.8":0.3631035499997779},"invocations":144},"1-4":{"status":"PASS","candidate_over_reference":1.0138904731666367,"median_block_ratio":1.0180880673520187,"same_binary_median_spread":{"1.8.6.6":1.0198479867644943,"1.8.6.8":1.0473115452945287},"median_seconds":{"1.8.6.6":0.3971318999997493,"1.8.6.8":0.40264825000031124},"invocations":144}},"gui":{"1":{"status":"PASS","candidate_over_reference":0.9970359668541974,"median_block_ratio":0.997534176441189,"same_binary_median_spread":{"1.8.6.6":1.008609364173556,"1.8.6.8":1.00844966857374},"median_seconds":{"1.8.6.6":4.0180050000000005,"1.8.6.8":4.0060955},"invocations":144},"128":{"status":"PASS","candidate_over_reference":0.9990508166307444,"median_block_ratio":1.0048400886357007,"same_binary_median_spread":{"1.8.6.6":1.0119235038410457,"1.8.6.8":1.0221498315891027},"median_seconds":{"1.8.6.6":2.852452,"1.8.6.8":2.8497445},"invocations":144}},"speed_pass":true,"benefit_batch":false,"eligible":true,"hashes":{"product":{"C":"ab1c1ab5e1210ada7b4a459fa258746a452b3b5f7d7554554b3bd982918d5806","D":"c42132faf4254a6677b0463b01514bc5d8268a05d6735ab44c0234502df80f25"},"harness":{"C":"e9ac1a6566d848649d7ac7cd77d6f2496a89bd1cf5011953f55119a2b2ff032d","D":"8ac0db552ec0dd71f57f694b39f6b4f0432b61a3011d72608f0341d0beb82785"}},"product_delta_bytes":-1024,"gate_count":15},"ARM64":{"size":{"reference":5160960,"candidate":5159424},"size_pass":true,"batch":{"repair0-w1-24-input":{"status":"PASS","candidate_over_reference":1.0185327854742774,"median_block_ratio":1.0096055046406547,"same_binary_median_spread":{"1.8.6.6":1.0187775308095386,"1.8.6.8":1.0048248653088283}},"repair0-w1-96-input":{"status":"PASS","candidate_over_reference":1.0044014519639501,"median_block_ratio":0.9974466259936068,"same_binary_median_spread":{"1.8.6.6":1.028702861144292,"1.8.6.8":1.024620753787713}},"repair0-w4-24-input":{"status":"PASS","candidate_over_reference":1.0045066387114758,"median_block_ratio":0.9985476006579981,"same_binary_median_spread":{"1.8.6.6":1.0183511879811151,"1.8.6.8":1.030287724238946}},"repair0-w4-96-input":{"status":"PASS","candidate_over_reference":1.0093309455860728,"median_block_ratio":1.016010195920388,"same_binary_median_spread":{"1.8.6.6":1.0105537043685964,"1.8.6.8":1.0119683757313145}},"repair0-w16-24-input":{"status":"PASS","candidate_over_reference":1.0083355442830044,"median_block_ratio":1.0086804182467544,"same_binary_median_spread":{"1.8.6.6":1.0075480262720586,"1.8.6.8":1.0197341899335666}},"repair0-w16-96-input":{"status":"PASS","candidate_over_reference":1.0042292347625847,"median_block_ratio":0.9972568503015657,"same_binary_median_spread":{"1.8.6.6":1.0249799862488334,"1.8.6.8":1.0151085785543565}},"repair1-w4-24-input":{"status":"PASS","candidate_over_reference":0.9972329795255883,"median_block_ratio":0.9975017992938868,"same_binary_median_spread":{"1.8.6.6":1.0069102258343225,"1.8.6.8":1.008586202323161}},"repair1-w4-96-input":{"status":"PASS","candidate_over_reference":0.9994921001745912,"median_block_ratio":0.9979350893646115,"same_binary_median_spread":{"1.8.6.6":1.0056189742361887,"1.8.6.8":1.007317374958025}}},"signature":{"single":{"status":"PASS","candidate_over_reference":1.003856452916259,"median_block_ratio":1.0061886439091383,"same_binary_median_spread":{"1.8.6.6":1.0191388576878202,"1.8.6.8":1.01288047809164},"invocations":132},"grouped":{"status":"PASS","candidate_over_reference":1.0048439278995316,"median_block_ratio":1.0030721988673563,"same_binary_median_spread":{"1.8.6.6":1.0107720969919318,"1.8.6.8":1.0095531104620652},"invocations":544}},"mixed":{"0-1":{"status":"PASS","candidate_over_reference":1.003440718748368,"median_block_ratio":1.000697435967717,"same_binary_median_spread":{"1.8.6.6":1.0078342488342504,"1.8.6.8":1.0098655760630217},"median_seconds":{"1.8.6.6":0.49633524999990186,"1.8.6.8":0.4980430000000524},"invocations":144},"0-4":{"status":"PASS","candidate_over_reference":1.0024978723701146,"median_block_ratio":1.0018548702727679,"same_binary_median_spread":{"1.8.6.6":1.028973697259341,"1.8.6.8":1.0252164674828674},"median_seconds":{"1.8.6.6":1.1857091000000537,"1.8.6.8":1.1886708499999372},"invocations":576},"1-4":{"status":"PASS","candidate_over_reference":1.0079946640845117,"median_block_ratio":1.0049872848803647,"same_binary_median_spread":{"1.8.6.6":1.0370916411875906,"1.8.6.8":1.037348124368008},"median_seconds":{"1.8.6.6":0.3528540999998313,"1.8.6.8":0.35567505000017263},"invocations":144}},"gui":{"1":{"status":"PASS","candidate_over_reference":0.9906395674803539,"median_block_ratio":0.9877387915447586,"same_binary_median_spread":{"1.8.6.6":1.0093209781074401,"1.8.6.8":1.012349823397931},"median_seconds":{"1.8.6.6":9.3166635,"1.8.6.8":9.2294555},"invocations":576},"128":{"status":"PASS","candidate_over_reference":0.992222157442647,"median_block_ratio":0.9929311627115385,"same_binary_median_spread":{"1.8.6.6":1.0302899342044787,"1.8.6.8":1.0081513360665157},"median_seconds":{"1.8.6.6":5.162807,"1.8.6.8":5.1226515},"invocations":576}},"speed_pass":true,"benefit_batch":false,"eligible":true,"hashes":{"product":{"C":"7869db9a0a89bbce2390b2e7a17e0dae226e0b394da2306b9e930b5c39169bd6","D":"ec338fe3eb4b6df133cb4fec18ae211daf63abaddc155861049d2bbc6bc0a44c"},"harness":{"C":"836ba578cacfd42cba1f0db27fd71d43769b5415d340ae2876818f4838162b4a","D":"da275230357c5675813173617e0c88e5f23efaf7cc54afaa99a6bd0be5951834"}},"product_delta_bytes":-1536,"gate_count":15}},"errors":[],"previous_ARM64_review":{"status":"REVIEW_CONTROL_BIAS","candidate_over_reference":0.9848144209817334,"median_block_ratio":1.0111091039721045,"same_binary_median_spread":{"1.8.6.6":1.0477329995718048,"1.8.6.8":1.055499907329105},"median_seconds":{"1.8.6.6":0.3135376000002452,"1.8.6.8":0.30877635000024384},"invocations":144},"fixture_evidence":{"manifest_entries":16,"eligible_inputs":15,"excluded":["empty.bin"],"min_bytes":2048,"max_bytes":209715200,"original_mixed_report":{"bytes":671942,"sha256":"ae5ede6314801d6c460a4f3dc9f8cd72a5e6ecef7098319e893e3a96ded8349c"},"original_mixed_invocations":144,"failed_run":49544609150,"failed_artifact":16880829301,"failed_control":{"bytes":3471,"sha256":"d0f574e2c8a7c2d6aa290f3a22085ff72dc02d666d65b8b43e5e8ff20cb71da1"}},"decision":"MD5_ADOPTION_ELIGIBLE"}''')
ADOPTION_BYTES=json.dumps(ADOPTION,indent=2,ensure_ascii=True).encode('utf-8')
def gate(root):
    source=timing.gate(root)
    assert not product.git('diff','--name-only',PIN,'HEAD','--',*product.PRODUCTION_PATHS)
    f=root/'adoption-verdict/comparison.json'
    assert f.read_bytes()==ADOPTION_BYTES
    a=pgo.load(f)
    assert a['status']=='PASS_EXPERIMENT' and a['decision']=='MD5_ADOPTION_ELIGIBLE' and not a['errors']
    assert a['source']==source and a['qualified_run']==PGO_RUN and a['native_runs']==timing.RUNS
    assert a['retained_run']==control.PRIOR and a['retained_invocations']==7904 and a['new_invocations']==576
    assert set(a['architectures'])==set(product.NAMES)
    for arch,row in a['architectures'].items():
        assert row['eligible'] and row['speed_pass'] and row['size_pass'] and row['gate_count']==15
        assert row['size']==dict(zip(('reference','candidate'),timing.SIZES[arch]))
        assert row['product_delta_bytes']==row['size']['candidate']-row['size']['reference']<0
        for kind in ('product','harness'):
            assert row['hashes'][kind]=={'C':timing.P1[arch][kind][1],'D':timing.P2[arch][kind][1]}
        cases=[c for group in ('batch','signature','mixed','gui') for c in row[group].values()]
        assert len(cases)==15 and all(c['status']=='PASS' and c['candidate_over_reference']<=1.05 and c['median_block_ratio']<=1.05 and max(c['same_binary_median_spread'].values())<=1.05 for c in cases)
    return {**source,'adoption_run':ADOPTION_RUN,'adoption_verdict':pgo.fileinfo(f)}
def admission(root,arch):
    source=gate(root)
    folder=root/('qualified-'+arch)
    _,images,hashes=timing.qualified(folder,root/'verdict',arch)
    assert hashes==ADOPTION['architectures'][arch]['hashes']
    q=pgo.load(folder/'pgo.json')
    _,expected=product.db_truth(root)
    timing.md5pgo.verify_db(q,{'db':{'candidate':expected}},folder)
    return source,folder,q,images,expected
def verify_result(root,folder,arch):
    source,prior,q,images,expected=admission(root,arch)
    n=pgo.load(folder/'final.json')
    assert n['status']=='PASS' and n['architecture']==arch and n['source']==source
    assert n['qualified_report']==pgo.fileinfo(prior/'pgo.json')
    assert n['audit']==product.audit() and n['md5_audit']==product.md5_audit()
    assert n['legacy_exclusion']=={k:timing.md5pgo.exclusion_proof(prior/k) for k in ('product','harness')}
    for kind in ('product','harness'):
        p=folder/'adopted'/kind/images[kind]['D'].name
        z=q[kind]['optimized'];info=pgo.fileinfo(p)
        assert info==pgo.fileinfo(images[kind]['D'])==n['images'][kind]['file']
        assert pgo.machine(p)==pgo.MACHINE[arch]
        pe=pgo.trial.detailed_pe(p)
        assert pe==n['images'][kind]['pe']==z['pe'] and len(pe['resources'])==129
        f=folder/'adopted'/kind/'imports.txt'
        dlls=sorted(set(re.findall(r'(?im)^\s+([\w.-]+\.dll)\s*$',f.read_text(encoding='utf-8',errors='replace'))))
        assert dlls==n['images'][kind]['dlls']==z['dlls'] and not any('pgort' in d.lower() for d in dlls)
        assert n['images'][kind]['import_log']==pgo.fileinfo(f)
    assert n['runtime']==q['runtime']['D']
    assert n['db']==expected;product.strict_db(n['db'])
    for name,key in (('local-db-search-added-analysis.txt','search-added'),('local-db-search-restored-analysis.txt','search-restored')):
        f=folder/'db-candidate'/name
        assert {'sha256':sha(f.read_bytes()),'length':f.stat().st_size}==expected['local']['observations'][key]
    assert n['gui']==q['product']['holdout'] and n['gui_stress']==q['product']['training']['w128-n128']
    for sub,want in [('gui/w1-n2',n['gui']['w1-n2']),('gui/w1-n8',n['gui']['w1-n8']),('gui-stress',n['gui_stress'])]:
        obs=pgo.load(folder/sub/'batch-observation.json')
        assert obs['status']=='PASS' and obs['final_process_exit']==0 and obs['final_exports']==want['exports']
        assert set(obs['samples'][-1]['exports'])==set(obs['final_exports'])
        assert not obs['samples'][-1]['temporary_exports'] and not obs['samples'][-1]['temporary_reports'] and not obs['samples'][-1]['enumeration_errors']
    assert n['holdout']==q['harness']['holdout'] and n['smoke']==q['smoke']
    assert n['variants']==pgo.fileinfo(folder/'D-variants.bin') and n['variants']['sha256']==pgo.compact.VARIANTS and n['variants']['bytes']==pgo.compact.cache.QUERY_COUNT
    product.check_registry(folder/'registry-checks',root,arch)
    product.check_core(folder/'md5-check',root,arch)
    assert n['registry_logs']==q['registry_logs'] and n['md5_log']==q['md5_log']==product.md5.LOG
    builds={'C':{'sha256':pgo.fileinfo(images['harness']['C'])['sha256']},'D':n['images']['harness']['file']}
    pgo.full.historical(folder/'regression',root/('p1-'+arch)/'regression',builds,'CD')
    assert n['size']==ADOPTION['architectures'][arch]['size']
    assert timing.md5pgo.size_gate(n['size']['candidate'],arch,timing.md5pgo.LTCG[arch]['product']['bytes'])
    return n

def native(root,out,arch):
    assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    assert os.environ.get('RUNNER_ARCH','').upper()==arch.upper() and not os.environ.get('VCPROFILE_PATH')
    assert out==ROOT/'_pgo_report'
    source,prior,q,images,expected=admission(root,arch)
    out.mkdir(parents=True)
    n={'status':'RUNNING','source':source,'architecture':arch,'qualified_report':pgo.fileinfo(prior/'pgo.json'),
       'images':{},'audit':product.audit(),'md5_audit':product.md5_audit(),
       'legacy_exclusion':{k:timing.md5pgo.exclusion_proof(prior/k) for k in ('product','harness')}}
    save(out/'final.json',n)
    copies={}
    for kind in ('product','harness'):
        d=out/'adopted'/kind;d.mkdir(parents=True)
        p=d/images[kind]['D'].name;shutil.copyfile(images[kind]['D'],p)
        assert pgo.fileinfo(p)==pgo.fileinfo(images[kind]['D'])
        copies[kind]=p
        n['images'][kind]={'file':pgo.fileinfo(p),'pe':pgo.trial.detailed_pe(p),'dlls':pgo.trial.imports(p,d),'import_log':pgo.fileinfo(d/'imports.txt')}
    save(out/'final.json',n)
    product.registry_checks(out/'registry-checks',root,arch)
    product.core_test(out/'md5-check',root,arch)
    n['registry_logs']={k:pgo.fileinfo(out/'registry-checks'/k/'registry.log') for k in ('service','integration')}
    n['md5_log']=pgo.fileinfo(out/'md5-check/md5.log')
    n['runtime']=pgo.trial.runtime(copies['product'],ROOT,out/'runtime-D')
    assert n['runtime']==q['runtime']['D']
    n['db']=product.local_db(copies['product'],ROOT,out/'db-isolated',out/'db-candidate',arch)
    product.strict_db(n['db']);assert n['db']==expected
    save(out/'final.json',n)
    n['gui']=pgo.product_check(copies['product'],ROOT,out/'gui')
    n['gui_stress']=pgo.product_work(copies['product'],ROOT,out/'gui-stress',128,128)
    assert n['gui']==q['product']['holdout'] and n['gui_stress']==q['product']['training']['w128-n128']
    n['holdout']=pgo.harness_work(copies['harness'],prior/'holdout-input',out/'holdout')
    assert n['holdout']==q['harness']['holdout']
    n['smoke']=pgo.smoke({'reference':images['harness']['C'],'candidate':copies['harness']},out/'smoke')
    assert n['smoke']==q['smoke']
    dest=out/'D-variants.bin'
    cp=subprocess.run([str(copies['harness']),'--signature-variants',str(dest)],capture_output=True,timeout=300)
    assert cp.returncode==0
    n['variants']=pgo.fileinfo(dest)
    reg=out/'regression';reg.mkdir()
    common=['--reference-exe',images['harness']['C'],'--candidate-exe',copies['harness'],'--arch',arch]
    save(reg/'provenance.json',{'reference_commit':timing.registry_timing.P2_COMMIT,'candidate_commit':timing.MD5_COMMIT,'comparison':'Adopted Registry PGO vs exact qualified Native MD5 PGO','note':'Historical version labels are harness aliases'})
    for script,extra in (('P12HistoricalBaseline.py',['--root',out/'extract','--report',reg/'historical.json','--provenance',reg/'provenance.json']),('P12HistoricalRepair.py',['--root',out/'repair','--report',reg/'repair.json'])):
        assert subprocess.run([sys.executable,str(ROOT/'tests'/script),*map(str,common+extra)],cwd=ROOT).returncode==0
    n['size']=ADOPTION['architectures'][arch]['size']
    n['status']='PASS';save(out/'final.json',n)
    try:
        verify_result(root,out,arch)
    except BaseException:
        n['status']='FAIL';save(out/'final.json',n);raise
    print('Native MD5 final qualification '+json.dumps({'architecture':arch,'status':'PASS','images':{k:v['file'] for k,v in n['images'].items()},'db001':n['db']['db001_status'],'size':n['size']}),flush=True)

def cross(root,out):
    source=gate(root);out.parent.mkdir(parents=True,exist_ok=True)
    replay=out.parent/'adoption-replay.json'
    control.cross(root,replay)
    assert replay.read_bytes()==ADOPTION_BYTES
    rows={}
    for arch in product.NAMES:
        f=root/('qualification-'+arch);n=verify_result(root,f,arch)
        rows[arch]={'status':'PASS','images':{k:v['file'] for k,v in n['images'].items()},
            'size':n['size'],'resources':129,'legacy_md5_obj_absent':True,'legacy_registry_obj_absent':True,
            'md5_cases':366,'md5_log':n['md5_log'],'registry_logs':n['registry_logs'],
            'db001_status':n['db']['db001_status'],'db_persistence':n['db']['restart']['immediate-add'],
            'historical':7,'repair':33,'ycc':48,'signature_variants':n['variants']['bytes'],
            'gui_stress_inputs':128,'gui_stress_exports':256,'timing_gates':15,'native_report':pgo.fileinfo(f/'final.json')}
    result={'status':'PASS','decision':'NATIVE_MD5_ADOPTED','source':source,'architectures':rows,'errors':[],
            'qualified_run':PGO_RUN,'adoption_run':ADOPTION_RUN,'timing_replay':pgo.fileinfo(replay),'timing_invocations':8480,'timing_gates':30}
    save(out,result)
    print('P2.2g native MD5 final cross '+json.dumps(result),flush=True)

if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:
        control.preflight();product.source_oracle();product.project_oracle();product.md5_audit()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]).resolve(),Path(sys.argv[3]).resolve())
    else:
        a=argparse.ArgumentParser()
        for k in ('inputs','out'):a.add_argument('--'+k,type=Path,required=True)
        a.add_argument('--arch',choices=tuple(product.NAMES),required=True)
        v=a.parse_args();native(v.inputs.resolve(),v.out.resolve(),v.arch)
