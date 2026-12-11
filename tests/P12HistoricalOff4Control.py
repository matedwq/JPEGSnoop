"""P1.2a7c: predeclared OFF4-only repeated-invocation timing controls.

The previous full matrix remains evidence; only the noisy OFF4 mode is
requalified, both sizes on both architectures. No production modifications.
"""
import argparse
import json
import math
from pathlib import Path
import platform
import shutil
import time
from P12HistoricalBaseline import input_manifest,sha
from P12HistoricalVideoPerformance import photo_outputs
from P12HistoricalRepair import difference
from P12HistoricalTimingControl import VERSIONS,BLOCKS,LIMIT,plan,analyze,fixture,preflight as base_preflight
import WindowsNativeBatchRegression as native

SUBRUNS=4
SIZES=(24,96)
PREVIOUS_RUN=48783247543


def aggregate(version,position,observations):
    assert len(observations)==SUBRUNS
    assert all(o['version']==version and o['subrun']==i for i,o in enumerate(observations))
    seconds=[o['seconds'] for o in observations]
    assert all(math.isfinite(x) and x>0 for x in seconds)
    return {'version':version,'position':position,'seconds':sum(seconds),
            'subruns':observations}


def preflight():
    base_preflight()
    def synthetic(old,new,noisy=False):
        blocks=[]
        for i in range(BLOCKS):
            seen={v:0 for v in VERSIONS}
            rows=[]
            for pos,v in enumerate(plan(i)):
                t=old if v==VERSIONS[0] else new
                if noisy and seen[v]:t*=1.10
                seen[v]+=1
                rows.append(aggregate(v,pos,[{'version':v,'subrun':j,'seconds':t} for j in range(SUBRUNS)]))
            blocks.append(rows)
        return blocks
    assert analyze(synthetic(1,1.02))['status']=='PASS'
    assert analyze(synthetic(1,1.10))['status']=='REVIEW_SLOWDOWN'
    assert analyze(synthetic(1,1.02,True))['status']=='REVIEW_CONTROL_BIAS'
    try:aggregate(VERSIONS[0],0,[{'version':VERSIONS[0],'subrun':0,'seconds':1}])
    except AssertionError:pass
    else:raise AssertionError('Missing subruns accepted')
    print('OFF4 aggregate timing oracle PASS')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('reference-exe','candidate-exe','root','report','previous-report'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args()
    root=a.root.resolve();root.mkdir(parents=True,exist_ok=False)
    a.report.parent.mkdir(parents=True,exist_ok=True)
    prior=json.loads(a.previous_report.read_text(encoding='utf-8-sig'))
    assert prior['architecture']==a.arch
    assert set(prior['cases'])=={f'repair{repair}-w{workers}-{size}-input'
        for repair,workers in ((0,1),(0,4),(0,16),(1,4)) for size in SIZES}
    for key,case in prior['cases'].items():
        assert case['slowdown_gate_pass'],key
        if not key.startswith('repair0-w4-'):assert case['status']=='PASS',key
    assert [prior['cases'][f'repair0-w4-{n}-input']['status'] for n in SIZES]==(
        ['REVIEW_CONTROL_BIAS','REVIEW_CONTROL_BIAS'] if a.arch=='x64' else ['PASS','REVIEW_CONTROL_BIAS'])
    tools=dict(zip(VERSIONS,(a.reference_exe.resolve(),a.candidate_exe.resolve())))
    short,se,long,le=fixture(root)
    result={'status':'RUNNING','architecture':a.arch,'host':platform.platform(),
            'prior_run':PREVIOUS_RUN,'prior_report_sha256':sha(a.previous_report.read_bytes()),
            'prior_verdicts':{k:v['status'] for k,v in prior['cases'].items()},
            'harnesses':{v:sha(exe.read_bytes()) for v,exe in tools.items()},
            'subruns_per_observation':SUBRUNS,'cases':{}}
    def save():a.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    save()
    for size,source,expected in ((24,short,se),(96,long,le)):
        label=f'repair0-w4-{size}-input'
        before=input_manifest(source)
        baseline=prior['cases'][label]
        assert before==baseline['inputs'],'Prior corpus identity differs'
        case={'status':'RUNNING','inputs':before,'input_bytes':sum(v['bytes'] for v in before.values()),
              'files':baseline['files'],'prior_status':baseline['status'],'blocks':[],'warmup':[]}
        result['cases'][label]=case;save()
        for block in range(-1,BLOCKS):
            rows=[]
            for position,version in enumerate(plan(block)):
                obs=[]
                for sub in range(SUBRUNS):
                    dest=root/f'{label}-{block}-{position}-{sub}'
                    metrics={}
                    started=time.perf_counter()
                    out,logs,status=native.invoke(tools[version],source,dest,formats='JPG',
                        workers=4,auto_repair=False,timeout=300,memory_metrics=metrics,private_limit=LIMIT)
                    elapsed=time.perf_counter()-started
                    assert f'Batch workers: requested 4, started 4, input files {size}' in status
                    files=photo_outputs(out,expected)
                    assert files==baseline['files'],'Output differs from previous full matrix'
                    assert len(files)==size*4
                    assert input_manifest(source)==before
                    summary=[x for x in status.splitlines() if x.startswith(('Batch summary:','Batch stages','Legacy stages'))]
                    assert any(x.startswith('Batch summary:') for x in summary)
                    obs.append({'version':version,'subrun':sub,'seconds':elapsed,
                                'process_seconds':metrics['elapsed_seconds'],'memory':metrics,
                                'summary':summary,'outputs':len(files)})
                    shutil.rmtree(dest)
                row=aggregate(version,position,obs)
                rows.append(row)
                print('Historical OFF4 aggregate',label,block,position,version,
                      round(row['seconds'],6),[round(o['seconds'],6) for o in obs],flush=True)
            if block<0:case['warmup']=rows
            else:case['blocks'].append(rows)
            save()
        case.update(analyze(case['blocks']))
        save()
        print('Historical OFF4 aggregate summary '+json.dumps({'case':label,**{k:v for k,v in case.items() if k not in ('inputs','files','blocks','warmup')}},ensure_ascii=True),flush=True)
    result['status']='PASS' if len(result['cases'])==2 and all(v['status']=='PASS' for v in result['cases'].values()) else 'REVIEW'
    save()
    assert result['status']=='PASS',[(k,v['status']) for k,v in result['cases'].items()]


def cross(root,report):
    a,b=(json.loads((root/arch/'off4-control.json').read_text(encoding='utf-8-sig')) for arch in ('x64','ARM64'))
    assert (a['architecture'],b['architecture'])==('x64','ARM64')
    assert a['prior_run']==b['prior_run']==PREVIOUS_RUN
    checks={}
    for size in SIZES:
        k=f'repair0-w4-{size}-input'
        for field in ('inputs','files'):
            x,y=a['cases'].get(k,{}),b['cases'].get(k,{})
            checks[k+'-'+field]=difference(x[field],y[field]) if field in x and field in y else {'status':'BLOCKED'}
    failed=[k for k,v in checks.items() if v['status']!='PASS']
    result={'status':'PASS' if not failed and a['status']==b['status']=='PASS' else 'REVIEW',
            'checks':checks,'failures':failed,'native_status':[a['status'],b['status']],
            'scope':'exact corpus/output identity; independent mandatory timing gates'}
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('OFF4 aggregate cross architecture '+json.dumps({'status':result['status'],'checks':len(checks),'failures':failed,'native_status':result['native_status']}),flush=True)
    assert result['status']=='PASS'


if __name__=='__main__':
    import sys
    if len(sys.argv)==4 and sys.argv[1]=='--cross-arch':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    elif len(sys.argv)==2 and sys.argv[1]=='--preflight':preflight()
    else:main()
