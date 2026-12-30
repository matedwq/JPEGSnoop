"""CMYK/YCCK streams with explicit ink polarity, coefficients and scan scripts."""
from dataclasses import dataclass, replace
from io import BytesIO
from itertools import product
from PIL import Image

from N11IndexedBmp import BAD, FULL, LATER, LIMIT, PARTIAL
from N12CmykOracle import render
from N12JpegFixtures import (ADOBE, EOI, SOI, Case, amplitude, block, changed, encode as sequential,
                             huffman, pack, pattern, segment, word)
from N12ProgressiveFixtures import encode as progressive, scan, script


@dataclass(frozen=True)
class Four(Case):
    scans: int = 0
    model: str = ''
    process: str = ''
    direct: bool = False


MODELS = ('straight', 'adobe', 'ycck')
PROCESSES = ('baseline', 'extended', 'progressive')
FULL_SIZE = ((1, 1),)*4
FACTORS = {'444': (1, 1), '422': (2, 1), '420': (2, 2), '440': (1, 2), '411': (4, 1)}
GROUPS = {'all': ((0, 1, 2, 3),), 'paired': ((0, 3), (1, 2)), 'single': ((3,), (0,), (2,), (1,))}


def adobe(transform):
    return segment(238, ADOBE+bytes([transform]))


def extended(data):
    """Use SOF1 and move all four Huffman destinations to 2 and 3."""
    raw = bytearray(data)
    raw[raw.index(b'\xff\xc0')+1] = 193
    start = raw.index(b'\xff\xc4')
    end = start+2+int.from_bytes(raw[start+2:start+4], 'big')
    p = start+4
    while p < end:
        raw[p] += 2
        p += 17 + sum(raw[p+1:p+17])
    assert p == end
    while (p := raw.find(b'\xff\xda', p)) >= 0:
        for j in range(raw[p+4]):
            raw[p+6+2*j] += 34
        p += 2
    return bytes(raw)


def direct_pixels(data):
    with Image.open(BytesIO(data)) as image:
        assert image.mode == 'CMYK' and image.info['adobe_transform'] in (0, 2)
        return image.convert('RGBA').tobytes('raw', 'BGRA')


def encode(model, process, size=(8, 8), sampling=FULL_SIZE, source=pattern, *,
           layout='all', restart=0, varied=False, ids=None, metadata=None, direct=False):
    assert model in MODELS and process in PROCESSES
    if metadata is None:
        metadata = b'' if model == 'straight' else adobe(0 if model == 'adobe' else 2)
    ids = ids or (bytes((1, 2, 3, 4)) if model == 'ycck' else b'CMYK')

    def reference(size, sampling, quantizers, planes, rgb):
        assert not rgb
        return render(size, sampling, quantizers, planes, model)

    options = dict(ids=ids, metadata=metadata, varied=varied, render_pixels=reference)
    groups = GROUPS[layout]
    if process == 'progressive':
        plan = list(script(4, 2, groups))
        case = progressive(size, sampling, source, scans=plan, restart=(restart, 0, restart), **options)
        scans = len(plan)
    else:
        case = sequential(size, sampling, source, scans=groups, restart=restart, **options)
        scans = len(groups)
    data = extended(case.data) if process == 'extended' else case.data
    if direct:
        assert model != 'straight' and direct_pixels(data) == case.pixels
    return Four(data, size=size, pixels=case.pixels, scans=scans, model=model, process=process, direct=direct)


