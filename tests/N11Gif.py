"""N1.1 GIF file validation, per-frame byte oracle and native Batch parity."""
from collections import Counter
import json
import struct

from N11GifFixtures import BAD, FULL, LATER, LIMIT, PARTIAL, REJECT, cases
from N11IndexedBmp import sha
from N11Raster import RasterSuite

if not __debug__:
    raise RuntimeError('Assertions required')


def digest(rasters):
    value = 14695981039346656037
    for width, height, pixels in rasters:
        for byte in struct.pack('<II', width, height) + pixels:
            value = ((value ^ byte) * 1099511628211) % (1 << 64)
    return value


def verify(out, samples):
    # Preserve all observations from the accepted GIF run 52346825466.
    assert sha((out / 'results.jsonl').read_bytes()) == (
        '10d426b74b4882d4a44bfcc0a63cb3a3630ad5672ade6a709003b711a14f8e39')
    fixtures = out / 'fixtures'
    records = [json.loads(line) for line in (out / 'results.jsonl').read_text().splitlines()]
    assert sorted(row['name'] for row in records) == sorted(samples)
    assert {f.stem for f in fixtures.glob('*.gif')} == set(samples)
    assert {f.stem for f in fixtures.glob('*.frames')} == {k for k, c in samples.items() if c.declared}
    assert Counter(c.outcome for c in samples.values()) == {
        FULL: 238, BAD: 33, LATER: 12, LIMIT: 4, REJECT: 16, PARTIAL: 2}
    hashes = {}
    by_name = {}
    for row in records:
        name, r = row['name'], row['result']
        by_name[name] = r
        case = samples[name]
        assert (fixtures / (name + '.gif')).read_bytes() == case.data, name
        assert r['format'] == 'GIF' and r['supplied_bytes'] == len(case.data), name
        assert (r['status'], r['reason']) == case.outcome, (name, r)
        assert row['fallback_calls'] == int(case.outcome != FULL), name
        prefixes = len(case.data) if len(case.data) <= 2048 else 1
        assert row['prefixes'] == (prefixes if case.outcome == FULL else 0), name
        assert r['decode_attempted'] == bool(case.declared), name
        assert not (r['poster_present'] or r['poster_decoded'] or r['untraversed_image_graph'])
        assert r['decoded_frames'] == r['composited_frames'] == len(case.frames), name
        assert r['decoded_pixel_bytes'] == sum(len(f.pixels) for f in case.frames)
        assert r['composited_pixel_bytes'] == sum(len(f.canvas) for f in case.frames)
        assert r['rectangle_digest'] == digest((f.width, f.height, f.pixels) for f in case.frames), name
        assert r['canvas_digest'] == digest((*case.size, f.canvas) for f in case.frames), name
        if not case.declared:
            continue
        assert r['inspection'] == 'FRAMING' and r['frame_count_known'] and r['container_extent_known']
        assert (r['width'], r['height']) == case.size and r['expected_frames'] == case.declared
        assert r['container_bytes'] == len(case.data) - case.trailing
        assert r['unexamined_trailing_bytes'] == bool(case.trailing)
        assert (case.declared == len(case.frames)) == (case.outcome in (FULL, PARTIAL))
        raw = (fixtures / (name + '.frames')).read_bytes()
        offset = 0
        for i, frame in enumerate(case.frames):
            for field in ('header', 'pixels', 'canvas'):
                expected = getattr(frame, field)
                assert raw[offset:offset + len(expected)] == expected, (name, i, field)
                offset += len(expected)
        assert offset == len(raw), (name, 'unexpected frame data')
        hashes[name] = sha(raw)
    prefixes = sum(row['prefixes'] for row in records)
    assert prefixes == 42505
    summary = {'cases': len(records), 'prefixes': prefixes,
               'complete_animations': sum(c.declared > 1 and c.outcome == FULL for c in samples.values()),
               'complete_frames': sum(len(c.frames) for c in samples.values() if c.outcome == FULL),
               'checked_frames': sum(len(c.frames) for c in samples.values()),
               'status_counts': dict(Counter(r['status'] for r in by_name.values())),
               'inputs': {k: sha(c.data) for k, c in samples.items()}, 'captures': hashes}
    return summary, by_name


suite = RasterSuite('gif', 'frames', cases, verify, {FULL: 21, BAD: 9, LATER: 4, REJECT: 3, LIMIT: 1})
run, cross = suite.run, suite.cross

if __name__ == '__main__':
    suite.main()
