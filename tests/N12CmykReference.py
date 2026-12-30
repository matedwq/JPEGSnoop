"""Use system libjpeg in Linux replay to independently decode all four planes."""
from pathlib import Path
import sys

from N11IndexedBmp import FULL, context, save, sha
from N12CmykFixtures import MODELS, cases
from N12CmykOracle import render
from N12ProgressiveReference import read_coefficients


def ref(data, reader):
    w, h, color, scans, factors, tables, coeffs, fingerprint = read_coefficients(data, reader, four=True)
    model = MODELS[color-2]
    pixels = render((w, h), factors, tables, coeffs, model)
    return w, h, model, scans, pixels, fingerprint, sum(map(len, coeffs))


def verify(root, reader):
    lanes = ('portable', 'x64', 'ARM64')
    evidence = {}
    for name, case in cases().items():
        if case.outcome != FULL:
            continue
        w, h, model, scans, pixels, fingerprint, blocks = ref(case.data, reader)
        assert case.model == model and case.scans == scans and case.size == (w, h), name
        assert case.pixels == pixels, name
        for lane in lanes:
            folder = root / ('n11-' + lane) / 'cmyk' / 'fixtures'
            assert (folder / (name + '.cmyk')).read_bytes() == case.data, (lane, name)
            assert (folder / (name + '.bgra')).read_bytes() == pixels, (lane, name)
        evidence[name] = {'model': model, 'coefficients_sha256': fingerprint, 'bgra_sha256': sha(pixels),
                          'pixels': w*h, 'scans': scans, 'blocks': blocks}
    totals = {k: sum(row[k] for row in evidence.values()) for k in ('pixels', 'scans', 'blocks')}
    assert len(evidence) == 239 and totals == {'pixels': 2489238, 'scans': 2441, 'blocks': 155916}
    save(root / 'cmyk-coefficients.json', {'context': context(), 'lanes': list(lanes),
         'cases': evidence, 'totals': totals, 'status': 'PASS'})
    print('Independent CMYK/YCCK coefficients and BGRA PASS', len(evidence), 'images', lanes, totals)


if __name__ == '__main__':
    verify(Path(sys.argv[1]), Path(sys.argv[2]).resolve())
