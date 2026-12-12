"""P1.3c2a: fixed eight-subrun OFF4 requalification; retain original REVIEW evidence."""
import argparse, json, math, platform, re, shutil, sys, time
from pathlib import Path
from P12HistoricalBaseline import input_manifest, sha
from P12HistoricalVideoPerformance import photo_outputs
from P12HistoricalTimingControl import VERSIONS, BLOCKS, LIMIT, CASES, plan, analyze, fixture, preflight as base_preflight
import WindowsNativeBatchRegression as native

PRIOR_RUN=48930027658
EXPECTED_REV='bffdde9d7ae6d86d66b151edba2f6d4f4951fb1e'
REFERENCE_REV='847d743e0be2db6c5c3b0377ee1633a7ebd2a4d3'
INVOCATIONS=1008
REVIEWED={'x64':{'repair0-w4-96-input'},'ARM64':{'repair0-w4-24-input'}}

def subruns(repair,workers):
    if not repair and workers==4:return 8
    return 4 if not repair and workers==16 else 1

def checked_prior(root,arch):
    def load(name):return json.loads((root/name).read_text(encoding='utf-8-sig'))
    for name in ('trial.json','historical.json','repair.json'):
        r=load(name);assert r['architecture']==arch and r['status']=='PASS',(name,r['status'])
    p=load('provenance.json')
    assert p['reference_commit']==REFERENCE_REV and p['candidate_commit']==EXPECTED_REV
    trial=load('trial.json')
    assert trial['source']=={'deleted_lines':186,'unchanged':136}
    assert trial['local_db']['status']=='PASS_PARITY_ONLY'
    assert trial['local_db']['db001_status']=={'x64':'PASS','ARM64':'FAIL_MISSING_PERSISTED_ENTRY'}[arch]
    prior=load('timing-control.json')
    assert prior['architecture']==arch and prior['status']=='REVIEW' and prior['invocations']==720
    assert set(prior['cases'])=={k for k,_,_,_ in CASES}
    assert {k for k,v in prior['cases'].items() if v['status']!='PASS'}==REVIEWED[arch]
    assert all(v['slowdown_gate_pass'] for v in prior['cases'].values())
    for label,repair,workers,size in CASES:
        case=prior['cases'][label]
        count=4 if not repair and workers in (4,16) else 1
        assert case['subruns_per_observation']==count
        assert len(case['blocks'])==BLOCKS and len(case['warmup'])==4
        for i,rows in enumerate([case['warmup']]+case['blocks'],-1):
            assert [r['version'] for r in rows]==list(plan(i))
            for pos,row in enumerate(rows):
                rebuilt=aggregate(row['version'],pos,row['subruns'],count)
                assert rebuilt==row
                assert all(o['outputs']==size*4 for o in row['subruns'])
        analysis=analyze(case['blocks'])
        assert all(case[k]==v for k,v in analysis.items())
        assert case['status']==('REVIEW_CONTROL_BIAS' if label in REVIEWED[arch] else 'PASS')
    return prior

def aggregate(version,position,observations,count):
    assert count in (1,4,8) and len(observations)==count
    assert all(o['version']==version and o['subrun']==i for i,o in enumerate(observations))
    seconds=[o['seconds'] for o in observations]
    assert all(math.isfinite(s) and s>0 for s in seconds)
    return {'version':version,'position':position,'seconds':sum(seconds),'subruns':observations}

def preflight():
    base_preflight()
    assert sum(4*(BLOCKS+1)*subruns(repair,workers) for _,repair,workers,_ in CASES)==INVOCATIONS
    for count in (1,4,8):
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
    print('Trial fixed aggregate plan and strict oracle PASS (1008 launches per architecture)',flush=True)

def main():
    p=argparse.ArgumentParser()
    for k in ('reference-exe','candidate-exe','root','report','prior'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args()
    root=a.root.resolve();root.mkdir(parents=True,exist_ok=False)
    a.report.parent.mkdir(parents=True,exist_ok=True)
    prior=checked_prior(a.prior,a.arch)
    tools=dict(zip(VERSIONS,(a.reference_exe.resolve(),a.candidate_exe.resolve())))
    short,se,long,le=fixture(root)
    result={'status':'RUNNING','architecture':a.arch,'host':platform.platform(),
            'prior_run':PRIOR_RUN,'prior_report_sha256':sha((a.prior/'timing-control.json').read_bytes()),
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
    assert result['invocations']==INVOCATIONS and len(result['cases'])==8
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
            assert load(arch,'timing-control.json')['invocations']==INVOCATIONS
        except Exception as e:result['errors'][arch]=repr(e)
    try:
        a,b=(load(arch,'timing-control.json') for arch in ('x64','ARM64'))
        assert a['prior_run']==b['prior_run']==PRIOR_RUN
        for arch,lane in (('x64',a),('ARM64',b)):
            assert {k for k,v in lane['prior_verdicts'].items() if v!='PASS'}==REVIEWED[arch]
            assert re.fullmatch(r'[0-9a-f]{64}',lane['prior_report_sha256'])
        assert a['prior_report_sha256']!=b['prior_report_sha256']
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
