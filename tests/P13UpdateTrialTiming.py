"""P1.3b2a same-source trial timing, fixed aggregate schedule and pinned truth."""
import argparse, json, math, platform, shutil, sys, time
from pathlib import Path
from P12HistoricalBaseline import input_manifest, sha
from P12HistoricalVideoPerformance import photo_outputs
from P12HistoricalTimingControl import VERSIONS, BLOCKS, LIMIT, CASES, plan, analyze, fixture, preflight as base_preflight
import WindowsNativeBatchRegression as native

PRIOR_RUN=48821850963
EXPECTED_REV='d651524dba05c04eae662a04421026cb87aa0480'
def subruns(repair,workers):
    return 4 if not repair and workers in (4,16) else 1

def aggregate(version,position,observations,count):
    assert count in (1,4) and len(observations)==count
    assert all(o['version']==version and o['subrun']==i for i,o in enumerate(observations))
    seconds=[o['seconds'] for o in observations]
    assert all(math.isfinite(s) and s>0 for s in seconds)
    return {'version':version,'position':position,'seconds':sum(seconds),'subruns':observations}

def preflight():
    base_preflight()
    assert sum(4*(BLOCKS+1)*subruns(repair,workers) for _,repair,workers,_ in CASES)==720
    for count in (1,4):
        for factor,unstable,want in ((1.02,False,'PASS'),(1.1,False,'REVIEW_SLOWDOWN'),(1.02,True,'REVIEW_CONTROL_BIAS')):
            blocks=[]
            for i in range(BLOCKS):
                seen={v:0 for v in VERSIONS};rows=[]
                for position,v in enumerate(plan(i)):
                    t=(1 if v==VERSIONS[0] else factor)*(1.1 if unstable and seen[v] else 1)
                    seen[v]+=1
                    rows.append(aggregate(v,position,[{'version':v,'subrun':j,'seconds':t} for j in range(count)],count))
                blocks.append(rows)
            assert analyze(blocks)['status']==want
    try:aggregate(VERSIONS[0],0,[],4)
    except AssertionError:pass
    else:raise AssertionError('Missing observations accepted')
    print('Trial fixed aggregate plan and strict oracle PASS (720 launches per architecture)',flush=True)

def main():
    p=argparse.ArgumentParser()
    for k in ('reference-exe','candidate-exe','root','report','prior'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args()
    root=a.root.resolve();root.mkdir(parents=True,exist_ok=False)
    a.report.parent.mkdir(parents=True,exist_ok=True)
    prior=json.loads(a.prior.read_text(encoding='utf-8-sig'))
    assert prior['architecture']=='ARM64' and prior['status']=='REVIEW'
    assert set(prior['cases'])=={k for k,_,_,_ in CASES}
    reviewed={'repair0-w4-24-input','repair0-w4-96-input','repair0-w16-24-input'}
    assert {k for k,v in prior['cases'].items() if v['status']!='PASS'}==reviewed
    assert all(v['slowdown_gate_pass'] for v in prior['cases'].values())
    assert all(prior['cases'][k]['status']=='REVIEW_CONTROL_BIAS' for k in reviewed)
    tools=dict(zip(VERSIONS,(a.reference_exe.resolve(),a.candidate_exe.resolve())))
    short,se,long,le=fixture(root)
    result={'status':'RUNNING','architecture':a.arch,'host':platform.platform(),
            'prior_run':PRIOR_RUN,'prior_report_sha256':sha(a.prior.read_bytes()),
            'harnesses':{v:sha(exe.read_bytes()) for v,exe in tools.items()},
            'prior_verdicts':{k:v['status'] for k,v in prior['cases'].items()},
            'cases':{},'invocations':0}
    def save():a.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    save()
    for label,repair,workers,size in CASES:
        source,expected=(short,se) if size==24 else (long,le)
        before=input_manifest(source)
        truth=prior['cases'][label]
        assert before==truth['inputs'],'Pinned prior corpus differs'
        count=subruns(repair,workers)
        case={'status':'RUNNING','inputs':before,'files':truth['files'],'repair':repair,'workers':workers,
              'subruns_per_observation':count,'blocks':[],'warmup':[]}
        result['cases'][label]=case;save()
        for block in range(-1,BLOCKS):
            rows=[]
            for position,version in enumerate(plan(block)):
                obs=[]
                for sub in range(count):
                    dest=root/f'{label}-{block}-{position}-{sub}'
                    metrics={}
                    start=time.perf_counter()
                    out,logs,status=native.invoke(tools[version],source,dest,formats='JPG',workers=workers,
                        auto_repair=repair,timeout=300,memory_metrics=metrics,private_limit=LIMIT)
                    elapsed=time.perf_counter()-start
                    assert f'Batch workers: requested {workers}, started {workers}, input files {size}' in status
                    files=photo_outputs(out,expected)
                    assert files==truth['files'] and len(files)==size*4,'Pinned output mismatch'
                    assert input_manifest(source)==before
                    summary=[x for x in status.splitlines() if x.startswith(('Batch summary:','Batch stages','Legacy stages'))]
                    assert any(x.startswith('Batch summary:') for x in summary)
                    obs.append({'version':version,'subrun':sub,'seconds':elapsed,'process_seconds':metrics['elapsed_seconds'],
                                'memory':metrics,'summary':summary,'outputs':len(files)})
                    result['invocations']+=1
                    shutil.rmtree(dest)
                row=aggregate(version,position,obs,count);rows.append(row)
                print('Trial timing',label,block,position,version,round(row['seconds'],6),flush=True)
            if block<0:case['warmup']=rows
            else:case['blocks'].append(rows)
            save()
        case.update(analyze(case['blocks']));save()
        print('Trial timing summary '+json.dumps({'case':label,**{k:v for k,v in case.items() if k not in ('inputs','files','blocks','warmup')}},ensure_ascii=True),flush=True)
    assert result['invocations']==720 and len(result['cases'])==8
    result['status']='PASS' if all(v['status']=='PASS' for v in result['cases'].values()) else 'REVIEW'
    save()
    assert result['status']=='PASS',[(k,v['status']) for k,v in result['cases'].items()]

def cross(root,report):
    result={'status':'FAIL','checks':{},'errors':{}}
    def load(arch,name):
        return json.loads((root/arch/name).read_text(encoding='utf-8-sig'))
    for arch in ('x64','ARM64'):
        try:
            for filename in ('trial.json','historical.json','repair.json','timing-control.json'):
                r=load(arch,filename)
                assert r['status']=='PASS' and r['architecture']==arch,(filename,r['status'])
            assert load(arch,'timing-control.json')['invocations']==720
        except Exception as e:result['errors'][arch]=repr(e)
    try:
        a,b=(load(arch,'timing-control.json') for arch in ('x64','ARM64'))
        assert a['prior_run']==b['prior_run']==PRIOR_RUN and a['prior_report_sha256']==b['prior_report_sha256']
        for label,repair,workers,_ in CASES:
            for field in ('inputs','files'):
                result['checks'][label+'-'+field]=a['cases'][label][field]==b['cases'][label][field]
            for lane in (a,b):
                assert lane['cases'][label]['subruns_per_observation']==subruns(repair,workers)
        assert len(result['checks'])==16 and all(result['checks'].values())
    except Exception as e:result['errors']['cross']=repr(e)
    result['status']='PASS' if not result['errors'] else 'FAIL'
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Trial cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS'

if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross-arch':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:main()
