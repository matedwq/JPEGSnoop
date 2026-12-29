"""One mandatory prospective mixed-w4 confirmation on the same fresh EXE pair.

The original 24-file process, command, timer, output checks and analyzer remain
unchanged. This fixed cohort has 96 whole processes per observation on BOTH
architectures. It cannot override any primary slowdown or qualify on its own.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
from collections import Counter
from pathlib import Path
import platform
import shutil
import time
import traceback

from P12HistoricalBaseline import input_manifest
import NativeApplicationTiming as timing
import NativeApplicationValidationTiming as mixed
from NativeApplicationValidation import counters, public_summary

ROOT = Path(__file__).resolve().parents[1]
LANES = ('x64', 'ARM64')
REPEATS = 96
COUNT = 24
WORKERS = 4
REFERENCE_MINIMUM_SECONDS = 8.0
PHASE_LIMIT_SECONDS = 1800
TOTAL_PROCESSES = 3456
PENDING = 'UNQUALIFIED_MIXED_CONFIRMATION'
REPORT = 'mixed-codec-long-confirmation.json'
ALLOWED = ('PASS_PRIMARY_AND_LONG', 'PASS_LONGER_CONFIRMATION')


def info(path):
    raw = Path(path).read_bytes()
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def manifest_identity(value):
    raw = json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def policy():
    assert timing.BLOCKS == 8 and mixed.COUNT == COUNT and mixed.REPEATS == 4
    assert REPEATS == 96 and TOTAL_PROCESSES == (timing.BLOCKS + 1) * 4 * REPEATS
    return {'schema': 2, 'revision': 'MIXED_CONFIRMATION_V3', 'order': 'block/repetition/position',
        'workers': WORKERS, 'input_files': COUNT, 'profiles': list(mixed.PROFILES),
        'formats': '*', 'auto_repair': True, 'repair_existing': False,
        'complete_processes_per_observation': REPEATS, 'measured_blocks': timing.BLOCKS,
        'warmup_processes': 384, 'measured_processes': 3072, 'total_processes': TOTAL_PROCESSES,
        'reference_minimum_seconds': REFERENCE_MINIMUM_SECONDS,
        'slowdown_limit': 1.05, 'same_binary_spread_limit': 1.05,
        'phase_limit_seconds': PHASE_LIMIT_SECONDS, 'process_limit_seconds': 300,
        'private_limit_bytes': mixed.MEMORY_LIMIT,
        'schedule': [{'block': block, 'position': position, 'role': role, 'repetition': repetition}
            for block in range(-1, timing.BLOCKS)
            for repetition in range(REPEATS) for position, role in enumerate(timing.plan(block))]}


def qualify(primary, longer, duration_eligible):
    """A complete primary slowdown is never overridden, even with noisy controls."""
    assert set(primary) == {'mixed-repair1-w1', 'mixed-repair1-w4'}
    short = primary['mixed-repair1-w4']
    decision = 'BLOCKED'
    if (duration_eligible and longer['status'] == 'PASS' and longer['slowdown_gate_pass'] is True
            and longer['control_gate_pass'] is True and short['slowdown_gate_pass'] is True):
        if short['status'] == 'PASS' and short['control_gate_pass'] is True:
            decision = 'PASS_PRIMARY_AND_LONG'
        elif short['status'] == 'REVIEW_CONTROL_BIAS' and short['control_gate_pass'] is False:
            decision = 'PASS_LONGER_CONFIRMATION'
    first = primary['mixed-repair1-w1']
    return {'mixed-repair1-w1': 'PASS' if first['status'] == 'PASS' and
                first['slowdown_gate_pass'] is True and first['control_gate_pass'] is True else 'BLOCKED',
            'mixed-repair1-w4': decision}


def accepted(decision):
    return set(decision) == {'mixed-repair1-w1', 'mixed-repair1-w4'} and \
        decision['mixed-repair1-w1'] == 'PASS' and decision['mixed-repair1-w4'] in ALLOWED


def analyze_report(report):
    assert report['schema'] == 1 and report['status'] == 'COMPLETE_MEASUREMENT_ONLY'
    assert report['architecture'] in LANES and report['policy'] == policy()
    assert report['completed_processes'] == TOTAL_PROCESSES
    assert 0 < report['phase_seconds'] <= PHASE_LIMIT_SECONDS
    fixture = report['fixture']
    assert fixture['count'] == COUNT and fixture['profiles'] == list(mixed.PROFILES)
    assert set(fixture['inputs']) == set(fixture['streams']) == {f'mixed{i:04}.bin' for i in range(COUNT)}
    assert fixture['expected_files'] == COUNT * len(mixed.PROFILES) == 216
    assert len(report['files']) == fixture['expected_files'] and len(report['public_log_bytes']) == COUNT
    assert Counter(mixed.batch.manifest_key(row) for row in report['files']) == Counter(
        (name, (stream['offset'],), stream['format'], stream['bytes'], stream['sha256'])
        for name, streams in fixture['streams'].items() for stream in streams)
    seen, first_start, previous_end = 0, None, None
    for block, rows in [(-1, report['warmup']), *enumerate(report['blocks'])]:
        assert [row['role'] for row in rows] == list(timing.plan(block))
        assert [row['position'] for row in rows] == list(range(4))
        for row in rows:
            assert len(row['invocations']) == REPEATS
            assert row['seconds'] == sum(one['seconds'] for one in row['invocations'])
        # The report groups observations by position for the original analyzer.
        # Reconstruct actual launch order separately, including the warmup.
        for repetition in range(REPEATS):
            for row in rows:
                one = row['invocations'][repetition]
                assert one['repetition'] == repetition
                start, end = one['invocation_start_ns'], one['invocation_end_ns']
                assert type(start) is int and type(end) is int and start < end
                if previous_end is None:
                    first_start = start
                else:
                    assert previous_end < start, 'mixed confirmation order or overlap'
                assert one['seconds'] <= (end - start) / 1e9
                previous_end = end
                assert one['evidence'] == f'status/block{block}/{row["position"]}-{row["role"]}-{repetition}'
                assert report['policy']['schedule'][seen] == {'block': block, 'position': row['position'], 'role': row['role'], 'repetition': repetition}
                assert one['exact_outputs_checked'] is True and one['outputs'] == 216
                assert all(math.isfinite(one[key]) and one[key] > 0 for key in ('seconds', 'process_seconds'))
                mixed.batch.verify_memory(one['memory'], mixed.MEMORY_LIMIT, one['process_seconds'])
                assert one['memory']['elapsed_seconds'] == one['process_seconds']
                assert one['memory']['samples'] > 0 and one['memory']['private_limit_bytes'] == mixed.MEMORY_LIMIT
                assert max(one['memory']['peak_private_bytes'], one['memory']['peak_pagefile_bytes']) <= mixed.MEMORY_LIMIT
                assert one['output_manifest'] == manifest_identity(report['files'])
                assert one['log_manifest'] == manifest_identity(report['public_log_bytes'])
                assert one['semantic_summary'] == manifest_identity(report['semantic_summary'])
                if row['role'] == 'candidate':
                    stats = one['statistics']
                    assert stats['requests'] == 216 and stats['complete'] > 0 and stats['fallbacks'] > 0
                    assert stats['failed'] == 0 and stats['maximum_native'] == 1
                    assert stats['admitted'] == stats['complete'] + stats['partial']
                    assert stats['requests'] == stats['admitted'] + stats['unavailable']
                    assert stats['fallbacks'] == stats['partial'] + stats['unavailable']
                seen += 1
    assert len(report['blocks']) == 8 and seen == TOTAL_PROCESSES
    assert (previous_end - first_start) / 1e9 <= report['phase_seconds']
    assert report['phase_seconds'] >= sum(row['seconds'] for rows in [report['warmup'], *report['blocks']] for row in rows)
    actual = timing.analyze(report['blocks'])
    assert actual == report['analysis']
    eligibility = {'reference_median_seconds': actual['median_seconds']['reference'],
        'minimum_seconds': REFERENCE_MINIMUM_SECONDS,
        'eligible': actual['median_seconds']['reference'] >= REFERENCE_MINIMUM_SECONDS}
    assert report['duration_eligibility'] == eligibility
    return actual, eligibility


def verify_binding(before, after, lane, expected_context, expected_sources, producer):
    assert lane in LANES
    assert before['schema'] == after['schema'] == 1
    assert before['status'] == 'BOUND_CONFIRMATION_BEFORE_EXECUTION' and after['status'] == PENDING
    assert before['architecture'] == after['architecture'] == lane
    assert before['context'] == after['context'] == expected_context
    assert before['sources'] == after['sources'] == expected_sources
    assert before['producer'] == after['producer'] == producer
    assert before['binaries'] == after['binaries']
    assert before['time_ns'] < after['time_ns'] and after['errors'] == []


def verify(root, lane, expected_context, expected_sources, producer, primary):
    """Independent replay of retained full raw, not a measurement or a rebuild."""
    before = load(root / 'before.json'); after = load(root / 'after.json')
    verify_binding(before, after, lane, expected_context, expected_sources, producer)
    assert after['before'] == info(root / 'before.json')
    assert after['files'] == {name: info(root / name) for name in ('plan.json', 'primary.json', REPORT)}
    assert before['primary'] == after['files']['primary.json']
    assert load(root / 'primary.json') == primary
    report = load(root / REPORT)
    assert report['context'] == expected_context and report['architecture'] == lane
    assert report['primary'] == info(root / 'primary.json') and report['plan'] == info(root / 'plan.json')
    assert load(root / 'plan.json') == {'context': expected_context, 'policy': policy(),
        'fixture': primary['fixture'], 'harnesses': primary['harnesses'],
        'primary': info(root / 'primary.json'), 'methods': {
            name: expected_sources['tests/' + name] for name in
            ('NativeApplicationTiming.py', 'NativeApplicationValidationTiming.py', 'WindowsNativeBatchRegression.py', 'NativeApplicationMixedConfirmation.py')}}
    assert report['fixture'] == primary['fixture'] and report['harnesses'] == primary['harnesses']
    assert report['files'] == primary['cases']['mixed-repair1-w4']['files']
    assert input_manifest(root / 'inputs') == primary['fixture']['inputs']
    import NativeApplicationQualification as qualification
    expected_binaries = {role: producer['binaries'][name]['identity'] for role, name in
                         (('reference', 'LegacyForensic'), ('candidate', 'NativeApplicationBatchCli'))}
    assert before['binaries'] == expected_binaries
    for role, name in (('reference', 'LegacyForensic.exe'), ('candidate', 'NativeApplicationBatchCli.exe')):
        assert qualification.verify_binary(root / 'retained' / name, lane) == expected_binaries[role]
    actual, eligibility = analyze_report(report)
    expected_directories = set()
    for rows in [report['warmup'], *report['blocks']]:
        for row in rows:
            for one in row['invocations']:
                evidence = root / one['evidence']
                expected_directories.add(one['evidence'])
                assert one['native_status'] == info(evidence / 'native_status.txt')
                status = (evidence / 'native_status.txt').read_text(encoding='utf-8')
                assert 'NATIVE_BATCH_SUCCESS' in status and 'Batch workers: requested 4, started 4, input files 24' in status
                assert public_summary(status) == report['semantic_summary']
                assert input_manifest(evidence / 'logs') == report['public_log_bytes']
                assert set(input_manifest(evidence)) == {'native_status.txt'} | {'logs/' + name for name in report['public_log_bytes']}
                if row['role'] == 'candidate': assert counters(status) == one['statistics']
    assert {p.parent.relative_to(root).as_posix() for p in (root / 'status').rglob('native_status.txt')} == expected_directories
    primary_actual = qualification.mixed_analysis(primary)
    decision = qualify(primary_actual, actual, eligibility['eligible'])
    return {'status': PENDING, 'before': info(root / 'before.json'), 'after': info(root / 'after.json'),
        'files': after['files'], 'binaries': expected_binaries, 'primary': primary_actual,
        'confirmation': actual, 'duration_eligibility': eligibility, 'qualification': decision}


def run(producer_folder, root, lane):
    import NativeApplicationQualification as qualification
    assert platform.system() == 'Windows' and lane in LANES
    assert 'JPEGSNOOP_TEST_VALIDATION_EVIDENCE' not in os.environ
    assert platform.machine().lower() == ('arm64' if lane == 'ARM64' else 'amd64')
    context = qualification.context(); sources = qualification.sources()
    producer = qualification.replay_lane(producer_folder, lane, context, sources, pending=True)
    primary = load(producer_folder / 'mixed-codec-timing.json')
    assert not root.exists(); root.mkdir(parents=True)
    shutil.copyfile(producer_folder / 'mixed-codec-timing.json', root / 'primary.json')
    shutil.copytree(producer_folder / 'qualification/mixed-inputs', root / 'inputs')
    assert input_manifest(root / 'inputs') == primary['fixture']['inputs']
    tools = {}
    (root / 'retained').mkdir()
    for role, name in (('reference', 'LegacyForensic'), ('candidate', 'NativeApplicationBatchCli')):
        source = producer_folder / producer['binaries'][name]['retained_path']
        target = root / 'retained' / source.name
        shutil.copyfile(source, target)
        assert qualification.verify_binary(target, lane) == producer['binaries'][name]['identity']
        tools[role] = target.resolve()
    before = {'schema': 1, 'status': 'BOUND_CONFIRMATION_BEFORE_EXECUTION', 'architecture': lane,
        'context': context, 'sources': sources, 'producer': producer,
        'primary': info(root / 'primary.json'), 'binaries': {role: info(exe) for role, exe in tools.items()},
        'time_ns': time.time_ns()}
    save(root / 'before.json', before)
    plan = {'context': context, 'policy': policy(), 'fixture': primary['fixture'],
        'harnesses': primary['harnesses'], 'primary': info(root / 'primary.json'),
        'methods': {name: sources['tests/' + name] for name in
            ('NativeApplicationTiming.py', 'NativeApplicationValidationTiming.py', 'WindowsNativeBatchRegression.py', 'NativeApplicationMixedConfirmation.py')}}
    save(root / 'plan.json', plan)
    report = {'schema': 1, 'status': 'INCOMPLETE_MEASUREMENT', 'architecture': lane, 'context': context,
        'policy': policy(), 'fixture': primary['fixture'], 'harnesses': primary['harnesses'],
        'primary': info(root / 'primary.json'), 'plan': info(root / 'plan.json'),
        'completed_processes': 0, 'warmup': [], 'blocks': [], 'host': platform.platform()}
    after = {'schema': 1, 'status': 'BLOCKED', 'architecture': lane, 'context': context,
        'sources': sources, 'producer': producer, 'before': info(root / 'before.json'), 'errors': []}
    started = time.perf_counter()
    def deadline():
        if time.perf_counter() - started > PHASE_LIMIT_SECONDS:
            raise TimeoutError('Fixed mixed confirmation phase exceeded 1800 seconds; no extension')
    try:
        expected = None
        for block in range(-1, timing.BLOCKS):
            rows = [{'role': role, 'position': pos, 'seconds': 0.0, 'invocations': []}
                    for pos, role in enumerate(timing.plan(block))]
            if block < 0: report['warmup'] = rows
            else: report['blocks'].append(rows)
            # Give every position one complete launch before starting the next
            # repetition. Each observation still contains exactly 96 launches.
            for repetition in range(REPEATS):
                for position, row in enumerate(rows):
                    role = row['role']
                    deadline()
                    relative = f'status/block{block}/{position}-{role}-{repetition}'
                    # This is the ORIGINAL invocation and both original timer
                    # boundaries. No collector is patched and no test evidence
                    # environment is enabled. CPU is not substituted for wall.
                    # The outer timestamps prove ordering only. The score uses
                    # the unchanged inner wall timer, excluding evidence I/O.
                    begin = time.perf_counter_ns()
                    one = mixed.run_invocation(tools[role], root / 'inputs', root / 'replayed-path',
                        root / relative, primary['fixture'], role, WORKERS)
                    end = time.perf_counter_ns()
                    one.update(repetition=repetition, invocation_start_ns=begin, invocation_end_ns=end)
                    current = (one['files'], one['logs'], one['summary'])
                    if expected is None:
                        expected = current
                        report['files'], report['public_log_bytes'], report['semantic_summary'] = current
                    assert current == expected
                    one['output_manifest'] = manifest_identity(one.pop('files'))
                    one['log_manifest'] = manifest_identity(one.pop('logs'))
                    one['semantic_summary'] = manifest_identity(one.pop('summary'))
                    one.update(outputs=216, evidence=relative, native_status=info(root / relative / 'native_status.txt'))
                    row['invocations'].append(one)
                    row['seconds'] = sum(value['seconds'] for value in row['invocations'])
                    report['completed_processes'] += 1
                    report['phase_seconds'] = time.perf_counter() - started
                    deadline()
            for row in rows:
                print('Fixed mixed w4 confirmation', block, row['position'], row['role'], row['seconds'], flush=True)
            save(root / REPORT, report)
        assert report['completed_processes'] == TOTAL_PROCESSES
        report['analysis'] = timing.analyze(report['blocks'])
        report['duration_eligibility'] = {'reference_median_seconds': report['analysis']['median_seconds']['reference'],
            'minimum_seconds': REFERENCE_MINIMUM_SECONDS,
            'eligible': report['analysis']['median_seconds']['reference'] >= REFERENCE_MINIMUM_SECONDS}
        after['sources'] = qualification.sources()
        assert after['sources'] == sources
        after['binaries'] = {role: qualification.verify_binary(exe, lane) for role, exe in tools.items()}
        assert after['binaries'] == before['binaries']
        assert input_manifest(root / 'inputs') == primary['fixture']['inputs']
        deadline()
        report['phase_seconds'] = time.perf_counter() - started
        report['status'] = 'COMPLETE_MEASUREMENT_ONLY'
        save(root / REPORT, report)
        analyze_report(report)
        deadline()
        report['phase_seconds'] = time.perf_counter() - started
        save(root / REPORT, report)
        after['files'] = {name: info(root / name) for name in ('plan.json', 'primary.json', REPORT)}
        after['status'] = PENDING
    except BaseException:
        after['errors'].append(traceback.format_exc())
        report['error'] = traceback.format_exc()
        report['phase_seconds'] = time.perf_counter() - started
        raise
    finally:
        save(root / REPORT, report)
        after['time_ns'] = time.time_ns()
        save(root / 'after.json', after)
    print(json.dumps({'status': report['status'], 'analysis': report['analysis'], 'duration_eligibility': report['duration_eligibility']}, indent=2))
    assert report['analysis']['status'] == 'PASS' and report['duration_eligibility']['eligible'], \
        'Long cohort did not qualify; all raw retained, no retry or duration change'


def cross_result(primary, longer):
    import NativeApplicationQualification as qualification
    assert set(primary) == set(longer) == set(LANES)
    checks = {'fixture': primary['x64']['fixture'] == primary['ARM64']['fixture'],
              'long_fixture': longer['x64']['fixture'] == longer['ARM64']['fixture'] == primary['x64']['fixture'],
              'long_exports': longer['x64']['files'] == longer['ARM64']['files']}
    for label in ('mixed-repair1-w1', 'mixed-repair1-w4'):
        checks[label + '-exports'] = primary['x64']['cases'][label]['files'] == primary['ARM64']['cases'][label]['files']
    decisions = {}
    for lane in LANES:
        actual, duration = analyze_report(longer[lane])
        decisions[lane] = qualify(qualification.mixed_analysis(primary[lane]), actual, duration['eligible'])
    result = {'schema': 2, 'status': 'PASS' if all(checks.values()) else 'FAIL', 'checks': checks,
        'native_timing_status': [primary[lane]['status'] for lane in LANES],
        'native_confirmation_status': [longer[lane]['analysis']['status'] for lane in LANES],
        'qualification': decisions, 'scope': 'Exact raw primary and fixed mandatory long corpus/exports; original REVIEW retained'}
    return result


def cross(folder, output):
    primary = {lane: load(folder / lane / 'mixed-codec-timing.json') for lane in LANES}
    longer = {lane: load(folder / lane / 'mixed-confirmation' / REPORT) for lane in LANES}
    result = cross_result(primary, longer)
    save(output, result)
    assert result['status'] == 'PASS' and all(accepted(value) for value in result['qualification'].values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    run_parser = sub.add_parser('run')
    run_parser.add_argument('--producer', type=Path, required=True)
    run_parser.add_argument('--root', type=Path, required=True)
    run_parser.add_argument('--arch', choices=LANES, required=True)
    cross_parser = sub.add_parser('cross')
    cross_parser.add_argument('--root', type=Path, required=True)
    cross_parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    if args.action == 'run': run(args.producer.resolve(), args.root.resolve(), args.arch)
    else: cross(args.root.resolve(), args.report.resolve())


if __name__ == '__main__':
    main()
