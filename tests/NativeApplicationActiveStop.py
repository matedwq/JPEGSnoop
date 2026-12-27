"""Native application active Stop and exact replay using the frozen production oracle.

Original historical expectations and fixtures are retained in their own file.
The new runner labels binaries by role and requires qualified ownership hashes.
"""
import argparse
from collections import Counter
import io
import json
import os
from pathlib import Path
import random
import re
import shutil
import traceback
from unittest.mock import patch
from PIL import Image
from P12HistoricalBaseline import sha,input_manifest
from P12HistoricalRepair import difference
from P12HistoricalVideoPerformance import photo_outputs
import WindowsNativeBatchRegression as native

ROLES=('reference','candidate')
COUNT=512
LIMIT=2048*1024*1024
TRIALS={f'{role}-w{workers}-repair{repair}':(role,workers)
        for role in ROLES for workers in (1,128) for repair in (0,1)}
REPORTS=tuple(('nested_Тест' if i%2 else 'nested_数据')+f'/stop{i:04}.bin_report.txt' for i in range(COUNT))


def fixture(root,count=COUNT):
    root.mkdir(parents=True)
    rng=random.Random(186907)
    im=Image.frombytes('RGB',(1024,768),rng.randbytes(1024*768*3))
    b=io.BytesIO()
    im.save(b,'JPEG',quality=90,subsampling=0)
    raw=b.getvalue()
    assert native.MIN_BYTES<=len(raw)<=native.MAX_BYTES
    payload=raw+b'GAP'+raw
    expected={}
    for i in range(count):
        name=f'stop{i:04}.bin'
        folder=root/Path(REPORTS[i]).parent
        folder.mkdir(exist_ok=True)
        (folder/name).write_bytes(payload)
        expected[name]={'bytes':len(raw),'sha256':sha(raw)}
    return expected


def stop_status(status,workers,total):
    assert f'Batch workers: requested {workers}, started {workers}, input files {total}' in status
    assert 'NATIVE_BATCH_FAILED' in status and 'NATIVE_BATCH_SUCCESS' not in status
    assert 'NATIVE_SUPERVISOR_JOINED' in status
    m=re.findall(r'^NATIVE_STOP_REQUEST current=(\d+) total=(\d+)$',status,re.M)
    assert len(m)==1,m
    at,n=map(int,m[0])
    assert n==total and 0<at<total
    outcome=re.findall(r'^NATIVE_STOP_OUTCOME issued=1 stopped=1 completed=1 success=0 current=(\d+) total=(\d+)$',status,re.M)
    assert outcome==m,outcome
    done=re.findall(r'Stopped by user after (\d+) of (\d+) input files\. Existing exports and reports were preserved\.',status)
    assert done and len(set(done))==1,done
    completed,n=map(int,done[0])
    assert n==total and at<=completed<total,(at,completed,total)
    assert status.index('NATIVE_STOP_REQUEST')<status.index('NATIVE_BATCH_FAILED')
    timing=re.findall(r'^NATIVE_STOP_TIMING request_to_finished_ms=(\d+) request_to_join_ms=(\d+)$',status,re.M)
    assert len(timing)==1,timing
    finished_ms,joined_ms=map(int,timing[0])
    assert max(finished_ms,joined_ms)<=300000
    return {'request_at':at,'completed':completed,'total':total,
            'request_to_finished_ms':finished_ms,'request_to_join_ms':joined_ms}


