"""JPEG XL display, animation, fragment and immutable recovery evidence."""
from collections import Counter
from struct import pack
from N41Still import verify,cli
from N42JxlFixtures import cases,properties,FULL,BAD,REJECT

PIN='7ac538dc33c68a180f3cf1b25ddf1ff440d637e119b556a84ac6ef7d0f709650'


def inspect(out,samples):
    assert Counter(c.outcome for c in samples.values())=={FULL:80,BAD:30,REJECT:22}
    evidence,rows=verify(out,samples,PIN)
    counts=Counter()
    captures={}
    for row in rows:
        k,r=row['name'],row['result']
        c=samples[k]
        if c.outcome!=FULL:
            assert not row['delays'] and not r['decoded_pixel_bytes'] and not r['composited_pixel_bytes']
            if k.startswith('entropy-'):
                assert r['decode_attempted'] and r['expected_frames']==4
            continue
        assert row['boxes']==c.boxes and row['parts']==len(c.ranges) and row['fragments']==c.ranges
        assert row['offset']==c.ranges[0][0] and row['length']==len(c.raw)
        assert b''.join(c.data[a:a+n] for a,n in row['fragments'])==c.raw
        depth,alpha,orientation,modular,loops,delays=properties(c.source)
        w,h=(57,39) if orientation<5 else (39,57)
        n=len(delays) or 1
        assert (r['width'],r['height'],r['expected_frames'])==(w,h,n)
        assert (row['precision'],row['alpha'],row['orientation'],row['modular'])==(depth,alpha,orientation,modular)
        assert (row['animated'],row['loops'],row['delays'])==(bool(delays),loops,delays)
        assert row['components']==(4 if delays else int(c.source[-1]))
        pixels=(out/'fixtures'/(k+'.bgra')).read_bytes()
        assert len(pixels)==w*h*4*n and pixels==captures.setdefault(c.source,pixels)
        digest=14695981039346656037
        for start in range(0,len(pixels),4*w*h):
            for b in pack('<II',w,h)+pixels[start:start+4*w*h]:
                digest=((digest^b)*1099511628211)%(1<<64)
        assert digest==r['canvas_digest']
        counts['images']+=1
        counts['frames']+=n
        counts['pixels']+=w*h*n
        counts['fragments']+=row['parts']
    counts['exports']=len(evidence['exported'])
    assert counts==dict(images=80,frames=128,pixels=284544,fragments=120,exports=80)
    return dict(**evidence,counts=dict(counts))


if __name__=='__main__':
    cli('jxl',cases(),inspect)
