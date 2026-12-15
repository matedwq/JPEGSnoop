"""P2.2f2b: correct filtered input count in fixed ARM64 mixed control; no rebuild.
Replay every original observation; do not relax any gate or hide the review.
"""
import argparse,json,os,platform,sys,time
from pathlib import Path
import P22Md5Performance as fresh
import P14PgoPerformance as perf
import P14PgoPipeline as pgo
from P12HistoricalBaseline import input_manifest
from P13NetworkPEDiagnosis import save
import WindowsNativeBatchRegression as batch
PRIOR=49526779903
PIN='871a71160832f36043310240f4279382ba4e1bd0'
FAILED_RUN=49544609150
FAILED_COMMIT='3c021578f9a37bc0478d445df441b604a104c5eb'
ARCH='ARM64'
COUNT=16
TOTAL=576
MIXED='0-4'
# Pin the exact previous verdict from its successful cross-job log.
PREVIOUS=json.loads(r'''{"status":"PASS_EXPERIMENT","source":{"db001_qualification_run":49519598829,"db001_qualification_report":{"bytes":6628,"sha256":"d6d120cddfeb1df6d89fa6797d4e9c88c0f329502e8cc4628200f570988db00d"},"previous_projects":{"JPEGsnoop.vcxproj":"b1b7e72e1eb24cdf3148b843a465b67b76087459c6a353b1b49406a27cac8356","JPEGsnoop.vcxproj.filters":"e05e416eae1a6e99b64975b1dbf21a3d3efed74fd917969060e12cb38f127e04"},"pin":"556baa738072c28355d307e0f315f4d6168a67d9","baseline":"d6e3dca75ba847cddd4dc404a3ebddb8e32a0022","blobs":{"source/NativeRegistry.h":"aacbebefb932aad38142f9b900eefc12d7305b8b4ccf45419082675bd2808456","source/SnoopConfig.cpp":"dd2140cd6208f5890e48f18c20b93c1c4deb17e040b5adff53d8d908ef56b56a","source/JfifDecode.cpp":"ad5e37396ab694b704578c9b44cf428e77c6662c8dd11dd3e10823226157b534","source/NativeMd5.h":"dc5f8dd030130a69da54179fc9287f7957b521053c21daae1fd72016e0b9e50f","source/DbSigs.cpp":"937c5bf689eb0676f81cba5279ff9f18b7be0189ea97dfac3ba2d402a81eb9b4"},"project":"2d3925a49d44dc14c760d7de0df9028cd6d85b2c93b72b9e4863ee42eb335410","settings_run":49460163165,"settings_verdict":{"bytes":4211,"sha256":"d5d6a70cd7e40f32b069320a1a281125248a010d5f0381a6956c5cafbf1f062a"},"projects":{"JPEGsnoop.vcxproj":"2d3925a49d44dc14c760d7de0df9028cd6d85b2c93b72b9e4863ee42eb335410","JPEGsnoop.vcxproj.filters":"57315988f3296b520212416655431ef67a1051c15c1624f1a4462501aa9f4eed"},"exclusion_run":49479455812,"exclusion_verdict":{"bytes":3108,"sha256":"5452352fb27cdd5709129c2569ed5e8bac3ade3d62dc0fae15616105178122e7"},"md5_run":49510227866,"md5_verdict":{"bytes":3591,"sha256":"ff2bd39b942f93c1414c851b5e68c65da6118f5d346c43da1489c1d264a2b585"},"db_fix_run":49514467402,"db_fix_verdict":{"bytes":3962,"sha256":"aed1ca3be352c992d2db915b4906dd8faae626a485805137694c4d178eb54fd4"},"new_project":"2d3925a49d44dc14c760d7de0df9028cd6d85b2c93b72b9e4863ee42eb335410","ltcg_run":49521366573,"ltcg_commit":"3e44bcd8e5a9c22cc2a4154adc8e27af2c538c7a","ltcg_verdict":{"bytes":6981,"sha256":"ffbf1e553dad79cefff94aabfe54818245c2a88d3a1f2cbd13e05212556249c4"},"md5_pgo_run":49523442812,"md5_pgo_verdict":{"bytes":7961,"sha256":"d498460c17d3762dad770c092de0d268ca9ea547a84b9399073d7400f698bf09"},"registry_adoption_run":49506640079,"registry_adoption_verdict":{"bytes":15545,"sha256":"b981015a92b1b601d232a328923b95f171a8b0fc54b43837336e362c06e51382"}},"architectures":{"x64":{"size":{"reference":4529664,"candidate":4528640},"size_pass":true,"batch":{"repair0-w1-24-input":{"status":"PASS","candidate_over_reference":1.0122417300242146,"median_block_ratio":1.017466993156054,"same_binary_median_spread":{"1.8.6.6":1.0157837704239836,"1.8.6.8":1.0056899582938645}},"repair0-w1-96-input":{"status":"PASS","candidate_over_reference":1.0205898240738498,"median_block_ratio":1.0190554856793728,"same_binary_median_spread":{"1.8.6.6":1.0075562187864473,"1.8.6.8":1.0023107188300724}},"repair0-w4-24-input":{"status":"PASS","candidate_over_reference":1.0016492591466546,"median_block_ratio":1.0082143519351752,"same_binary_median_spread":{"1.8.6.6":1.0115420811054354,"1.8.6.8":1.012990553439571}},"repair0-w4-96-input":{"status":"PASS","candidate_over_reference":1.0076295140393405,"median_block_ratio":1.0074865583966235,"same_binary_median_spread":{"1.8.6.6":1.0080359274478896,"1.8.6.8":1.0078472422483626}},"repair0-w16-24-input":{"status":"PASS","candidate_over_reference":1.0048602553199337,"median_block_ratio":1.0057915296843167,"same_binary_median_spread":{"1.8.6.6":1.0066994238134983,"1.8.6.8":1.007885990266414}},"repair0-w16-96-input":{"status":"PASS","candidate_over_reference":1.0072820943711247,"median_block_ratio":1.0057002308279528,"same_binary_median_spread":{"1.8.6.6":1.0115713564493536,"1.8.6.8":1.0079255368071003}},"repair1-w4-24-input":{"status":"PASS","candidate_over_reference":1.010872655710428,"median_block_ratio":1.0017299824234023,"same_binary_median_spread":{"1.8.6.6":1.017654185641553,"1.8.6.8":1.0170774744885953}},"repair1-w4-96-input":{"status":"PASS","candidate_over_reference":1.0056484856176282,"median_block_ratio":1.0069728084346614,"same_binary_median_spread":{"1.8.6.6":1.0106939395266217,"1.8.6.8":1.0079049382769631}}},"signature":{"single":{"status":"PASS","candidate_over_reference":0.9997698767323109,"median_block_ratio":0.9993039024985789,"same_binary_median_spread":{"1.8.6.6":1.0140376387107763,"1.8.6.8":1.0081288307971794},"invocations":132},"grouped":{"status":"PASS","candidate_over_reference":1.0116543696123799,"median_block_ratio":1.0072239724318477,"same_binary_median_spread":{"1.8.6.6":1.02847579629305,"1.8.6.8":1.0319207738385416},"invocations":544}},"mixed":{"0-1":{"status":"PASS","candidate_over_reference":1.0110980280585837,"median_block_ratio":1.0076888298296351,"same_binary_median_spread":{"1.8.6.6":1.0093661153947184,"1.8.6.8":1.008154592323133},"median_seconds":{"1.8.6.6":0.4827704500000891,"1.8.6.8":0.4881282500000452},"invocations":144},"0-4":{"status":"PASS","candidate_over_reference":0.9998875103114365,"median_block_ratio":1.0064890562621827,"same_binary_median_spread":{"1.8.6.6":1.0302272920695295,"1.8.6.8":1.0327310804913385},"median_seconds":{"1.8.6.6":0.3631444000002375,"1.8.6.8":0.3631035499997779},"invocations":144},"1-4":{"status":"PASS","candidate_over_reference":1.0138904731666367,"median_block_ratio":1.0180880673520187,"same_binary_median_spread":{"1.8.6.6":1.0198479867644943,"1.8.6.8":1.0473115452945287},"median_seconds":{"1.8.6.6":0.3971318999997493,"1.8.6.8":0.40264825000031124},"invocations":144}},"gui":{"1":{"status":"PASS","candidate_over_reference":0.9970359668541974,"median_block_ratio":0.997534176441189,"same_binary_median_spread":{"1.8.6.6":1.008609364173556,"1.8.6.8":1.00844966857374},"median_seconds":{"1.8.6.6":4.0180050000000005,"1.8.6.8":4.0060955},"invocations":144},"128":{"status":"PASS","candidate_over_reference":0.9990508166307444,"median_block_ratio":1.0048400886357007,"same_binary_median_spread":{"1.8.6.6":1.0119235038410457,"1.8.6.8":1.0221498315891027},"median_seconds":{"1.8.6.6":2.852452,"1.8.6.8":2.8497445},"invocations":144}},"speed_pass":true,"benefit_batch":false,"eligible":true,"hashes":{"product":{"C":"ab1c1ab5e1210ada7b4a459fa258746a452b3b5f7d7554554b3bd982918d5806","D":"c42132faf4254a6677b0463b01514bc5d8268a05d6735ab44c0234502df80f25"},"harness":{"C":"e9ac1a6566d848649d7ac7cd77d6f2496a89bd1cf5011953f55119a2b2ff032d","D":"8ac0db552ec0dd71f57f694b39f6b4f0432b61a3011d72608f0341d0beb82785"}},"product_delta_bytes":-1024,"gate_count":15},"ARM64":{"size":{"reference":5160960,"candidate":5159424},"size_pass":true,"batch":{"repair0-w1-24-input":{"status":"PASS","candidate_over_reference":1.0185327854742774,"median_block_ratio":1.0096055046406547,"same_binary_median_spread":{"1.8.6.6":1.0187775308095386,"1.8.6.8":1.0048248653088283}},"repair0-w1-96-input":{"status":"PASS","candidate_over_reference":1.0044014519639501,"median_block_ratio":0.9974466259936068,"same_binary_median_spread":{"1.8.6.6":1.028702861144292,"1.8.6.8":1.024620753787713}},"repair0-w4-24-input":{"status":"PASS","candidate_over_reference":1.0045066387114758,"median_block_ratio":0.9985476006579981,"same_binary_median_spread":{"1.8.6.6":1.0183511879811151,"1.8.6.8":1.030287724238946}},"repair0-w4-96-input":{"status":"PASS","candidate_over_reference":1.0093309455860728,"median_block_ratio":1.016010195920388,"same_binary_median_spread":{"1.8.6.6":1.0105537043685964,"1.8.6.8":1.0119683757313145}},"repair0-w16-24-input":{"status":"PASS","candidate_over_reference":1.0083355442830044,"median_block_ratio":1.0086804182467544,"same_binary_median_spread":{"1.8.6.6":1.0075480262720586,"1.8.6.8":1.0197341899335666}},"repair0-w16-96-input":{"status":"PASS","candidate_over_reference":1.0042292347625847,"median_block_ratio":0.9972568503015657,"same_binary_median_spread":{"1.8.6.6":1.0249799862488334,"1.8.6.8":1.0151085785543565}},"repair1-w4-24-input":{"status":"PASS","candidate_over_reference":0.9972329795255883,"median_block_ratio":0.9975017992938868,"same_binary_median_spread":{"1.8.6.6":1.0069102258343225,"1.8.6.8":1.008586202323161}},"repair1-w4-96-input":{"status":"PASS","candidate_over_reference":0.9994921001745912,"median_block_ratio":0.9979350893646115,"same_binary_median_spread":{"1.8.6.6":1.0056189742361887,"1.8.6.8":1.007317374958025}}},"signature":{"single":{"status":"PASS","candidate_over_reference":1.003856452916259,"median_block_ratio":1.0061886439091383,"same_binary_median_spread":{"1.8.6.6":1.0191388576878202,"1.8.6.8":1.01288047809164},"invocations":132},"grouped":{"status":"PASS","candidate_over_reference":1.0048439278995316,"median_block_ratio":1.0030721988673563,"same_binary_median_spread":{"1.8.6.6":1.0107720969919318,"1.8.6.8":1.0095531104620652},"invocations":544}},"mixed":{"0-1":{"status":"PASS","candidate_over_reference":1.003440718748368,"median_block_ratio":1.000697435967717,"same_binary_median_spread":{"1.8.6.6":1.0078342488342504,"1.8.6.8":1.0098655760630217},"median_seconds":{"1.8.6.6":0.49633524999990186,"1.8.6.8":0.4980430000000524},"invocations":144},"0-4":{"status":"REVIEW_CONTROL_BIAS","candidate_over_reference":0.9848144209817334,"median_block_ratio":1.0111091039721045,"same_binary_median_spread":{"1.8.6.6":1.0477329995718048,"1.8.6.8":1.055499907329105},"median_seconds":{"1.8.6.6":0.3135376000002452,"1.8.6.8":0.30877635000024384},"invocations":144},"1-4":{"status":"PASS","candidate_over_reference":1.0079946640845117,"median_block_ratio":1.0049872848803647,"same_binary_median_spread":{"1.8.6.6":1.0370916411875906,"1.8.6.8":1.037348124368008},"median_seconds":{"1.8.6.6":0.3528540999998313,"1.8.6.8":0.35567505000017263},"invocations":144}},"gui":{"1":{"status":"PASS","candidate_over_reference":0.9906395674803539,"median_block_ratio":0.9877387915447586,"same_binary_median_spread":{"1.8.6.6":1.0093209781074401,"1.8.6.8":1.012349823397931},"median_seconds":{"1.8.6.6":9.3166635,"1.8.6.8":9.2294555},"invocations":576},"128":{"status":"PASS","candidate_over_reference":0.992222157442647,"median_block_ratio":0.9929311627115385,"same_binary_median_spread":{"1.8.6.6":1.0302899342044787,"1.8.6.8":1.0081513360665157},"median_seconds":{"1.8.6.6":5.162807,"1.8.6.8":5.1226515},"invocations":576}},"speed_pass":false,"benefit_batch":false,"eligible":false,"hashes":{"product":{"C":"7869db9a0a89bbce2390b2e7a17e0dae226e0b394da2306b9e930b5c39169bd6","D":"ec338fe3eb4b6df133cb4fec18ae211daf63abaddc155861049d2bbc6bc0a44c"},"harness":{"C":"836ba578cacfd42cba1f0db27fd71d43769b5415d340ae2876818f4838162b4a","D":"da275230357c5675813173617e0c88e5f23efaf7cc54afaa99a6bd0be5951834"}},"product_delta_bytes":-1536,"gate_count":15}},"errors":[],"batch_invocations":4248,"signature_invocations":1352,"mixed_invocations":864,"gui_invocations":1440,"decision":"RETAIN_OR_REVIEW","qualified_run":49523442812,"native_runs":{"x64":49523442812,"ARM64":49523442812},"reference_run":49506640079,"reference_native_runs":{"x64":49486143881,"ARM64":49482378211},"verdict_sha256":"d498460c17d3762dad770c092de0d268ca9ea547a84b9399073d7400f698bf09"}''')
PREVIOUS_BYTES=json.dumps(PREVIOUS,indent=2,ensure_ascii=True).encode('utf-8')
def pinned(root):
    source=fresh.gate(root)
    assert not fresh.product.git('diff','--name-only',PIN,'HEAD','--',*fresh.product.PRODUCTION_PATHS)
    assert not fresh.product.git('diff','--name-only',FAILED_COMMIT,'HEAD','--',*fresh.product.PRODUCTION_PATHS)
    f=root/'previous-verdict/comparison.json'
    assert f.read_bytes()==PREVIOUS_BYTES
    old=pgo.load(f)
    assert old['source']==source and old['status']=='PASS_EXPERIMENT' and old['decision']=='RETAIN_OR_REVIEW' and not old['errors']
    assert old['qualified_run']==fresh.RUN and old['native_runs']==fresh.RUNS
    assert old['reference_run']==fresh.REGISTRY_ADOPTION_RUN and old['reference_native_runs']==fresh.registry_timing.RUNS
    assert tuple(old[k] for k in ('batch_invocations','signature_invocations','mixed_invocations','gui_invocations'))==(4248,1352,864,1440)
    assert set(old['architectures'])==set(fresh.P2)
    for arch,a in old['architectures'].items():
        assert a['size_pass'] and a['gate_count']==15 and a['size']==dict(zip(('reference','candidate'),fresh.SIZES[arch]))
        assert a['product_delta_bytes']==a['size']['candidate']-a['size']['reference']<0
        assert a['speed_pass']==a['eligible']==(arch=='x64')
        for kind in ('product','harness'):
            assert a['hashes'][kind]=={'C':fresh.P1[arch][kind][1],'D':fresh.P2[arch][kind][1]}
        for group in ('batch','signature','mixed','gui'):
            for name,c in a[group].items():
                expected='REVIEW_CONTROL_BIAS' if (arch,group,name)==(ARCH,'mixed',MIXED) else 'PASS'
                assert c['status']==expected
                assert c['candidate_over_reference']<=1.05 and c['median_block_ratio']<=1.05
    return old

