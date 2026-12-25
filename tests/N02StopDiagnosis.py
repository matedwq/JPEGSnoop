#!/usr/bin/env python3
"""Bounded diagnostic of the recurring frozen-reference Stop failure.
Run the exact retained observer executables in four predeclared paired trials.
The historical strict Stop gate remains unchanged, and this diagnostic is not
a substitute for the full ownership/timing qualification.
"""
import argparse, json, os, re, shutil, threading, time
from pathlib import Path
import NativeApplicationActiveStop as stop
import WindowsNativeBatchRegression as native
from P7ProductBatch import info, manifest, save
from N02StableComparison import source_scope, PRODUCER, RUN, revision

PLAN=('reference','candidate','candidate','reference','candidate','reference','reference','candidate')
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def capture_status(status):
    request=re.findall(r'^NATIVE_STOP_REQUEST current=(\d+) total=(\d+)$',status,re.M)
    done=re.findall(r'Stopped by user after (\d+) of (\d+) input files\. Existing exports and reports were preserved\.',status)
    assert len(request)==1 and done and len(set(done))==1
    at,total=map(int,request[0]);completed,n=map(int,done[0])
    assert total==n==stop.COUNT and 0<at<total and at<=completed<=total
    return at,completed
def run_one(exe,source,dest,expected,folder):
    dest.mkdir();out=dest/'EXTRACTED';logs=dest/'logs';out.mkdir();logs.mkdir()
    folder.mkdir(parents=True)
    statusfile=dest/'native_status.txt';timeline=[];finished=threading.Event()
    errors=[]
    start=time.perf_counter()
    def monitor():
        try:
            while not finished.is_set():
                try:raw=statusfile.read_bytes()
                except (FileNotFoundError,PermissionError):raw=b''
                marker=re.search(rb'NATIVE_STOP_REQUEST current=(\d+) total=(\d+)',raw)
                # Diagnostic samples only, not an atomic snapshot or a substitute
                # for the original strict completion/output oracle.
                count=sum(p.is_file() and p.suffix.lower()=='.jpg' and '.writing.' not in p.name.lower()
                          for p in (out/'JPG').glob('*.jpg'))
                timeline.append({'ms':round((time.perf_counter()-start)*1000,3),
                    'published_jpg_count_observed':count,'stop_marker_visible':bool(marker),
                    'status_bytes':len(raw)})
                finished.wait(.05)
        except BaseException as exc:errors.append(repr(exc))
    thread=threading.Thread(target=monitor);thread.start()
    variable='JPEGSNOOP_TEST_ACTIVE_STOP';prior=os.environ.get(variable);os.environ[variable]='1'
    metrics={}
    try:
        proc=native.run_with_windows_memory([str(exe),str(source),str(logs),str(out),'JPG','128','0','0',str(statusfile)],
                                            300,metrics,stop.LIMIT)
    finally:
        finished.set();thread.join()
        if prior is None:os.environ.pop(variable,None)
        else:os.environ[variable]=prior
        save(folder/'timeline.json',timeline)
        if statusfile.exists():shutil.copyfile(statusfile,folder/'status.txt')
    assert not errors and timeline and proc.returncode==0,(errors,proc.returncode)
    text=(folder/'status.txt').read_text(encoding='utf-8')
    at,completed=capture_status(text)
    strict=None
    try:strict=stop.stop_status(text,128,stop.COUNT);verdict='PASS'
    except AssertionError:
        # Keep original gate failed. Validate the rest of the report without
        # changing its actual text or treating all-complete as a valid Stop.
        assert completed==stop.COUNT
        verdict='FAIL_COMPLETED_ALL'
    rows,names=stop.subset_outputs(out,expected,completed)
    reports=stop.report_outputs(logs,names)
    assert not any('.writing' in p.name for p in dest.rglob('*'))
    first=next((r for r in timeline if r['stop_marker_visible']),None)
    before=[r for r in timeline if not r['stop_marker_visible']]
    result={'strict_stop_status':verdict,'request_at':at,'completed':completed,'total':stop.COUNT,
            'strict_state':strict,'first_visible_stop_sample':first,'last_sample_before_visible_stop':before[-1] if before else None,
            'exact_completed_exports':len(rows),'reports':len(reports),'memory':metrics,
            'status_identity':info(folder/'status.txt'),'timeline_identity':info(folder/'timeline.json')}
    save(folder/'result.json',result)
    return result
def main(out,prior):
    source_scope();out.mkdir(parents=True,exist_ok=False)
    before=load(prior/'qualification/before.json');after=load(prior/'qualification/after.json')
    assert before['context']['source_sha']==after['context']['source_sha']==PRODUCER
    assert str(before['context']['run_id'])==str(after['context']['run_id'])==RUN
    assert before['lane']==after['lane']=='x64' and after['before']==info(prior/'qualification/before.json')
    assert after['status']=='BLOCKED'
    historical=load(prior/'active-stop.json')
    assert info(prior/'active-stop.json')==after['files']['active-stop.json']
    assert historical['status']=='FAIL' and historical['failures']==['reference-w128-repair0','reference-w128-repair0 subset parity']
    shutil.copyfile(prior/'active-stop.json',out/'previous-active-stop.json')
    shutil.copyfile(prior/'reference-w128-repair0-stop-status.txt',out/'previous-reference-failed-status.txt')
    shutil.copyfile(prior/'qualification/before.json',out/'previous-before.json')
    shutil.copyfile(prior/'qualification/after.json',out/'previous-after.json')
    images={}
    for role,name in (('reference','LegacyForensic'),('candidate','NativeApplicationBatchCli')):
        row=after['binaries'][name];path=prior/row['retained_path']
        assert info(path)==row['identity']
        target=out/(role+'.exe');shutil.copyfile(path,target);images[role]=target
    source=out/'inputs';expected=stop.fixture(source);original=manifest(source)
    report={'status':'DIAGNOSTIC_RUNNING','release_ready':False,'producer':PRODUCER,'run':RUN,'commit':revision(),
            'plan':list(PLAN),'inputs':original,'binaries':{r:info(p) for r,p in images.items()},'trials':[]}
    save(out/'report.json',report)
    for i,role in enumerate(PLAN):
        label=f'{i:02}-{role}';dest=out/'work'
        row=run_one(images[role],source,dest,expected,out/'trials'/label)
        assert manifest(source)==original and info(images[role])==report['binaries'][role]
        report['trials'].append({'role':role,'label':label,**row});save(out/'report.json',report)
        print(json.dumps({'role':role,'trial':i,**{k:row[k] for k in ('strict_stop_status','request_at','completed','first_visible_stop_sample','last_sample_before_visible_stop')}}),flush=True)
        shutil.rmtree(dest)
    report['status']='DIAGNOSTIC_COMPLETE_NOT_QUALIFICATION'
    report['strict_failures']=[r['label'] for r in report['trials'] if r['strict_stop_status']!='PASS']
    save(out/'report.json',report)
    print(json.dumps({'status':report['status'],'trials':len(PLAN),'strict_failures':report['strict_failures'],'release_ready':False}),flush=True)
    # A repeated all-complete reference run remains a failure, not a PASS.
    assert not report['strict_failures'],report['strict_failures']
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--prior',type=Path,required=True)
    a=p.parse_args();main(a.out.resolve(),a.prior.resolve())
