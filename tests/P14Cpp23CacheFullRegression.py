"""P1.4b6a: repair AMD64 dispatch; repeat ARM64 control review, retain previous raw evidence."""
import argparse,json,platform,subprocess,sys,traceback
from pathlib import Path
from collections import Counter
import P14StableCpp23Trial as trial
import P14SignatureCacheArmCompact as compact
import P14SignatureTimingIsolation as iso
import P14SignatureCacheStableControl as stable
import P14StableCpp23Timing as x64timing
import P14Cpp23Timing as armtiming
from P13UrlCleanupArmTiming import replay
import P13UrlCleanupArmTiming as replay_module
import P12HistoricalTimingControl as timing_oracle
TARGET='repair0-w16-24-input'
from P12HistoricalBaseline import compare_rows
from P13NetworkPEDiagnosis import save,sha
stable.iso=iso
PIN='08469b692d42603b67f2c922899f5b0dd3187f48'
A_PIN='43dadb6032c2340740bf54ed5c82c4dd43ab46ba'
PAIRS=('AD','CD')
CAPS={'x64':4605440,'ARM64':5448704}
SOURCES={'old':'ebf2baca8bae56ed69d0b9fc8f9f272881098ba2d4d55043066d8c83399c750c','new':'35e00be248da1458a5f411812f629f95c582e79ac511372e206a9a6085cff2f2'}
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def schedule(arch):return x64timing if arch=='x64' else armtiming
def gate(base,old,cur):
    assert trial.git(old,'rev-parse','HEAD').decode().strip()==A_PIN
    assert trial.git(cur,'diff','--name-only',PIN,'HEAD','--',*__import__('P11DependencyBaseline').PRODUCTION_PATHS)==b''
    a,b=trial.tree(old),trial.tree(base)
    assert len(a)==len(b)==135 and a.keys()==b.keys()
    assert {k for k in a if a[k]!=b[k]}=={trial.FILE}
    assert trial.expected(trial.git(old,'show','HEAD:'+trial.FILE))==trial.git(base,'show','HEAD:'+trial.FILE)
    result=compact.gate(base,cur)
    assert result['old_sha256']==SOURCES['old'] and result['new_sha256']==SOURCES['new']
    return result
def identity(root,arch,tool,folder):
    if arch=='x64':return trial.toolset(root,'Release',folder,tool)
    folder.mkdir(parents=True,exist_ok=True)
    cp=subprocess.run(['msbuild','JPEGsnoop.vcxproj','/nologo','/p:Configuration=Release','/p:Platform=ARM64','/getProperty:PlatformToolset,VCToolsInstallDir,VCToolsVersion,WindowsTargetPlatformVersion'],cwd=root,capture_output=True,text=True,check=True,timeout=120)
    value=json.loads(cp.stdout)['Properties']
    save(folder/'toolset.json',value)
    assert value['PlatformToolset']==tool and value['VCToolsVersion'].startswith('14.52.'),value
    print('ARM64 toolset identity '+json.dumps(value),flush=True)
    return value
