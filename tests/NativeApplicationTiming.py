"""Native application migration: balanced timing against the actual frozen Batch.

The historical timing oracle is left unchanged. This runner reuses its exact
corpus/modes and control threshold, with explicit reference/candidate roles.
"""
import argparse
import json
import math
from pathlib import Path
import platform
import re
import shutil
import statistics
import time
from P12HistoricalBaseline import input_manifest,sha
from P12HistoricalVideoPerformance import photo_fixture,photo_outputs
from P12HistoricalRepair import difference
import WindowsNativeBatchRegression as native

ROLES=('reference','candidate')
BLOCKS=8
LIMIT=768*1024*1024
MODES=((False,1),(False,4),(False,16),(True,4))
CASES=tuple((f'repair{int(repair)}-w{workers}-{size}-input',repair,workers,size)
            for repair,workers in MODES for size in (24,96))


def plan(index):
    a,b=ROLES if index%2==0 else ROLES[::-1]
    return (a,b,b,a)


def analyze(blocks):
    assert len(blocks)==BLOCKS
    med=statistics.median
    samples={v:[] for v in ROLES}
    controls={v:[] for v in ROLES}
    ratios=[]
    for i,block in enumerate(blocks):
        assert [r['role'] for r in block]==list(plan(i))
        vals={v:[r['seconds'] for r in block if r['role']==v] for v in ROLES}
        for v,rows in vals.items():
            assert len(rows)==2 and min(rows)>0 and all(math.isfinite(x) for x in rows)
            samples[v].extend(rows)
            controls[v].append(rows[1]/rows[0])
        ratios.append(sum(vals[ROLES[1]])/sum(vals[ROLES[0]]))
    medians={v:med(x) for v,x in samples.items()}
    ratio=medians[ROLES[1]]/medians[ROLES[0]]
    pair=med(ratios)
    # Two independently measured repeats of each binary per block. A
    # direction-independent spread prevents opposing drift hiding noise.
    spread={v:med([max(r,1/r) for r in rows]) for v,rows in controls.items()}
    drift={v:med(rows) for v,rows in controls.items()}
    control_bad=max(spread.values())>1.05
    slowdown=max(ratio,pair)>1.05
    status='REVIEW_CONTROL_BIAS' if control_bad else 'REVIEW_SLOWDOWN' if slowdown else 'PASS'
    return {'status':status,'slowdown_gate_pass':not slowdown,'control_gate_pass':not control_bad,
            'median_seconds':medians,'candidate_over_reference':ratio,'median_block_ratio':pair,
            'block_ratios':ratios,'same_binary_second_over_first':controls,
            'same_binary_median_drift':drift,'same_binary_median_spread':spread}


def preflight():
    def make(a,b,unstable=False):
        result=[]
        for i in range(BLOCKS):
            count={v:0 for v in ROLES}
            rows=[]
            for v in plan(i):
                t=a if v==ROLES[0] else b
                if unstable and count[v]:t*=1.2
                count[v]+=1
                rows.append({'role':v,'seconds':t})
            result.append(rows)
        return result
    assert analyze(make(1,1.02))['status']=='PASS'
    assert analyze(make(1,1.10))['status']=='REVIEW_SLOWDOWN'
    assert analyze(make(1,1.02,True))['status']=='REVIEW_CONTROL_BIAS'
    r=analyze(make(1,1.1,True))
    assert not r['control_gate_pass'] and not r['slowdown_gate_pass']
    assert len(CASES)==8 and len({x[0] for x in CASES})==8
    print('Balanced timing control oracle PASS (all modes, slowdown and noisy-control negatives)')


