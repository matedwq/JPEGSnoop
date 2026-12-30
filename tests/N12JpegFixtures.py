"""Encode known frequency planes, and separately exercise Pillow/libjpeg streams."""
from dataclasses import dataclass, replace
from io import BytesIO
from itertools import product
from PIL import Image

from N11IndexedBmp import BAD, FULL, LATER, LIMIT, PARTIAL
from N12JpegOracle import render


@dataclass(frozen=True)
class Case:
    data: bytes
    outcome: tuple = FULL
    size: tuple = ()
    pixels: bytes = b''
    attempted: bool = True
    batch: bool = False
    diagnostic: str = ''
    suffix: int = 0
    mpf: bool = False


def word(n):
    return n.to_bytes(2, 'big')


def segment(code, payload):
    return bytes([255, code]) + word(2 + len(payload)) + payload


SOI, EOI = b'\xff\xd8', b'\xff\xd9'
JFIF = segment(224, b'JFIF\0\1\2\0\0\1\0\1\0\0')
ADOBE = b'Adobe\0d\0\0\0\0'
UNIT = (1,)*64
GRAY = ((1, 1),)
Y444 = GRAY*3
# Traverse diagonals in alternating directions.
ZIG = sorted(range(64), key=lambda n: (n//8 + n%8, (-1)**(n//8 + n%8)*(n % 8)))
assert ZIG[:6] == [0, 1, 8, 16, 9, 2]
SYMBOLS = [0, 240] + [16*run + size for run in range(16) for size in range(1, 11)]


def huffman(index, symbols, bits):
    return bytes([index]) + bytes(bits-1) + bytes([len(symbols)]) + bytes(16-bits) + bytes(symbols)


def amplitude(n):
    size = abs(n).bit_length()
    return '' if not size else format(n if n > 0 else n + 2**size - 1, f'0{size}b')


def pack(bits):
    padded = bits + '1'*(-len(bits) % 8)
    return int(padded, 2).to_bytes(len(padded)//8, 'big').replace(b'\xff', b'\xff\0')


def encode_block(values, previous, table, length):
    # Each table uses a different canonical order. Encode DC differentials
    # and AC runs directly from natural-order source coefficients.
    diff = amplitude(values[0] - previous)
    bits = format(11 - len(diff) if table else len(diff), '04b') + diff

    def code(symbol):
        index = SYMBOLS.index(symbol)
        return format(len(SYMBOLS)-1-index if table else index, f'0{length}b')

    run = 0
    for i in ZIG[1:]:
        if not values[i]:
            run += 1
            continue
        while run >= 16:
            bits += code(240)
            run -= 16
        value = amplitude(values[i])
        bits += code(run*16 + len(value)) + value
        run = 0
    if run:
        bits += code(0)
    return bits


def block(dc, ac=None):
    return [dc] + [(ac or {}).get(i, 0) for i in range(1, 64)]


def pattern(i, x, y):
    k = 59*x + 23*y + 97*i
    return block(k % 241 - 120, {1: 13 - k % 26, 8: k % 51 - 25, 10: -7, 23: 5, 63: k % 13 - 6})


def encode(size=(8, 8), sampling=GRAY, source=pattern, *, scans=None, restart=0,
           ids=None, metadata=JFIF, rgb=False, length=8, varied=False, render_pixels=render):
    w, h = size
    count = len(sampling)
    mh, mv = map(max, zip(*sampling))
    ids = ids or list(range(1, count+1))
    tables = [tuple(1 + (3*n + 5*i) % 13 for n in range(64)) if varied else UNIT
              for i in range(count)]
    qids = [0, 3, 2, 1][:count]
    dqt = b''.join(bytes([q] + [t[k] for k in ZIG]) for q, t in zip(qids, tables))
    sof = b'\x08' + word(h) + word(w) + bytes([count])
    for c, (a, b) in enumerate(sampling):
        sof += bytes([ids[c], 16*a + b, qids[c]])
    dht = huffman(0, list(range(12)), 4) + huffman(16, SYMBOLS, length)
    if count > 1:
        dht += huffman(1, list(reversed(range(12))), 4) + huffman(17, SYMBOLS[::-1], length)
    stream = SOI + metadata + segment(219, dqt) + segment(192, sof) + segment(196, dht)
    if restart:
        stream += segment(221, word(restart))
    coefficients = [{} for _ in sampling]
    for group in scans or (tuple(range(count)),):
        scan = bytes([len(group)]) + b''.join(bytes([ids[c], 17 if c else 0]) for c in group)
        stream += segment(218, scan + b'\0?\0')
        single = len(group) == 1
        a, b = sampling[group[0]] if single else (1, 1)
        cols, rows = 1 + (w*a-1)//(8*mh), 1 + (h*b-1)//(8*mv)
        previous, bits = [0]*count, ''
        for mcu, (my, mx) in enumerate(product(range(rows), range(cols))):
            if restart and mcu and mcu % restart == 0:
                stream += pack(bits) + bytes([255, 208 + (mcu//restart - 1) % 8])
                previous, bits = [0]*count, ''
            for c in group:
                nx, ny = (1, 1) if single else sampling[c]
                for dy, dx in product(range(ny), range(nx)):
                    x, y = mx*nx + dx, my*ny + dy
                    values = source(c, x, y)
                    coefficients[c][x, y] = values
                    bits += encode_block(values, previous[c], bool(c), length)
                    previous[c] = values[0]
        stream += pack(bits)
    return Case(stream + EOI, size=size, pixels=render_pixels(size, sampling, tables, coefficients, rgb))


def libjpeg(mode, subsampling, optimized):
    # Aligned constant chroma and a nontrivial AC4 luma pattern give an
    # exactly defined image even for integer libjpeg IDCT implementations.
    w, h = (136, 104)
    raw = bytearray()
    for y, x in product(range(h), range(w)):
        value = 24 + (29*(x//8) + 73*(y//8)) % 208 + (11 if x % 4 in (0, 3) else -11)
        raw.append(value)
        if mode == 'YCbCr':
            raw.extend((103, 159))
    compressed = BytesIO()
    Image.frombytes(mode, (w, h), bytes(raw)).save(compressed, 'JPEG', quality=100, optimize=optimized,
                                                   subsampling=subsampling)
    data = compressed.getvalue()
    assert data[2:4] == b'\xff\xe0' and b'\xff\xc0' in data
    # The Batch minimum is 2048 bytes. Keep JFIF first and leave the
    # actual scan and entropy bytes from libjpeg intact.
    end = 4 + int.from_bytes(data[4:6], 'big')
    data = data[:end] + segment(254, b'N12 '*512) + data[end:]
    with Image.open(BytesIO(data)) as im:
        assert im.size == (w, h) and im.format == 'JPEG' and 'progression' not in im.info
        pixels = im.convert('RGBA').tobytes('raw', 'BGRA')
    return Case(data, size=(w, h), pixels=pixels, batch=True)


def positives():
    inputs = {}
    for mode, sub in [('L', 0), ('YCbCr', 0), ('YCbCr', 1), ('YCbCr', 2)]:
        for optimized in (False, True):
            inputs[f'libjpeg-{mode}-{sub}-{int(optimized)}'] = libjpeg(mode, sub, optimized)
    for index in range(1, 64):
        for amplitude in (-257, 259):
            inputs[f'ac-{index:02}-{amplitude}'] = encode(
                source=lambda *_: block(0, {index: amplitude}))
    for index in (4, 32, 36):
        inputs[f'half-{index}'] = encode((2048, 8), source=lambda c, x, y: block(0, {index: 8*x-1020}))
    inputs['half-mixed'] = encode((64, 32), source=lambda c, x, y: block(4, {4: x*64, 32: -y*32, 36: -88}))
    inputs['all-dc'] = encode((512, 256), source=lambda c, x, y: block(64*y+x-1024))
    inputs['extremes'] = encode((32, 8), source=lambda c, x, y: block((-1024, 1023, -1024, 1023)[x]))
    inputs['clipped'] = encode((23, 17), Y444, source=lambda c, x, y: block((0, 1000, -1024)[c]))
    inputs['four-by-four-gray'] = encode((13, 17), ((4, 4),))
    inputs['noninterleaved-large-factors'] = encode((29, 19), ((4, 4), (2, 2), (2, 2)),
                                                    scans=((1,), (2,), (0,)))
    inputs['sixteen-bit-codes'] = encode((37, 23), Y444, length=16)
    inputs['rgb-names'] = encode((29, 17), Y444, ids=b'RGB', metadata=b'', rgb=True)
    inputs['adobe-rgb'] = encode((31, 15), Y444, metadata=segment(238, ADOBE + b'\0'), rgb=True)
    inputs['adobe-ycc'] = encode((27, 31), Y444, ids=(8, 2, 5), metadata=segment(238, ADOBE + b'\1'))
    inputs['jfif-unordered-ids'] = encode((9, 13), Y444, ids=(250, 1, 0))
    for label, factors in [('444', (1, 1)), ('422', (2, 1)), ('420', (2, 2)),
                           ('440', (1, 2)), ('411', (4, 1)), ('410', (4, 2))]:
        sampling = (factors, (1, 1), (1, 1))
        for width in (1, 3, 7, 8, 9, 15, 16, 17, 33, 255, 256, 257):
            inputs[f'ycc-{label}-{width:03}'] = encode((width, 17), sampling, varied=True)
        for scan_type, groups in [('one', None), ('pair', ((0, 2), (1,))), ('three', ((2,), (1,), (0,)))]:
            for restart in (0, 1, 3):
                inputs[f'scans-{label}-{scan_type}-{restart}'] = encode(
                    (79, 35), sampling, scans=groups, restart=restart, varied=True)
    return inputs


def compact(*, dc=0, ac=0, table=0, atable=0, hv=17, bits='00', size=(8, 8)):
    sof = b'\x08' + word(size[1]) + word(size[0]) + bytes([1, 1, hv, 0])
    dht = huffman(table, [dc], 1) + huffman(16 + atable, [ac], 1)
    return (SOI + segment(219, b'\0' + bytes(UNIT)) + segment(192, sof) + segment(196, dht)
            + segment(218, bytes([1, 1, 16*table + atable, 0, 63, 0])) + pack(bits) + EOI)


def changed(data, pos, value):
    return data[:pos] + bytes([value]) + data[pos+1:]


def cases():
    inputs = positives()
    base = compact()
    neutral = Case(base, size=(8, 8), pixels=bytes((128, 128, 128, 255))*64)
    inputs['minimal'] = neutral
    inputs['fill-bytes'] = replace(neutral, data=base[:-2] + b'\xff\xff' + EOI)
    inputs['table-one'] = replace(neutral, data=compact(table=1, atable=1))
    sof, dht, sos = (base.index(bytes([255, m])) for m in (192, 196, 218))
    inputs['redefined'] = replace(neutral, data=base[:sos] + base[dht:])
    inputs['trailing'] = replace(neutral, data=base + b'next', outcome=PARTIAL, suffix=4)
    inputs['concatenated'] = replace(neutral, data=base*2, outcome=PARTIAL, suffix=len(base))
    inputs['mpf'] = replace(neutral, data=SOI + segment(226, b'MPF\0') + base[2:], outcome=PARTIAL, mpf=True)

    def reject(name, data, why, outcome=BAD, attempted=True):
        assert name not in inputs
        inputs[name] = Case(data, outcome, attempted=attempted, diagnostic=why)

    for t in (2, 3):
        reject(f'dc-{t}', compact(table=t), 'JPEG non-baseline table definition')
        reject(f'ac-{t}', compact(atable=t), 'JPEG non-baseline table definition')
        reject(f'dc-use-{t}', changed(base, sos+6, t*16), 'JPEG baseline Huffman selector')
        reject(f'ac-use-{t}', changed(base, sos+6, t), 'JPEG baseline Huffman selector')
    reject('before-sof-dht', base[:sof]+compact(table=2)[dht:sos]+base[sof:],
           'JPEG non-baseline table definition')
    reject('wide-dqt', SOI+segment(219, b'\x10'+word(1)*64)+base[sof:], 'JPEG non-baseline table definition')
    reject('zero-quantizer', changed(base, 7, 0), 'JPEG zero quantizer')
    reject('out-of-range-quantizer', changed(base, 6, 4), 'JPEG unsupported quantization table')
    reject('bad-quant-selector', changed(base, sof+12, 4), 'JPEG sampling or quant selector')
    reject('zero-sampling', compact(hv=1), 'JPEG sampling or quant selector')
    reject('excess-sampling', compact(hv=81), 'JPEG sampling or quant selector')
    reject('dc-category', compact(dc=12), 'JPEG DC category')
    reject('ac-category', compact(ac=11), 'JPEG invalid AC run')
    reject('ac-run', compact(ac=241, bits='0'+'01'*4), 'JPEG invalid AC run')
    reject('bad-zrl', compact(ac=240, bits='00000'), 'JPEG invalid zero run')
    reject('ac-reserved', compact(ac=32), 'JPEG invalid zero run')
    reject('dc-too-high', compact(dc=11, bits='0'+'1'*11+'0'), 'JPEG DC predictor range')
    reject('dc-too-low', compact(dc=11, bits='0'+'0'*11+'0'), 'JPEG DC predictor range')
    reject('predictor-overflow', compact(dc=10, size=(16, 8), bits=('0'+'1'*10+'0')*2),
           'JPEG DC predictor range')
    reject('huffman-all-ones', changed(base, dht+5, 2), 'JPEG invalid Huffman tree')
    reject('huffman-size', changed(base, dht+5, 0), 'JPEG Huffman size')
    reject('huffman-no-code', compact(bits='1'*16), 'JPEG invalid Huffman code')
    reject('bad-pad', base[:-3]+b'\x00'+EOI, 'JPEG entropy padding')
    reject('empty-scan', base[:-3]+EOI, 'JPEG unexpected entropy marker')
    reject('entropy-tail', base[:-2]+b'\0'+EOI, 'JPEG expected marker')
    reject('entropy-stuffed-tail', base[:-2]+b'\xff\0'+EOI, 'JPEG invalid marker')
    reject('unexpected-restart', base[:-2]+b'\xff\xd0'+EOI, 'JPEG unexpected marker')
    reject('truncated-dri', base[:sos]+segment(221, b'\0')+base[sos:], 'JPEG truncated')
    reject('restart-long', base[:sos]+segment(221, b'\0\0\0')+base[sos:], 'JPEG DRI length')
    restarted = inputs['scans-420-one-1'].data
    rst = restarted.index(b'\xff\xd0')
    reject('restart-wrong', changed(restarted, rst+1, 209), 'JPEG restart sequence')
    reject('restart-missing', restarted[:rst]+restarted[rst+2:], 'JPEG expected marker')
    for field, value in [(7, 1), (8, 62), (9, 1)]:
        reject(f'nonsequential-{field}', changed(base, sos+field, value), 'JPEG non-sequential scan parameters')
    color = inputs['scans-420-one-0'].data
    frame, scan = color.index(b'\xff\xc0'), color.index(b'\xff\xda')
    reject('duplicate-component', changed(color, frame+13, 1), 'JPEG duplicate component')
    reject('unknown-component', changed(color, scan+5, 4), 'JPEG scan selector')
    reject('duplicate-in-scan', changed(color, scan+7, 1), 'JPEG scan selector')
    reject('reversed-scan', changed(changed(color, scan+5, 2), scan+7, 1), 'JPEG scan component order')
    reject('eleven-blocks', changed(color, frame+11, 51), 'JPEG interleaved MCU exceeds ten blocks')
    multi = inputs['scans-420-three-0'].data
    first = multi.index(b'\xff\xda')
    second = multi.index(b'\xff\xda', first+2)
    reject('component-missing', multi[:second]+EOI, 'JPEG missing sequential component')
    reject('component-repeated', changed(multi, second+5, multi[first+5]), 'JPEG duplicate sequential component')

    # The caller must distinguish abbreviated streams, unknown color and
    # admission limits from demonstrated data errors.
    reject('abbreviated-dht', base[:dht]+base[sos:], 'JPEG missing table', LATER)
    reject('abbreviated-dqt', SOI+base[sof:], 'JPEG missing table', LATER)
    reject('unknown-color', encode(sampling=Y444, metadata=b'', ids=(4, 5, 6)).data,
           'JPEG unknown color component layout', LATER)
    reject('unknown-adobe', encode(sampling=Y444, metadata=segment(238, ADOBE+b'\2')).data,
           'JPEG unsupported Adobe transform', LATER)
    reject('combined-memory', compact(size=(8192, 8192)), 'JPEG combined pixel budget', LIMIT)
    reject('dimension-budget', compact(size=(65535, 65535)), 'decoded raster capability limit', LIMIT, False)
    reject('dnl', compact(size=(8, 0)), 'JPEG DNL height profile deferred', LATER, False)
    for name, data, why in (
        ('wrong-precision', changed(base, sof+4, 12), 'JPEG baseline precision must be eight bits'),
        ('no-width', compact(size=(0, 8)), 'zero raster dimension'),
        ('missing-frame', base[:sof]+base[dht:], 'JPEG scan before frame'),
        ('second-frame', base[:dht]+base[sof:], 'JPEG duplicate frame'),
        ('frame-size', changed(base, sof+9, 3), 'JPEG frame component list'),
        ('scan-size', changed(base, sos+4, 0), 'JPEG baseline scan component list'),
        ('missing-eoi', base[:-2], 'JPEG missing EOI'),
        ('missing-scan', base[:sos]+EOI, 'JPEG missing frame or scan'),
        ('bad-length', changed(base, 5, 1), 'JPEG segment length'),
        ('short-marker', base[:-1], 'truncated structural range')):
        reject(name, data, why, BAD, False)
    return inputs
