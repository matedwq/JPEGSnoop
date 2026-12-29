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
import tempfile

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
    bgr: bool = False
    huffman: bool = False

    @property
    def has_oracle(self):
        return self.direct or self.indexed or self.rle or self.bgr or self.huffman


def bmp(depth, w, h, data, palette=b'', count=0, header=40, compression=0):
    if header == 12:
        dib = struct.pack('<IHHHH', 12, w, h, 1, depth)
    elif header == 16:
        assert compression == count == 0
        dib = struct.pack('<IIIHH', 16, w, h, 1, depth)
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
    result['core12-bgr24'] = Case(bmp(24, 4, 2, rgb, header=12), FULL, 4, 2, pixels, bgr=True)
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
    # Keep the original name and bytes. This is OS/2 2.x with a full palette.
    result['unsupported-header'] = indexed(8, 13, 2, header=64)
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


def rle_baseline():
    previous = bitfields_baseline()
    assert sha(json.dumps({k: sha(v.data) for k, v in previous.items()}, sort_keys=True).encode()) == (
        'e03261fb2d7692a41a859278117e47ef553da6dbfc3023bee683baa809fadb76')
    extra = rle_cases()
    assert len(extra) == 158 and previous.keys().isdisjoint(extra)
    return {**previous, **extra}


def true_color(header, depth, w, h, *, top=False, gap=b'', colors=0, batch=False):
    assert depth in (24, 32) and (header != 12 or depth == 24)
    assert not top or header in (40, 52, 56, 108, 124)
    rows, pixels = [], bytearray()
    for y in range(h):
        row = bytearray()
        for x in range(w):
            bgr = bytes(((11 * x + y) % 256, (251 - x + 3 * y) % 256, (149 * y + 37) % 256))
            pixels += bgr + b'\xff'
            row += bgr
            if depth == 32:
                row.append((x + 19 * y) % 256)
        rows.append(row + b'\xdc' * (-len(row) % 4))
    packed = b''.join(rows if top else reversed(rows))
    raw = bmp(depth, w, -h if top else h, packed, b'\x01\x31\x48\0' * colors + gap, colors, header)
    if header == 12:
        pillow(raw, pixels)
    return Case(raw, FULL, w, h, bytes(pixels), bgr=True, batch=batch)


