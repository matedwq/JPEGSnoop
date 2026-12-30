"""N1.3/4 transport and playback proof for the actual native WebP service."""
from collections import Counter
from io import BytesIO
import json
import struct

from PIL import Image

from N11Gif import digest
from N11IndexedBmp import BAD, FULL, LATER, LIMIT, PARTIAL, sha
from N11Raster import RasterSuite
from N13WebpFixtures import cases, chunk, control, riff


def capture(name, sample, r, data, stats):
    assert r['decoded_frames'] == r['composited_frames']
    src = sample.data[:r['container_bytes']]
    expected = r['expected_frames']
    rectangles, canvases = [], []
    pos = 0
    if not r['decoded_frames']:
        assert not data and not r['composited_pixel_bytes'] and not r['decoded_pixel_bytes']
        assert r['rectangle_digest'] == r['canvas_digest'] == digest([])
        return
    assert r['decode_attempted'] and r['frame_count_known']
    assert r['inspection'] == 'FRAMING' and r['container_extent_known']
    assert len(src) == 8+int.from_bytes(src[4:8], 'little')
    assert r['unexamined_trailing_bytes'] == (sample.outcome == PARTIAL)
    w,h,extended,animated,alpha,loop,bg,count = struct.unpack_from('<8I', data)
    assert (w,h,count) == (r['width'],r['height'],expected)
    assert extended == (src[12:16] == b'VP8X')
    flags = src[20] if extended else 0
    assert animated == bool(flags & 2) and alpha == bool(flags & 16)
    assert (loop,bg) == ((int.from_bytes(src[src.index(b'ANIM')+12:src.index(b'ANIM')+14], 'little'),
                         0x81b74f17) if animated else (0,0))
    pos = 32
    for code,mask in ((b'ICCP',32), (b'EXIF',8), (b'XMP ',4)):
        offset,size = struct.unpack_from('<II',data,pos)
        pos += 8
        assert bool(offset and size) == bool(flags & mask)
        if size:
            assert src[offset-8:offset] == code+struct.pack('<I',size)
            assert src.index(code)+8 == offset
            stats[code.decode()] += 1
        else:
            assert offset == 0
    movie = None
    if sample.outcome in (FULL, PARTIAL):
        movie = Image.open(BytesIO(src))
        assert movie.size == (w,h) and movie.n_frames == count == r['decoded_frames']
        if animated:
            assert movie.info['loop'] == loop and movie.info['background'] == (183,79,23,129)
    else:
        assert r['decoded_frames'] == sample.prefix_frames
    for i in range(r['decoded_frames']):
        x,y,fw,fh,duration,dispose,replace,lossless,hint,index,n,a,m = struct.unpack_from('<13I', data,pos)
        pos += 52
        assert x+fw <= w and y+fh <= h and not ((x|y)&1)
        assert dispose <= 1 and replace <= 1 and hint <= 1 and lossless <= 1
        assert 8 <= index <= len(src)-n and n
        tag = b'VP8L' if lossless else b'VP8 '
        assert src[index-8:index] == tag+struct.pack('<I',n)
        stream = chunk(tag,src[index:index+n])
        if m:
            assert not lossless and a and hint and src[a-8:a] == b'ALPH'+struct.pack('<I',m)
            stream = control(fw,fh,16)+chunk(b'ALPH',src[a:a+m])+stream
            stats['compressed_alpha' if src[a]&1 else 'raw_alpha'] += 1
        else:
            assert a == 0 and hint == (lossless and bool(src[index+4]&16))
        raw = data[pos:pos+4*fw*fh]
        pos += len(raw)
        canvas = data[pos:pos+4*w*h]
        pos += len(canvas)
        im = Image.open(BytesIO(riff(stream))).convert('RGBA')
        assert im.size == (fw,fh) and im.tobytes('raw','BGRA') == raw, (name, i, 'rectangle')
        rectangles.append((fw,fh,raw))
        canvases.append((w,h,canvas))
        if movie:
            movie.seek(i)
            assert movie.convert('RGBA').tobytes('raw','BGRA') == canvas, (name, i, 'canvas')
            assert movie.info['duration'] == duration
        if not lossless:
            partitions,simple,level,sharp,segmented,luma,chroma,sub = struct.unpack_from('<8I',data,pos)
            pos += 32
            assert partitions in (1,2,4,8) and level <= 63 and sharp <= 7
            assert simple <= 1 and segmented <= 1
            stats['partitions_'+str(partitions)] += 1
            stats['filter_'+str(simple) if level else 'unfiltered'] += 1
            stats['luma_modes'] |= luma
            stats['chroma_modes'] |= chroma
            stats['sub_modes'] |= sub
            size = fw*fh+2*((fw+1)//2)*((fh+1)//2)
            stats['yuv_bytes'] += size
            pos += size
        stats['vp8l' if lossless else 'vp8'] += 1
    assert pos == len(data)
    for key, rasters in [('rectangle',rectangles),('canvas',canvases)]:
        assert r[key+'_digest'] == digest(rasters)
        assert r['decoded_pixel_bytes' if key=='rectangle' else 'composited_pixel_bytes'] == sum(
            len(pixels) for _,_,pixels in rasters)
    if sample.outcome == FULL:
        stats['animations'] += animated
        stats['frames'] += count
        stats['canvas_pixels'] += count*w*h
        stats['rectangle_pixels'] += r['decoded_pixel_bytes']//4


def repairs(out,samples):
    root = out/'repair-checks'
    names = {'encoded-044','encoded-045','over-2-0','single-42',
             'meta-1-2','encoded-016','late-vp8','late-vp8l'}
    assert {p.name for p in root.iterdir()} == names
    manifest = {}
    for name in sorted(names):
        original = samples[name].data
        if name == 'encoded-016':
            original = riff(original[12:],chunk(b'XMP ',b'x'))
        if name in ('meta-1-2','encoded-016'):
            damaged = original[:-1]
        else:
            damaged = original[:4]+struct.pack('<I',len(original)+56)+original[8:]
        kind = 'animated' if name.startswith(('over-','single-','late-')) else 'webp'
        expected = {'disk.bin':damaged,'source.'+kind+'.export.000001.partial.webp':damaged}
        if not name.startswith('late-'):
            for suffix in ('','.run000001'):
                expected['copy.riff_size.export'+suffix+'.webp'] = original
        folder = root/name
        assert {p.name for p in folder.iterdir()} == set(expected)
        for key,payload in expected.items():
            assert (folder/key).read_bytes() == payload
            manifest[name+'/'+key] = sha(payload)
    assert len(manifest) == 28
    digest = sha(json.dumps(manifest,sort_keys=True).encode('ascii'))
    assert digest == '7901f5790223f36f21522f992b6f986ea01de409d68748c6591513f17f9bf3db'
    return digest


def verify(out,samples):
    records = (out/'results.jsonl').read_bytes()
    assert sha(records) == 'fd5c7db99428c6bdf3ad3454f3d819e068b51bc452728d5fc4b9da7692abce80'
    rows = list(map(json.loads, records.splitlines()))
    assert [row['name'] for row in rows] == sorted(samples)
    assert Counter(c.outcome for c in samples.values()) == {FULL:359,BAD:55,LATER:7,LIMIT:6,PARTIAL:3}
    stats, captures, results = Counter(), {}, {}
    root = out/'fixtures'
    assert {p.stem for p in root.glob('*.frames')} == set(samples)
    for row in rows:
        name, r = row['name'], row['result']
        c = samples[name]
        assert (root/(name+'.webp')).read_bytes() == c.data
        assert (r['status'],r['reason']) == c.outcome and r['format'] == 'WEBP', name
        assert row['fallback_calls'] == int(c.outcome != FULL)
        assert r['supplied_bytes'] == len(c.data)
        assert not r['poster_present'] and not r['poster_decoded'] and not r['untraversed_image_graph']
        assert r['decode_attempted'] == (c.outcome in (FULL,PARTIAL) or c.attempted)
        prefixes = len(c.data) if len(c.data) <= 4096 else 1
        assert row['prefixes'] == (prefixes if c.outcome == FULL else 0)
        stats['prefixes'] += row['prefixes']
        raw = (root/(name+'.frames')).read_bytes()
        capture(name,c,r,raw,stats)
        captures[name] = sha(raw)
        results[name] = r
    # Includes the successfully delivered prefix of damaged animations and
    # the first RIFF in suffixed inputs. The C++ reference only counts FULL.
    assert stats == dict(prefixes=216967, vp8=310, vp8l=415, raw_alpha=92, compressed_alpha=150,
                         partitions_1=134, partitions_2=78, partitions_4=29, partitions_8=69,
                         filter_0=78, filter_1=177, unfiltered=55,
                         luma_modes=31, chroma_modes=15, sub_modes=1023, yuv_bytes=717517,
                         animations=39, frames=709, canvas_pixels=1021505, rectangle_pixels=892065,
                         **{'XMP ':53, 'EXIF':53, 'ICCP':53})
    return {'cases':len(results), 'observations':dict(stats), 'repair_sha256':repairs(out,samples),
            'status_counts':dict(Counter(r['status'] for r in results.values())),
            'captures':captures, 'inputs':{k:sha(c.data) for k,c in samples.items()}},results


suite = RasterSuite('webp','frames',cases,verify,{FULL:24,BAD:2},stage='N1.3',driver='N13WebpTest')
run, cross = suite.run, suite.cross
if __name__ == '__main__':
    suite.main()