def boundary_proof(status,workers,state,reports):
    # Each successful worker publishes its report before taking another file.
    # Reports persist. At Stop there can be at most one other (unreported)
    # accepted input per worker. The scan AFTER the store overestimates the
    # reports already present, never the number of unaccepted files.
    markers=[line for line in status.splitlines() if line.startswith('NATIVE_STOP_BOUNDARY')]
    assert len(markers)==1,markers
    match=re.fullmatch(r'NATIVE_STOP_BOUNDARY live=1 message_age_ms=(\d+) after_store=([01]+) after_join=([01]+)',markers[0])
    assert match and status.index('NATIVE_STOP_REQUEST')<status.index(markers[0])<status.index('NATIVE_SUPERVISOR_JOINED')
    age,observed,joined=match.groups()
    assert len(observed)==len(joined)==state['total']==COUNT
    def present(bits):
        return {name for name,bit in zip(REPORTS,bits,strict=True) if bit=='1'}
    early,final=present(observed),present(joined)
    assert early<=final and final==set(reports) and len(final)==state['completed']
    assert all(row['bytes']>0 for row in reports.values())
    ceiling=len(early)+workers
    assert state['request_at']<=len(early)<=state['completed']<=ceiling<COUNT, (state,len(early),ceiling)
    return {'message_age_ms':int(age),'reports_seen':len(early),
            'unaccepted_at_stop_min':COUNT-ceiling}


def verify_evidence(folder,result):
    # Repeat the proof from sealed status files, full replays and inventories
    # on the producer and on the independent collectors.
    assert set(result['stop'])==set(TRIALS) and set(result['replay'])==set(ROLES)
    full=result['replay']['reference']
    for role in ROLES:
        other=result['replay'][role]
        assert other['files']==full['files'] and len(full['files'])==COUNT*4
        assert other['reports']==full['reports'] and set(full['reports'])==set(REPORTS)
    for key,(_,workers) in TRIALS.items():
        stopped=result['stop'][key]
        status=(folder/(key+'-stop-status.txt')).read_text(encoding='utf-8')
        state=stop_status(status,workers,COUNT)
        assert all(stopped[k]==v for k,v in state.items())
        assert stopped['boundary']==boundary_proof(status,workers,state,stopped['reports'])
        names={Path(name.removesuffix('_report.txt')).name for name in stopped['reports']}
        assert stopped['files']=={k:v for k,v in full['files'].items() if v['source'] in names}
        assert len(stopped['files'])==4*state['completed']
        assert all(full['reports'][k]==v for k,v in stopped['reports'].items())


def subset_outputs(out,expected,completed):
    names=set()
    for p in out.rglob('*'):
        if not p.is_file():continue
        matches=[n for n in expected if '_'+n+'.' in p.name]
        assert len(matches)==1,(p,matches)
        names.add(matches[0])
    assert len(names)==completed,(len(names),completed)
    rows=photo_outputs(out,{n:expected[n] for n in names})
    assert len(rows)==completed*4
    return rows,names


def report_outputs(logs,names):
    reports=list(logs.rglob('*_report.txt'))
    # One modern per-input report; every report must be nonempty and all
    # reports must correspond to completed sources.
    seen=Counter()
    for p in reports:
        matches=[n for n in names if n in p.name]
        assert len(matches)==1 and p.stat().st_size>0,(p,matches)
        seen[matches[0]]+=1
    assert seen==Counter({n:1 for n in names}),seen
    return input_manifest(logs)


def run_stop(exe,source,dest,expected,workers,repair,evidence):
    dest.mkdir();out=dest/'EXTRACTED';logs=dest/'logs'
    out.mkdir();logs.mkdir();statusfile=dest/'native_status.txt'
    command=[str(exe),str(source),str(logs),str(out),'JPG',str(workers),str(int(repair)),'0',str(statusfile)]
    metrics={}
    with patch.dict(os.environ,JPEGSNOOP_TEST_ACTIVE_STOP='1',JPEGSNOOP_TEST_STOP_BOUNDARY='1'):
        proc=native.run_with_windows_memory(command,300,metrics,LIMIT)
    status=statusfile.read_text(encoding='utf-8') if statusfile.exists() else ''
    evidence.write_text(status,encoding='utf-8')
    assert proc.returncode==0,(proc.returncode,status)
    state=stop_status(status,workers,COUNT)
    rows,names=subset_outputs(out,expected,state['completed'])
    reports=report_outputs(logs,names)
    assert not any('.writing' in p.name for p in dest.rglob('*'))
    boundary=boundary_proof(status,workers,state,reports)
    return {'status':'PASS',**state,'boundary':boundary,'files':rows,'reports':reports,'memory':metrics}


