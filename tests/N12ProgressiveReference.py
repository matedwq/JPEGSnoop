"""Independent SOF2 entropy decode and pixel reconstruction for all three CI lanes."""
from pathlib import Path
import subprocess
import sys

from N11IndexedBmp import FULL, context, save, sha
from N12JpegOracle import render
from N12ProgressiveFixtures import cases

if not __debug__:
    raise RuntimeError('Assertions required')


def read_coefficients(data, reader, *, four=False, sequential=False):
    assert not (four and sequential)
    args = ['--cmyk'] if four else ['--sequential'] if sequential else []
    raw = subprocess.check_output([reader, *args], input=data, timeout=10)
    lines = iter(raw.splitlines())

    def numbers():
        return list(map(int, next(lines).split()))

    w, h, n, color, scans = numbers()
    if four:
        assert n == 4 and color in (2, 3, 4)
    else:
        assert n in (1, 3) and color in (0, 1)
    factors, quantizers, coefficients = [], [], []
    for _ in range(n):
        a, b, cols, rows = numbers()
        factors.append((a, b))
        quantizers.append(numbers())
        blocks = {(x, y): numbers() for y in range(rows) for x in range(cols)}
        assert len(quantizers[-1]) == 64 and all(len(v) == 64 for v in blocks.values())
        coefficients.append(blocks)
    assert not list(lines)
    return w, h, color, scans, factors, quantizers, coefficients, sha(raw)


def ref(data, reader):
    w, h, rgb, scans, factors, quantizers, coefficients, fingerprint = read_coefficients(data, reader)
    pixels = render((w, h), factors, quantizers, coefficients, bool(rgb))
    return w, h, pixels, fingerprint, sum(map(len, coefficients)), scans


def verify(root, reader):
    evidence = {}
    lanes = ('portable', 'x64', 'ARM64')
    folders = [root / ('n11-' + lane) / 'progressive' / 'fixtures' for lane in lanes]
    for name, c in cases().items():
        if c.outcome != FULL:
            continue
        w, h, pixels, fingerprint, blocks, scans = ref(c.data, reader)
        assert c.size == (w, h) and c.scans == scans and c.pixels == pixels, name
        for directory in folders:
            assert (directory / (name + '.progressive')).read_bytes() == c.data, (directory, name)
            assert (directory / (name + '.bgra')).read_bytes() == pixels, (directory, name)
        evidence[name] = {'coefficients_sha256': fingerprint, 'bgra_sha256': sha(pixels),
                          'pixels': w*h, 'scans': scans, 'blocks': blocks}
    totals = {key: sum(row[key] for row in evidence.values()) for key in ('pixels', 'scans', 'blocks')}
    assert len(evidence) == 231 and totals == {'pixels': 531573, 'scans': 3319, 'blocks': 16629}
    save(root / 'progressive-coefficients.json', {'context': context(), 'lanes': list(lanes),
         'cases': evidence, 'totals': totals, 'status': 'PASS'})
    print('Independent libjpeg coefficients and exact BGRA PASS', len(evidence), 'images', lanes, totals)


if __name__ == '__main__':
    verify(Path(sys.argv[1]), Path(sys.argv[2]).resolve())
