"""Independent libdav1d reconstruction from the coded AV1 samples."""
from functools import lru_cache
from pathlib import Path
from struct import pack,unpack
import json
import subprocess
import sys
from N11IndexedBmp import context,save,sha
from N31IsoFixtures import W,H,cases
from N32HevcReference import stitch,transformed,render
from N33AvifFixtures import avif_cases,VECTORS,AV


@lru_cache(None)
def reference(key):
    v=VECTORS[key] if key!='graph' else dict(AV,pixel='yuv420p')
    # AVIF samples omit the temporal delimiter required by the OBU demuxer.
    data=b'\x12\0'+v['stream']
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-f','obu','-show_streams','-of','json','-'],
                                            input=data))['streams'][0]
    assert (info['width'],info['height'],info['pix_fmt'])==(W,H,v['pixel'])
    assert info['profile']==('Main','High','Professional')[v['profile']]
    assert info['color_range']==('tv' if v['format'] else 'pc')
    assert v['config'][2]&3==0
    raw=subprocess.check_output(['ffmpeg','-v','error','-xerror','-f','obu','-threads','1','-c:v','libdav1d',
                                 '-i','-','-frames:v','1','-pix_fmt',v['pixel'],'-f','rawvideo','-'],input=data)
    depth=v['depth']
    samples=raw if depth==8 else unpack('<%dH'%(len(raw)//2),raw)
    layout=v['format']
    dims=[(W,H)]
    if layout:
        dims+=[(W if layout==3 else W//2,H//2 if layout==1 else H)]*2
    assert len(samples)==sum(w*h for w,h in dims)
    planes=[]
    for w,h in dims:
        planes.append([samples[y*w:(y+1)*w] for y in range(h)])
        samples=samples[w*h:]
    return planes,raw if depth>8 else pack('<%dH'%len(raw),*raw),depth


@lru_cache(None)
def image(keys,w,h):
    parts=[reference(k) for k in keys]
    planes=stitch([a for a,b,d in parts],w,h) if len(keys)==4 else parts[0][0]
    alpha=None
    if len(keys)==2:
        maximum=(1<<parts[1][2])-1
        alpha=[[(v*255+maximum//2)//maximum for v in row] for row in parts[1][0][0]]
    bgra=render(planes,parts[0][2],alpha,horizontal=1)
    return bgra,b''.join(b for a,b,d in parts)


def check(folders,graph=False):
    totals=dict(images=0,pixels=0,samples=0)
    for key,c in (cases() if graph else avif_cases()).items():
        if c.outcome!='full' or c.family!='avif':
            continue
        canvas,planes=image(('graph',)*len(c.samples) if graph else c.samples,*c.graph['items'][0][4:6])
        bgra,w,h=transformed(canvas,c.ops)
        for folder in folders:
            observed=(folder/'fixtures'/(key+'.yuv')).read_bytes()
            actual=(folder/'fixtures'/(key+'.bgra')).read_bytes()
            assert observed==planes,(key,'component mismatch',len(observed),len(planes))
            assert actual==bgra,(key,'display mismatch',sum(a!=b for a,b in zip(actual,bgra,strict=True)))
        totals['pixels']+=w*h
        totals['images']+=1
        totals['samples']+=len(planes)//2
    assert totals==(dict(images=8,pixels=105584,samples=172800) if graph else
                    dict(images=86,pixels=527216,samples=984960))
    print('dav1d and exact H.273 display',totals)
    return totals


def replay(root):
    folders=[root/('n11-'+lane) for lane in ('portable','x64','ARM64')]
    results=check([p/kind for p in folders for kind in ('avif-viewer','avif')])
    prior=check([p/'iso' for p in folders],True)
    save(root/'avif-reference.json',dict(context=context(),counts=results,prior=prior,status='PASS',
         bitstreams={k:sha(reference(k)[1]) for k in [*VECTORS,'graph']}))


if __name__=='__main__':
    replay(Path(sys.argv[1]))