def native(a):
    root=a.base.resolve();old=a.old.resolve();out=a.out.resolve();cur=Path(__file__).resolve().parents[1];prior=a.prior.resolve();arch=a.arch
    out.mkdir(parents=True,exist_ok=True)
    result={'source':gate(root,old,cur),'architecture':arch,'host':platform.processor(),'builds':{},'pairs':{},'status':'RUNNING'}
    save(out/'full.json',result)
    project=root/trial.FILE;src=root/compact.cache.SOURCE
    old_project=project.read_bytes();old_src=src.read_bytes()
    new_src=(cur/compact.cache.SOURCE).read_bytes()
    a_project=(old/trial.FILE).read_bytes()
    assert compact.size_patch(old_src)==new_src
    exes={}
    try:
        for label,p,data,mode in (('A',a_project,old_src,'reference'),('C',old_project,old_src,'candidate'),('D',old_project,new_src,'candidate')):
            tool='v143' if label=='A' and arch=='x64' else 'v145'
            project.write_bytes(trial.v145(p) if arch=='x64' and label!='A' else p)
            src.write_bytes(data)
            folder=out/label;folder.mkdir()
            ident=identity(root,arch,tool,folder)
            exe,compiler=trial.harness_build(root,arch,'Release',mode,folder,out/'harness-release')
            dest=folder/'signature.bin'
            cp=subprocess.run([str(exe),'--signature-db',str(dest)],capture_output=True,timeout=300)
            assert cp.returncode==0 and sha(dest.read_bytes())==iso.SIG
            dest.unlink()
            exes[label]=exe
            result['builds'][label]={'toolset':ident,'compiler':compiler,'sha256':sha(exe.read_bytes()),'source_sha256':sha(data),'project_sha256':sha(project.read_bytes())}
            save(out/'full.json',result)
    finally:
        project.write_bytes(old_project);src.write_bytes(old_src);gate(root,old,cur)
    compact.same(result['builds']['C']['compiler'],result['builds']['D']['compiler'],'Release')
    assert result['builds']['C']['project_sha256']==result['builds']['D']['project_sha256']
    oracle=schedule(arch)
    oracle.checked_prior(prior,arch)
    errors=[]
    for pair in PAIRS:
        folder=out/pair;folder.mkdir()
        left,right=[exes[k] for k in pair]
        provenance={'reference_commit':A_PIN if pair=='AD' else compact.PIN,'candidate_commit':PIN,'comparison':pair,'note':'Historical 1.8.6.6/1.8.6.8 labels are harness aliases, not release binaries'}
        save(folder/'provenance.json',provenance)
        def run_test(script,args):
            rc=subprocess.run([sys.executable,str(cur/'tests'/script),*map(str,args)],cwd=cur).returncode
            if rc:errors.append(pair+' '+script+' rc='+str(rc))
        common=['--reference-exe',left,'--candidate-exe',right,'--arch',arch]
        run_test('P12HistoricalBaseline.py',common+['--root',out/('extract-'+pair),'--report',folder/'historical.json','--provenance',folder/'provenance.json'])
        run_test('P12HistoricalRepair.py',common+['--root',out/('repair-'+pair),'--report',folder/'repair.json'])
        # Affinity applies only to isolated signature launches, not Batch workers.
        original_mask,system_mask,selected,set_mask=stable.affinity()
        save(folder/'affinity.json',{'original_mask':original_mask,'system_mask':system_mask,'selected_mask':selected})
        sig={}
        try:
            set_mask(selected)
            for kind in ('single','grouped'):
                q=stable.sized(lambda:iso.measure(exes,'external',pair,folder/'signature'/kind),kind)
                sig[kind]=q['status']
                if q['status']!='PASS':errors.append(pair+' signature '+kind+' '+q['status'])
        finally:set_mask(original_mask)
        script='P14StableCpp23Timing.py' if arch=='x64' else 'P14Cpp23CacheArmRepeat.py'
        args=common+['--root',out/('batch-'+pair),'--report',folder/'timing-control.json','--prior',prior]
        args+=['--pair',pair]
        run_test(script,args)
        result['pairs'][pair]={'signature':sig,'batch':load(folder/'timing-control.json')['status'] if (folder/'timing-control.json').exists() else 'MISSING'}
        result['errors']=errors
        save(out/'full.json',result)
    result['status']='PASS' if not errors else 'REVIEW'
    save(out/'full.json',result)
    print('Cache full regression native '+json.dumps({k:v for k,v in result.items() if k!='builds'}),flush=True)
    assert not errors,errors
