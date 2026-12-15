"""P2.2f2: matched adopted Registry PGO vs exact qualified native MD5 PGO.
No rebuilding, profile reuse, historical gate changes or silent fallback.
"""
from P14PgoPerformance import *
import P14PgoPerformance as perf
import P14PgoReleasePerformance as schedule
import P22Md5PGO as md5pgo
import P22Md5Exclusion as product
import P21RegistryCompactPerformance as registry_timing
import P21RegistryCompactPGO as registry_pgo
RUN=49523442812
RUNS={a:RUN for a in ('x64','ARM64')}
MD5_COMMIT='597967f9bbba26ad286143420ca5c49e4ab258d6'
REGISTRY_ADOPTION_RUN=49506640079
REGISTRY_ADOPTION_SHA='b981015a92b1b601d232a328923b95f171a8b0fc54b43837336e362c06e51382'
REGISTRY_REPORTS={'x64':{'bytes':378973,'sha256':'7b60ebca5a4749a223c61e60addf9823fb1e932f2ac7b5da30390d6ea75341b9'},'ARM64':{'bytes':376002,'sha256':'43716c39b494c4fcbb9f496cbfdc120475b8c40e7f1907a94c154968054c2d44'}}
P1=registry_timing.P2
P2={
 'x64':{'product':(4528640,'c42132faf4254a6677b0463b01514bc5d8268a05d6735ab44c0234502df80f25'),
        'harness':(4704768,'8ac0db552ec0dd71f57f694b39f6b4f0432b61a3011d72608f0341d0beb82785')},
 'ARM64':{'product':(5159424,'ec338fe3eb4b6df133cb4fec18ae211daf63abaddc155861049d2bbc6bc0a44c'),
          'harness':(5315584,'da275230357c5675813173617e0c88e5f23efaf7cc54afaa99a6bd0be5951834')}}
