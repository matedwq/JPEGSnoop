"""Extended sequential, DNL and prior process isolation on the common JPEG API."""
from collections import Counter
from itertools import product

from N11IndexedBmp import BAD, FULL, LATER, LIMIT, PARTIAL, sha
from N12ExtendedFixtures import cases
from N12Jpeg import JpegSuite, other_stream, verify_pixels


def verify(out, samples):
    records, captures, results = verify_pixels(out, samples, 'extended',
        {FULL: 322, BAD: 62, LATER: 15, LIMIT: 3, PARTIAL: 3})
    for row in records:
        name = row['name']
        c = samples[name]
        if c.outcome == FULL:
            assert 1 <= row['scans'] == c.data.count(b'\xff\xda') <= 512, name
            if name.startswith('dnl-new-'):
                assert captures[name] == captures[name.replace('dnl-new-', 'dnl-reset-')]
            elif not name.startswith('dnl-'):
                assert b'\xff\xc1' in c.data
            if c.batch:
                assert other_stream(name, samples) != c.data
                assert captures[name] == captures[name[:-1]+str(1-int(name[-1]))]
        else:
            assert row['scans'] == 0, name
    for dc, ac in product(range(4), repeat=2):
        assert captures[f'destinations-{dc}-{ac}'] == captures['minimal']
    for label in ('444', '422', '420', '440', '411', '410'):
        for layout, interval in product(('one', 'pair', 'three'), (0, 1, 3)):
            assert captures[f'scans-{label}-{layout}-{interval}'] == captures[f'scans-{label}-one-0']
    assert all(bytes([255, m]) in samples['scans-420-one-1'].data for m in range(208, 216))
    prefixes = sum(row['prefixes'] for row in records)
    scans = sum(row['scans'] for row in records)
    pixels = sum(len(c.pixels)//4 for c in samples.values() if c.outcome == FULL)
    direct = sum(len(c.pixels)//4 for c in samples.values() if c.batch)
    dnl = sum(name.startswith('dnl-') for name in captures)
    assert (prefixes, scans, pixels, direct, dnl) == (186861, 540, 615054, 113152, 28)
    return {'cases': len(records), 'prefixes': prefixes, 'scans': scans, 'exact_pixels': pixels,
            'direct_libjpeg_pixels': direct, 'dnl': dnl,
            'status_counts': dict(Counter(r['status'] for r in results.values())),
            'captures': captures, 'inputs': {k: sha(c.data) for k, c in samples.items()}}, results


suite = JpegSuite('extended', 'bgra', cases, verify, {FULL: 8}, stage='N1.2', second=other_stream, driver='N12JpegTest')
run, cross = suite.run, suite.cross

if __name__ == '__main__':
    suite.main()
