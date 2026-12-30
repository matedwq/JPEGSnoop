"""Independently replay camera structure, GUI ownership and exact recovery."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

from N11IndexedBmp import context, save, sha, digest
from N22RawFixtures import BAD, INDEXED, LATER, LIMIT, UNKNOWN, LARGE, SMALL, cases

if not __debug__:
    raise RuntimeError('Assertions required')


def selected(samples):
    return ''.join(k+'\n' for k,c in samples.items() if c.carve).encode('ascii')


def prepare(root,samples):
    folder=root/'fixtures'
    folder.mkdir(parents=True)
    for name,c in samples.items():
        (folder/(name+'.raw')).write_bytes(c.data)
    (root/'extract.txt').write_bytes(selected(samples))


def extracted(folder,c):
    family=c.family
    disk=b'\x00\x01\x02\x03\x04\x05\x06'+c.data+b'\0\xff\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a'+c.data
    stem='source.dng' if family=='DNG' else 'source'
    expected={'disk.bin':disk}
    for i in (1,2):
        for prefix in ('','indexed/'):
            expected[f'{prefix}{family}/{stem}.export.{i:06}.{family.lower()}']=c.data
    assert {p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()}==set(expected),folder
    for name,data in expected.items():
        assert (folder/name).read_bytes()==data
    return {k:sha(data) for k,data in expected.items()}


def verify(root,samples):
    records=(root/'results.jsonl').read_bytes()
    assert sha(records)=='cff915fd2363c2eddfaf7284838ff627734d90b377f82707ecdf74b10a8b32fc'
    rows=list(map(json.loads,records.splitlines()))
    assert [r['key'] for r in rows]==sorted(samples)
    assert Counter(c.outcome for c in samples.values())=={INDEXED:187,BAD:108,LIMIT:26,UNKNOWN:16,LATER:1}
    folder=root/'fixtures'
    assert {p.stem for p in folder.glob('*.raw')}==set(samples)
    assert (root/'extract.txt').read_bytes()==selected(samples)
    assert {p.name for p in (root/'carved').iterdir()}=={k for k,c in samples.items() if c.carve}
    captures,carved={},{}
    totals=Counter()
    families=Counter()
    for r in rows:
        name=r['key']
        c=samples[name]
        assert (folder/(name+'.raw')).read_bytes()==c.data
        assert (r['status'],r['reason'])==c.outcome,(name,r['reason'],c.outcome)
        assert 0 < r['read'] <= 8*1024**2
        jpeg=r['jpeg']
        if c.outcome!=INDEXED:
            assert not r['extent'] and not r['ranges'] and not r['attempts'] and not r['bytes']
            assert jpeg['status']!='FULL_DECODE'
            continue
        families[c.family]+=1
        assert r['family']==c.family and r['extent']==len(c.data),name
        assert r['orientation']==c.orientation and r['shared']==c.shared
        assert all(0<=start<len(c.data) and 0<n<=len(c.data)-start for _,_,start,n in r['ranges'])
        for kind,tag,start,data in c.ranges:
            assert [kind,tag,start,len(data)] in r['ranges'] and c.data[start:start+len(data)]==data,name
        preview=[v for v in r['ranges'] if v[0]==3]
        assert preview==[[3,tag,start,len(data)] for tag,start,data in c.previews],name
        good=[]
        for _,start,data in c.previews:
            assert data==c.data[start:start+len(data)]
            if data==LARGE.data:
                good.append((start,data,*LARGE.size,LARGE.pixels))
            elif data==SMALL:
                good.append((start,data,16,16,b'\x30\x30\x30\xff'*256))
        assert r['attempts']==len(preview) and r['decoded']==len(good),name
        totals['indexed']+=1
        totals['directories']+=r['directories']
        totals['metadata']+=sum(part[0]==1 for part in r['ranges'])
        totals['preview_attempts']+=len(preview)
        totals['preview_decodes']+=len(good)
        if c.carve:
            carved[name]=extracted(root/'carved'/name,c)
            totals['full_scan_extracts']+=2
            totals['indexed_extracts']+=2
        if not good:
            assert not r['bytes'] and not r['offset'] and jpeg['status']!='FULL_DECODE'
            continue
        at,src,w,h,pixels=max(good,key=lambda x:len(x[-1]))
        assert (r['offset'],r['bytes'])==(at,len(src))
        assert jpeg['format']=='JPEG' and jpeg['status']=='FULL_DECODE' and jpeg['reason']=='NONE'
        assert jpeg['container_bytes']==jpeg['supplied_bytes']==len(src)
        assert jpeg['rectangle_digest']==jpeg['canvas_digest']==digest(w,h,pixels)
        assert (folder/(name+'.bgra')).read_bytes()==pixels
        captures[name]=sha(pixels)
        totals['displayed']+=1
        totals['display_pixels']+=w*h
    assert {p.stem for p in folder.glob('*.bgra')}==set(captures)
    assert totals==dict(indexed=187,directories=483,metadata=3014,preview_attempts=265,
                        preview_decodes=213,full_scan_extracts=322,indexed_extracts=322,
                        displayed=134,display_pixels=122540)
    return {'records':sha(records),'totals':dict(totals),'families':dict(families),'captures':captures,
            'inputs':{k:sha(c.data) for k,c in samples.items()},'carved':carved}


def run(build,lane,out):
    samples=cases()
    probe=build/('N22RawTest' if lane=='portable' else 'N22RawTest.exe')
    prepare(out,samples)
    subprocess.run([probe,out],timeout=240,check=True)
    checks=verify(out,samples)
    save(out/'report.json',{'context':context(),'lane':lane,'status':'PASS','checks':checks,
                            'probe_sha256':sha(probe.read_bytes())})
    print(lane,'DNG and camera RAW PASS',checks['totals'])


def cross(root):
    samples=cases()
    result={'context':context(),'status':'PASS','lanes':{}}
    for lane in ('portable','x64','ARM64'):
        out=root/('n11-'+lane)/'raw'
        report=json.loads((out/'report.json').read_bytes())
        assert report['lane']==lane and report['context']==result['context'] and report['status']=='PASS'
        checks=verify(out,samples)
        assert checks==report['checks']==result.setdefault('checks',checks)
        result['lanes'][lane]=report['probe_sha256']
    save(root/'raw-cross.json',result)
    print('Camera RAW replay PASS',result['checks']['totals'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='op',required=True)
    launch=sub.add_parser('run')
    launch.add_argument('--build',type=Path,required=True)
    launch.add_argument('--out',type=Path,required=True)
    launch.add_argument('--lane',choices=('portable','x64','ARM64'),required=True)
    sub.add_parser('cross').add_argument('root',type=Path)
    args=parser.parse_args()
    if args.op=='run':
        run(args.build.resolve(),args.lane,args.out.resolve())
    else:
        cross(args.root.resolve())
