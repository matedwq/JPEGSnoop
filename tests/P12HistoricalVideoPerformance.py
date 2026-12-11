"""P1.2a5: actual historical video Batch and paired non-sparse JPEG performance."""
import argparse
from collections import Counter
import csv
import io
import json
import os
from pathlib import Path
import platform
import random
import shutil
import statistics
import subprocess
import time
import traceback
from PIL import Image
from P12HistoricalBaseline import sha,input_manifest
from P12HistoricalRepair import difference
import WindowsNativeBatchRegression as native

ROOT=Path(__file__).resolve().parents[1]
VERSIONS=('1.8.6.6','1.8.6.8')
VIDEO_CASES=((False,1,20*1024**3),(True,2,20*1024**3),(True,2,4096))
PERF_CASES=((False,1),(False,4),(False,16),(True,4))


def video_fixture(source):
    source.mkdir(parents=True)
    fixtures=ROOT/'tests/fixtures/video'
    metadata=json.loads((fixtures/'manifest.json').read_text(encoding='utf-8'))['fixtures']
    assert len(metadata)==25
    expected={}
    for row in metadata:
        name=row['name']
        raw=(fixtures/name).read_bytes()
        assert len(raw)==row['bytes'] and sha(raw)==row['sha256'] and row['decoded']
        (source/name).write_bytes(raw)
        if len(raw)>=native.MIN_BYTES:
            expected[name]=[(0,len(raw),sha(raw))]
    movie=(source/'avc.mp4').read_bytes()
    name='embedded_видео.bin'
    (source/name).write_bytes(b'\xaa'*197+movie+b'\xbb'*33+movie)
    expected[name]=[(at,len(movie),sha(movie)) for at in (197,197+len(movie)+33)]
    Image.new('RGB',(96,96),'#ffba28').save(source/'image.png')
    assert sum(map(len,expected.values()))==25
    return expected


def read_video(out,source,maximum,expected):
    manifests=list((out/'VIDEO').glob('video_parts*.tsv'))
    assert len(manifests)==1,manifests
    manifest=manifests[0]
    with manifest.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f,delimiter='\t')
        fields=reader.fieldnames
        rows=list(reader)
    groups={}
    published=set()
    references={}
    saves=Counter()
    for row in rows:
        src=native.tsv_path(row['source_file']).resolve()
        target=native.tsv_path(row['output_path']).resolve()
        assert src.parent==source.resolve() and src.is_file(),src
        assert target.is_relative_to(out.resolve()) and target.is_file(),target
        decision=row['decision']
        assert decision in ('SAVED','EXACT_DUPLICATE_REUSED'),row
        if decision=='SAVED':saves[target]+=1
        published.add(target)
        size=int(row['bytes'])
        assert native.MIN_BYTES<=size<=maximum and target.stat().st_size==size
        offset=int(row['source_offset'])+int(row['part_offset'])
        assert offset>=0 and offset+size<=src.stat().st_size
        with src.open('rb') as f:
            f.seek(offset)
            assert f.read(size)==target.read_bytes(),('alias/source bytes differ',row)
        references.setdefault(target,[]).append((src.name,int(row['source_offset']),int(row['part']),decision))
        groups.setdefault((str(src),row['group']),[]).append(row)
    # The pool is initially empty. Journal order may differ from publication
    # order, but there must be exactly one SAVED owner for each physical part.
    assert set(saves)==published and all(n==1 for n in saves.values()),('invalid saved ownership',saves)
    for target,refs in references.items():
        assert len({r[:3] for r in refs})==len(refs),('repeated occurrence/part',target,refs)
    assert set(p.resolve() for p in out.rglob('*') if p.is_file())==published|{manifest.resolve()}
    streams={};parts_manifest={}
    actual=Counter()
    for (src,group),parts in groups.items():
        parts.sort(key=lambda p:int(p['part']))
        first=parts[0]
        source_offset,total=int(first['source_offset']),int(first['stream_bytes'])
        assert len(parts)==int(first['parts'])
        cursor=0;content=bytearray();records=[]
        for index,part in enumerate(parts,1):
            assert int(part['part'])==index and int(part['part_offset'])==cursor
            assert int(part['parts'])==len(parts) and int(part['stream_bytes'])==total
            assert int(part['source_offset'])==source_offset
            target=native.tsv_path(part['output_path']).resolve()
            raw=target.read_bytes()
            assert len(raw)==int(part['bytes'])
            records.append({'part':index,'offset':cursor,'bytes':len(raw),'sha256':sha(raw),
                            'path':target.relative_to(out.resolve()).as_posix()})
            content.extend(raw);cursor+=len(raw)
        name=Path(src).name
        assert len(content)==total and bytes(content)==Path(src).read_bytes()[source_offset:source_offset+total]
        actual[(name,source_offset,total,sha(content))]+=1
        key=f'{name}@{source_offset}'
        assert key not in streams
        streams[key]={'source':name,'offset':source_offset,'bytes':total,'sha256':sha(content),
                      'format':first['format'],'codecs':first['codecs'],'structure':first['structure']}
        assert all(all(r[k]==first[k] for k in ('format','codecs','structure')) for r in parts)
        parts_manifest[key]=records
    want=Counter((name,at,size,digest) for name,spans in expected.items() for at,size,digest in spans)
    assert actual==want,('known video span difference',list((want-actual).items()),list((actual-want).items()))
    # Normalize only the physical owner's name: concurrent exact reuse
    # may select a different input's filename. Preserve every alias class,
    # every occurrence and part, and the raw physical map for audit.
    physical={}
    for target,refs in references.items():
        rel=target.relative_to(out.resolve()).as_posix()
        physical[rel]={'bytes':target.stat().st_size,'sha256':sha(target.read_bytes()),
                       'references':sorted([list(r) for r in refs])}
    canonical_parts={}
    for key,records in parts_manifest.items():
        normalized=[]
        for rec in records:
            owner=physical[rec['path']]
            normalized.append({k:v for k,v in rec.items() if k!='path'}|{
                'aliases':sorted(r[:3] for r in owner['references'])})
        canonical_parts[key]=normalized
    return streams,canonical_parts,manifest,groups,rows,fields,physical


