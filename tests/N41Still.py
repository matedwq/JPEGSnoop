"""Real file service, read-only document and duplicate-aware extraction."""
import argparse
from pathlib import Path
import json
import subprocess
from N11IndexedBmp import FULL,context,digest,sha,save


def verify(out,samples,pin):
    folder=out/'fixtures'
    records=(out/'results.jsonl').read_bytes()
    assert sha(records)==pin
    rows=list(map(json.loads,records.splitlines()))
    assert [r['name'] for r in rows]==sorted(samples)
    selected=[k for k,c in samples.items() if c.extract]
    assert (out/'extract.txt').read_bytes()=='\n'.join(selected).encode()
    assert {p.name for p in (out/'extract').iterdir()}==set(selected)
    assert {p.name for p in folder.iterdir()}=={k+ext for k in samples for ext in ('.still','.bgra')}
    exported,pixels={},{}
    for row in rows:
        k,r=row['name'],row['result']
        c=samples[k]
        assert (folder/(k+'.still')).read_bytes()==c.data
        assert (r['status'],r['reason'])==c.outcome,k
        assert row['family']==c.family and r['supplied_bytes']==len(c.data)
        assert row['extracted']==c.extract
        if c.extract:
            name=c.family+'/item.export.000001.'+c.family.lower()
            base=out/'extract'/k
            source='input.bin'
            if c.family=='JXL' and not c.boxes:
                name='JXL/item.export.000001.partial.jxl'
                source='input.jxl'
                host=c.data
            else:
                host=bytes([255])*47+(c.data+bytes([238])*73)*(1 if c.family=='JXL' else 2)
            assert {p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file()}=={source,name}
            assert (base/source).read_bytes()==host
            assert (base/name).read_bytes()==c.data
            exported[k+'/'+name]=sha(c.data)
        raw=(folder/(k+'.bgra')).read_bytes()
        if c.outcome==FULL:
            assert r['container_bytes']==len(c.data) and r['container_extent_known']
            assert r['decode_attempted'] and not r['unexamined_trailing_bytes'] and not r['untraversed_image_graph']
            assert r['frame_count_known'] and r['expected_frames']==r['decoded_frames']==r['composited_frames']
            assert r['decoded_pixel_bytes']==r['composited_pixel_bytes']==len(raw)
            assert r['rectangle_digest']==r['canvas_digest']
            if r['expected_frames']==1:
                assert len(raw)==r['width']*r['height']*4
                assert r['canvas_digest']==digest(r['width'],r['height'],raw)
            pixels[k]=sha(raw)
        else:
            assert not raw and not r['frame_count_known'] and not r['decoded_frames']
    return dict(records=pin,pixels=pixels,exported=exported,inputs={k:sha(c.data) for k,c in samples.items()}),rows


def run(build,lane,out,samples,inspect):
    dest=out/'fixtures'
    dest.mkdir(parents=True)
    for key,c in samples.items():
        (dest/(key+'.still')).write_bytes(c.data)
    (out/'extract.txt').write_bytes('\n'.join(k for k,c in samples.items() if c.extract).encode())
    probe=build/('N41StillTest' if lane=='portable' else 'N41StillTest.exe')
    subprocess.run([probe,out],check=True,timeout=240)
    checks=inspect(out,samples)
    save(out/'report.json',dict(context=context(),lane=lane,status='PASS',checks=checks,probe_sha256=sha(probe.read_bytes())))
    print(lane,'display and exact export PASS',checks['counts'])


def cli(kind,samples,inspect):
    from N31Iso import cross
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='op',required=True)
    launch=sub.add_parser('run')
    launch.add_argument('--build',type=Path,required=True)
    launch.add_argument('--out',type=Path,required=True)
    launch.add_argument('--lane',choices=('portable','x64','ARM64'),required=True)
    sub.add_parser('cross').add_argument('root',type=Path)
    args=parser.parse_args()
    if args.op=='run':
        run(args.build.resolve(),args.lane,args.out.resolve(),samples,inspect)
    else:
        cross(args.root.resolve(),kind,samples,inspect)
