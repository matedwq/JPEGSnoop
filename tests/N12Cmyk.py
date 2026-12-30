"""N1.2 exact CMYK/YCCK pixels, damaged inputs and dual-engine Batch comparisons."""
from collections import Counter
from itertools import product

from N11IndexedBmp import BAD, FULL, LATER, LIMIT, PARTIAL, sha
from N12CmykFixtures import FACTORS, GROUPS, MODELS, PROCESSES, cases
from N12Jpeg import JpegSuite, other_stream, verify_pixels


def verify(out, samples):
    assert sha((out / 'results.jsonl').read_bytes()) == (
        '1ddc749548210bd62f36ed4783190bda71aacd7df05fe8a03df2a82c62419c6c')
    records, captures, results = verify_pixels(out, samples, 'cmyk',
        {FULL: 239, BAD: 67, LATER: 15, LIMIT: 5, PARTIAL: 3})
    for row in records:
        name = row['name']
        case = samples[name]
        if case.outcome == FULL:
            assert 1 <= row['scans'] == case.scans == case.data.count(b'\xff\xda') <= 512, name
            assert bytes([255, 192+PROCESSES.index(case.process)]) in case.data
            if case.batch:
                assert captures[name] == captures[name[:-1]+str(1-int(name[-1]))]
                assert other_stream(name, samples) != case.data
        else:
            assert row['scans'] == 0, name

    for i in range(8):
        # Complementing all four channels and selecting Adobe polarity
        # must preserve every pixel, including neutral and saturated tones.
        assert len({captures[f'{m}-{p}-{i}'] for m, p in product(('straight', 'adobe'), PROCESSES)}) == 1
    for i in range(11):
        assert len({captures[f'ycck-{p}-{i}'] for p in PROCESSES}) == 1
    for model, process in product(MODELS, PROCESSES):
        assert len({captures[f'groups-{model}-{process}-{g}'] for g in GROUPS}) == 1
        assert captures[f'ac-{model}-{process}'] == captures[f'ac-{model}-baseline']
    for label in FACTORS:
        assert len({captures[f'sampling-{label}-{p}-{g}'] for p, g in product(PROCESSES, GROUPS)}) == 1
    for key in ('grid-adobe', 'grid-ycck'):
        stream = samples[key].data
        assert b'\xff\0' in stream and all(bytes([255, m]) in stream for m in range(208, 216))

    valid = [samples[name] for name in captures]
    models = Counter(c.model for c in valid)
    processes = Counter(c.process for c in valid)
    assert models == {'straight': 37, 'adobe': 50, 'ycck': 152}
    assert processes == {'baseline': 69, 'extended': 58, 'progressive': 112}
    prefixes = sum(row['prefixes'] for row in records)
    scans = sum(row['scans'] for row in records)
    pixels = sum(len(c.pixels)//4 for c in valid)
    direct = [c for c in valid if c.direct]
    direct_pixels = sum(len(c.pixels)//4 for c in direct)
    assert (prefixes, scans, pixels, len(direct), direct_pixels) == (128324, 2441, 2489238, 67, 2213952)
    return {'cases': len(records), 'prefixes': prefixes, 'scans': scans, 'exact_pixels': pixels,
            'direct_libjpeg_pixels': direct_pixels, 'models': dict(models), 'processes': dict(processes),
            'status_counts': dict(Counter(r['status'] for r in results.values())),
            'captures': captures, 'inputs': {k: sha(c.data) for k, c in samples.items()}}, results


suite = JpegSuite('cmyk', 'bgra', cases, verify, {FULL: 8}, stage='N1.2', second=other_stream, driver='N12JpegTest')
run, cross = suite.run, suite.cross

if __name__ == '__main__':
    suite.main()
