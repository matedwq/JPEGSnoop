#!/usr/bin/env python3
"""Fixed damaged cohort, existing repair verifier returns, exact previous Batch comparison."""
import argparse, collections, json, os, shutil, struct, subprocess
from pathlib import Path, PureWindowsPath
from N02ActualCallEvidence import binary, original_outputs, info, manifest, retain, rows, load, save
PARENT='6d525d871fe5772d3d49db4e6c0f2512e0302aab'
RUN='51723234764'
LANES=('x64','ARM64')
ENV='JPEGSNOOP_TEST_REPAIR_CHECKS'
EXPECTED={'jpeg-auto':('JPEG',0,4),'jpeg-standalone':('JPEG',4,3),
          'png':('PNG',0,1),'webp':('WEBP',0,1),'tiff':('TIFF',0,1),
          'dng':('DNG',0,1),'raw':('NEF',0,1),'heif':('HEIC',0,1),
          'bmp':('BMP',0,1),'gif':('GIF',0,1),'jxl':('JXL',0,0)}
def dangling(data):
    b=bytearray(data)
    assert b[:4]==b'II*\0'
    ifd=struct.unpack_from('<I',b,4)[0]
    count=struct.unpack_from('<H',b,ifd)[0]
    offset=ifd+2+12*count
    assert struct.unpack_from('<I',b,offset)[0]==0
    struct.pack_into('<I',b,offset,0xffffff00)
    return bytes(b)
def fixtures(root,blobs):
    from P12HistoricalRepair import fixture
    from P12HistoricalMedia import samples
    from PngRecoveryRealSmoke import break_idat_crc
    from WebpRecoveryRealSmoke import patch_riff_size
    from ExtraImageRecoveryRealSmoke import box
    groups=samples(); photos=groups['images'][1]
    raw=groups['raw'][1]['NEF']; heif=groups['heif'][1]['HEIC']
    broken=bytearray(heif); at=heif.index(b'mdat')-4
    assert struct.unpack_from('>I',heif,at)[0]==len(heif)-at
    struct.pack_into('>I',broken,at,len(heif)-at+150)
    bmp=bytearray(photos['BMP'])
    assert struct.unpack_from('<I',bmp,2)[0]==len(bmp)
    struct.pack_into('<I',bmp,2,len(bmp)-2)
    assert photos['GIF'][-1:]==b'\x3b'
    jxl=b'\0\0\0\x0cJXL \r\n\x87\n'+box('ftyp',b'jxl \0\0\0\0jxl ')+box('jxlc',b'\xff\x0a'+b'\xab'*4096)
    jpeg=root/'jpeg'; fixture(jpeg)
    result={'jpeg-auto':('JPG',jpeg,None),'jpeg-standalone':('JPG',jpeg,None)}
    for name,formats,damaged,fixed in (
       ('png','PNG',break_idat_crc(photos['PNG']),photos['PNG']),
       ('webp','WEBP',patch_riff_size(photos['WEBP'],64),photos['WEBP']),
       ('tiff','TIFF',dangling(photos['TIFF']),photos['TIFF']),
       ('dng','DNG',dangling(photos['DNG']),photos['DNG']),
       ('raw','NEF',dangling(raw),raw),
       ('heif','HEIC',bytes(broken),heif),
       ('bmp','BMP',bytes(bmp),photos['BMP']),
       ('gif','GIF',photos['GIF'][:-1],photos['GIF']),
       ('jxl','JXL',jxl,None)):
        assert len(damaged)>=2048
        folder=root/name;folder.mkdir();(folder/(name+'.bin')).write_bytes(damaged)
        truth=None
        if fixed is not None:
            proof=root/(name+'-expected');proof.mkdir();(proof/'fixed.bin').write_bytes(fixed)
            truth=retain(proof,blobs)['fixed.bin']
        result[name]=(formats,folder,truth)
    assert set(result)==set(EXPECTED)
    return result

