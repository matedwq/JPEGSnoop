"""Actual native application repair/video/large-input gates, with frozen oracles."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import traceback

from NativeApplicationIntegration import ROOT, save, sha
from P12HistoricalBaseline import input_manifest
from P12HistoricalRepair import fixture as repair_fixture, inspect, difference
from P12HistoricalVideoPerformance import video_fixture, video_run, VIDEO_CASES
import WindowsNativeBatchRegression as batch

ROLES = ('reference', 'candidate')

def repair(tools, root):
    root.mkdir()
    source = root / 'inputs'
    cases, pixels = repair_fixture(source)
    before = input_manifest(source)
    result = {'status': 'RUNNING', 'inputs': before, 'pixel_sha256': sha(pixels), 'runs': {}, 'comparisons': {}}
    for workers in (1, 2, 4):
        for mode in ('off', 'on', 'standalone'):
            for role, exe in tools.items():
                label = f'{role}-w{workers}-{mode}'
                destination = root / label
                output, logs, status = batch.invoke(exe, source, destination, formats='JPG', workers=workers,
                    auto_repair=mode == 'on', repair_existing=mode == 'standalone')
                from RepairLayout import inspect_verified
                row = (inspect if role=='reference' else inspect_verified)(output, cases, pixels, mode)
                row['logs'] = input_manifest(logs)
                if mode == 'standalone':
                    assert not row['logs']
                    first = input_manifest(output)
                    batch.invoke(exe, source, destination, formats='JPG', workers=workers, repair_existing=True)
                    final = input_manifest(output)
                    assert all(final.get(key) == value for key, value in first.items())
                    added = {key: value for key, value in final.items() if key not in first}
                    assert len(added) == 3
                    assert sorted((value['bytes'], value['sha256']) for value in added.values()) == sorted(
                        (value['bytes'], value['sha256']) for value in first.values())
                    assert not input_manifest(logs)
                    row['repeat_preserved_prior_files'] = True
                else:
                    assert set(row['logs']) == {name + '_report.txt' for name in cases}
                    assert all(value['bytes'] for value in row['logs'].values())
                assert input_manifest(source) == before
                result['runs'][label] = row
                save(root / 'comparison.json', result)
            key = f'w{workers}-{mode}'
            result['comparisons'][key] = difference(result['runs']['reference-' + key]['files'],
                result['runs']['candidate-' + key]['files'])
    for role in ROLES:
        for workers in (1, 2, 4):
            prefix = f'{role}-w{workers}'
            for field in ('originals', 'logs'):
                result['comparisons'][prefix + '-off-on-' + field] = difference(
                    result['runs'][prefix + '-off'][field], result['runs'][prefix + '-on'][field])
        for mode in ('off', 'on', 'standalone'):
            for workers in (2, 4):
                result['comparisons'][f'{role}-{mode}-w1-w{workers}'] = difference(
                    result['runs'][f'{role}-w1-{mode}']['files'], result['runs'][f'{role}-w{workers}-{mode}']['files'])
    result['status'] = 'PASS' if all(row['status'] == 'PASS' for row in result['comparisons'].values()) else 'FAIL'
    save(root / 'comparison.json', result)
    assert result['status'] == 'PASS', result['comparisons']
    return result

def video(tools, source_tree, root):
    root.mkdir()
    source = root / 'inputs'
    expected = video_fixture(source)
    before = input_manifest(source)
    result = {'status': 'RUNNING', 'inputs': before, 'runs': {}, 'comparisons': {}}
    assemblers = {'reference': source_tree / 'tools/Assemble-VideoParts.ps1',
                  'candidate': ROOT / 'tools/Assemble-VideoParts.ps1'}
    for automatic, workers, maximum in VIDEO_CASES:
        case = f'repair{int(automatic)}-w{workers}-max{maximum}'
        for role, exe in tools.items():
            label = role + '-' + case
            result['runs'][label] = video_run(exe, source, root / label, expected, automatic, workers,
                maximum, assemblers[role], root / 'observations' / label)
            assert input_manifest(source) == before
            save(root / 'comparison.json', result)
        rows = [result['runs'][role + '-' + case] for role in ROLES]
        result['comparisons'][case] = difference(
            {key: rows[0][key] for key in ('streams', 'parts')},
            {key: rows[1][key] for key in ('streams', 'parts')})
    for role in ROLES:
        first = result['runs'][role + '-repair0-w1-max' + str(20 * 1024 ** 3)]
        for automatic, workers, maximum in VIDEO_CASES[1:]:
            key = role + f'-repair{int(automatic)}-w{workers}-max{maximum}'
            result['comparisons'][key] = difference(first['streams'], result['runs'][key]['streams'])
    result['status'] = 'PASS' if all(row['status'] == 'PASS' for row in result['comparisons'].values()) else 'FAIL'
    save(root / 'comparison.json', result)
    assert result['status'] == 'PASS', result['comparisons']
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('reference-exe', 'candidate-exe', 'reference-source', 'ownership-report', 'root', 'report'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--arch', choices=('x64', 'ARM64'), required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    tools = dict(zip(ROLES, (args.reference_exe.resolve(), args.candidate_exe.resolve())))
    ownership = json.loads(args.ownership_report.read_text())
    assert ownership['status'] == 'PASS'
    qualified = ownership['native_windows']
    assert qualified['reference']['exe']['sha256'] == sha(tools['reference'].read_bytes())
    assert qualified['binary']['sha256'] == sha(tools['candidate'].read_bytes())
    assert qualified['binary']['architecture'] == args.arch
    result = {'status': 'RUNNING', 'architecture': args.arch, 'checks': {}}
    actions = [
        ('repair', lambda: repair(tools, root / 'repair')),
        ('video', lambda: video(tools, args.reference_source.resolve(), root / 'video')),
        ('raw_bounded', lambda: batch.raw_bounded_batch(tools['candidate'], root / 'raw_bounded')),
        ('major_stage_progress', lambda: batch.native_stage_progress(tools['candidate'], root / 'stages')),
        ('tiff_initial_ifd_sparse', lambda: batch.native_tiff_initial_ifd_sparse(tools['candidate'], root / 'tiff_sparse')),
        ('raw_inbounds_sparse', lambda: batch.native_raw_inbounds_sparse(tools['candidate'], root / 'raw_inbounds')),
        ('raw_export_range_sparse', lambda: batch.native_raw_export_range_sparse(tools['candidate'], root / 'raw_range')),
        ('heif_budget_sparse', lambda: batch.native_heif_budget_sparse(tools['candidate'], root / 'heif_budget')),
    ]
    failed = []
    for label, action in actions:
        try:
            result['checks'][label] = action()
            print(label + ': PASS', flush=True)
        except Exception:
            failed.append(label)
            result['checks'][label] = {'status': 'FAIL', 'traceback': traceback.format_exc()}
            print(result['checks'][label]['traceback'], flush=True)
        save(args.report, result)
    result['status'] = 'FAIL' if failed else 'PASS'
    result['failures'] = failed
    save(args.report, result)
    assert not failed, failed

if __name__ == '__main__': main()
