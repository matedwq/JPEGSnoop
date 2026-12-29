"""Deterministic APNG samples, independent source pixels and display rules."""
from dataclasses import dataclass, replace
from fractions import Fraction
from functools import lru_cache
from itertools import product
import struct
import zlib

from N11PngFixtures import (BAD, DEPTHS, END, FULL, LATER, LIMIT, PARTIAL, REJECT, SIG,
                            Case as Still, chunk, header, idat, oracle, picture, stored)


@dataclass(frozen=True)
class Frame:
    image: Still
    x: int = 0
    y: int = 0
    dispose: int = 0
    blend: int = 0
    num: int = 0
    den: int = 0


@dataclass(frozen=True)
class Animation:
    data: bytes
    outcome: tuple = FULL
    plays: int = 0
    declared: int = 0  # zero for rejection before pixel decoding
    separate: bool = False
    poster: bytes = b''
    frames: tuple = ()  # confirmed prefix on a late fault
    suffix: int = 0
    batch: bool = False
    format: str = 'APNG'

    @property
    def size(self):
        return struct.unpack_from('>II', self.data, 16)


def chunks(data):
    assert data[:8] == SIG
    pos = 8
    while pos < len(data):
        n, tag = struct.unpack_from('>I4s', data, pos)
        value = data[pos+8:pos+8+n]
        assert data[pos:pos+12+n] == chunk(tag, value)
        yield tag, value
        pos += n + 12
    assert pos == len(data)


def control(number, w, h, x=0, y=0, num=0, den=0, dispose=0, blend=0):
    return chunk(b'fcTL', struct.pack('>IIIIIHHBB', number, w, h, x, y, num, den, dispose, blend))


def fdat(number, data):
    return chunk(b'fdAT', struct.pack('>I', number) + data)


def actl(count, plays):
    return chunk(b'acTL', struct.pack('>II', count, plays))


def pieces(image):
    oracle(image)  # Independent PyPNG, including tRNS and 16-bit scaling.
    parts = list(chunks(image.data))
    meta = b''.join(chunk(tag, data) for tag, data in parts[1:-1] if tag != b'IDAT')
    return meta, b''.join(value for tag, value in parts if tag == b'IDAT')


def animation(frames, plays, *, poster=None, split=False, reversed_controls=False, batch=False):
    base = poster or frames[0].image
    meta, default = pieces(base)
    result = [base.data[:33], meta, actl(len(frames), plays)]
    if poster:
        result.append(idat(default, split))
    seq = 0
    for i, frame in enumerate(frames):
        image = frame.image
        fields, data = pieces(image)
        assert fields == meta and image.data[24:29] == base.data[24:29]
        result.append(control(seq, *image.size, frame.x, frame.y, frame.num, frame.den, frame.dispose, frame.blend))
        seq += 1
        if not i and not poster:
            if reversed_controls:
                result[-2], result[-1] = result[-1], result[-2]
            result.append(idat(data, split))
            continue
        for j, part in enumerate([b'', data[:1], b'', data[1:2], data[2:-1], data[-1:], b''] if split else [data]):
            result.append(fdat(seq, part))
            seq += 1
            if split and j == 1:
                result.append(chunk(b'tEXt', b'Comment\0between frame data chunks'))
    return Animation(b''.join(result) + END, FULL, plays, len(frames), poster is not None,
                     poster.pixels if poster else b'', tuple(frames), batch=batch)


@lru_cache(maxsize=8192)
def over(dst, src):
    # Work in exact normalized fractions and round only at BGRA8 output.
    if not src[3]:
        return dst
    if not dst[3] or src[3] == 255:
        return src
    a, b = Fraction(src[3], 255), Fraction(dst[3], 255)
    opacity = 1 - (1 - a) * (1 - b)
    colors = [(a * s + (1 - a) * b * d) / opacity for d, s in zip(dst[:3], src[:3])]
    return bytes(int(v + Fraction(1, 2)) for v in [*colors, opacity * 255])


def displayed(case):
    # A full independent snapshot, even for small PREVIOUS rectangles.
    # The separate poster is never used to initialize the canvas.
    w, h = case.size
    canvas = [bytes(4)] * (w*h)
    for i, frame in enumerate(case.frames):
        original = canvas.copy()
        fw, fh = frame.image.size
        affected = [(frame.y+y)*w + frame.x+x for y in range(fh) for x in range(fw)]
        for j, target in enumerate(affected):
            pixel = frame.image.pixels[4*j:4*j+4]
            canvas[target] = over(canvas[target], pixel) if frame.blend else pixel
        yield b''.join(canvas)
        if frame.dispose == 2 and i:
            canvas = original
        elif frame.dispose:
            for target in affected:
                canvas[target] = bytes(4)


