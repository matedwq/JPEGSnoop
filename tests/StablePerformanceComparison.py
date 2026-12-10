"""Same-host comparison of the actual MFC Batch engines, with output parity."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import platform
import random
import statistics
import shutil
import time

from PIL import Image
import WindowsNativeBatchRegression as native
import LegacyBatchPixelParity as legacy

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('reference-exe','candidate-exe','reference-product','candidate-product','root','report'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--arch', choices=('x64','ARM64'), required=True)
    args = p.parse_args()
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    photos = root / 'photos'
    photos.mkdir()
    rng = random.Random(1867)
    for i in range(24):
        image = Image.frombytes('RGB',(1536,1024),rng.randbytes(1536*1024*3))
        buf = io.BytesIO()
        image.save(buf,'JPEG',quality=92)
        (photos / f'{i:02}.bin').write_bytes(b'GAP'.join([buf.getvalue()]*4))
    damaged = root / 'damaged'
    legacy.corpus(damaged)
    mixed = root / 'mixed'
    mixed.mkdir()
    for family, payload in native.fixture_images().items():
        (mixed / f'{family}.bin').write_bytes(b'\x97'*((1<<20)-2)+payload+b'GAP'+payload)
    fixtures = Path(__file__).resolve().parent / 'fixtures/video'
    for name in ('avc.mp4','hevc.hevc','vp9.webm'):
        (mixed / f'{name}.bin').write_bytes((fixtures/name).read_bytes())
    tools = {'reference': args.reference_exe.resolve(), 'candidate': args.candidate_exe.resolve()}
    products = {'reference': args.reference_product, 'candidate': args.candidate_product}
    result = {'architecture':args.arch,'host':platform.platform(),'status':'PENDING',
              'products':{k:{'bytes':v.stat().st_size,'sha256':hashlib.sha256(v.read_bytes()).hexdigest()} for k,v in products.items()},
              'published_1_8_6_6_bytes': {'x64':5781504,'ARM64':6434816}[args.arch],
              'cases':{}}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    def save():
        args.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    save()
    for name, source, formats, repair, workers in (
        ('jpeg_1worker',photos,'JPG',False,1),
        ('jpeg_2workers',photos,'JPG',False,2),
        ('jpeg_repair',damaged,'JPG',True,2),
        ('mixed_media',mixed,'*',False,1)):
        samples = {k:[] for k in tools}
        expected = None
        for repeat in range(13):
            order = ('reference','candidate') if repeat%2==0 else ('candidate','reference')
            for tag in order:
                elapsed=0.0
                for sub in range(4):
                    dest=root/f'{name}_{repeat}_{tag}_{sub}'
                    start=time.perf_counter()
                    out,_,_=native.invoke(tools[tag],source,dest,formats=formats,auto_repair=repair,workers=workers,timeout=300)
                    elapsed+=time.perf_counter()-start
                    rows=legacy.manifest(out)
                    assert rows,name
                    if expected is None:expected=rows
                    assert rows==expected,(name,tag,expected-rows,rows-expected)
                    shutil.rmtree(dest)
                if repeat:samples[tag].append(elapsed)
                print(name,repeat,tag,elapsed,flush=True)
        medians = {k:statistics.median(v) for k,v in samples.items()}
        ratio = medians['candidate']/medians['reference']
        paired=[c/r for c,r in zip(samples['candidate'],samples['reference'])]
        paired_median=statistics.median(paired)
        result['cases'][name] = {'outputs':sum(expected.values()),'samples_seconds':samples,'median_seconds':medians,
                                 'candidate_over_reference':ratio,'paired_ratios':paired,'median_paired_ratio':paired_median,'review':max(ratio,paired_median)>1.05}
        save()
        print(name,json.dumps(result['cases'][name]),flush=True)
    result['status']='REVIEW' if any(v['review'] for v in result['cases'].values()) else 'PASS'
    save()
    print(json.dumps(result,indent=2),flush=True)
    if result['status']!='PASS':raise SystemExit('Sustained performance requires review')

if __name__ == '__main__':
    main()
