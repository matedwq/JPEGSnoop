"""N1.1 GIF file validation, per-frame byte oracle and native Batch parity."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import struct
import subprocess

from N11GifFixtures import BAD, FULL, LATER, LIMIT, PARTIAL, REJECT, cases
from N11IndexedBmp import context, save, sha, windows

if not __debug__:
    raise RuntimeError('Assertions required')


def digest(rasters):
    value = 14695981039346656037
    for width, height, pixels in rasters:
        for byte in struct.pack('<II', width, height) + pixels:
            value = ((value ^ byte) * 1099511628211) % (1 << 64)
    return value


def verify(out, samples):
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


def verify_batch(observations, samples, results, out):
    import NativeApplicationValidation as validation
    from P12HistoricalBaseline import input_manifest
    from P34NativeForensic import PIN
    batch = {k: c for k, c in samples.items() if c.batch}
    assert Counter(c.outcome for c in batch.values()) == {FULL: 21, BAD: 9, LATER: 4, REJECT: 3, LIMIT: 1}
    assert observations['reference_pin'] == PIN
    bmp = json.loads((out.parent / 'batch.json').read_text())
    for key in ('candidate_exe', 'gui', 'reference_pin', 'reference_exe'):
        assert observations[key] == bmp[key]
    expected = Counter()
    for k, c in batch.items():
        assert len(c.data) >= 2048
        assert (out / 'inputs' / (k + '.bin')).read_bytes() == b'PREFIX' + c.data + b'GAP' + c.data
        expected[(k + '.bin', (6, 9 + len(c.data)), 'GIF', len(c.data), sha(c.data))] = 2
    for mode in ('repair', 'extract'):
        ref, actual = (observations[mode][role] for role in validation.ROLES)
        validation.equal_outputs(ref, actual)
        for role in validation.ROLES:
            assert input_manifest(out / mode / role / 'logs') == observations[mode][role]['logs']
        assert len(actual['logs']) == len(batch)
        assert Counter(map(validation.batch.manifest_key, actual['files'])) == expected
        exports = {f['export_path'].replace('\\', '/'): f['source_id'][:-4] for f in actual['files']}
        assert len(exports) == 76
        stats, events = actual['statistics'], actual['events']
        if mode == 'extract':
            assert not events and not any(stats.values())
            continue
        assert stats['requests'] == stats['admitted'] == len(events) == 76
        assert stats['complete'] == 42 and stats['failed'] == 18 and stats['partial'] == 0
        assert stats['unavailable'] == 16 and stats['fallbacks'] == 34
        assert stats['input_bytes'] == sum(len(c.data) * 2 for c in batch.values())
        assert stats['maximum_native'] == 1
        assert sorted(e['output'] for e in events) == sorted(exports)
        for event in events:
            assert event['admitted'] and event['family'] == validation.FAMILIES['gif']
            assert event['native'] == results[exports[event['output']]], event


def run(build, lane, out):
    assert (lane == 'portable') == (os.name != 'nt')
    samples = cases()
    probe = build / ('N11GifTest.exe' if os.name == 'nt' else 'N11GifTest')
    root = out / 'fixtures'
    root.mkdir(parents=True)
    for name, case in samples.items():
        (root / (name + '.gif')).write_bytes(case.data)
    subprocess.run([probe, root], check=True, timeout=90)
    summary, results = verify(out, samples)
    print(lane, {k: v for k, v in summary.items() if k not in ('inputs', 'captures')}, flush=True)
    if os.name == 'nt':
        from P34NativeForensic import PIN, info
        # Reuse exactly the frozen executable already built for BMP on this lane.
        reference = build.parent / '_reference/LegacyForensic.exe'
        baseline = reference, {'pin': PIN, 'exe': info(reference)}
        observations = windows(build, lane, out, samples, baseline=baseline)
        save(out / 'batch.json', observations)
        verify_batch(observations, samples, results, out)
        print(lane, 'GIF Batch verified', observations['repair']['candidate']['statistics'], flush=True)
    save(out / 'report.json', {'context': context(), 'lane': lane, 'probe_sha256': sha(probe.read_bytes()),
                               'summary': summary, 'status': 'PASS'})


def cross(root):
    samples = cases()
    identity = context()
    evidence = {'context': identity, 'lanes': {}}
    canonical = root / 'n11-portable/gif'
    batch_files = {}
    for lane in ('portable', 'x64', 'ARM64'):
        out = root / ('n11-' + lane) / 'gif'
        report = json.loads((out / 'report.json').read_text())
        assert report['status'] == 'PASS' and report['context'] == identity and report['lane'] == lane
        summary, results = verify(out, samples)
        assert report['summary'] == summary
        assert (out / 'results.jsonl').read_bytes() == (canonical / 'results.jsonl').read_bytes()
        for path in (out / 'fixtures').glob('*.frames'):
            assert path.read_bytes() == (canonical / 'fixtures' / path.name).read_bytes(), path
        evidence['lanes'][lane] = {'probe_sha256': report['probe_sha256'], 'cases': len(results)}
        if lane == 'portable':
            continue
        observations = json.loads((out / 'batch.json').read_text())
        verify_batch(observations, samples, results, out)
        assert observations['gui']['architecture'] == observations['candidate_exe']['architecture'] == lane
        evidence['lanes'][lane].update(gui=observations['gui'], batch=observations['repair']['candidate']['statistics'])
        for mode in ('repair', 'extract'):
            outputs = sorted(observations[mode]['candidate']['files'], key=lambda f: f['export_path'])
            assert batch_files.setdefault(mode, outputs) == outputs
    evidence.update(status='PASS', summary=summary, exports_per_mode=len(batch_files['repair']))
    save(root / 'gif-cross.json', evidence)
    print('N1.1 GIF replay PASS', summary['checked_frames'], 'frames,', evidence['exports_per_mode'], 'exports per mode')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    execute = sub.add_parser('run')
    execute.add_argument('--build', type=Path, required=True)
    execute.add_argument('--lane', choices=['portable', 'x64', 'ARM64'], required=True)
    execute.add_argument('--out', type=Path, required=True)
    replay = sub.add_parser('cross')
    replay.add_argument('folder', type=Path)
    args = parser.parse_args()
    if args.action == 'run':
        run(args.build.resolve(), args.lane, args.out.resolve())
    else:
        cross(args.folder.resolve())