def rgba(w, h, pixel):
    rows = [b''.join(bytes(pixel(x, y)) for x in range(w)) for y in range(h)]
    stream = stored(b''.join(b'\0' + line for line in rows))
    bgra = bytearray(b''.join(rows))
    bgra[::4], bgra[2::4] = bgra[2::4], bgra[::4]
    return Still(header(6, 8, w, h) + idat(stream) + END, FULL, bytes(bgra), True)


def valid():
    samples = {}
    for color, depths in DEPTHS.items():
        for d, adam, poster in product(depths, (0, 1), (False, True)):
            for key in ((0, 1) if color in (0, 2, 3) else (0,)):
                def tile(w, h, method):
                    return picture(color, d, adam, method, w, h, transparent=bool(key), metadata=True)
                base = tile(13, 11, 5)
                first = Frame(tile(8, 7, 4), 3, 2, 2, 1) if poster else Frame(base, dispose=2, blend=adam)
                frames = [first, Frame(tile(9, 9, 0), 1, 0, 0, 0, 1, 2),
                          Frame(tile(7, 6, 1), 3, 2, 2, 1, 65535, 65535),
                          Frame(tile(5, 5, 2), 5, 1, 2, 0, 7, 0),
                          Frame(tile(8, 9, 3), 2, 2, 1, 1, 0, 31),
                          Frame(tile(2, 3, 4), 11, 8, 1, 0, 1, 65535),
                          Frame(tile(1, 1, 5), 0, 0, 0, 1, 65535, 1)]
                name = f'color-{color}-{d:02}-{adam}-{int(poster)}-{key}'
                samples[name] = animation(frames, (0, 1, 2, 3)[2 * adam + poster], poster=base if poster else None,
                                          split=True, batch=key == int(color in (0, 2, 3)))
    # Consecutive, overlapping and disjoint regions for every pair of operations.
    base = rgba(7, 6, lambda x, y: (19*x, 33*y, 217, 255))
    a = rgba(5, 4, lambda x, y: (200, 18*y, 29, (0, 1, 128, 254, 255)[x]))
    b = rgba(4, 5, lambda x, y: (x, 231, 83, (255, 128, 127, 1, 0)[y]))
    sentinel = rgba(1, 1, lambda x, y: (59, 37, 11, 0))
    for p, d, op, d2, op2 in product(range(2), range(3), range(2), range(3), range(2)):
        frames = ([Frame(base)] if not p else []) + [Frame(a, 1, 1, d, op), Frame(b, 3, 0, d2, op2),
                                                       Frame(sentinel, 0, 5, 2, 1)]
        samples[f'ops-{p}-{d}-{op}-{d2}-{op2}'] = animation(frames, 2, poster=base if p else None)
    for count, plays, p in product((1, 2, 5), (0, 1, 2, 3, 4, 0x7fffffff), (0, 1)):
        first = Frame(sentinel, 6, 5, 2, 0, 0, 0) if p else Frame(base, dispose=1)
        frames = [first] + [Frame(a, 1, 1, k % 3, k % 2, k, 7) for k in range(count - 1)]
        samples[f'loop-{count}-{plays}-{p}'] = animation(frames, plays, poster=base if p else None,
                                                        batch=count == 1 and plays in (0, 1))
    samples['control-before-actl'] = animation([Frame(base), Frame(a)], 2, reversed_controls=True)
    samples['frame-limit'] = animation([Frame(sentinel)] * 64, 0, batch=True)
    bottom = rgba(256, 256, lambda x, y: (13, 240, 73, x))
    top = rgba(256, 256, lambda x, y: (231, 7, 199, y))
    samples['alpha-pairs'] = animation([Frame(bottom), Frame(top, blend=1)], 1)
    # Independent whole-animation replay in Pillow for binary alpha and
    # unambiguous SOURCE/OVER colors. Fractional alpha uses the exact oracle.
    mask = rgba(4, 3, lambda x, y: (19, 111, 221, 255) if (x+y) % 2 else (0, 0, 0, 0))
    for p, d, op in product(range(2), range(3), range(2)):
        frames = [Frame(base, num=3, den=100), Frame(mask, 1, 1, d, op, 5, 100),
                  Frame(mask, 3, 2, 2, 1, 7, 100), Frame(mask, 0, 3, 1, 0, 9, 100)]
        samples[f'pillow-{p}-{d}-{op}'] = animation(frames, 2, poster=base if p else None)
    # Compressed fixed and dynamic DEFLATE entries independent of the host encoder.
    for w, h, kind, encoded in (
            (9, 5, 1, '78da636060646266616563e76020920500109a00b5'),
            (96, 64, 2, '78daedcdb70d00200c00b05003fc7f3057302079f3e688525b1f33d73e4f1802814020100804028140201008040281402010087e0b2ea8d67501')):
        stream = bytes.fromhex(encoded)
        row = bytes(x % 11 for x in range(w))
        assert (stream[2] >> 1) & 3 == kind and zlib.decompress(stream) == (bytes(1) + row) * h
        tile = Still(header(w=w, h=h) + idat(stream) + END, FULL,
                     b''.join(bytes([x, x, x, 255]) for x in row) * h, True)
        samples[f'huffman-{kind}'] = animation([Frame(tile), Frame(tile, blend=1)], 2, split=True, batch=True)
    return samples