def historical(f,prior,builds,pair):
    h=load(f/'historical.json');p=load(f/'repair.json')
    refh=load(prior/'historical.json');refp=load(prior/'repair.json')
    assert h['status']==p['status']=='PASS' and h['inputs_unchanged'] and p['inputs_unchanged']
    assert len(h['comparisons'])==7 and len(p['comparisons'])==33
    assert all(v['status']=='PASS' for o in (h,p) for v in o['comparisons'].values())
    assert h['inputs']==refh['inputs'] and h['known_objects']==refh['known_objects']
    assert p['inputs']==refp['inputs'] and p['reference_pixel_sha256']==refp['reference_pixel_sha256']
    for k,v in h['runs'].items():
        assert v['status']=='PASS' and compare_rows(v['originals'],refh['runs'][k.replace('1.8.6.6','1.8.6.8')]['originals'])['status']=='PASS'
    for k,v in p['runs'].items():
        target=refp['runs'][k.replace('1.8.6.6','1.8.6.8')]
        assert v['status']=='PASS'
        for field in ('files','originals','repairs','output_inventory','repeat_inventory'):
            if field in target:assert v[field]==target[field],(k,field)
    for alias,label in zip(('1.8.6.6','1.8.6.8'),pair):
        assert h['harnesses'][alias]['sha256']==p['harnesses'][alias]==builds[label]['sha256']
