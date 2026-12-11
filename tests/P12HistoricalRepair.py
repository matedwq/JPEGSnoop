"""P1.2a2: actual historical Batch repair and independent RGB truth."""
import argparse
import io
import json
from pathlib import Path
import time
import traceback
from PIL import Image
from JpegRepairRealSmoke import remove_dht
from P12HistoricalBaseline import sha,input_manifest
import WindowsNativeBatchRegression as native

def fixture(root):
    root.mkdir(parents=True)
    im=Image.new('RGB',(93,71))
    im.putdata([((x*3+y*2)%256,(x*11+y*5)%256,(x+19*y)%256)
                for y in range(71) for x in range(93)])
    buf=io.BytesIO()
    im.save(buf,'JPEG',quality=91,subsampling=0,progressive=False)
    original=buf.getvalue()
    assert original.endswith(b'\xff\xd9')
    assert sha(original)=='c9c58698d0d62dae063f7f489725cdfad4a13212dd5d63af0dc363c70d7fc8c6'
    cases={'valid.jpg':original,'missing_eoi.jpg':original[:-2],
           'missing_dht.jpg':remove_dht(original),'missing_both.jpg':remove_dht(original)[:-2]}
    for name,raw in cases.items():
        assert native.MIN_BYTES<=len(raw)<=native.MAX_BYTES
        (root/name).write_bytes(raw)
    with Image.open(io.BytesIO(original)) as image:
        pixels=image.convert('RGB').tobytes()
    return cases,pixels

def inspect(out,cases,pixels,mode):
    rows={}
    originals={}
    repairs={}
    for p in sorted(out.rglob('*')):
        if not p.is_file():continue
        rel=p.relative_to(out).as_posix()
        assert p.suffix.lower()=='.jpg' and rel.startswith(('JPG/','JPG_RECOVERED/')),rel
        assert '.unverified' not in rel and '.writing' not in rel,rel
        names=[n for n in cases if '_'+n+'.' in p.name]
        assert len(names)==1,(rel,names)
        name=names[0]
        raw=p.read_bytes()
        row={'source':name,'sha256':sha(raw),'bytes':len(raw)}
        rows[rel]=row
        if rel.startswith('JPG/'):
            assert mode!='standalone',rel
            # Exact recovered input bytes or an exact contiguous partial range.
            offsets=[];start=0
            while True:
                offset=cases[name].find(raw,start)
                if offset<0:break
                offsets.append(offset);start=offset+1
            assert offsets,('non-source original',rel)
            assert native.MIN_BYTES<=len(raw)<=native.MAX_BYTES
            row['offsets']=offsets
            row['engine']='modern-jpeg' if '.carver.' in p.name else 'legacy-jpeg'
            originals[rel]=row
        else:
            assert mode!='off' and name!='valid.jpg',rel
            assert raw.startswith(b'\xff\xd8') and raw.endswith(b'\xff\xd9')
            with Image.open(io.BytesIO(raw)) as image:
                assert image.size==(93,71)
                decoded=image.convert('RGB').tobytes()
            assert decoded==pixels,('repair pixel mismatch',rel)
            row['pixel_sha256']=sha(decoded)
            if name=='missing_eoi.jpg':assert raw==cases['valid.jpg']
            else:
                assert sha(raw)=='ef8e192979d93bcfca3b8e967a02fe2a2ff2618806598f12c73198b19d86e538'
            repairs[rel]=row
    if mode=='standalone':
        assert len(repairs)==3 and {r['source'] for r in repairs.values()}==set(cases)-{'valid.jpg'}
    else:
        assert len(originals)==6,originals
        assert sum(r['engine']=='modern-jpeg' for r in originals.values())==4
        assert sum(r['engine']=='legacy-jpeg' for r in originals.values())==2
        assert {r['source'] for r in originals.values()}==set(cases)
        if mode=='on':
            parents={Path(k).name:r['source'] for k,r in originals.items()
                     if r['source']!='valid.jpg' and r['sha256']==sha(cases[r['source']])}
            assert set(parents.values())==set(cases)-{'valid.jpg'}
            seen=set()
            for rel,row in repairs.items():
                matched=[n for n in parents if rel.startswith('JPG_RECOVERED/'+n+'.recovered.export.')]
                assert len(matched)==1 and matched[0] not in seen,(rel,matched)
                assert parents[matched[0]]==row['source']
                seen.add(matched[0])
            assert len(repairs)==4 and seen==set(parents),(repairs,parents)
        else:assert not repairs
    return {'files':rows,'originals':originals,'repairs':repairs}

