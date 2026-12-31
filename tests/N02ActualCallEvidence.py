#!/usr/bin/env python3
"""N0.2b2a: compare real Batch call-boundary evidence without changing public outputs."""
import argparse, collections, json, os, shutil, struct, subprocess
from pathlib import Path, PureWindowsPath
from P7ProductBatch import info, manifest, retain
from N02RouteEvidenceReplay import REGISTRY

PARENT='a450a4ed60198afd828f01e770d999f0862baf49'
RUN='51614633518'
LANES=('x64','ARM64')
ENV='JPEGSNOOP_TEST_VALIDATION_CALLS'
GROUPS={
 'jpeg':{'JPEG':6},'png':{'PNG':1,'APNG':1},'webp':{'WEBP':2},
 'tiff-dng':{'TIFF':1,'DNG':1},'bmp-gif':{'BMP':1,'GIF':1},
 'raw':{'CAMERA_RAW':9},'heif':{'HEIC':1,'HEIF':1,'AVIF':1},
 'jpeg2000':{'JP2':1,'J2K':1},'psd-psb':{'PSD':2,'PSB':2},
}
def load(path):return json.loads(path.read_bytes())
def save(path,value):path.write_text(json.dumps(value,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def rows(path):return [json.loads(line) for line in path.read_bytes().splitlines()]
def binary(path,lane):
    raw=path.read_bytes()
    assert raw[:2]==b'MZ'
    pe=struct.unpack_from('<I',raw,60)[0]
    assert raw[pe:pe+4]==b'PE\0\0' and struct.unpack_from('<H',raw,pe+4)[0]=={'x64':0x8664,'ARM64':0xaa64}[lane]
    return info(path)

def fixture_set(root,baseline):
    from N01OrdinaryModuleCensus import fixture_set as previous
    result=previous(root)
    p=root/'psd-psb';p.mkdir()
    for name in ('psd_complete','psd_partial','psb_complete','psb_partial'):
        raw=baseline/'evidence/validation/product'/(name+'.bin')
        assert raw.is_file()
        shutil.copyfile(raw,p/(name+'.bin'))
    result['psd-psb']=('PSD,PSB',p)
    assert set(result)==set(GROUPS)
    return result

def raw_manifest(root,blobs):
    return retain(root,blobs)

def original_outputs(files):
    return {k:v for k,v in files.items()
            if not any(p.upper() in ('RECOVERED','!REPAIR') or p.upper().endswith('_RECOVERED') for p in k.split('/')[:-1])
            and not k.lower().endswith('.tsv')}

def observe(exe,source,dest,evidence,blobs,formats,repair,enabled):
    from WindowsNativeBatchRegression import invoke
    from NativeApplicationValidation import public_summary,counters
    evidence.mkdir(parents=True)
    calls=evidence/'calls.jsonl'
    old=os.environ.get(ENV)
    try:
        if enabled:os.environ[ENV]=str(calls.resolve())
        else:os.environ.pop(ENV,None)
        out,logs,status=invoke(exe,source,dest,formats=formats,workers=1,auto_repair=repair,timeout=300)
    finally:
        if old is None:os.environ.pop(ENV,None)
        else:os.environ[ENV]=old
    assert calls.exists()==enabled
    shutil.copyfile(dest/'native_status.txt',evidence/'status.txt')
    record={'exe':info(exe),'inputs':raw_manifest(source,blobs),'outputs':raw_manifest(out,blobs),
            'logs':raw_manifest(logs,blobs),'summary':public_summary(status),'statistics':counters(status),
            'status_file':info(evidence/'status.txt'),'output_root':str(out.resolve()),
            'calls':info(calls) if enabled else None}
    shutil.rmtree(dest)
    save(evidence/'observation.json',record)
    return record

def verify_case(folder,label,blobs):
    records={k:load(folder/k/'observation.json') for k in ('reference','observed','off')}
    a,b,c=(records[k] for k in ('reference','observed','off'))
    assert a['inputs']==b['inputs']==c['inputs'] and a['inputs']
    for k,r in records.items():
        assert info(folder/k/'status.txt')==r['status_file']
        for field in ('inputs','outputs','logs'):
            for entry in r[field].values():assert info(blobs/entry['sha256'])==entry
    for field in ('outputs','logs','summary','statistics'):
        assert a[field]==b[field],(label,field)
    assert a['calls'] is None
    assert b['exe']==c['exe']
    assert original_outputs(b['outputs'])==original_outputs(c['outputs'])
    assert len(original_outputs(b['outputs']))==sum(GROUPS[label].values())
    assert c['statistics']['requests']==0
    assert info(folder/'off/calls.jsonl')==c['calls'] and rows(folder/'off/calls.jsonl')==[]
    assert info(folder/'observed/calls.jsonl')==b['calls']
    events=rows(folder/'observed/calls.jsonl')
    assert all(set(e)=={'path','phase','route','verifier','status','backend','native'} for e in events)
    primary=[e for e in events if e['phase']=='PRIMARY']
    repairs=[e for e in events if e['phase']=='REPAIR_OUTCOME']
    assert len(events)==len(primary)+len(repairs)
    assert collections.Counter(e['route'] for e in primary)==GROUPS[label],(label,primary)
    root=PureWindowsPath(b['output_root'])
    def relative(event):return PureWindowsPath(event['path']).relative_to(root).as_posix()
    assert sorted(relative(e) for e in primary)==sorted(original_outputs(b['outputs']))
    service=[e for e in primary if e['native'] is not None]
    assert len(service)==b['statistics']['requests']
    assert sum(e['native']['status']=='FULL_DECODE' for e in service)==b['statistics']['complete']
    assert sum(e['native']['status']!='FULL_DECODE' for e in service)==b['statistics']['fallbacks']
    for e in primary:
        family,original,dispatch=REGISTRY[e['route']]
        assert e['status']
        if dispatch=='SERVICE':
            assert e['native'] is not None and e['backend']==''
            full=e['native']['status']=='FULL_DECODE'
            assert e['verifier']==('NATIVE' if full else original)
            if full:assert e['status']=='DECODE_OK'
            if family==7:assert e['native']['status']=='CODEC_UNAVAILABLE' and e['native']['reason']=='UNSUPPORTED_VARIANT'
        else:
            assert e['native'] is None and e['verifier']==original
            if e['route']=='JPEG':assert e['backend']
            if e['route'] in ('HEIC','HEIF','AVIF'):assert e['backend'] in ('NONE','WIC','LIBHEIF')
            if e['route']=='CAMERA_RAW':assert e['backend']==''
    if label=='jpeg':
        assert len(repairs)==6 and sorted(relative(e) for e in repairs)==sorted(relative(e) for e in primary)
        assert all(e['route']=='JPEG' and e['verifier']=='ORIGINAL_JPEG' and e['native'] is None and e['status'] for e in repairs)
        assert sum(e['status']=='REPAIRED' for e in repairs)==4
    else:assert not repairs
    return {'primary':len(primary),'service':len(service),'fallback':b['statistics']['fallbacks'],
            'repair_outcomes':len(repairs),'routes':dict(collections.Counter(e['route'] for e in primary)),
            'reported_backends':dict(collections.Counter(e['backend'] or 'UNREPORTED' for e in primary)),
            'observed_outputs':len(b['outputs']),'exact_output_and_public_log_match':True}

def replay(out,lane):
    report=load(out/'report.json')
    assert report['lane']==lane and report['baseline_run']==RUN and report['baseline_commit']==PARENT
    assert binary(out/'reference.exe',lane)==report['reference'] and binary(out/'candidate.exe',lane)==report['candidate']
    before=load(out/'baseline-before.json');after=load(out/'baseline-after.json')
    assert before['context']==after['context'] and before['context']['source_sha']==PARENT
    assert before['context']['run_id']==RUN and before['lane']==after['lane']==lane
    assert after['before']==info(out/'baseline-before.json') and before['sources']==after['sources']
    assert not after['errors'] and after['previous_job_status']=='success'
    assert report['reference']==after['binaries']['NativeApplicationBatchCli']['identity']
    assert set(report['cases'])==set(GROUPS)
    for label in GROUPS:
        result=verify_case(out/'cases'/label,label,out/'blobs')
        assert report['cases'][label]==result
        for role,identity in (('reference',report['reference']),('observed',report['candidate']),('off',report['candidate'])):
            assert load(out/'cases'/label/role/'observation.json')['exe']==identity
    return {'status':'PASS_N0_2B2A_ACTUAL_BOUNDARY_REPLAY','lane':lane,'cases':len(GROUPS),
            'primary':sum(r['primary'] for r in report['cases'].values()),
            'repair_outcomes':sum(r['repair_outcomes'] for r in report['cases'].values())}

def collect(out,baseline,exe,lane):
    assert os.name=='nt' and os.environ.get('RUNNER_ARCH','').upper()==lane.upper()
    out.mkdir(exist_ok=False)
    shutil.copyfile(baseline/'qualification/before.json',out/'baseline-before.json')
    shutil.copyfile(baseline/'qualification/after.json',out/'baseline-after.json')
    after=load(out/'baseline-after.json')
    reference=out/'reference.exe';candidate=out/'candidate.exe'
    shutil.copyfile(baseline/after['binaries']['NativeApplicationBatchCli']['retained_path'],reference)
    shutil.copyfile(exe,candidate)
    assert binary(reference,lane)==after['binaries']['NativeApplicationBatchCli']['identity']
    report={'lane':lane,'baseline_run':RUN,'baseline_commit':PARENT,'reference':info(reference),
            'candidate':binary(candidate,lane),'commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
            'cases':{}}
    fixture_root=out/'fixtures';fixture_root.mkdir()
    cases=fixture_set(fixture_root,baseline)
    blobs=out/'blobs';blobs.mkdir()
    dest=out/'same-output-path'
    for label,(formats,source) in cases.items():
        original=manifest(source)
        folder=out/'cases'/label
        for role,binary_path,repair,enabled in (('reference',reference,True,False),('observed',candidate,True,True),('off',candidate,False,True)):
            observe(binary_path,source,dest,folder/role,blobs,formats,repair,enabled)
            assert manifest(source)==original
        report['cases'][label]=verify_case(folder,label,blobs)
        save(out/'report.json',report)
        print(json.dumps({'case':label,**report['cases'][label]}),flush=True)
    print(json.dumps(replay(out,lane)),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('collect','replay'))
    p.add_argument('--out',type=Path,required=True);p.add_argument('--baseline',type=Path);p.add_argument('--exe',type=Path)
    p.add_argument('--lane',choices=LANES)
    a=p.parse_args()
    if a.mode=='collect':collect(a.out.resolve(),a.baseline.resolve(),a.exe.resolve(),a.lane)
    else:
        reports=[replay(a.out/lane,lane) for lane in LANES]
        assert reports[0]['primary']==reports[1]['primary'] and reports[0]['repair_outcomes']==reports[1]['repair_outcomes']
        print(json.dumps({'status':'PASS_N0_2B2A_CROSS_REPLAY','lanes':reports}))