def observe(exe,source,dest,folder,blobs,formats,standalone,repair,enabled):
    from WindowsNativeBatchRegression import invoke
    from NativeApplicationValidation import public_summary,counters
    folder.mkdir(parents=True);event=folder/'repair.jsonl'
    old=os.environ.get(ENV)
    try:
        if enabled:os.environ[ENV]=str(event.resolve())
        else:os.environ.pop(ENV,None)
        out,logs,status=invoke(exe,source,dest,formats=formats,workers=1,
            auto_repair=repair and not standalone,repair_existing=standalone,timeout=300)
    finally:
        if old is None:os.environ.pop(ENV,None)
        else:os.environ[ENV]=old
    assert event.exists()==enabled
    shutil.copyfile(dest/'native_status.txt',folder/'status.txt')
    result={'exe':info(exe),'inputs':retain(source,blobs),'outputs':retain(out,blobs),
            'logs':retain(logs,blobs),'summary':public_summary(status),'statistics':counters(status),
            'event':info(event) if enabled else None,'status':info(folder/'status.txt'),
            'source_root':str(source.resolve()),'output_root':str(out.resolve())}
    shutil.rmtree(dest);save(folder/'observation.json',result)
    return result

def check(folder,label,blobs,truth):
    family,source_count,candidate_count=EXPECTED[label]
    roles=('reference','observed') if label=='jpeg-standalone' else ('reference','observed','off')
    records={role:load(folder/role/'observation.json') for role in roles}
    a,b=records['reference'],records['observed']
    for role,r in records.items():
        assert info(folder/role/'status.txt')==r['status']
        for field in ('inputs','outputs','logs'):
            for row in r[field].values():assert info(blobs/row['sha256'])==row
    for field in ('inputs','outputs','logs','summary','statistics'):
        assert a[field]==b[field],(label,field)
    assert a['event'] is None and info(folder/'observed/repair.jsonl')==b['event']
    events=rows(folder/'observed/repair.jsonl')
    assert len(events)==source_count+candidate_count,(label,events)
    expected={k:v for k,v in [('SOURCE',source_count),('CANDIDATE',candidate_count)] if v}
    assert collections.Counter(e['phase'] for e in events)==expected
    original_root=PureWindowsPath(b['source_root'] if label=='jpeg-standalone' else b['output_root'])
    original_names=b['inputs'] if label=='jpeg-standalone' else original_outputs(b['outputs'])
    for e in events:
        assert set(e)=={'family','phase','original','checked','status','backend'}
        assert e['family']==family and e['status']
        rel=PureWindowsPath(e['original']).relative_to(original_root).as_posix()
        assert rel in original_names
        checked=PureWindowsPath(e['checked'])
        if e['phase']=='SOURCE':assert checked==PureWindowsPath(e['original'])
        else:
            assert checked!=PureWindowsPath(e['original'])
            assert checked.is_relative_to(PureWindowsPath(b['output_root']))
        if family=='JPEG':
            assert e['backend']
            if e['phase']=='CANDIDATE':assert e['status']=='DECODE_OK' and e['backend']=='WIC_OK'
        elif family=='HEIC':assert e['backend'] in ('WIC','NONE','LIBHEIF')
        else:assert e['backend']==''
    if 'off' in records:
        c=records['off']
        assert c['inputs']==b['inputs'] and c['exe']==b['exe']
        assert original_outputs(c['outputs'])==original_outputs(b['outputs'])
        assert info(folder/'off/repair.jsonl')==c['event'] and not rows(folder/'off/repair.jsonl')
    originals=original_outputs(b['outputs'])
    repaired={k:v for k,v in b['outputs'].items() if k not in originals and not k.endswith('.tsv')}
    if truth:
        assert info(blobs/truth['sha256'])==truth
        assert len(originals)==1 and list(originals.values())==list(b['inputs'].values())
        assert len(repaired)<=1 and all(v==truth for v in repaired.values())
        if events[0]['status']=='DECODE_OK':assert len(repaired)==1
    if label=='jpeg-auto':assert len(originals)==6 and len(repaired)==4
    if label=='jpeg-standalone':assert not originals and len(repaired)==3
    if label=='jxl':assert len(originals)==1 and list(originals.values())==list(b['inputs'].values()) and not repaired
    return {'source_checks':source_count,'candidate_checks':candidate_count,
            'statuses':dict(collections.Counter(e['status'] for e in events)),
            'published_repairs':len(repaired),'originals':len(originals),'exact_baseline':True}

