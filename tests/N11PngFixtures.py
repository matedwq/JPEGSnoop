"""PNG corpus generated from source samples. No native encoder or host zlib
compression heuristics are involved in the expected pixels or fixture bytes.
"""
from dataclasses import dataclass, replace
from itertools import product
import struct
import zlib

import png

FULL = ('FULL_DECODE', 'NONE')
BAD = ('DECODE_FAILED', 'MALFORMED_STRUCTURE')
LIMIT = ('CODEC_UNAVAILABLE', 'LIMIT_EXCEEDED')
LATER = ('CODEC_UNAVAILABLE', 'UNSUPPORTED_VARIANT')
REJECT = ('CODEC_UNAVAILABLE', 'UPSTREAM_REJECTION_UNCLASSIFIED')
PARTIAL = ('STRUCTURE_ONLY', 'PARTIAL_IMAGE_COVERAGE')
SIG = b'\x89PNG\r\n\x1a\n'
DEPTHS = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
# Pixel membership from the PNG specification's 8x8 tile. The reference
# writer never uses the decoder's start, stride or pass-size calculations.
ADAM = ('16462646', '77777777', '56565656', '77777777',
        '36463646', '77777777', '56565656', '77777777')


@dataclass(frozen=True)
class Case:
    data: bytes
    outcome: tuple
    pixels: bytes = b''
    attempted: bool = False
    suffix: int = 0
    batch: bool = False
    library: str = ''

    @property
    def size(self):
        return struct.unpack_from('>II', self.data, 16)


def chunk(tag, payload=b''):
    return struct.pack('>I', len(payload)) + tag + payload + struct.pack('>I', zlib.crc32(tag + payload))


def header(color=0, depth=8, w=1, h=1, adam=0, compression=0, method=0):
    return SIG + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, depth, color, compression, method, adam))


def stored(raw):
    # Split stored DEFLATE blocks explicitly for identical bytes on all runners.
    data = bytearray(b'\x78\x01')
    for i in range(0, max(1, len(raw)), 65535):
        part = raw[i:i + 65535]
        n = len(part)
        data.extend(struct.pack('<BHH', i + n == len(raw), n, 65535 - n))
        data.extend(part)
    return bytes(data) + struct.pack('>I', zlib.adler32(raw))


def idat(data, split=False):
    if not split:
        return chunk(b'IDAT', data)
    parts = [b'', data[:1], b'', data[1:2], data[2:-4], data[-4:-1], data[-1:], b'']
    return b''.join(chunk(b'IDAT', part) for part in parts)


END = chunk(b'IEND')


