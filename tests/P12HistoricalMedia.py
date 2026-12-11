"""P1.2a4: extended media originals and exact 64-bit JPEG Batch offsets."""
import argparse
from collections import Counter
import io
import json
from pathlib import Path
import random
import re
import time
import traceback
from PIL import Image, ImageFile
from NoLossBaselineRegression import fixture_images
from RawBoundedTraversalRegression import ALL_RAW,simple_raw,raf_raw,cr3_raw
from HeifAvifRecoveryRealSmoke import box,brand,iloc_absolute
from ExtraRecoveryRegression import j2k,jp2
from P12HistoricalBaseline import sha,input_manifest
from P12HistoricalRepair import difference
import WindowsNativeBatchRegression as native


def samples():
    rng=random.Random(186904)
    image=Image.frombytes('RGB',(96,80),rng.randbytes(96*80*3))
    next_frame=Image.frombytes('RGB',(96,80),rng.randbytes(96*80*3))
    def encode(fmt,**kw):
        b=io.BytesIO();image.save(b,fmt,**kw);return b.getvalue()
    photos={
        'PNG':encode('PNG'),
        'APNG':encode('PNG',save_all=True,append_images=[next_frame],duration=[110,130],loop=0),
        'WEBP':encode('WEBP',lossless=True),
        'WEBP_ANIM':encode('WEBP',lossless=True,save_all=True,append_images=[next_frame],duration=[110,130],loop=0),
        'TIFF':encode('TIFF'),
        'DNG':encode('TIFF',tiffinfo={50706:b'\x01\x07\x01\x00'}),
        'BMP':encode('BMP'),
        'GIF':encode('GIF',save_all=True,append_images=[next_frame],duration=[110,130],loop=0),
    }
    raw={kind:(raf_raw() if kind=='RAF' else cr3_raw() if kind=='CR3' else simple_raw(kind)) for kind in ALL_RAW}
    def iso(major):
        media=bytes((i*19+3)%251 for i in range(4096))
        ftyp=brand(major,(major,'mif1') if major!='mif1' else ('mif1',))
        meta=box('meta',b'\0'*4+iloc_absolute(0,len(media)))
        meta=box('meta',b'\0'*4+iloc_absolute(len(ftyp)+len(meta)+8,len(media)))
        return ftyp+meta+box('mdat',media)
    heif={'HEIC':iso('heic'),'HEIF':iso('mif1'),'AVIF':iso('avif')}
    # Real encoded JP2 image contains the independent J2K stream.
    jpeg2000={'JP2':jp2(j2k(b'P'))}
    groups={'images':('PNG,APNG,WEBP,TIFF,DNG,BMP,GIF',photos),
            'raw':(','.join(ALL_RAW),raw),
            'heif':('HEIC,HEIF,AVIF',heif),
            'jpeg2000':('JP2,J2K',jpeg2000)}
    for formats,items in groups.values():
        assert all(native.MIN_BYTES<=len(data)<=native.MAX_BYTES for data in items.values())
    return groups


def media_truth(items):
    expected={}
    for label,data in items.items():
        source=label.lower()+'.bin'
        expected[source]=[(0,len(data),sha(data))]
        if label=='JP2':
            stream=j2k(b'P')
            expected[source].append((data.index(stream),len(stream),sha(stream)))
    return expected


def decoded_frames(data,label):
    """Static Pillow plugins may omit n_frames; never skip their pixel decode."""
    assert not ImageFile.LOAD_TRUNCATED_IMAGES
    expected=2 if label in ('APNG','WEBP_ANIM','GIF') else 1
    with Image.open(io.BytesIO(data)) as im:
        count=getattr(im,'n_frames',1)
        assert count==expected,(label,count,expected)
        frames=[]
        for i in range(count):
            im.seek(i)
            im.load()
            frames.append({'size':list(im.size),'rgba_sha256':sha(im.convert('RGBA').tobytes())})
        assert len(frames)==expected
        return frames


