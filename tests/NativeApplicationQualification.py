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

import NativeApplicationActiveStop as active_stop
import NativeApplicationTiming as timing
import NativeApplicationValidationTiming as mixed

ROOT = Path(__file__).resolve().parents[1]
LANES = ('portable', 'x64', 'ARM64')
PIN = 'a3b71686340c479512bf4e1a47ba5fc873fcc6d7'
PASS = 'PASS_NATIVE_APPLICATION_QUALIFICATION'
ARTIFACT = 'native-application-qualification'
PENDING = 'UNQUALIFIED_NATIVE_RESULTS'
PRIMARY_RECEIPT = 'qualification/mixed-primary-execution.json'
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
    'recovery.json', 'active-stop.json', 'timing-control.json', 'mixed-codec-timing.json') + tuple(
    key + '-stop-status.txt' for key in active_stop.TRIALS)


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


def timing_root(lane):
    identity = context()
    return f"D:/jpegsnoop-ci/timing-{identity['run_id']}-{identity['run_attempt']}-{lane}"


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


def reanalyze_case(case, repeats, outputs, *, expected_blocks=timing.BLOCKS):
    for block, rows in [(-1, case['warmup']), *enumerate(case['blocks'])]:
        assert [row['role'] for row in rows] == list(timing.plan(block))
        assert [row['position'] for row in rows] == list(range(4))
        for row in rows:
            calls = row['invocations']
            assert len(calls) == repeats and row['seconds'] == sum(one['seconds'] for one in calls)
            for one in calls:
                timing.native.verify_memory(one['memory'], timing.LIMIT, one['process_seconds'])
                assert one['exact_outputs_checked'] is True and one['outputs'] == outputs
                assert all(math.isfinite(one[key]) and one[key] > 0 for key in ('seconds', 'process_seconds'))
    actual = timing.analyze(case['blocks'], expected_blocks=expected_blocks)
    assert all(case[key] == value for key, value in actual.items()), 'stored timing analysis differs from raw blocks'
    return actual


def jpeg_qualification(report):
    assert set(report['cases']) == {name for name, *_ in timing.CASES}
    assert set(report['longer_confirmations']) == set(timing.CONFIRMATIONS)
    assert report['confirmation_plan']['revision'] == timing.CONFIRMATION_REVISION
    assert report['confirmation_plan']['cases'] == list(timing.CONFIRMATIONS)
    assert report['confirmation_plan']['order'] == 'block/repetition/position'
    assert report['confirmation_plan']['direct_scored_blocks'] == timing.DIRECT_BLOCKS
    assert report['confirmation_plan']['complete_processes_per_observation'] == timing.CONFIRMATION_REPEATS
    original, longer = {}, {}
    for name, repair, workers, size in timing.CASES:
        for collection, destination in (('cases', original), ('longer_confirmations', longer)):
            if collection == 'longer_confirmations' and name not in timing.CONFIRMATIONS:
                continue
            repeats = 1 if collection == 'cases' else timing.CONFIRMATION_REPEATS[name]
            case = report[collection][name]
            assert case['repair'] is repair and case['workers'] == workers and len(case['inputs']) == size
            assert len(case['files']) == size * 4
            assert set(case['reports']) == {path + '_report.txt' for path in case['inputs']}
            assert all(row['bytes'] > 0 and re.fullmatch('[0-9a-f]{64}', row['sha256'])
                       for row in case['reports'].values())
            identity = timing.report_identity(case['reports'])
            assert all(call['report_identity'] == identity for block in [case['warmup'], *case['blocks']]
                       for row in block for call in row['invocations'])
            assert case['reports'] == report['cases'][name]['reports']
            assert case['complete_processes_per_observation'] == repeats
            destination[name] = reanalyze_case(case, repeats, size * 4,
                expected_blocks=timing.DIRECT_BLOCKS.get(name, timing.BLOCKS))
            # Every process is bracketed by the original timer. Reconstruct
            # the actual order from monotonic times, including the warmup.
            previous = 0
            for rows in [case['warmup'], *case['blocks']]:
                for repetition in range(repeats):
                    for row in rows:
                        call = row['invocations'][repetition]
                        assert call['repetition'] == repetition
                        assert previous < call['start'] < call['end']
                        assert call['seconds'] == call['end'] - call['start']
                        previous = call['end']
    actual = timing.qualify(original, longer)
    assert report['qualification'] == actual
    expected_status = 'PASS' if all(value in ('PASS', 'PASS_LONGER_CONFIRMATION') for value in actual.values()) else 'REVIEW'
    assert report['status'] == expected_status
    assert expected_status == 'PASS', ('JPEG native timing did not qualify', actual)
    return actual


