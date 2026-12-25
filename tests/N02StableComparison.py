#!/usr/bin/env python3
"""Direct published Stable 1.8.6.9 versus the exact previously selected RC EXEs.
Retains the 49-case historical corpus and strict functional/pixel/source oracle.
A separate fixed ordinary GUI timing trial uses the existing P6 analysis.
No rebuild of the selected products, no publication.
"""
import argparse, collections, json, os, shutil, subprocess, tempfile
from pathlib import Path
import P7ThreeWayProduct as three
import P7ProductBatch as batch
import P7HistoricalContracts as contracts
import P6NativeProductPgo as timing

ROOT=Path(__file__).resolve().parents[1]
PRODUCER='d06e3a6039c9fdce2895457e8292f2cb11f2c98d'
RUN='51798518529'
STABLE='096c322f3175d8be074957f931da4e60eca3453f'
ARCHES=('x64','ARM64')
ROLES=('reference','candidate')
IDENTITIES={
 'x64':{'reference':{'bytes':2323968,'sha256':'816d3f9f352039e3361ce2d4e2d247b08f03bbad04dbb5036dc1dd5f3674837a'},
        'candidate':{'bytes':2452480,'sha256':'565b2f1f9f6519796990c2cf4b35a981325d6d94c4350c8cc232d2e65c0e34f7'},
        'selection':'eba9e2e9beb92639a5e28c0685377ac46459b91b2b62c5c1b97563e457dd2aeb'},
 'ARM64':{'reference':{'bytes':2534912,'sha256':'60d078b38364e327c5a8f6c1db71a4136b110b1daa1ee6077c779583caf56bb4'},
          'candidate':{'bytes':2539008,'sha256':'12d281779a4a9ecf69ce922a450c5cdccd61ea0b450a54ca075408f6f4464b8e'},
          'selection':'95c1ed9372241587cf5fb1251b12d7eeaff7469ef8216fb5a65e906a8b63e2c6'}}
TIMING_MODES=tuple(m for m in timing.MODES if m[0] in ('jpeg-128','mixed-repair-4'))
def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def save(path,value):batch.save(path,value)
def revision():return subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
def source_scope():
    # Only the newly added test workflow and diagnostics are permitted since the
    # producer. Even existing test controllers and historical oracles stay fixed.
    changes=set(subprocess.check_output(['git','diff','--name-only',PRODUCER,'HEAD'],cwd=ROOT,text=True).splitlines())
    assert changes=={'tests/N02StableComparison.py','tests/N02StopDiagnosis.py',
        '.github/workflows/n02-rc-stable-comparison.yml','docs/N0_2_VALIDATION_CONTRACT.md'},changes
    subprocess.run(['git','diff','--exit-code','HEAD','--'],cwd=ROOT,check=True)
def selected_name(arch):return 'JPEGsnoop-1.8.6.9.1-'+('AMD64' if arch=='x64' else arch)+'.exe'
def verify_binding(root,arch):
    wanted=IDENTITIES[arch]
    sel=load(root/'candidate-selection.json')
    assert batch.info(root/'candidate-selection.json')['sha256']==wanted['selection']
    assert sel['commit']==PRODUCER and sel['arch']==arch and sel['version']=='1.8.6.9.1'
    assert sel['filename']==selected_name(arch) and sel['mode']=='LTCG'
    assert sel['status']=='SELECTED_PENDING_FINAL_QUALIFICATION' and not sel['release_ready']
    assert sel['exe']==wanted['candidate']
    for role in ROLES:
        assert batch.info(root/(role+'.exe'))==wanted[role]
    from P7OrdinaryProductUi import verify_version
    verify_version(root/'reference.exe','1.8.6.9')
    verify_version(root/'candidate.exe','1.8.6.9.1')
    p=load(root/'profile.json');u=load(root/'ui.json');f=load(root/'functional.json')
    assert p['status']=='PASS_PROFILE_SELECTION_REPLAY' and p['selection']==batch.info(root/'candidate-selection.json')
    assert p['commit']==u['commit']==f['commit']==PRODUCER
    assert p['arch']==u['arch']==arch and p['exe']==u['exe']==f['executables'][arch]==wanted['candidate']
    assert u['status']=='PASS_ORDINARY_UI_REPLAY_WITH_OWNER_SHELL_POLICY' and u['actual_dpi']==96
    assert u['counts']=={'scenarios':18,'states':272,'complete_pixel_pairs':268,'dynamic_composite_pairs':4}
    assert f['status']=='PASS_FULL_ORDINARY_FUNCTIONAL_CROSS_REPLAY' and f['cases_per_product']==49
    return {n:batch.info(root/n) for n in ('reference.exe','candidate.exe','candidate-selection.json',
        'profile.json','ui.json','functional.json','controller.exe')}
