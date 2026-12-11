"""P1.2a1: shared deterministic original-byte corpus on the two frozen source trees.

Real MFC Batch harnesses, not the published EXEs. No ignored differences.
"""
import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import platform
import subprocess
import time
import traceback

from PIL import Image
from NoLossBaselineRegression import fixture_images, MIN_BYTES, MAX_BYTES
import WindowsNativeBatchRegression as native


def sha(data):
    return hashlib.sha256(data).hexdigest()


def input_manifest(root):
    return {p.relative_to(root).as_posix(): {'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())}
            for p in sorted(root.rglob('*')) if p.is_file()}


def counter_rows(c):
    return [{'source_id':k[0],'source_offset_candidates':list(k[1]),'engine':k[2],
             'bytes':k[3],'sha256':k[4],'count':v} for k,v in sorted(c.items())]


def compare_rows(reference,candidate):
    old,new=Counter(map(native.manifest_key,reference)),Counter(map(native.manifest_key,candidate))
    paths=lambda rows:Counter((native.manifest_key(r),r['export_path'].replace('\\','/')) for r in rows)
    a,b=paths(reference),paths(candidate)
    return {'missing':counter_rows(old-new),'added':counter_rows(new-old),
            'missing_paths':[{'key':list(k[0]),'path':k[1],'count':v} for k,v in sorted((a-b).items())],
            'added_paths':[{'key':list(k[0]),'path':k[1],'count':v} for k,v in sorted((b-a).items())],
            'status':'PASS' if old==new and a==b else 'REVIEW_DIFFERENCES'}


def corpus(root):
    root.mkdir(parents=True)
    nested=root/'Unicode_Тест_数据'
    nested.mkdir()
    truth={}
    for family,payload in fixture_images().items():
        for label,prefix,copies in [('same_a',b'PREFIX',2),('same_b',b'PREFIX',1),
                                    ('boundary',b'\x97'*((1<<20)-2),1)]:
            name=f'{family}_{label}.bin'
            path=(nested if label=='same_b' else root)/name
            data=prefix+b'GAP'.join([payload]*copies)+b'TAIL'
            path.write_bytes(data)
            truth[name]={'family':family,'path':path.relative_to(root).as_posix(),
                         'sha256':sha(payload),'bytes':len(payload),
                         'offsets':[len(prefix)+i*(len(payload)+3) for i in range(copies)]}
    tiny=io.BytesIO()
    Image.new('RGB',(1,1),(10,20,30)).save(tiny,'PNG')
    assert len(tiny.getvalue())<MIN_BYTES
    (root/'below_minimum.bin').write_bytes(tiny.getvalue())
    (nested/'zero.bin').write_bytes(b'')
    return truth


def truth_check(rows,truth):
    failures=[]
    for name,t in truth.items():
        engines=('modern-jpeg','legacy-jpeg') if t['family']=='jpeg' else (None,)
        for engine in engines:
            hits=[r for r in rows if r['source_id']==name and r['sha256']==t['sha256']
                  and r['bytes']==t['bytes'] and (engine is None or r['engine']==engine)]
            if len(hits)!=len(t['offsets']) or any(r['source_offset_candidates']!=t['offsets'] for r in hits):
                failures.append({'source':name,'engine':engine,'expected':t,'actual':hits})
    for r in rows:
        if r['source_id'] in ('below_minimum.bin','zero.bin'):
            failures.append({'unexpected_below_minimum_or_empty':r})
    return failures


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('reference-exe','candidate-exe','root','report','provenance'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args()
    root=a.root.resolve()
    root.mkdir(parents=True,exist_ok=False)
    a.report.parent.mkdir(parents=True,exist_ok=True)
    source=root/'inputs'
    truth=corpus(source)
    before=input_manifest(source)
    sources=sorted(p for p in source.rglob('*') if p.is_file())
    result={'status':'RUNNING','architecture':a.arch,'host':platform.platform(),
            'scope':'actual native MFC Batch source harnesses, originals only; published assets verified separately',
            'provenance':json.loads(a.provenance.read_text(encoding='utf-8-sig')),
            'inputs':before,'known_objects':truth,'runs':{},'comparisons':{}}
    tools={'1.8.6.6':a.reference_exe.resolve(),'1.8.6.8':a.candidate_exe.resolve()}
    result['harnesses']={k:{'sha256':sha(v.read_bytes()),'bytes':v.stat().st_size} for k,v in tools.items()}
    def save():
        a.report.write_text(json.dumps(result,ensure_ascii=True,indent=2),encoding='utf-8')
    save()
    failed=[]
    for workers in (1,2,4):
        for version,exe in tools.items():
            label=f'{version}-w{workers}'
            run={'status':'RUNNING'}
            result['runs'][label]=run
            start=time.perf_counter()
            try:
                out,logs,status=native.invoke(exe,source,root/label,workers=workers,auto_repair=False,timeout=180)
                run['seconds_diagnostic_only']=time.perf_counter()-start
                (a.report.parent/(label+'-native-status.txt')).write_text(status,encoding='utf-8')
                rows=native.native_manifest(out,sources)
                run['originals']=rows
                run['reports']=input_manifest(logs)
                run['output_inventory']=input_manifest(out)
                run['truth_failures']=truth_check(rows,truth)
                assert input_manifest(source)==before,'input files modified'
                assert not run['truth_failures'],('known object truth mismatch',run['truth_failures'])
                assert all(MIN_BYTES<=r['bytes']<=MAX_BYTES for r in rows)
                run['status']='PASS'
            except Exception as exc:
                run['status']='FAIL'
                run['error']=repr(exc)
                run['traceback']=traceback.format_exc()
                failed.append(label)
            save()
            print(label,run['status'],len(run.get('originals',[])),run.get('error',''),flush=True)
    pairs=[(f'1.8.6.6-w{w}',f'1.8.6.8-w{w}') for w in (1,2,4)]
    pairs.extend((f'{v}-w1',f'{v}-w{w}') for v in tools for w in (2,4))
    for left,right in pairs:
        key=left+'__'+right
        arows=result['runs'][left].get('originals')
        brows=result['runs'][right].get('originals')
        comparison=compare_rows(arows,brows) if arows is not None and brows is not None else {'status':'BLOCKED'}
        result['comparisons'][key]=comparison
        if comparison['status']!='PASS':failed.append(key)
    result['inputs_unchanged']=input_manifest(source)==before
    if not result['inputs_unchanged']:failed.append('input immutability')
    result['status']='FAIL' if failed else 'PASS'
    result['failures']=failed
    save()
    print('Historical baseline '+json.dumps({'status':result['status'],'failures':failed,
         'runs':{k:{'status':v['status'],'originals':len(v.get('originals',[]))} for k,v in result['runs'].items()},
         'comparisons':{k:v['status'] for k,v in result['comparisons'].items()}}),flush=True)
    assert not failed,failed


if __name__=='__main__':
    main()