def packed(row, depth):
    if depth == 16:
        return struct.pack('>' + 'H' * len(row), *row)
    if depth == 8:
        return bytes(row)
    bits = ''.join(format(v, f'0{depth}b') for v in row)
    bits += '1' * (-len(bits) % 8)  # Unused low bits must never become samples.
    return int(bits, 2).to_bytes(len(bits) // 8, 'big')


def difference(current, prior, step, method):
    if not method:
        return current
    predicted = bytearray()
    for i, value in enumerate(current):
        left = current[i-step] if i >= step else 0
        up = prior[i]
        corner = prior[i-step] if i >= step else 0
        if method == 4:
            estimate = left + up - corner
            guess = min((left, up, corner), key=lambda v: abs(v - estimate))
        else:
            guess = (0, left, up, (left + up) // 2)[method]
        predicted.append((value - guess) % 256)
    return predicted


def scanlines(grid, depth, adam, method):
    step = (len(grid[0][0]) * depth + 7) // 8
    raw = bytearray()
    for part in ('1234567' if adam else '0'):
        prior = None
        for y, row in enumerate(grid):
            selected = [sample for x, pixel in enumerate(row)
                        if not adam or ADAM[y % 8][x % 8] == part for sample in pixel]
            if not selected:
                continue
            current = packed(selected, depth)
            if prior is None:
                prior = bytes(len(current))
            f = method if method < 5 else (int(part) + y) % 5
            raw.append(f)
            raw.extend(difference(current, prior, step, f))
            prior = current
    return bytes(raw)


def picture(color, depth, adam, method, w=19, h=13, *, transparent=False, batch=False,
            split=False, exhaustive=False, metadata=False, entries=0, full_alpha=False):
    maximum = 2**depth - 1
    channels = CHANNELS[color]
    pal = []
    meta = bytearray()
    if metadata:
        meta += chunk(b'sBIT', bytes([8 if color == 3 else depth]) * (3 if color == 3 else channels))
    if color == 3 or (metadata and color in (2, 6)):
        n = entries or (maximum + 1 if color == 3 else 3)
        pal = [bytes(((i * 23 + 11) % 256, (i * 113 + 5) % 256, (255 - i) % 256)) for i in range(n)]
        meta += chunk(b'PLTE', b''.join(pal))
    key, alpha = None, b''
    if transparent:
        if color == 3:
            count = len(pal) if full_alpha else max(1, len(pal) - 1)
            alpha = bytes((i * 127) % 256 for i in range(count))
            meta += chunk(b'tRNS', alpha)
        else:
            assert color in (0, 2)
            key = tuple((0x1234 + i * 0x2020) % (maximum + 1) for i in range(channels))
            meta += chunk(b'tRNS', struct.pack('>' + 'H' * channels, *key))
    if metadata:
        bg = bytes([len(pal) - 1]) if color == 3 else struct.pack('>H', maximum) * (1 if color in (0, 4) else 3)
        meta += chunk(b'bKGD', bg)
        if pal:
            meta += chunk(b'hIST', b'\0\1' * len(pal))
    grid = []
    pixels = bytearray()
    for y in range(h):
        row = []
        for x in range(w):
            i = y * w + x
            if color == 3:
                index = i % len(pal)
                row.append((index,))
                pixels.extend(pal[index][::-1])
                pixels.append(alpha[index] if index < len(alpha) else 255)
                continue
            if exhaustive:
                values = tuple((i + 8191 * c) % 65536 for c in range(channels))
            elif key and i < 2:
                # Only the first key matches. The second has the same rounded
                # display color at depth 16, but differs in a low source bit.
                values = key[:-1] + (key[-1] ^ i,)
            else:
                values = tuple((i * 337 + y * 51 + c * 733 + 13) % (maximum + 1) for c in range(channels))
                if color in (4, 6) and i < 3:
                    values = values[:-1] + ((0, maximum // 2, maximum)[i],)
            row.append(values)
            display = [round(255 * v / maximum) for v in values]
            rgb = display[:3] if color in (2, 6) else display[:1] * 3
            opacity = display[-1] if color in (4, 6) else (0 if values == key else 255)
            pixels.extend((*reversed(rgb), opacity))
        grid.append(row)
    data = header(color, depth, w, h, adam) + meta + idat(stored(scanlines(grid, depth, adam, method)), split) + END
    return Case(data, FULL, bytes(pixels), True, batch=batch)


def oracle(case):
    # PyPNG expands palettes, alpha and tRNS at source precision. Scale the
    # returned channels independently of the integer formula in native code.
    w, h, rows, info = png.Reader(bytes=case.data).asDirect()
    assert (w, h) == case.size
    depth = info['bitdepth']
    pixels = bytearray()
    for row in rows:
        values = bytes(row) if depth == 8 else bytes(round(v * 255 / (2**depth - 1)) for v in row)
        planes = info['planes']
        assert len(values) == w * planes
        out = bytearray(b'\xff' * (4 * w))
        for channel in range(3):
            source = 0 if info['greyscale'] else 2 - channel
            out[channel::4] = values[source::planes]
        if info['alpha']:
            out[3::4] = values[planes-1::planes]
        pixels += out
    assert pixels == case.pixels, 'independent source-precision PNG mismatch'


def pictures():
    cases = {}
    for color, depths in DEPTHS.items():
        for d, adam, f in product(depths, range(2), range(6)):
            for t in (False, True) if color in (0, 2, 3) else (False,):
                name = f'color-{color}-{d:02}-{adam}-{f}-{int(t)}'
                cases[name] = picture(color, d, adam, f, transparent=t, batch=f == 5,
                                      split=f in (3, 4), metadata=f == 2, full_alpha=f == 4)
    for color, d in ((0, 1), (3, 2), (2, 16), (4, 8), (6, 16)):
        for w, h in product(range(1, 10), repeat=2):
            cases[f'tiny-{color}-{w}-{h}'] = picture(color, d, 1, 5, w, h, transparent=color < 4)
    for color, adam in product((0, 2, 4, 6), range(2)):
        cases[f'all16-{color}-{adam}'] = picture(color, 16, adam, 5, 256, 256,
                                                  exhaustive=True, transparent=color == 0, split=True)
    for d in DEPTHS[3]:
        for adam in range(2):
            cases[f'short-table-{d}-{adam}'] = picture(3, d, adam, 4, 23, 15, transparent=True,
                                                       entries=(1 << d) - 1, metadata=True)
    for w, h in ((1, 513), (513, 1), (257, 33)):
        cases[f'edge-{w}-{h}'] = picture(3, 8, 1, 5, w, h, transparent=True, full_alpha=True)
    # Independently compressed fixed and dynamic Huffman blocks, frozen
    # to avoid host zlib encoder variation in cross-platform replay.
    for w, h, kind, stream in (
            (32, 8, 1, '78da6360606462666165c349318c0c0500734f02d1'),
            (135, 96, 2, '78daedce290100300c04b0eb3eff926ba07c24283449ad7deefb4d3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c061ac81f9601')):
        data = bytes.fromhex(stream)
        assert ((data[2] >> 1) & 3) == kind
        pattern = bytes(i % 7 for i in range(w))
        assert zlib.decompress(data) == (b'\0' + pattern) * h
        expected = b''.join(bytes([v, v, v, 255]) for v in pattern) * h
        # Consecutive IDAT chunks may be followed by legal ancillary chunks.
        after = chunk(b'tEXt', b'Note\0post-image comment')
        cases[f'huffman-{kind}'] = Case(header(w=w, h=h) + idat(data, True) + after + END,
                                        FULL, expected, True, batch=True)
    return cases


def failures():
    start = header()
    z = stored(b'\0\x42')
    line = idat(z)
    grey = start + line + END
    indexed = header(3, 1)
    pal = chunk(b'PLTE', b'\x11\x22\x33')
    alpha = chunk(b'tRNS', b'\0')
    palette_data = idat(stored(b'\0\0')) + END
    key = chunk(b'tRNS', b'\0\x42')
    meta = chunk(b'tEXt', b'Note\0PNG test')
    cases = {}

    def invalid(name, data, outcome=BAD, *, attempted=False, batch=False, library=''):
        cases[name] = Case(data, outcome, attempted=attempted, batch=batch, library=library)

    for color, d in product((*DEPTHS, 1, 5, 7, 255), (0, 1, 2, 3, 4, 5, 8, 12, 16, 255)):
        if d not in DEPTHS.get(color, ()):
            invalid(f'invalid-{color}-{d}', header(color, d) + line + END)
    for name, args in [('width', {'w': 0}), ('height', {'h': 0}), ('u31', {'w': 2**31}),
                       ('method', {'method': 1}), ('compression', {'compression': 1}), ('interlace', {'adam': 2})]:
        invalid('ihdr-' + name, header(**args) + line + END)
    invalid('signature', SIG[:4] + bytes(4) + grey[8:])
    invalid('ihdr-missing', SIG + line + END)
    invalid('ihdr-short', SIG + chunk(b'IHDR', bytes(12)) + line + END)
    invalid('ihdr-duplicate', start + grey[8:])
    invalid('bad-length', start + b'\xff\xff\xff\xff' + line[4:] + END)
    invalid('bad-name', start + chunk(b'A0Cd') + line + END)
    invalid('reserved-bit', start + chunk(b'test') + line + END)
    invalid('unknown-critical', start + chunk(b'UNKN') + line + END, LATER, batch=True)
    for name, pos in [('ihdr', 29), ('data', len(grey) - 16), ('end', len(grey) - 1)]:
        invalid('crc-' + name, grey[:pos] + bytes([grey[pos] ^ 1]) + grey[pos+1:])
    invalid('crc-metadata', start + meta[:-1] + bytes([meta[-1] ^ 1]) + line + END)
    invalid('missing-data', start + END)
    invalid('empty-data', start + idat(b'') * 2 + END)
    invalid('gap', start + idat(z[:3]) + meta + idat(z[3:]) + END, batch=True)
    invalid('no-end', start + line)
    invalid('bad-end', start + line + chunk(b'IEND', b'\0'))
    for name, before in [('absent', b''), ('empty', chunk(b'PLTE')), ('partial', chunk(b'PLTE', b'xx')),
                         ('many', chunk(b'PLTE', bytes(9))), ('duplicate', pal * 2),
                         ('trns-first', alpha + pal), ('empty-trns', pal + chunk(b'tRNS')),
                         ('large-trns', pal + key), ('repeat-trns', pal + alpha * 2),
                         ('bad-bg', pal + chunk(b'bKGD', b'\x01')), ('bg-first', chunk(b'bKGD', b'\0') + pal),
                         ('bad-hist', pal + chunk(b'hIST', bytes(4))),
                         ('sbit-order', pal + chunk(b'sBIT', b'\x08' * 3))]:
        invalid('palette-' + name, indexed + before + palette_data,
                batch=name in ('absent', 'many', 'large-trns', 'bad-bg', 'bad-hist'))
    invalid('palette-over256', header(3, 8) + chunk(b'PLTE', bytes(771)) + palette_data)
    invalid('palette-grey', start + pal + line + END)
    invalid('palette-grey-alpha', header(4, 8) + pal + line + END)
    invalid('palette-after-trns', header(2) + chunk(b'tRNS', bytes(6)) + pal + line + END)
    invalid('palette-after-bg', header(2) + chunk(b'bKGD', bytes(6)) + pal + line + END)
    invalid('palette-late', header(2) + line + pal + END)
    invalid('key-grey-depth', header(0, 2) + key + line + END, batch=True)
    invalid('key-rgb-depth', header(2) + chunk(b'tRNS', bytes(4) + b'\1\0') + line + END)
    invalid('key-grey-size', start + alpha + line + END)
    invalid('key-rgb-size', header(2) + key + line + END)
    for color in (4, 6):
        invalid(f'key-for-alpha-{color}', header(color) + key + line + END)
    for name, tag, val in [('key', b'tRNS', b'\0\x42'), ('sbit', b'sBIT', b'\x08'), ('bg', b'bKGD', b'\0\0')]:
        invalid('duplicate-' + name, start + chunk(tag, val) * 2 + line + END)
        invalid('late-' + name, start + line + chunk(tag, val) + END)
    invalid('hist-absent', start + chunk(b'hIST', bytes(2)) + line + END)
    invalid('hist-duplicate', indexed + pal + chunk(b'hIST', bytes(2)) * 2 + palette_data)
    invalid('bg-large', start + chunk(b'bKGD', b'\1\0') + line + END)
    invalid('sbit-large', start + chunk(b'sBIT', b'\x09') + line + END, batch=True)
    invalid('sbit-zero', start + chunk(b'sBIT', b'\0') + line + END)
    invalid('sbit-size', start + chunk(b'sBIT', bytes([8, 8])) + line + END)
    for name, stream in [('short', z[:7]), ('method', b'\x79\x18' + z[2:]), ('check', b'\x78\0' + z[2:]),
                         ('window', b'\x88\x1c' + z[2:]), ('dictionary', b'\x78\x20' + z[2:])]:
        invalid('zlib-' + name, start + idat(stream, True) + END)
    # Correct chunk CRCs, deliberately damaged compressed payloads.
    for name, stream in [('adler', z[:-1] + bytes([z[-1] ^ 1])), ('short', stored(b'\0')),
                         ('long', stored(b'\0\x42\0')), ('second-stream', z + z),
                         ('junk', z[:-4] + b'\0' + z[-4:]), ('block', z[:2] + b'\x07' + z[3:]),
                         ('complement', z[:5] + b'\0\0' + z[7:])]:
        invalid('entropy-' + name, start + idat(stream, True) + END, REJECT, attempted=True,
                batch=name in ('adler', 'second-stream'))
    invalid('bad-filter', start + idat(stored(b'\x05\x42')) + END, attempted=True, batch=True)
    invalid('bad-sample', indexed + pal + idat(stored(b'\0\x80')) + END, attempted=True, batch=True)
    # Each pass has an independent filter row and a real last sample.
    raw = bytearray()
    spans = []
    for part in '1234567':
        begin = len(raw)
        for row in ADAM:
            if part in row:
                raw += bytes(1 + row.count(part))
        spans.append((begin, len(raw)))
    for i, (begin, end) in enumerate(spans, 1):
        for kind, pos, value in [('filter', begin, 5), ('index', end - 1, 1)]:
            broken = raw.copy()
            broken[pos] = value
            invalid(f'pass-{i}-{kind}', header(3, 8, 8, 8, 1) + pal + idat(stored(broken)) + END,
                    attempted=True, batch=i == 7)
        invalid(f'pass-{i}-cut', header(0, 8, 8, 8, 1) + idat(stored(raw[:end-1])) + END,
                REJECT, attempted=True)
    invalid('empty-pass-row', header(adam=1) + idat(stored(b'\0\x42\0')) + END, REJECT, attempted=True)
    invalid('raster-service', header(w=2048, h=1025) + line + END, LIMIT, library='STRUCTURE_REQUESTED')
    invalid('raster-codec', header(w=8192, h=2049) + line + END, LIMIT)
    # For RGBA16 at this size, the non-interlaced stream fits with one byte
    # to spare. Adam7's additional rows cross the codec's 64 MiB ceiling.
    for adam in (0, 1):
        invalid(f'filtered-{adam}', header(6, 16, 1024, 8191, adam) + line + END, LIMIT,
                library='LIMIT_EXCEEDED' if adam else 'STRUCTURE_REQUESTED')
    for name, suffix in [('tail', b'JUNK'), ('concatenated', grey), ('iend-again', END)]:
        cases[name] = Case(grey + suffix, PARTIAL, b'\x42\x42\x42\xff', True, len(suffix))
    return cases


def cases():
    samples = pictures() | failures()
    for key, case in samples.items():
        if case.batch and len(case.data) < 2048:
            # Batch's export floor is 2 KiB. A valid comment precedes PLTE
            # and IDAT and leaves all pixel and error conditions unchanged.
            filler = chunk(b'tEXt', b'Comment\0' + b'P' * 2048)
            samples[key] = replace(case, data=case.data[:33] + filler + case.data[33:])
    return samples
