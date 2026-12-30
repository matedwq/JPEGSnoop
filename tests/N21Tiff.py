"""N2.1 product TIFF directory graph, budget, exact page and repair checks."""
from collections import Counter
import json
import struct

from N11Gif import digest
from N11IndexedBmp import BAD, FULL, LATER, LIMIT, PARTIAL, sha
from N11Raster import RasterSuite
from N21TiffFixtures import UNKNOWN, cases


def repairs(root, samples):
    select = {k for k in samples if k.endswith('-rgb')}
    assert len(select)==4 and {p.name for p in root.iterdir()}==select
    manifest = {}
    for key in sorted(select):
        folder = root/key
        source = samples[key].data
        big = key.startswith('big')
        head = 16 if big else 8
        entries = struct.unpack_from(('<' if '-ii-' in key else '>')+('Q' if big else 'H'),source,head)[0]
        link = head+(8 if big else 2)+entries*(20 if big else 12)
        width = head//2
        assert source[link:link+width]==bytes(width)
        damaged = source[:link]+b'\xff'*width+source[link+width:]
        expected = {'disk.bin':damaged,'source.tiff.export.000001.partial.tif':damaged,
                    'copy.ifd_link.export.tif':source,'copy.ifd_link.export.run000001.tif':source}
        assert {p.name for p in folder.iterdir()}==set(expected)
        for filename,data in expected.items():
            assert (folder/filename).read_bytes()==data
            manifest[key+'/'+filename] = sha(data)
    checksum = sha(json.dumps(manifest,sort_keys=True).encode('ascii'))
    assert checksum == 'a291b006ff040865387f84cbaeef3c52b27908a4e6a226b56d89df6fd37db129'
    return checksum


def verify(out,samples):
    records = (out/'results.jsonl').read_bytes()
    assert sha(records)=='68ea4b2f9c56b0b3204f800ed5882048fb878c173ac0243ec9b6e4824741eb29'
    rows = list(map(json.loads,records.splitlines()))
    assert [r['name'] for r in rows]==sorted(samples)
    expected = {FULL:256,BAD:16,LIMIT:16,LATER:4,PARTIAL:4,UNKNOWN:4}
    assert Counter(c.outcome for c in samples.values())==expected
    root = out/'fixtures'
    for ext in ('tiff','pages'):
        assert {p.stem for p in root.glob('*.'+ext)}==set(samples)
    results,captures,totals = {},{},Counter()
    for row in rows:
        key,r,g = row['name'],row['result'],row['graph']
        c = samples[key]
        assert (root/(key+'.tiff')).read_bytes()==c.data
        pixels = (root/(key+'.pages')).read_bytes()
        captures[key] = sha(pixels)
        results[key] = r
        assert (r['status'],r['reason'])==c.outcome and r['format']=='TIFF', key
        assert row['fallback_calls']==int(c.outcome!=FULL)
        assert r['supplied_bytes']==len(c.data) and not r['container_extent_known']
        if c.outcome in (LIMIT,BAD):
            assert not pixels and not r['decode_attempted'] and not r['decoded_frames']
            if c.outcome==LIMIT:
                assert g is None
            else:
                assert not g['directory_graph_complete']
            continue
        assert g['directory_graph_complete'] and g['summary']==r
        assert g['private_image_data_present']==r['untraversed_image_graph']==(c.outcome==PARTIAL)
        assert g['main_chain_pages']==sum(p.main for p in c.pages)
        assert g['subifd_only_pages']==sum(not p.main for p in c.pages)
        assert (g['edges_examined'],g['shared_references'])==(c.edges,c.shared)
        assert g['entries_examined']==sum(p.entries for p in c.pages)
        assert r['frame_count_known'] and r['expected_frames']==len(c.pages)
        assert (r['width'],r['height'])==c.pages[0].image[:2]
        decoded = []
        for i,(obs,p) in enumerate(zip(g['pages'],c.pages,strict=True)):
            assert (obs['ifd_offset'],obs['main_chain'])==(p.offset,p.main)
            assert (obs['source_width'],obs['source_height'])==p.size
            status = UNKNOWN if i==1 and c.outcome==UNKNOWN else LATER if i==2 and c.outcome==LATER else FULL
            assert (obs['status'],obs['reason'])==status and obs['decode_attempted']==(status!=LATER)
            if status!=FULL:
                assert not obs['decoded_pixel_bytes']
                continue
            decoded.append(p.image)
            assert (obs['width'],obs['height'])==p.image[:2]
            assert obs['decoded_pixel_bytes']==len(p.image[-1]) and obs['digest']==digest([p.image])
        assert pixels==b''.join(p[-1] for p in decoded),key
        assert r['decoded_pixel_bytes']==r['composited_pixel_bytes']==len(pixels)
        assert r['decoded_frames']==r['composited_frames']==len(decoded)
        assert r['rectangle_digest']==r['canvas_digest']==digest(decoded)
        group = 'complete' if c.outcome==FULL else 'partial'
        totals[group+'_pages'] += len(decoded)
        totals[group+'_pixels'] += len(pixels)//4
        totals['edges'] += c.edges
        totals['shared'] += c.shared
    assert totals==dict(complete_pages=288,complete_pixels=241272,edges=84,shared=4,
                        partial_pages=52,partial_pixels=43524)
    return {'cases':len(samples),'observations':dict(totals),'repair_sha256':repairs(out/'repair-checks',samples),
            'captures':captures,'inputs':{k:sha(c.data) for k,c in samples.items()}},results


suite = RasterSuite('tiff','pages',cases,verify,{FULL:24},stage='N2.1',driver='N21TiffTest')
if __name__=='__main__':
    suite.main()