def video_run(exe,source,dest,expected,repair,workers,maximum,assembler,evidence):
    prior=os.environ.get('JPEGSNOOP_TEST_VIDEO_MAX')
    os.environ['JPEGSNOOP_TEST_VIDEO_MAX']=str(maximum)
    try:
        out,logs,status=native.invoke(exe,source,dest,formats='VIDEO',workers=workers,auto_repair=repair)
    finally:
        if prior is None:os.environ.pop('JPEGSNOOP_TEST_VIDEO_MAX',None)
        else:os.environ['JPEGSNOOP_TEST_VIDEO_MAX']=prior
    evidence.mkdir(parents=True,exist_ok=True)
    (evidence/'status.txt').write_text(status,encoding='utf-8')
    for path in (out/'VIDEO').glob('video_parts*.tsv'):
        shutil.copyfile(path,evidence/path.name)
    (evidence/'physical-inventory.json').write_text(json.dumps(input_manifest(out),indent=2),encoding='utf-8')
    streams,parts,manifest,groups,rows,fields,physical=read_video(out,source,maximum,expected)
    # Three known identical AVC occurrences must remain distinct in the
    # occurrence ledger; at least two logical references reuse each part.
    avc_keys=['avc.mp4@0','embedded_видео.bin@197',
              'embedded_видео.bin@'+str(197+(source/'avc.mp4').stat().st_size+33)]
    assert all(k in streams for k in avc_keys)
    for record in parts[avc_keys[0]]:
        alias={tuple(x) for x in record['aliases']}
        assert all((streams[k]['source'],streams[k]['offset'],record['part']) in alias for k in avc_keys)
    reused=sum(len(v['references'])-1 for v in physical.values())
    assert reused>=2*len(parts[avc_keys[0]])
    src,group=next(k for k in groups if Path(k[0]).name=='mjpeg.avi')
    target=dest/'joined.avi'
    cmd=['powershell','-NoProfile','-ExecutionPolicy','Bypass','-File',str(assembler),
         '-Manifest',str(manifest),'-SourceFile',src,'-Group',group,'-OutputPath',str(target)]
    joined=subprocess.run(cmd,capture_output=True,timeout=30)
    assert joined.returncode==0,(joined.stdout,joined.stderr)
    assert target.read_bytes()==Path(src).read_bytes()
    refused=subprocess.run(cmd,capture_output=True,timeout=30)
    assert refused.returncode!=0 and target.read_bytes()==Path(src).read_bytes()
    if maximum==4096:
        assert len(groups[(src,group)])>1
        bad=dest/'missing.tsv'
        with bad.open('w',encoding='utf-8',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=fields,delimiter='\t');writer.writeheader()
            writer.writerows(r for r in rows if not (native.tsv_path(r['source_file']).resolve()==Path(src)
                and r['group']==group and int(r['part'])==2))
        cmd[cmd.index('-Manifest')+1]=str(bad)
        cmd[-1]=str(dest/'missing.avi')
        assert subprocess.run(cmd,capture_output=True,timeout=30).returncode!=0
        assert not (dest/'missing.avi').exists()
    assert not list(logs.rglob('*_report.txt'))
    return {'status':'PASS','streams':streams,'parts':parts,'part_count':sum(map(len,parts.values())),
            'physical_parts':physical,'unique_parts':len(physical),'reused_parts':reused,
            'joined_sha256':sha(target.read_bytes()),'overwrite_refused':True,
            'missing_part_refused':maximum==4096}


