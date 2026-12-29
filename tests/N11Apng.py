"""N1.1 APNG. Compare every returned rectangle, timing field and displayed pixel."""
from collections import Counter
from io import BytesIO
from itertools import product
import json
import struct
from PIL import Image

from N11ApngFixtures import BAD, FULL, LATER, LIMIT, PARTIAL, REJECT, cases, displayed
from N11Gif import digest
from N11IndexedBmp import sha
from N11Raster import RasterSuite


def check_capture(name, case, result, raw):
    size = case.size
    expected = bytearray()
    rectangles, canvases = [], []
    if case.poster or case.frames:
        expected += struct.pack('<4I', *size, case.plays, case.separate)
    if case.poster:
        expected += case.poster
        rectangles.append((*size, case.poster))
    for index, (frame, canvas) in enumerate(zip(case.frames, displayed(case), strict=True)):
        disposal = 1 if index == 0 and frame.dispose == 2 else frame.dispose
        expected += struct.pack('<8I', frame.x, frame.y, *frame.image.size, frame.num, frame.den or 100,
                                disposal, frame.blend)
        expected += frame.image.pixels
        expected += canvas
        rectangles.append((*frame.image.size, frame.image.pixels))
        canvases.append((*size, canvas))
    assert raw == expected, (name, 'poster, frame metadata, rectangle or canvas')
    assert result['rectangle_digest'] == digest(rectangles) and result['canvas_digest'] == digest(canvases), name
    if name.startswith('pillow-'):
        with Image.open(BytesIO(case.data)) as image:
            assert image.info['loop'] == case.plays and image.n_frames == len(canvases) + int(case.separate)
            assert image.info.get('default_image', False) == case.separate
            if case.separate:
                assert image.convert('RGBA').tobytes('raw', 'BGRA') == case.poster
            for i, (frame, (_, _, canvas)) in enumerate(zip(case.frames, canvases, strict=True)):
                image.seek(i + int(case.separate))
                assert image.info['duration'] == frame.num * 1000 / frame.den
                assert (image.info['disposal'], image.info['blend']) == (frame.dispose, frame.blend)
                assert image.convert('RGBA').tobytes('raw', 'BGRA') == canvas, (name, i)


def verify(out, samples):
    # Keep every observation from the completed APNG run 52494871698.
    assert sha((out / 'results.jsonl').read_bytes()) == (
        '677dd74db1f9e1fcfcbe3ae8e6588c5e2be812bbef5bb459fe788e1448ef0789')
    fixtures = out / 'fixtures'
    records = [json.loads(line) for line in (out / 'results.jsonl').read_text().splitlines()]
    assert sorted(row['name'] for row in records) == sorted(samples)
    assert {p.stem for p in fixtures.glob('*.apng')} == set(samples)
    assert {p.stem for p in fixtures.glob('*.frames')} == {k for k, c in samples.items() if c.declared}
    assert Counter(c.outcome for c in samples.values()) == {
        FULL: 229, BAD: 84, REJECT: 44, LIMIT: 6, LATER: 1, PARTIAL: 6}
    hashes, results = {}, {}
    for row in records:
        name, r = row['name'], row['result']
        results[name] = r
        c = samples[name]
        assert (fixtures / (name + '.apng')).read_bytes() == c.data, name
        assert r['format'] == c.format and r['supplied_bytes'] == len(c.data), name
        assert (r['status'], r['reason']) == c.outcome, (name, r)
        assert row['fallback_calls'] == int(c.outcome != FULL), name
        assert r['decode_attempted'] == bool(c.declared), name
        assert r['poster_decoded'] == bool(c.poster) and not r['untraversed_image_graph'], name
        assert r['decoded_frames'] == r['composited_frames'] == len(c.frames), name
        assert r['decoded_pixel_bytes'] == len(c.poster) + sum(len(f.image.pixels) for f in c.frames), name
        assert r['composited_pixel_bytes'] == len(c.frames) * 4 * c.size[0] * c.size[1], name
        prefixes = len(c.data) if len(c.data) <= 4096 else 1
        assert row['prefixes'] == (prefixes if c.outcome == FULL else 0), name
        if not c.declared:
            assert r['rectangle_digest'] == r['canvas_digest'] == digest([]), name
            continue
        assert r['frame_count_known'] and r['container_extent_known'] and r['inspection'] == 'FRAMING'
        assert r['container_bytes'] == len(c.data) - c.suffix and r['unexamined_trailing_bytes'] == bool(c.suffix)
        assert r['expected_frames'] == c.declared and (r['width'], r['height']) == c.size
        assert r['poster_present'] == c.separate
        assert (len(c.frames) == c.declared) == (c.outcome in (FULL, PARTIAL))
        if c.outcome == BAD:
            assert r['diagnostic'] == ('PNG sample outside palette' if name.endswith('-index') else
                                        'invalid PNG scanline filter'), name
        raw = (fixtures / (name + '.frames')).read_bytes()
        check_capture(name, c, r, raw)
        hashes[name] = sha(raw)
    good = [c for c in samples.values() if c.outcome == FULL]
    layouts = {(c.data[25], c.data[24], c.data[28], c.separate) for c in good}
    assert len(layouts) == 15 * 2 * 2 and all(c.data[28] in (0, 1) for c in good)
    assert {c.plays for c in good} == {0, 1, 2, 3, 4, 0x7fffffff}
    assert sum(k.startswith('pillow-') for k in samples) == 12
    for values in product(range(2), range(3), range(2), range(3), range(2)):
        assert samples['ops-' + '-'.join(map(str, values))].outcome == FULL
    assert sum(k.startswith('ops-invalid-') and c.outcome == BAD for k, c in samples.items()) == 4
    assert len(samples['alpha-pairs'].frames[1].image.pixels) == 256 * 256 * 4
    summary = {'cases': len(records), 'prefixes': sum(row['prefixes'] for row in records),
               'complete_frames': sum(len(c.frames) for c in good),
               'complete_posters': sum(c.separate for c in good),
               'complete_adam7': sum(c.data[28] for c in good),
               'checked_frames': sum(len(c.frames) for c in samples.values()),
               'checked_posters': sum(bool(c.poster) for c in samples.values()),
               'late_failures': sum(bool(c.frames) and c.outcome in (BAD, REJECT) for c in samples.values()),
               'status_counts': dict(Counter(r['status'] for r in results.values())),
               'inputs': {k: sha(c.data) for k, c in samples.items()}, 'captures': hashes}
    assert summary['prefixes'] == 363934 and summary['checked_frames'] == 1340
    assert summary['complete_frames'] == 1196 and summary['late_failures'] == 54
    return summary, results


suite = RasterSuite('apng', 'frames', cases, verify, {FULL: 67, BAD: 15, REJECT: 2, LATER: 1})
run, cross = suite.run, suite.cross

if __name__ == '__main__':
    suite.main()