def bind(out,arch,assets):
    out.mkdir(parents=True,exist_ok=False)
    root=out/'binding';root.mkdir()
    files={'reference.exe':assets/'stable'/f'JPEGsnoop-1.8.6.9-{arch}.exe',
           'candidate.exe':assets/'selected'/selected_name(arch),
           'candidate-selection.json':assets/'selected'/'candidate-selection.json',
           'controller.exe':assets/'controller'/'NativeUiDesktopRunner.exe',
           'profile.json':assets/'profile'/(arch+'.json'),
           'ui.json':assets/'ui'/(arch+'.json'),
           'functional.json':assets/'functional'/'functional.json'}
    for name,path in files.items():shutil.copyfile(path,root/name)
    return verify_binding(root,arch)
def normalized(value):return json.loads(json.dumps(value))
def verify_observation(folder,case,arch,role,blobs):
    observed=load(folder/'observation.json')
    assert observed['status']=='PASS' and observed['exit_code']==0
    assert observed['exe']==IDENTITIES[arch][role] and observed['inputs']==case['inputs']
    assert observed['options']==normalized(three.DEFAULT_OPTIONS|case['options'])
    assert observed['profile_restored'] and observed['default_directory_restored']
    three.verify_completion(folder,observed,case)
    three.verify_diagnostics(folder,observed,case)
    batch.desktop_facts(batch.sidecar(folder,'.desktop.jsonl'))
    for entry in observed['logs'].values():three.bytes_for(blobs,entry)
    return observed
def verify_case(folder,case,arch,blobs):
    observations={}; inventories={}; truth={}; repeats={}
    for role in ROLES:
        path=folder/role
        obs=verify_observation(path,case,arch,role,blobs)
        observations[role]=obs
        value=three.inventory(obs,blobs);inventories[role]=value
        truth[role]=three.check_truth(case,value,obs,blobs,role='candidate',arch=arch)
        if case['kind']=='repair' and case['mode']=='standalone':
            repeated=verify_observation(folder/(role+'-repeat'),case,arch,role,blobs)
            assert repeated['outputs_before']==obs['exports'] and repeated['logs_before']==obs['logs']
            assert all(repeated['exports'].get(name)==entry for name,entry in obs['exports'].items())
            added={k:v for k,v in repeated['exports'].items() if k not in obs['exports']}
            assert len(added)==3 and collections.Counter((v['bytes'],v['sha256']) for v in added.values())==collections.Counter(
                (v['bytes'],v['sha256']) for v in obs['exports'].values())
            for v in repeated['exports'].values():three.bytes_for(blobs,v)
            repeats[role]=added
    a,b=(observations[role] for role in ROLES)
    delta=three.compare(inventories['reference'],inventories['candidate'])
    assert delta['status']=='PASS' and inventories['reference']==inventories['candidate'],delta
    assert a['logs']==b['logs'],'public per-input reports changed'
    diagnostics=contracts.compare_diagnostics(a['diagnostics'],b['diagnostics'],case['options']['workers'])
    if repeats:assert repeats['reference']==repeats['candidate'],'standalone repeat changed'
    return {'status':'PASS','inventories':inventories,'truth':truth,'diagnostics':diagnostics,
            'reports':a['logs'],'repeat_added':repeats,
            'observations':{r:batch.info(folder/r/'observation.json') for r in ROLES}}
def case_metadata(case):
    return normalized({k:v for k,v in case.items() if k!='source'})
