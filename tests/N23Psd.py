"""N2.3 replay the complete planar content separately from the displayed pixels."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
from N11IndexedBmp import BAD,FULL,LATER,LIMIT,PARTIAL,digest,sha,context,save
from N11Raster import RasterSuite
from N23PsdFixtures import W,H,UNKNOWN,cases
from P53PsdOracle import fixtures

RECORDS={'psd':'661fd76d6417b9a53aee35943da3400f521827ee10d5fca783b40f9767c8cade',
         'psb':'84cdee4b75cef16e2254ab5749c45ce771ee24dd8197b87c79218228cd3807b7'}


def verify(out,samples):
    kind=out.name
    records=(out/'results.jsonl').read_bytes()
    assert sha(records)==RECORDS[kind]
    rows=list(map(json.loads,records.splitlines()))
    assert [r['name'] for r in rows]==sorted(samples)
    assert Counter(c.outcome for c in samples.values())=={FULL:119,PARTIAL:8,BAD:5,UNKNOWN:1,LATER:1,LIMIT:1}
    root=out/'fixtures'
    for suffix in (kind,'planes'):
        assert {p.stem for p in root.glob('*.'+suffix)}==set(samples)
    totals=Counter()
    results,captures={},{}
    for observation in rows:
        key,r=observation['name'],observation['result']
        c=samples[key]
        assert (root/(key+'.'+kind)).read_bytes()==c.data
        raw=(root/(key+'.planes')).read_bytes()
        captures[key]=sha(raw)
        results[key]=r
        assert (r['status'],r['reason'])==c.outcome and r['format']=='UNKNOWN',key
        assert r['supplied_bytes']==len(c.data) and observation['fallback_calls']==int(c.outcome!=FULL)
        if c.outcome not in (FULL,PARTIAL):
            assert not observation['covered'] and not r['frame_count_known']
            continue
        suffix=key.startswith('suffix-')
        assert r['container_extent_known'] and r['unexamined_trailing_bytes']==suffix
        assert r['container_bytes']==len(c.data)-(7 if suffix else 0)
        assert observation['covered']==(c.outcome==FULL or suffix)
        assert r['untraversed_image_graph']!=observation['covered']
        assert (r['width'],r['height'])==(W,H) and r['decode_attempted']
        assert r['expected_frames']==r['decoded_frames']==r['composited_frames']==1
        assert r['rectangle_digest']==r['canvas_digest']==digest(W,H,c.pixels),key
        assert r['decoded_pixel_bytes']==r['composited_pixel_bytes']==len(c.pixels)
        assert observation['merged_bytes']==len(c.raw) and observation['alpha']==c.alpha
        expected=bytearray(c.raw+c.pixels)
        layer_bytes=channels=0
        for layer,(fields,planes) in zip(observation['layers'],c.layers,strict=True):
            assert layer[:-1]==fields
            for p,(idx,width,height,code,samples_raw,stream) in zip(layer[-1],planes,strict=True):
                assert p[:4]==[idx,width,height,code] and p[5:]==[len(stream),len(samples_raw)]
                assert c.data[p[4]:p[4]+p[5]]==stream
                expected.extend(samples_raw)
                layer_bytes+=len(samples_raw)
                channels+=1
        assert channels==observation['channels'] and layer_bytes==observation['layer_bytes']
        for thumb,check in zip(observation['thumbnails'],c.thumbs,strict=True):
            assert thumb==list(check[:3])
            expected.extend(check[-1])
        assert raw==expected,key
        group='complete' if c.outcome==FULL else 'partial'
        totals[group+'_pixels']+=W*H
        totals[group+'_merged_bytes']+=len(c.raw)
        totals[group+'_layer_bytes']+=layer_bytes
        totals[group+'_channels']+=channels
        totals[group+'_layers']+=len(c.layers)
        totals[group+'_thumbnails']+=len(c.thumbs)
    assert totals==dict(complete_pixels=110075,complete_merged_bytes=610875,complete_layer_bytes=272556,
                        complete_channels=672,complete_layers=160,complete_thumbnails=64,
                        partial_pixels=7400,partial_merged_bytes=41625,partial_layer_bytes=20889,
                        partial_channels=70,partial_layers=14,partial_thumbnails=8)
    return {'cases':len(samples),'observations':dict(totals),'captures':captures,
            'inputs':{k:sha(c.data) for k,c in samples.items()}},results


def historical(out,build=None):
    cases53=fixtures()
    folder=out/'fixtures'
    paths=[folder/(f'{i:02}.'+row['expected']['format'].lower()) for i,row in enumerate(cases53)]
    if build is not None:
        folder.mkdir(parents=True)
        for path,c in zip(paths,cases53,strict=True):
            path.write_bytes(c['raw'])
        subprocess.run([build,out/'fixtures'],check=True,timeout=90)
    records=(out/'results.jsonl').read_bytes()
    assert sha(records)=='757e75f4aee692ccde4e64a13f0123a4399c873153ef34be8fe5c3f596a6b0be'
    captures={}
    for path,c,row in zip(paths,cases53,map(json.loads,records.splitlines()),strict=True):
        assert row['name']==path.stem and path.read_bytes()==c['raw']
        assert row['result']['status']==c['status']
        captured=path.with_suffix('.planes').read_bytes()
        expected=c['expected']
        pixels=bytearray(expected['bgra'])
        raw=expected['samples']
        if row['alpha']:
            assert expected['channels']==4 and expected['depth']==8 and expected['color_mode']==3
            for pos,a in enumerate(raw[3*expected['width']*expected['height']:]):
                pixels[pos*4+3]=a
                if a:
                    for k in range(3):
                        x=pos*4+k
                        pixels[x]=max(0,255-(255-pixels[x])*255//a)
        assert captured.startswith(raw+pixels)
        captures[path.name]=sha(captured)
    return captures


def historical_lanes(args):
    if args.op=='run':
        out=args.out.resolve()/'historical'
        exe=args.build.resolve()/('N23PsdTest' if args.lane=='portable' else 'N23PsdTest.exe')
        values=historical(out,exe)
        save(out/'report.json',dict(lane=args.lane,context=context(),captures=values,status='PASS'))
    else:
        root=args.root.resolve()
        checks={}
        for lane in ('portable','x64','ARM64'):
            out=root/('n11-'+lane)/'historical'
            values=historical(out)
            assert json.loads((out/'report.json').read_bytes())==dict(lane=lane,context=context(),captures=values,status='PASS')
            assert checks.setdefault('captures',values)==values
        save(root/'psd-historical.json',dict(**checks,context=context(),status='PASS'))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    commands=parser.add_subparsers(dest='op',required=True)
    run=commands.add_parser('run')
    run.add_argument('--build',type=Path,required=True)
    run.add_argument('--out',type=Path,required=True)
    run.add_argument('--lane',choices=('portable','x64','ARM64'),required=True)
    commands.add_parser('cross').add_argument('root',type=Path)
    args=parser.parse_args()
    for version in ('psd','psb'):
        suite=RasterSuite(version,'planes',lambda:cases(version=='psb'),verify,
                          {FULL:16},stage='N2.3',driver='N23PsdTest')
        if args.op=='run':
            suite.run(args.build.resolve(),args.lane,args.out.resolve()/version)
        else:
            suite.cross(args.root.resolve())
    historical_lanes(args)
