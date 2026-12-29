"""N1.1 static PNG. Compare complete native BGRA rasters, file-service
evidence and the frozen Batch outputs on each architecture.
"""
from collections import Counter
import json

from N11IndexedBmp import digest, sha
from N11PngFixtures import BAD, FULL, LATER, LIMIT, PARTIAL, REJECT, cases, oracle
from N11Raster import RasterSuite


def verify(out, samples):
    # Preserve every observation of the accepted static PNG run 52463419563.
    assert sha((out / 'results.jsonl').read_bytes()) == (
        '4790a72bc413a299ea6ccf3a12fec50225b3e2717b3a313b4057418646bfaab5')
    fixtures = out / 'fixtures'
    records = [json.loads(line) for line in (out / 'results.jsonl').read_text().splitlines()]
    assert sorted(row['name'] for row in records) == sorted(samples)
    assert {p.stem for p in fixtures.glob('*.png')} == set(samples)
    assert {p.stem for p in fixtures.glob('*.bgra')} == {k for k, c in samples.items() if c.pixels}
    assert Counter(c.outcome for c in samples.values()) == {
        FULL: 738, BAD: 155, LIMIT: 4, LATER: 1, REJECT: 15, PARTIAL: 3}
    captures, results = {}, {}
    layouts = Counter()
    for row in records:
        name, r = row['name'], row['result']
        c = samples[name]
        results[name] = r
        assert (fixtures / (name + '.png')).read_bytes() == c.data, name
        assert r['format'] == 'PNG' and r['supplied_bytes'] == len(c.data), name
        assert (r['status'], r['reason']) == c.outcome, (name, r)
        assert r['decode_attempted'] == c.attempted and row['fallback_calls'] == int(c.outcome != FULL), name
        reason = c.library or ('STRUCTURE_REQUESTED' if c.attempted else c.outcome[1])
        assert row['library_preflight'] == reason, (name, row)
        assert not (r['poster_present'] or r['poster_decoded'] or r['untraversed_image_graph'])
        assert r['decoded_frames'] == r['composited_frames'] == int(bool(c.pixels))
        assert r['decoded_pixel_bytes'] == r['composited_pixel_bytes'] == len(c.pixels)
        assert r['unexamined_trailing_bytes'] == bool(c.suffix)
        prefixes = len(c.data) if len(c.data) <= 2048 else 1
        assert row['prefixes'] == (prefixes if c.outcome == FULL else 0), name
        if c.attempted:
            assert r['inspection'] == 'FRAMING' and r['container_extent_known']
            assert r['frame_count_known'] and r['expected_frames'] == 1
            assert r['container_bytes'] == len(c.data) - c.suffix and (r['width'], r['height']) == c.size
        if not c.pixels:
            assert r['rectangle_digest'] == r['canvas_digest'] == 14695981039346656037
            if c.attempted and c.outcome == BAD:
                assert r['diagnostic'] == ('invalid PNG scanline filter' if 'filter' in name else
                                           'PNG sample outside palette'), name
            continue
        w, h = c.size
        actual = (fixtures / (name + '.bgra')).read_bytes()
        assert len(actual) == w * h * 4 and actual == c.pixels, name
        assert r['rectangle_digest'] == r['canvas_digest'] == digest(w, h, c.pixels), name
        captures[name] = sha(actual)
        if c.outcome == FULL:
            oracle(c)
            layouts[c.data[25], c.data[24], c.data[28]] += 1
    # All legal (color type, depth) pairs must have each filter in each
    # interlace mode, even if the corpus generator changes.
    expected = {(0, 1), (0, 2), (0, 4), (0, 8), (0, 16), (2, 8), (2, 16),
                (3, 1), (3, 2), (3, 4), (3, 8), (4, 8), (4, 16), (6, 8), (6, 16)}
    assert set(layouts) == {(color, d, adam) for color, d in expected for adam in range(2)}
    for color, d, adam in layouts:
        for f in range(6):
            for t in range(2 if color in (0, 2, 3) else 1):
                assert f'color-{color}-{d:02}-{adam}-{f}-{t}' in captures
    adam7 = sum(n for (_, _, a), n in layouts.items() if a)
    prefixes = sum(row['prefixes'] for row in records)
    assert adam7 == 572 and prefixes == 233919
    return {'cases': len(records), 'prefixes': prefixes, 'adam7': adam7, 'layouts': len(layouts),
            'full_bgra_bytes': sum(len(c.pixels) for c in samples.values() if c.outcome == FULL),
            'status_counts': dict(Counter(r['status'] for r in results.values())),
            'captures': captures, 'inputs': {k: sha(c.data) for k, c in samples.items()}}, results


suite = RasterSuite('png', 'bgra', cases, verify, {FULL: 54, BAD: 12, REJECT: 2, LATER: 1})
run, cross = suite.run, suite.cross

if __name__ == '__main__':
    suite.main()
