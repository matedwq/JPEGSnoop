"""N1.1 independent raster, file service, Windows Batch and cross-platform replay."""
import argparse
from collections import Counter
from dataclasses import dataclass, replace
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess

from PIL import Image

if not __debug__:
    raise RuntimeError('Assertions required')

FULL = ('FULL_DECODE', 'NONE')
BAD = ('DECODE_FAILED', 'MALFORMED_STRUCTURE')
LATER = ('CODEC_UNAVAILABLE', 'UNSUPPORTED_VARIANT')
LIMIT = ('CODEC_UNAVAILABLE', 'LIMIT_EXCEEDED')
PARTIAL = ('STRUCTURE_ONLY', 'PARTIAL_IMAGE_COVERAGE')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(w, h, pixels):
    result = 14695981039346656037
    for b in struct.pack('<II', w, h) + pixels:
        result = ((result ^ b) * 1099511628211) % (1 << 64)
    return result


@dataclass(frozen=True)
class Case:
    data: bytes
    outcome: tuple
    width: int = 0
    height: int = 0
    pixels: bytes = b''
    indexed: bool = False
    batch: bool = False
    direct: bool = False
    rle: bool = False
    stream_checked: bool = False

    @property
    def has_oracle(self):
        return self.direct or self.indexed or self.rle


def bmp(depth, w, h, data, palette=b'', count=0, header=40, compression=0):
    if header == 12:
        dib = struct.pack('<IHHHH', 12, w, h, 1, depth)
    else:
        dib = struct.pack('<IiiHHIIiiII', header, w, h, 1, depth, compression,
                          len(data), 0, 0, count, 0) + bytes(header - 40)
    start = 14 + len(dib) + len(palette)
    return struct.pack('<2sIHHI', b'BM', start + len(data), 0, 0, start) + dib + palette + data


def patch(data, offset, value, size=4):
    return data[:offset] + value.to_bytes(size, 'little') + data[offset + size:]