def eligible_count(manifest):
    assert len(manifest)==16 and manifest['empty.bin']['bytes']==0
    rejected={k for k,v in manifest.items() if not batch.MIN_BYTES<=v['bytes']<=batch.MAX_BYTES}
    assert rejected=={'empty.bin'},rejected
    return len(manifest)-len(rejected)

def check(o,truth,count):
    perf.mixed_check(o,truth,4)
    assert count==15
    assert o['worker_line']==f'Batch workers: requested 4, started 4, input files {count}',o['worker_line']

def previous_control(root,q,old,hashes):
    manifest=q['corpora']['holdout'];count=eligible_count(manifest)
    truth=q['harness']['holdout']['outputs'][MIXED]
    f=root/'ARM64/mixed/0-4/timing.json'
    report=perf.replay_balanced(pgo.load(f),4,lambda o:check(o,truth,count))
    assert report==old['architectures'][ARCH]['mixed'][MIXED]
    assert report['invocations']==144 and report['status']=='REVIEW_CONTROL_BIAS'
    failed=root/'failed-control/control.json';n=pgo.load(failed)
    assert n['status']=='RUNNING' and n['architecture']==ARCH and n['source']==old['source']
    assert n['hashes']==hashes==old['architectures'][ARCH]['hashes']
    assert n['retained_run']==PRIOR and n['qualified_run']==fresh.RUN and n['count']==COUNT
    assert n['retained_verdict']==pgo.fileinfo(root/'previous-verdict/comparison.json')
    assert not (root/'failed-control/mixed/timing.json').exists()
    return {'manifest_entries':len(manifest),'eligible_inputs':count,'excluded':['empty.bin'],
            'min_bytes':batch.MIN_BYTES,'max_bytes':batch.MAX_BYTES,
            'original_mixed_report':pgo.fileinfo(f),'original_mixed_invocations':144,
            'failed_run':FAILED_RUN,'failed_artifact':16880829301,'failed_control':pgo.fileinfo(failed)}

