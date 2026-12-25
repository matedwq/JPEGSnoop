#!/usr/bin/env python3
"""Fixed three-binary diagnosis, not a new selection or release gate."""
import argparse, itertools, json, math, os, shutil, statistics, subprocess, tempfile
from pathlib import Path
import P6NativeProductPgo as p6
from P7ProductBatch import info, manifest, save
from N02StableComparison import IDENTITIES, PRODUCER, selected_name, verify_binding

ROOT=Path(__file__).resolve().parents[1]
PREVIOUS='8ff97f0f1659b5a00e495340574a3e49cbd99631'
ROLES=('stable','ltcg','pgo')
PLAN=tuple(p+p[::-1] for p in itertools.permutations(ROLES))
WARMUP=PLAN[0]
MODES=(('jpeg-128','jpeg',128,False),('mixed-repair-4','mixed',4,True))
JPEG_COUNT=1024
MIXED_COUNT=64
MIN_MEDIAN=8.0
LIMIT=1.05
def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def revision():return subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
def scope():
    changes=set(subprocess.check_output(['git','diff','--name-only',PREVIOUS,'HEAD'],cwd=ROOT,text=True).splitlines())
    assert changes=={'tests/N02PerformanceIsolation.py','.github/workflows/n02-performance-isolation.yml','docs/N0_2_VALIDATION_CONTRACT.md'},changes
    subprocess.run(['git','diff','--exit-code','HEAD','--'],cwd=ROOT,check=True)
def binding(root,arch):
    r=load(root/'profile-report.json');s=load(root/'selection.json')
    assert r['commit']==s['commit']==PRODUCER and r['arch']==s['arch']==arch
    assert r['status']=='PASS_EXPERIMENT' and not r['release_ready'] and r['clean_source_build']
    assert r['decision']=='RETAIN_LTCG_OR_REVIEW' and not r['performance_pass'] and r['size_pass']
    assert all(r[k]==v for k,v in p6.optimization_verdict(r).items())
    assert info(root/'profile-report.json')==s['profile_report']
    assert info(root/'selection.json')['sha256']==IDENTITIES[arch]['selection']
    assert s['mode']=='LTCG' and s['profile_role']=='reference'
    assert s['exe']==r['executables']['reference']==IDENTITIES[arch]['candidate']
    from P7OrdinaryProductUi import verify_version
    import struct
    result={}
    for role in ROLES:
        exe=root/(role+'.exe')
        expected=IDENTITIES[arch]['reference'] if role=='stable' else r['executables']['reference' if role=='ltcg' else 'optimized']
        assert info(exe)==expected
        raw=exe.read_bytes();pe=struct.unpack_from('<I',raw,60)[0]
        assert raw[:2]==b'MZ' and raw[pe:pe+4]==b'PE\0\0' and struct.unpack_from('<H',raw,pe+4)[0]=={'x64':0x8664,'ARM64':0xaa64}[arch]
        verify_version(exe,'1.8.6.9' if role=='stable' else '1.8.6.9.1')
        result[role]=expected
    assert result['ltcg']!=result['pgo']
    return result
def prepare(out,assets,arch):
    out.mkdir(parents=True,exist_ok=False);root=out/'binding';root.mkdir()
    files={'stable.exe':assets/'stable'/f'JPEGsnoop-1.8.6.9-{arch}.exe',
           'ltcg.exe':assets/'selected'/selected_name(arch),
           'pgo.exe':assets/'profile/optimized/JPEGsnoop.exe',
           'profile-report.json':assets/'profile/report.json',
           'selection.json':assets/'selected/candidate-selection.json',
           'controller.exe':assets/'controller/NativeUiDesktopRunner.exe'}
    for name,path in files.items():shutil.copyfile(path,root/name)
    assert info(assets/'profile/reference/JPEGsnoop.exe')==info(root/'ltcg.exe')
    return binding(root,arch)
def analyze(blocks):
    assert len(blocks)==len(PLAN)
    samples={r:[] for r in ROLES}; spreads={r:[] for r in ROLES}; ratios={r:[] for r in ROLES[1:]}
    for expected,rows in zip(PLAN,blocks,strict=True):
        assert tuple(r['role'] for r in rows)==expected
        times={r:[v['seconds'] for v in rows if v['role']==r] for r in ROLES}
        for r,values in times.items():
            assert len(values)==2 and all(math.isfinite(v) and v>0 for v in values)
            samples[r].extend(values);spreads[r].append(max(values)/min(values))
        for r in ROLES[1:]:ratios[r].append(sum(times[r])/sum(times['stable']))
    medians={r:statistics.median(v) for r,v in samples.items()}
    control={r:statistics.median(v) for r,v in spreads.items()}
    eligible=medians['stable']>=MIN_MEDIAN
    cases={}
    for role in ROLES[1:]:
        ratio=medians[role]/medians['stable'];pair=statistics.median(ratios[role])
        control_pass=max(control['stable'],control[role])<=LIMIT
        speed_pass=max(ratio,pair)<=LIMIT
        status='PASS' if eligible and control_pass and speed_pass else (
            'INELIGIBLE_DURATION' if not eligible else 'REVIEW_CONTROL_BIAS' if not control_pass else 'REVIEW_SLOWDOWN')
        cases[role]={'status':status,'median_ratio':ratio,'median_block_ratio':pair,'slowdown_gate_pass':speed_pass,
                     'control_gate_pass':control_pass,'block_ratios':ratios[role]}
    return {'stable_duration_eligible':eligible,'medians':medians,'same_binary_median_spread':control,'comparisons':cases}
