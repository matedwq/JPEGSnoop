"""P1.3c5: repeat qualified per-architecture timing schedules against pinned P1.3c3/c3a truth."""
import argparse, json, math, platform, re, shutil, sys, time
from pathlib import Path
from P12HistoricalBaseline import input_manifest, sha
from P12HistoricalVideoPerformance import photo_outputs
from P12HistoricalTimingControl import VERSIONS, BLOCKS, LIMIT, CASES, plan, analyze, fixture, preflight as base_preflight
import WindowsNativeBatchRegression as native

from P13UrlCleanupArmTiming import replay,check_functional,old_subruns,subruns as arm_subruns
PRIOR_RUN={'x64':48938563634,'ARM64':48944428518}
PRIOR_REV={'x64':'5236299583e8e435e97b47e3d4da03f5cd0ef0f5','ARM64':'b16bcdf6bc59661f07e1507b179fa9cc35b6a555'}
REFERENCE_REV='fcee66d361f85b293d71fdf674982793103dc5d8'
INVOCATIONS={'x64':1008,'ARM64':1584}
def subruns(arch,repair,workers):
    return (old_subruns if arch=='x64' else arm_subruns)(repair,workers)

def checked_prior(root,arch):
    check_functional(root,arch,PRIOR_REV[arch])
    prior=json.loads((root/'timing-control.json').read_text(encoding='utf-8-sig'))
    return replay(prior,arch,lambda r,w:subruns(arch,r,w),INVOCATIONS[arch],set())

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
    print('Trial fixed aggregate plan and strict oracle PASS (1008 AMD64 / 1584 ARM64 launches)',flush=True)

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
            'prior_run':PRIOR_RUN[a.arch],'prior_report_sha256':sha((a.prior/'timing-control.json').read_bytes()),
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
        count=subruns(a.arch,repair,workers)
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
    assert result['invocations']==INVOCATIONS[a.arch] and len(result['cases'])==8
    result['status']='PASS' if all(v['status']=='PASS' for v in result['cases'].values()) else 'REVIEW'
    save()
    assert result['status']=='PASS',[(k,v['status']) for k,v in result['cases'].items()]

def cross(root,report):
    result={'status':'FAIL','checks':{},'errors':{}}
    def load(arch,name):
        return json.loads((root/arch/name).read_text(encoding='utf-8-sig'))
    lanes={}
    for arch in ('x64','ARM64'):
        try:
            for name in ('trial.json','historical.json','repair.json'):
                r=load(arch,name);assert r['status']=='PASS' and r['architecture']==arch,(name,r['status'])
            p=load(arch,'provenance.json');assert p['reference_commit']==REFERENCE_REV
            t=load(arch,'trial.json')
            assert t['source']=={'deleted_lines':13,'unchanged':134,'removed_definitions':['WWW_WININET','WWW_WINHTTP','IA_HOST','IA_DB_SUBMIT_PAGE']}
            assert t['pe']['size_delta']==0 and t['pe']['resource_count']==129
            prior=checked_prior(root/('prior-'+arch),arch)
            lane=replay(load(arch,'timing-control.json'),arch,lambda r,w:subruns(arch,r,w),INVOCATIONS[arch],set())
            assert lane['prior_run']==PRIOR_RUN[arch]
            assert lane['prior_report_sha256']==sha((root/('prior-'+arch)/'timing-control.json').read_bytes())
            assert all(v=='PASS' for v in lane['prior_verdicts'].values())
            for label,_,_,_ in CASES:
                for field in ('inputs','files'):assert lane['cases'][label][field]==prior['cases'][label][field]
            lanes[arch]=lane
        except Exception as e:result['errors'][arch]=repr(e)
    try:
        assert load('x64','provenance.json')==load('ARM64','provenance.json')
        for label,_,_,_ in CASES:
            for field in ('inputs','files'):
                result['checks'][label+'-'+field]=lanes['x64']['cases'][label][field]==lanes['ARM64']['cases'][label][field]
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
