"""Cross-check native recovery dispatch using the N1 through N4 corpora."""
import argparse
from collections import Counter
import importlib
import json
from pathlib import Path
import subprocess
import N62Damage as damage
from tempfile import TemporaryDirectory
from N11IndexedBmp import FULL,sha,save,context
from N31Iso import EXPECTED
from N22RawFixtures import INDEXED


def frames(blob):
    p=n=0
    p=12
    while p+8<=len(blob):
        if blob[p:p+4]==b'ANMF':
            n+=1
        length=int.from_bytes(blob[p+4:p+8],'little')
        p+=8+length+(length%2)
    return n


def samples():
    for kind,module in [('BMP','N11IndexedBmp'),('GIF','N11GifFixtures'),('PNG','N11PngFixtures'),
            ('APNG','N11ApngFixtures'),('JPEG','N12Jpeg'),('JPEG','N12Progressive'),
            ('JPEG','N12Cmyk'),('JPEG','N12Extended'),('WEBP','N13Webp'),('TIFF','N21Tiff'),
            ('CAMERA_RAW','N22RawFixtures'),('PSD','N23PsdFixtures'),('PSB','N23PsdFixtures'),
            ('ISO','N31IsoFixtures'),('AVIF','N33AvifFixtures'),('JP2','N41Jp2Fixtures'),('JXL','N42JxlFixtures')]:
        m=importlib.import_module(module)
        if kind=='AVIF':
            cases=m.avif_cases()
        elif kind in ('PSD','PSB'):
            cases=m.cases(kind=='PSB')
        else:
            cases=m.cases()
        for key,c in cases.items():
            route=kind
            if kind=='CAMERA_RAW' and c.family=='DNG':
                route='DNG'
            if kind in ('ISO','JP2'):
                route='HEIF' if c.family=='mif1' else c.family.upper()
            outcome=EXPECTED[c.outcome] if kind in ('ISO','AVIF') else c.outcome
            yield route,module+'/'+key,c.data,outcome
        if kind=='WEBP':
            original=cases['encoded-016'].data
            meta=b'XMP \x01\0\0\0x\0'
            for name,trailer in [('xmp',meta),('twice',meta*2),('bad-pad',meta[:-1]+b'\1'),
                                 ('second-image',meta+original[12:]),('incomplete',meta[:-1])]:
                b=original+trailer
                yield kind,name,b[:4]+(len(b)-8).to_bytes(4,'little')+b[8:],FULL if name=='xmp' else None


def prepare(folder):
    items={}
    lines=[]
    for i,(kind,key,data,expected) in enumerate(samples()):
        name=f'{i:05d}'
        items[name]=(kind,key,sha(data),len(data),expected)
        lines.append(f'{name} {kind} {frames(data) if kind=="WEBP" else 0}\n')
        if folder:
            (folder/(name+'.input')).write_bytes(data)
    if folder:
        (folder/'manifest.txt').write_bytes(''.join(lines).encode())
    return items

# These inputs exceed the admission profile of the primary Batch pass.
# Keep every primary rejection in N11/N13/N21 and require all pixels on
# the separate replacement path with the full decoder work budgets.
LARGE={'N11GifFixtures/limit-'+k for k in ('screen','work','frames')} | {
    'N13Webp/length-65','N13Webp/length-4096','N13Webp/canvas-limit-2049','N13Webp/canvas-limit-1024'} | {
    'N21Tiff/'+kind+'-'+order+'-limit-encoded' for kind in ('classic','big') for order in ('ii','mm')}
PIN='9a24cea40a20e2b3217901a849e7df2abd1f25f64c9b6c55630186074996ff7c'


def inspect(folder,items,lane):
    raw=(folder/'trace.jsonl').read_bytes()
    rows=list(map(json.loads,raw.splitlines()))
    assert [r['id'] for r in rows]==list(items) and len(rows)==5975
    counts=Counter()
    extended=set()
    for row in rows:
        kind,key,digest,length,outcome=items[row['id']]
        r=row['result']
        assert row['type']==kind and r['supplied_bytes']==length,(key,r)
        counts[r['status']]+=1
        counts['previews']+=row['previews']
        counts['jpeg_markers']+=int(row['markers'])
        if key in LARGE:
            assert outcome==('CODEC_UNAVAILABLE','LIMIT_EXCEEDED')
            extended.add(key)
        full=outcome==FULL or key in LARGE
        assert (r['status']=='FULL_DECODE')==full==(row['status']=='DECODE_OK'),(kind,key,row)
        if kind in ('CAMERA_RAW','DNG'):
            assert not full and (row['status']=='STRUCTURE_ONLY')==(outcome==INDEXED)
            if row['previews']:
                assert r['untraversed_image_graph'] and not r['decoded_frames']
        if full:
            assert r['reason']=='NONE' and r['decode_attempted'] and r['frame_count_known']
            assert r['decoded_frames']==r['composited_frames']==r['expected_frames']>0
            assert not r['unexamined_trailing_bytes'] and not r['untraversed_image_graph']
            assert r['decoded_pixel_bytes'] and r['composited_pixel_bytes']
            if kind=='JPEG':
                assert row['markers'] and row['backend']=='NATIVE_OK'
            if kind in ('HEIC','HEIF','AVIF'):
                assert row['backend']==('NATIVE_AVIF' if kind=='AVIF' else 'NATIVE_HEIF')
        elif kind=='JPEG':
            assert row['backend']!='NATIVE_OK'
    assert extended==LARGE and sha(raw)==PIN
    assert counts==dict(FULL_DECODE=4227,DECODE_FAILED=1005,CODEC_UNAVAILABLE=470,STRUCTURE_ONLY=273,
                        previews=213,jpeg_markers=1320)
    with TemporaryDirectory() as tmp:
        damaged=damage.verify(folder/'damage',lane,damage.fixture(Path(tmp)/'deep'))
    return dict(trace=PIN,counts=dict(counts),inputs=sha(''.join(v[2] for v in items.values()).encode()),
                damage=damaged)


