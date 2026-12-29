"""Run file-service probes and compare native Batch with the frozen product."""
import argparse
from collections import Counter
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
from typing import Callable

from N11IndexedBmp import context, save, sha, windows

if not __debug__:
    raise RuntimeError('Assertions required')


@dataclass(frozen=True)
class RasterSuite:
    family: str
    capture: str
    cases: Callable
    verify: Callable
    batch_counts: dict
    stage: str = 'N1.1'
    second: Callable | None = None
    driver: str = ''

    def verify_batch(self, observations, samples, results, out):
        import NativeApplicationValidation as validation
        from P12HistoricalBaseline import input_manifest
        from P34NativeForensic import PIN
        batch = {k: c for k, c in samples.items() if c.batch}
        assert Counter(c.outcome for c in batch.values()) == self.batch_counts
        counts = Counter()
        for (status, _), n in self.batch_counts.items():
            counts[status] += 2 * n
        total = sum(counts.values())
        assert observations['reference_pin'] == PIN
        bmp = json.loads((out.parent / 'batch.json').read_text())
        for key in ('candidate_exe', 'gui', 'reference_pin', 'reference_exe'):
            assert observations[key] == bmp[key]
        expected = Counter()
        # Both PNG routes share an export directory and a validation family.
        # APNG is identified separately by the export name, counts and native format.
        route = 'png' if self.family == 'apng' else self.family
        for k, c in batch.items():
            assert len(c.data) >= 2048
            assert (out / 'inputs' / (k + '.bin')).read_bytes() == b'PREFIX' + c.data + b'GAP' + c.data
            expected[(k + '.bin', (6, 9 + len(c.data)), route.upper(), len(c.data), sha(c.data))] = 2
        for mode in ('repair', 'extract'):
            ref, actual = (observations[mode][role] for role in validation.ROLES)
            validation.equal_outputs(ref, actual)
            for role in validation.ROLES:
                assert input_manifest(out / mode / role / 'logs') == observations[mode][role]['logs']
            assert len(actual['logs']) == len(batch)
            assert Counter(map(validation.batch.manifest_key, actual['files'])) == expected
            exports = {f['export_path'].replace('\\', '/'): f['source_id'][:-4] for f in actual['files']}
            assert len(exports) == total
            if self.family == 'apng':
                assert all('.bin.apng.export.' in path and path.endswith('.png') for path in exports)
                checked = total if mode == 'repair' else 0
                assert f'PNG/APNG: PNG 0, APNG {total}, deep checked {checked}, repaired copies 0' in actual['summary']
            stats, events = actual['statistics'], actual['events']
            if mode == 'extract':
                assert not events and not any(stats.values())
                continue
            assert stats['requests'] == stats['admitted'] == len(events) == total
            assert stats['complete'] == counts['FULL_DECODE'] and stats['failed'] == counts['DECODE_FAILED']
            assert stats['partial'] == counts['STRUCTURE_ONLY'] and stats['unavailable'] == counts['CODEC_UNAVAILABLE']
            assert stats['fallbacks'] == total - counts['FULL_DECODE']
            assert stats['input_bytes'] == sum(len(c.data) * 2 for c in batch.values())
            assert stats['maximum_native'] == 1
            assert sorted(e['output'] for e in events) == sorted(exports)
            for event in events:
                assert event['admitted'] and event['family'] == validation.FAMILIES[route]
                assert event['native'] == results[exports[event['output']]], event

    def run(self, build, lane, out):
        assert (lane == 'portable') == (os.name != 'nt')
        samples = self.cases()
        name = self.driver or self.stage.replace('.', '') + self.family.title() + 'Test'
        probe = build / (name + ('.exe' if os.name == 'nt' else ''))
        root = out / 'fixtures'
        root.mkdir(parents=True)
        for name, case in samples.items():
            (root / (name + '.' + self.family)).write_bytes(case.data)
        subprocess.run([probe, root], check=True, timeout=90)
        summary, results = self.verify(out, samples)
        print(lane, {k: v for k, v in summary.items() if k not in ('inputs', 'captures')}, flush=True)
        if os.name == 'nt':
            from P34NativeForensic import PIN, info
            # Reuse exactly the frozen executable already built for BMP on this lane.
            reference = build.parent / '_reference/LegacyForensic.exe'
            baseline = reference, {'pin': PIN, 'exe': info(reference)}
            observations = windows(build, lane, out, samples, baseline=baseline, second=self.second)
            save(out / 'batch.json', observations)
            self.verify_batch(observations, samples, results, out)
            print(lane, self.family, 'Batch verified', observations['repair']['candidate']['statistics'], flush=True)
        save(out / 'report.json', {'context': context(), 'lane': lane, 'probe_sha256': sha(probe.read_bytes()),
                                   'summary': summary, 'status': 'PASS'})

    def cross(self, root):
        samples = self.cases()
        identity = context()
        evidence = {'context': identity, 'lanes': {}}
        canonical = root / 'n11-portable' / self.family
        batch_files = {}
        for lane in ('portable', 'x64', 'ARM64'):
            out = root / ('n11-' + lane) / self.family
            report = json.loads((out / 'report.json').read_text())
            assert report['status'] == 'PASS' and report['context'] == identity and report['lane'] == lane
            summary, results = self.verify(out, samples)
            assert report['summary'] == summary
            assert (out / 'results.jsonl').read_bytes() == (canonical / 'results.jsonl').read_bytes()
            for path in (out / 'fixtures').glob('*.' + self.capture):
                assert path.read_bytes() == (canonical / 'fixtures' / path.name).read_bytes(), path
            evidence['lanes'][lane] = {'probe_sha256': report['probe_sha256'], 'cases': len(results)}
            if lane == 'portable':
                continue
            observations = json.loads((out / 'batch.json').read_text())
            self.verify_batch(observations, samples, results, out)
            assert observations['gui']['architecture'] == observations['candidate_exe']['architecture'] == lane
            evidence['lanes'][lane].update(gui=observations['gui'], batch=observations['repair']['candidate']['statistics'])
            for mode in ('repair', 'extract'):
                outputs = sorted(observations[mode]['candidate']['files'], key=lambda f: f['export_path'])
                assert batch_files.setdefault(mode, outputs) == outputs
        evidence.update(status='PASS', summary=summary, exports_per_mode=len(batch_files['repair']))
        save(root / (self.family + '-cross.json'), evidence)
        print(self.stage, self.family, 'replay PASS', summary['cases'], 'cases,', evidence['exports_per_mode'], 'exports per mode')

    def main(self):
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
            self.run(args.build.resolve(), args.lane, args.out.resolve())
        else:
            self.cross(args.folder.resolve())