def preflight_jpeg():
    """Exercise the real collector with bounded synthetic raw timing records."""
    from copy import deepcopy
    expected = {'repair0-w1-24-input': 24, 'repair0-w4-24-input': 48,
        'repair0-w4-96-input': 16, 'repair0-w16-24-input': 48, 'repair0-w16-96-input': 16}
    direct = {'repair0-w1-96-input': 64, 'repair1-w4-24-input': 64, 'repair1-w4-96-input': 64}
    assert timing.CONFIRMATION_REVISION == 'JPEG_CONFIRMATION_V6'
    assert timing.DIRECT_BLOCKS == direct
    assert set(direct) == {name for name, *_ in timing.CASES} - set(expected)
    assert timing.CONFIRMATIONS == tuple(expected) and timing.CONFIRMATION_REPEATS == expected
    assert len(timing.CASES) == 8 and timing.BLOCKS == 8
    assert 4 * (len(timing.CASES) + sum(expected.values())) == 640
    assert 4 * (sum(direct.values()) + timing.BLOCKS * (len(expected) + sum(expected.values()))) == 5792
    specs = {name: (repair, workers, size) for name, repair, workers, size in timing.CASES}
    def case(name, repeats, *, slow=False, noisy=False):
        repair, workers, size = specs[name]
        result = {'repair': repair, 'workers': workers,
            'inputs': {str(i): None for i in range(size)},
            'files': {str(i): None for i in range(size * 4)},
            'reports': {f'{i}_report.txt': {'bytes': 1, 'sha256': 'a' * 64} for i in range(size)},
            'complete_processes_per_observation': repeats, 'blocks': []}
        identity = timing.report_identity(result['reports'])
        scored = direct.get(name, timing.BLOCKS)
        for block in range(-1, scored):
            rows, seen = [], dict.fromkeys(timing.ROLES, 0)
            for position, role in enumerate(timing.plan(block)):
                seconds = 1.1 if slow and role == 'candidate' else 1.0
                if noisy and seen[role]: seconds *= 1.2
                seen[role] += 1
                calls = []
                for repetition in range(repeats):
                    start = 1.0 + 2 * (((block + 1) * repeats + repetition) * 4 + position)
                    end = start + seconds
                    calls.append({'start': start, 'end': end, 'repetition': repetition,
                        'seconds': end - start, 'process_seconds': seconds * 0.9,
                        'memory': {'samples': 1, 'terminal_sample': True, 'elapsed_seconds': seconds * 0.9,
                                   'private_limit_bytes': timing.LIMIT, 'peak_private_bytes': 1024,
                                   'peak_pagefile_bytes': 1024, 'peak_working_set_bytes': 1024},
                        'outputs': size * 4, 'exact_outputs_checked': True, 'report_identity': identity})
                rows.append({'role': role, 'position': position, 'invocations': calls,
                    'seconds': sum(one['seconds'] for one in calls),
                    'process_seconds': sum(one['process_seconds'] for one in calls)})
            if block < 0: result['warmup'] = rows
            else: result['blocks'].append(rows)
        result.update(timing.analyze(result['blocks'], expected_blocks=scored))
        return result
    def finish(report):
        report['qualification'] = timing.qualify(report['cases'], report['longer_confirmations'])
        report['status'] = 'PASS' if all(value.startswith('PASS')
            for value in report['qualification'].values()) else 'REVIEW'
        return report
    good = finish({'confirmation_plan': {'revision': timing.CONFIRMATION_REVISION, 'order': 'block/repetition/position',
        'direct_scored_blocks': dict(direct),
        'cases': list(timing.CONFIRMATIONS), 'complete_processes_per_observation': dict(expected)},
        'cases': {name: case(name, 1) for name in specs},
        'longer_confirmations': {name: case(name, repeats) for name, repeats in expected.items()}})
    assert jpeg_qualification(good) == {name: 'PASS' for name in specs}
    added, fast = 'repair0-w4-96-input', 'repair0-w4-24-input'
    allowed = deepcopy(good)
    allowed['cases'][added] = case(added, 1, noisy=True)
    assert jpeg_qualification(finish(allowed))[added] == 'PASS_LONGER_CONFIRMATION'
    rejected = []
    def reject(label, report):
        try:
            jpeg_qualification(report)
        except AssertionError:
            rejected.append(label)
        else:
            raise AssertionError(('JPEG preflight accepted invalid evidence', label))
    for field, value in (('samples', 0), ('terminal_sample', False), ('peak_pagefile_bytes', timing.LIMIT + 1)):
        bad = deepcopy(good)
        bad['cases'][added]['warmup'][0]['invocations'][0]['memory'][field] = value
        reject('invalid memory ' + field, bad)
    for noisy in (False, True):
        bad = deepcopy(good); bad['cases'][added] = case(added, 1, slow=True, noisy=noisy)
        reject('primary slowdown veto noisy=' + str(noisy), finish(bad))
    bad = deepcopy(good); del bad['longer_confirmations'][added]
    reject('missing mandatory confirmation with primary PASS', bad)
    for label, options in (('control', {'noisy': True}), ('slowdown', {'slow': True})):
        bad = deepcopy(good); bad['longer_confirmations'][added] = case(added, expected[added], **options)
        reject('long ' + label + ' failure', finish(bad))
    bad = deepcopy(good); bad['confirmation_plan']['complete_processes_per_observation'][fast] = 4
    reject('wrong per-case plan count', bad)
    bad = deepcopy(good); del bad['confirmation_plan']['complete_processes_per_observation'][added]
    reject('missing plan case', bad)
    bad = deepcopy(good); bad['confirmation_plan']['complete_processes_per_observation']['unexpected'] = 4
    reject('extra plan case', bad)
    bad = deepcopy(good); bad['confirmation_plan']['complete_processes_per_observation'] = 4
    reject('historical scalar-four plan', bad)
    bad = deepcopy(good); bad['confirmation_plan']['complete_processes_per_observation'] = dict.fromkeys(expected, 4)
    bad['longer_confirmations'] = {name: case(name, 4) for name in expected}
    reject('deferred uniform-five-by-four data relabelled V6', finish(bad))
    bad = deepcopy(good); bad['longer_confirmations'][fast] = case(fast, 4)
    bad['longer_confirmations'][fast]['complete_processes_per_observation'] = expected[fast]
    reject('forged long count with four actual calls', finish(bad))
    bad = deepcopy(good); bad['longer_confirmations'][fast]['warmup'] = case(fast, 4)['warmup']
    reject('short warmup hidden by complete scored blocks', bad)
    bad = deepcopy(good); bad['longer_confirmations'][fast]['complete_processes_per_observation'] = 4
    reject('case count contradicts correct plan', bad)
    bad = deepcopy(good); bad['confirmation_plan']['revision'] = 'JPEG_CONFIRMATION_V3'
    reject('stale policy revision', bad)
    bad = deepcopy(good); bad['cases'][fast]['reports']['0_report.txt']['bytes'] = 2
    reject('modified JPEG report', bad)
    bad = deepcopy(good); bad['longer_confirmations'][fast]['warmup'][0]['invocations'][0]['report_identity'] = '0' * 64
    reject('unmatched JPEG warmup report', bad)
    bad = deepcopy(good); bad['confirmation_plan']['revision'] = 'JPEG_CONFIRMATION_V4'
    reject('prior V4 policy', bad)
    bad = deepcopy(good)
    bad['confirmation_plan']['complete_processes_per_observation'] = dict(zip(expected, (4, 16, 12, 16, 4)))
    reject('prior counts relabelled V6', bad)
    bad = deepcopy(good)
    for position, row in enumerate(bad['longer_confirmations'][fast]['warmup']):
        for repeat, call in enumerate(row['invocations']):
            call['start'] = 1.0 + 2 * (position * expected[fast] + repeat)
            call['end'] = call['start'] + call['seconds']
    reject('contiguous single-binary order', bad)
    bad = deepcopy(good); bad['longer_confirmations'][fast]['blocks'][7][3]['invocations'][-1]['end'] += 1
    reject('duration disagrees with timer', bad)
    bad = deepcopy(good); bad['confirmation_plan']['revision'] = 'JPEG_CONFIRMATION_V5'
    reject('prior V5 policy', bad)
    direct_case = 'repair0-w1-96-input'
    bad = deepcopy(good); bad['confirmation_plan']['direct_scored_blocks'][direct_case] = 8
    reject('old direct plan', bad)
    bad = deepcopy(good); bad['cases'][direct_case]['blocks'] = bad['cases'][direct_case]['blocks'][:8]
    reject('eight direct blocks relabelled as 64', bad)
    for label, options in (('control', {'noisy': True}), ('slowdown', {'slow': True})):
        bad = deepcopy(good); bad['cases'][direct_case] = case(direct_case, 1, **options)
        assert finish(bad)['qualification'][direct_case] == 'REVIEW'
        reject('direct ' + label + ' failure', bad)
    assert len(rejected) == 28
    print('JPEG V6 collector preflight PASS (2 positive, 28 rejection controls, synthetic raw only)')


