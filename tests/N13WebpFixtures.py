"""Repack frozen, synthetic libwebp encodes into independent RIFF test cases."""
from dataclasses import dataclass
from pathlib import Path
import struct

from N11IndexedBmp import BAD, FULL, LATER, LIMIT, PARTIAL, sha


def le(n, size=3):
    return n.to_bytes(size, 'little')


def chunk(tag, data):
    assert len(tag) == 4
    return tag + le(len(data), 4) + data + bytes(len(data) % 2)


def riff(*chunks):
    return chunk(b'RIFF', b'WEBP'+b''.join(chunks))


def parts(data):
    assert data[:4] == b'RIFF' and data[8:12] == b'WEBP' and 8+int.from_bytes(data[4:8], 'little') == len(data)
    pos = 12
    result = {}
    while pos < len(data):
        tag, n = struct.unpack_from('<4sI', data, pos)
        assert tag not in result and n
        result[tag] = data[pos+8:pos+8+n]
        pos += 8+n+n%2
    assert pos == len(data)
    return result


def streams():
    data = Path(__file__).with_name('N13WebpStreams.dat').read_bytes()
    assert sha(data) == '9adcd4faaf26edd0e725b571b1f88aec664dfb09933f8a72f3bede9b4bb7f4f5'
    result = []
    for i in range(224):
        n = 8+int.from_bytes(data[4:8], 'little')
        assert (b'VP8L' in parts(data[:n])) == (i % 2 == 0)
        result.append(data[:n])
        data = data[n:]
    assert not data
    return result


def control(width, height, flags):
    return chunk(b'VP8X', le(flags, 4)+le(width-1)+le(height-1))


def encoded(image):
    return b''.join(chunk(tag, value) for tag, value in parts(image).items() if tag != b'VP8X')


def geometry(image):
    fields = parts(image)
    if b'VP8L' in fields:
        bits = int.from_bytes(fields[b'VP8L'][1:5], 'little')
        return 1+(bits & 16383), 1+((bits >> 14) & 16383), bool(bits & (1 << 28))
    w, h = struct.unpack_from('<HH', fields[b'VP8 '], 6)
    return w, h, b'ALPH' in fields