def native(root,out):
    assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    assert os.environ.get('RUNNER_ARCH','').upper()==ARCH
    old=pinned(root)
    folder=root/'qualified-ARM64'
    q,images,hashes=fresh.qualified(folder,root/'verdict',ARCH)
    assert old['architectures'][ARCH]['hashes']==hashes
    evidence=previous_control(root,q,old,hashes)
    out.mkdir(parents=True)
    result={'status':'RUNNING','architecture':ARCH,'source':q['source'],'hashes':hashes,
            'qualified_run':fresh.RUN,'retained_run':PRIOR,'retained_verdict':pgo.fileinfo(root/'previous-verdict/comparison.json'),
            'count':COUNT,'host':platform.platform(),'fixture_evidence':evidence}
    save(out/'control.json',result)
    hold=folder/'holdout-input';before=q['corpora']['holdout']
    assert input_manifest(hold)==before and len(before)==16
    count=eligible_count(before)
    assert count==evidence['eligible_inputs']==15
    truth=q['harness']['holdout']['outputs'][MIXED]
    exes=images['harness']
    def observe(label,dest):
        start=time.perf_counter()
        exports,logs,status=batch.invoke(exes[label],hold,dest,formats='*',workers=4,auto_repair=False,timeout=300)
        elapsed=time.perf_counter()-start
        assert input_manifest(hold)==before
        line=next(l for l in status.splitlines() if l.startswith('Batch workers: requested '))
        o={'seconds':elapsed,'outputs':input_manifest(exports),'worker_line':line,'inputs_unchanged':True}
        check(o,truth,count);return o
    z=perf.balanced(out/'mixed',COUNT,observe)
    assert z['invocations']==TOTAL
    print('MD5 ARM64 mixed control '+json.dumps({k:z[k] for k in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread','invocations')}),flush=True)
    assert fresh.qualified(folder,root/'verdict',ARCH)[2]==hashes and input_manifest(hold)==before
    result['status']='PASS_EXPERIMENT';save(out/'control.json',result)

def cross(root,out):
    old=pinned(root)
    replay=out.parent/'original-replay.json'
    fresh.cross(root,replay)
    assert pgo.load(replay)==old
    q,images,hashes=fresh.qualified(root/'qualified-ARM64',root/'verdict',ARCH)
    f=root/'final-ARM64';n=pgo.load(f/'control.json')
    assert n['status']=='PASS_EXPERIMENT' and n['source']==old['source'] and n['architecture']==ARCH
    assert n['qualified_run']==fresh.RUN and n['retained_run']==PRIOR and n['count']==COUNT
    assert n['retained_verdict']==pgo.fileinfo(root/'previous-verdict/comparison.json')
    assert n['hashes']==hashes==old['architectures'][ARCH]['hashes']
    evidence=previous_control(root,q,old,hashes)
    assert n['fixture_evidence']==evidence
    m=perf.replay_balanced(pgo.load(f/'mixed/timing.json'),COUNT,lambda o:check(o,q['harness']['holdout']['outputs'][MIXED],evidence['eligible_inputs']))
    assert m['invocations']==TOTAL
    result={'status':'PASS_EXPERIMENT','source':old['source'],'qualified_run':fresh.RUN,'native_runs':fresh.RUNS,
        'reference_run':fresh.REGISTRY_ADOPTION_RUN,'reference_native_runs':fresh.registry_timing.RUNS,
        'retained_run':PRIOR,'retained_invocations':7904,'new_invocations':TOTAL,
        'retained_verdict':n['retained_verdict'],'architectures':{},'errors':[],
        'previous_ARM64_review':old['architectures'][ARCH]['mixed'][MIXED],'fixture_evidence':evidence}
    for arch,prior in old['architectures'].items():
        a={**prior,'mixed':dict(prior['mixed'])}
        if arch==ARCH:a['mixed'][MIXED]=m
        cases=[c for group in ('batch','signature','mixed','gui') for c in a[group].values()]
        assert len(cases)==15
        a['speed_pass']=all(c['status']=='PASS' for c in cases)
        a['benefit_batch']=any(c['status']=='PASS' and c['candidate_over_reference']<=.95 and c['median_block_ratio']<=.95 for group in ('batch','mixed','gui') for c in a[group].values())
        assert a['size_pass'] and fresh.md5pgo.size_gate(a['size']['candidate'],arch,fresh.md5pgo.LTCG[arch]['product']['bytes'])
        a['eligible']=a['speed_pass'] and a['size_pass'] and (a['benefit_batch'] or a['size']['candidate']<=a['size']['reference'])
        result['architectures'][arch]=a
    result['decision']='MD5_ADOPTION_ELIGIBLE' if all(a['eligible'] for a in result['architectures'].values()) else 'RETAIN_OR_REVIEW'
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('P2.2f2b MD5 ARM64 filter control cross '+json.dumps(result),flush=True)

def preflight():
    fresh.preflight()
    assert COUNT==16 and 4*(perf.BLOCKS+1)*COUNT==TOTAL
    fixture={**{str(i):{'bytes':batch.MIN_BYTES} for i in range(15)},'empty.bin':{'bytes':0}}
    count=eligible_count(fixture);assert count==15
    o={'outputs':{},'worker_line':'Batch workers: requested 4, started 4, input files 15','inputs_unchanged':True}
    check(o,{},count)
    for bad in ('Batch workers: requested 4, started 4, input files 16','Batch workers: requested 4, started 3, input files 15'):
        try:check({**o,'worker_line':bad},{},count)
        except AssertionError:pass
        else:raise AssertionError('incorrect worker or input count accepted')
    print('Filtered holdout preflight PASS: 16 manifest entries, 15 eligible, negative count/worker cases rejected',flush=True)

if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]).resolve(),Path(sys.argv[3]).resolve())
    else:
        p=argparse.ArgumentParser()
        for k in ('inputs','out'):p.add_argument('--'+k,type=Path,required=True)
        a=p.parse_args();preflight();native(a.inputs.resolve(),a.out.resolve())