def expected_sources(cur,label):
    root=cur if label=='D' else cur/'_integration_base'
    raw=trial.git(root,'show','HEAD:'+compact.cache.SOURCE)
    assert sha(raw)==SOURCES['new' if label=='D' else 'old']
    return {sha(raw),sha(raw.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n'))}
def replay_repeat(t,arch,reviews):
    assert arch=='ARM64'
    original=replay_module.CASES
    cases=tuple(c for c in original if c[0]==TARGET)
    assert len(cases)==1
    try:
        replay_module.CASES=cases
        return replay(t,arch,lambda r,w:16,576,reviews)
    finally:replay_module.CASES=original
def retained(root,cur,source):
    summary={'batch':0,'signature':0,'architectures':{}}
    for arch in ('x64','ARM64'):
        f=root/('b6-'+arch);prior=root/('prior-'+arch)
        q=load(f/'full.json');builds=q['builds'];assert q['source']==source and q['architecture']==arch and q['status']=='REVIEW'
        assert set(builds)==set('ACD')
        compact.same(builds['C']['compiler'],builds['D']['compiler'],'Release')
        assert builds['C']['project_sha256']==builds['D']['project_sha256']
        for label in 'ACD':
            assert builds[label]['source_sha256'] in expected_sources(cur,label)
            assert builds[label]['toolset']['PlatformToolset']==('v143' if arch=='x64' and label=='A' else 'v145')
            assert builds[label]['compiler']['mode']==('20' if label=='A' else '23')
        truth=schedule(arch).checked_prior(prior,arch)
        lane={};summary['architectures'][arch]=lane
        for pair in PAIRS:
            folder=f/pair;historical(folder,prior,builds,pair)
            sig={}
            for kind in ('single','grouped'):
                s=load(folder/'signature'/kind/'timing.json')
                s=stable.sized(lambda:iso.replay_report(s,'external',pair),kind)
                assert s['status']=='PASS' and list(s['harnesses'].values())==[builds[label]['sha256'] for label in pair]
                summary['signature']+=s['invocations'];sig[kind]=s['candidate_over_reference']
            lane[pair]={'signature':sig}
            if arch=='x64':
                assert q['pairs'][pair]['batch']=='MISSING' and not (folder/'timing-control.json').exists()
                lane[pair]['batch']='MISSING'
            else:
                t=load(folder/'timing-control.json')
                assert t['prior_report_sha256']==sha((prior/'timing-control.json').read_bytes())
                assert list(t['harnesses'].values())==[builds[label]['sha256'] for label in pair]
                v=replay(t,arch,lambda r,w:armtiming.subruns(arch,r,w),1584,{TARGET})
                for k in truth['cases']:
                    for field in ('inputs','files'):assert v['cases'][k][field]==truth['cases'][k][field]
                summary['batch']+=v['invocations']
                lane[pair]['batch']='REVIEW_CONTROL_BIAS'
                lane[pair]['review']={k:v['cases'][TARGET][k] for k in ('candidate_over_reference','median_block_ratio','same_binary_median_spread')}
    assert summary['batch']==3168 and summary['signature']==2704
    return summary
def cross(root,out):
    out.parent.mkdir(parents=True,exist_ok=True)
    cur=Path(__file__).resolve().parents[1]
    source=gate(cur/'_integration_base',cur/'_cpp20',cur)
    pinned=load(root/'compact-cross'/'comparison.json')
    assert pinned['status']=='PASS' and pinned['source']==source and not pinned['errors']
    result={'status':'REVIEW','source':source,'architectures':{},'errors':[],'fresh_batch':0,'fresh_signature':0}
    result['retained']=retained(root,cur,source)
    for arch in ('x64','ARM64'):
        try:
            f=root/arch;q=load(f/'full.json');prior=root/('prior-'+arch);oracle=schedule(arch)
            truth=oracle.checked_prior(prior,arch)
            assert q['source']==source and q['architecture']==arch
            old=load(root/('compact-'+arch)/'integration.json')
            assert old['source']==source and old['status']=='PASS' and old['size']=={'reference':CAPS[arch],'candidate':CAPS[arch]}
            builds=q['builds'];assert set(builds)==set('ACD')
            compact.same(builds['C']['compiler'],builds['D']['compiler'],'Release')
            assert builds['C']['project_sha256']==builds['D']['project_sha256']
            for label in 'ACD':
                assert builds[label]['source_sha256'] in expected_sources(cur,label)
                assert builds[label]['toolset']['PlatformToolset']==('v143' if arch=='x64' and label=='A' else 'v145')
                assert builds[label]['compiler']['mode']==('20' if label=='A' else '23')
            lane={};result['architectures'][arch]=lane
            for pair in PAIRS:
                try:
                    folder=f/pair
                    historical(folder,prior,builds,pair)
                    t=load(folder/'timing-control.json')
                    assert t['prior_report_sha256']==sha((prior/'timing-control.json').read_bytes())
                    assert list(t['harnesses'].values())==[builds[label]['sha256'] for label in pair]
                    assert t['comparison']==pair
                    reviews={k for k,v in t['cases'].items() if v['status']!='PASS'}
                    v=replay(t,arch,lambda r,w:oracle.subruns(arch,r,w),oracle.INVOCATIONS[arch],reviews) if arch=='x64' else replay_repeat(t,arch,reviews)
                    for k in v['cases']:
                        for field in ('inputs','files'):assert v['cases'][k][field]==truth['cases'][k][field]
                    result['fresh_batch']+=v['invocations']
                    sig={}
                    aff=load(folder/'affinity.json')
                    assert aff['original_mask']>0 and aff['original_mask'] & aff['system_mask']==aff['original_mask']
                    assert aff['selected_mask']==aff['original_mask'] & -aff['original_mask']
                    for kind in ('single','grouped'):
                        s=load(folder/'signature'/kind/'timing.json')
                        s=stable.sized(lambda:iso.replay_report(s,'external',pair),kind)
                        assert list(s['harnesses'].values())==[builds[label]['sha256'] for label in pair]
                        sig[kind]={k:s[k] for k in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread','invocations')}
                        result['fresh_signature']+=s['invocations']
                    lane[pair]={'historical':7,'repair':33,'batch':v['status'],'signature':sig,'cases':{k:{x:c[x] for x in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread')} for k,c in v['cases'].items()}}
                    assert v['status']=='PASS' and all(s['status']=='PASS' for s in sig.values())
                    assert q['pairs'][pair]=={'batch':'PASS','signature':{k:'PASS' for k in sig}}
                except Exception:result['errors'].append(arch+' '+pair+' '+traceback.format_exc())
            assert q['status']=='PASS' and not q['errors']
        except Exception:result['errors'].append(arch+' '+traceback.format_exc())
    if result['fresh_batch']!=6480 or result['fresh_signature']!=2704:result['errors'].append('fresh counts incomplete')
    result['status']='PASS' if not result['errors'] else 'REVIEW'
    save(out,result);print('Cache full regression cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS'
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser()
        for k in ('base','old','out','prior'):p.add_argument('--'+k,type=Path,required=True)
        p.add_argument('--arch',choices=('x64','ARM64'),required=True)
        native(p.parse_args())
