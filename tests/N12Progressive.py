"""N1.2 progressive JPEG reconstruction, profile boundaries and both Batch engines."""
from collections import Counter

from N11IndexedBmp import BAD, FULL, LATER, LIMIT, PARTIAL, sha
from N12Jpeg import JpegSuite, other_stream, verify_pixels
from N12ProgressiveFixtures import EOI, LAYOUTS, SAMPLING, cases


def verify(out, samples):
    # Preserve every SOF2 observation from run 52568470818.
    assert sha((out / 'results.jsonl').read_bytes()) == (
        'b4814914da99851d5e618ce51b2fc0c9d0e57457f3d3be80e7111b2956ecde4e')
    records, captures, results = verify_pixels(out, samples, 'progressive',
        {FULL: 231, BAD: 68, LATER: 7, LIMIT: 3, PARTIAL: 3})
    for row in records:
        name = row['name']
        c = samples[name]
        if c.outcome == FULL:
            assert 1 <= row['scans'] == c.scans == c.data.count(b'\xff\xda') <= 512, name
        else:
            assert row['scans'] == 0, name
    assert samples['scan-limit'].scans == 512
    for i in range(1, 64):
        assert f'ac-{i:02}' in captures
    for label in SAMPLING:
        for layout in LAYOUTS:
            for restart in range(3):
                assert captures[f'scans-{label}-{layout}-{restart}'] == captures[f'scans-{label}-all-0']
    for marker in range(208, 216):
        assert bytes([255, marker]) in samples['scans-420-all-1'].data
    assert any(b'\xff\0' in c.data for c in samples.values() if c.outcome == FULL and not c.batch)
    stages = [f'stage-{i:02}' for i in range(1, 23)]
    assert len({captures[name] for name in stages}) == 16
    for i, name in enumerate(stages, 1):
        stage = samples[name]
        assert stage.scans == i and stage.data.endswith(EOI)
        assert samples[stages[-1]].data.startswith(stage.data[:-2])
    for k, c in samples.items():
        if c.batch:
            assert captures[k] == captures[k[:-1]+str(1-int(k[-1]))] and other_stream(k, samples) != c.data
    prefixes = sum(row['prefixes'] for row in records)
    scans = sum(row['scans'] for row in records)
    pixels = sum(len(c.pixels)//4 for c in samples.values() if c.outcome == FULL)
    libjpeg = sum(len(c.pixels)//4 for c in samples.values() if c.batch)
    assert (prefixes, scans, pixels, libjpeg) == (130649, 3319, 531573, 113152)
    return {'cases': len(records), 'prefixes': prefixes, 'scans': scans, 'stages': len(stages),
            'exact_pixels': pixels, 'libjpeg_pixels': libjpeg, 'coefficient_pixels': pixels - libjpeg,
            'status_counts': dict(Counter(r['status'] for r in results.values())),
            'captures': captures, 'inputs': {k: sha(c.data) for k, c in samples.items()}}, results


suite = JpegSuite('progressive', 'bgra', cases, verify, {FULL: 8}, stage='N1.2',
                  second=other_stream, driver='N12JpegTest')
run, cross = suite.run, suite.cross

if __name__ == '__main__':
    suite.main()