def difference(a,b):
    missing={k:v for k,v in a.items() if b.get(k)!=v}
    added={k:v for k,v in b.items() if a.get(k)!=v}
    return {'status':'PASS' if not missing and not added else 'REVIEW_DIFFERENCES',
            'missing_or_changed':missing,'added_or_changed':added}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('reference-exe','candidate-exe','root','report'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args()
    root=a.root.resolve();root.mkdir(parents=True,exist_ok=False)
    source=root/'inputs'
    cases,pixels=fixture(source)
    before=input_manifest(source)
    tools={'1.8.6.6':a.reference_exe.resolve(),'1.8.6.8':a.candidate_exe.resolve()}
    result={'status':'RUNNING','architecture':a.arch,'inputs':before,'reference_pixel_sha256':sha(pixels),
            'harnesses':{v:sha(e.read_bytes()) for v,e in tools.items()},'runs':{},'comparisons':{}}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    def save():a.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    failed=[]
    save()
    for workers in (1,2,4):
        for mode in ('off','on','standalone'):
            for version,exe in tools.items():
                label=f'{version}-w{workers}-{mode}'
                run={'status':'RUNNING'}
                result['runs'][label]=run
                dest=root/label
                try:
                    start=time.perf_counter()
                    out,logs,status=native.invoke(exe,source,dest,formats='JPG',workers=workers,
                        auto_repair=mode=='on',repair_existing=mode=='standalone',timeout=180)
                    run['seconds_diagnostic_only']=time.perf_counter()-start
                    (a.report.parent/(label+'-status.txt')).write_text(status,encoding='utf-8')
                    run['output_inventory']=input_manifest(out)
                    run['logs']=input_manifest(logs)
                    run.update(inspect(out,cases,pixels,mode))
                    if mode=='standalone':
                        assert not run['logs']
                        # Repeat into same destination and prove exact prior files survive.
                        first=run['output_inventory']
                        out,logs,status=native.invoke(exe,source,dest,formats='JPG',workers=workers,
                            repair_existing=True,timeout=180)
                        (a.report.parent/(label+'-repeat-status.txt')).write_text(status,encoding='utf-8')
                        final=input_manifest(out)
                        run['repeat_inventory']=final
                        assert all(final.get(k)==v for k,v in first.items())
                        new={k:v for k,v in final.items() if k not in first}
                        assert len(new)==3 and sorted((r['bytes'],r['sha256']) for r in new.values())==sorted((r['bytes'],r['sha256']) for r in first.values())
                        assert not input_manifest(logs)
                    else:
                        assert set(run['logs'])=={name+'_report.txt' for name in cases},run['logs']
                        assert all(v['bytes']>0 for v in run['logs'].values())
                    assert input_manifest(source)==before
                    run['status']='PASS'
                except Exception as exc:
                    run['status']='FAIL';run['error']=repr(exc);run['traceback']=traceback.format_exc()
                    if (dest/'EXTRACTED').exists():run['final_observed_outputs']=input_manifest(dest/'EXTRACTED')
                    failed.append(label)
                save()
                print('Historical repair',label,run['status'],len(run.get('originals',{})),len(run.get('repairs',{})),run.get('error',''),flush=True)
    def compare(label,left,right,field):
        arow=result['runs'][left].get(field);brow=result['runs'][right].get(field)
        value=difference(arow,brow) if arow is not None and brow is not None else {'status':'BLOCKED'}
        result['comparisons'][label]=value
        if value['status']!='PASS':failed.append(label)
    for workers in (1,2,4):
        for mode in ('off','on','standalone'):
            compare(f'versions-w{workers}-{mode}',f'1.8.6.6-w{workers}-{mode}',f'1.8.6.8-w{workers}-{mode}','files')
        for version in tools:
            prefix=f'{version}-w{workers}'
            compare(prefix+'-off-on-originals',prefix+'-off',prefix+'-on','originals')
            compare(prefix+'-off-on-reports',prefix+'-off',prefix+'-on','logs')
    for version in tools:
        for mode in ('off','on','standalone'):
            for workers in (2,4):
                compare(f'{version}-{mode}-w1-w{workers}',f'{version}-w1-{mode}',f'{version}-w{workers}-{mode}','files')
    result['inputs_unchanged']=input_manifest(source)==before
    if not result['inputs_unchanged']:failed.append('input immutability')
    result['status']='FAIL' if failed else 'PASS';result['failures']=failed
    save()
    print('Historical repair summary '+json.dumps({'status':result['status'],'failures':failed,
          'runs':{k:{'status':v['status'],'originals':len(v.get('originals',{})),'repairs':len(v.get('repairs',{}))} for k,v in result['runs'].items()},
          'comparisons':{k:v['status'] for k,v in result['comparisons'].items()}}),flush=True)
    assert not failed,failed

if __name__=='__main__':
    main()
