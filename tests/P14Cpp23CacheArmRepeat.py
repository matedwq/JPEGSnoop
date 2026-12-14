"""P1.4b6a: fixed ARM64 OFF16/24 repeated timing, pinned prior output truth."""
import argparse,json,math,platform,shutil,sys,time
from pathlib import Path
from P13NetworkDefinitionTiming import subruns as prior_subruns,replay
from P14AMD64Timing import subruns as amd_subruns
PRIOR_RUN={'x64':49011437509,'ARM64':49004137911}
from P12HistoricalBaseline import input_manifest,sha
from P12HistoricalVideoPerformance import photo_outputs
from P12HistoricalTimingControl import VERSIONS,BLOCKS,LIMIT,CASES,plan,analyze,fixture,preflight as base_preflight
import WindowsNativeBatchRegression as native
INVOCATIONS={'x64':1872,'ARM64':1584}
def subruns(arch,repair,workers):
    return amd_subruns(arch,repair,workers) if arch=='x64' else prior_subruns(arch,repair,workers)

def checked_prior(root,arch):
    raw=(root/'timing-control.json').read_bytes()
    assert sha(raw)=={'x64':'59aa2f1c4b15b88ca4304bea3a25cdef83b82b378b1d974169661d2032cc79cf','ARM64':'2d4b3894d2961ad0a2dafdfcd2a972fc6ebf4be2d297bcfde5a923241460df57'}[arch]
    return replay(json.loads(raw.decode('utf-8-sig')),arch,lambda r,w:subruns(arch,r,w),INVOCATIONS[arch],set())

def aggregate(version,position,observations,count):
    assert count in (1,4,8,16) and len(observations)==count
    assert all(o['version']==version and o['subrun']==i for i,o in enumerate(observations))
    seconds=[o['seconds'] for o in observations]
    assert all(math.isfinite(s) and s>0 for s in seconds)
    return {'version':version,'position':position,'seconds':sum(seconds),'subruns':observations}

def preflight():
    base_preflight()
    for arch in INVOCATIONS:
        assert sum(4*(BLOCKS+1)*subruns(arch,repair,workers) for _,repair,workers,_ in CASES)==INVOCATIONS[arch]
    for count in (1,4,8,16):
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
    print('Trial fixed aggregate plan and strict oracle PASS (1872 AMD64 / 1584 ARM64 fresh launches)',flush=True)

def main():
    p=argparse.ArgumentParser()
    for k in ('reference-exe','candidate-exe','root','report','prior'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--arch',choices=('ARM64',),required=True)
    p.add_argument('--pair',choices=('AD','CD'),required=True)
    a=p.parse_args()
    root=a.root.resolve();root.mkdir(parents=True,exist_ok=False)
    a.report.parent.mkdir(parents=True,exist_ok=True)
    prior=checked_prior(a.prior,a.arch)
    tools=dict(zip(VERSIONS,(a.reference_exe.resolve(),a.candidate_exe.resolve())))
    short,se,long,le=fixture(root)
    result={'status':'RUNNING','architecture':a.arch,'host':platform.platform(),
            'prior_run':PRIOR_RUN[a.arch],'prior_report_sha256':sha((a.prior/'timing-control.json').read_bytes()),
            'harnesses':{v:sha(exe.read_bytes()) for v,exe in tools.items()},
            'comparison':a.pair, 'prior_verdicts':{k:v['status'] for k,v in prior['cases'].items()},
            'cases':{},'invocations':0}
    def save():a.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    save()
    cases=[c for c in CASES if c[0]=='repair0-w16-24-input']
    assert len(cases)==1 and cases[0][1:]==(False,16,24)
    for label,repair,workers,size in cases:
        source,expected=(short,se) if size==24 else (long,le)
        before=input_manifest(source)
        truth=prior['cases'][label]
        assert before==truth['inputs'],'Pinned prior corpus differs'
        count=16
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
    assert result['invocations']==576 and len(result['cases'])==1
    result['status']='PASS' if all(v['status']=='PASS' for v in result['cases'].values()) else 'REVIEW'
    save()
    assert result['status']=='PASS',[(k,v['status']) for k,v in result['cases'].items()]

if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    else:main()
