"""Build SOF2 scans from signed natural-order blocks, independently of the decoder."""
from dataclasses import dataclass, replace
from io import BytesIO
from itertools import product
from PIL import Image

from N11IndexedBmp import BAD, FULL, LATER, LIMIT, PARTIAL
from N12JpegFixtures import (ADOBE, EOI, GRAY, JFIF, SOI, UNIT, Y444, ZIG, Case, amplitude,
                             block, changed, huffman, pack, pattern, segment, word)
from N12JpegOracle import render


@dataclass(frozen=True)
class Progressive(Case):
    scans: int = 0


# The two full alphabets use opposite canonical orders. Components need
# independent predictors even when sharing a Huffman destination.
DC = list(range(12))
AC = [16*r + n for r in range(16) for n in range(11)]


def tables(color):
    data = huffman(0, DC, 4) + huffman(16, AC, 8)
    if color:
        data += huffman(3, DC[::-1], 4) + huffman(18, AC[::-1], 8)
    return segment(196, data)


def scan(ids, selectors, ss, se, ah, al):
    fields = b''.join(bytes(pair) for pair in zip(ids, selectors, strict=True))
    return segment(218, bytes([len(ids)]) + fields + bytes([ss, se, 16*ah + al]))


def encode_dc(units, ah, al):
    predictors, bits = [0]*4, []
    for unit in units:
        for c, values in unit:
            value = values[0] >> al
            if ah:
                bits.append(str(value & 1))
            else:
                delta = amplitude(value - predictors[c])
                predictors[c] = value
                category = 11 - len(delta) if c else len(delta)
                bits.append(format(category, '04b') + delta)
    return ''.join(bits)


def encode_ac(units, ss, se, ah, al):
    """Emit one restart interval. EOB runs carry all pending correction bits."""
    codes = {v: format(i, '08b') for i, v in enumerate(AC[::-1] if units[0][0][0] else AC)}
    bits, pending = [], []

    def flush():
        if pending:
            width = len(pending).bit_length()-1
            assert width <= 14
            bits.append(codes[width*16] + bin(len(pending))[3:] + ''.join(pending))
            pending.clear()

    for unit in units:
        (_, values), = unit
        band = [values[i] for i in ZIG[ss:se+1]]
        levels = [abs(n) >> al for n in band]
        fresh = [i for i, n in enumerate(levels) if (n == 1 if ah else n != 0)]
        if fresh:
            flush()
        last = fresh[-1] if fresh else -1
        run, corrections = 0, ''
        for i, level in enumerate(levels):
            if ah and level >= 2:
                corrections += str(level & 1)
            elif i <= last:
                if level:
                    extra = amplitude(level if band[i] > 0 else -level)
                    bits.append(codes[16*run + len(extra)] + extra + corrections)
                    run, corrections = 0, ''
                else:
                    run += 1
                    if run == 16:
                        bits.append(codes[240] + corrections)
                        run, corrections = 0, ''
        if last < len(band)-1:
            pending.append(corrections)
            if len(pending) == 32767:
                flush()
    flush()
    return ''.join(bits)


def script(count, depth, groups=None, bands=((1, 5), (6, 63))):
    groups = groups or (tuple(range(count)),)
    for group in groups:
        yield group, 0, 0, 0, depth
    for lo, hi in bands:
        for c in reversed(range(count)):
            yield (c,), lo, hi, 0, depth
    for ah in range(depth, 0, -1):
        for group in groups:
            yield group, 0, 0, ah, ah-1
        # Merge the initial spectral bands for each refinement.
        for c in range(count):
            yield (c,), 1, 63, ah, ah-1


