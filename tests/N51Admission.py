"""Replay hard limits, waiting cancellation and every admitted JPEG request."""
from copy import deepcopy
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from N11IndexedBmp import sha,context,save
from P12HistoricalRepair import fixture
from PIL import Image
from P6NativeProductPgo import psd

if not __debug__:
    raise RuntimeError('Assertions required')
LEVELS=[1,2,4,8,16,32,64,128]


def verify(rows):
    assert len(rows)==9 and [r['workers'] for r in rows[:-1]]==LEVELS
    peak=0
    for r in rows[:-1]:
        n=r['workers']
        assert set(r)=={'workers','complete','decoders','scratch','shared','bytes','work','stop_ms','withdrawn'}
        assert all(type(x)==int for x in r.values())
        assert r['complete']==n and r['scratch']==(8<<20)+n*192*1024 and r['shared']==min(n,8)
        assert 1<=r['decoders']<=min(n,8) and peak<=r['decoders']
        peak=r['decoders']
        assert r['bytes']==768<<20 and r['work']==512<<20
        assert r['withdrawn']==int(n==128) and 0<=r['stop_ms']<(2000 if n==128 else 1)
    end=rows[-1]
    assert set(end)=={'peak_rss','digest','shared_rasters','exclusive_rasters','repeated_rasters'}
    assert 0<end['peak_rss']<2<<30 and end['digest']==1378516849572223712
    assert type(end['shared_rasters']) is type(end['exclusive_rasters']) is int
    assert end['shared_rasters']==7 and end['exclusive_rasters']==1
    assert type(end['repeated_rasters']) is int and end['repeated_rasters']==7


def guards(rows):
    for pos,field,broken in [(0,'workers',0),(5,'complete',31),(6,'scratch',0),(7,'decoders',9),
                             (7,'withdrawn',0),(7,'stop_ms',2000),(7,'bytes',(768<<20)+1),
                             (7,'work',(512<<20)+1),(8,'peak_rss',2<<30),(8,'digest',0),
                             (8,'shared_rasters',6),(8,'exclusive_rasters',0),(8,'repeated_rasters',6)]:
        attempt=deepcopy(rows)
        attempt[pos][field]=broken
        try:
            verify(attempt)
        except AssertionError:
            continue
        raise AssertionError(field)


def run(build,lane,out):
    out.mkdir(parents=True)
    exe=build/('N51AdmissionTest'+('' if lane=='portable' else '.exe'))
    assert 'JPEGSNOOP_NATIVE_VERIFICATION:BOOL=ON' in (build/'CMakeCache.txt').read_text()
    with TemporaryDirectory() as tmp:
        folder=Path(tmp)/'originals'
        expected,_=fixture(folder)
        image=Image.new('RGB',(71,47),(34,34,34))
        animated=io.BytesIO()
        image.save(animated,'GIF',save_all=True,append_images=[Image.new('RGB',image.size,'red')])
        expected['two.gif']=animated.getvalue()
        (folder/'two.gif').write_bytes(expected['two.gif'])
        for kind in ('bmp','gif','png','webp','tiff','psd','psb','large'):
            if kind in ('psd','psb'):
                payload=psd(image,1 if kind=='psd' else 2)
            else:
                stream=io.BytesIO()
                if kind=='large':
                    Image.new('RGB',(2048,1025),(34,34,34)).save(stream,'BMP')
                else:
                    image.save(stream,kind.upper(),**({'lossless':True} if kind=='webp' else {}))
                payload=stream.getvalue()
            name=kind+'.raster'
            expected[name]=payload
            (folder/name).write_bytes(payload)
        raw=subprocess.check_output([exe,folder],timeout=120)
        assert {p.name:p.read_bytes() for p in folder.iterdir()}==expected
    rows=list(map(json.loads,raw.splitlines()))
    verify(rows)
    guards(rows)
    (out/'pressure.jsonl').write_bytes(raw)
    save(out/'report.json',dict(context=context(),status='PASS',lane=lane,probe=sha(exe.read_bytes()),
         trace=sha(raw),workers=LEVELS,requests=2*sum(LEVELS),controls=13))
    print(lane,rows[-2:])


def cross(root):
    results={}
    probes=set()
    for lane in ('portable','x64','ARM64'):
        folder=root/('n11-'+lane)/'admission'
        report=json.loads((folder/'report.json').read_bytes())
        raw=(folder/'pressure.jsonl').read_bytes()
        assert report['status']=='PASS' and report['context']==context() and report['lane']==lane
        assert report['workers']==LEVELS and report['requests']==510 and report['controls']==13
        assert report['trace']==sha(raw) and len(report['probe'])==64 and int(report['probe'],16)
        probes.add(report['probe'])
        rows=list(map(json.loads,raw.splitlines()))
        verify(rows)
        guards(rows)
        results[lane]=dict(report=report,pressure=rows)
    assert len(probes)==3
    save(root/'admission-cross.json',dict(context=context(),status='PASS',results=results))
    print('PASS native worker admission, FIFO, cancellation and 1530 requests')


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='run':
        run(Path(sys.argv[2]).resolve(),sys.argv[3],Path(sys.argv[4]).resolve())
    elif len(sys.argv)==3 and sys.argv[1]=='cross':
        cross(Path(sys.argv[2]))
    else:
        raise RuntimeError('Expected run BUILD LANE REPORT or cross ROOT')