def mixed_analysis(report):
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
    return actual


def mixed_qualification(report):
    actual = mixed_analysis(report)
    expected_status = 'PASS' if all(row['status'] == 'PASS' for row in actual.values()) else 'REVIEW'
    assert expected_status == 'PASS', ('mixed native timing did not qualify',
        {name: row['status'] for name, row in actual.items()})
    return actual


def primary_receipt(folder, lane, exit_code):
    """Retain the original command's actual exit, without qualifying a REVIEW."""
    assert lane in ('x64', 'ARM64') and exit_code in (0, 1)
    report = load(folder / 'mixed-codec-timing.json')
    actual = mixed_analysis(report)
    expected_exit = 0 if report['status'] == 'PASS' else 1
    assert exit_code == expected_exit, 'Original measurement exit disagrees with complete raw report'
    assert report['architecture'] == lane
    owner = load(folder / 'evidence/report.json')
    assert owner['status'] == 'PASS'
    assert report['ownership_report_sha256'] == info(folder / 'evidence/report.json')['sha256']
    paths = binary_paths(lane)
    binaries = {role: verify_binary(folder / paths[name], lane) for role, name in
                (('reference', 'LegacyForensic'), ('candidate', 'NativeApplicationBatchCli'))}
    assert report['harnesses'] == {role: value['sha256'] for role, value in binaries.items()}
    from P12HistoricalBaseline import input_manifest
    assert report['work_root'] == timing_root(lane) + '/mixed-codec-work'
    source = Path(report['work_root']) / 'inputs'
    assert input_manifest(source) == report['fixture']['inputs']
    assert set(report['fixture']['inputs']) == {f'mixed{i:04}.bin' for i in range(mixed.COUNT)}
    target = folder / 'qualification/mixed-inputs'
    assert not target.exists()
    shutil.copytree(source, target)
    assert input_manifest(target) == report['fixture']['inputs']
    value = {'schema': 1, 'status': 'PRIMARY_TIMING_COLLECTED_ONLY', 'context': context(),
        'lane': lane, 'actual_exit_code': exit_code, 'primary_status': report['status'],
        'report': info(folder / 'mixed-codec-timing.json'), 'analysis': actual,
        'method': info(ROOT / 'tests/NativeApplicationValidationTiming.py'),
        'binaries': binaries, 'inputs': input_manifest(target)}
    save(folder / PRIMARY_RECEIPT, value)
    return value


