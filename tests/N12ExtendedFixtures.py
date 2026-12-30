"""SOF1 grayscale/RGB/YCbCr plus explicit and redefined scan heights."""
from dataclasses import replace
from io import BytesIO
from itertools import product
from PIL import Image

from N11IndexedBmp import BAD, FULL, LATER, LIMIT
from N12CmykFixtures import MODELS, PROCESSES, adobe, encode as four, extended
from N12JpegFixtures import (ADOBE, EOI, JFIF, SOI, Case, cases as baseline, changed, compact,
                             encode, segment, word)
from N12ProgressiveFixtures import encode as progressive


def sof1(data):
    return changed(data, data.index(b'\xff\xc0')+1, 193)


def with_lines(case, initial=0, fill=b''):
    # These encoders place the marker for the next scan (or EOI) after the
    # entropy bytes. Progressive may change restart intervals between scans.
    raw = case.data
    sof = min(raw.index(bytes([255, m])) for m in (192, 193, 194) if bytes([255, m]) in raw)
    assert raw[sof+5:sof+7] == word(case.size[1])
    p = raw.index(b'\xff\xda', sof)
    end = min(raw.index(marker, p+2) for marker in (b'\xff\xda', b'\xff\xdd', EOI) if marker in raw[p+2:])
    data = (raw[:sof+5] + word(initial) + raw[sof+7:end] + fill +
            segment(220, word(case.size[1])) + raw[end:])
    return Case(data, size=case.size, pixels=case.pixels)


def cases():
    out = {}
    # Replay baseline edge conditions with SOF1. Use high-numbered
    # destinations on the known-coefficient single-DHT streams.
    for key, c in baseline().items():
        if key in ('missing-frame', 'wrong-precision', 'before-sof-dht', 'wide-dqt',
                   'dc-2', 'dc-3', 'ac-2', 'ac-3'):
            continue
        data = sof1(c.data)
        if c.outcome == FULL and not c.batch and key != 'redefined':
            data = extended(c.data)
        if c.batch:
            with Image.open(BytesIO(data)) as im:
                assert im.size == c.size and im.convert('RGBA').tobytes('raw', 'BGRA') == c.pixels
        if key.startswith(('dc-use-', 'ac-use-')):
            c = replace(c, outcome=LATER, diagnostic='JPEG missing table')
        if key == 'scan-size':
            c = replace(c, diagnostic='JPEG extended scan component list')
        out[key] = replace(c, data=data)

    base = sof1(compact())
    sof, dht, sos = (base.index(bytes([255, m])) for m in (193, 196, 218))
    for dc, ac in product(range(4), repeat=2):
        raw = sof1(compact(table=dc, atable=ac))
        # Define the Huffman tables before the process is known.
        raw = raw[:sof] + raw[dht:sos] + raw[sof:dht] + raw[sos:]
        out[f'destinations-{dc}-{ac}'] = replace(out['minimal'], data=raw)

    def reject(name, data, why, outcome=BAD, attempted=True):
        assert name not in out
        out[name] = Case(data, outcome, attempted=attempted, diagnostic=why)

    reject('twelve-bits', changed(base, sof+4, 12), 'JPEG sample precision profile', LATER, False)
    reject('dc-destination-four', changed(base, dht+4, 4), 'JPEG Huffman selector')
    reject('ac-destination-four', changed(base, dht+22, 20), 'JPEG Huffman selector')
    rgb = out['rgb-names'].data
    reject('late-adobe', rgb[:-2]+adobe(1)+EOI, 'JPEG late Adobe transform', LATER)
    reject('late-jfif', rgb[:-2]+JFIF+EOI, 'JPEG late JFIF color', LATER)
    reject('gray-transform', SOI+adobe(1)+base[2:], 'JPEG unsupported grayscale transform', LATER)
    reject('ambiguous', SOI+JFIF+adobe(0)+rgb[2:], 'JPEG ambiguous JFIF and Adobe RGB', LATER)
    reject('short-adobe', SOI+segment(238, ADOBE)+adobe(0)+rgb[2:], 'JPEG truncated Adobe APP14')
    reject('conflict', SOI+adobe(1)+adobe(0)+rgb[2:], 'JPEG conflicting Adobe transforms')
    reject('conflict-tail', SOI+adobe(0)+rgb[2:-2]+adobe(1)+EOI, 'JPEG conflicting Adobe transforms')
    for name, offset in [('early', 2), ('used', sof), ('overwritten', dht), ('unused', sos), ('late', -2)]:
        wide = segment(219, bytes([19 if name == 'unused' else 16])+word(512)*64)
        reset = base[2:sof] if name == 'overwritten' else b''
        reject('wide-'+name, base[:offset]+wide+reset+base[offset:], 'JPEG extended 16-bit quantization table')
    sampling = ((2, 2), (1, 1), (1, 1))
    size = (65, 37)
    originals = {'gray': encode(size, restart=2),
                 'single': encode(size, sampling, restart=1),
                 'separate': encode(size, sampling, scans=((1,), (0, 2)), restart=1),
                 'progressive': progressive(size, sampling, restart=(2, 0, 1))}
    originals['extended'] = replace(originals['separate'], data=extended(originals['separate'].data))
    for model, process in product(MODELS, PROCESSES):
        originals[model+'-'+process] = four(model, process, size, layout='paired', restart=3)
    for key, c in originals.items():
        out['dnl-new-'+key] = with_lines(c)
        out['dnl-reset-'+key] = with_lines(c, 101, b'\xff\xff')
    marker = segment(220, word(8))
    good = with_lines(out['minimal']).data
    bad = good[:-8]
    for key, raw in [('early', base[:sos]+marker+base[sos:]), ('twice', good[:-2]+marker+EOI),
                     ('zero', bad+segment(220, word(0))+EOI), ('short', bad+segment(220, b'\x08')+EOI),
                     ('long', bad+segment(220, word(8)+b'\0')+EOI),
                     ('comment', base[:-2]+segment(254, b'X')+marker+EOI),
                     ('last', originals['separate'].data[:-2]+marker+EOI)]:
        reject('lines-'+key, raw, 'JPEG invalid DNL', attempted=False)
    reject('lines-app', SOI+segment(225, marker)+bad[2:]+EOI,
           'JPEG DNL height profile deferred', LATER, False)
    reject('lines-too-many', bad+segment(220, word(9))+EOI, 'JPEG unexpected entropy marker')
    rejected = with_lines(encode((8, 48))).data
    reject('lines-too-few', rejected[:-8]+marker+EOI, 'JPEG entropy padding')
    reject('lines-budget', changed(changed(bad, sof+7, 255), sof+8, 255)+segment(220, word(65535))+EOI,
           'decoded raster capability limit', LIMIT, False)
    return out
