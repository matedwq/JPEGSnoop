"""Balanced real Batch timing for the newly adopted mixed-family pixel service.

The fixed workload includes seven complete native families and two partial
documents that retain original fallback. Every observation contains four fresh
ordinary-return processes; all raw observations and exact output checks survive.
The mixed_fixture helper is reusable by final unmodified GUI/PGO qualification.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import platform
import shutil
import time
from P12HistoricalBaseline import input_manifest, sha
from NativeApplicationTiming import BLOCKS, ROLES, analyze, plan
from NativeApplicationValidation import fixture_payloads, public_summary, counters
import WindowsNativeBatchRegression as batch

PROFILES = ('png','webp','tiff_graph_complete','bmp','gif','psd_complete','psb_complete',
            'psd_partial','tiff_graph_partial')
WORKERS = (1,4)
REPEATS = 4
COUNT = 24
MEMORY_LIMIT = 768 * 1024**2


def mixed_fixture(source,contract,count=COUNT):
    """Create owned mixed files and return independent expected stream records.

    contract is the output of NativeApplicationValidationTest, including its
    product/ files. This generator only consumes those independently assembled
    bytes. The actual GUI/CLI runs with formats='*', automatic repair enabled,
    and ordinary product defaults; no test environment setting affects dispatch.
    """
    source.mkdir(parents=True,exist_ok=False)
    payloads=fixture_payloads(contract)
    data=bytearray(b'MIXED-INPUT-BEGIN\0'); streams=[]
    for label in PROFILES:
        payload=payloads[label]
        streams.append({'profile':label,'format':label.split('_')[0].upper(),
            'offset':len(data),'bytes':len(payload),'sha256':sha(payload)})
        data.extend(payload);data.extend(b'\0MIXED-INPUT-SEPARATOR\0')
    expected={}
    for index in range(count):
        name=f'mixed{index:04}.bin'
        (source/name).write_bytes(data)
        expected[name]=streams
    return {'inputs':input_manifest(source),'streams':expected,'expected_files':len(PROFILES)*count,
        'profiles':PROFILES,'count':count,'input_bytes':len(data)*count}


def exact_outputs(out,source,fixture):
    files=batch.native_manifest(out,list(source.glob('*.bin')))
    wanted=Counter((name,tuple([stream['offset']]),stream['format'],stream['bytes'],stream['sha256'])
                   for name,streams in fixture['streams'].items() for stream in streams)
    actual=Counter(batch.manifest_key(row) for row in files)
    assert actual==wanted,{'missing':list((wanted-actual).items()),'extra':list((actual-wanted).items())}
    assert len(files)==fixture['expected_files']
    return files


def run_invocation(exe,source,destination,evidence,fixture,role,workers):
    metrics={}
    started=time.perf_counter()
    out,logs,status=batch.invoke(exe,source,destination,formats='*',workers=workers,auto_repair=True,
        timeout=300,memory_metrics=metrics,private_limit=MEMORY_LIMIT,final_sample=True)
    seconds=time.perf_counter()-started
    files=exact_outputs(out,source,fixture)
    assert input_manifest(source)==fixture['inputs']
    evidence.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(destination/'native_status.txt',evidence/'native_status.txt')
    shutil.copytree(logs,evidence/'logs')
    row={'seconds':seconds,'process_seconds':metrics['elapsed_seconds'],'memory':metrics,
        'files':files,'logs':input_manifest(logs),'summary':public_summary(status),
        'exact_outputs_checked':True}
    if role=='candidate':
        stats=counters(status)
        assert stats['requests']==len(PROFILES)*fixture['count'] and stats['complete']>0 and stats['fallbacks']>0,stats
        if workers==1:
            assert stats['complete']==7*fixture['count'] and stats['partial']==2*fixture['count'],stats
        row['statistics']=stats
    shutil.rmtree(destination)
    return row


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('reference-exe','candidate-exe','ownership-report','root','report','contract'):
        parser.add_argument('--'+key,type=Path,required=True)
    parser.add_argument('--arch',choices=('x64','ARM64'),required=True)
    args=parser.parse_args();root=args.root.resolve();root.mkdir(parents=True,exist_ok=False)
    report=args.report.resolve();report.parent.mkdir(parents=True,exist_ok=True)
    ownership=json.loads(args.ownership_report.read_text(encoding='utf-8'))
    assert ownership['status']=='PASS' and ownership['native_windows']['product_native_validation']['status']=='PASS'
    tools=dict(zip(ROLES,(args.reference_exe.resolve(),args.candidate_exe.resolve())))
    assert ownership['native_windows']['reference']['exe']['sha256']==sha(tools['reference'].read_bytes())
    assert ownership['native_windows']['binary']['sha256']==sha(tools['candidate'].read_bytes())
    assert ownership['native_windows']['binary']['architecture']==args.arch
    source=root/'inputs';fixture=mixed_fixture(source,args.contract.resolve())
    result={'status':'RUNNING','architecture':args.arch,'host':platform.platform(),'work_root':root.as_posix(),
        'ownership_report_sha256':sha(args.ownership_report.read_bytes()),'fixture':fixture,
        'harnesses':{k:sha(v.read_bytes()) for k,v in tools.items()},
        'plan':{'blocks':BLOCKS,'complete_processes_per_observation':REPEATS,'workers':WORKERS,
                'auto_repair':True,'slowdown_limit':1.05,'same_binary_spread_limit':1.05},
        'scope':'Actual mixed-family Batch dispatch/fallback, full process including normal shutdown; exact export and public log bytes; fixed balanced four-process observations',
        'cases':{}}
    def save():report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    save()
    for workers in WORKERS:
        label=f'mixed-repair1-w{workers}'
        case={'status':'RUNNING','workers':workers,'blocks':[],'warmup':[]}
        result['cases'][label]=case;save()
        expected_files=None; expected_logs=None; expected_summary=None
        for block in range(-1,BLOCKS):
            rows=[]
            for position,role in enumerate(plan(block)):
                invocations=[]
                for repetition in range(REPEATS):
                    # Identical replay paths for all roles and repetitions make
                    # exact log comparison possible without replacing roots.
                    destination=root/'replayed-path'
                    evidence=report.parent/'mixed-codec-status'/label/f'block{block}'/f'{position}-{role}-{repetition}'
                    one=run_invocation(tools[role],source,destination,evidence,fixture,role,workers)
                    if expected_files is None:
                        expected_files=one['files'];expected_logs=one['logs'];expected_summary=one['summary']
                    assert one['files']==expected_files and one['logs']==expected_logs and one['summary']==expected_summary
                    one['outputs']=len(one.pop('files'));one.pop('logs');one.pop('summary')
                    invocations.append(one)
                rows.append({'role':role,'position':position,'seconds':sum(v['seconds'] for v in invocations),
                    'invocations':invocations})
                print('Mixed codec timing',label,block,position,role,round(rows[-1]['seconds'],5),flush=True)
            if block<0:case['warmup']=rows
            else:case['blocks'].append(rows)
            save()
        case['files']=expected_files;case['public_log_bytes']=expected_logs;case['semantic_summary']=expected_summary
        case.update(analyze(case['blocks']));save()
        print('Mixed codec timing summary '+json.dumps({'case':label,**{k:v for k,v in case.items()
            if k not in ('blocks','warmup','files','public_log_bytes','semantic_summary')}}),flush=True)
    result['status']='PASS' if all(v['status']=='PASS' for v in result['cases'].values()) else 'REVIEW'
    save();assert result['status']=='PASS',[(k,v['status']) for k,v in result['cases'].items()]


def cross(root,report):
    a,b=[json.loads((root/arch/'mixed-codec-timing.json').read_text(encoding='utf-8')) for arch in ('x64','ARM64')]
    checks={'fixture':a['fixture']==b['fixture'],'cases':set(a['cases'])==set(b['cases'])}
    for label in a['cases']:checks[label+'-exports']=a['cases'][label]['files']==b['cases'][label]['files']
    result={'status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,
        'native_timing_status':[a['status'],b['status']],
        'scope':'Exact independent mixed corpus and exports; timings keep their native verdicts'}
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    assert result['status']=='PASS',checks


if __name__=='__main__':
    import sys
    if len(sys.argv)==4 and sys.argv[1]=='--cross-arch':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:main()
