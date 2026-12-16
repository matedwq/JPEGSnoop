#!/usr/bin/env python3
"""Bind the unchanged ownership and timing gates to one actual workflow run.

This collector executes no product or benchmark. Semantic cross-architecture
parity cannot qualify a native timing REVIEW. Historical evidence is never
given a new pre-build binding or promoted to a current-source result.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import time
import traceback

import NativeApplicationTiming as timing
import NativeApplicationValidationTiming as mixed

ROOT = Path(__file__).resolve().parents[1]
LANES = ('portable', 'x64', 'ARM64')
PIN = 'a3b71686340c479512bf4e1a47ba5fc873fcc6d7'
PASS = 'PASS_NATIVE_APPLICATION_QUALIFICATION'
ARTIFACT = 'native-application-qualification'
BEHAVIOR = ('exact_batch', 'jpeg2000_repeat', 'all_format_repair',
    'product_native_validation', 'ordinary_return_lifetimes',
    'large_sparse_both_jpeg_routes', 'remaining_worker_stage', 'command_line')
RECOVERY = ('repair', 'video', 'raw_bounded', 'major_stage_progress',
    'tiff_initial_ifd_sparse', 'raw_inbounds_sparse', 'raw_export_range_sparse', 'heif_budget_sparse')
CLI_CASES = tuple(f'parse-{i:02}' for i in range(23)) + (
    'help', 'single', 'offset-search', 'offset-position', 'all', 'batch', 'recursive-all',
    'unicode', 'missing', 'missing-parent', 'directory-input')
VALIDATION_CASES = {'png', 'webp', 'tiff', 'gif', 'bmp', 'psb_complete', 'psb_partial',
    'psd_complete', 'psd_partial', 'tiff_graph_complete', 'tiff_graph_padded_complete',
    'tiff_graph_padded_limit', 'tiff_graph_partial', 'bmp_input_limit'}
CROSS = ('cross-architecture.json', 'cross-stop.json', 'cross-validation.json', 'cross-mixed-codecs.json')
COMMON_REPORTS = ('evidence/report.json', 'evidence/owner.log', 'evidence/validation.log',
                  'evidence/validation/validation.jsonl')
NATIVE_REPORTS = ('evidence/native-batch-comparison.json', 'evidence/command_line/comparison.json',
    'evidence/command_line/reference-version.json', 'evidence/product-validation/report.json',
    'recovery.json', 'active-stop.json', 'timing-control.json', 'mixed-codec-timing.json')


def info(path):
    raw = Path(path).read_bytes()
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + '\n', encoding='utf-8')


def revision():
    return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()


def context():
    value = {key: os.environ[name] for key, name in (
        ('source_sha', 'GITHUB_SHA'), ('repository', 'GITHUB_REPOSITORY'),
        ('run_id', 'GITHUB_RUN_ID'), ('run_attempt', 'GITHUB_RUN_ATTEMPT'))}
    assert re.fullmatch(r'[0-9a-f]{40}', value['source_sha']) and value['source_sha'] == revision()
    assert re.fullmatch(r'[^/\s]+/[^/\s]+', value['repository'])
    assert all(re.fullmatch(r'[1-9][0-9]*', value[key]) for key in ('run_id', 'run_attempt'))
    return value


def sources():
    # Include every tracked input, including fixtures, build files and this policy.
    # Generated build/evidence paths live outside these tracked paths.
    names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
    names = sorted(name for name in names if name)
    assert names and len(names) == len(set(names))
    subprocess.run(['git', 'diff', '--exit-code', 'HEAD', '--'], cwd=ROOT, check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    unknown = subprocess.check_output(['git', 'ls-files', '--others', '--exclude-standard', '-z', '--',
        'source', 'tests', 'third_party', 'res', '.github/workflows'], cwd=ROOT).decode().split('\0')
    unknown = [name for name in unknown if name and not
               ('__pycache__' in Path(name).parts and Path(name).suffix == '.pyc')]
    assert not unknown, ('untracked qualification input', unknown)
    return {name: info(ROOT / name) for name in names}


def begin(folder, lane):
    assert lane in LANES and not folder.exists(), 'fresh pre-build evidence directory required'
    value = {'schema': 1, 'status': 'BOUND_BEFORE_BUILD', 'lane': lane,
             'context': context(), 'sources': sources(), 'time_ns': time.time_ns()}
    save(folder / 'qualification/before.json', value)
    return value


def binary_paths(lane):
    suffix = '' if lane == 'portable' else '.exe'
    paths = {name: 'build/' + name + suffix for name in
             ('NativeApplicationOwnerTest', 'NativeApplicationValidationTest')}
    if lane != 'portable':
        paths.update(NativeApplicationBatchCli='build/NativeApplicationBatchCli.exe',
            NativeApplicationCommandLineCli='build/NativeApplicationCommandLineCli.exe',
            LegacyForensic='evidence/reference/LegacyForensic.exe',
            LegacyCommandLine='evidence/command_line/LegacyCommandLine.exe')
    return paths


def verify_binary(path, lane):
    raw = path.read_bytes()
    if lane == 'portable':
        assert raw[:6] == b'\x7fELF\x02\x01' and struct.unpack_from('<H', raw, 18)[0] == 62
    else:
        assert raw[:2] == b'MZ'
        offset = struct.unpack_from('<I', raw, 60)[0]
        assert raw[offset:offset + 4] == b'PE\0\0'
        assert struct.unpack_from('<H', raw, offset + 4)[0] == {'x64': 0x8664, 'ARM64': 0xaa64}[lane]
    return info(path)


def reanalyze_case(case, repeats, outputs):
    for block, rows in [(-1, case['warmup']), *enumerate(case['blocks'])]:
        assert [row['role'] for row in rows] == list(timing.plan(block))
        assert [row['position'] for row in rows] == list(range(4))
        for row in rows:
            calls = row['invocations']
            assert len(calls) == repeats and row['seconds'] == sum(one['seconds'] for one in calls)
            for one in calls:
                assert one['exact_outputs_checked'] is True and one['outputs'] == outputs
                assert all(math.isfinite(one[key]) and one[key] > 0 for key in ('seconds', 'process_seconds'))
    actual = timing.analyze(case['blocks'])
    assert all(case[key] == value for key, value in actual.items()), 'stored timing analysis differs from raw blocks'
    return actual


def jpeg_qualification(report):
    assert set(report['cases']) == {name for name, *_ in timing.CASES}
    assert set(report['longer_confirmations']) == set(timing.CONFIRMATIONS)
    assert report['confirmation_plan']['cases'] == list(timing.CONFIRMATIONS)
    assert report['confirmation_plan']['complete_processes_per_observation'] == timing.CONFIRMATION_REPEATS
    original, longer = {}, {}
    for name, repair, workers, size in timing.CASES:
        for collection, destination, repeats in (
            ('cases', original, 1), ('longer_confirmations', longer, timing.CONFIRMATION_REPEATS)):
            if collection == 'longer_confirmations' and name not in timing.CONFIRMATIONS:
                continue
            case = report[collection][name]
            assert case['repair'] is repair and case['workers'] == workers and len(case['inputs']) == size
            assert len(case['files']) == size * 4
            assert case['complete_processes_per_observation'] == repeats
            destination[name] = reanalyze_case(case, repeats, size * 4)
    actual = timing.qualify(original, longer)
    assert report['qualification'] == actual
    expected_status = 'PASS' if all(value in ('PASS', 'PASS_LONGER_CONFIRMATION') for value in actual.values()) else 'REVIEW'
    assert report['status'] == expected_status
    assert expected_status == 'PASS', ('JPEG native timing did not qualify', actual)
    return actual


def mixed_qualification(report):
    assert report['plan'] == {'blocks': timing.BLOCKS, 'complete_processes_per_observation': mixed.REPEATS,
        'workers': list(mixed.WORKERS), 'auto_repair': True, 'slowdown_limit': 1.05, 'same_binary_spread_limit': 1.05}
    fixture = report['fixture']
    assert fixture['profiles'] == list(mixed.PROFILES) and fixture['count'] == mixed.COUNT
    assert len(fixture['inputs']) == len(fixture['streams']) == mixed.COUNT
    assert fixture['expected_files'] == len(mixed.PROFILES) * mixed.COUNT
    assert set(report['cases']) == {f'mixed-repair1-w{workers}' for workers in mixed.WORKERS}
    actual = {}
    for workers in mixed.WORKERS:
        name = f'mixed-repair1-w{workers}'
        case = report['cases'][name]
        assert case['workers'] == workers and len(case['files']) == fixture['expected_files']
        actual[name] = reanalyze_case(case, mixed.REPEATS, fixture['expected_files'])
    expected_status = 'PASS' if all(row['status'] == 'PASS' for row in actual.values()) else 'REVIEW'
    assert report['status'] == expected_status
    assert expected_status == 'PASS', ('mixed native timing did not qualify',
        {name: row['status'] for name, row in actual.items()})
    return actual


def report_checks(folder, lane, binaries):
    report = load(folder / 'evidence/report.json')
    assert report['status'] == 'PASS' and report['release_ready'] is False
    assert report['owner_output'] == (folder / 'evidence/owner.log').read_bytes().decode('utf-8', errors='replace')
    assert 'Native application owner comparison passed:' in report['owner_output']
    contract = [json.loads(line) for line in (folder / 'evidence/validation/validation.jsonl').read_text(encoding='utf-8').splitlines()]
    assert contract == report['validation_contract'] and contract[-1]['summary'] == 'PASS'
    assert report['validation_output'] == (folder / 'evidence/validation.log').read_bytes().decode('utf-8', errors='replace')
    if lane == 'portable':
        assert 'native_windows' not in report and report['portable_scope']
        return {'ownership': 'PASS', 'portable_only': True}
    native = report['native_windows']
    assert native == load(folder / 'evidence/native-batch-comparison.json')
    assert set(native) == set(BEHAVIOR) | {'binary', 'reference'}
    assert all(native[name]['status'] == 'PASS' for name in BEHAVIOR)
    for field, binary in ((report['owner_binary'], 'NativeApplicationOwnerTest'),
                          (native['binary'], 'NativeApplicationBatchCli')):
        assert field['architecture'] == lane
        assert {key: field[key] for key in ('bytes', 'sha256')} == binaries[binary]['identity']
    assert native['reference']['pin'] == PIN and native['reference']['exe'] == binaries['LegacyForensic']['identity']
    cli = native['command_line']
    assert cli == load(folder / 'evidence/command_line/comparison.json')
    assert set(cli['cases']) == set(CLI_CASES) and cli['failed'] == []
    assert all(row['status'] == 'PASS' and row['reference'] == row['candidate'] for row in cli['cases'].values())
    assert cli['window_boundaries']['status'] == cli['file_errors']['status'] == 'PASS'
    assert cli['candidate_sha256'] == binaries['NativeApplicationCommandLineCli']['identity']['sha256']
    assert cli['reference']['exe'] == binaries['LegacyCommandLine']['identity']['sha256']
    aligned = cli['reference']['version_alignment']
    assert aligned == load(folder / 'evidence/command_line/reference-version.json')
    assert all(aligned[key] is True for key in ('build_completed', 'restored_exact', 'primary_unchanged', 'native_header_unchanged'))
    assert aligned['primary_before'] == aligned['primary_after'] == binaries['LegacyForensic']['identity']
    assert aligned['native_header'] == aligned['native_header_after'] == info(ROOT / 'source/native_forensic/Definitions.h')
    validation = native['product_native_validation']
    assert validation == load(folder / 'evidence/product-validation/report.json')
    assert set(validation['cases']) == VALIDATION_CASES
    assert all(row['status'] == 'PASS' for row in validation['cases'].values())
    assert validation['workers128']['status'] == validation['extraction_only']['status'] == 'PASS'
    assert len(validation['workers128']['inputs']) == 128
    assert validation['extraction_only']['statistics']['requests'] == 0
    recovery = load(folder / 'recovery.json')
    assert recovery['architecture'] == lane and recovery['status'] == 'PASS' and recovery['failures'] == []
    assert set(recovery['checks']) == set(RECOVERY)
    assert all(row['status'] == 'PASS' for row in recovery['checks'].values())
    stop = load(folder / 'active-stop.json')
    stopped = {f'{role}-w{workers}-repair{repair}' for role in timing.ROLES for workers in (1, 128) for repair in (0, 1)}
    assert stop['architecture'] == lane and stop['status'] == 'PASS' and stop['failures'] == []
    assert set(stop['stop']) == stopped and set(stop['replay']) == set(timing.ROLES)
    assert set(stop['comparisons']) == stopped | {'fresh-roles'}
    assert all(row['status'] == 'PASS' for group in ('stop', 'replay', 'comparisons') for row in stop[group].values())
    assert stop['ownership_report_sha256'] == info(folder / 'evidence/report.json')['sha256']
    jpeg = load(folder / 'timing-control.json'); codec = load(folder / 'mixed-codec-timing.json')
    for timed in (jpeg, codec):
        assert timed['architecture'] == lane
        assert timed['ownership_report_sha256'] == info(folder / 'evidence/report.json')['sha256']
        assert timed['harnesses'] == {role: binaries[name]['identity']['sha256'] for role, name in
            (('reference', 'LegacyForensic'), ('candidate', 'NativeApplicationBatchCli'))}
    assert jpeg['reference_pin'] == PIN
    assert jpeg['methodology_sha256'] == info(ROOT / 'tests/P12HistoricalTimingControl.py')['sha256']
    assert stop['historical_oracle_sha256'] == info(ROOT / 'tests/P12HistoricalActiveStop.py')['sha256']
    return {'ownership': 'PASS', 'behavior_groups': len(BEHAVIOR), 'cli_cases': len(CLI_CASES),
        'validation_cases': 14, 'validation_workers': 128, 'recovery_groups': len(RECOVERY),
        'active_stop_cases': len(stopped), 'jpeg': jpeg_qualification(jpeg), 'mixed': mixed_qualification(codec)}


def finish(folder, lane):
    result = {'schema': 1, 'status': 'BLOCKED', 'lane': lane,
              'time_ns': time.time_ns(), 'binaries': {}, 'files': {}, 'errors': []}
    def retain(label, operation):
        try:
            return operation()
        except Exception:
            result['errors'].append({'check': label, 'traceback': traceback.format_exc()})
            return None
    result['context'] = retain('context', context)
    result['previous_job_status'] = os.environ.get('OWNERSHIP_UPSTREAM_STATUS')
    if result['previous_job_status'] != 'success':
        result['errors'].append({'check': 'previous_job_status', 'value': result['previous_job_status']})
    def source_binding():
        before = load(folder / 'qualification/before.json')
        result['before'] = info(folder / 'qualification/before.json')
        result['sources'] = sources()
        assert before['schema'] == 1 and before['status'] == 'BOUND_BEFORE_BUILD' and before['lane'] == lane
        assert before['context'] == result['context'] and before['sources'] == result['sources']
        assert before['time_ns'] < result['time_ns']
    retain('source_binding', source_binding)
    for name, relative in binary_paths(lane).items():
        def bind_binary(name=name, relative=relative):
            original = folder / relative
            identity = verify_binary(original, lane)
            retained = relative
            if lane == 'portable':
                retained = 'qualification/binaries/' + name
                target = folder / retained; target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(original, target)
                assert info(target) == identity
            result['binaries'][name] = {'compiled_path': relative, 'retained_path': retained, 'identity': identity}
        retain('binary:' + name, bind_binary)
    reports = COMMON_REPORTS + (() if lane == 'portable' else NATIVE_REPORTS)
    for name in reports:
        identity = retain('file:' + name, lambda name=name: info(folder / name))
        if identity is not None: result['files'][name] = identity
    for name in ('configure.log', 'build.log', 'build/CMakeCache.txt') + (() if lane == 'portable' else ('build/build.ninja',)):
        def retain_build(name=name):
            target = folder / 'qualification/build' / Path(name).name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(folder / name, target)
            result['files']['qualification/build/' + Path(name).name] = info(target)
        retain('build:' + name, retain_build)
    result['checks'] = retain('required_reports', lambda: report_checks(folder, lane, result['binaries']))
    if not result['errors']:
        result['status'] = 'PASS_NATIVE_APPLICATION_LANE'
    save(folder / 'qualification/after.json', result)
    return result


def replay_lane(folder, lane, expected_context, expected_sources):
    before = load(folder / 'qualification/before.json'); after = load(folder / 'qualification/after.json')
    assert before['status'] == 'BOUND_BEFORE_BUILD' and after['status'] == 'PASS_NATIVE_APPLICATION_LANE'
    assert after['previous_job_status'] == 'success'
    assert before['schema'] == after['schema'] == 1 and before['lane'] == after['lane'] == lane
    assert before['context'] == after['context'] == expected_context
    assert before['sources'] == after['sources'] == expected_sources
    assert after['before'] == info(folder / 'qualification/before.json') and before['time_ns'] < after['time_ns']
    assert after['errors'] == [] and set(after['binaries']) == set(binary_paths(lane))
    for name, row in after['binaries'].items():
        assert row['compiled_path'] == binary_paths(lane)[name]
        expected = 'qualification/binaries/' + name if lane == 'portable' else row['compiled_path']
        assert row['retained_path'] == expected
        assert verify_binary(folder / expected, lane) == row['identity']
    required = set(COMMON_REPORTS + (() if lane == 'portable' else NATIVE_REPORTS))
    build = {'qualification/build/' + name for name in ('configure.log', 'build.log', 'CMakeCache.txt')}
    if lane != 'portable': build.add('qualification/build/build.ninja')
    assert set(after['files']) == required | build
    assert all(info(folder / name) == identity for name, identity in after['files'].items())
    assert report_checks(folder, lane, after['binaries']) == after['checks']
    verify_checks(lane, after['checks'])
    return {'status': after['status'], 'before': info(folder / 'qualification/before.json'),
            'after': info(folder / 'qualification/after.json'), 'checks': after['checks'],
            'binaries': after['binaries'], 'reports': after['files']}


def collect(folder, out):
    assert not out.exists(), 'fresh qualification bundle required'
    result = {'schema': 1, 'status': 'BLOCKED', 'release_ready': False, 'context': context(),
        'source_sha': revision(), 'sources': sources(), 'lanes': {}, 'cross_reports': {}, 'errors': [],
        'scope': 'Unchanged ownership, recovery, Stop and native timing gates; ordinary final product and owner DPI remain separate'}
    result['workflow_status'] = {name: os.environ.get(variable) for name, variable in (
        ('native', 'OWNERSHIP_NATIVE_RESULT'), ('portable', 'OWNERSHIP_PORTABLE_RESULT'),
        ('cross_previous_steps', 'OWNERSHIP_UPSTREAM_STATUS'))}
    if any(value != 'success' for value in result['workflow_status'].values()):
        result['errors'].append({'check': 'workflow_status', 'value': result['workflow_status']})
    out.mkdir(parents=True)
    for lane in LANES:
        for name in ('before.json', 'after.json'):
            original = folder / lane / 'qualification' / name
            if original.is_file():
                target = out / lane / name; target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(original, target)
        try:
            result['lanes'][lane] = replay_lane(folder / lane, lane, result['context'], result['sources'])
        except Exception:
            result['errors'].append({'lane': lane, 'traceback': traceback.format_exc()})
    for name in CROSS:
        try:
            report = load(folder / name)
            assert report['status'] == 'PASS'
            if 'native_timing_status' in report: assert report['native_timing_status'] == ['PASS', 'PASS']
            if 'native_status' in report: assert report['native_status'] == ['PASS', 'PASS']
            result['cross_reports'][name] = info(folder / name)
            shutil.copyfile(folder / name, out / name)
        except Exception:
            result['errors'].append({'cross': name, 'traceback': traceback.format_exc()})
    if not result['errors'] and set(result['lanes']) == set(LANES) and set(result['cross_reports']) == set(CROSS):
        result['status'] = PASS
    save(out / 'qualification.json', result)
    return result


def verify_checks(lane, checks):
    if lane == 'portable':
        assert checks == {'ownership': 'PASS', 'portable_only': True}
        return
    expected = {'ownership': 'PASS', 'behavior_groups': len(BEHAVIOR), 'cli_cases': len(CLI_CASES),
        'validation_cases': 14, 'validation_workers': 128, 'recovery_groups': len(RECOVERY),
        'active_stop_cases': 8, 'jpeg': checks['jpeg'], 'mixed': checks['mixed']}
    assert checks == expected
    assert set(checks['jpeg']) == {name for name, *_ in timing.CASES}
    assert all(value in ('PASS', 'PASS_LONGER_CONFIRMATION') for value in checks['jpeg'].values())
    assert set(checks['mixed']) == {f'mixed-repair1-w{workers}' for workers in mixed.WORKERS}
    assert all(row['status'] == 'PASS' and row['slowdown_gate_pass'] is True and row['control_gate_pass'] is True
               for row in checks['mixed'].values())


def verify_bundle(folder):
    report = load(folder / 'qualification.json')
    assert report['schema'] == 1 and report['status'] == PASS and report['release_ready'] is False
    assert report['context'] == context() and report['source_sha'] == revision() and report['sources'] == sources()
    assert report['workflow_status'] == {'native': 'success', 'portable': 'success', 'cross_previous_steps': 'success'}
    assert report['errors'] == [] and set(report['lanes']) == set(LANES) and set(report['cross_reports']) == set(CROSS)
    for lane, row in report['lanes'].items():
        before = load(folder / lane / 'before.json'); after = load(folder / lane / 'after.json')
        assert row['status'] == after['status'] == 'PASS_NATIVE_APPLICATION_LANE' and after['errors'] == []
        assert after['previous_job_status'] == 'success'
        assert row['before'] == after['before'] == info(folder / lane / 'before.json')
        assert row['after'] == info(folder / lane / 'after.json')
        assert before['status'] == 'BOUND_BEFORE_BUILD' and before['lane'] == after['lane'] == lane
        assert before['context'] == after['context'] == report['context']
        assert before['sources'] == after['sources'] == report['sources'] and before['time_ns'] < after['time_ns']
        assert row['checks'] == after['checks'] and row['binaries'] == after['binaries'] and row['reports'] == after['files']
        verify_checks(lane, row['checks'])
        assert set(row['binaries']) == set(binary_paths(lane))
    for name, identity in report['cross_reports'].items():
        assert info(folder / name) == identity
        cross = load(folder / name)
        assert cross['status'] == 'PASS'
        if 'native_timing_status' in cross: assert cross['native_timing_status'] == ['PASS', 'PASS']
        if 'native_status' in cross: assert cross['native_status'] == ['PASS', 'PASS']
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('begin', 'finish', 'collect', 'verify'))
    parser.add_argument('--folder', type=Path, required=True)
    parser.add_argument('--lane', choices=LANES)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    folder = args.folder.resolve()
    if args.action == 'begin': result = begin(folder, args.lane)
    elif args.action == 'finish': result = finish(folder, args.lane)
    elif args.action == 'collect': result = collect(folder, args.out.resolve())
    else: result = verify_bundle(folder)
    print(json.dumps({key: result[key] for key in ('status', 'source_sha', 'lane', 'errors') if key in result}))
    if args.action == 'finish': assert result['status'] == 'PASS_NATIVE_APPLICATION_LANE'
    if args.action in ('collect', 'verify'): assert result['status'] == PASS
    if args.action == 'collect' and 'GITHUB_OUTPUT' in os.environ:
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
            output.write('source_sha=' + result['source_sha'] + '\nqualification_status=' + result['status'] +
                         '\nqualification_artifact=' + ARTIFACT + '\n')


if __name__ == '__main__': main()