SIZES={a:(P1[a]['product'][0],P2[a]['product'][0]) for a in P2}
# Exact snapshot from the successful cross job log. The writer uses indent=2,
# ensure_ascii=True; reject any different bytes, not just a matching status.
VERDICT=json.loads(r'''{"status":"PASS_EXPERIMENT","source":{"db001_qualification_run":49519598829,"db001_qualification_report":{"bytes":6628,"sha256":"d6d120cddfeb1df6d89fa6797d4e9c88c0f329502e8cc4628200f570988db00d"},"previous_projects":{"JPEGsnoop.vcxproj":"b1b7e72e1eb24cdf3148b843a465b67b76087459c6a353b1b49406a27cac8356","JPEGsnoop.vcxproj.filters":"e05e416eae1a6e99b64975b1dbf21a3d3efed74fd917969060e12cb38f127e04"},"pin":"556baa738072c28355d307e0f315f4d6168a67d9","baseline":"d6e3dca75ba847cddd4dc404a3ebddb8e32a0022","blobs":{"source/NativeRegistry.h":"aacbebefb932aad38142f9b900eefc12d7305b8b4ccf45419082675bd2808456","source/SnoopConfig.cpp":"dd2140cd6208f5890e48f18c20b93c1c4deb17e040b5adff53d8d908ef56b56a","source/NativeMd5.h":"dc5f8dd030130a69da54179fc9287f7957b521053c21daae1fd72016e0b9e50f","source/JfifDecode.cpp":"ad5e37396ab694b704578c9b44cf428e77c6662c8dd11dd3e10823226157b534","source/DbSigs.cpp":"937c5bf689eb0676f81cba5279ff9f18b7be0189ea97dfac3ba2d402a81eb9b4"},"project":"2d3925a49d44dc14c760d7de0df9028cd6d85b2c93b72b9e4863ee42eb335410","settings_run":49460163165,"settings_verdict":{"bytes":4211,"sha256":"d5d6a70cd7e40f32b069320a1a281125248a010d5f0381a6956c5cafbf1f062a"},"projects":{"JPEGsnoop.vcxproj":"2d3925a49d44dc14c760d7de0df9028cd6d85b2c93b72b9e4863ee42eb335410","JPEGsnoop.vcxproj.filters":"57315988f3296b520212416655431ef67a1051c15c1624f1a4462501aa9f4eed"},"exclusion_run":49479455812,"exclusion_verdict":{"bytes":3108,"sha256":"5452352fb27cdd5709129c2569ed5e8bac3ade3d62dc0fae15616105178122e7"},"md5_run":49510227866,"md5_verdict":{"bytes":3591,"sha256":"ff2bd39b942f93c1414c851b5e68c65da6118f5d346c43da1489c1d264a2b585"},"db_fix_run":49514467402,"db_fix_verdict":{"bytes":3962,"sha256":"aed1ca3be352c992d2db915b4906dd8faae626a485805137694c4d178eb54fd4"},"new_project":"2d3925a49d44dc14c760d7de0df9028cd6d85b2c93b72b9e4863ee42eb335410","ltcg_run":49521366573,"ltcg_commit":"3e44bcd8e5a9c22cc2a4154adc8e27af2c538c7a","ltcg_verdict":{"bytes":6981,"sha256":"ffbf1e553dad79cefff94aabfe54818245c2a88d3a1f2cbd13e05212556249c4"}},"architectures":{"x64":{"size":{"reference":4594176,"candidate":4528640},"size_pass":true,"product_pgc":3,"harness_pgc":7,"gui_training_inputs":144,"gui_training_outputs":288,"harness_train_inputs":36,"harness_holdout_inputs":16,"historical":7,"repair":33,"profile_pipeline":"PASS","p1_pgo_size":4528128,"delta_vs_p1_pgo":512,"legacy_obj_absent":true,"legacy_md5_obj_absent":true,"db001_status":"PASS","db_persistence":{"expected_user_count":1,"input_db_sha256":"7f88b8889b6118957921fb0585c3df1cb2a32cb79db8c00435a459aae8e67e84","input_db_bytes":252,"analysis_sha256":"1c815a9ef6271796bb5ca6adf091d8273492f0b50f51e74964358c2959ed0959","matching_rows":["    *SW :[P123F Local Test         ]                                       [Q90-local       ]                  "],"manage_rows":["Make: [P123F Local Test]\tModel: []\tQual: [Q90-local]"],"exit_code":0,"final_db_sha256":"7f88b8889b6118957921fb0585c3df1cb2a32cb79db8c00435a459aae8e67e84","status":"PASS"},"md5_log":{"bytes":29957,"sha256":"c057190e91296c91af5e2b61c9d6b83b8fe8f6c772d122c26ec6be4c2e192d18"},"md5_cases":366,"registry_pgo_size":4529664,"delta_vs_registry_pgo":-1024,"registry_logs":{"service":{"bytes":31428,"sha256":"4dd164b59ed2a357032f67e403b91c30e7fdeec0956b558af50609032bf8cb6f"},"integration":{"bytes":32173,"sha256":"e07382997e81a116bde41b115456317eb1d6530bfaf4b6523eeb1465765f0933"}},"images":{"product":{"reference":{"bytes":4594176,"sha256":"18066c2827991c2aa410beb99c776fc8e4929d2906a0495902d0423034c6df74"},"optimized":{"bytes":4528640,"sha256":"c42132faf4254a6677b0463b01514bc5d8268a05d6735ab44c0234502df80f25"}},"harness":{"reference":{"bytes":4767232,"sha256":"6f6f1e00bc64301e563e05e4d4e740a8957b7bec3e464334719664ca73b10b38"},"optimized":{"bytes":4704768,"sha256":"8ac0db552ec0dd71f57f694b39f6b4f0432b61a3011d72608f0341d0beb82785"}}},"profile_usage":{"product":{"used":4814,"total":4815},"harness":{"used":4854,"total":4856}}},"ARM64":{"size":{"reference":5408256,"candidate":5159424},"size_pass":true,"product_pgc":3,"harness_pgc":7,"gui_training_inputs":144,"gui_training_outputs":288,"harness_train_inputs":36,"harness_holdout_inputs":16,"historical":7,"repair":33,"profile_pipeline":"PASS","p1_pgo_size":5159936,"delta_vs_p1_pgo":-512,"legacy_obj_absent":true,"legacy_md5_obj_absent":true,"db001_status":"PASS","db_persistence":{"expected_user_count":1,"input_db_sha256":"7f88b8889b6118957921fb0585c3df1cb2a32cb79db8c00435a459aae8e67e84","input_db_bytes":252,"analysis_sha256":"1c815a9ef6271796bb5ca6adf091d8273492f0b50f51e74964358c2959ed0959","matching_rows":["    *SW :[P123F Local Test         ]                                       [Q90-local       ]                  "],"manage_rows":["Make: [P123F Local Test]\tModel: []\tQual: [Q90-local]"],"exit_code":0,"final_db_sha256":"7f88b8889b6118957921fb0585c3df1cb2a32cb79db8c00435a459aae8e67e84","status":"PASS"},"md5_log":{"bytes":29957,"sha256":"c057190e91296c91af5e2b61c9d6b83b8fe8f6c772d122c26ec6be4c2e192d18"},"md5_cases":366,"registry_pgo_size":5160960,"delta_vs_registry_pgo":-1536,"registry_logs":{"service":{"bytes":31428,"sha256":"4dd164b59ed2a357032f67e403b91c30e7fdeec0956b558af50609032bf8cb6f"},"integration":{"bytes":32173,"sha256":"e07382997e81a116bde41b115456317eb1d6530bfaf4b6523eeb1465765f0933"}},"images":{"product":{"reference":{"bytes":5408256,"sha256":"67aa6e0acc50e74a01804a253687cd791491172bae2b1c9c51e6e159b88e32f8"},"optimized":{"bytes":5159424,"sha256":"ec338fe3eb4b6df133cb4fec18ae211daf63abaddc155861049d2bbc6bc0a44c"}},"harness":{"reference":{"bytes":5557248,"sha256":"4f329696bab0dd5188b562eff93968599753ac6bc27345b2874a2abfc91755aa"},"optimized":{"bytes":5315584,"sha256":"da275230357c5675813173617e0c88e5f23efaf7cc54afaa99a6bd0be5951834"}}},"profile_usage":{"product":{"used":4810,"total":4811},"harness":{"used":4849,"total":4852}}}},"errors":[],"fresh_both":true,"ltcg_run":49521366573,"decision":"TIMING_TRIAL_ELIGIBLE"}''')
VERDICT_BYTES=json.dumps(VERDICT,indent=2,ensure_ascii=True).encode('utf-8')
VERDICT_SHA=sha(VERDICT_BYTES)
def gate(root):
    assert not product.git('diff','--name-only',MD5_COMMIT,'HEAD','--',*product.PRODUCTION_PATHS)
    source=md5pgo.gate(root/'settings',root/'ltcg-verdict')
    f=root/'verdict/comparison.json'
    assert f.read_bytes()==VERDICT_BYTES
    v=load(f)
    assert v['status']=='PASS_EXPERIMENT' and v['decision']=='TIMING_TRIAL_ELIGIBLE' and not v['errors']
    assert v['fresh_both'] and v['source']==source and v['ltcg_run']==md5pgo.LTCG_RUN
    adoption=root/'registry-adoption/comparison.json'
    assert pgo.fileinfo(adoption)['sha256']==REGISTRY_ADOPTION_SHA
    old=load(adoption)
    assert old['status']=='PASS_EXPERIMENT' and old['decision']=='REGISTRY_ADOPTION_ELIGIBLE' and not old['errors']
    assert old['qualified_run']==registry_timing.RUN and old['native_runs']==registry_timing.RUNS
    assert old['retained_invocations']==7904 and old['new_invocations']==1152
    assert set(old['architectures'])==set(v['architectures'])==set(P2)
    for arch,row in old['architectures'].items():
        assert row['eligible'] and row['size_pass'] and row['speed_pass'] and row['gate_count']==15
        assert row['size']['candidate']==P1[arch]['product'][0]
        assert all(row['hashes'][k]['D']==P1[arch][k][1] for k in ('product','harness'))
    return {**source,'md5_pgo_run':RUN,'md5_pgo_verdict':pgo.fileinfo(f),
            'registry_adoption_run':REGISTRY_ADOPTION_RUN,'registry_adoption_verdict':pgo.fileinfo(adoption)}