def media_rows(out,items):
    sources={k.lower()+'.bin':v for k,v in items.items()}
    expected=media_truth(items)
    rows={};actual=Counter();issues=[]
    journals={}
    for p in sorted(out.rglob('*')):
        if not p.is_file():continue
        rel=p.relative_to(out).as_posix()
        data=p.read_bytes()
        if p.suffix.lower()=='.tsv' and p.name.startswith('jpeg2000_occurrences'):
            import csv
            with p.open(encoding='utf-8-sig',newline='') as f:
                records=[]
                for row in csv.DictReader(f,delimiter='\t'):
                    source=native.tsv_path(row['source_file']).name
                    target=native.tsv_path(row['output_path'])
                    assert target.resolve().is_relative_to(out.resolve())
                    offset,size=int(row['source_offset']),int(row['bytes'])
                    assert source in sources and target.read_bytes()==sources[source][offset:offset+size]
                    records.append({'source':source,'offset':offset,'bytes':size,
                                    'output':target.relative_to(out.resolve()).as_posix(),'decision':row['decision']})
                journals[rel]=sorted(records,key=lambda r:(r['source'],r['offset'],r['output']))
            continue
        names=[name for name in sources if '_'+name+'.' in p.name]
        row={'bytes':len(data),'sha256':sha(data),'folder':p.relative_to(out).parts[0]}
        rows[rel]=row
        if len(names)!=1:
            issues.append({'path':rel,'reason':'source ambiguous','matches':names});continue
        name=names[0];row['source']=name
        hits=[at for at,size,digest in expected[name] if size==len(data) and digest==sha(data)
              and sources[name][at:at+size]==data]
        row['offsets']=hits
        if len(hits)!=1 or '.writing' in rel or not native.MIN_BYTES<=len(data)<=native.MAX_BYTES:
            issues.append({'path':rel,'reason':'unexpected or altered original','offsets':hits});continue
        label=name[:-4].upper()
        allowed={'APNG':{'APNG','PNG'},'WEBP_ANIM':{'WEBP'},'JP2':{'JP2','J2K'}}.get(label,{label})
        if row['folder'] not in allowed:
            issues.append({'path':rel,'reason':'wrong format folder','allowed':sorted(allowed)})
        if label=='JP2':
            assert row['folder']==('JP2' if hits[0]==0 else 'J2K')
        actual[(name,hits[0],len(data),sha(data))]+=1
        # Complete decoder oracle for real standard image fixtures, not
        # a claim of RAW sensor or structural HEIF pixel reconstruction.
        if label in ('PNG','APNG','WEBP','WEBP_ANIM','TIFF','DNG','BMP','GIF','JP2'):
            try:
                row['frames']=decoded_frames(data,label)
                assert row['frames']==decoded_frames(sources[name][hits[0]:hits[0]+len(data)],label)
            except Exception as exc:
                issues.append({'path':rel,'reason':'independent frame decode failed','error':repr(exc)})
    want=Counter((name,at,size,digest) for name,items in expected.items() for at,size,digest in items)
    if actual!=want:
        issues.append({'reason':'known object inventory mismatch',
                       'missing':[list(k)+[v] for k,v in (want-actual).items()],
                       'extra':[list(k)+[v] for k,v in (actual-want).items()]})
    return rows,journals,issues


def preflight_media(root):
    """Exercise actual inventory oracle with synthetic known outputs, not Batch."""
    import csv
    groups=samples()
    for group,(_,items) in groups.items():
        out=root/group
        out.mkdir(parents=True)
        journal_rows=[]
        expected_frames={}
        for label,data in items.items():
            source=label.lower()+'.bin'
            payloads=[(label,data,0)]
            if label=='JP2':
                stream=j2k(b'P')
                payloads.append(('J2K',stream,data.index(stream)))
            for index,(fmt,raw,at) in enumerate(payloads):
                folder='WEBP' if fmt=='WEBP_ANIM' else fmt
                path=out/folder/f'00000001_{source}.export.{index:04d}.{folder.lower()}'
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(raw)
                if group in ('images','jpeg2000'):
                    expected_frames[path.relative_to(out).as_posix()]=2 if label in ('APNG','WEBP_ANIM','GIF') else 1
                if group=='jpeg2000':
                    journal_rows.append({'source_file':str(root/source),'output_path':str(path.resolve()),
                                         'source_offset':at,'bytes':len(raw),'decision':'SAVED'})
        if journal_rows:
            with (out/'jpeg2000_occurrences.tsv').open('w',encoding='utf-8',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=list(journal_rows[0]),delimiter='\t')
                writer.writeheader();writer.writerows(journal_rows)
        rows,journals,issues=media_rows(out,items)
        assert not issues,issues
        assert len(rows)==sum(len(v) for v in media_truth(items).values())
        assert {k:len(v['frames']) for k,v in rows.items() if 'frames' in v}==expected_frames
        if group=='jpeg2000':
            assert len(journals)==1 and len(next(iter(journals.values())))==2
        if group=='images':
            # Missing and corrupted files must still fail independent truth.
            bmp=next(p for p in out.rglob('*.bmp'))
            raw=bmp.read_bytes()
            bmp.unlink()
            assert media_rows(out,items)[2]
            bmp.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
            assert media_rows(out,items)[2]
            bmp.write_bytes(raw)
            assert not media_rows(out,items)[2]
            try:decoded_frames(items['BMP'],'APNG')
            except AssertionError:pass
            else:raise AssertionError('Static image accepted as two-frame animation')
    print('Media inventory oracle: 22 outputs, static/animated frame counts, JP2/J2K journal, missing/corrupt negatives PASS')


