"""N1.2 independent JPEG pixels, precise failure evidence and dual-engine Batch parity."""
from collections import Counter
import json
import re

from N11IndexedBmp import BAD, FULL, LATER, LIMIT, PARTIAL, digest, sha
from N11Raster import RasterSuite
from N12JpegFixtures import cases


def verify_pixels(out, samples, extension, counts):
    fixtures = out / 'fixtures'
    records = [json.loads(line) for line in (out / 'results.jsonl').read_text().splitlines()]
    assert sorted(row['name'] for row in records) == sorted(samples)
    assert {p.stem for p in fixtures.glob('*.' + extension)} == set(samples)
    assert {p.stem for p in fixtures.glob('*.bgra')} == {k for k, c in samples.items() if c.outcome == FULL}
    assert Counter(c.outcome for c in samples.values()) == counts
    captures, results = {}, {}
    for row in records:
        name, r = row['name'], row['result']
        c = samples[name]
        results[name] = r
        assert (fixtures / (name + '.' + extension)).read_bytes() == c.data, name
        assert r['format'] == 'JPEG' and r['supplied_bytes'] == len(c.data), name
        assert (r['status'], r['reason']) == c.outcome and r['decode_attempted'] == c.attempted, (name, r)
        if c.outcome != PARTIAL:
            assert r['diagnostic'] == c.diagnostic, (name, r)
        assert not r['poster_present'] and not r['poster_decoded']
        assert r['unexamined_trailing_bytes'] == bool(c.suffix) and r['untraversed_image_graph'] == c.mpf
        assert r['decoded_frames'] == r['composited_frames'] == int(bool(c.pixels)), name
        assert r['decoded_pixel_bytes'] == r['composited_pixel_bytes'] == len(c.pixels), name
        if c.attempted:
            assert r['container_extent_known'] and r['inspection'] == 'FRAMING' and r['expected_frames'] == 1
            assert r['container_bytes'] == len(c.data)-c.suffix and r['frame_count_known'] != c.mpf
        prefixes = len(c.data) if len(c.data) <= 2048 else 1
        assert row['prefixes'] == (prefixes if c.outcome == FULL else 0)
        if not c.pixels:
            assert r['rectangle_digest'] == r['canvas_digest'] == 14695981039346656037
            continue
        w, h = c.size
        assert (r['width'], r['height']) == c.size and len(c.pixels) == w*h*4
        assert r['rectangle_digest'] == r['canvas_digest'] == digest(w, h, c.pixels), name
        if c.outcome == FULL:
            raw = (fixtures / (name + '.bgra')).read_bytes()
            assert raw == c.pixels, (name, 'pixel difference', sha(raw), sha(c.pixels))
            captures[name] = sha(raw)
    return records, captures, results


def verify(out, samples):
    # Preserve every Baseline observation from run 52525478843.
    assert sha((out / 'results.jsonl').read_bytes()) == (
        'f0867e720d227e1377db8065c196f0608ed45223da6270554844f3ee44853b24')
    records, captures, results = verify_pixels(out, samples, 'jpeg',
        {FULL: 278, BAD: 55, LATER: 5, LIMIT: 2, PARTIAL: 3})

    for i in range(1, 64):
        assert f'ac-{i:02}--257' in captures and f'ac-{i:02}-259' in captures
    for label in ('444', '422', '420', '440', '411', '410'):
        for layout in ('one', 'pair', 'three'):
            for restart in (0, 1, 3):
                assert captures[f'scans-{label}-{layout}-{restart}'] == captures[f'scans-{label}-one-0']
    for marker in range(208, 216):
        assert bytes([255, marker]) in samples['scans-420-one-1'].data
    assert any(b'\xff\0' in c.data for c in samples.values() if c.outcome == FULL and not c.batch)
    prefixes = sum(row['prefixes'] for row in records)
    pixels = sum(len(c.pixels)//4 for c in samples.values() if c.outcome == FULL)
    libjpeg = sum(len(c.pixels)//4 for c in samples.values() if c.batch)
    assert (prefixes, pixels, libjpeg) == (172357, 546690, 113152)
    return {'cases': len(records), 'prefixes': prefixes, 'exact_pixels': pixels,
            'libjpeg_pixels': libjpeg, 'coefficient_pixels': pixels - libjpeg,
            'status_counts': dict(Counter(r['status'] for r in results.values())),
            'captures': captures, 'inputs': {k: sha(c.data) for k, c in samples.items()}}, results


def other_stream(key, samples):
    # Pair two different encodings of the same image.
    # Distinct source bytes disambiguate both offsets for each engine.
    return samples[key[:-1] + str(1-int(key[-1]))].data


class JpegSuite(RasterSuite):
    def verify_batch(self, observations, samples, results, out):
        import NativeApplicationValidation as validation
        from P12HistoricalBaseline import input_manifest
        from P34NativeForensic import PIN
        batch = {k: c for k, c in samples.items() if c.batch}
        assert len(batch) == 8 and Counter(c.outcome for c in batch.values()) == self.batch_counts
        assert observations['reference_pin'] == PIN
        bmp = json.loads((out.parent / 'batch.json').read_text())
        for key in ('candidate_exe', 'gui', 'reference_pin', 'reference_exe'):
            assert observations[key] == bmp[key]

        expected = Counter()
        for k, c in batch.items():
            other = self.second(k, samples)
            assert c.data != other and min(len(c.data), len(other)) >= 2048
            assert (out / 'inputs' / (k + '.bin')).read_bytes() == b'PREFIX' + c.data + b'GAP' + other
            for offset, raw in ((6, c.data), (9 + len(c.data), other)):
                for engine in ('modern-jpeg', 'legacy-jpeg'):
                    expected[(k + '.bin', (offset,), engine, len(raw), sha(raw))] += 1
        for mode in ('repair', 'extract'):
            ref, actual = (observations[mode][role] for role in validation.ROLES)
            validation.equal_outputs(ref, actual)
            for role in validation.ROLES:
                folder = out / mode / role / 'logs'
                assert input_manifest(folder) == observations[mode][role]['logs']
                for key, case in batch.items():
                    log = (folder / (key + '.bin_report.txt')).read_text(encoding='utf-8-sig')
                    spans = re.findall(r'^EOI_FOUND_NOT_PIXEL_VERIFIED start=(\d+) end=(\d+) bytes=(\d+)', log, re.M)
                    a, b = len(case.data), len(self.second(key, samples))
                    assert [tuple(map(int, s)) for s in spans] == [(6, 6+a, a), (9+a, 9+a+b, b)], (key, spans)
            assert len(actual['logs']) == 8
            assert Counter(map(validation.batch.manifest_key, actual['files'])) == expected
            assert len({f['export_path'] for f in actual['files']}) == 32
            assert 'Batch summary counts: files 8, modern JPEG 16, legacy JPEG 16, repaired 0' in actual['summary']
            # JPEG integrity and repair still use the original verifier.
            assert not actual['events'] and not any(actual['statistics'].values())
            integrity = [s for s in actual['summary'] if s.startswith('JPEG Integrity Analysis:')]
            assert integrity == (['JPEG Integrity Analysis: checked 32, decoder OK 32, review 0']
                                 if mode == 'repair' else [])


suite = JpegSuite('jpeg', 'bgra', cases, verify, {FULL: 8}, stage='N1.2', second=other_stream)
run, cross = suite.run, suite.cross

if __name__ == '__main__':
    suite.main()