def replay(out,lane):
    r=load(out/'report.json');assert r['lane']==lane and r['baseline_run']==RUN and r['baseline_commit']==PARENT
    assert binary(out/'reference.exe',lane)==r['reference'] and binary(out/'candidate.exe',lane)==r['candidate']
    before=load(out/'baseline-before.json');after=load(out/'baseline-after.json')
    assert before['context']==after['context'] and before['context']['source_sha']==PARENT and before['context']['run_id']==RUN
    assert before['lane']==after['lane']==lane and before['sources']==after['sources']
    assert after['before']==info(out/'baseline-before.json') and not after['errors'] and after['previous_job_status']=='success'
    assert r['reference']==after['binaries']['NativeApplicationBatchCli']['identity']
    assert set(r['cases'])==set(EXPECTED)
    for label,v in r['cases'].items():
        folder=out/'cases'/label
        assert check(folder,label,out/'blobs',v['truth'])==v['result']
        for role in ('reference','observed') if label=='jpeg-standalone' else ('reference','observed','off'):
            assert load(folder/role/'observation.json')['exe']==r['reference' if role=='reference' else 'candidate']
    return {'status':'PASS_N0_2B2B_REPAIR_REVALIDATION','lane':lane,'cases':len(EXPECTED),
        'source_checks':sum(v['result']['source_checks'] for v in r['cases'].values()),
        'candidate_checks':sum(v['result']['candidate_checks'] for v in r['cases'].values())}

def collect(out,baseline,exe,lane):
    assert os.name=='nt' and os.environ.get('RUNNER_ARCH','').upper()==lane.upper()
    out.mkdir();blobs=out/'blobs';blobs.mkdir()
    shutil.copyfile(baseline/'qualification/before.json',out/'baseline-before.json')
    shutil.copyfile(baseline/'qualification/after.json',out/'baseline-after.json')
    after=load(out/'baseline-after.json')
    ref=out/'reference.exe';candidate=out/'candidate.exe'
    shutil.copyfile(baseline/after['binaries']['NativeApplicationBatchCli']['retained_path'],ref)
    shutil.copyfile(exe,candidate)
    assert binary(ref,lane)==after['binaries']['NativeApplicationBatchCli']['identity']
    r={'lane':lane,'baseline_commit':PARENT,'baseline_run':RUN,'reference':info(ref),'candidate':binary(candidate,lane),
       'commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'cases':{}}
    root=out/'fixtures';root.mkdir();cases=fixtures(root,blobs)
    dest=out/'same-output-path'
    for label,(formats,source,truth) in cases.items():
        before=manifest(source);standalone=label=='jpeg-standalone';folder=out/'cases'/label
        roles=[('reference',ref,True,False),('observed',candidate,True,True)]
        if not standalone:roles.append(('off',candidate,False,True))
        for role,image,repair,enabled in roles:
            observe(image,source,dest,folder/role,blobs,formats,standalone,repair,enabled)
            assert manifest(source)==before
        result=check(folder,label,blobs,truth)
        r['cases'][label]={'truth':truth,'result':result};save(out/'report.json',r)
        print(json.dumps({'case':label,**result}),flush=True)
    print(json.dumps(replay(out,lane)),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('collect','replay'))
    p.add_argument('--out',type=Path,required=True);p.add_argument('--baseline',type=Path);p.add_argument('--exe',type=Path)
    p.add_argument('--lane',choices=LANES);a=p.parse_args()
    if a.mode=='collect':collect(a.out.resolve(),a.baseline.resolve(),a.exe.resolve(),a.lane)
    else:
        reports=[replay(a.out/lane,lane) for lane in LANES]
        assert all(reports[0][k]==reports[1][k] for k in ('cases','source_checks','candidate_checks'))
        print(json.dumps({'status':'PASS_N0_2B2B_CROSS_REPLAY','lanes':reports}))
