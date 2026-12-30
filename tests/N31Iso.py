"""Strict ISO BMFF image, graph, original extraction and display replay."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
from N31IsoFixtures import cases
from N11IndexedBmp import FULL,PARTIAL,BAD,context,digest,sha,save

RECORDS='e20fe88ec43815fb3673de42fdbda4596525473e47b87f02f15d4ff58959e2f6'
EXPECTED={'full':FULL,'partial':PARTIAL,'bad':BAD,'reject':('CODEC_UNAVAILABLE','UPSTREAM_REJECTION_UNCLASSIFIED'),
          'unsupported':('CODEC_UNAVAILABLE','UNSUPPORTED_VARIANT')}


def prepare(out,samples):
    dest=out/'fixtures'
    dest.mkdir(parents=True)
    for key,c in samples.items():
        (dest/(key+'.iso')).write_bytes(c.data)
    (out/'extract.txt').write_bytes('\n'.join(k for k,c in samples.items() if c.extract).encode())


def verify(out,samples,records_pin=RECORDS):
    source=out/'fixtures'
    records=(out/'results.jsonl').read_bytes()
    assert sha(records)==records_pin
    rows=list(map(json.loads,records.splitlines()))
    assert [r['name'] for r in rows]==sorted(samples)
    assert {p.name for p in source.iterdir()}=={k+ext for k in samples for ext in ('.iso','.yuv','.bgra')}
    selected=[k for k,c in samples.items() if c.extract]
    assert (out/'extract.txt').read_bytes()=='\n'.join(selected).encode()
    for directory in ('extract','partial'):
        assert {p.name for p in (out/directory).iterdir()}==set(selected)
    counts,carved,captures=Counter(),{},{}
    for row in rows:
        key,r=row['name'],row['result']
        c=samples[key]
        assert (source/(key+'.iso')).read_bytes()==c.data
        assert r['supplied_bytes']==len(c.data)
        assert (r['status'],r['reason'])==EXPECTED[c.outcome],key
        assert row['extracted']==c.extract
        if c.extract or c.outcome=='partial':
            assert row['graph']==c.graph,key
            assert r['container_extent_known'] and r['container_bytes']==len(c.data)
            assert not r['unexamined_trailing_bytes'] and r['inspection']=='DIRECTORY_INDEX'
            assert r['format']==('AVIF' if c.family=='avif' else 'HEIF')
            counts['items']+=len(c.graph['items'])
            counts['ranges']+=sum(len(item[-1]) for item in c.graph['items'])
            counts['properties']+=len(c.graph['properties'])
            counts['references']+=len(c.graph['references'])
        if c.extract:
            family={'heic':'HEIC','mif1':'HEIF','avif':'AVIF'}[c.family]
            for directory,tail,marker in [('extract',255,''),('partial',93,'.partial')]:
                base=out/directory/key
                name=family+'/item.export.000001'+marker+'.'+family.lower()
                assert {p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file()}=={'input.bin',name}
                original=(base/'input.bin').read_bytes()
                assert original==b'\x5d'*47+c.data+bytes([tail])*73
                assert (base/name).read_bytes()==original[47:-73]==c.data
                carved[directory+'/'+key+'/'+name]=sha(c.data)
                counts[directory]+=1
        pixels=(source/(key+'.bgra')).read_bytes()
        planes=(source/(key+'.yuv')).read_bytes()
        if c.outcome!='full':
            assert not pixels and not planes and not r['frame_count_known']
            assert r['decoded_frames']==r['composited_frames']==r['decoded_pixel_bytes']==0
            continue
        assert r['decode_attempted'] and not r['untraversed_image_graph']
        assert r['frame_count_known'] and r['expected_frames']==r['decoded_frames']==r['composited_frames']==1
        w,h=c.graph['items'][0][4:6]
        for op,num in c.ops:
            if op=='clap':
                w,h=w-8,h-8
            if op=='irot' and num%2:
                w,h=h,w
        assert (r['width'],r['height'])==(w,h)
        assert len(pixels)==4*w*h==r['decoded_pixel_bytes']==r['composited_pixel_bytes']
        assert r['rectangle_digest']==r['canvas_digest']==digest(w,h,pixels)
        assert len(planes)>0 and len(planes)%2==0
        counts['pixels']+=w*h
        counts['samples']+=len(planes)//2
        counts['full']+=1
        captures[key]=[sha(planes),sha(pixels)]
    return {'records':sha(records),'counts':dict(counts),'carved':carved,'captures':captures,
            'inputs':{k:sha(c.data) for k,c in samples.items()}}


def heif(out,samples):
    result=verify(out,samples)
    hevc=b''.join(row for row in (out/'results.jsonl').read_bytes().splitlines(True)
                  if not json.loads(row)['name'].startswith('avif-'))
    assert sha(hevc)=='5aa0831e61b8972a7c5462dbce366d6a4bc7976bb15d5e7fd0a79308d5f64408'
    assert len(samples)==111 and result['counts']==dict(items=129,ranges=219,properties=456,references=10,
        extract=94,partial=94,pixels=632800,samples=1134720,full=94)
    return result


def run(build,lane,out,samples,verify_cases):
    prepare(out,samples)
    probe=build/('N31IsoTest' if lane=='portable' else 'N31IsoTest.exe')
    subprocess.run([probe,out],timeout=240,check=True)
    checks=verify_cases(out,samples)
    save(out/'report.json',dict(context=context(),lane=lane,status='PASS',checks=checks,probe_sha256=sha(probe.read_bytes())))
    print(lane,'ISO image PASS',checks['counts'])


def cross(root,kind,samples,verify_cases):
    evidence=dict(context=context(),lanes={})
    for lane in ('portable','x64','ARM64'):
        out=root/('n11-'+lane)/kind
        checks=verify_cases(out,samples)
        report=json.loads((out/'report.json').read_bytes())
        assert report['lane']==lane and report['context']==context() and report['status']=='PASS'
        assert report['checks']==checks==evidence.setdefault('checks',checks)
        exe=report['probe_sha256']
        assert len(exe)==64 and int(exe,16)>0 and exe not in evidence['lanes'].values()
        evidence['lanes'][lane]=exe
    save(root/(kind+'-cross.json'),dict(**evidence,status='PASS'))
    print(kind,'graph and extraction replay PASS',checks['counts'])


def cli(kind,samples,verify_cases):
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='op',required=True)
    launch=sub.add_parser('run')
    launch.add_argument('--build',type=Path,required=True)
    launch.add_argument('--out',type=Path,required=True)
    launch.add_argument('--lane',choices=('portable','x64','ARM64'),required=True)
    sub.add_parser('cross').add_argument('root',type=Path)
    args=parser.parse_args()
    if args.op=='run':
        run(args.build.resolve(),args.lane,args.out.resolve(),samples,verify_cases)
    else:
        cross(args.root.resolve(),kind,samples,verify_cases)


if __name__=='__main__':
    cli('iso',cases(),heif)
