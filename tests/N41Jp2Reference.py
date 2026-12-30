"""Independent OpenJPEG component reconstruction and declared JP2 color mapping."""
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys
from N41Jp2Fixtures import profile,planes,W,H,cases,ORIGINALS,FULL
from N11IndexedBmp import context,save,sha


def decode(exe,folder,key):
    data=ORIGINALS[key]
    source=folder/(key+'.j2k')
    source.write_bytes(data[data.index(b'jp2c')+4:])
    output=folder/(key+'.pgx')
    proc=subprocess.run([exe,'-i',source,'-o',output,'-threads','1'],capture_output=True,timeout=30)
    assert proc.returncode==0,(key,proc.stderr[:400])
    i,seed=int(key[1:3]),int(key[-1])
    cfg=profile(i)
    depth=cfg['depth']
    count=cfg['channels']
    samples=[]
    paths=sorted(folder.glob(key+'_*.pgx'))
    assert len(paths)==count
    for path in paths:
        header,raw=path.read_bytes().split(b'\n',1)
        assert header.decode().split()==['PG','ML','-' if cfg['signed'] else '+',str(depth),str(W),str(H)]
        step=1 if depth<=8 else 2
        assert len(raw)==W*H*step
        mid=(1<<(depth-1)) if cfg['signed'] else 0
        channel=[int.from_bytes(raw[i:i+step],'big',signed=cfg['signed'])+mid for i in range(0,len(raw),step)]
        assert min(channel)>=0 and max(channel)<1<<depth
        samples.append(channel)
    if not cfg['lossy']:
        assert samples==planes(i,seed),key
    return samples


def render(samples,depth,color):
    top=(1<<depth)-1
    pixels=bytearray()
    def clip(c):
        return min(255,max(0,round(c)))
    for values in zip(*samples,strict=True):
        codes=[(c*255+top//2)//top for c in values]
        if color=='palette':
            n=codes[0]
            rgb=[n,255-n,n^171]
        elif color=='ycc':
            y,cb,cr=codes[:3]
            cb-=128;cr-=128
            rgb=[clip(y+1.402*cr),clip(y-.344136*cb-.714136*cr),clip(y+1.772*cb)]
        else:
            rgb=[codes[0]]*3 if len(codes)<3 else codes[:3]
        pixels.extend(rgb[::-1]+[codes[-1] if len(codes)%2==0 else 255])
    return bytes(pixels)


def check(exe,paths):
    with TemporaryDirectory() as tmp:
        source={k:decode(exe,Path(tmp),k) for k in ORIGINALS}
    @lru_cache(None)
    def resolve(key,color):
        return render(source[key],profile(int(key[1:3]))['depth'],color)
    totals=dict(components=sum(map(len,source.values())),samples=sum(map(len,source.values()))*W*H,images=0,pixels=0)
    for k,c in cases().items():
        if c.outcome!=FULL:
            continue
        expected=resolve(c.source,c.color)
        for folder in paths:
            assert (folder/'fixtures'/(k+'.still')).read_bytes()==c.data
            actual=(folder/'fixtures'/(k+'.bgra')).read_bytes()
            assert actual==expected,(k,sum(a!=b for a,b in zip(actual,expected,strict=True)))
        totals['images']+=1
        totals['pixels']+=W*H
    assert totals==dict(components=250,samples=796250,images=244,pixels=777140)
    print('OpenJPEG exact sample and display replay',totals)
    return totals


def replay(root,exe):
    folders=[root/('n11-'+lane)/'jp2' for lane in ('portable','x64','ARM64')]
    for path in folders:
        report=json.loads((path/'report.json').read_bytes())
        assert report['status']=='PASS' and report['context']==context()
    totals=check(exe,folders)
    save(root/'jp2-reference.json',dict(status='PASS',context=context(),totals=totals,
         streams={k:sha(v) for k,v in ORIGINALS.items()}))


if __name__=='__main__':
    replay(Path(sys.argv[1]),sys.argv[2])
