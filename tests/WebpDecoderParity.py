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
    a=p.parse_args();root=a.root.resolve();root.mkdir(parents=True,exist_ok=False)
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
        (inputs/f'{i:02}.bin').write_bytes(b'GAP'+b+b'GAP'+malformed+b'GAP'+b[:-9])
    samples={k:[] for k in ('reference','candidate')};expected=None
    for block in range(7):
        for name in ('reference','candidate') if block%2==0 else ('candidate','reference'):
            start=time.perf_counter()
            out,_,_=native.invoke(getattr(a,name+'_harness').resolve(),inputs,root/f'batch-{name}-{block}',formats='WEBP',auto_repair=True,workers=2,timeout=600)
            elapsed=time.perf_counter()-start
            rows=sorted((str(p.relative_to(out)),p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest()) for p in out.rglob('*.webp'))
            assert rows
            if expected is None:expected=rows
            assert rows==expected,(name,block)
            if block:samples[name].append(elapsed)
            # Verified output manifests are retained in memory; avoid accumulating
            # 14 full recovered copies of the same high-resolution corpus.
            shutil.rmtree(root/f'batch-{name}-{block}')
    med={k:statistics.median(v) for k,v in samples.items()}
    old,new=inspect(a.reference_product),inspect(a.candidate_product)
    ratio=med['candidate']/med['reference']
    status='PASS' if new['bytes']<old['bytes'] and ratio<=1.05 else 'REVIEW'
    result={'status':status,'pixel_cases':len(cases),'pixel_digests':digests,'batch_outputs':len(expected),'median_seconds':med,'ratio':ratio,'samples':samples,'reference_bytes':old['bytes'],'candidate_bytes':new['bytes'],'delta':new['bytes']-old['bytes'],'reference':old,'candidate':new}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
    if status!='PASS':raise SystemExit('No size benefit or performance requires review')
if __name__=='__main__':main()