def dib_cases(previous_packets):
    import N11BmpDib as packets
    result = {}
    for w in (1, 2, 3, 4, 5, 7, 8, 9, 15, 16, 17, 31, 32, 33):
        result[f'core-w{w}'] = true_color(12, 24, w, 5)
    result['core-min'] = true_color(12, 24, 1, 1)
    result['core-gap'] = true_color(12, 24, 3, 7, gap=b'not a palette')
    result['core-max-w'] = true_color(12, 24, 65535, 1)
    result['core-max-h'] = true_color(12, 24, 1, 65535)
    for header in (16, 64):
        result[f'os{header}-555'] = direct(RGB555, 0, header=header)
        for depth in (1, 4, 8):
            for w in (1, 13, 33):
                result[f'os{header}-pal{depth}-w{w}'] = indexed(depth, w, 3, header=header, gap=3)
            if header == 64:
                result[f'os64-pal{depth}-short'] = indexed(depth, 5, 3, header=64, count=2)
        for depth in (24, 32):
            for w in (1, 2, 3, 4, 7):
                result[f'os{header}-bgr{depth}-w{w}'] = true_color(header, depth, w, 3, gap=b'\x71')
    for header in (12, 16, 64):
        sample = true_color(header, 24, 5, 2)
        # An OS/2 cbSize of exactly BITMAPFILEHEADER + DIB is a distinct
        # length convention. Require the independent payload extent as well.
        raw = patch(sample.data, 2, 14 + header)
        result[f'cbsize-{header}'] = replace(sample, data=raw)
        result[f'cbsize-{header}-off'] = Case(patch(raw, 2, 13 + header), LATER)
        result[f'cbsize-{header}-tail'] = Case(raw + b'junk', LATER)
        result[f'cbsize-{header}-cut'] = Case(raw[:-1], BAD)

    for header in (40, 52, 56, 108, 124):
        for depth in (24, 32):
            for top in (False, True):
                label = f'rgb{depth}-h{header}-{int(top)}'
                for w in (1, 2, 3, 4, 7):
                    result[f'{label}-w{w}'] = true_color(header, depth, w, 3, top=top, gap=b'\x71')
                sample = true_color(header, depth, 5, 3, top=top, colors=2)
                result[label + '-palette'] = sample
                raw = sample.data
                result[label + '-bad-palette'] = Case(patch(raw, 46, 3), BAD)
                result[label + '-bad-image'] = Case(patch(raw, 34, len(raw)), LATER)
                result[label + '-auto'] = replace(sample, data=patch(raw, 34, 0))
                result[label + '-declared-tail'] = Case(patch(raw + b'junk', 2, len(raw) + 4), PARTIAL,
                                                         5, 3, sample.pixels)
    for header in (12, 16, 40, 52, 56, 64, 108, 124):
        raw = true_color(header, 24, 3, 2).data
        core = header == 12
        for name, field, value, size, verdict in (
                ('width', 18, 0, 2 if core else 4, BAD), ('height', 20 if core else 22, 0, 2 if core else 4, BAD),
                ('planes', 22 if core else 26, 0, 2, BAD), ('overlap', 10, 13 + header, 4, BAD),
                ('offset', 10, 0xffffffff, 4, BAD), ('small', 2, len(raw) - 1, 4, LATER),
                ('zero-size', 2, 0, 4, LATER), ('large', 2, len(raw) + 1, 4, LATER)):
            result[f'dib{header}-{name}'] = Case(patch(raw, field, value, size), verdict)
        result[f'dib{header}-pad-cut'] = Case(raw[:-1], BAD)
        result[f'dib{header}-header-cut'] = Case(raw[:13 + header], BAD)
        if header in (16, 64):
            result[f'os{header}-negative'] = Case(patch(raw, 22, 2**32 - 2), LATER)
        if header == 64:
            for offset in (54, 56, 58, 60, 70):
                result[f'os64-layout-{offset}'] = Case(patch(raw, offset, 4, 2), LATER)
        if header == 124:
            for name, field, value in [('position', 126, 124), ('length', 130, 32),
                                       ('linked', 70, 0x4c494e4b), ('embedded', 70, 0x4d424544)]:
                result['rgb-v5-' + name] = Case(patch(raw, field, value), LATER)
    for depth in (2, 16, 32):
        result[f'core-depth-{depth}'] = Case(patch(result['core-w4'].data, 24, depth, 2), LATER)
    result['core-limit'] = Case(patch(result['core-min'].data, 18, 0xffffffff), LIMIT)
    for header in (13, 15, 17, 39, 41, 48, 60, 63, 65, 107, 123, 125, 0xffffffff):
        for depth in (8, 24, 32):
            raw = bmp(depth, 2, 1, bytes(8), header=128)
            result[f'unrecognized-{depth}-{header}'] = Case(patch(raw, 14, header), LATER)
    for depth, sample in ((4, 'r4-'), (8, 'r8-')):
        # OS/2 RLE4/8 share the Windows packet syntax but have a larger header.
        for label in ('delta40', 'mixed'):
            base = previous_packets[sample + label]
            raw = base.data
            offset = int.from_bytes(raw[10:14], 'little')
            changed = bmp(depth, base.width, base.height, raw[offset:], raw[54:offset], 4, 64,
                          2 if depth == 4 else 1)
            result[f'os64-{sample}{label}'] = replace(base, data=changed)

    for label, stream, rows in packets.rle24():
        w, h = len(rows[0]), len(rows)
        assert all(len(row) == w for row in rows)
        pixels = b''.join(c + b'\xff' for row in reversed(rows) for c in row)
        raw = bmp(24, w, h, stream, header=64, compression=4)
        result['r24-' + label] = Case(raw, FULL, w, h, pixels, rle=True, batch=label == 'literals')
    for label, stream in packets.bad_rle24().items():
        raw = bmp(24, 5, 2, stream, header=64, compression=4)
        result['r24-' + label] = Case(raw, BAD, stream_checked=True)
    for label, stream in (('empty', packets.EOB), ('early', packets.run(5, packets.B) + packets.EOB)):
        result['r24-' + label] = Case(bmp(24, 5, 2, stream, header=64, compression=4), LATER,
                                     stream_checked=True)

    colors = [packets.A, packets.C]
    table = b''.join(c + b'\x81' for c in colors)
    for label, stream, rows in packets.huffman():
        w, h = len(rows[0]), len(rows)
        pixels = b''.join(colors[int(i)] + b'\xff' for row in reversed(rows) for i in row)
        raw = bmp(1, w, h, stream, table, 2, 64, 3)
        result['huff-' + label] = Case(raw, FULL, w, h, pixels, huffman=True, batch=label == 'many')
    for label, stream in packets.bad_huffman().items():
        result['huff-' + label] = Case(bmp(1, 8, 1, stream, table, 2, 64, 3), BAD, stream_checked=True)
    raw = result['huff-nine'].data
    result['huff-width-limit'] = Case(patch(raw, 18, 262145), LIMIT)
    result['huff-table'] = Case(patch(raw, 46, 1), BAD)
    for label in ('r24-literals', 'huff-many'):
        sample = result[label]
        raw = sample.data
        length = int.from_bytes(raw[34:38], 'little')
        result[label + '-bound'] = Case(patch(raw, 34, length - 1), BAD, stream_checked=True)
        result[label + '-wrong-dib'] = Case(patch(raw, 14, 40), LATER)
        result[label + '-zero'] = Case(patch(raw, 34, 0), LATER)
        result[label + '-top'] = Case(patch(raw, 22, 2**32 - sample.height), LATER)
        result[label + '-cbsize'] = replace(sample, data=patch(raw, 2, 78), batch=False)
        result[label + '-tail'] = Case(patch(raw + b'junk', 2, len(raw) + 4), PARTIAL,
                                        sample.width, sample.height, sample.pixels)
        result[label + '-broken'] = Case(patch(raw, len(raw) - 1, 0, 1), BAD, stream_checked=True, batch=True)

    # Exercise the real carver only on its existing input domain (12 and 40..124).
    for header in (12, 40, 52, 56, 64, 108, 124):
        result[f'bgr{header}'] = true_color(header, 24, 37, 25, top=header == 108, batch=True)
    result['os64palette'] = indexed(8, 65, 37, header=64, batch=True)
    result['rgb32v5'] = true_color(124, 32, 37, 25, batch=True)
    for key in ('bgr12', 'rgb32v5'):
        base = result[key]
        tail = patch(base.data + b'junk', 2, len(base.data) + 4)
        result[key + 'tail'] = Case(tail, PARTIAL, base.width, base.height, base.pixels, batch=True)
    result['bgr40overlap'] = Case(patch(result['bgr40'].data, 46, 1), BAD, batch=True)
    result['os64layout'] = Case(patch(result['bgr64'].data, 58, 1, 2), LATER, batch=True)
    return result