def collect(out,assets,arch):
    assert os.name=='nt' and os.environ.get('RUNNER_ARCH','').upper()==arch.upper()
    scope();images=prepare(out,assets,arch)
    fixture=p6.fixtures(out/'inputs',p6.HOLD_SEED,jpeg_count=JPEG_COUNT,mixed_count=MIXED_COUNT)
    r={'status':'RUNNING','release_ready':False,'commit':revision(),'producer':PRODUCER,'arch':arch,
       'binaries':images,'fixture':fixture,'plan':[list(x) for x in PLAN],'cases':{}}
    save(out/'report.json',r)
    for name,kind,workers,repair in MODES:
        c={'warmup':[],'blocks':[],'baseline':{},'invocations':0};r['cases'][name]=c
        for role in ROLES:
            obs=p6.invoke(out/'binding/controller.exe',out/'binding'/(role+'.exe'),out/'inputs'/kind,
                          fixture[kind],out/'owned-work',out/'holdout'/name/role,workers,repair)
            c['baseline'][role]=p6.comparable(obs)
        assert c['baseline']['stable']==c['baseline']['ltcg']==c['baseline']['pgo'],('heldout behavior',name)
        for block,order in enumerate((WARMUP,)+PLAN,-1):
            rows=[]
            for position,role in enumerate(order):
                folder=out/'timing'/name/f'b{block}-p{position}'
                obs=p6.invoke(out/'binding/controller.exe',out/'binding'/(role+'.exe'),out/'inputs'/kind,
                              fixture[kind],out/'owned-work',folder,workers,repair)
                assert p6.comparable(obs)==c['baseline'][role]
                rows.append({'role':role,'position':position,'relative':folder.relative_to(out).as_posix(),
                             'observation':info(folder/'observation.json'),**obs['measurement']})
                c['invocations']+=1
            if block<0:c['warmup']=rows
            else:c['blocks'].append(rows)
            save(out/'report.json',r)
            print('Long three-product trial',arch,name,block,flush=True)
        c['analysis']=analyze(c['blocks']);save(out/'report.json',r)
        print(json.dumps({'mode':name,**c['analysis']}),flush=True)
    r['status']='DIAGNOSTIC_COMPLETE_NOT_QUALIFICATION';save(out/'report.json',r)
    print(json.dumps(replay(out,arch)),flush=True)
def replay(out,arch):
    scope();r=load(out/'report.json')
    assert r['status']=='DIAGNOSTIC_COMPLETE_NOT_QUALIFICATION' and not r['release_ready']
    assert r['commit']==revision() and r['producer']==PRODUCER and r['arch']==arch
    assert r['binaries']==binding(out/'binding',arch) and r['plan']==[list(x) for x in PLAN]
    with tempfile.TemporaryDirectory() as tmp:
        expected=p6.fixtures(Path(tmp)/'inputs',p6.HOLD_SEED,jpeg_count=JPEG_COUNT,mixed_count=MIXED_COUNT)
    assert r['fixture']==expected and set(r['cases'])=={m[0] for m in MODES}
    def observe(folder,role,kind,workers,repair):
        obs=load(folder/'observation.json')
        assert obs['status']=='PASS' and obs['exit_code']==0 and obs['ordinary_gui_route'] and not obs['instrumented_training']
        assert obs['exe']==r['binaries'][role] and obs['source']==expected[kind]['inputs']
        assert obs['workers']==workers and obs['repair']==repair and obs['dpi']==96
        assert obs['profile_restored'] and obs['default_directory_restored']
        assert 0<=obs['setup_closed_seconds']<=obs['start_observed_seconds']<30
        assert obs['completion_limit_seconds']==p6.PRODUCT_COMPLETION_SECONDS
        m=obs['measurement']
        assert 0<m['seconds']<p6.PRODUCT_COMPLETION_SECONDS and m['samples']>0 and m['poll_seconds']==.01
        assert 0<m['peak_private_bytes']<=p6.LIMIT and 0<=m['peak_pagefile_bytes']<=p6.LIMIT and m['cpu_seconds']>=0
        assert obs['logs']==manifest(folder/'reports')
        p6.desktop_facts(folder.with_suffix('.desktop.jsonl'))
        return obs
    results={}
    for name,kind,workers,repair in MODES:
        c=r['cases'][name]
        for role in ROLES:
            obs=observe(out/'holdout'/name/role,role,kind,workers,repair)
            assert p6.comparable(obs)==c['baseline'][role]
        assert c['baseline']['stable']==c['baseline']['ltcg']==c['baseline']['pgo']
        assert c['invocations']==6*(len(PLAN)+1)
        for block,(order,rows) in enumerate(zip((WARMUP,)+PLAN,[c['warmup']]+c['blocks'],strict=True),-1):
            assert tuple(row['role'] for row in rows)==order
            for position,row in enumerate(rows):
                folder=out/row['relative']
                assert row['position']==position and folder==out/'timing'/name/f'b{block}-p{position}'
                assert info(folder/'observation.json')==row['observation']
                obs=observe(folder,row['role'],kind,workers,repair)
                assert p6.comparable(obs)==c['baseline'][row['role']]
                assert obs['measurement']=={k:row[k] for k in obs['measurement']}
        assert analyze(c['blocks'])==c['analysis'];results[name]=c['analysis']
    return {'status':'PASS_THREE_PRODUCT_DIAGNOSTIC_REPLAY','arch':arch,'binaries':r['binaries'],
            'results':results,'release_ready':False,'selection_changed':False}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('collect','replay'))
    p.add_argument('--arch',choices=('x64','ARM64'),required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--assets',type=Path);a=p.parse_args()
    if a.mode=='collect':collect(a.out.resolve(),a.assets.resolve(),a.arch)
    else:print(json.dumps(replay(a.out.resolve(),a.arch)))