def encode(size=(8, 8), sampling=GRAY, source=pattern, *, depth=1, scans=None,
           restart=(0,), ids=None, metadata=JFIF, rgb=False, varied=False, render_pixels=render):
    w, h = size
    count = len(sampling)
    ids = ids or list(range(1, count+1))
    mh, mv = map(max, zip(*sampling))
    cols, rows = (w-1)//(8*mh)+1, (h-1)//(8*mv)+1
    quant = [tuple(1 + (7*j + 3*i) % 11 for j in range(64)) if varied else UNIT for i in range(count)]
    dqt = b''.join(bytes([i] + [q[j] for j in ZIG]) for i, q in enumerate(quant))
    sof = b'\x08' + word(h) + word(w) + bytes([count])
    planes = []
    for i, (a, b) in enumerate(sampling):
        sof += bytes([ids[i], 16*a+b, i])
        planes.append({(x, y): source(i, x, y) for x, y in product(range(cols*a), range(rows*b))})
    data = SOI + metadata + segment(219, dqt) + segment(194, sof) + tables(count > 1)
    precision = [[None]*64 for _ in sampling]
    plan = list(script(count, depth) if scans is None else scans)
    previous = 0
    for index, (group, ss, se, ah, al) in enumerate(plan):
        for c in group:
            for k in ZIG[ss:se+1]:
                assert precision[c][k] == (ah or None)
                precision[c][k] = al
        interval = restart[index % len(restart)]
        if interval != previous:
            data += segment(221, word(interval))
            previous = interval
        selector = 2 if ss else (0 if ah else 48)
        data += scan([ids[c] for c in group], [selector if c else 0 for c in group], ss, se, ah, al)
        if len(group) == 1:
            c, = group
            a, b = sampling[c]
            units = [[(c, planes[c][x, y])] for y in range((h*b-1)//(8*mv)+1)
                     for x in range((w*a-1)//(8*mh)+1)]
        else:
            units = [[(c, planes[c][x*a+dx, y*b+dy]) for c in group for a, b in [sampling[c]]
                      for dy, dx in product(range(b), range(a))] for y, x in product(range(rows), range(cols))]
        step = interval or len(units)
        for part, i in enumerate(range(0, len(units), step)):
            if part:
                data += bytes([255, 208+(part-1) % 8])
            chunk = units[i:i+step]
            data += pack(encode_dc(chunk, ah, al) if not ss else encode_ac(chunk, ss, se, ah, al))

    # Expected pixels depend on which bits were sent, never on entropy
    # decoding. DC has arithmetic shift, AC uses sign and magnitude.
    def project(k, value, shift):
        if shift is None:
            return 0
        if not k:
            return (value >> shift) << shift
        return (-1 if value < 0 else 1)*((abs(value) >> shift) << shift)

    visible = [{key: [project(k, v, precision[i][k]) for k, v in enumerate(block)]
                for key, block in plane.items()} for i, plane in enumerate(planes)]
    pixels = render_pixels(size, sampling, quant, visible, rgb)
    return Progressive(data+EOI, size=size, pixels=pixels, scans=len(plan))


def libjpeg(mode, subsampling, restart):
    # Aligned AC4 in both axes and constant chroma avoid IDCT/upsampler
    # rounding differences between independent JPEG implementations.
    size = (136, 104)
    raw = bytearray()
    for y, x in product(range(size[1]), range(size[0])):
        value = 28 + (51*(x//8) + 37*(y//8)) % 199
        raw.append(value + (13 if x % 4 in (0, 3) else -13) + (7 if y % 4 in (1, 2) else -7))
        if mode == 'YCbCr':
            raw.extend((143, 101))
    stream = BytesIO()
    Image.frombytes(mode, size, bytes(raw)).save(stream, 'JPEG', quality=100, progressive=True,
        subsampling=subsampling, restart_marker_blocks=restart)
    data = stream.getvalue()
    assert data[2:4] == b'\xff\xe0' and b'\xff\xc2' in data and (b'\xff\xd0' in data) == bool(restart)
    end = 4 + int.from_bytes(data[4:6], 'big')
    data = data[:end] + segment(254, b'SOF2'*512) + data[end:]
    with Image.open(BytesIO(data)) as im:
        assert im.size == size and im.info['progression'] == 1
        pixels = im.convert('RGBA').tobytes('raw', 'BGRA')
    return Progressive(data, size=size, pixels=pixels, batch=True, scans=6 if mode == 'L' else 10)


SAMPLING = {'444': (1, 1), '422': (2, 1), '420': (2, 2), '440': (1, 2), '411': (4, 1), '410': (4, 2)}
LAYOUTS = {'all': None, 'pair': ((0, 2), (1,)), 'single': ((2,), (0,), (1,))}


def positives():
    cases = {}
    for mode, sub in [('L', 0), ('YCbCr', 0), ('YCbCr', 1), ('YCbCr', 2)]:
        for i, interval in enumerate((0, 3)):
            cases[f'libjpeg-{mode}-{sub}-{i}'] = libjpeg(mode, sub, interval)
    for position in range(1, 64):
        # Both old nonzero coefficients and new ones first appearing on
        # the second or final refinement, in every zig-zag position.
        cases[f'ac-{position:02}'] = encode((48, 8), depth=2,
            source=lambda c, x, y: block(0, {position: (259, -257, 3, -2, 1, -1)[x]}))
    cases['dc-all'] = encode((512, 256), depth=4, restart=(13,),
                             source=lambda c, x, y: block(64*y+x-1024))
    cases['dc-sign'] = encode((48, 8), depth=13,
                              source=lambda c, x, y: block((-1024, -1023, -1, 0, 1, 1023)[x]))
    cases['gray-4x4'] = encode((13, 19), ((4, 4),))
    cases['large-factors'] = encode((29, 19), ((4, 4), (2, 2), (2, 2)),
                                    scans=script(3, 2, LAYOUTS['single']))
    cases['rgb-named'] = encode((27, 19), Y444, ids=b'RGB', metadata=b'', rgb=True)
    cases['rgb-adobe'] = encode((21, 13), Y444, metadata=segment(238, ADOBE+b'\0'), rgb=True)
    cases['ycc-adobe'] = encode((21, 17), Y444, metadata=segment(238, ADOBE+b'\1'), ids=(12, 3, 8))
    cases['clamp'] = encode((23, 19), Y444, source=lambda c, x, y: block((0, 1000, -1024)[c]))
    # Exercise correction bits around ZRL, including insertion after the
    # last run, and corrections queued for an entire EOB run.
    cases['zrl-refine'] = encode((17, 13), source=lambda *_: block(-1, {
        ZIG[1]: 3, ZIG[9]: -7, ZIG[19]: -1, ZIG[29]: 17, ZIG[63]: 1}))
    for size in (1, 2, 3, 7, 8, 15, 16, 31, 255, 256, 257):
        cases[f'eob-{size}'] = encode((size*8, 1), source=lambda c, x, y: block(0, {1: -3, 8: 7}),
                                      scans=script(1, 1, bands=((1, 63),)))
    # Independently terminate every displayable prefix at a scan boundary.
    # The very first scan already covers the DCs of all three components.
    steps = list(script(3, 3, bands=((25, 63), (1, 5), (6, 24))))
    for i in range(1, len(steps)+1):
        cases[f'stage-{i:02}'] = encode((39, 21), ((2, 2), (1, 1), (1, 1)), scans=steps[:i],
                                        restart=(2, 0, 1), varied=True)
    for label, factor in SAMPLING.items():
        sampling = (factor, (1, 1), (1, 1))
        for width in (1, 7, 8, 9, 15, 16, 17, 255, 256, 257):
            cases[f'edge-{label}-{width}'] = encode((width, 17), sampling, varied=True, depth=2)
        for layout, groups in LAYOUTS.items():
            for index, interval in enumerate(((0,), (1,), (3, 0, 2))):
                cases[f'scans-{label}-{layout}-{index}'] = encode((79, 35), sampling,
                    scans=script(3, 2, groups), restart=interval, varied=True)
    return cases


def cases():
    inputs = positives()

    def reject(name, data, why, outcome=BAD, attempted=True):
        assert name not in inputs
        inputs[name] = Progressive(data, outcome, diagnostic=why, attempted=attempted)

    def frame(w=8, h=8, factors=(17,)):
        fields = b''.join(bytes([i+1, hv, 0]) for i, hv in enumerate(factors))
        return segment(194, b'\x08'+word(h)+word(w)+bytes([len(factors)])+fields)

    def dht(category=0, symbol=0):
        return segment(196, huffman(0, [category], 1)+huffman(16, [symbol], 1))

    def sos(ss=0, se=0, ah=0, al=0, ids=(1,)):
        return scan(ids, [0]*len(ids), ss, se, ah, al)

    q = segment(219, b'\0'+bytes(UNIT))
    other = segment(219, b'\0'+bytes([2])*64)
    start = SOI+q+frame()
    head = start+dht()
    zero = pack('0')
    dc, ac = sos()+zero, sos(1, 63)+zero
    base = head+dc+ac+EOI
    neutral = Progressive(base, size=(8, 8), pixels=bytes([128, 128, 128, 255])*64, scans=2)
    inputs['neutral'] = neutral
    inputs['new-huffman'] = replace(neutral, data=head+dc+dht()+ac+EOI)
    inputs['suffix'] = replace(neutral, data=base+b'junk', outcome=PARTIAL, suffix=4, scans=0)
    inputs['concatenated'] = replace(neutral, data=base*2, outcome=PARTIAL, suffix=len(base), scans=0)
    inputs['mpf'] = replace(neutral, data=SOI+segment(226, b'MPF\0')+base[2:],
                            outcome=PARTIAL, mpf=True, scans=0)

    # Reuse one table destination after each component's final scan.
    color = SOI+q+frame(factors=(17, 17, 17))
    respec = color+dht(7)
    for i, table in enumerate((b'', other, q)):
        respec += table+sos(ids=(i+1,))+pack('0'+amplitude(64))+sos(1, 63, ids=(i+1,))+zero
    pixels = render((8, 8), Y444, [UNIT, (2,)*64, UNIT], [{(0, 0): block(64)}]*3, False)
    inputs['quant-reuse'] = Progressive(respec+EOI, size=(8, 8), pixels=pixels, scans=6)

    # The valid maximum and one more valid refinement than supported.
    plan = [((0,), k, k, 0 if al == 7 else al+1, al) for al in range(7, -1, -1) for k in range(64)]
    inputs['scan-limit'] = encode(scans=plan)
    extra = [((0,), 0, 0, 0, 8), ((0,), 0, 0, 8, 7)] + plan[1:]
    reject('scan-over-limit', encode(scans=extra).data, 'JPEG scan capability is 512', LIMIT, False)
    reject('combined-memory', SOI+q+frame(8192, 8192)+dht()+dc+EOI, 'JPEG progressive combined budget', LIMIT)
    reject('dimension-budget', SOI+q+frame(65535, 65535)+dht()+dc+EOI, 'decoded raster capability limit', LIMIT, False)
    reject('dnl', SOI+q+frame(8, 0)+dht()+dc+EOI, 'JPEG DNL height profile deferred', LATER, False)
    reject('wide-samples', SOI+q+changed(frame(), 4, 12)+dht()+dc+EOI, 'JPEG sample precision profile', LATER, False)
    reject('unknown-color', encode(sampling=Y444, metadata=b'', ids=(4, 5, 6)).data,
           'JPEG unknown color component layout', LATER)
    reject('unknown-adobe', encode(sampling=Y444, metadata=segment(238, ADOBE+b'\2')).data,
           'JPEG unsupported Adobe transform', LATER)
    for name, data in (
        ('no-quant', SOI+frame()+dht()+dc+EOI),
        ('no-dc-table', start+dc+EOI),
        ('no-ac-table', start+segment(196, huffman(0, [0], 1))+dc+ac+EOI)):
        reject(name, data, 'JPEG progressive missing table', LATER)

    for name, data, why in (
        ('no-width', SOI+frame(0)+dc+EOI, 'zero raster dimension'),
        ('missing-frame', SOI+dc+EOI, 'JPEG scan before frame'),
        ('second-frame', head+dc+frame()+ac+EOI, 'JPEG duplicate frame'),
        ('frame-size', SOI+changed(frame(), 9, 3)+dc+EOI, 'JPEG frame component list'),
        ('scan-size', head+dc+changed(ac, 4, 0)+EOI, 'JPEG progressive scan component list'),
        ('missing-eoi', base[:-2], 'JPEG missing EOI'),
        ('missing-scan', head+EOI, 'JPEG missing frame or scan'),
        ('bad-length', head+dc+changed(ac, 3, 1)+EOI, 'JPEG segment length'),
        ('short-marker', base[:-1], 'truncated structural range')):
        reject(name, data, why, BAD, False)
    wide = segment(219, b'\x10'+word(1)*64)
    for name, data in [('initial', SOI+wide+frame()+dht()+dc+EOI), ('overwritten', SOI+wide+base[2:]),
                       ('before-scan', head+wide+q+dc+EOI), ('after-scan', head+dc+wide+EOI)]:
        reject('wide-quant-'+name, data, 'JPEG progressive 16-bit quantization table')
    for name, tables_between in [('change', other), ('restore', other+q), ('respec', q)]:
        reject('quant-'+name, head+dc+tables_between+ac+EOI, 'JPEG progressive quant changed')
    for name, ids in [('reversed', (2, 1, 3)), ('duplicate', (1, 1, 3))]:
        reject('order-'+name, color+dht()+sos(ids=ids)+pack('000')+EOI, 'JPEG progressive scan component order')
    reject('unknown-component', head+sos(ids=(4,))+zero+EOI, 'JPEG progressive selector')
    reject('bad-dc-selector', head+changed(dc, 6, 64)+EOI, 'JPEG progressive selector')
    reject('bad-ac-selector', head+dc+changed(ac, 6, 4)+EOI, 'JPEG progressive selector')
    reject('extra-component', head+sos(ids=(1, 2))+zero+EOI, 'JPEG progressive scan components')
    reject('incomplete-color', color+dht()+dc+EOI, 'JPEG missing progressive DC')
    reject('eleven-blocks', SOI+q+frame(factors=(51, 17, 17))+dht()+sos(ids=(1, 2, 3))+zero+EOI,
           'JPEG progressive interleaved MCU exceeds ten blocks')
    reject('interleaved-ac', color+dht()+sos(ids=(1, 2, 3))+pack('000')+sos(1, 63, ids=(1, 2))+zero+EOI,
           'JPEG progressive scan parameters')
    for name, bad_scan in (
        ('mixed-dc-ac', sos(0, 1)), ('empty-band', sos(7, 6)), ('long-band', sos(1, 64)),
        ('high-al', sos(al=14)), ('high-ah', sos(ah=14, al=13)), ('skipped-bit', sos(ah=3, al=1))):
        reject(name, head+bad_scan+zero+EOI, 'JPEG progressive scan parameters')
    reject('ac-before-dc', head+ac+dc+EOI, 'JPEG AC before DC')
    for name, scans in (
        ('repeat-dc', dc+dc), ('repeat-ac', dc+ac+ac), ('overlap-ac', dc+sos(4, 12)+zero+sos(12, 63)+zero),
        ('skip-dc', sos(ah=1)+zero), ('skip-ac', dc+sos(1, 63, 1)+zero),
        ('mixed-precision', dc+sos(1, 17, al=1)+zero+sos(18, 63, al=2)+zero+sos(1, 63, 1)+zero)):
        reject(name, head+scans+EOI, 'JPEG progressive scan order')

    reject('dc-category', start+dht(12)+dc+EOI, 'JPEG progressive DC category')
    for name, value, al in [('positive', 1024, 0), ('negative', -1025, 0), ('shift', 512, 1), ('bad-sign', -2, 13)]:
        reject('dc-'+name, start+dht(abs(value).bit_length())+sos(al=al)+pack('0'+amplitude(value))+EOI,
               'JPEG progressive DC range')
    reject('dc-accumulated', SOI+q+frame(16)+dht(10)+sos()+pack(('0'+amplitude(512))*2)+EOI,
           'JPEG progressive DC range')
    reject('dc-refinement', start+dht(1)+sos(al=11)+pack('00')+sos(ah=11, al=10)+zero+EOI,
           'JPEG progressive DC range')
    for name, symbol, al, bits, why in (
        ('zrl', 240, 0, '0', 'JPEG progressive ZRL'),
        ('past-end', 17, 0, '01', 'JPEG progressive AC run'),
        ('category', 11, 0, '0', 'JPEG progressive AC run'),
        ('shift', 10, 1, '0'+amplitude(512), 'JPEG progressive AC range'),
        ('negative', 10, 1, '0'+amplitude(-513), 'JPEG progressive AC range'),
        ('eob', 16, 0, '00', 'JPEG EOB run exceeds scan')):
        reject('ac-'+name, start+dht(0, symbol)+dc+sos(1, 1, al=al)+pack(bits)+EOI, why)
    for name, symbol, al, bits, why in (
        ('zrl', 240, 0, '0', 'JPEG AC refinement zero run'),
        ('placement', 17, 0, '01', 'JPEG AC refinement placement'),
        ('size', 2, 0, '0', 'JPEG AC refinement size'),
        ('range', 1, 10, '01', 'JPEG progressive AC range'),
        ('eob', 16, 0, '00', 'JPEG EOB run exceeds scan')):
        first = dc+sos(1, 1, al=al+1)+zero
        refine = dht(0, symbol)+sos(1, 1, al+1, al)+pack(bits)
        reject('refine-'+name, head+first+refine+EOI, why)
    reject('correction-overflow', start+dht(0, 10)+dc+sos(1, 1, al=1)+pack('0'+amplitude(-512))+
           dht()+sos(1, 1, 1)+pack('01')+EOI, 'JPEG progressive AC range')

    def split(bits):
        return pack(bits)+b'\xff\xd0'+pack(bits)

    restart = SOI+q+frame(16)+dht()+segment(221, word(1))+sos()+split('0')
    reject('eob-cross-restart', restart+dht(0, 16)+sos(1, 63)+split('00')+EOI, 'JPEG EOB run crosses restart')
    reject('refine-cross-restart', restart+sos(1, 63, al=1)+split('0')+dht(0, 16)+
           sos(1, 63, 1)+split('00')+EOI, 'JPEG EOB run crosses restart')
    repeated = inputs['scans-420-all-1'].data
    rst = repeated.rindex(b'\xff\xd0')
    reject('restart-wrong', changed(repeated, rst+1, 209), 'JPEG progressive restart sequence')
    reject('restart-missing', repeated[:rst]+repeated[rst+2:], 'JPEG expected marker')
    reject('restart-extra', base[:-2]+b'\xff\xd0'+EOI, 'JPEG unexpected marker')
    reject('bad-dri', head+dc+segment(221, bytes(3))+ac+EOI, 'JPEG DRI length')
    reject('entropy-padding', head+dc+ac[:-1]+b'\0'+EOI, 'JPEG entropy padding')
    reject('entropy-tail', base[:-2]+b'\0'+EOI, 'JPEG expected marker')
    reject('empty-scan', base[:-3]+EOI, 'JPEG unexpected entropy marker')
    reject('refine-empty', head+sos(al=1)+zero+sos(ah=1)+EOI, 'JPEG unexpected entropy marker')
    reject('missing-code', base[:-3]+pack('1'*16)+EOI, 'JPEG invalid Huffman code')
    return inputs
