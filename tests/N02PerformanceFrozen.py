#!/usr/bin/env python3
"""Fixed, byte-pinned corpus and balanced longer observations of three products.
Prior timing receipts remain historical, not promoted to qualification.
"""
import argparse, collections, hashlib, json, math, os, shutil, subprocess
from pathlib import Path
import P6NativeProductPgo as p6
import N02PerformanceIsolation as old
import N02StableComparison as direct
from P7ProductBatch import info, manifest, save

ROOT=Path(__file__).resolve().parents[1]
PARENT='4596b23b74dd26683498a0ce6e747c31469b66a9'
REPEATS={'jpeg-128':4,'mixed-repair-4':6}
FORMATS=('JPEG','PNG','WEBP','TIFF','GIF','BMP','PSD','PSB')
def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def rev():return subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
def scope():
    changed=set(subprocess.check_output(['git','diff','--name-only',PARENT,'HEAD'],cwd=ROOT,text=True).splitlines())
    assert changed=={'tests/N02PerformanceFrozen.py','.github/workflows/n02-performance-frozen.yml','docs/N0_2_VALIDATION_CONTRACT.md'},changed
    subprocess.run(['git','diff','--exit-code','HEAD','--'],cwd=ROOT,check=True)
def validate_fixture(fixture,jpeg_count,mixed_count,root=None):
    assert set(fixture)=={'jpeg','mixed'}
    for kind,count,formats in [('jpeg',jpeg_count,('JPEG',)),('mixed',mixed_count,FORMATS)]:
        f=fixture[kind];streams=f['streams']
        expected=[(f'{i:03}-{encoding.lower()}.bin',encoding) for i in range(count) for encoding in formats]
        assert [(r['input'],r['format']) for r in streams]==expected
        assert f['positive_inputs']==len(expected) and f['input_count']==len(expected)+1
        assert set(f['inputs'])=={name for name,_ in expected}|{'empty.bin','no-signature.bin'}
        for name,raw in [('empty.bin',b''),('no-signature.bin',b'\x35'*8192)]:
            assert f['inputs'][name]=={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
        for row in streams:
            assert 2048<=row['bytes']<8*1024**2
            assert len(row['sha256'])==64
            assert f['inputs'][row['input']]['bytes']==13+2*row['bytes']
            if root is not None:
                raw=(root/kind/row['input']).read_bytes();n=row['bytes']
                assert raw[:8]==b'P6PREFIX' and raw[8+n:13+n]==b'P6GAP'
                payload=raw[8:8+n];assert payload==raw[13+n:]
                assert hashlib.sha256(payload).hexdigest()==row['sha256']
        if root is not None:assert manifest(root/kind)==f['inputs']
    return fixture
def freeze(root):
    scope()
    f=p6.fixtures(root,p6.HOLD_SEED,jpeg_count=old.JPEG_COUNT,mixed_count=old.MIXED_COUNT)
    validate_fixture(f,old.JPEG_COUNT,old.MIXED_COUNT,root)
    print(json.dumps({'status':'PASS_FROZEN_INPUT_BYTES','manifest':info(root/'fixtures.json'),'files':sum(len(x['inputs']) for x in f.values())}))
def frozen(root):
    f=load(root/'fixtures.json')
    return validate_fixture(f,old.JPEG_COUNT,old.MIXED_COUNT,root)
def observation(folder,exe,fixture,workers,repair):
    r=load(folder/'observation.json')
    assert r['status']=='PASS' and r['exit_code']==0 and r['ordinary_gui_route'] and not r['instrumented_training']
    assert r['exe']==exe and r['source']==fixture['inputs'] and r['workers']==workers and r['repair']==repair and r['dpi']==96
    assert r['profile_restored'] and r['default_directory_restored'] and r['completion_limit_seconds']==p6.PRODUCT_COMPLETION_SECONDS
    assert 0<=r['setup_closed_seconds']<=r['start_observed_seconds']<30
    m=r['measurement']
    assert 0<m['seconds']<p6.PRODUCT_COMPLETION_SECONDS and m['samples']>0 and m['poll_seconds']==.01
    assert 0<m['peak_private_bytes']<=p6.LIMIT and 0<=m['peak_pagefile_bytes']<=p6.LIMIT and m['cpu_seconds']>=0
    assert all(math.isfinite(v) for k,v in m.items() if type(v) in (float,int))
    assert r['logs']==manifest(folder/'reports')
    assert not (folder/'stdout.log').read_bytes() and not (folder/'stderr.log').read_bytes()
    p6.desktop_facts(folder.with_suffix('.desktop.jsonl'))
    from NativeApplicationValidation import public_summary
    assert r['summary']==public_summary((folder/'complete-log.txt').read_text(encoding='utf-8'))
    exports=collections.Counter((v['bytes'],v['sha256']) for v in r['exports'].values())
    for stream in fixture['streams']:assert exports[(stream['bytes'],stream['sha256'])]>=2
    return r
def collected(out,assets,corpus,arch):
    assert os.name=='nt' and os.environ.get('RUNNER_ARCH','').upper()==arch.upper()
    scope();f=frozen(corpus);images=old.prepare(out,assets,arch)
    r={'status':'RUNNING','release_ready':False,'commit':rev(),'producer':old.PRODUCER,'arch':arch,
       'binaries':images,'fixture':f,'fixture_manifest':info(corpus/'fixtures.json'),
       'plan':[list(x) for x in old.PLAN],'repeats':REPEATS,'cases':{}}
    save(out/'report.json',r)
    for name,kind,workers,repair in old.MODES:
        c={'warmup':[],'blocks':[],'baseline':{},'invocations':0};r['cases'][name]=c
        for role in old.ROLES:
            obs=p6.invoke(out/'binding/controller.exe',out/'binding'/(role+'.exe'),corpus/kind,
                          f[kind],out/'owned-work',out/'holdout'/name/role,workers,repair)
            c['baseline'][role]=p6.comparable(obs)
        assert c['baseline']['stable']==c['baseline']['ltcg']==c['baseline']['pgo']
        for block,order in enumerate((old.WARMUP,)+old.PLAN,-1):
            rows=[]
            for position,role in enumerate(order):
                observations=[]
                for n in range(REPEATS[name]):
                    folder=out/'timing'/name/f'b{block}-p{position}-s{n}'
                    obs=p6.invoke(out/'binding/controller.exe',out/'binding'/(role+'.exe'),corpus/kind,
                                  f[kind],out/'owned-work',folder,workers,repair)
                    assert p6.comparable(obs)==c['baseline'][role]
                    observations.append({'relative':folder.relative_to(out).as_posix(),
                                         'observation':info(folder/'observation.json'),**obs['measurement']})
                    c['invocations']+=1
                rows.append({'role':role,'position':position,'seconds':sum(v['seconds'] for v in observations),
                             'observations':observations})
            if block<0:c['warmup']=rows
            else:c['blocks'].append(rows)
            save(out/'report.json',r)
            print('Frozen fixed-repeat comparison',arch,name,block,flush=True)
        c['analysis']=old.analyze(c['blocks']);save(out/'report.json',r)
        print(json.dumps({'mode':name,**c['analysis']}),flush=True)
    assert frozen(corpus)==f and info(corpus/'fixtures.json')==r['fixture_manifest']
    r['status']='DIAGNOSTIC_COMPLETE_NOT_QUALIFICATION';save(out/'report.json',r)
    print(json.dumps(replay(out,corpus,arch)),flush=True)
def replay(out,corpus,arch):
    scope();f=frozen(corpus);r=load(out/'report.json')
    assert r['status']=='DIAGNOSTIC_COMPLETE_NOT_QUALIFICATION' and not r['release_ready']
    assert r['commit']==rev() and r['producer']==old.PRODUCER and r['arch']==arch
    assert r['binaries']==old.binding(out/'binding',arch) and r['plan']==[list(x) for x in old.PLAN]
    assert r['fixture']==f and r['fixture_manifest']==info(corpus/'fixtures.json') and r['repeats']==REPEATS
    assert set(r['cases'])=={m[0] for m in old.MODES}
    results={}
    for name,kind,workers,repair in old.MODES:
        c=r['cases'][name]
        for role in old.ROLES:
            obs=observation(out/'holdout'/name/role,r['binaries'][role],f[kind],workers,repair)
            assert p6.comparable(obs)==c['baseline'][role]
        assert c['baseline']['stable']==c['baseline']['ltcg']==c['baseline']['pgo']
        assert c['invocations']==6*(len(old.PLAN)+1)*REPEATS[name]
        for block,(order,rows) in enumerate(zip((old.WARMUP,)+old.PLAN,[c['warmup']]+c['blocks'],strict=True),-1):
            assert tuple(v['role'] for v in rows)==order
            for pos,row in enumerate(rows):
                assert row['position']==pos and len(row['observations'])==REPEATS[name]
                assert row['seconds']==sum(v['seconds'] for v in row['observations'])
                for n,v in enumerate(row['observations']):
                    folder=out/v['relative'];assert folder==out/'timing'/name/f'b{block}-p{pos}-s{n}'
                    assert info(folder/'observation.json')==v['observation']
                    obs=observation(folder,r['binaries'][row['role']],f[kind],workers,repair)
                    assert p6.comparable(obs)==c['baseline'][row['role']]
                    assert obs['measurement']=={k:v[k] for k in obs['measurement']}
        results[name]=old.analyze(c['blocks']);assert results[name]==c['analysis']
    return {'status':'PASS_FROZEN_DIAGNOSTIC_REPLAY','arch':arch,'binaries':r['binaries'],'fixture_manifest':r['fixture_manifest'],
            'results':results,'release_ready':False,'selection_changed':False}
def prior(out,arch,kind):
    """Replay arithmetic/retained observations only: original input bytes not retained."""
    scope();r=load(out/'report.json')
    assert r['arch']==arch and not r['release_ready'] and r['producer']==old.PRODUCER
    if kind=='long':
        assert r['commit']==PARENT and r['status']=='DIAGNOSTIC_COMPLETE_NOT_QUALIFICATION'
        f=validate_fixture(r['fixture'],old.JPEG_COUNT,old.MIXED_COUNT)
        assert r['binaries']==old.binding(out/'binding',arch) and r['plan']==[list(x) for x in old.PLAN]
        modes=old.MODES;roles=old.ROLES;binaries=r['binaries'];plan=(old.WARMUP,)+old.PLAN
    else:
        assert r['commit']==old.PREVIOUS and r['status']=='BLOCKED_DIRECT_STABLE_TIMING'
        assert r['producer_run']==direct.RUN and r['stable_commit']==direct.STABLE
        assert r['binding']==direct.verify_binding(out/'binding',arch)
        f=validate_fixture(r['fixture'],128,4)
        modes=direct.TIMING_MODES;roles=p6.ROLES
        binaries={'reference':direct.IDENTITIES[arch]['reference'],'optimized':direct.IDENTITIES[arch]['candidate']}
        plan=tuple(p6.ordered(i) for i in range(-1,p6.BLOCKS))
    results={}
    assert set(r['cases'])=={m[0] for m in modes}
    for name,corpus,workers,repair in modes:
        c=r['cases'][name]
        for role in roles:
            obs=observation(out/'holdout'/name/role,binaries[role],f[corpus],workers,repair)
            assert p6.comparable(obs)==c['baseline'][role]
        assert all(c['baseline'][role]==c['baseline'][roles[0]] for role in roles)
        count=0
        for block,(order,rows) in enumerate(zip(plan,[c['warmup']]+c['blocks'],strict=True),-1):
            assert tuple(row['role'] for row in rows)==order
            for pos,row in enumerate(rows):
                assert row['position']==pos
                items=[row] if kind=='long' else row['observations']
                assert len(items)==(1 if kind=='long' else p6.REPEATS)
                assert row['seconds']==sum(v['seconds'] for v in items)
                for n,v in enumerate(items):
                    folder=out/v['relative']
                    assert folder==out/'timing'/name/(f'b{block}-p{pos}' if kind=='long' else f'b{block}-p{pos}-s{n}')
                    assert info(folder/'observation.json')==v['observation']
                    obs=observation(folder,binaries[row['role']],f[corpus],workers,repair)
                    assert p6.comparable(obs)==c['baseline'][row['role']]
                    assert obs['measurement']=={k:v[k] for k in obs['measurement']}
                    count+=1
        assert count==c['invocations']
        actual=old.analyze(c['blocks']) if kind=='long' else p6.analyze(c['blocks'])
        if kind=='long':assert actual==c['analysis'] and not actual['stable_duration_eligible']
        else:assert all(c[k]==v for k,v in actual.items())
        results[name]=actual
    return {'status':'PASS_RETAINED_TIMING_ARITHMETIC_AND_OBSERVATION_AUDIT_ONLY','arch':arch,'prior_kind':kind,
            'original_input_bytes_verified':False,'original_verdict_preserved':True,'results':results,'release_ready':False}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('freeze','collect','replay','prior'))
    p.add_argument('--out',type=Path,required=True);p.add_argument('--arch',choices=('x64','ARM64'))
    p.add_argument('--corpus',type=Path);p.add_argument('--assets',type=Path);p.add_argument('--prior-kind',choices=('long','short'));a=p.parse_args()
    if a.mode=='freeze':freeze(a.out.resolve())
    elif a.mode=='collect':collected(a.out.resolve(),a.assets.resolve(),a.corpus.resolve(),a.arch)
    elif a.mode=='replay':print(json.dumps(replay(a.out.resolve(),a.corpus.resolve(),a.arch)))
    else:print(json.dumps(prior(a.out.resolve(),a.arch,a.prior_kind)))