def failures():
    samples = {}
    z = stored(b'\0\x42')
    hd = header()
    data = idat(z)
    one = actl(1, 1)
    first = control(0, 1, 1)
    second = control(1, 1, 1)
    last = fdat(2, z)
    start = hd + actl(2, 1) + first + data
    valid_one = hd + one + first + data
    base = start + second

    def invalid(name, payload, outcome=BAD, *, batch=False, fmt='APNG'):
        samples[name] = Animation(payload + END, outcome, batch=batch, format=fmt)

    invalid('no-actl', hd + first + data, fmt='PNG')
    invalid('late-actl', hd + data + one + first + fdat(1, z), fmt='PNG')
    invalid('short-actl', hd + chunk(b'acTL', bytes(7)) + data, fmt='PNG')
    invalid('duplicate-actl', hd + one + one + first + data)
    invalid('zero-count', hd + actl(0, 1) + first + data)
    invalid('count-high-bit', hd + actl(1 << 31, 1) + first + data)
    for n in (0x80000000, 0xffffffff):
        invalid(f'plays-{n}', hd + actl(1, n) + first + data, batch=True)
    invalid('missing-control', hd + one + data)
    invalid('extra-control', valid_one + second + last, batch=True)
    invalid('too-few-frames', start)
    invalid('no-idat', hd + one + first + fdat(1, z))
    invalid('small-default', header(w=2) + one + first + idat(stored(b'\0\x42\x42')), batch=True)
    invalid('duplicate-default', hd + actl(2, 1) + first + second + data)
    invalid('fdat-before-idat', hd + one + first + fdat(1, z) + data)
    invalid('fdat-after-default', valid_one + fdat(1, z), batch=True)
    invalid('fdat-without-frame', hd + one + data + fdat(0, z))
    invalid('interrupted-idat', hd + one + idat(z[:5]) + first + idat(z[5:]) + fdat(1, z))
    invalid('idat-after-fdat', base + last + data)
    invalid('missing-fdat', base, batch=True)
    invalid('empty-fdat', base + fdat(2, b'') + fdat(3, b''))
    invalid('short-fdat', base + chunk(b'fdAT', bytes(3)))
    invalid('missing-middle-data', hd + actl(3, 1) + first + data + second + control(2, 1, 1) + fdat(3, z))
    invalid('missing-poster-data', hd + one + idat(b'') + first + fdat(1, z))
    invalid('short-fctl', start + chunk(b'fcTL', bytes(25)) + last)
    invalid('long-fctl', start + chunk(b'fcTL', bytes(27)) + last)
    invalid('first-sequence', hd + one + second + data)
    invalid('unknown-critical', base + chunk(b'ABCD') + last, LATER, batch=True)
    for n in (0, 2, 99, 0xffffffff):
        invalid(f'control-seq-{n}', start + control(n, 1, 1) + last)
    for n in (0, 1, 3, 0x80000000):
        invalid(f'data-seq-{n}', base + fdat(n, z), batch=n == 3)
    for i, rect in enumerate(((0, 1, 0, 0), (1, 0, 0, 0), (2, 1, 0, 0), (1, 2, 0, 0),
                               (1, 1, 1, 0), (1, 1, 0, 1), (1, 1, 0xffffffff, 0),
                               (0xffffffff, 1, 1, 0), (1, 1, 0, 0x80000000))):
        invalid(f'rect-{i}', start + control(1, *rect) + last, batch=i == 4)
    for d, b in ((3, 0), (255, 0), (0, 2), (0, 255)):
        invalid(f'ops-invalid-{d}-{b}', start + control(1, 1, 1, dispose=d, blend=b) + last, batch=d+b < 5)
    for i, stream in enumerate((z[:7], b'\x79\x18'+z[2:], b'\x78\0'+z[2:], b'\x88\x1c'+z[2:], b'\x78\x20'+z[2:])):
        invalid(f'zlib-{i}', base + fdat(2, stream[:1]) + fdat(3, stream[1:]), batch=i == 4)
    for i, part in enumerate((one, first, data, second, last, END)):
        sample = (valid_one + END) if i < 3 else (base + last + END)
        at = sample.index(part) + len(part) - 1
        samples[f'crc-{i}'] = Animation(sample[:at] + bytes([sample[at] ^ 1]) + sample[at+1:], BAD,
                                        format='PNG' if i == 0 else 'APNG')
    for n in (65, 4097, 0x7fffffff):
        invalid(f'count-limit-{n}', hd + actl(n, 1) + first + data, LIMIT)
    # Work includes the poster in retained bytes but never in display work.
    wh = header(w=1024, h=1024)
    full = control(0, 1024, 1024)
    invalid('retained', wh + actl(3, 1) + full + data + control(1, 1024, 1024) + last +
            control(3, 1, 1) + fdat(4, z), LIMIT)
    invalid('poster-retained', wh + actl(2, 1) + data + full + fdat(1, z) +
            control(2, 1, 1) + fdat(3, z), LIMIT)
    invalid('canvas-work', wh + actl(5, 1) + full + data + b''.join(
        control(2*i+1, 1, 1) + fdat(2*i+2, z) for i in range(4)), LIMIT)

    # A corrupt rectangle can follow successfully returned earlier frames.
    # These data errors all have valid container CRCs and a valid zlib header.
    pixel = Still(hd + data + END, FULL, b'\x42\x42\x42\xff', True)
    for poster in (False, True):
        good = animation([Frame(pixel)] * 5, 3, poster=pixel if poster else None)
        for pos in range(-int(poster), 5):
            for fault, stream, outcome in [
                    ('filter', stored(b'\x05\x42'), BAD),
                    ('adler', z[:-1] + bytes([z[-1] ^ 1]), REJECT),
                    ('short', stored(b'\0'), REJECT),
                    ('extra', z + z, REJECT),
                    ('block', z[:2] + b'\x07' + z[3:], REJECT)]:
                out = bytearray(SIG)
                index = -int(poster)
                for tag, value in chunks(good.data):
                    if tag in (b'IDAT', b'fdAT'):
                        if index == pos:
                            value = (value[:4] if tag == b'fdAT' else b'') + stream
                        index += 1
                    out += chunk(tag, value)
                assert index == 5
                samples[f'corrupt-{int(poster)}-{pos}-{fault}'] = replace(
                    good, data=bytes(out), outcome=outcome, poster=good.poster if pos >= 0 else b'',
                    frames=good.frames[:max(0, pos)], batch=pos == 4 and fault in ('adler', 'filter'))
        for k, tail in enumerate((b'EXTRA', END, good.data)):
            samples[f'tail-{int(poster)}-{k}'] = replace(good, data=good.data+tail, outcome=PARTIAL, suffix=len(tail))
    # Indexed Adam7. Place a bad filter or palette index in each pass of
    # the final frame while keeping the first rectangle valid.
    palette = chunk(b'PLTE', b'\x11\x22\x33')
    raw = bytearray()
    offsets = []
    for width, height in ((1, 1), (1, 1), (2, 1), (2, 2), (4, 2), (4, 4), (8, 4)):
        offsets.append(len(raw))
        raw += bytes((width+1)*height)
    first_image = header(3, 8, 8, 8, 1) + palette + idat(stored(raw)) + END
    still = Still(first_image, FULL, b'\x33\x22\x11\xff' * 64, True)
    valid_pair = animation([Frame(still), Frame(still)], 0)
    for i, pos in enumerate(offsets, 1):
        for kind, off, v in (('filter', pos, 5), ('index', pos+1, 1)):
            broken = raw.copy()
            broken[off] = v
            value = valid_pair.data.replace(fdat(2, stored(raw)), fdat(2, stored(broken)))
            assert value != valid_pair.data
            samples[f'pass-{i}-{kind}'] = replace(valid_pair, data=value, outcome=BAD,
                                                  frames=valid_pair.frames[:1], batch=i == 7)
    return samples


@lru_cache(maxsize=1)
def _all():
    positive, negative = valid(), failures()
    assert not positive.keys() & negative.keys()
    result = {**positive, **negative}
    for key, case in result.items():
        if case.batch and len(case.data) < 2048:
            filler = chunk(b'tEXt', b'Comment\0' + b'A' * 2048)
            result[key] = replace(case, data=case.data[:33] + filler + case.data[33:])
    return result


def cases():
    return _all().copy()
