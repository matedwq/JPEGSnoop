"""Compare every coalesced canvas with libjxl before 8-bit dithering."""
from math import isfinite
from pathlib import Path
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
from N11IndexedBmp import sha,save,context
from N42JxlFixtures import cases,FILES,properties,FULL

# Floating point conversion budget in normalized linear code units. Reject
# adjacent codes outside the half-step boundary, including all alpha drift.
EPS=1/32768
data=Path(__file__).with_suffix('.json').read_bytes()
assert sha(data)=='d023745eebbd645fb210e0115ff94e08cea35557a17e4751de5080ee70b033bc'
PINS=json.loads(data)
assert PINS.keys()==FILES.keys()


def nearest(value):
    assert isfinite(value)
    return int(min(255,max(0,value*255))+.5)


def reference(folder,exe,key):
    path=folder/(key+'.jxl')
    path.write_bytes(FILES[key])
    values=subprocess.check_output([exe,path],text=True,timeout=15).split()
    depth,alpha,orientation,_,loops,delays=properties(key)
    w,h=(57,39) if orientation<5 else (39,57)
    assert list(map(int,values))==[w,h,depth,alpha,loops]+([1000,1]+delays if delays else [0,0,0])
    pixels=memoryview(Path(str(path)+'.rgba').read_bytes()).cast('f')
    assert len(pixels)==4*w*h*(len(delays) or 1)
    return pixels


def verify(key,actual,pixels):
    # Both frozen hashes are mandatory. The only varying inputs to their
    # reconstruction are the original float samples where the oracles differ.
    a,b,boundaries=PINS[key]
    left,right=bytearray(actual),bytearray(actual)
    modular=properties(key)[3]
    for i,x,y in boundaries:
        assert i%4!=3 and not modular and abs(nearest(x)-nearest(y))==1
        assert actual[i] in (nearest(x),nearest(y))
        for value in (x,y):
            assert abs(actual[i]-value*255)<=.5+255*EPS
        left[i],right[i]=nearest(x),nearest(y)
    assert (sha(left),sha(right))==(a,b),key
    for i,(out,value) in enumerate(zip(actual,pixels,strict=True)):
        if out!=nearest(value):
            assert not modular and i%4!=3 and abs(out-value*255)<=.5+255*EPS,(key,i,out,value)


def check(exe,folders):
    assert sys.byteorder=='little'
    with TemporaryDirectory() as tmp:
        decoded={k:reference(Path(tmp),exe,k) for k in FILES}
    total=dict(streams=len(decoded),boundaries=sum(len(v[2]) for v in PINS.values()),images=0,samples=0)
    for key,c in cases().items():
        if c.outcome!=FULL:
            continue
        ref=decoded[c.source]
        for folder in folders:
            assert (folder/'fixtures'/(key+'.still')).read_bytes()==c.data
            pixels=bytearray((folder/'fixtures'/(key+'.bgra')).read_bytes())
            pixels[::4],pixels[2::4]=pixels[2::4],pixels[::4]
            verify(c.source,pixels,ref)
        total['images']+=1
        total['samples']+=len(ref)
    assert total==dict(streams=20,boundaries=15,images=80,samples=1138176)
    print('JPEG XL float component and canvas replay',total)
    return total


def replay(root,exe):
    folders=[root/('n11-'+lane)/'jxl' for lane in ('portable','x64','ARM64')]
    for folder in folders:
        report=json.loads((folder/'report.json').read_bytes())
        assert report['status']=='PASS' and report['context']==context()
    totals=check(exe,folders)
    save(root/'jxl-reference.json',dict(status='PASS',context=context(),totals=totals,
         streams={k:sha(v) for k,v in FILES.items()},reference=sha(data)))


if __name__=='__main__':
    replay(Path(sys.argv[1]),sys.argv[2])
