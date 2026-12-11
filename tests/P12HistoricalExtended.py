"""P1.2a3: extended actual Batch JPEG recovery and cross-architecture ledger."""
import argparse
from collections import Counter
import io
import json
from pathlib import Path
import time
import traceback
from PIL import Image, ImageFile
from LegacyBatchPixelParity import corpus
from JpegRecoveryRegressionSmoke import padded_jpeg
from P12HistoricalBaseline import sha,input_manifest
from P12HistoricalRepair import difference
import WindowsNativeBatchRegression as native


def fixtures(root):
    kinds=corpus(root)
    full=padded_jpeg(8192)
    (root/'bounded_with_later.bin').write_bytes(
        full[:-2]+b'\xff\xe2\0\x01'+b'foreign tail'*80+full)
    kinds['bounded_with_later']+=1
    assert sum(kinds.values())==264
    return dict(kinds)


def exact_offsets(source,raw):
    assert raw
    offsets=[];start=0
    while True:
        at=source.find(raw,start)
        if at<0:return offsets
        offsets.append(at);start=at+1


def decode_rgb(raw):
    assert not ImageFile.LOAD_TRUNCATED_IMAGES
    try:
        with Image.open(io.BytesIO(raw)) as im:
            im.load()
            return {'status':'DECODED','size':list(im.size),'rgb_sha256':sha(im.convert('RGB').tobytes())}
    except (OSError,ValueError,SyntaxError) as exc:
        return {'status':'NOT_FULLY_DECODED','error_type':type(exc).__name__}


def inventory(out,sources,repair):
    rows={};issues=[]
    for p in sorted(out.rglob('*')):
        if not p.is_file():continue
        rel=p.relative_to(out).as_posix()
        raw=p.read_bytes()
        row={'bytes':len(raw),'sha256':sha(raw)}
        rows[rel]=row
        matches=[name for name in sources if '_'+name+'.' in p.name]
        if len(matches)!=1:
            issues.append({'path':rel,'issue':'ambiguous or missing source','matches':matches})
            continue
        name=matches[0]
        row['source']=name
        if not rel.startswith(('JPG/','JPG_RECOVERED/')) or p.suffix.lower()!='.jpg' or '.writing' in rel:
            issues.append({'path':rel,'issue':'unexpected output type'})
            continue
        if not native.MIN_BYTES<=len(raw)<=native.MAX_BYTES:
            issues.append({'path':rel,'issue':'outside configured export range'})
        row['decode']=decode_rgb(raw)
        if rel.startswith('JPG/'):
            row['kind']='original'
            row['engine']='modern-jpeg' if '.carver.' in p.name else 'legacy-jpeg'
            row['offsets']=exact_offsets(sources[name],raw)
            row['bounded_partial']='.partial.bounded.' in p.name
            if not row['offsets']:
                issues.append({'path':rel,'issue':'original not contiguous source bytes'})
        else:
            row['kind']='repair'
            if not repair:issues.append({'path':rel,'issue':'repair produced with repair disabled'})
            if '.unverified' in rel or row['decode']['status']!='DECODED':
                issues.append({'path':rel,'issue':'repair not independently fully decoded'})
    originals={k:v for k,v in rows.items() if v.get('kind')=='original'}
    repairs={k:v for k,v in rows.items() if v.get('kind')=='repair'}
    for rel,row in repairs.items():
        parents=[k for k,v in originals.items() if v['source']==row['source'] and
                 rel.startswith('JPG_RECOVERED/'+Path(k).name+'.recovered.export.')]
        row['parents']=parents
        if len(parents)!=1:issues.append({'path':rel,'issue':'repair parent not uniquely identified','parents':parents})
    return {'files':rows,'originals':originals,'repairs':repairs,'issues':issues}