def photo_fixture(source):
    source.mkdir(parents=True)
    rng=random.Random(1869045)
    expected={}
    for i in range(24):
        im=Image.frombytes('RGB',(1536,1024),rng.randbytes(1536*1024*3))
        b=io.BytesIO();im.save(b,'JPEG',quality=92)
        jpeg=b.getvalue()
        name=f'photo{i:02}.bin'
        (source/name).write_bytes(b'GAP'.join([jpeg]*2))
        expected[name]={'bytes':len(jpeg),'sha256':sha(jpeg)}
    return expected


def photo_outputs(out,expected):
    rows={}
    counts=Counter()
    for p in out.rglob('*'):
        if not p.is_file():continue
        rel=p.relative_to(out).as_posix()
        assert rel.startswith('JPG/') and p.suffix.lower()=='.jpg',rel
        matches=[name for name in expected if '_'+name+'.' in p.name]
        assert len(matches)==1,(rel,matches)
        name=matches[0]
        engine='modern' if '.carver.export.' in p.name else 'legacy'
        assert engine=='modern' or '.legacy.export.' in p.name
        raw=p.read_bytes()
        row={'bytes':len(raw),'sha256':sha(raw)}
        assert row==expected[name],(rel,row,expected[name])
        counts[(name,engine)]+=1
        rows[rel]={'source':name,'engine':engine,**row}
    assert counts==Counter({(name,engine):2 for name in expected for engine in ('modern','legacy')})
    return rows


def performance_metrics(samples):
    med={v:statistics.median(samples[v]) for v in VERSIONS}
    paired=[b/a for a,b in zip(samples[VERSIONS[0]],samples[VERSIONS[1]])]
    ratio=med[VERSIONS[1]]/med[VERSIONS[0]]
    paired_median=statistics.median(paired)
    return {'median_seconds':med,'candidate_over_reference':ratio,'paired_ratios':paired,
            'median_paired_ratio':paired_median,'status':'REVIEW' if max(ratio,paired_median)>1.05 else 'PASS'}