def cases():
    previous = rle_baseline()
    assert len(previous) == 508 and sha(json.dumps({k: sha(v.data) for k, v in previous.items()},
        sort_keys=True).encode()) == 'a4590a6c0b20591ad4ff0c4b5fd8a8ab2842d878e46052bc00bcf5cb3b8eff34'
    extra = dib_cases(previous)
    assert len(extra) == 481 and previous.keys().isdisjoint(extra)
    return {**previous, **extra}



def verify(records, samples):
    assert len(records) == len(samples) and {r['name'] for r in records} == set(samples)
    assert sum(c.rle for c in samples.values()) == 94
    assert sum(c.direct for c in samples.values()) == 141
    assert sum(c.indexed for c in samples.values()) == 150
    assert sum(c.bgr for c in samples.values()) == 190
    assert sum(c.huffman for c in samples.values()) == 5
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
    promoted = {'core12-bgr24', 'unsupported-header'}
    assert all(samples[k].outcome == FULL and samples[k].has_oracle for k in promoted)
    newly_supported = {'rle4', 'rle8'} | promoted
    unchanged = indexed_baseline().keys() - {'rgb16-555', 'bitfields16-565', 'bitfields32'} - newly_supported
    prior = {r['name']: r for r in records if r['name'] in unchanged}
    assert len(prior) == 168 and sha(json.dumps(prior, sort_keys=True).encode()) == (
        'cec7348af576740aec04d0802f2a0c50552e7ad96de4c88bd3eb47f0eff127cf')
    assert sum(r['prefixes'] for r in prior.values()) == 53446
    retained = bitfields_baseline().keys() - newly_supported
    prior = {r['name']: r for r in records if r['name'] in retained}
    assert len(prior) == 346 and sha(json.dumps(prior, sort_keys=True).encode()) == (
        '87d0de4c6d36f3beeb611db56a787c6e8eca9dbf2b293bd3e2d1876e0e622fc0')
    assert sum(r['prefixes'] for r in prior.values()) == 76712
    retained = rle_baseline().keys() - promoted
    prior = {r['name']: r for r in records if r['name'] in retained}
    assert len(prior) == 506 and sha(json.dumps(prior, sort_keys=True).encode()) == (
        '4bf9728dc5d9912e4cdec42441b565f834bd156e448f51282ea0e7837c4a5c4c')
    assert sum(r['prefixes'] for r in prior.values()) == 85876
    assert sum(r['prefixes'] for r in records) == 124850
    return {'cases': len(records), 'indexed': sum(c.indexed for c in samples.values()),
            'bgr': sum(c.bgr for c in samples.values()), 'huffman': sum(c.huffman for c in samples.values()),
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


def check_batch_names(samples):
    import WindowsNativeBatchRegression as batch
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        folder = root / 'out' / 'BMP'
        folder.mkdir(parents=True)
        for depth in (4, 8):
            short = f'r{depth}-mixed'
            long = 'os64-' + short
            sources = [root / (key + '.bin') for key in (short, long)]
            # Identical bytes force attribution by the complete name alone.
            raw = samples[long].data
            for source in sources:
                source.write_bytes(b'PREFIX' + raw)
            output = folder / f'00000031_{long}.bin.export.000001.bmp'
            output.write_bytes(raw)
            records = batch.native_manifest(folder.parent, sources)
            assert len(records) == 1 and records[0]['source_id'] == sources[1].name
            assert records[0]['source_offset_candidates'] == [6]
            for invalid in (sources[:1], sources + [sources[1]]):
                try:
                    batch.native_manifest(folder.parent, invalid)
                except AssertionError as error:
                    assert error.args[0][0] == output
                else:
                    raise AssertionError('missing or ambiguous BMP source accepted')
            output.unlink()


def verify_batch(observations, samples, results):
    import NativeApplicationValidation as validation
    valid = {k: v for k, v in samples.items() if v.batch}
    assert len(valid) == 49 and all(len(v.data) >= 2048 for v in valid.values())
    assert len([c for c in bitfields_baseline().values() if c.batch]) == 20
    assert len([c for c in rle_baseline().values() if c.batch]) == 30
    assert sum(c.indexed for c in valid.values()) == 7 and sum(c.direct for c in valid.values()) == 8
    assert sum(c.rle for c in valid.values()) == 7 and sum(c.bgr for c in valid.values()) == 8
    assert sum(c.huffman for c in valid.values()) == 1
    assert Counter(c.outcome for c in valid.values()) == {FULL: 31, BAD: 13, PARTIAL: 4, LATER: 1}
    expected = Counter({(k + '.bin', (6, 9 + len(c.data)), 'BMP', len(c.data), sha(c.data)): 2
                        for k, c in valid.items()})
    for mode in ('repair', 'extract'):
        ref, actual = (observations[mode][r] for r in validation.ROLES)
        validation.equal_outputs(ref, actual)
        assert len(actual['logs']) == len(valid)
        assert Counter(map(validation.batch.manifest_key, actual['files'])) == expected
        files = {f['export_path'].replace('\\', '/'): f['source_id'][:-4] for f in actual['files']}
        assert len(files) == 98
        for path, key in files.items():
            assert validation.batch.bmp_source_name(Path(path).name) == key + '.bin'
        stats, events = actual['statistics'], actual['events']
        if mode == 'extract':
            assert not events and not any(stats.values())
            continue
        assert stats['requests'] == stats['admitted'] == len(events) == 98
        assert stats['complete'] == 62 and stats['failed'] == 26
        assert stats['partial'] == 8 and stats['unavailable'] == 2 and stats['fallbacks'] == 36
        assert stats['input_bytes'] == sum(len(c.data) * 2 for c in valid.values())
        assert stats['maximum_native'] == 1
        assert sorted(e['output'] for e in events) == sorted(files)
        for event in events:
            assert event['admitted'] and event['family'] == validation.FAMILIES['bmp']
            assert event['native'] == results[files[event['output']]], event


def windows(build, arch, out, samples, *, baseline=None):
    from NativeApplicationIntegration import native_binary
    import NativeApplicationValidation as validation
    from P34NativeForensic import build_legacy
    from P12HistoricalBaseline import input_manifest
    candidate = build / 'NativeApplicationBatchCli.exe'
    reference, provenance = baseline if baseline is not None else build_legacy(build.parent / '_reference', arch)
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
    check_batch_names(samples)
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
    check_batch_names(samples)
    canonical = None
    batch_files = {}
    identity = context()
    evidence = {'context': identity, 'lanes': {}}
    for lane in ('portable', 'x64', 'ARM64'):
        folder = root / ('n11-' + lane)
        report = json.loads((folder / 'report.json').read_text())
        assert report['status'] == 'PASS' and report['context'] == identity and report['lane'] == lane
        # All 989 observations from the completed DIB step, run 52311937696.
        assert sha((folder / 'results.jsonl').read_bytes()) == (
            'acc24d3b37acd52088b97aad7e765deb2094cbb2e469ea224d571a3d968f46c7')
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
        assert len(guard['negative_controls']) == 33 and all(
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