def qualified(folder,verdict,arch):
    root=verdict.parent
    source=gate(root)
    assert folder==root/('qualified-'+arch)
    v=load(verdict/'comparison.json');fresh=load(folder/'pgo.json')
    prior=root/('registry-'+arch);old=load(prior/'pgo.json')
    assert pgo.fileinfo(prior/'pgo.json')==REGISTRY_REPORTS[arch]
    assert old['status']=='PASS_EXPERIMENT' and old['architecture']==arch and old['size_pass']
    assert fresh['status']=='PASS_EXPERIMENT' and fresh['architecture']==arch and fresh['source']==v['source']
    row=v['architectures'][arch]
    assert row['legacy_obj_absent'] and row['legacy_md5_obj_absent']
    assert row['registry_logs']==fresh['registry_logs']==old['registry_logs']
    assert fresh['registry_logs']=={'service':product.SERVICE_LOG,'integration':product.integration.NATIVE_LOG}
    assert fresh['legacy_exclusion']=={k:md5pgo.exclusion_proof(folder/k) for k in ('product','harness')}
    assert old['legacy_exclusion']=={k:registry_pgo.exclusion_proof(prior/k) for k in ('product','harness')}
    assert fresh['md5_log']==row['md5_log']==product.md5.LOG and row['md5_cases']==366
    assert row['delta_vs_registry_pgo']==fresh['delta_vs_registry_pgo']==SIZES[arch][1]-SIZES[arch][0]
    for kind in ('product','harness'):
        for mode in ('reference','optimized'):
            paths=list((folder/kind/mode).glob('*.exe'));assert len(paths)==1
            assert pgo.fileinfo(paths[0])==row['images'][kind][mode]
    assert row['profile_pipeline']=='PASS' and row['size_pass'] and fresh['size_pass'] and row['size']==fresh['size']
    assert row['product_pgc']==3 and row['harness_pgc']==7
    assert row['size']=={'reference':md5pgo.LTCG[arch]['product']['bytes'],'candidate':P2[arch]['product'][0]}
    assert fresh['corpora']==old['corpora']
    assert fresh['runtime']==old['runtime'] and fresh['smoke']==old['smoke']
    # Preserve historical DB-001 failure as a reference fact, not a candidate
    # criterion. Both fresh LTCG and PGO must match the exact corrected oracle.
    assert old['db']['db001_status']==('PASS' if arch=='x64' else 'FAIL_MISSING_PERSISTED_ENTRY')
    _,expected=product.db_truth(root)
    md5pgo.verify_db(fresh,{'db':{'candidate':expected}},folder)
    assert row['db_persistence']==expected['restart']['immediate-add']
    images={};hashes={}
    for kind in ('product','harness'):
        assert fresh[kind]['training']==old[kind]['training'] and fresh[kind]['holdout']==old[kind]['holdout']
        assert fresh[kind]['stage']==old[kind]['stage']=='PASS'
        assert fresh[kind]['objects_unchanged'] and fresh[kind]['compiler_unchanged']
        assert fresh[kind]['profile_usage']==row['profile_usage'][kind]
        images[kind]={};hashes[kind]={}
        for label,d,q,pins in (('C',prior,old,P1),('D',folder,fresh,P2)):
            files=list((d/kind/'optimized').glob('*.exe'));assert len(files)==1
            exe=files[0].resolve();size,digest=pins[arch][kind]
            info={'bytes':size,'sha256':digest}
            z=q[kind]['optimized']
            assert pgo.fileinfo(exe)==info=={'bytes':z['pe']['bytes'],'sha256':z['sha256']}
            assert pgo.machine(exe)==pgo.MACHINE[arch]
            images[kind][label]=exe;hashes[kind][label]=digest
    assert fresh['corpora']['holdout']==input_manifest(folder/'holdout-input')
    assert old['corpora']['holdout']==input_manifest(prior/'holdout-input')
    q={**fresh,'source':source,'size':dict(zip(('reference','candidate'),SIZES[arch])),
       'size_pass':md5pgo.size_gate(P2[arch]['product'][0],arch,md5pgo.LTCG[arch]['product']['bytes'])}
    return q,images,hashes