def libjpeg(model, process, restart):
    # Encode four prescribed sample planes without a color transform. For
    # YCCK the supplied samples are already Y, Cb, Cr and inverted K.
    w, h = 136, 104
    raw = bytearray()
    for y, x in product(range(h), range(w)):
        value = 20 + (29*(x//8) + 73*(y//8)) % 215
        a = value + (13 if x % 4 in (0, 3) else -13)
        k = 15 + (89*(x//8) + 41*(y//8)) % 225 + (7 if y % 4 in (1, 2) else -7)
        for sample in (a, 33+30*((x//8) % 7), 17+25*((y//8) % 9), k):
            raw.append(255-sample)  # Pillow's CMYK encoder inverts each sample.
    out = BytesIO()
    prog = process == 'progressive'
    Image.frombytes('CMYK', (w, h), bytes(raw)).save(out, 'JPEG', quality=100, subsampling=0,
        progressive=prog, restart_marker_blocks=restart)
    data = out.getvalue()
    assert data.startswith(SOI+adobe(0)) and (b'\xff\xd0' in data) == bool(restart)
    if model == 'ycck':
        data = SOI+adobe(2)+data[18:]
    return Four(data, size=(w, h), pixels=direct_pixels(data), batch=True,
                scans=18 if prog else 1, model=model, process=process, direct=True)


def grid(model):
    # Two values per axis of each 8x8 block, using exact AC4 half steps.
    # Cover 256x256 chroma pairs or the full Cartesian product of C and K.
    def source(i, x, y):
        horizontal = block(16*x-1020, {4: -4})
        vertical = block(16*y-1020, {32: -4})
        if model == 'ycck':
            return (block(0), horizontal, vertical, block(1016))[i]
        return (horizontal, block(1016), block(-1024), vertical)[i]
    return encode(model, 'baseline', (1024, 1024), source=source, restart=16, direct=True)


def constant(values):
    return lambda i, x, y: block(8*(values[i]-128))


def positives():
    inputs = {}
    for model, process in product(('adobe', 'ycck'), ('baseline', 'progressive')):
        for i, interval in enumerate((0, 3)):
            inputs[f'libjpeg-{model}-{process}-{i}'] = libjpeg(model, process, interval)
    for model in ('adobe', 'ycck'):
        inputs['grid-'+model] = grid(model)
    for i, color in enumerate(((0, 0, 0, 0), (255, 255, 255, 255), (1, 2, 3, 255), (127, 191, 0, 127),
                               (0, 255, 255, 0), (255, 0, 255, 0), (255, 255, 0, 0), (254, 1, 128, 254))):
        for process in PROCESSES:
            inputs[f'straight-{process}-{i}'] = encode('straight', process, source=constant(color))
            inverted = tuple(255-x for x in color)
            inputs[f'adobe-{process}-{i}'] = encode('adobe', process, source=constant(inverted), direct=True)
    for i, color in enumerate(((0, 128, 128, 255), (255, 128, 128, 255), (128, 128, 128, 128),
                               (128, 127, 216, 255), (128, 78, 178, 255), (128, 2, 97, 255),
                               (128, 129, 40, 255), (128, 255, 255, 0), (242, 3, 0, 255),
                               (16, 253, 255, 255), (100, 128, 192, 255))):
        for process in PROCESSES:
            inputs[f'ycck-{process}-{i}'] = encode('ycck', process, source=constant(color), direct=True)
    for model, process, layout in product(MODELS, PROCESSES, GROUPS):
        inputs[f'groups-{model}-{process}-{layout}'] = encode(model, process, (79, 35), layout=layout,
                                                             restart=1, varied=True)
    for label, factor in FACTORS.items():
        sampling = (factor, (1, 1), (1, 1), factor)
        for w in (1, 7, 8, 9, 15, 16, 17, 255, 256, 257):
            inputs[f'edge-{label}-{w}'] = encode('ycck', 'progressive', (w, 17), sampling,
                                                  restart=3, varied=True)
        for process, layout in product(PROCESSES, GROUPS):
            inputs[f'sampling-{label}-{process}-{layout}'] = encode(
                'ycck', process, (67, 39), sampling, layout=layout, restart=1)
    for process in PROCESSES:
        for i, factors in enumerate((((4, 4), (2, 2), (2, 2), (4, 4)),
                                     ((4, 2), (1, 1), (1, 1), (4, 2)))):
            inputs[f'large-{i}-{process}'] = encode('ycck', process, (31, 23), factors, layout='single')
        for model in MODELS:
            # Every AC position in every plane, including K, with both signs.
            inputs[f'ac-{model}-{process}'] = encode(model, process, (24, 15),
                source=lambda c, x, y: block(c*64-91, {k: (-1)**(x+y+k+c)*(k%17+1) for k in range(1, 64)}))
        inputs['k-edge-'+process] = encode('adobe', process, (35, 19), ((2, 1),)*3+((1, 1),))
    return inputs


def cases():
    inputs = positives()

    def reject(name, data, why, outcome=BAD, attempted=True):
        assert name not in inputs
        inputs[name] = Four(data, outcome, diagnostic=why, attempted=attempted)

    def frame(marker=192, ids=b'CMYK', w=8, h=8):
        return segment(marker, b'\x08'+word(h)+word(w)+bytes([len(ids)])+
                       b''.join(bytes([i, 17, 0]) for i in ids))

    def sos(ids=b'CMYK', ss=0, se=63, ah=0, al=0):
        return scan(ids, [0]*len(ids), ss, se, ah, al)

    q = segment(219, b'\0'+bytes([1])*64)
    dht = segment(196, huffman(0, [0], 1)+huffman(16, [0], 1))
    raw = q+frame()+dht+sos()+b'\0'+EOI
    plain = SOI+raw
    base = SOI+adobe(0)+raw
    sof, tables, first = [base.index(bytes([255, m])) for m in (192, 196, 218)]
    neutral = Four(base, size=(8, 8), pixels=bytes((64, 64, 64, 255))*64, scans=1,
                   model='adobe', process='baseline')
    inputs['neutral'] = neutral
    inputs['repeat-adobe'] = replace(neutral, data=SOI+adobe(0)+base[2:])
    inputs['adobe-before-sos'] = replace(neutral, data=SOI+q+frame()+dht+adobe(0)+sos()+b'\0'+EOI)
    inputs['extra-application'] = replace(neutral, data=SOI+segment(238, b'Other')+base[2:])
    inputs['adobe-with-flags'] = replace(neutral, data=changed(changed(base, 13, 192), 15, 128))
    inputs['numeric-adobe'] = encode('adobe', 'baseline', ids=(1, 2, 3, 4))
    inputs['irregular-ids'] = encode('ycck', 'progressive', ids=(43, 3, 27, 0))
    inputs['extra-plain'] = encode('straight', 'extended', metadata=segment(238, b'Other'))
    inputs['suffix'] = replace(neutral, data=base+b'junk', outcome=PARTIAL, suffix=4, scans=0)
    second = inputs['libjpeg-ycck-progressive-1'].data
    inputs['concatenated'] = replace(neutral, data=base+second, outcome=PARTIAL, suffix=len(second), scans=0)
    sample = inputs['ycck-progressive-0']
    inputs['mpf'] = replace(sample, data=SOI+segment(226, b'MPF\0')+sample.data[2:], outcome=PARTIAL,
                            mpf=True, scans=0, direct=False)

    # A short or conflicting Adobe segment must never silently invert CMYK.
    for n in range(5, 12):
        short = segment(238, ADOBE[:n])
        reject(f'short-app14-{n}', SOI+short+raw, 'JPEG truncated Adobe APP14')
    reject('short-overwritten', SOI+segment(238, ADOBE)+base[2:], 'JPEG truncated Adobe APP14')
    reject('short-after-scan', base[:-2]+segment(238, ADOBE)+EOI, 'JPEG truncated Adobe APP14')
    for a, b in ((0, 2), (2, 0), (1, 0), (255, 2)):
        reject(f'conflict-{a}-{b}', SOI+adobe(a)+adobe(b)+raw, 'JPEG conflicting Adobe transforms')
    reject('conflict-after-scan', base[:-2]+adobe(2)+EOI, 'JPEG conflicting Adobe transforms')
    reject('late-adobe', plain[:-2]+adobe(0)+EOI, 'JPEG late Adobe transform', LATER)
    for n in (1, 3, 255):
        reject(f'unknown-transform-{n}', SOI+adobe(n)+raw, 'JPEG unsupported four-component color layout', LATER)
    for i, ids in enumerate((b'KCMY', b'cmyk', bytes((1, 2, 3, 4)))):
        reject(f'unknown-layout-{i}', SOI+q+frame(ids=ids)+dht+sos(ids)+b'\0'+EOI,
               'JPEG unsupported four-component color layout', LATER)

    for name, data, why in (
        ('frame-size', changed(base, sof+9, 3), 'JPEG frame component list'),
        ('frame-repeat', base[:tables]+base[sof:], 'JPEG duplicate frame'),
        ('scan-count', changed(base, first+4, 5), 'JPEG four-component scan component list'),
        ('scan-short', changed(base, first+3, 12), 'JPEG four-component scan component list'),
        ('scan-empty', changed(base, first+4, 0), 'JPEG four-component scan component list'),
        ('scan-first', base[:sof]+base[first:], 'JPEG scan before frame'),
        ('missing-eoi', base[:-2], 'JPEG missing EOI'),
        ('missing-scan', base[:first]+EOI, 'JPEG missing frame or scan'),
        ('short-marker', base[:-1], 'truncated structural range'),
        ('zero-width', changed(base, sof+8, 0), 'zero raster dimension'),
        ('bad-app14-length', changed(base, 5, 1), 'JPEG segment length'),
        ('baseline-12', changed(base, sof+4, 12), 'JPEG baseline precision must be eight bits')):
        reject(name, data, why, BAD, False)

    for marker in (192, 193, 194):
        header = SOI+q+frame(marker)+dht
        dc = sos(se=0)+pack('0000') if marker == 194 else sos()+b'\0'
        terminator = dc+EOI
        reject(f'bad-k-table-{marker}', changed(header, len(SOI+q)+21, 4)+terminator, 'JPEG sampling or quant selector')
        reject(f'missing-k-table-{marker}', changed(header, len(SOI+q)+21, 3)+terminator,
               'JPEG progressive missing table' if marker == 194 else 'JPEG missing table', LATER)
        reject(f'bad-k-factor-{marker}', changed(header, len(SOI+q)+20, 16)+terminator, 'JPEG sampling or quant selector')
        reject(f'duplicate-k-{marker}', changed(header, len(SOI+q)+19, ord('Y'))+terminator, 'JPEG duplicate component')
        reject(f'eleven-blocks-{marker}', changed(header, len(SOI+q)+20, 66)+terminator,
               'JPEG progressive interleaved MCU exceeds ten blocks' if marker == 194 else 'JPEG interleaved MCU exceeds ten blocks')
        reject(f'out-of-order-{marker}', header+sos(b'CMKY', se=0 if marker == 194 else 63)+dc[-1:]+EOI,
               'JPEG progressive scan component order' if marker == 194 else 'JPEG scan component order')
        reject(f'unknown-selector-{marker}', header+changed(dc, 11, 6)+EOI,
               'JPEG progressive selector' if marker == 194 else 'JPEG scan selector')
        reject(f'memory-{marker}', SOI+q+frame(marker, w=8192, h=8192)+dht+terminator,
               'JPEG progressive combined budget' if marker == 194 else 'JPEG combined pixel budget', LIMIT)
        if marker == 194:
            continue
        reject(f'missing-k-{marker}', header+sos(b'CMY')+pack('00'*3)+EOI, 'JPEG missing sequential component')
        reject(f'double-k-{marker}', header+dc+sos(b'K')+pack('00')+EOI, 'JPEG duplicate sequential component')
        reject(f'bad-coefficients-{marker}', header+sos()+EOI, 'JPEG unexpected entropy marker')
        reject(f'bad-spectral-{marker}', header+sos(se=0)+b'\0'+EOI, 'JPEG non-sequential scan parameters')

    reject('no-quant', SOI+base[sof:], 'JPEG missing table', LATER)
    reject('no-huffman', base[:tables]+base[first:], 'JPEG missing table', LATER)
    reject('dnl', changed(base, sof+6, 0), 'JPEG DNL height profile deferred', LATER, False)
    reject('extended-12', changed(changed(base, sof+1, 193), sof+4, 12), 'JPEG sample precision profile', LATER, False)
    reject('huge', SOI+q+frame(w=65535, h=65535)+dht+sos()+b'\0'+EOI, 'decoded raster capability limit', LIMIT, False)
    wide = segment(219, b'\x10'+word(1)*64)
    reject('wide-extended', SOI+wide+q+frame(193)+dht+sos()+b'\0'+EOI, 'JPEG four-component 16-bit quantization table')
    reject('wide-post-frame', SOI+frame(193)+wide+q+dht+sos()+b'\0'+EOI, 'JPEG four-component 16-bit quantization table')
    reject('baseline-selector', changed(base, first+12, 34), 'JPEG baseline Huffman selector')
    high = segment(196, huffman(0, [11], 1)+huffman(16, [0], 1))
    for marker in (192, 193):
        reject(f'invalid-predictor-{marker}', SOI+q+frame(marker)+high+sos()+pack(('0'+amplitude(1024)+'0')*4)+EOI,
               'JPEG DC predictor range')

    header = SOI+q+frame(194)+dht
    dc = sos(se=0)+pack('0000')
    k = sos(b'K', ss=1)+pack('0')
    reject('no-k-dc', header+sos(b'CMY', se=0)+pack('000')+EOI, 'JPEG missing progressive DC')
    reject('ac-before-k', header+sos(b'CMY', se=0)+pack('000')+k+EOI, 'JPEG AC before DC')
    reject('double-k-band', header+dc+k+k+EOI, 'JPEG progressive scan order')
    reject('k-missing-refinement', header+dc+sos(b'K', ss=1, ah=1)+pack('0')+EOI, 'JPEG progressive scan order')
    reject('k-pad', header+dc+k[:-1]+b'\0'+EOI, 'JPEG entropy padding')
    reject('k-quant-redefined', header+dc+q+k+EOI, 'JPEG progressive quant changed')
    reject('app14-between-scans', SOI+adobe(0)+header[2:]+dc+adobe(2)+k+EOI, 'JPEG conflicting Adobe transforms')
    reject('late-between-scans', header+dc+adobe(2)+k+EOI, 'JPEG late Adobe transform', LATER)
    reject('scan-limit', header+dc+k*512+EOI, 'JPEG scan capability is 512', LIMIT, False)
    for process in PROCESSES:
        stream = inputs[f'groups-adobe-{process}-single'].data
        rst = stream.index(b'\xff\xd0')
        reject('restart-'+process, changed(stream, rst+1, 209),
               'JPEG progressive restart sequence' if process == 'progressive' else 'JPEG restart sequence')
    return inputs