def functional(out,arch,assets):
    source_scope();bound=bind(out,arch,assets)
    blobs=out/'blobs';blobs.mkdir();work=out/'owned-work'
    report={'status':'RUNNING','release_ready':False,'arch':arch,'commit':revision(),'producer':PRODUCER,
            'producer_run':RUN,'stable_commit':STABLE,'binding':bound,'cases':{}}
    save(out/'report.json',report)
    cases=three.fixtures(out/'inputs',False)
    for case in cases:
        label=case['label'];source=case['source'];inputs=batch.retain(source,blobs)
        state=case_metadata(case);state['inputs']=inputs
        folder=out/'observations'/label;folder.mkdir(parents=True)
        for role in ROLES:
            opts=case['options'];path=folder/role
            batch.invoke(out/'binding/controller.exe',out/'binding'/(role+'.exe'),source,work,path,blobs,
                         diagnostic_cohort=contracts.diagnostic_cohort(case),**opts)
            if case['kind']=='repair' and case['mode']=='standalone':
                batch.invoke(out/'binding/controller.exe',out/'binding'/(role+'.exe'),source,work,
                             folder/(role+'-repeat'),blobs,preserve_outputs=True,**opts)
            assert batch.manifest(source)==inputs
        state['result']=verify_case(folder,state,arch,blobs)
        report['cases'][label]=state;save(out/'report.json',report)
        print('Stable direct functional',arch,label,'PASS',flush=True)
    report['status']='PASS_DIRECT_STABLE_FUNCTIONAL';save(out/'report.json',report)
    print(json.dumps(replay_functional(out,arch)),flush=True)
def replay_functional(out,arch):
    source_scope()
    r=load(out/'report.json')
    assert r['status']=='PASS_DIRECT_STABLE_FUNCTIONAL' and not r['release_ready']
    assert r['producer']==PRODUCER and r['producer_run']==RUN and r['stable_commit']==STABLE
    assert r['arch']==arch and r['commit']==revision() and r['binding']==verify_binding(out/'binding',arch)
    with tempfile.TemporaryDirectory() as tmp:
        expected=three.fixtures(Path(tmp)/'inputs',False)
        assert set(r['cases'])=={c['label'] for c in expected} and len(expected)==49
        for case in expected:
            state=r['cases'][case['label']]
            assert state['inputs']==batch.manifest(case['source'])
            assert all(state[k]==v for k,v in case_metadata(case).items())
            assert state['result']==verify_case(out/'observations'/case['label'],state,arch,out/'blobs')
    for role,first,last in three.worker_pairs(r['cases']):
        if role!='candidate':continue
        for role in ROLES:
            a=r['cases'][first]['result']['inventories'][role];b=r['cases'][last]['result']['inventories'][role]
            assert a==b,(role,first,last)
    return {'status':'PASS_DIRECT_STABLE_FUNCTIONAL_REPLAY','arch':arch,'cases':49,'producer':PRODUCER,
            'candidate':IDENTITIES[arch]['candidate'],'reference':IDENTITIES[arch]['reference']}
def speed(out,arch,assets):
    source_scope();bound=bind(out,arch,assets)
    held=timing.fixtures(out/'inputs',timing.HOLD_SEED)
    report={'status':'RUNNING','release_ready':False,'arch':arch,'commit':revision(),'producer':PRODUCER,
            'producer_run':RUN,'stable_commit':STABLE,'binding':bound,'fixture':held,'cases':{}}
    save(out/'report.json',report)
    images={'reference':out/'binding/reference.exe','optimized':out/'binding/candidate.exe'}
    for name,corpus,workers,repair in TIMING_MODES:
        result={'warmup':[],'blocks':[],'baseline':{},'invocations':0}
        report['cases'][name]=result
        for role,exe in images.items():
            folder=out/'holdout'/name/role
            obs=timing.invoke(out/'binding/controller.exe',exe,out/'inputs'/corpus,held[corpus],
                              out/'owned-work',folder,workers,repair)
            result['baseline'][role]=timing.comparable(obs)
        assert result['baseline']['reference']==result['baseline']['optimized'],('holdout behavior',name)
        for block in range(-1,timing.BLOCKS):
            rows=[]
            for position,role in enumerate(timing.ordered(block)):
                observations=[]
                for sample in range(timing.REPEATS):
                    folder=out/'timing'/name/f'b{block}-p{position}-s{sample}'
                    obs=timing.invoke(out/'binding/controller.exe',images[role],out/'inputs'/corpus,
                                      held[corpus],out/'owned-work',folder,workers,repair)
                    assert timing.comparable(obs)==result['baseline'][role]
                    observations.append({'relative':folder.relative_to(out).as_posix(),
                        'observation':batch.info(folder/'observation.json'),**obs['measurement']})
                    result['invocations']+=1
                rows.append({'role':role,'position':position,'seconds':sum(v['seconds'] for v in observations),
                             'observations':observations})
            if block<0:result['warmup']=rows
            else:result['blocks'].append(rows)
            save(out/'report.json',report)
            print('Stable direct timing',arch,name,block,flush=True)
        result.update(timing.analyze(result['blocks']));save(out/'report.json',report)
        print(json.dumps({'case':name,**{k:result[k] for k in ('status','median_seconds','candidate_over_reference','median_block_ratio','same_binary_median_spread')}}),flush=True)
    report['status']='PASS_DIRECT_STABLE_TIMING' if all(v['status']=='PASS' for v in report['cases'].values()) else 'BLOCKED_DIRECT_STABLE_TIMING'
    save(out/'report.json',report)
    print(json.dumps(replay_speed(out,arch)),flush=True)
    assert report['status']=='PASS_DIRECT_STABLE_TIMING'
