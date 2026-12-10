"""R5.3 balanced three-arm timing: A/A control plus A/B, exact output parity."""
import argparse
import io
import json
from pathlib import Path
import random
import shutil
import statistics
import time
from PIL import Image
import LegacyBatchPixelParity as legacy
import WindowsNativeBatchRegression as native

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('reference','candidate','root','report'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    root=a.root.resolve()
    root.mkdir(parents=True,exist_ok=False)
    source=root/'inputs'
    source.mkdir()
    rng=random.Random(1867)
    for i in range(24):
        img=Image.frombytes('RGB',(1536,1024),rng.randbytes(1536*1024*3))
        b=io.BytesIO()
        img.save(b,'JPEG',quality=92)
        (source/f'input{i:02}.bin').write_bytes(b'GAP'.join([b.getvalue()]*4))
    tools={'reference':a.reference.resolve(),'control':a.reference.resolve(),'candidate':a.candidate.resolve()}
    expected=None
    result={'status':'PENDING','input_files':24,'input_bytes':sum(p.stat().st_size for p in source.iterdir()),'samples':{k:[] for k in tools}}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    # Six permutations balance every position and ordered pair. Two full cycles.
    import itertools
    orders=list(itertools.permutations(tools))
    for block in range(13):
        for tag in orders[(block-1)%6]:
            elapsed=0
            for repeat in range(12):
                dest=root/f'block{block}_{tag}_{repeat}'
                start=time.perf_counter()
                out,_,_=native.invoke(tools[tag],source,dest,formats='JPG',workers=2,auto_repair=False,timeout=300)
                elapsed+=time.perf_counter()-start
                manifest=legacy.manifest(out)
                assert sum(manifest.values())==192,(tag,block)
                if expected is None:
                    expected=manifest
                assert expected==manifest, (tag,block,expected-manifest,manifest-expected)
                shutil.rmtree(dest)
            if block:
                result['samples'][tag].append(elapsed)
            print(block,tag,elapsed,flush=True)
        a.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    result['medians']={k:statistics.median(v) for k,v in result['samples'].items()}
    result['candidate_over_reference']=result['medians']['candidate']/result['medians']['reference']
    result['paired_ratios']=[c/r for c,r in zip(result['samples']['candidate'],result['samples']['reference'])]
    result['median_paired_ratio']=statistics.median(result['paired_ratios'])
    result['control_over_reference']=result['medians']['control']/result['medians']['reference']
    result['control_paired_ratios']=[c/r for c,r in zip(result['samples']['control'],result['samples']['reference'])]
    result['median_control_paired_ratio']=statistics.median(result['control_paired_ratios'])
    result['control_valid']=all(1/1.05<=v<=1.05 for v in (result['control_over_reference'],result['median_control_paired_ratio']))
    result['outputs_per_invocation']=sum(expected.values())
    result['measured_invocations_per_arm']=144
    result['status']='PASS' if result['control_valid'] and max(result['candidate_over_reference'],result['median_paired_ratio'])<=1.05 else 'REVIEW'
    a.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2),flush=True)
    if result['status']!='PASS':
        raise SystemExit('AMD64 two-worker performance requires review')

if __name__=='__main__':
    main()