def sparse_run(exe,root):
    root.mkdir()
    inputs=root/'inputs';inputs.mkdir()
    first=fixture_images()['jpeg']
    b=io.BytesIO()
    with Image.open(io.BytesIO(first)) as im:
        im.transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(b,'JPEG',quality=91)
    second=b.getvalue()
    assert sha(first)!=sha(second)
    spans=[((1<<32)-len(first)//2,first),((1<<32)+(1<<20)-2,second)]
    source=inputs/'sparse64.bin'
    allocated=native.write_windows_sparse(source,spans)
    logical=spans[-1][0]+len(second)
    def verify_spans():
        assert source.stat().st_size==logical
        with source.open('rb') as f:
            for at,data in spans:
                f.seek(at);assert f.read(len(data))==data
            for at in (0,1<<30,spans[0][0]-32,spans[1][0]-32):
                f.seek(at);assert f.read(32)==bytes(32)
    verify_spans()
    metrics={}
    out,logs,status=native.invoke(exe,inputs,root/'batch',formats='JPG',workers=1,
        memory_metrics=metrics,private_limit=384*1024*1024,timeout=300)
    verify_spans()
    expected=Counter((len(data),sha(data)) for _,data in spans)
    files=native.originals(out)
    rows={}
    for engine,marker in [('modern','carver'),('legacy','legacy')]:
        found=sorted(p for p in files if '.'+marker+'.export.' in p.name)
        assert Counter((p.stat().st_size,sha(p.read_bytes())) for p in found)==expected
        for p in found:
            raw=p.read_bytes()
            at=next(at for at,data in spans if data==raw)
            if engine=='legacy':
                m=re.search(r'\.at([0-9A-Fa-f]{16})\.legacy\.export\.',p.name)
                assert m and int(m[1],16)==at
            rows[p.relative_to(out).as_posix()]={'engine':engine,'offset':at,'bytes':len(raw),'sha256':sha(raw)}
    assert len(rows)==len(files)==4
    reports=list(logs.rglob('*_report.txt'))
    assert len(reports)==1
    ranges=[tuple(map(int,m)) for m in re.findall(r'^EOI_FOUND_NOT_PIXEL_VERIFIED start=(\d+) end=(\d+) bytes=(\d+)',
        reports[0].read_text(encoding='utf-8-sig'),re.M)]
    assert Counter(ranges)==Counter((at,at+len(data),len(data)) for at,data in spans)
    modern=sorted((k,v) for k,v in rows.items() if v['engine']=='modern')
    assert [(v['offset'],v['offset']+v['bytes'],v['bytes']) for k,v in modern]==ranges
    assert re.search(r'files 1, modern JPEG 2, legacy JPEG 2, repaired 0',status)
    return {'status':'PASS','logical_bytes':logical,'allocated_bytes':allocated,'memory':metrics,
            'files':rows,'modern_ranges':ranges,'input_spans_verified_before_after':True,
            'scope':'known spans and zero sentinels checked, not full logical source digest'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('reference-exe','candidate-exe','root','report'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args();root=a.root.resolve();root.mkdir(parents=True,exist_ok=False)
    a.report.parent.mkdir(parents=True,exist_ok=True)
    tools={'1.8.6.6':a.reference_exe.resolve(),'1.8.6.8':a.candidate_exe.resolve()}
    result={'status':'RUNNING','architecture':a.arch,'inputs':{},'runs':{},'comparisons':{},'sparse':{}}
    failed=[]
    def save():a.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    save()
    for group,(formats,items) in samples().items():
        source=root/group/'inputs';source.mkdir(parents=True)
        for label,data in items.items():(source/(label.lower()+'.bin')).write_bytes(data)
        before=input_manifest(source)
        result['inputs'][group]=before
        for workers in (1,4):
            for version,exe in tools.items():
                label=f'{group}-{version}-w{workers}'
                run={'status':'RUNNING'};result['runs'][label]=run
                try:
                    out,logs,status=native.invoke(exe,source,root/label,formats=formats,workers=workers,timeout=180)
                    (a.report.parent/(label+'-status.txt')).write_text(status,encoding='utf-8')
                    run['output_inventory']=input_manifest(out)
                    run['files'],run['journals'],run['issues']=media_rows(out,items)
                    assert not run['issues'],run['issues']
                    assert input_manifest(source)==before
                    run['status']='PASS'
                except Exception as exc:
                    run['status']='FAIL';run['error']=repr(exc);run['traceback']=traceback.format_exc();failed.append(label)
                save()
                print('Historical media',label,run['status'],len(run.get('files',{})),run.get('error',''),flush=True)
        pairs=[(f'{group}-1.8.6.6-w{n}',f'{group}-1.8.6.8-w{n}') for n in (1,4)]
        pairs.extend((f'{group}-{v}-w1',f'{group}-{v}-w4') for v in tools)
        for left,right in pairs:
            x,y=result['runs'][left],result['runs'][right]
            key=left+'__'+right
            comp=difference({k:x[k] for k in ('files','journals')},{k:y[k] for k in ('files','journals')}) if x['status']==y['status']=='PASS' else {'status':'BLOCKED'}
            result['comparisons'][key]=comp
            if comp['status']!='PASS':failed.append(key)
        if input_manifest(source)!=before:failed.append(group+' input immutability')
    for version,exe in tools.items():
        try:result['sparse'][version]=sparse_run(exe,root/('sparse-'+version))
        except Exception as exc:
            result['sparse'][version]={'status':'FAIL','error':repr(exc),'traceback':traceback.format_exc()}
            failed.append('sparse-'+version)
        save()
        r=result['sparse'][version]
        print('Historical sparse',version,r['status'],r.get('logical_bytes'),r.get('memory'),r.get('error',''),flush=True)
    x,y=(result['sparse'][v] for v in tools)
    result['comparisons']['sparse-versions']=difference({k:x[k] for k in ('logical_bytes','files','modern_ranges')},{k:y[k] for k in ('logical_bytes','files','modern_ranges')}) if x['status']==y['status']=='PASS' else {'status':'BLOCKED'}
    if result['comparisons']['sparse-versions']['status']!='PASS':failed.append('sparse-versions')
    result['status']='FAIL' if failed else 'PASS';result['failures']=failed
    save()
    print('Historical media summary '+json.dumps({'status':result['status'],'failures':failed,
        'runs':{k:{'status':v['status'],'files':len(v.get('files',{}))} for k,v in result['runs'].items()},
        'comparisons':{k:v['status'] for k,v in result['comparisons'].items()}}),flush=True)
    assert not failed,failed


def cross(root,report):
    x,y=(json.loads((root/arch/'media.json').read_text(encoding='utf-8-sig')) for arch in ('x64','ARM64'))
    assert (x['architecture'],y['architecture'])==('x64','ARM64')
    result={'status':'FAIL','comparisons':{},'native_status':[x['status'],y['status']]}
    c=result['comparisons']
    c['inputs']=difference(x['inputs'],y['inputs'])
    for key in sorted(set(x['runs'])|set(y['runs'])):
        a,b=x['runs'].get(key,{}),y['runs'].get(key,{})
        c[key]=difference({k:a[k] for k in ('files','journals')},{k:b[k] for k in ('files','journals')}) if a.get('status')==b.get('status')=='PASS' else {'status':'BLOCKED'}
    for key in sorted(set(x['sparse'])|set(y['sparse'])):
        a,b=x['sparse'].get(key,{}),y['sparse'].get(key,{})
        c['sparse-'+key]=difference({k:a[k] for k in ('logical_bytes','files','modern_ranges')},{k:b[k] for k in ('logical_bytes','files','modern_ranges')}) if a.get('status')==b.get('status')=='PASS' else {'status':'BLOCKED'}
    if x['status']==y['status']=='PASS' and all(v['status']=='PASS' for v in c.values()):result['status']='PASS'
    report.parent.mkdir(parents=True,exist_ok=True);report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Media cross architecture '+json.dumps({'status':result['status'],'checks':len(c),'failures':[k for k,v in c.items() if v['status']!='PASS']}),flush=True)
    assert result['status']=='PASS'


if __name__=='__main__':
    import sys
    if len(sys.argv)==4 and sys.argv[1]=='--cross-arch':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:main()