def secondary(build,out,lane):
    # Exercise exactly the same repair owners and byte oracles again with
    # the replacement verifier. The historical run above has separate files.
    import N12Product as jpeg
    import N13Webp as webp
    import N21Tiff as tiff
    product=out.parent/'native-jpeg'
    if build:
        jpeg.run(build,lane,product)
    doc=json.loads((product/'report.json').read_bytes())
    assert doc['lane']==lane and doc['status']=='PASS' and doc['context']==context()
    checks=dict(jpeg=jpeg.verify(product))
    assert checks['jpeg']==doc['checks']
    if lane!='portable':
        checks['batch']=jpeg.verify_batch(product)
        assert checks['batch']==doc['batch']
    for suite in (webp.suite,tiff.suite):
        folder=out/suite.family
        samples=suite.cases()
        if build:
            fixtures=folder/'fixtures'
            fixtures.mkdir(parents=True)
            for k,c in samples.items():
                (fixtures/(k+'.'+suite.family)).write_bytes(c.data)
            probe=build/(suite.driver+('' if lane=='portable' else '.exe'))
            subprocess.run([probe,fixtures],check=True,timeout=90)
        checks[suite.family]=suite.verify(folder,samples)[0]
    return checks


def run(build,out,lane):
    out.mkdir(parents=True)
    exe=build/('N43MediaTest' if lane=='portable' else 'N43MediaTest.exe')
    with TemporaryDirectory() as tmp:
        folder=Path(tmp)
        items=prepare(folder)
        manifest=sha((folder/'manifest.txt').read_bytes())
        subprocess.run([exe,folder],check=True,timeout=360)
        assert {p.name for p in folder.iterdir()}=={'manifest.txt','trace.jsonl'}|{k+'.input' for k in items}
        assert sha((folder/'manifest.txt').read_bytes())==manifest
        for name,(_,key,digest,_,_) in items.items():
            assert sha((folder/(name+'.input')).read_bytes())==digest,key
        (out/'trace.jsonl').write_bytes((folder/'trace.jsonl').read_bytes())
    damage.run(exe,out/'damage',lane)
    evidence=inspect(out,items,lane)
    repairs=secondary(build,out,lane)
    binaries={}
    if lane!='portable':
        from NativeApplicationIntegration import native_binary
        for target in (exe,build/'NativeApplicationBatchCli.exe',build.parent/'_gui/product/JPEGsnoop.exe'):
            meta=native_binary(target,lane,out)
            assert not any(lib.lower().startswith(('windowscodecs','webp','libwebp','libheif','libjxl'))
                           for lib in meta['imports'])
            binaries[target.name]=meta
    save(out/'report.json',dict(context=context(),lane=lane,status='PASS',probe=sha(exe.read_bytes()),
                                 checks=evidence,repairs=repairs,binaries=binaries))
    print(lane,'native public recovery calls',evidence['counts'])


def cross(root):
    items=prepare(None)
    evidence=dict(context=context(),probes={})
    for lane in ('portable','x64','ARM64'):
        folder=root/('n11-'+lane)/'media'
        checks=inspect(folder,items,lane)
        report=json.loads((folder/'report.json').read_bytes())
        assert report['lane']==lane and report['status']=='PASS' and report['context']==context()
        assert report['checks']==checks==evidence.setdefault('checks',checks)
        repairs=secondary(None,folder,lane)
        assert report['repairs']==repairs
        if lane!='portable':
            batch=repairs.pop('batch')
            assert batch==evidence.setdefault('batch',batch)
            assert set(report['binaries'])=={'JPEGsnoop.exe','NativeApplicationBatchCli.exe','N43MediaTest.exe'}
            assert report['binaries']['N43MediaTest.exe']['sha256']==report['probe']
            for name,meta in report['binaries'].items():
                assert meta['architecture']==lane and meta['imports']
                imports=(folder/(Path(name).stem+'-imports.txt')).read_bytes().lower()
                for lib in (b'windowscodecs',b'libwebp',b'libjxl',b'libheif'):
                    assert lib not in imports
            evidence.setdefault('binaries',{})[lane]=report['binaries']
        assert repairs==evidence.setdefault('repairs',repairs)
        digest=report['probe']
        assert len(digest)==64 and int(digest,16) and digest not in evidence['probes'].values()
        evidence['probes'][lane]=digest
    save(root/'media-cross.json',dict(**evidence,status='PASS'))
    print('PASS native recovery verifier comparison',checks['counts'])


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='action',required=True)
    launch=sub.add_parser('run')
    launch.add_argument('--build',type=Path,required=True)
    launch.add_argument('--out',type=Path,required=True)
    launch.add_argument('--lane',choices=('portable','x64','ARM64'),required=True)
    sub.add_parser('cross').add_argument('root',type=Path)
    args=parser.parse_args()
    if args.action=='run':
        run(args.build.resolve(),args.out.resolve(),args.lane)
    else:
        cross(args.root.resolve())
