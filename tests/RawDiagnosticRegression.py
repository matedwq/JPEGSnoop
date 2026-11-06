"""Verify a live, bounded journal and unchanged original/repair recovery."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from RawRangeBudgetRegression import invoke, small_cases
from RawBoundedTraversalRegression import require_preserved, semantic_cases


def rows(directory):
    paths = sorted(directory.glob('*.jsonl'))
    assert len(paths) == 2, paths
    records = []
    for path in paths:
        data = path.read_bytes()
        assert data.endswith(b'\n'), ('Unflushed/partial JSON line', path)
        part = [json.loads(line) for line in data.decode('utf-8').splitlines()]
        assert part[0]['event'] == 'header' and part[1]['event'] == 'part', path
        assert len(data) <= part[0]['part_limit_bytes'], path
        assert part[0]['min_bytes'] == 2048 and part[0]['max_bytes'] == 200 * 1024 * 1024
        records += part
    return paths, records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('journal_smoke', type=Path)
    parser.add_argument('--baseline-cli', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    candidate, smoke = args.candidate.resolve(), args.journal_smoke.resolve()
    baseline = args.baseline_cli.resolve() if args.baseline_cli else None
    results = []
    with tempfile.TemporaryDirectory(prefix='raw_diagnostic_') as temp:
        root = Path(temp)
        chosen = ['steady_half_full_queue', 'overlap_subarray_next_repair',
                  'big_valid_fanout', 'big_high_entries']
        fixtures = [(name, data) for name, data, _ in semantic_cases()
                    if name in chosen]
        fixtures += [(name, data) for name, data, _, _, _, _ in small_cases()
                     if name in ('zero_offset_not_array_extent', 'zero_offset_historical_array_fallback')]
        assert len(fixtures) >= 4, len(fixtures)
        for name, data in fixtures:
            source = root / (name + '.bin'); source.write_bytes(data)
            before = hashlib.sha256(data).hexdigest()
            for repair in (False, True):
                label = name + ('_repair' if repair else '_raw')
                old = invoke(baseline, source, root / (label + '_old'), 200 * 1024 * 1024,
                             repair=repair) if baseline else None
                newdir = root / (label + '_new')
                new = invoke(candidate, source, newdir, 200 * 1024 * 1024, repair=repair)
                if old:
                    require_preserved(old, new, strict_metadata=True)
                _, records = rows(newdir)
                headers = [r for r in records if r['event'] == 'header']
                assert all(r['input_bytes'] == len(data) and r['repair'] == repair for r in headers)
                ends = [r for r in records if r['event'] == 'carve-end']
                assert len(ends) == 1 and ends[0]['exported_files'] == len(new['records']), ends
                assert ends[0]['source_read_calls'] > 0 and ends[0]['source_read_bytes'] > 0, ends
                for record in records:
                    if record.get('entry_hex') and record.get('tiff_magic'):
                        raw = bytes.fromhex(record['entry_hex'])
                        at = record['entry_abs']
                        assert data[at:at + len(raw)] == raw, record
                        endian = 'little' if record['little_endian'] else 'big'
                        assert int.from_bytes(raw[:2], endian) == record['tag'], record
                        assert int.from_bytes(raw[2:4], endian) == record['value_type'], record
                assert hashlib.sha256(source.read_bytes()).hexdigest() == before
                indexed_dir = root / (label + '_index')
                indexed = invoke(candidate, source, indexed_dir, 200 * 1024 * 1024,
                                 repair=repair, indexed=True)
                require_preserved(new, indexed, strict_metadata=True)
                rows(indexed_dir)
                results.append({'case': label, 'status': 'PASS', 'originals': len(new['records']),
                                'repairs': len(new['repairs']), 'frozen_b4_compared': bool(old)})
        # A failed diagnostic open must not affect the actual parser/exports.
        source = root / 'failure_source.bin'; source.write_bytes(next(data for name, data in fixtures if name == 'overlap_subarray_next_repair'))
        good = invoke(candidate, source, root / 'good', 200 * 1024 * 1024, repair=True)
        assert good['repairs'], 'Failure-isolation fixture must retain a repaired copy'
        for mode in (0, 2):
            dest = root / ('unavailable_' + str(mode))
            dest.mkdir()
            completed = subprocess.run([str(candidate), str(source), str(dest),
                'NEF,CR2,ARW,RAF,ORF,RW2,PEF,SRW,CR3', '1', '0',
                str(200 * 1024 * 1024), '2048', str(mode)],
                capture_output=True, text=True, timeout=45)
            assert completed.returncode == 0, completed.stderr
            assert not list(dest.rglob('*.jsonl'))
            expected = sorted((p.suffix, p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest())
                              for p in (root / 'good').rglob('*') if p.is_file() and p.suffix not in ('.txt', '.jsonl'))
            actual = sorted((p.suffix, p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest())
                            for p in dest.rglob('*') if p.is_file() and p.suffix not in ('.txt', '.jsonl'))
            assert expected == actual, (mode, expected, actual)
        results.append({'case': 'diagnostic_disabled_or_unwritable_preserves_exports', 'status': 'PASS'})
        # Repeated rotations stay bounded, keep the newest entries and never
        # overwrite an earlier run, even when the desired filename is identical.
        rotation = root / 'rotation'
        subprocess.run([str(smoke), str(rotation)], check=True, timeout=30)
        paths, records = rows(rotation)
        assert sum(p.stat().st_size for p in paths) <= 16384
        assert max(r['generation'] for r in records if r['event'] == 'part') > 1
        assert max(r['array_index'] for r in records if r['event'] == 'progress') == 199
        assert any(r['event'] == 'raw-stage-end' for r in records)
        assert all(r['source'] == 'D:\\quoted"\nsource.sys' for r in records if r['event'] == 'header')
        original = {p: p.read_bytes() for p in paths}
        subprocess.run([str(smoke), str(rotation)], check=True, timeout=30)
        assert len(list(rotation.glob('*.jsonl'))) == 4
        assert all(p.read_bytes() == data for p, data in original.items())
        results.append({'case': 'bounded_rotation_valid_json_and_no_overwrite', 'status': 'PASS'})
        live = root / 'live'
        child = subprocess.Popen([str(smoke), str(live), 'live'], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            assert child.stdout.readline().strip() == 'READY'
            _, records = rows(live)
            assert any(r['event'] == 'progress' for r in records)
            assert not any(r['event'] == 'carve-end' for r in records)
            child.communicate('exit\n', timeout=10)
            assert child.returncode == 0
            rows(live)
        finally:
            if child.poll() is None: child.kill(); child.communicate()
        results.append({'case': 'live_flushed_journal_survives_exit_without_destructors', 'status': 'PASS'})
    report = {'status': 'PASS', 'cases': results, 'scope': 'actual RAW parser with live journal; '
              'source bytes/originals/repairs, failed-open isolation, bounded rotation and interrupted-run persistence',
              'frozen_b4_compared': bool(baseline)}
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('RAW diagnostic journal:', len(results), 'cases PASS')


if __name__ == '__main__':
    main()
