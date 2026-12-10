"""Longer ARM64 JPEG repair benchmark: stable vs optimized and prior compiler flags."""
import argparse
import json
from pathlib import Path
import statistics
import time
import random
import shutil
import LegacyBatchPixelParity as legacy
import WindowsNativeBatchRegression as native

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('stable','candidate','old-flags','root','report'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    root=a.root.resolve()
    root.mkdir(parents=True,exist_ok=False)
    source=root/'inputs'
    legacy.corpus(source)
    tools={'stable':a.stable.resolve(),'candidate':a.candidate.resolve(),'old_flags':a.old_flags.resolve()}
    result={'status':'PENDING','scope':'ARM64 real Batch JPEG repair; 12 balanced blocks; 4 invocations per sample','samples':{k:[] for k in tools}}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    expected=None
    orders=[('stable','candidate','old_flags'),('candidate','old_flags','stable'),('old_flags','stable','candidate'),
            ('stable','old_flags','candidate'),('old_flags','candidate','stable'),('candidate','stable','old_flags')]
    random.Random(1867).shuffle(orders)
    for block in range(13):
        for tag in orders[block%6]:
            elapsed=0
            for i in range(4):
                dest=root/f'b{block}_{tag}_{i}'
                start=time.perf_counter()
                out,_,_=native.invoke(tools[tag],source,dest,formats='JPG',workers=2,auto_repair=True,timeout=300)
                elapsed+=time.perf_counter()-start
                rows=legacy.manifest(out)
                if expected is None:
                    expected=rows
                assert rows==expected, (tag,block)
                shutil.rmtree(dest)
            if block:
                result['samples'][tag].append(elapsed)
            print(block,tag,elapsed,flush=True)
        a.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    result['medians']={k:statistics.median(v) for k,v in result['samples'].items()}
    result['ratios_vs_stable']={k:v/result['medians']['stable'] for k,v in result['medians'].items()}
    result['outputs_per_invocation']=sum(expected.values())
    result['status']='REVIEW' if result['ratios_vs_stable']['candidate']>1.05 else 'PASS'
    a.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2),flush=True)

if __name__=='__main__':
    main()