def indexed(depth, w, h, top=False, *, header=40, count=0, gap=0, batch=False):
    colors = count or 1 << depth
    bgr = [bytes((i, (i * 37 + 17) % 256, (i * 13 + 83) % 256)) for i in range(colors)]
    # Derive expected pixels from original coordinates before packing any indices.
    rows = [[(x * 71 + y * 11 + x // 5 + y // 3) % colors for x in range(w)] for y in range(h)]
    if w >= colors:
        rows[0][:colors] = range(colors)
    rows[-1][-1] = colors - 1
    pixels = b''.join(bgr[i] + b'\xff' for row in rows for i in row)
    palette = b''.join(c + (b'' if header == 12 else b'\0' if batch else b'\x67') for c in bgr)
    packed = bytearray()
    for row in rows if top else reversed(rows):
        bits = ''.join(format(i, f'0{depth}b') for i in row)
        bits += ('0' if batch else '1') * (-len(bits) % 8)
        packed += int(bits, 2).to_bytes(len(bits) // 8, 'big')
        packed += (b'\0' if batch else b'\xda') * (-len(packed) % 4)
    raw = bmp(depth, w, -h if top else h, packed, palette + b'\xa9' * gap, count, header)
    return Case(raw, FULL, w, h, pixels, True, batch)


def baseline():
    # The same twelve 4x2 inputs used to measure 1.8.6.9.1 before this change.
    red, green = b'\0\0\xff', b'\0\xff\0'
    rgb = green * 4 + red * 4
    rgba = (green + b'\0') * 4 + (red + b'\0') * 4
    pixels = (red + b'\xff') * 4 + (green + b'\xff') * 4
    table = red + b'\0' + green + b'\0'
    result = {}
    for name, raw in [('rgb24', bmp(24, 4, 2, rgb)),
                      ('rgb24-topdown', bmp(24, 4, -2, red * 4 + green * 4)),
                      ('rgb32', bmp(32, 4, 2, rgba))]:
        result[name] = Case(raw, FULL, 4, 2, pixels)
    for depth, row in [(1, b'\xf0'), (4, b'\x11\x11'), (8, b'\1' * 4)]:
        raw = bmp(depth, 4, 2, row.ljust(8, b'\0'), table, 2)
        result[f'palette{depth}'] = Case(raw, FULL, 4, 2, pixels, True)
    promoted = {
        'rgb16-555': bmp(16, 4, 2, b'\xe0\x03' * 4 + b'\0\x7c' * 4),
        'bitfields16-565': bmp(16, 4, 2, b'\xe0\x07' * 4 + b'\0\xf8' * 4,
                               struct.pack('<III', 0xf800, 0x07e0, 0x1f), compression=3),
        'bitfields32': bmp(32, 4, 2, rgba, struct.pack('<III', 0xff0000, 0xff00, 0xff), compression=3),
    }
    result.update({name: Case(raw, FULL, 4, 2, pixels, direct=True) for name, raw in promoted.items()})
    compressed = {
        'rle4': bmp(4, 4, 2, bytes([4, 17, 0, 0, 4, 0, 0, 1]), table, 2, compression=2),
        'rle8': bmp(8, 4, 2, bytes([4, 1, 0, 0, 4, 0, 0, 1]), table, 2, compression=1),
    }
    result.update({name: Case(raw, FULL, 4, 2, pixels, rle=True) for name, raw in compressed.items()})
    deferred = {
        'core12-bgr24': bmp(24, 4, 2, rgb, header=12),
    }
    result.update({name: Case(raw, LATER) for name, raw in deferred.items()})
    for case in result.values():
        pillow(case.data, pixels)
    return result


def pillow(data, pixels):
    with Image.open(io.BytesIO(data)) as image:
        assert image.convert('RGBA').tobytes('raw', 'BGRA') == pixels


# Layouts are MSB first. Build the masks and reference pixels from the labels,
# independently of the native shifts and integer channel scaling.
RGB555 = 'xrrrrrgggggbbbbb'
RGB565 = 'rrrrrggggggbbbbb'
BGRX = 'xxxxxxxxrrrrrrrrggggggggbbbbbbbb'
BGRA = 'aaaaaaaa' + BGRX[8:]


def direct(layout, compression, *, header=40, top=False, w=7, h=5, exhaustive=False,
           gap=b'', palette=b'', batch=False):
    depth = len(layout)
    assert depth in (16, 32) and compression in (0, 3, 6)
    assert compression or layout == RGB555
    channels = {}
    masks = []
    for name in 'rgba':
        bits = layout.count(name)
        if bits:
            first = layout.index(name)
            assert layout[first:first + bits] == name * bits
            channels[name] = (slice(first, first + bits), 2**bits - 1)
        masks.append(int(''.join('1' if x == name else '0' for x in layout), 2))
    if exhaustive:
        assert depth == 16
        w = h = 256
    pixel_bytes = bytearray()
    rows = []
    for y in range(h):
        row = bytearray()
        for x in range(w):
            index = y * w + x
            if exhaustive:
                word = index
            elif index < 4:
                word = (0, 2**depth - 1, 1 << (depth - 1), 1)[index]
            else:
                word = (index * 0x9e3779b1 + y * 73) % (1 << depth)
            row.extend(word.to_bytes(depth // 8, 'little'))
            binary = format(word, f'0{depth}b')
            for key in 'bgra':
                if key not in channels:
                    assert key == 'a'
                    pixel_bytes.append(255)
                else:
                    field, maximum = channels[key]
                    # All maxima are odd. There are no half-way cases.
                    pixel_bytes.append(round(int(binary[field], 2) * 255 / maximum))
        rows.append(bytes(row) + b'\x9b' * (-len(row) % 4))
    raster = b''.join(rows if top else reversed(rows))
    external = embedded = b''
    if compression:
        count = 4 if compression == 6 or header >= 56 else 3
        packed = struct.pack('<' + 'I' * count, *masks[:count])
        if header == 40:
            external = packed
        else:
            assert header >= 40 + len(packed)
            embedded = packed
    assert len(palette) % 4 == 0
    raw = bmp(depth, w, -h if top else h, raster, external + palette + gap,
              len(palette) // 4, header, compression)
    if embedded:
        raw = raw[:54] + embedded + raw[54 + len(embedded):]
    return Case(raw, FULL, w, h, bytes(pixel_bytes), direct=True, batch=batch)


def bitfield_cases():
    result = {}
    for name, layout, compression, header in (
            ('555', RGB555, 0, 40), ('565', RGB565, 3, 40),
            ('1555', 'a' + RGB555[1:], 6, 40), ('4444', 'aaaarrrrggggbbbb', 3, 56)):
        result['words-' + name] = direct(layout, compression, header=header, exhaustive=True)
    for name, layout, compression in [('rgb555', RGB555, 0), ('fields555', RGB555, 3),
                                      ('rgb565', RGB565, 3), ('rgb32', BGRX, 3)]:
        for top in (True, False):
            key = name + ('-top' if top else '-bottom')
            for header in (40, 52, 56, 108, 124):
                result[f'{key}-{header}'] = direct(layout, compression, header=header, top=top)
    for name, layout, compression, header in (
            ('argb1555', 'a' + RGB555[1:], 6, 56),
            ('a4b4g4r4', 'aaaabbbbggggrrrr', 3, 108),
            ('rgb101010a2', 'r'*10 + 'g'*10 + 'b'*10 + 'aa', 3, 124),
            ('bgra8', BGRA, 6, 40), ('rgba8', 'a'*8 + 'b'*8 + 'g'*8 + 'r'*8, 6, 124),
            ('bgr565', RGB565.translate(str.maketrans('rb', 'br')), 3, 52),
            ('holes', 'xrrrxxggggxbbbbb', 3, 40), ('one-bit', 'rgb' + 'x'*13, 3, 40),
            ('wide', 'gb' + 'r'*30, 3, 40), ('wide-alpha', 'a'*29 + 'bgr', 6, 108)):
        for top in (True, False):
            for w in (1, 2, 3, 17):
                result[f'{name}-{int(top)}-{w}'] = direct(layout, compression, header=header, top=top,
                                                          w=w, gap=b'\x00\x81\xfc')
    for name, layout, comp, header in (('opt555', RGB555, 0, 40), ('opt565', RGB565, 3, 40),
                                       ('opt32', BGRA, 6, 108)):
        result[name] = direct(layout, comp, header=header, palette=b'\x80\x9a\xcf\0' * 2)
    base = result['rgb565-top-40']
    result['direct-auto-size'] = replace(base, data=patch(base.data, 34, 0))
    result['direct-tail'] = Case(patch(base.data + b'junk', 2, len(base.data) + 4), PARTIAL)
    result['direct-v5-profile'] = Case(patch(result['rgb32-top-124'].data, 130, 32), LATER)
    result['direct-oversize'] = Case(patch(base.data, 22, 0x7fffffff), LIMIT)
    result['direct-unknown-dib'] = Case(direct(RGB565, 3, header=64).data, LATER)
    alpha = direct(BGRA, 6).data
    for name, field, value, length, outcome in (
            ('depth', 28, 24, 2, LATER), ('rle', 30, 1, 4, LATER),
            ('planes', 26, 0, 2, BAD), ('width', 18, 0, 4, BAD),
            ('height', 22, 0x80000000, 4, BAD), ('clrused', 46, 1, 4, BAD),
            ('huge-table', 46, 0xffffffff, 4, BAD), ('rgb-missing', 10, 54, 4, BAD),
            ('mask-overlap', 10, 65, 4, BAD), ('offset', 10, 0xffffffff, 4, BAD),
            ('no-red', 54, 0, 4, BAD), ('no-green', 58, 0, 4, BAD), ('no-blue', 62, 0, 4, BAD),
            ('shared-bits', 58, 0x0fe0, 4, BAD), ('above-16', 54, 0x10000, 4, BAD),
            ('split-red', 54, 0xa800, 4, BAD), ('split-blue', 62, 0x1d, 4, BAD),
            ('short-size', 2, len(base.data) - 1, 4, LATER),
            ('long-size', 2, len(base.data) + 1, 4, LATER), ('image-size', 34, 1, 4, LATER)):
        result['direct-' + name] = Case(patch(base.data, field, value, length), outcome)
    for name, field, value in (('alpha-absent', 66, 0), ('alpha-overlap', 66, 0xff0000),
                               ('split-alpha', 66, 0x5a000000), ('short-alpha', 10, 69),
                               ('all-bits', 54, 0xffffffff), ('split-32', 54, 0xa50000)):
        result[name] = Case(patch(alpha, field, value), BAD)
    result['v2-no-alpha'] = Case(patch(result['rgb32-top-52'].data, 30, 6), BAD)
    result['embedded-alpha-overlap'] = Case(patch(result['rgb32-bottom-56'].data, 66, 0xff00), BAD)
    result['embedded-high-alpha'] = Case(patch(result['rgb565-top-108'].data, 66, 65536), BAD)
    result['row-cut'] = Case(base.data[:-1], BAD)
    result['short-masks'] = Case(base.data[:65], BAD)
    result['short-v5'] = Case(result['rgb32-bottom-124'].data[:137], BAD)
    # Exercise the production carver, native dispatch and fallback above 2048 bytes.
    for name, layout, comp, header in (('d555', RGB555, 0, 40), ('d565', RGB565, 3, 40),
                                       ('d32', BGRX, 3, 40), ('dalpha', BGRA, 3, 108)):
        for top in (True, False):
            result[name + ('up' if top else 'down')] = direct(layout, comp, top=top, header=header,
                                                               w=37, h=35, batch=True)
    for name, sample, offset, value in [('doverlap', 'd565up', 54, 0xffe0),
                                         ('dsplit', 'd32down', 58, 0x5500),
                                         ('dbadalpha', 'dalphaup', 66, 0xffff)]:
        result[name] = Case(patch(result[sample].data, offset, value), BAD, batch=True)
    return result


def indexed_baseline():
    result = baseline()
    for depth in (1, 4, 8):
        for top in (True, False):
            key = f'b{depth}{"up" if top else "down"}'
            for w in (1, 2, 3, 4, 5, 7, 8, 9, 15, 16, 17, 31, 32, 33):
                result[f'{key}-w{w}'] = indexed(depth, w, 4, top)
            sample = indexed(depth, 257, 67, top, batch=True)
            pillow(sample.data, sample.pixels)
            result[key] = sample
            result[key + '-short'] = indexed(depth, 13, 5, top, count={1: 1, 4: 5, 8: 19}[depth], gap=7)
            for header in (52, 56, 108, 124):
                result[f'{key}-dib{header}'] = indexed(depth, 19, 3, top, header=header)
        # Declare only the first color without moving the raster. The remaining
        # bytes in front of it are a gap, not usable entries.
        result[f'broken{depth}'] = Case(patch(sample.data, 46, 1), BAD, batch=True)
        result[f'core{depth}'] = indexed(depth, 19, 3, header=12)
        raw = indexed(depth, 7, 3, count=1).data
        offset = int.from_bytes(raw[10:14], 'little')
        result[f'bad-ref{depth}'] = Case(patch(raw, offset, 0xff, 1), BAD)
        result[f'bad-count{depth}'] = Case(patch(raw, 46, (1 << depth) + 1), BAD)
        result[f'bad-table{depth}'] = Case(patch(raw, 10, offset - 1), BAD)
        result[f'bad-implicit{depth}'] = Case(patch(raw, 46, 0), BAD)
        result[f'bad-row{depth}'] = Case(raw[:-1], BAD)
    raw = indexed(4, 9, 3, count=3).data
    for name, field, value, length in [
            ('zero-width', 18, 0, 4), ('negative-width', 18, 0xffffffff, 4),
            ('zero-height', 22, 0, 4), ('min-height', 22, 0x80000000, 4),
            ('planes', 26, 2, 2), ('overlap', 10, 52, 4), ('offset', 10, 0xffffffff, 4),
            ('huge-count', 46, 0xffffffff, 4), ('bad-low-nibble', 66, 3, 1),
            ('bad-last-nibble', len(raw) - 4, 0x30, 1)]:
        result[name] = Case(patch(raw, field, value, length), BAD)
    result['short-core'] = Case(result['core4'].data[:25], BAD)
    result['missing-table'] = Case(bmp(8, 4, 1, bytes(4)), LATER)
    result['unsupported-depth'] = Case(patch(raw, 28, 2, 2), LATER)
    result['unsupported-header'] = Case(indexed(8, 13, 2, header=64).data, LATER)
    result['oversize'] = Case(patch(raw, 18, 0x7fffffff), LIMIT)
    for value in (0, len(raw) - 1, len(raw) + 1):
        result[f'file-size-{value}'] = Case(patch(raw, 2, value), LATER)
    result['image-size'] = Case(patch(raw, 34, 1), LATER)
    result['v5-profile'] = Case(patch(result['b4up-dib124'].data, 126, 124), LATER)
    result['trailing'] = Case(patch(raw + b'junk', 2, len(raw) + 4), PARTIAL)
    base = result['b8down-w7']
    result['zero-size-image'] = Case(patch(base.data, 34, 0), FULL, 7, 4, base.pixels, True)
    return result


def rle_cases():
    import N11BmpRle as packets
    result = {}
    for depth, compression in ((4, 2), (8, 1)):
        tag = f'r{depth}-'
        # Index zero is neither black nor transparent. Detect a decoder that
        # accidentally leaves zeroed BGRA in a DELTA or short scanline.
        colors = [bytes(((i + 13) & 255, (3 * i + 47) & 255, (127 - i) & 255)) for i in range(1 << depth)]

        def encode(w, h, commands, used=3, header=40, gap=b''):
            table = b''.join(c + b'\0' for c in colors[:used or len(colors)])
            return bmp(depth, w, h, commands, table + gap, used, header, compression)

        for label, commands, rows, used, header in packets.valid(depth):
            w, h = len(rows[0]), len(rows)
            assert all(len(row) == w for row in rows)
            pixels = b''.join(colors[i] + b'\xff' for row in reversed(rows) for i in row)
            raw = encode(w, h, commands, used, header, b'gap' if label.startswith('delta') else b'')
            batch = label in ('mixed', 'allliterals')
            result[tag + label] = Case(raw, FULL, w, h, pixels, batch=batch, rle=True)
        for label, commands in packets.malformed(depth).items():
            result[tag + label] = Case(encode(7, 2, commands), BAD, stream_checked=True)
        for label, commands in [('empty', packets.EOB), ('blank', packets.EOL * 2 + packets.EOB),
                                ('early', packets.run(depth, 7, 1, 2) + packets.EOB),
                                ('no-last-row', packets.run(depth, 7, 1, 2) + packets.EOL + packets.EOB)]:
            result[tag + label] = Case(encode(7, 2, commands), LATER, stream_checked=True)
        sample = result[tag + 'mixed']
        raw = sample.data
        start = int.from_bytes(raw[10:14], 'little')
        length = len(raw) - start
        assert len(raw) >= 2048
        # An EOB physically present outside biSizeImage cannot complete the raster.
        result[tag + 'outside'] = Case(patch(raw, 34, length - 2), BAD, stream_checked=True)
        for label, field, value, size, verdict in [
                ('top-down', 22, 2**32 - sample.height, 4, LATER),
                ('depth', 28, 12 - depth, 2, LATER), ('planes', 26, 0, 2, BAD),
                ('zero-size', 34, 0, 4, LATER), ('zero-width', 18, 0, 4, BAD),
                ('huge', 18, 0x7fffffff, 4, LIMIT), ('huge-size', 34, 0xffffffff, 4, BAD),
                ('file-size', 2, len(raw) - 1, 4, LATER), ('table', 46, 5, 4, BAD),
                ('implicit', 46, 0, 4, BAD), ('count', 46, (1 << depth) + 1, 4, BAD),
                ('offset', 10, 53, 4, BAD)]:
            result[tag + label] = Case(patch(raw, field, value, size), verdict)
        result[tag + 'v5-profile'] = Case(patch(result[tag + 'delta124'].data, 126, 130), LATER)
        result[tag + 'brokenx'] = Case(patch(raw, start + 4, 255, 1), BAD, batch=True, stream_checked=True)
        result[tag + 'brokenend'] = Case(raw[:-2] + packets.EOL, BAD, batch=True, stream_checked=True)
        tail = patch(raw + b'\0\0\0\1', 2, len(raw) + 4)
        result[tag + 'tail'] = Case(tail, PARTIAL, sample.width, sample.height, sample.pixels)
        result[tag + 'tailinside'] = Case(patch(tail, 34, length + 4), PARTIAL, sample.width,
                                           sample.height, sample.pixels, batch=True)
    return result


def bitfields_baseline():
    old = indexed_baseline()
    # Retain the exact 175 source inputs of the previous N1.1 qualification.
    assert len(old) == 175 and sha(json.dumps({k: sha(v.data) for k, v in old.items()},
        sort_keys=True).encode()) == '8c6b6eb516479cb8ea45b77b49c9385e66822a22a0be98c8d04531048268f1ef'
    extra = bitfield_cases()
    assert len(extra) == 175 and old.keys().isdisjoint(extra)
    return {**old, **extra}


def cases():
    previous = bitfields_baseline()
    assert sha(json.dumps({k: sha(v.data) for k, v in previous.items()}, sort_keys=True).encode()) == (
        'e03261fb2d7692a41a859278117e47ef553da6dbfc3023bee683baa809fadb76')
    extra = rle_cases()
    assert len(extra) == 158 and previous.keys().isdisjoint(extra)
    return {**previous, **extra}


def verify(records, samples):
    assert len(records) == len(samples) and {r['name'] for r in records} == set(samples)
    assert sum(c.rle for c in samples.values()) == 78
    assert sum(c.direct for c in samples.values()) == 139
    assert sum(c.indexed for c in samples.values()) == 127
    for record in records:
        name = record['name']
        case, r = samples[name], record['result']
        assert r['format'] == 'BMP' and r['supplied_bytes'] == len(case.data), name
        assert (r['status'], r['reason']) == case.outcome, (name, r)
        assert record['fallback_calls'] == int(case.outcome != FULL), name
        n = len(case.data) if case.has_oracle and len(case.data) <= 2048 else 0
        assert record['prefixes'] == n, name
        if case.outcome == FULL:
            assert (r['width'], r['height']) == (case.width, case.height), name
            assert r['container_extent_known'] and r['container_bytes'] == len(case.data)
            assert r['frame_count_known'] and r['decode_attempted'] and not r['unexamined_trailing_bytes']
            assert r['expected_frames'] == r['composited_frames'] == r['decoded_frames'] == 1
            assert r['decoded_pixel_bytes'] == r['composited_pixel_bytes'] == len(case.pixels)
            assert r['rectangle_digest'] == r['canvas_digest'] == digest(case.width, case.height, case.pixels), name
        elif case.outcome == PARTIAL:
            assert r['unexamined_trailing_bytes'] and r['container_bytes'] == len(case.data) - 4
            if case.pixels:
                assert r['rectangle_digest'] == r['canvas_digest'] == digest(case.width, case.height, case.pixels)
                assert r['decoded_frames'] == r['composited_frames'] == 1
        else:
            assert r['decoded_frames'] == r['composited_frames'] == r['decoded_pixel_bytes'] == 0
            attempted = case.stream_checked or name.startswith(('bad-ref', 'bad-low', 'bad-last', 'broken'))
            assert r['decode_attempted'] == attempted, name
    # Every other result, including the original exact fallback and diagnostic,
    # must match the independently retained bf558f4 observations.
    newly_supported = {'rle4', 'rle8'}
    unchanged = indexed_baseline().keys() - {'rgb16-555', 'bitfields16-565', 'bitfields32'} - newly_supported
    prior = {r['name']: r for r in records if r['name'] in unchanged}
    assert len(prior) == 170 and sha(json.dumps(prior, sort_keys=True).encode()) == (
        'eeac8c622bdf56271f6d1f6af98024a79b6affe0493125d89213728d8e9b9787')
    retained = bitfields_baseline().keys() - newly_supported
    prior = {r['name']: r for r in records if r['name'] in retained}
    assert len(prior) == 348 and sha(json.dumps(prior, sort_keys=True).encode()) == (
        '1230a96bc4e3efd71f3b3f6436258e70ba71dad4deb6d575d4ff993f8ee40133')
    assert sum(r['prefixes'] for r in prior.values()) == 76712
    assert sum(r['prefixes'] for r in records) == 85876
    return {'cases': len(records), 'indexed': sum(c.indexed for c in samples.values()),
            'rle': sum(c.rle for c in samples.values()),
            'direct': sum(c.direct for c in samples.values()),
            'prefixes': sum(r['prefixes'] for r in records),
            'status_counts': dict(Counter(row['result']['status'] for row in records)),
            'inputs': {k: sha(c.data) for k, c in samples.items()}}


def exercise(probe, out, samples):
    root = out / 'fixtures'
    root.mkdir(parents=True)
    for name, case in samples.items():
        (root / (name + '.bmp')).write_bytes(case.data)
        if case.has_oracle:
            (root / (name + '.bgra')).write_bytes(case.pixels)
    subprocess.run([probe, root], check=True, timeout=90)
    assert all((root / (name + '.bmp')).read_bytes() == case.data for name, case in samples.items())
    return [json.loads(line) for line in (out / 'results.jsonl').read_text().splitlines()]


def verify_batch(observations, samples, results):
    import NativeApplicationValidation as validation
    valid = {k: v for k, v in samples.items() if v.batch}
    assert len(valid) == 30
    assert len([c for c in bitfields_baseline().values() if c.batch]) == 20
    assert sum(c.indexed for c in valid.values()) == 6 and sum(c.direct for c in valid.values()) == 8
    assert sum(c.rle for c in valid.values()) == 4
    assert sum(c.outcome == BAD for c in valid.values()) == 10
    assert sum(c.outcome == PARTIAL for c in valid.values()) == 2
    expected = Counter({(k + '.bin', (6, 9 + len(c.data)), 'BMP', len(c.data), sha(c.data)): 2
                        for k, c in valid.items()})
    for mode in ('repair', 'extract'):
        ref, actual = (observations[mode][r] for r in validation.ROLES)
        validation.equal_outputs(ref, actual)
        assert len(actual['logs']) == len(valid)
        assert Counter(map(validation.batch.manifest_key, actual['files'])) == expected
        files = {f['export_path'].replace('\\', '/'): f['source_id'][:-4] for f in actual['files']}
        assert len(files) == 60
        stats, events = actual['statistics'], actual['events']
        if mode == 'extract':
            assert not events and not any(stats.values())
            continue
        assert stats['requests'] == stats['admitted'] == len(events) == 60
        assert stats['complete'] == 36 and stats['failed'] == 20
        assert stats['partial'] == 4 and stats['fallbacks'] == 24
        assert stats['input_bytes'] == sum(len(c.data) * 2 for c in valid.values())
        assert stats['maximum_native'] == 1
        assert sorted(e['output'] for e in events) == sorted(files)
        for event in events:
            assert event['admitted'] and event['family'] == validation.FAMILIES['bmp']
            assert event['native'] == results[files[event['output']]], event


def windows(build, arch, out, samples):
    from NativeApplicationIntegration import native_binary
    import NativeApplicationValidation as validation
    from P34NativeForensic import build_legacy
    from P12HistoricalBaseline import input_manifest
    candidate = build / 'NativeApplicationBatchCli.exe'
    reference, provenance = build_legacy(build.parent / '_reference', arch)
    source = out / 'inputs'
    source.mkdir()
    for key, case in samples.items():
        if case.batch:
            (source / (key + '.bin')).write_bytes(b'PREFIX' + case.data + b'GAP' + case.data)
    before = input_manifest(source)
    destination = out / 'replay'
    observations = {'candidate_exe': native_binary(candidate, arch, out),
                    'gui': native_binary(build.parent / '_gui/product/JPEGsnoop.exe', arch, out),
                    'reference_pin': provenance['pin'], 'reference_exe': provenance['exe']}
    for mode in ('repair', 'extract'):
        observations[mode] = {}
        for role, exe in zip(validation.ROLES, (reference, candidate)):
            observations[mode][role] = validation.observe(exe, source, destination, out / mode / role,
                auto_repair=mode == 'repair', native=role == 'candidate')
            assert input_manifest(source) == before
            shutil.rmtree(destination)
    return observations


def context():
    rev = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    assert os.getenv('GITHUB_SHA', rev) == rev
    return {'commit': rev, 'run': os.getenv('GITHUB_RUN_ID'), 'attempt': os.getenv('GITHUB_RUN_ATTEMPT')}


def save(path, doc):
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def run(build, lane, out):
    assert (lane == 'portable') == (os.name != 'nt')
    samples = cases()
    probe = build / ('N11IndexedBmpTest.exe' if os.name == 'nt' else 'N11IndexedBmpTest')
    records = exercise(probe, out, samples)
    summary = verify(records, samples)
    result = {'context': context(), 'lane': lane, 'probe_sha256': sha(probe.read_bytes()), 'summary': summary}
    print(lane, {k: v for k, v in summary.items() if k != 'inputs'}, flush=True)
    if os.name == 'nt':
        observations = windows(build, lane, out, samples)
        save(out / 'batch.json', observations)
        verify_batch(observations, samples, {row['name']: row['result'] for row in records})
        print(lane, 'Batch verified', observations['repair']['candidate']['statistics'], flush=True)
    save(out / 'report.json', dict(result, status='PASS'))


def cross(root):
    import P51NativeCodecs
    import NativeApplicationValidation as validation
    from P12HistoricalBaseline import input_manifest
    samples = cases()
    canonical = None
    batch_files = {}
    identity = context()
    evidence = {'context': identity, 'lanes': {}}
    for lane in ('portable', 'x64', 'ARM64'):
        folder = root / ('n11-' + lane)
        report = json.loads((folder / 'report.json').read_text())
        assert report['status'] == 'PASS' and report['context'] == identity and report['lane'] == lane
        records = [json.loads(line) for line in (folder / 'results.jsonl').read_text().splitlines()]
        summary = verify(records, samples)
        assert report['summary'] == summary
        fixtures = folder / 'fixtures'
        for key, sample in samples.items():
            assert (fixtures / (key + '.bmp')).read_bytes() == sample.data
            if sample.has_oracle:
                assert (fixtures / (key + '.bgra')).read_bytes() == sample.pixels
        by_name = {r['name']: r['result'] for r in records}
        if canonical is None:
            canonical = by_name
        assert canonical == by_name
        p51 = json.loads((folder / 'p51.json').read_text())
        P51NativeCodecs.verify(p51, True)
        assert p51['architecture'] == ('x64' if lane == 'portable' else lane)
        assert p51['platform'] == ('Linux' if lane == 'portable' else 'Windows')
        guard = json.loads((folder / 'guards.json').read_text())
        assert guard['status'] == 'PASS_CURRENT_CODEC_ADMISSION_GUARDS'
        assert guard['current_codec_revision'] == p51['current_codec_revision']
        assert len(guard['negative_controls']) == 23 and all(
            c['result'] == 'REJECTED' for c in guard['negative_controls'])
        evidence['lanes'][lane] = {'probe_sha256': report['probe_sha256'], 'cases': len(records)}
        if lane == 'portable':
            continue
        observations = json.loads((folder / 'batch.json').read_text())
        verify_batch(observations, samples, by_name)
        assert observations['gui']['architecture'] == observations['candidate_exe']['architecture'] == lane
        evidence['lanes'][lane].update(gui=observations['gui'],
            batch=observations['repair']['candidate']['statistics'])
        for mode in ('repair', 'extract'):
            for role in validation.ROLES:
                observed = observations[mode][role]
                assert input_manifest(folder / mode / role / 'logs') == observed['logs']
            outputs = sorted(observations[mode]['candidate']['files'], key=lambda f: f['export_path'])
            assert batch_files.setdefault(mode, outputs) == outputs
    evidence.update(status='PASS', summary=summary, exports_per_mode=len(batch_files['repair']))
    save(root / 'cross.json', evidence)
    print('N1.1 cross-platform replay PASS', evidence['exports_per_mode'], 'exports per mode')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    execute = sub.add_parser('run')
    execute.add_argument('--build', type=Path, required=True)
    execute.add_argument('--lane', choices=['portable', 'x64', 'ARM64'], required=True)
    execute.add_argument('--out', type=Path, required=True)
    replay = sub.add_parser('cross')
    replay.add_argument('folder', type=Path)
    args = parser.parse_args()
    if args.action == 'run':
        run(args.build.resolve(), args.lane, args.out.resolve())
    else:
        cross(args.folder.resolve())