def verify_primary_receipt(folder, lane, report, binaries):
    receipt = load(folder / PRIMARY_RECEIPT)
    assert receipt['schema'] == 1 and receipt['status'] == 'PRIMARY_TIMING_COLLECTED_ONLY'
    assert receipt['context'] == context() and receipt['lane'] == lane
    assert receipt['report'] == info(folder / 'mixed-codec-timing.json')
    assert receipt['primary_status'] == report['status']
    assert receipt['actual_exit_code'] == (0 if report['status'] == 'PASS' else 1)
    assert receipt['analysis'] == mixed_analysis(report)
    assert receipt['method'] == info(ROOT / 'tests/NativeApplicationValidationTiming.py')
    assert receipt['binaries'] == {role: binaries[name]['identity'] for role, name in
                                 (('reference', 'LegacyForensic'), ('candidate', 'NativeApplicationBatchCli'))}
    from P12HistoricalBaseline import input_manifest
    assert receipt['inputs'] == report['fixture']['inputs'] == input_manifest(folder / 'qualification/mixed-inputs')
    return receipt


def report_checks(folder, lane, binaries, *, pending=False):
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
    active_stop.verify_evidence(folder, stop)
    assert stop['ownership_report_sha256'] == info(folder / 'evidence/report.json')['sha256']
    jpeg = load(folder / 'timing-control.json'); codec = load(folder / 'mixed-codec-timing.json')
    assert jpeg['work_root'] == timing_root(lane) + '/timing-work'
    assert codec['work_root'] == timing_root(lane) + '/mixed-codec-work'
    for timed in (jpeg, codec):
        assert timed['architecture'] == lane
        assert timed['ownership_report_sha256'] == info(folder / 'evidence/report.json')['sha256']
        assert timed['harnesses'] == {role: binaries[name]['identity']['sha256'] for role, name in
            (('reference', 'LegacyForensic'), ('candidate', 'NativeApplicationBatchCli'))}
    assert jpeg['reference_pin'] == PIN
    assert jpeg['methodology_sha256'] == info(ROOT / 'tests/P12HistoricalTimingControl.py')['sha256']
    assert stop['historical_oracle_sha256'] == info(ROOT / 'tests/P12HistoricalActiveStop.py')['sha256']
    mixed_result = mixed_qualification(codec) if not pending else {
        'status': PENDING, 'primary': mixed_analysis(codec),
        'actual_exit_code': verify_primary_receipt(folder, lane, codec, binaries)['actual_exit_code']}
    return {'ownership': 'PASS', 'behavior_groups': len(BEHAVIOR), 'cli_cases': len(CLI_CASES),
        'validation_cases': 14, 'validation_workers': 128, 'recovery_groups': len(RECOVERY),
        'active_stop_cases': len(stopped), 'jpeg': jpeg_qualification(jpeg), 'mixed': mixed_result}