def preflight():
    base_preflight();xt.preflight();at.preflight()
    assert schedule.COUNTS=={'x64':4,'ARM64':16}
    assert sum(len(GUI_MODES)*4*(BLOCKS+1)*n for n in schedule.COUNTS.values())==schedule.GUI_TOTAL==1440
    assert 4248+1352+864+1440==7904
    # Deterministic synthetic test of the same polling mechanism, without
    # invoking the obsolete frozen P1 source preflight.
    clock=[0.]
    def now():return clock[0]
    def sleep(s):clock[0]+=s
    value,elapsed,polls=schedule.gui.poll_until(lambda:42 if now()>=.03 else None,'synthetic',1,now,sleep)
    assert value==42 and polls==4 and abs(elapsed-.03)<1e-8
    try:schedule.gui.poll_until(lambda:None,'synthetic timeout',.05,now,sleep)
    except AssertionError as e:assert 'synthetic timeout' in str(e)
    else:raise AssertionError('Missing completion accepted')
    print('Native MD5 matched PGO timing preflight PASS',flush=True)
def cross(root,out,qualification=qualified,runs=RUNS,gui_replay=schedule.gui_replay,gui_total=1440):
    source=gate(root)
    result={'status':'REVIEW','source':source,'architectures':{},'errors':[],
            'batch_invocations':0,'signature_invocations':0,'mixed_invocations':0,'gui_invocations':0}
    for arch in ('x64','ARM64'):
        try:
            folder=root/('qualified-'+arch);f=root/arch;prior=root/('prior-'+arch)
            q,images,hashes=qualification(folder,root/'verdict',arch)
            n=load(f/'performance.json')
            assert n['status']=='PASS_EXPERIMENT' and n['source']==source and n['architecture']==arch
            assert n['qualified_run']==runs[arch] and n['hashes']==hashes
            assert n['affinity']['signature']==n['affinity']['original'] & -n['affinity']['original']
            oracle=xt if arch=='x64' else at
            truth=oracle.checked_prior(prior,arch);t=load(f/'timing-control.json')
            assert list(t['harnesses'].values())==[hashes['harness'][k] for k in 'CD']
            assert t['prior_report_sha256']==sha((prior/'timing-control.json').read_bytes())
            reviews={k for k,v in t['cases'].items() if v['status']!='PASS'}
            v=replay(t,arch,lambda r,w:oracle.subruns(arch,r,w),oracle.INVOCATIONS[arch],reviews)
            for k,c in v['cases'].items():
                for field in ('inputs','files'):assert c[field]==truth['cases'][k][field]
            result['batch_invocations']+=v['invocations']
            cases={k:{x:c[x] for x in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread')} for k,c in v['cases'].items()}
            sig={}
            for kind in ('single','grouped'):
                s=load(f/'signature'/kind/'timing.json')
                s=stable.sized(lambda:iso.replay_report(s,'external','CD'),kind)
                assert list(s['harnesses'].values())==[hashes['harness'][k] for k in 'CD']
                sig[kind]={k:s[k] for k in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread','invocations')}
                result['signature_invocations']+=s['invocations']
            mixed={}
            for repair,w in MODES:
                name=f'{int(repair)}-{w}';s=load(f/'mixed'/name/'timing.json')
                mixed[name]=replay_balanced(s,4,lambda o:mixed_check(o,q['harness']['holdout']['outputs'][name],w))
                result['mixed_invocations']+=s['invocations']
            gui={}
            for w in GUI_MODES:
                s=load(f/'gui'/str(w)/'timing.json')
                gui[str(w)]=(gui_replay(s,q,w,arch) if gui_replay is not None else
                             replay_balanced(s,1,lambda o:gui_check(o,q['product']['training']['w128-n128'],w)))
                result['gui_invocations']+=s['invocations']
            all_cases=list(cases.values())+list(sig.values())+list(mixed.values())+list(gui.values())
            speedpass=all(c['status']=='PASS' for c in all_cases)
            benefit=any(c['status']=='PASS' and c['candidate_over_reference']<=.95 and c['median_block_ratio']<=.95 for c in list(cases.values())+list(mixed.values())+list(gui.values()))
            size=q['size'];sizepass=q['size_pass']
            result['architectures'][arch]={'size':size,'size_pass':sizepass,'batch':cases,'signature':sig,'mixed':mixed,'gui':gui,
                'speed_pass':speedpass,'benefit_batch':benefit,'eligible':sizepass and speedpass and (benefit or size['candidate']<=size['reference'])}
        except Exception:result['errors'].append(arch+' '+traceback.format_exc())
    totals=(result['batch_invocations'],result['signature_invocations'],result['mixed_invocations'],result['gui_invocations'])
    result['status']='PASS_EXPERIMENT' if not result['errors'] and totals==(4248,1352,864,gui_total) else 'REVIEW'
    result['decision']='MD5_ADOPTION_ELIGIBLE' if result['status']=='PASS_EXPERIMENT' and all(v['eligible'] for v in result['architectures'].values()) else 'RETAIN_OR_REVIEW'
    result['qualified_run']=RUN
    result['native_runs']=RUNS
    result['reference_run']=REGISTRY_ADOPTION_RUN
    result['reference_native_runs']=registry_timing.RUNS
    result['verdict_sha256']=VERDICT_SHA
    for arch,a in result['architectures'].items():
        q,images,hashes=qualification(root/('qualified-'+arch),root/'verdict',arch)
        a['hashes']=hashes
        a['product_delta_bytes']=a['size']['candidate']-a['size']['reference']
        a['gate_count']=len(a['batch'])+len(a['signature'])+len(a['mixed'])+len(a['gui'])
        assert a['gate_count']==15
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('P2.2f2 Native MD5 matched PGO cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS_EXPERIMENT'

if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]).resolve(),Path(sys.argv[3]))
    else:
        a=argparse.ArgumentParser()
        for k in ('inputs','out'):a.add_argument('--'+k,type=Path,required=True)
        a.add_argument('--arch',choices=tuple(P2),required=True)
        v=a.parse_args();root=v.inputs.resolve()
        assert __import__('os').name=='nt' and __import__('os').environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
        assert __import__('os').environ.get('RUNNER_ARCH','').upper()==v.arch.upper()
        preflight()
        perf.native(root/('qualified-'+v.arch),root/'verdict',root/('prior-'+v.arch),v.out,v.arch,
                    qualification=qualified,runs=RUNS,gui_runner=schedule.gui_runner)