def fixture(root):
    original=root/'short'
    expected=photo_fixture(original)
    long=root/'long';long.mkdir()
    expanded={}
    for i in range(4):
        for name,row in expected.items():
            target=f'block{i}-{name}'
            shutil.copyfile(original/name,long/target)
            expanded[target]=row
    assert len(expanded)==96
    return original,expected,long,expanded


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('reference-exe','candidate-exe','root','report','ownership-report'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args();root=a.root.resolve();root.mkdir(parents=True,exist_ok=False)
    a.report.parent.mkdir(parents=True,exist_ok=True)
    tools=dict(zip(ROLES,(a.reference_exe.resolve(),a.candidate_exe.resolve())))
    ownership=json.loads(a.ownership_report.read_text(encoding='utf-8'))
    assert ownership['status']=='PASS', 'Behavior must qualify before timing'
    qualified=ownership['native_windows']
    assert qualified['reference']['pin']=='a3b71686340c479512bf4e1a47ba5fc873fcc6d7'
    assert qualified['reference']['exe']['sha256']==sha(tools['reference'].read_bytes())
    assert qualified['binary']['sha256']==sha(tools['candidate'].read_bytes())
    assert qualified['binary']['architecture']==a.arch
    short,se,long,le=fixture(root)
    result={'status':'RUNNING','architecture':a.arch,'host':platform.platform(),
            'harnesses':{v:sha(exe.read_bytes()) for v,exe in tools.items()},
            'reference_pin':'a3b71686340c479512bf4e1a47ba5fc873fcc6d7',
            'ownership_report_sha256':sha(a.ownership_report.read_bytes()),
            'methodology_sha256':sha((Path(__file__).with_name('P12HistoricalTimingControl.py')).read_bytes()),
            'scope':'Actual full Batch process including ordinary candidate CRT shutdown; eight balanced blocks per original mode; no gate exemptions',
            'cases':{}}
    def save():a.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    for label,repair,workers,size in CASES:
        source,expected=(short,se) if size==24 else (long,le)
        before=input_manifest(source)
        case={'inputs':before,'input_bytes':sum(r['bytes'] for r in before.values()),
              'repair':repair,'workers':workers,'status':'RUNNING','blocks':[],'warmup':[]}
        result['cases'][label]=case;save()
        for block in range(-1,BLOCKS):
            rows=[]
            for position,role in enumerate(plan(block)):
                dest=root/f'{label}-{block}-{position}'
                metrics={}
                start=time.perf_counter()
                out,logs,status=native.invoke(tools[role],source,dest,formats='JPG',
                    workers=workers,auto_repair=repair,timeout=300,memory_metrics=metrics,private_limit=LIMIT)
                seconds=time.perf_counter()-start
                assert f'Batch workers: requested {workers}, started {workers}, input files {len(expected)}' in status
                files=photo_outputs(out,expected)
                if 'files' not in case:case['files']=files
                assert case['files']==files and input_manifest(source)==before
                summary=[x for x in status.splitlines() if x.startswith(('Batch summary:','Batch stages','Legacy stages'))]
                assert any(x.startswith('Batch summary:') for x in summary)
                row={'role':role,'seconds':seconds,'process_seconds':metrics['elapsed_seconds'],
                     'position':position,'memory':metrics,'summary':summary,'outputs':len(files)}
                rows.append(row)
                print('Native application timing',label,block,position,role,round(seconds,5),flush=True)
                shutil.rmtree(dest)
            if block<0:case['warmup']=rows
            else:case['blocks'].append(rows)
            save()
        case.update(analyze(case['blocks']))
        save()
        print('Native application timing summary '+json.dumps({'case':label,**{k:v for k,v in case.items() if k not in ('inputs','files','blocks','warmup')}},ensure_ascii=True),flush=True)
    assert set(result['cases'])=={label for label,_,_,_ in CASES}
    result['status']='PASS' if all(x['status']=='PASS' for x in result['cases'].values()) else 'REVIEW'
    save()
    assert result['status']=='PASS',[(k,v['status']) for k,v in result['cases'].items()]


def cross(root,report):
    a,b=(json.loads((root/arch/'timing-control.json').read_text(encoding='utf-8-sig')) for arch in ('x64','ARM64'))
    assert (a['architecture'],b['architecture'])==('x64','ARM64')
    checks={}
    for label,_,_,_ in CASES:
        for field in ('inputs','files'):
            x,y=a['cases'].get(label,{}),b['cases'].get(label,{})
            checks[label+'-'+field]=difference(x[field],y[field]) if field in x and field in y else {'status':'BLOCKED'}
    failed=[k for k,v in checks.items() if v['status']!='PASS']
    result={'status':'PASS' if not failed else 'FAIL','checks':checks,'failures':failed,
            'native_timing_status':[a['status'],b['status']],'scope':'exact corpus and outputs only; timing verdict stays native'}
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Native application timing cross architecture '+json.dumps({'status':result['status'],'checks':len(checks),'failures':failed}),flush=True)
    assert not failed,failed


if __name__=='__main__':
    import sys
    if len(sys.argv)==2 and sys.argv[1]=='--preflight':preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross-arch':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        preflight()
        main()