def finish(folder, lane, *, pending=False):
    assert not pending or lane in ('x64', 'ARM64')
    result = {'schema': 2 if pending else 1, 'status': 'BLOCKED', 'lane': lane,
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
    reports = COMMON_REPORTS + (() if lane == 'portable' else NATIVE_REPORTS) + ((PRIMARY_RECEIPT,) if pending else ())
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
    result['checks'] = retain('required_reports', lambda: report_checks(folder, lane, result['binaries'], pending=pending))
    if not result['errors']:
        result['status'] = PENDING if pending else 'PASS_NATIVE_APPLICATION_LANE'
    save(folder / 'qualification/after.json', result)
    return result


def verify_lane_header(before, after, lane, expected_context, expected_sources, *, pending=False):
    assert not pending or lane in ('x64', 'ARM64')
    assert before['status'] == 'BOUND_BEFORE_BUILD' and after['status'] == (PENDING if pending else 'PASS_NATIVE_APPLICATION_LANE')
    assert after['previous_job_status'] == 'success'
    assert before['schema'] == 1 and after['schema'] == (2 if pending else 1) and before['lane'] == after['lane'] == lane
    assert before['context'] == after['context'] == expected_context
    assert before['sources'] == after['sources'] == expected_sources
    assert before['time_ns'] < after['time_ns']
    assert after['errors'] == [] and set(after['binaries']) == set(binary_paths(lane))
    for name, row in after['binaries'].items():
        assert row['compiled_path'] == binary_paths(lane)[name]
        expected = 'qualification/binaries/' + name if lane == 'portable' else row['compiled_path']
        assert row['retained_path'] == expected


def replay_lane(folder, lane, expected_context, expected_sources, *, pending=False):
    before = load(folder / 'qualification/before.json'); after = load(folder / 'qualification/after.json')
    verify_lane_header(before, after, lane, expected_context, expected_sources, pending=pending)
    assert after['before'] == info(folder / 'qualification/before.json')
    for name, row in after['binaries'].items():
        assert row['compiled_path'] == binary_paths(lane)[name]
        expected = 'qualification/binaries/' + name if lane == 'portable' else row['compiled_path']
        assert row['retained_path'] == expected
        assert verify_binary(folder / expected, lane) == row['identity']
    required = set(COMMON_REPORTS + (() if lane == 'portable' else NATIVE_REPORTS) + ((PRIMARY_RECEIPT,) if pending else ()))
    build = {'qualification/build/' + name for name in ('configure.log', 'build.log', 'CMakeCache.txt')}
    if lane != 'portable': build.add('qualification/build/build.ninja')
    assert set(after['files']) == required | build
    assert all(info(folder / name) == identity for name, identity in after['files'].items())
    assert report_checks(folder, lane, after['binaries'], pending=pending) == after['checks']
    if not pending:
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


def verify_original_bundle(folder):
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


def collect_confirmed(folder, out):
    """Only this fresh full join can turn unqualified producer inputs into a PASS."""
    import NativeApplicationMixedConfirmation as confirmation
    assert not out.exists(), 'fresh qualification bundle required'
    result = {'schema': 2, 'status': 'BLOCKED', 'release_ready': False, 'context': context(),
        'source_sha': revision(), 'sources': sources(), 'lanes': {}, 'cross_reports': {}, 'errors': [],
        'policy': confirmation.policy(),
        'scope': 'Fresh ownership/JPEG plus unchanged primary mixed and one mandatory fixed long w4 cohort per architecture; primary REVIEW retained'}
    result['workflow_status'] = {name: os.environ.get(variable) for name, variable in (
        ('native', 'OWNERSHIP_NATIVE_RESULT'), ('portable', 'OWNERSHIP_PORTABLE_RESULT'),
        ('confirmation', 'OWNERSHIP_CONFIRMATION_RESULT'), ('cross_previous_steps', 'OWNERSHIP_UPSTREAM_STATUS'))}
    if any(value != 'success' for value in result['workflow_status'].values()):
        result['errors'].append({'check': 'workflow_status', 'value': result['workflow_status']})
    out.mkdir(parents=True)
    primary_reports, long_reports = {}, {}
    for lane in LANES:
        try:
            lane_folder = folder / lane
            producer = replay_lane(lane_folder, lane, result['context'], result['sources'], pending=lane != 'portable')
            for name in ('before.json', 'after.json'):
                target = out / lane / name; target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(lane_folder / 'qualification' / name, target)
            if lane == 'portable':
                result['lanes'][lane] = producer
                continue
            primary = load(lane_folder / 'mixed-codec-timing.json')
            long_folder = lane_folder / 'mixed-confirmation'
            checked = confirmation.verify(long_folder, lane, result['context'], result['sources'], producer, primary)
            assert confirmation.accepted(checked['qualification']), ('mixed qualification blocked', checked['qualification'])
            destination = out / lane / 'confirmation'; destination.mkdir()
            for name in ('before.json', 'after.json', 'plan.json', 'primary.json', confirmation.REPORT):
                shutil.copyfile(long_folder / name, destination / name)
            shutil.copyfile(lane_folder / PRIMARY_RECEIPT, out / lane / 'primary-execution.json')
            result['lanes'][lane] = {'status': 'PASS_NATIVE_APPLICATION_LANE', 'producer': producer,
                'confirmation': checked, 'mixed_qualification': checked['qualification'],
                'primary_execution': info(out / lane / 'primary-execution.json')}
            primary_reports[lane] = primary
            long_reports[lane] = load(long_folder / confirmation.REPORT)
        except Exception:
            result['errors'].append({'lane': lane, 'traceback': traceback.format_exc()})
    for name in CROSS:
        try:
            report = load(folder / name)
            assert report['status'] == 'PASS'
            if name == 'cross-mixed-codecs.json':
                assert report == confirmation.cross_result(primary_reports, long_reports)
                assert all(confirmation.accepted(value) for value in report['qualification'].values())
            else:
                if 'native_timing_status' in report: assert report['native_timing_status'] == ['PASS', 'PASS']
                if 'native_status' in report: assert report['native_status'] == ['PASS', 'PASS']
            result['cross_reports'][name] = info(folder / name)
            shutil.copyfile(folder / name, out / name)
        except Exception:
            result['errors'].append({'cross': name, 'traceback': traceback.format_exc()})
    if not result['errors'] and set(result['lanes']) == set(LANES) and set(result['cross_reports']) == set(CROSS):
        result['status'] = PASS
    save(out / 'qualification.json', result)
    if result['status'] == PASS:
        # The published compact record must itself replay the mixed decision.
        verify_bundle(out)
    return result


def verify_bundle(folder):
    """Final consumers accept only the prospective v2 full join, never a seal."""
    import NativeApplicationMixedConfirmation as confirmation
    report = load(folder / 'qualification.json')
    assert report['schema'] == 2 and report['status'] == PASS and report['release_ready'] is False
    assert report['context'] == context() and report['source_sha'] == revision() and report['sources'] == sources()
    assert report['policy'] == confirmation.policy()
    assert report['workflow_status'] == {'native': 'success', 'portable': 'success', 'confirmation': 'success', 'cross_previous_steps': 'success'}
    assert report['errors'] == [] and set(report['lanes']) == set(LANES) and set(report['cross_reports']) == set(CROSS)
    primary_reports, long_reports = {}, {}
    for lane, row in report['lanes'].items():
        before = load(folder / lane / 'before.json'); after = load(folder / lane / 'after.json')
        verify_lane_header(before, after, lane, report['context'], report['sources'], pending=lane != 'portable')
        producer = row if lane == 'portable' else row['producer']
        assert producer['status'] == after['status']
        assert producer['before'] == after['before'] == info(folder / lane / 'before.json')
        assert producer['after'] == info(folder / lane / 'after.json')
        assert producer['checks'] == after['checks'] and producer['binaries'] == after['binaries'] and producer['reports'] == after['files']
        if lane == 'portable':
            verify_checks(lane, producer['checks'])
            continue
        assert row['status'] == 'PASS_NATIVE_APPLICATION_LANE' and producer['status'] == PENDING
        checks = producer['checks']
        assert set(checks) == {'ownership', 'behavior_groups', 'cli_cases', 'validation_cases', 'validation_workers', 'recovery_groups', 'active_stop_cases', 'jpeg', 'mixed'}
        assert checks['ownership'] == 'PASS' and checks['behavior_groups'] == len(BEHAVIOR)
        assert checks['cli_cases'] == len(CLI_CASES) and checks['validation_cases'] == 14 and checks['validation_workers'] == 128
        assert checks['recovery_groups'] == len(RECOVERY) and checks['active_stop_cases'] == 8
        assert set(checks['jpeg']) == {name for name, *_ in timing.CASES}
        assert all(value in ('PASS', 'PASS_LONGER_CONFIRMATION') for value in checks['jpeg'].values())
        confirmation_folder = folder / lane / 'confirmation'
        cb = load(confirmation_folder / 'before.json'); ca = load(confirmation_folder / 'after.json')
        confirmation.verify_binding(cb, ca, lane, report['context'], report['sources'], producer)
        recorded = row['confirmation']
        assert recorded['status'] == confirmation.PENDING
        assert recorded['before'] == ca['before'] == info(confirmation_folder / 'before.json')
        assert recorded['after'] == info(confirmation_folder / 'after.json')
        assert recorded['files'] == ca['files'] == {name: info(confirmation_folder / name) for name in ('plan.json', 'primary.json', confirmation.REPORT)}
        assert cb['primary'] == ca['files']['primary.json'] == producer['reports']['mixed-codec-timing.json']
        primary = load(confirmation_folder / 'primary.json'); longer = load(confirmation_folder / confirmation.REPORT)
        primary_reports[lane] = primary; long_reports[lane] = longer
        assert primary['architecture'] == longer['architecture'] == lane and longer['context'] == report['context']
        assert longer['primary'] == ca['files']['primary.json'] and longer['plan'] == ca['files']['plan.json']
        assert longer['fixture'] == primary['fixture'] and longer['harnesses'] == primary['harnesses']
        assert longer['files'] == primary['cases']['mixed-repair1-w4']['files']
        assert load(confirmation_folder / 'plan.json') == {'context': report['context'], 'policy': confirmation.policy(),
            'fixture': primary['fixture'], 'harnesses': primary['harnesses'], 'primary': ca['files']['primary.json'],
            'methods': {name: report['sources']['tests/' + name] for name in
                ('NativeApplicationTiming.py', 'NativeApplicationValidationTiming.py', 'WindowsNativeBatchRegression.py', 'NativeApplicationMixedConfirmation.py')}}
        binaries = {role: producer['binaries'][name]['identity'] for role, name in
                    (('reference', 'LegacyForensic'), ('candidate', 'NativeApplicationBatchCli'))}
        assert cb['binaries'] == ca['binaries'] == recorded['binaries'] == binaries
        assert primary['harnesses'] == {role: value['sha256'] for role, value in binaries.items()}
        primary_actual = mixed_analysis(primary)
        longer_actual, duration = confirmation.analyze_report(longer)
        decision = confirmation.qualify(primary_actual, longer_actual, duration['eligible'])
        assert confirmation.accepted(decision)
        assert checks['mixed']['status'] == PENDING and checks['mixed']['primary'] == primary_actual
        assert row['mixed_qualification'] == recorded['qualification'] == decision
        assert recorded['primary'] == primary_actual and recorded['confirmation'] == longer_actual and recorded['duration_eligibility'] == duration
        execution = load(folder / lane / 'primary-execution.json')
        assert row['primary_execution'] == producer['reports'][PRIMARY_RECEIPT] == info(folder / lane / 'primary-execution.json')
        assert execution['schema'] == 1 and execution['status'] == 'PRIMARY_TIMING_COLLECTED_ONLY'
        assert execution['context'] == report['context'] and execution['lane'] == lane
        assert execution['report'] == ca['files']['primary.json'] and execution['analysis'] == primary_actual
        assert execution['actual_exit_code'] == checks['mixed']['actual_exit_code'] == (0 if primary['status'] == 'PASS' else 1)
        assert execution['primary_status'] == primary['status'] and execution['inputs'] == primary['fixture']['inputs']
        assert execution['binaries'] == binaries and execution['method'] == report['sources']['tests/NativeApplicationValidationTiming.py']
    for name, identity in report['cross_reports'].items():
        assert info(folder / name) == identity
        cross = load(folder / name)
        assert cross['status'] == 'PASS'
        if name == 'cross-mixed-codecs.json':
            assert cross == confirmation.cross_result(primary_reports, long_reports)
            assert all(confirmation.accepted(value) for value in cross['qualification'].values())
        else:
            if 'native_timing_status' in cross: assert cross['native_timing_status'] == ['PASS', 'PASS']
            if 'native_status' in cross: assert cross['native_status'] == ['PASS', 'PASS']
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('begin', 'finish', 'seal', 'primary-exit', 'collect', 'collect-confirmed', 'verify'))
    parser.add_argument('--folder', type=Path, required=True)
    parser.add_argument('--lane', choices=LANES)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--exit-code', type=int)
    args = parser.parse_args()
    folder = args.folder.resolve()
    if args.action == 'begin': result = begin(folder, args.lane)
    elif args.action == 'primary-exit': result = primary_receipt(folder, args.lane, args.exit_code)
    elif args.action == 'seal': result = finish(folder, args.lane, pending=True)
    elif args.action == 'finish': result = finish(folder, args.lane)
    elif args.action == 'collect': result = collect(folder, args.out.resolve())
    elif args.action == 'collect-confirmed': result = collect_confirmed(folder, args.out.resolve())
    else: result = verify_bundle(folder)
    print(json.dumps({key: result[key] for key in ('status', 'source_sha', 'lane', 'errors') if key in result}))
    if args.action == 'finish': assert result['status'] == 'PASS_NATIVE_APPLICATION_LANE'
    if args.action == 'seal': assert result['status'] == PENDING
    if args.action in ('collect', 'collect-confirmed', 'verify'): assert result['status'] == PASS
    if args.action in ('collect', 'collect-confirmed') and 'GITHUB_OUTPUT' in os.environ:
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
            output.write('source_sha=' + result['source_sha'] + '\nqualification_status=' + result['status'] +
                         '\nqualification_artifact=' + ARTIFACT + '\n')


if __name__ == '__main__': main()