def preflight(root):
    expected=video_fixture(root/'video')
    assert len(expected)==24 and sum(map(len,expected.values()))==25
    # Synthetic journal with a 2-part stream checks the same native parser,
    # including byte continuity and the missing-part negative.
    src=root/'small';src.mkdir()
    raw=b'A'*2500+b'B'*2500
    (src/'movie.bin').write_bytes(raw)
    out=root/'out';(out/'VIDEO').mkdir(parents=True)
    rows=[]
    for i in range(2):
        p=out/'VIDEO'/f'part{i+1}.mp4';p.write_bytes(raw[i*2500:(i+1)*2500])
        rows.append({'source_file':str(src/'movie.bin'),'output_path':str(p),
                     'bytes':2500,'group':'1','part':i+1,'parts':2,'part_offset':i*2500,
                     'source_offset':0,'stream_bytes':5000,'decision':'SAVED',
                     'format':'MP4','codecs':'H264','structure':'STRUCTURE_COMPLETE'})
    journal=out/'VIDEO'/'video_parts.tsv'
    def write(items):
        with journal.open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter='\t');w.writeheader();w.writerows(items)
    want={'movie.bin':[(0,5000,sha(raw))]}
    write(rows)
    assert len(read_video(out,src,4096,want)[0])==1
    def reject(items,truth=want):
        write(items)
        try:read_video(out,src,4096,truth)
        except AssertionError:pass
        else:raise AssertionError('Invalid video part ledger accepted')
    reject(rows[:-1])
    reject(rows+[rows[0]])
    # Second source with identical bytes and valid reused decisions.
    (src/'duplicate.bin').write_bytes(raw)
    reused=[dict(r,source_file=str(src/'duplicate.bin'),decision='EXACT_DUPLICATE_REUSED') for r in rows]
    both=want|{'duplicate.bin':[(0,5000,sha(raw))]}
    write(reused+rows)  # Reuse may appear before SAVED in journal.
    parsed=read_video(out,src,4096,both)
    assert len(parsed[0])==2 and len(parsed[-1])==2
    assert all(len(r['aliases'])==2 for r in parsed[1]['movie.bin@0'])
    reject(rows+[dict(r,decision='SAVED') for r in reused],both)
    reject(reused,both)
    reject(rows+reused+[reused[0]],both)
    (src/'duplicate.bin').write_bytes(b'X'+raw[1:])
    reject(rows+reused,both)
    (src/'duplicate.bin').write_bytes(raw)
    reject(rows+[dict(reused[0],part_offset=1),reused[1]],both)
    write(rows+reused)
    assert len(read_video(out,src,4096,both)[0])==2
    assert performance_metrics({VERSIONS[0]:[1,1,1],VERSIONS[1]:[1,1,1]})['status']=='PASS'
    assert performance_metrics({VERSIONS[0]:[1,1,1],VERSIONS[1]:[1.1,1.1,1.1]})['status']=='REVIEW'
    print('Video fixture hashes, exact multipart oracle and performance ratio negatives PASS')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('reference-exe','candidate-exe','root','report','reference-source'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args();root=a.root.resolve();root.mkdir(parents=True,exist_ok=False)
    a.report.parent.mkdir(parents=True,exist_ok=True)
    tools=dict(zip(VERSIONS,(a.reference_exe.resolve(),a.candidate_exe.resolve())))
    assemblers=dict(zip(VERSIONS,(a.reference_source.resolve()/'tools/Assemble-VideoParts.ps1',
        ROOT/'tools/Assemble-VideoParts.ps1')))
    result={'status':'RUNNING','architecture':a.arch,'host':platform.platform(),
            'video':{},'video_comparisons':{},'performance':{}}
    failed=[]
    def save():a.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    source=root/'video'
    expected=video_fixture(source);before=input_manifest(source)
    result['video_inputs']=before;save()
    for repair,workers,maximum in VIDEO_CASES:
        case=f'{int(repair)}-w{workers}-max{maximum}'
        for version,exe in tools.items():
            key=version+'-'+case
            try:
                run=video_run(exe,source,root/key,expected,repair,workers,maximum,assemblers[version],a.report.parent/'video-evidence'/key)
                assert input_manifest(source)==before
            except Exception as exc:
                run={'status':'FAIL','error':repr(exc),'traceback':traceback.format_exc()}
                failed.append(key)
            result['video'][key]=run;save()
            print('Historical video',key,run['status'],len(run.get('streams',{})),run.get('part_count'),run.get('unique_parts'),run.get('reused_parts'),run.get('error',''),flush=True)
        x,y=(result['video'][v+'-'+case] for v in VERSIONS)
        comp=difference({k:x[k] for k in ('streams','parts')},{k:y[k] for k in ('streams','parts')}) if x['status']==y['status']=='PASS' else {'status':'BLOCKED'}
        result['video_comparisons'][case]=comp
        if comp['status']!='PASS':failed.append(case)
    for version in VERSIONS:
        first=result['video'][version+'-0-w1-max'+str(20*1024**3)]
        for repair,workers,maximum in VIDEO_CASES[1:]:
            key=version+f'-{int(repair)}-w{workers}-max{maximum}'
            next_run=result['video'][key]
            comp=difference(first['streams'],next_run['streams']) if first['status']==next_run['status']=='PASS' else {'status':'BLOCKED'}
            result['video_comparisons'][key]=comp
            if comp['status']!='PASS':failed.append(key)
    if input_manifest(source)!=before:failed.append('video input immutability')
    photos=root/'photos';expected=photo_fixture(photos);before=input_manifest(photos)
    result['photo_inputs']=before
    result['photo_bytes']=sum(r['bytes'] for r in before.values())
    save()
    for repair,workers in PERF_CASES:
        case=f'repair{int(repair)}-w{workers}'
        run={'status':'RUNNING','samples':{v:[] for v in VERSIONS},'observations':[]}
        result['performance'][case]=run
        try:
            baseline=None
            for repeat in range(6):
                order=VERSIONS if repeat%2==0 else VERSIONS[::-1]
                for version in order:
                    dest=root/f'perf-{case}-{repeat}-{version}'
                    metrics={}
                    started=time.perf_counter()
                    out,logs,status=native.invoke(tools[version],photos,dest,formats='JPG',
                        workers=workers,auto_repair=repair,memory_metrics=metrics,
                        private_limit=768*1024*1024,timeout=300)
                    elapsed=time.perf_counter()-started
                    rows=photo_outputs(out,expected)
                    if baseline is None:baseline=rows;run['files']=rows
                    assert baseline==rows,'performance output path or bytes changed'
                    assert input_manifest(photos)==before
                    assert recheck_workers(status,workers)
                    observation={'version':version,'repeat':repeat,'warmup':repeat==0,
                                 'seconds':elapsed,'memory':metrics,'outputs':len(rows)}
                    run['observations'].append(observation)
                    if repeat:run['samples'][version].append(elapsed)
                    save()
                    print('Historical perf',case,version,repeat,round(elapsed,4),metrics['peak_private_bytes'],flush=True)
                    shutil.rmtree(dest)
            run.update(performance_metrics(run['samples']))
            # Short samples remain explicit diagnostic REVIEWs. The full
            # balanced same-binary controlled matrix is the timing gate.
            # Functional exceptions and video failures remain hard failures.
            if run['status'] not in ('PASS','REVIEW'):failed.append(case)
        except Exception as exc:
            run['status']='FAIL';run['error']=repr(exc);run['traceback']=traceback.format_exc();failed.append(case)
        save()
        print('Historical perf summary',case,run['status'],json.dumps({k:run.get(k) for k in ('median_seconds','candidate_over_reference','median_paired_ratio','error')}),flush=True)
    result['short_timing_reviews']=[k for k,r in result['performance'].items() if r['status']=='REVIEW']
    result['short_timing_scope']='diagnostic only; mandatory balanced timing gate in P12HistoricalTimingControl.py'
    result['status']='FAIL' if failed else 'PASS';result['failures']=failed
    save()
    print('Historical video/performance summary '+json.dumps({'status':result['status'],'failures':failed,
        'video':{k:v['status'] for k,v in result['video'].items()},
        'video_comparisons':{k:v['status'] for k,v in result['video_comparisons'].items()},
        'performance':{k:v['status'] for k,v in result['performance'].items()}}),flush=True)
    assert not failed,failed


def recheck_workers(status,workers):
    import re
    return bool(re.search(r'Batch workers: requested '+str(workers)+r', started '+str(workers)+r', input files 24\b',status))


def cross(root,report):
    a,b=(json.loads((root/arch/'video-performance.json').read_text(encoding='utf-8-sig')) for arch in ('x64','ARM64'))
    assert (a['architecture'],b['architecture'])==('x64','ARM64')
    checks={k:difference(a[k],b[k]) for k in ('video_inputs','photo_inputs')}
    for section,fields in [('video',('streams','parts','joined_sha256')),('performance',('files',))]:
        for key in sorted(set(a[section])|set(b[section])):
            x,y=a[section].get(key,{}),b[section].get(key,{})
            checks[section+':'+key]=difference({k:x[k] for k in fields},{k:y[k] for k in fields}) if all(k in x and k in y for k in fields) else {'status':'BLOCKED'}
    failed=[k for k,v in checks.items() if v['status']!='PASS']
    result={'status':'PASS' if not failed else 'FAIL','checks':checks,'failures':failed,
            'native_status':[a['status'],b['status']],'scope':'output identity only, not speed across different hosts'}
    report.parent.mkdir(parents=True,exist_ok=True);report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Video/performance cross architecture '+json.dumps({'status':result['status'],'checks':len(checks),'failures':failed}),flush=True)
    assert not failed,failed


if __name__=='__main__':
    import sys
    if len(sys.argv)==4 and sys.argv[1]=='--cross-arch':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:main()