def replay_speed(out,arch):
    source_scope();r=load(out/'report.json')
    assert r['arch']==arch and r['commit']==revision() and r['producer']==PRODUCER and r['producer_run']==RUN
    assert r['stable_commit']==STABLE and r['binding']==verify_binding(out/'binding',arch) and not r['release_ready']
    with tempfile.TemporaryDirectory() as tmp:
        held=timing.fixtures(Path(tmp)/'inputs',timing.HOLD_SEED)
    assert r['fixture']==held and set(r['cases'])=={m[0] for m in TIMING_MODES}
    def observed(folder,role,corpus,workers,repair):
        obs=load(folder/'observation.json')
        assert obs['status']=='PASS' and obs['exit_code']==0 and obs['ordinary_gui_route'] and not obs['instrumented_training']
        assert obs['exe']==IDENTITIES[arch]['candidate' if role=='optimized' else 'reference']
        assert obs['source']==held[corpus]['inputs'] and obs['workers']==workers and obs['repair']==repair and obs['dpi']==96
        assert obs['profile_restored'] and obs['default_directory_restored']
        assert 0<=obs['setup_closed_seconds']<=obs['start_observed_seconds']<30
        assert obs['completion_limit_seconds']==timing.PRODUCT_COMPLETION_SECONDS
        m=obs['measurement']
        assert 0<m['seconds']<timing.PRODUCT_COMPLETION_SECONDS and m['samples']>0 and m['poll_seconds']==.01
        assert 0<m['peak_private_bytes']<=timing.LIMIT and 0<=m['peak_pagefile_bytes']<=timing.LIMIT and m['cpu_seconds']>=0
        assert obs['logs']==batch.manifest(folder/'reports')
        timing.desktop_facts(folder.with_suffix('.desktop.jsonl'))
        return obs
    statuses={}
    for name,corpus,workers,repair in TIMING_MODES:
        c=r['cases'][name]
        for role in timing.ROLES:
            obs=observed(out/'holdout'/name/role,role,corpus,workers,repair)
            assert timing.comparable(obs)==c['baseline'][role]
        assert c['baseline']['reference']==c['baseline']['optimized']
        assert c['invocations']==4*(timing.BLOCKS+1)*timing.REPEATS
        for block,rows in enumerate([c['warmup']]+c['blocks'],-1):
            assert tuple(v['role'] for v in rows)==timing.ordered(block)
            for position,row in enumerate(rows):
                assert row['position']==position and len(row['observations'])==timing.REPEATS
                assert row['seconds']==sum(v['seconds'] for v in row['observations'])
                for sample,v in enumerate(row['observations']):
                    folder=out/v['relative'];assert folder==out/'timing'/name/f'b{block}-p{position}-s{sample}'
                    assert batch.info(folder/'observation.json')==v['observation']
                    obs=observed(folder,row['role'],corpus,workers,repair)
                    assert timing.comparable(obs)==c['baseline'][row['role']]
                    assert obs['measurement']=={k:v[k] for k in obs['measurement']}
        actual=timing.analyze(c['blocks']);assert all(c[k]==v for k,v in actual.items())
        statuses[name]=actual
    passed=all(v['status']=='PASS' for v in statuses.values())
    assert r['status']==('PASS_DIRECT_STABLE_TIMING' if passed else 'BLOCKED_DIRECT_STABLE_TIMING')
    return {'status':r['status'],'arch':arch,'producer':PRODUCER,'cases':statuses,'release_ready':False}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('functional','timing','replay-functional','replay-timing'))
    p.add_argument('--arch',choices=ARCHES,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--assets',type=Path);a=p.parse_args()
    out=a.out.resolve()
    if a.mode=='functional':functional(out,a.arch,a.assets.resolve())
    elif a.mode=='timing':speed(out,a.arch,a.assets.resolve())
    elif a.mode=='replay-functional':print(json.dumps(replay_functional(out,a.arch)))
    else:
        result=replay_speed(out,a.arch);print(json.dumps(result));assert result['status']=='PASS_DIRECT_STABLE_TIMING'
