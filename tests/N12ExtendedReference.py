"""Separate entropy decode for SOF1 and independent DNL-free equivalents."""
from pathlib import Path
import sys

from N11IndexedBmp import FULL, context, save, sha
from N12CmykFixtures import MODELS
from N12CmykOracle import render as render_four
from N12ExtendedFixtures import cases
from N12JpegOracle import render
from N12ProgressiveReference import read_coefficients


def reference(name, c, reader):
    # libjpeg cannot read zero-height SOF. In these generated fixtures the
    # height is known from the original coefficient grid. Materialize that
    # height without modifying any entropy-coded byte or scan selector.
    data = c.data
    sof = min(data.index(bytes([255, m])) for m in (192, 193, 194) if bytes([255, m]) in data)
    if name.startswith('dnl-'):
        assert data.count(b'\xff\xdc') == 1
        p = data.index(b'\xff\xdc')
        assert data[:p].count(b'\xff\xda') == 1 and data[p+2:p+4] == b'\x00\x04'
        assert int.from_bytes(data[p+4:p+6], 'big') == c.size[1]
        assert int.from_bytes(data[sof+5:sof+7], 'big') == (101 if '-reset-' in name else 0)
        data = data[:sof+5]+data[p+4:p+6]+data[sof+7:p].rstrip(b'\xff')+data[p+6:]
    else:
        assert data[sof+1] == 193
    four = data[sof+9] == 4
    w, h, color, scans, factors, q, blocks, fingerprint = read_coefficients(
        data, reader, four=four, sequential=not four and data[sof+1] != 194)
    assert c.size == (w, h) and scans == c.data.count(b'\xff\xda'), name
    pixels = (render_four(c.size, factors, q, blocks, MODELS[color-2]) if four
              else render(c.size, factors, q, blocks, bool(color)))
    assert pixels == c.pixels, name
    return {'coefficients_sha256': fingerprint, 'bgra_sha256': sha(pixels), 'pixels': w*h,
            'scans': scans, 'blocks': sum(map(len, blocks)), 'reference_input_sha256': sha(data)}


def verify(root, reader):
    lanes = ('portable', 'x64', 'ARM64')
    evidence = {}
    for name, c in cases().items():
        if c.outcome != FULL:
            continue
        row = reference(name, c, reader)
        for lane in lanes:
            folder = root / ('n11-' + lane) / 'extended' / 'fixtures'
            assert (folder / (name + '.extended')).read_bytes() == c.data, (lane, name)
            assert (folder / (name + '.bgra')).read_bytes() == c.pixels, (lane, name)
        evidence[name] = row
    totals = {k: sum(row[k] for row in evidence.values()) for k in ('pixels', 'scans', 'blocks')}
    assert len(evidence) == 322 and totals == {'pixels': 615054, 'scans': 540, 'blocks': 19990}
    save(root / 'extended-coefficients.json', {'context': context(), 'lanes': list(lanes),
         'cases': evidence, 'totals': totals, 'status': 'PASS'})
    print('Independent SOF1 and DNL coefficients and BGRA PASS', len(evidence), 'images', lanes, totals)


if __name__ == '__main__':
    verify(Path(sys.argv[1]), Path(sys.argv[2]).resolve())