def preflight(root):
    want=fixture(root/'fixture',2)
    assert len(want)==2
    status=('Batch workers: requested 128, started 128, input files 512\n'
            'NATIVE_STOP_REQUEST current=5 total=512\n'
            'Stopped by user after 128 of 512 input files. Existing exports and reports were preserved.\n'
            'NATIVE_BATCH_FAILED\nNATIVE_SUPERVISOR_JOINED\n'
            'NATIVE_STOP_OUTCOME issued=1 stopped=1 completed=1 success=0 current=5 total=512\n'
            'NATIVE_STOP_TIMING request_to_finished_ms=123 request_to_join_ms=124\n')
    assert stop_status(status,128,512)['completed']==128
    for bad in (status.replace('after 128','after 512'),status.replace('started 128','started 127'),
                status.replace('stopped=1','stopped=0'),status.replace('current=5','current=0'),
                status.replace('NATIVE_SUPERVISOR_JOINED','')):
        try:stop_status(bad,128,512)
        except AssertionError:pass
        else:raise AssertionError('Invalid active stop accepted')
    def trial(seen,done):
        bits=lambda n:'1'*n+'0'*(COUNT-n)
        marker=f'NATIVE_STOP_BOUNDARY live=1 message_age_ms=42 after_store={bits(seen)} after_join={bits(done)}\n'
        text=status.replace('after 128',f'after {done}').replace('NATIVE_SUPERVISOR_JOINED',marker+'NATIVE_SUPERVISOR_JOINED')
        return text,{name:{'bytes':1} for name in REPORTS[:done]}
    def proof(text,rows):
        return boundary_proof(text,128,stop_status(text,128,COUNT),rows)
    valid,rows=trial(5,133)
    assert proof(valid,rows)['unaccepted_at_stop_min']==379
    assert proof(*trial(383,511))['unaccepted_at_stop_min']==1
    for text,bad in (trial(384,511),trial(384,512),trial(5,134),trial(4,128),
                     (status,rows),(valid.replace('live=1','live=0'),rows),
                     (valid.replace('after_store=1','after_store=0'),rows),
                     (valid.replace('after_join=1','after_join=0'),rows),
                     (valid.replace('after_store=1','after_store=?'),rows),
                     (valid+valid,rows),(valid,dict(list(rows.items())[1:]))):
        try:proof(text,bad)
        except AssertionError:pass
        else:raise AssertionError('Invalid Stop boundary accepted')
    out=root/'exports'/'JPG';out.mkdir(parents=True)
    name=next(iter(want))
    data=next((root/'fixture').rglob(name)).read_bytes()[:want[name]['bytes']]
    for marker in ('carver','legacy'):
        for i in range(2):
            (out/f'00000001_{name}.{marker}.export.{i:04}.jpg').write_bytes(data)
    assert len(subset_outputs(out.parent,want,1)[0])==4
    next(out.glob('*.jpg')).unlink()
    try:subset_outputs(out.parent,want,1)
    except AssertionError:pass
    else:raise AssertionError('Missing stopped output accepted')
    print('Active Stop status and exact subset oracle negatives PASS')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('reference-exe','candidate-exe','root','report','ownership-report'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args();root=a.root.resolve();root.mkdir(parents=True,exist_ok=False)
    a.report.parent.mkdir(parents=True,exist_ok=True)
    result={'status':'RUNNING','architecture':a.arch,'stop':{},'replay':{},'comparisons':{}}
    failed=[]
    def save():a.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    source=root/'inputs';expected=fixture(source)
    before=input_manifest(source);result['inputs']=before;save()
    tools=dict(zip(ROLES,(a.reference_exe.resolve(),a.candidate_exe.resolve())))
    ownership=json.loads(a.ownership_report.read_text(encoding='utf-8'))
    assert ownership['status']=='PASS'
    qualified=ownership['native_windows']
    assert qualified['reference']['exe']['sha256']==sha(tools['reference'].read_bytes())
    assert qualified['binary']['sha256']==sha(tools['candidate'].read_bytes())
    assert qualified['binary']['architecture']==a.arch
    result['ownership_report_sha256']=sha(a.ownership_report.read_bytes())
    result['historical_oracle_sha256']=sha(Path(__file__).with_name('P12HistoricalActiveStop.py').read_bytes())
    for role,exe in tools.items():
        for workers in (1,128):
            for repair in (False,True):
                key=f'{role}-w{workers}-repair{int(repair)}'
                dest=root/key
                try:
                    run=run_stop(exe,source,dest,expected,workers,repair,a.report.parent/(key+'-stop-status.txt'))
                    assert input_manifest(source)==before
                    shutil.rmtree(dest)
                except Exception as exc:
                    run={'status':'FAIL','error':repr(exc),'traceback':traceback.format_exc()}
                    failed.append(key)
                result['stop'][key]=run;save()
                print('Native application active stop',key,run['status'],run.get('request_at'),
                      run.get('completed'),run.get('boundary'),len(run.get('files',{})),run.get('request_to_finished_ms'),run.get('request_to_join_ms'),run.get('error',''),flush=True)
        key=role+'-fresh-replay'
        dest=root/key
        try:
            out,logs,status=native.invoke(exe,source,dest,formats='JPG',workers=128,timeout=300)
            assert f'Batch workers: requested 128, started 128, input files {COUNT}' in status
            assert input_manifest(source)==before
            run={'status':'PASS','files':photo_outputs(out,expected)}
            assert len(run['files'])==COUNT*4
            run['reports']=report_outputs(logs,set(expected))
            shutil.rmtree(dest)
        except Exception as exc:
            run={'status':'FAIL','error':repr(exc),'traceback':traceback.format_exc()};failed.append(key)
        result['replay'][role]=run;save()
        print('Native application fresh replay',role,run['status'],len(run.get('files',{})),run.get('error',''),flush=True)
        for label,stopped in result['stop'].items():
            if not label.startswith(role):continue
            check={'status':'BLOCKED'}
            if stopped['status']==run['status']=='PASS':
                full=run['files']
                check=difference(stopped['files'],{k:full[k] for k in stopped['files'] if k in full})
            result['comparisons'][label]=check
            if check['status']!='PASS':failed.append(label+' subset parity')
    x,y=(result['replay'][v] for v in ROLES)
    comp=difference(x['files'],y['files']) if x['status']==y['status']=='PASS' else {'status':'BLOCKED'}
    result['comparisons']['fresh-roles']=comp
    if comp['status']!='PASS':failed.append('fresh roles')
    if not failed:verify_evidence(a.report.parent,result)
    result['status']='FAIL' if failed else 'PASS';result['failures']=failed;save()
    print('Active stop summary '+json.dumps({'status':result['status'],'failures':failed,
        'comparisons':{k:v['status'] for k,v in result['comparisons'].items()}}),flush=True)
    assert not failed,failed


def cross(root,report):
    a,b=(json.loads((root/arch/'active-stop.json').read_text(encoding='utf-8-sig')) for arch in ('x64','ARM64'))
    assert (a['architecture'],b['architecture'])==('x64','ARM64')
    for result in (a,b):verify_evidence(root/result['architecture'],result)
    checks={'inputs':difference(a['inputs'],b['inputs'])}
    for role in ROLES:
        x,y=a['replay'][role],b['replay'][role]
        checks[role]=difference(x['files'],y['files']) if x['status']==y['status']=='PASS' else {'status':'BLOCKED'}
    # Stop timing and which files were in flight are nondeterministic.
    # Compare only the full exact replay, require every native stop gate.
    failed=[k for k,v in checks.items() if v['status']!='PASS']
    result={'status':'PASS' if not failed and a['status']==b['status']=='PASS' else 'FAIL',
            'checks':checks,'failures':failed,'native_status':[a['status'],b['status']]}
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Active stop cross architecture '+json.dumps({'status':result['status'],'checks':len(checks),'failures':failed}),flush=True)
    assert result['status']=='PASS'


if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--preflight']:
        import tempfile
        with tempfile.TemporaryDirectory() as folder:preflight(Path(folder))
    elif len(sys.argv)==4 and sys.argv[1]=='--cross-arch':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:main()