def frame(image, x, y, ms, op):
    w, h, _ = geometry(image)
    assert not (x%2 or y%2)
    return chunk(b'ANMF', le(x//2)+le(y//2)+le(w-1)+le(h-1)+le(ms)+bytes([op])+encoded(image))


def anim(loop):
    return chunk(b'ANIM', b'\x17\x4f\xb7\x81'+le(loop, 2))


def envelope(size, frames, loop=0, meta=0, padding=False, alpha=True):
    animated = bool(loop is not None)
    flags = int(animated)*2 + int(alpha)*16 + meta
    body = [control(*size, flags)]
    if meta & 32:
        body.append(chunk(b'ICCP', b'\x00opaque\x80\xffprofile'))
    if animated:
        body.append(anim(loop))
    body.extend(frames)
    if meta & 8:
        body.append(chunk(b'EXIF', b'II*\x00\x08\x00\x00\x00\x00\x00\x00\x00\x00\x00'))
    if meta & 4:
        body.append(chunk(b'XMP ', b'<x:xmpmeta/> '))
    if padding:
        body.append(chunk(b'JUNK', bytes(range(251))*9))
    return riff(*body)


@dataclass(frozen=True)
class Case:
    data: bytes
    outcome: tuple = FULL
    batch: bool = False
    prefix_frames: int = 0
    attempted: bool = False


def cases():
    images = streams()
    result = {f'encoded-{i:03}': Case(im) for i, im in enumerate(images)}
    for i, mask in enumerate((0, 4, 8, 12, 32, 36, 40, 44)):
        for j, image in enumerate((images[16], images[17], images[44], images[45])):
            w, h, alpha = geometry(image)
            batch = mask in (8, 44)
            data = envelope((w, h), [encoded(image)], None, mask, batch, alpha)
            result[f'meta-{i}-{j}'] = Case(data, batch=batch)
    # Explicit, filtered ALPH (uncompressed and entropy coded). Reuse the
    # headerless lossless green stream as the compressed alpha plane.
    for i in (0, 6, 16, 48):
        vp8 = parts(images[i+1])[b'VP8 ']
        w, h, _ = geometry(images[i])
        for method in range(2):
            payload = (parts(images[i])[b'VP8L'][5:] if method else
                       bytes((n*23 + n//w*91) % 256 for n in range(w*h)))
            for prediction in range(4):
                for reduce in range(2):
                    header = bytes([method + 4*prediction + 16*reduce])
                    body = [chunk(b'ALPH', header+payload), chunk(b'VP8 ', vp8)]
                    batch = i == 16 and prediction == 3
                    result[f'alpha-{i}-{method}-{prediction}-{reduce}'] = Case(
                        envelope((w, h), body, None, 0, batch), batch=batch)
    # One-frame animations must remain distinguishable from stills.
    for i in (6, 7, 42, 43):
        w, h, alpha = geometry(images[i])
        item = frame(images[i], 0, 0, 0, 2)
        result[f'single-{i}'] = Case(envelope((w, h), [item], 1, 44, True, alpha), batch=True)
    for loop in (0, 1, 2, 65535):
        for seed in range(8):
            ids = [16+seed%2, 36, 35, 46, 37, 45, 44, 42]
            positions = [(0,0),(2,4),(8,8),(14,6),(2,2),(0,0),(0,0),(2,8)]
            durations = [0, 1, 9, 10, 33, 65535, 65536, 16777215]
            frames = [frame(images[index], x, y, ms, ((seed >> (j%3))+j)%4)
                      for j, (index, (x,y), ms) in enumerate(zip(ids, positions, durations, strict=True))]
            batch = seed % 4 == 0
            result[f'over-{loop}-{seed}'] = Case(envelope((33,31), frames, loop, 44, batch), batch=batch)
    simple = frame(images[6], 0, 0, 1, 0)
    for count in (2, 63, 64, 65, 4096, 4097):
        result[f'length-{count}'] = Case(envelope((3,5), [simple]*count, alpha=False),
                                         LIMIT if count > 64 else FULL)
    # In each budget case the actual compressed payload is small.
    for w, h, n in ((2049,1024,1), (1024,1025,4), (16384,16384,1)):
        result[f'canvas-limit-{w}'] = Case(envelope((w,h), [simple]*n), LIMIT)
    for tag, image in [('vp8l', images[44]), ('vp8', images[17]), ('animated', result['over-0-0'].data)]:
        result['suffix-'+tag] = Case(image + b'outside RIFF', PARTIAL)
        result['cut-'+tag] = Case(image[:-1], BAD)
        result['overrun-'+tag] = Case(image[:4] + le(0xffffffff,4) + image[8:], BAD)
        result['odd-'+tag] = Case(image[:4] + le(len(image)-9, 4) + image[8:], BAD)
    b = parts(images[6])[b'VP8L']
    v = parts(images[7])[b'VP8 ']
    l = chunk(b'VP8L', b)
    p = chunk(b'VP8 ', v)
    x = control(3,5,16)
    a = control(3,5,2)
    compressed = lambda payload: chunk(b'ALPH', payload)
    bad = {
        'empty': (), 'length': (l[:4]+le(0xffffffff,4)+l[8:],),
        'alignment': (l, b'JUNK\x01\0\0\0\0\x01'), 'chunk-tail': (l, b'!!'),
        'duplicate-image': (l,p), 'extended-late': (l,x), 'extended-duplicate': (x,x,l),
        'extended-flag': (control(3,5,1),l), 'extended-size': (control(3,4,0),l),
        'metadata-missing': (control(3,5,4),l), 'metadata-flag': (x,l,chunk(b'EXIF',b'x')),
        'metadata-duplicate': (control(3,5,8),l,chunk(b'EXIF',b'x'),chunk(b'EXIF',b'y')),
        'profile-late': (control(3,5,32),l,chunk(b'ICCP',b'xx')),
        'no-control': (a,simple), 'control-twice': (a,anim(0),anim(1),simple),
        'no-images': (a,anim(0)), 'unexpected-anim': (x,anim(1),simple),
        'anim-short': (a,chunk(b'ANIM',bytes(5)),simple),
        'outside': (a,anim(0),frame(images[6],2,0,1,1)),
        'reserved': (a,anim(0),frame(images[6],0,0,1,4)),
        'dim': (a,anim(0),simple[:14]+b'\x01'+simple[15:]),
        'double': (a,anim(0),chunk(b'ANMF',simple[8:]+l)),
        'no-rect': (a,anim(0),chunk(b'ANMF',simple[8:24])),
        'nested-control': (a,anim(0),chunk(b'ANMF',simple[8:24]+x+l)),
        'alpha-with-lossless': (x,compressed(bytes(16)),l),
        'alpha-short': (x,compressed(bytes(15)),p), 'alpha-late': (x,p,compressed(bytes(16))),
        'alpha-missing-flag': (control(3,5,0),compressed(bytes(16)),p),
        'alpha-twice': (x,compressed(bytes(16)),compressed(bytes(16)),p),
        'vp8l-short': (chunk(b'VP8L', b[:5]),), 'vp8l-magic': (chunk(b'VP8L', b'!'+b[1:]),),
        'vp8-inter': (chunk(b'VP8 ', bytes([v[0]|1])+v[1:]),),
        'vp8-start': (chunk(b'VP8 ', v[:3]+b'!'+v[4:]),),
        'vp8-control': (chunk(b'VP8 ', b'\xf0\xff\xff'+v[3:]),),
    }
    for value in (2,3,32,48,64,128,255):
        bad['alpha-flags-'+str(value)] = (x,compressed(bytes([value])+bytes(15)),p)
    for label, body in bad.items():
        result['broken-'+label] = Case(riff(*body), BAD)
    for version in range(1,8):
        result['version-'+str(version)] = Case(riff(chunk(b'VP8L',b[:4]+bytes([b[4]|version<<5])+b[5:])), LATER)
    for label, body in [('vp8l', chunk(b'VP8L',b[:6])), ('vp8',chunk(b'VP8 ',v[:10+(int.from_bytes(v[:3],"little")>>5)]))]:
        result['entropy-'+label] = Case(riff(body), BAD, attempted=True)
        last = chunk(b'ANMF',simple[8:24]+body)
        result['late-'+label] = Case(envelope((3,5), [simple]*3+[last], padding=True, alpha=False), BAD, batch=True,
                                     prefix_frames=3, attempted=True)
    result['entropy-alpha'] = Case(riff(x,compressed(b'\x01\0'),p), BAD, attempted=True)
    return result
