"""Pinned-source decoder-only A/B test: exact decoded pixels, timing and recovery."""
import argparse,hashlib,json,random,shutil,statistics,subprocess,time
from pathlib import Path
from PIL import Image
from BinarySizeAudit import inspect
import WindowsNativeBatchRegression as native

def run(exe,*args):
    p=subprocess.run([str(exe.resolve()),*map(str,args)],capture_output=True,timeout=300)
    assert p.returncode==0,(exe,p.returncode,p.stderr[-2000:])

def main():
    p=argparse.ArgumentParser()
    for k in ('reference','candidate','reference_product','candidate_product','reference_harness','candidate_harness','root','report'):
        p.add_argument('--'+k.replace('_','-'),type=Path,required=True)
    p.add_argument('--copies',type=int,default=1)
    p.add_argument('--blocks',type=int,default=6)
    p.add_argument('--native-decode-timing',action='store_true')
    a=p.parse_args()
    assert 1<=a.copies<=16 and 2<=a.blocks<=20 and a.blocks%2==0
    root=a.root.resolve();root.mkdir(parents=True,exist_ok=False)
    corpus=root/'images';corpus.mkdir()
    rng=random.Random(1868)
    cases=[]
    for w,h in ((17,13),(129,97),(1024,768),(1920,1080)):
        for mode in ('RGB','RGBA'):
            im=Image.frombytes(mode,(w,h),rng.randbytes(w*h*len(mode)))
            for lossless in (False,True):
                path=corpus/f'{w}-{h}-{mode}-{lossless}.webp'
                im.save(path,'WEBP',quality=82,lossless=lossless,method=3)
                cases.append(path)
    frames=[Image.frombytes('RGBA',(127,95),rng.randbytes(127*95*4)) for _ in range(5)]
    for lossless in (False,True):
        path=corpus/f'anim-{lossless}.webp'
        frames[0].save(path,'WEBP',save_all=True,append_images=frames[1:],duration=[41,82,123,164,205],loop=2,lossless=lossless,quality=82)
        cases.append(path)
    digests={}
    for src in cases:
        outputs=[]
        for name in ('reference','candidate'):
            dest=root/f'{name}.rgba';run(getattr(a,name),src,dest);outputs.append(hashlib.sha256(dest.read_bytes()).hexdigest());dest.unlink()
        assert outputs[0]==outputs[1],(src,outputs)
        digests[src.name]=outputs[0]
    # Actual MFC batch with a valid, malformed and truncated WebP corpus.
    inputs=root/'input';inputs.mkdir()
    for i,src in enumerate(cases):
        b=src.read_bytes()
        malformed=b[:4]+(int.from_bytes(b[4:8],'little')+64).to_bytes(4,'little')+b[8:]
        payload=b'GAP'+b+b'GAP'+malformed+b'GAP'+b[:-9]
        for copy in range(a.copies):
            (inputs/f'{copy:02}-{i:02}.bin').write_bytes(payload)
    samples={k:[] for k in ('reference','candidate')};expected=None
    for block in range(a.blocks+1):
        for name in ('reference','candidate') if block%2==0 else ('candidate','reference'):
            start=time.perf_counter()
            out,_,_=native.invoke(getattr(a,name+'_harness').resolve(),inputs,root/f'batch-{name}-{block}',formats='WEBP',auto_repair=True,workers=2,timeout=600)
            elapsed=time.perf_counter()-start
            rows=sorted((str(p.relative_to(out)),p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest()) for p in out.rglob('*.webp'))
            assert rows
            if expected is None:expected=rows
            assert rows==expected,(name,block)
            if block:samples[name].append(elapsed)
            print(f'block {block} {name}: {elapsed:.6f}s, {len(rows)} outputs',flush=True)
            # Verified output manifests are retained in memory; avoid accumulating
            # 14 full recovered copies of the same high-resolution corpus.
            shutil.rmtree(root/f'batch-{name}-{block}')
    med={k:statistics.median(v) for k,v in samples.items()}
    assert len(expected)==43*a.copies,(len(expected),a.copies)
    paired=[c/r for r,c in zip(samples['reference'],samples['candidate'])]
    decode={}
    if a.native_decode_timing:
        # Measure each 1920x1080 still case separately inside the native
        # process, with input already loaded and a preallocated pixel buffer.
        # Identical RGBA digest for every still and animation was checked above.
        for src in (s for s in cases if s.name.startswith('1920-1080-')):
            values={k:[] for k in ('reference','candidate')}
            checksum=None
            for block in range(7):
                for name in ('reference','candidate') if block%2==0 else ('candidate','reference'):
                    dest=root/'decode-time.txt'
                    run(getattr(a,name),src,dest,'--benchmark')
                    elapsed,check=dest.read_text().split()
                    if checksum is None:checksum=check
                    assert check==checksum,(src,name,block)
                    if block:values[name].append(float(elapsed))
                    dest.unlink()
            dm={k:statistics.median(v) for k,v in values.items()}
            decode[src.name]={'seconds':values,'medians':dm,'ratio':dm['candidate']/dm['reference'],'checksum':checksum}
    old,new=inspect(a.reference_product),inspect(a.candidate_product)
    ratio=med['candidate']/med['reference']
    status='PASS' if new['bytes']<old['bytes'] and ratio<=1.05 and statistics.median(paired)<=1.05 and all(v['ratio']<=1.05 for v in decode.values()) else 'REVIEW'
    result={'status':status,'copies':a.copies,'measured_blocks':a.blocks,'paired_ratios':paired,'median_paired_ratio':statistics.median(paired),'native_decode_timing':decode,'pixel_cases':len(cases),'pixel_digests':digests,'batch_outputs':len(expected),'median_seconds':med,'ratio':ratio,'samples':samples,'reference_bytes':old['bytes'],'candidate_bytes':new['bytes'],'delta':new['bytes']-old['bytes'],'reference':old,'candidate':new}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
    if status!='PASS':raise SystemExit('No size benefit or performance requires review')
if __name__=='__main__':main()