def known_truth(rows,sources):
    """Independent exact complete-object truth, deliberately limited to known valid fixtures."""
    failures=[]
    for name,data in sources.items():
        if name.endswith('_plain.bin'):
            expected=data[6:-4]
            assert expected.startswith(b'\xff\xd8') and expected.endswith(b'\xff\xd9')
            assert decode_rgb(expected)['status']=='DECODED'
            offsets=[6]
        elif name in ('exact_minimum.bin','duplicates.bin'):
            expected=padded_jpeg(2048 if name=='exact_minimum.bin' else 8192)
            offsets=exact_offsets(data,expected)
        elif name=='bounded_with_later.bin':
            expected=padded_jpeg(8192)
            offsets=exact_offsets(data,expected)
        else:continue
        # Modern engine must recover every complete known occurrence;
        # legacy recovery on malformed containers remains a comparison ledger.
        hits=[r for r in rows.values() if r.get('source')==name and r.get('engine')=='modern-jpeg'
              and r['sha256']==sha(expected) and r.get('offsets')==offsets]
        if len(hits)!=len(offsets):
            failures.append({'source':name,'expected_sha256':sha(expected),'offsets':offsets,'actual':hits})
    return failures


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('reference-exe','candidate-exe','root','report'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args()
    root=a.root.resolve();root.mkdir(parents=True,exist_ok=False)
    source=root/'inputs'
    kinds=fixtures(source)
    before=input_manifest(source)
    sources={p.name:p.read_bytes() for p in source.iterdir()}
    tools={'1.8.6.6':a.reference_exe.resolve(),'1.8.6.8':a.candidate_exe.resolve()}
    result={'status':'RUNNING','architecture':a.arch,'inputs':before,'corpus':kinds,
            'harnesses':{v:sha(e.read_bytes()) for v,e in tools.items()},'runs':{},'comparisons':{}}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    def save():a.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    failed=[]
    save()
    for workers in (1,2,4):
        for repair in (False,True):
            mode='on' if repair else 'off'
            for version,exe in tools.items():
                label=f'{version}-w{workers}-{mode}'
                run={'status':'RUNNING'}
                result['runs'][label]=run
                dest=root/label
                try:
                    start=time.perf_counter()
                    out,logs,status=native.invoke(exe,source,dest,formats='JPG',workers=workers,
                        auto_repair=repair,timeout=240)
                    run['seconds_diagnostic_only']=time.perf_counter()-start
                    (a.report.parent/(label+'-extended-status.txt')).write_text(status,encoding='utf-8')
                    run['output_inventory']=input_manifest(out)
                    run['logs']=input_manifest(logs)
                    run.update(inventory(out,sources,repair))
                    run['truth_failures']=known_truth(run['originals'],sources)
                    run['counts']={'originals':len(run['originals']),'repairs':len(run['repairs']),
                        'bounded':sum(r['bounded_partial'] for r in run['originals'].values()),
                        'originals_fully_decoded':sum(r['decode']['status']=='DECODED' for r in run['originals'].values())}
                    assert run['originals'] and (not repair or run['repairs'])
                    assert {r['engine'] for r in run['originals'].values()}=={'legacy-jpeg','modern-jpeg'}
                    assert not run['issues'] and not run['truth_failures'],('review output evidence',len(run['issues']),len(run['truth_failures']))
                    assert input_manifest(source)==before
                    run['status']='PASS'
                except Exception as exc:
                    run['status']='FAIL';run['error']=repr(exc);run['traceback']=traceback.format_exc()
                    if (dest/'EXTRACTED').exists():run['final_observed_outputs']=input_manifest(dest/'EXTRACTED')
                    failed.append(label)
                save()
                print('Extended JPEG',label,run['status'],json.dumps(run.get('counts',{})),run.get('error',''),flush=True)
    def compare(label,left,right,field):
        x=result['runs'][left].get(field);y=result['runs'][right].get(field)
        val=difference(x,y) if x is not None and y is not None else {'status':'BLOCKED'}
        result['comparisons'][label]=val
        if val['status']!='PASS':failed.append(label)
    for workers in (1,2,4):
        for mode in ('off','on'):
            compare(f'versions-w{workers}-{mode}',f'1.8.6.6-w{workers}-{mode}',f'1.8.6.8-w{workers}-{mode}','files')
        for version in tools:
            prefix=f'{version}-w{workers}'
            compare(prefix+'-off-on-originals',prefix+'-off',prefix+'-on','originals')
            compare(prefix+'-off-on-reports',prefix+'-off',prefix+'-on','logs')
    for version in tools:
        for mode in ('off','on'):
            for workers in (2,4):
                compare(f'{version}-{mode}-w1-w{workers}',f'{version}-w1-{mode}',f'{version}-w{workers}-{mode}','files')
    result['inputs_unchanged']=input_manifest(source)==before
    if not result['inputs_unchanged']:failed.append('input immutability')
    result['status']='FAIL' if failed else 'PASS';result['failures']=failed
    save()
    print('Extended JPEG summary '+json.dumps({'status':result['status'],'failures':failed,
          'runs':{k:{'status':v['status'],**v.get('counts',{})} for k,v in result['runs'].items()},
          'comparisons':{k:v['status'] for k,v in result['comparisons'].items()}}),flush=True)
    assert not failed,failed


def cross_arch(root,report):
    """Compare actual emitted JSON on Linux, no report-path/time assumptions."""
    result={'status':'RUNNING','comparisons':{}}
    failed=[]
    for filename,field in [('historical.json','originals'),('repair.json','files'),('extended.json','files')]:
        try:
            x,y=(json.loads((root/arch/filename).read_text(encoding='utf-8-sig'))
                 for arch in ('x64','ARM64'))
            assert (x['architecture'],y['architecture'])==('x64','ARM64')
            assert x['status']==y['status']=='PASS','native qualification not PASS'
            assert set(x['runs'])==set(y['runs'])
            def check(key,a,b):
                value=difference(a,b)
                result['comparisons'][filename+':'+key]=value
                if value['status']!='PASS':failed.append(filename+':'+key)
            check('inputs',x['inputs'],y['inputs'])
            if filename=='historical.json':
                check('known_objects',x['known_objects'],y['known_objects'])
            for key in x['runs']:
                a,b=x['runs'][key][field],y['runs'][key][field]
                if filename=='historical.json':
                    def keyed(rows):
                        return {r['export_path'].replace('\\','/'):dict(r,export_path=r['export_path'].replace('\\','/')) for r in rows}
                    a,b=keyed(a),keyed(b)
                    assert len(a)==len(x['runs'][key][field]) and len(b)==len(y['runs'][key][field])
                check(key,a,b)
                if filename=='repair.json' and key.endswith('-standalone'):
                    check(key+'-repeat',x['runs'][key]['repeat_inventory'],y['runs'][key]['repeat_inventory'])
        except Exception as exc:
            failed.append(filename)
            result['comparisons'][filename]={'status':'BLOCKED','error':repr(exc)}
    result['status']='FAIL' if failed else 'PASS';result['failures']=failed
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Cross architecture summary '+json.dumps({'status':result['status'],'failures':failed,'checks':len(result['comparisons'])}),flush=True)
    assert not failed,failed


if __name__=='__main__':
    import sys
    if len(sys.argv)==4 and sys.argv[1]=='--cross-arch':
        cross_arch(Path(sys.argv[2]),Path(sys.argv[3]))
    else:main()
