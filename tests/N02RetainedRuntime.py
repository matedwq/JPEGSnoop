#!/usr/bin/env python3
"""Prospective four-mode admission for immutable corrected-source products.

The fixed original schedule and arithmetic are retained. Inputs and owned work
are placed on D:, while source, executables, controllers and retained evidence
remain on C:. Old failed observations and the intervening C/D diagnostics are
not imported as new measurements. This module never creates a selected EXE.
"""
from __future__ import annotations

import argparse
import collections
import copy
import json
import math
import os
from pathlib import Path, PureWindowsPath
import shutil
import sys
import tempfile
import time
import traceback

import N02DiagnosticRetention as retention
import N02FreshRuntime as fresh
import N02MeasurementDiagnostics as diagnostic
import N02PerformanceFrozen as frozen
import N02PerformanceIsolation as schedule
import N62Evidence as evidence
import N02RuntimeQualification as arithmetic
import N02StableComparison as stable
import P6NativeProductPgo as p6
import P7ProductBatch as batch

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = 'N62-RETAINED-FOUR-MODE-RUNTIME-1'
PRODUCER = {
    'repository': 'matedwq/JPEGSnoop',
    'commit': '8ba09e9c6951db70f2061725c38dda0dabf25e48',
    'run_id': 51944090409, 'run_attempt': 1,
}
DIAGNOSTIC_BASIS = {
    'commit': '935b6a85c43d0bd74350500defd25af8c2f493b8',
    'run_id': 51968605446, 'run_attempt': 1,
    'diagnostic_rows_reused': False,
}
ROLES = schedule.ROLES
PLAN = schedule.PLAN
WARMUP = schedule.WARMUP
MODES = p6.MODES
REPEATS = arithmetic.REPEATS
MODE_COMPLETE = 'RETAINED_RUNTIME_MODE_COMPLETE'
MODE_BLOCKED = 'BLOCKED_RETAINED_RUNTIME_MODE'
REPLAY_COMPLETE = 'PASS_RETAINED_RUNTIME_MODE_EVIDENCE_REPLAY'
REPLAY_BLOCKED = 'PASS_BLOCKED_RETAINED_RUNTIME_EVIDENCE_REPLAY'
FOLLOWUP = ['exact-ordinary-functional', 'exact-ordinary-ui',
            'native-ownership-and-original-stop', 'owner-dpi', 'remaining-release-gates']
OBSERVER_FILES = (
    'tests/P6NativeProductPgo.py', 'tests/N02PerformanceFrozen.py',
    'tests/N02FreshRuntime.py', 'tests/N02RuntimeQualification.py',
    'tests/N02MeasurementDiagnostics.py', 'tests/N02DiagnosticRetention.py',
    'tests/NativeUiDesktopRunner.cpp',
)


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def mode_spec(mode):
    return next(row for row in MODES if row[0] == mode)


def plan(mode):
    mode_spec(mode)
    rows = []
    for position, role in enumerate(ROLES):
        rows.append({'sequence': len(rows), 'phase': 'baseline', 'role': role,
                     'block': -2, 'position': position, 'repeat': 0,
                     'relative': 'baseline/' + role})
    for block, order in enumerate((WARMUP,) + PLAN, -1):
        for position, role in enumerate(order):
            for repeat in range(REPEATS[mode]):
                rows.append({'sequence': len(rows),
                             'phase': 'warmup' if block == -1 else 'measured',
                             'role': role, 'block': block, 'position': position,
                             'repeat': repeat,
                             'relative': f'timing/b{block}-p{position}-s{repeat}'})
    assert len(rows) == (255 if mode == 'mixed-repair-4' else 171)
    return rows


def run_valid(value, current=True):
    assert set(value) == {'repository', 'run_id', 'run_attempt', 'commit'}
    assert value['repository'] == PRODUCER['repository']
    assert type(value['run_id']) is int and value['run_id'] > 0
    assert type(value['run_attempt']) is int and value['run_attempt'] > 0
    assert value['run_id'] not in (PRODUCER['run_id'], DIAGNOSTIC_BASIS['run_id'])
    assert value['commit'] == evidence.revision()
    if current and os.environ.get('GITHUB_ACTIONS') == 'true':
        assert value == evidence.run_identity(), 'foreign measurement workflow run or attempt'


def source_identities():
    return {name: batch.info(ROOT / name) for name in OBSERVER_FILES}


def no_selection(value):
    assert all(value[key] is False for key in
               ('runtime_qualified', 'full_product_qualified', 'release_ready', 'selection_changed'))


def ordinary(folder, image, fixture, workers, repair):
    actual = frozen.observation(folder, image, fixture, workers, repair)
    fresh.completion(actual, folder, fixture, workers)
    job = load(folder.with_suffix('.job.json'))
    assert job['fixture'] == fixture and job['workers'] == workers and job['repair'] is repair
    assert job['training_diagnostics'] is False
    assert folder.with_suffix('.controller.log').is_file()
    return actual


def retain_actual(work, folder, blobs, observed, row):
    exports = work / 'exports'
    if not exports.is_dir():
        row['retention'] = {'status': 'UNAVAILABLE_NO_EXPORT_DIRECTORY'}
        return None
    attribution = (
        'CURRENT_SUCCESS' if observed is not None and observed.get('status') == 'PASS' else
        'CURRENT_FAILED_OBSERVATION' if observed is not None and 'partial_exports' in observed else
        'UNATTRIBUTED')
    if row['cleanup']['status'] != 'PROVEN':
        attribution = 'UNATTRIBUTED'
    started = time.perf_counter()
    try:
        files, costs = retention.retain_unique_with_costs(exports, blobs)
        path = folder / 'retained-exports.json'
        batch.save(path, {'attribution': attribution, 'exports': files, 'costs': costs})
        row['retention'] = {'status': 'PASS_ACTUAL_BYTE_RETENTION',
                            'receipt': batch.info(path), 'attribution': attribution}
        return files
    except BaseException as error:
        row['retention'] = {'status': 'FAIL_ACTUAL_BYTE_RETENTION',
                            'attribution': attribution, 'error': traceback.format_exc()}
        if isinstance(error, KeyboardInterrupt):
            row['interrupted'] = True
        return None
    finally:
        row['clocks']['retention_wall'] = time.perf_counter() - started


# The short mixed batches write thousands of files repeatedly. Separate
# successive bursts on the same volume, including baseline and warmup. Never
# branch on the role, the previous result or the machine's instantaneous load.
MIXED_GAP_NS = 2_000_000_000


def before_invocation(mode):
    if mode != 'mixed-repair-4':
        return 0
    started = time.monotonic_ns()
    deadline = started + MIXED_GAP_NS
    while (remaining := deadline - time.monotonic_ns()) > 0:
        time.sleep(remaining / 1_000_000_000)
    return time.monotonic_ns() - started


def verify_gap(mode, elapsed):
    assert type(elapsed) is int
    if mode == 'mixed-repair-4':
        assert elapsed >= MIXED_GAP_NS == 2_000_000_000
    else:
        assert elapsed == 0


def collect_observation(out, report, descriptor, fixture, work, inputs, volume_paths):
    _, kind, workers, repair = mode_spec(report['mode'])
    folder = out / descriptor['relative']
    # Outside the desktop observer and every invocation clock. The actual
    # measurement is still the raw product interval with no time subtracted.
    gap = before_invocation(report['mode'])
    verify_gap(report['mode'], gap)
    row = {
        **descriptor, 'status': 'RUNNING', 'interrupted': False, 'pre_invocation_gap_ns': gap,
        'clocks': {'invoke_wall': None, 'retention_wall': None, 'validation_wall': None},
        'invocation_error': None, 'validation_error': None, 'measurement': None,
        'retention': {'status': 'NOT_STARTED'}, 'volume_before': diagnostic.volumes(volume_paths),
    }
    batch.save(folder.with_suffix('.runtime.json'), row)
    returned = None
    started = time.perf_counter()
    try:
        assert all(row['volume_before'][drive]['status'] == 'AVAILABLE' for drive in ('C', 'D')), 'volume unavailable before invocation'
        returned = p6.invoke(out / 'binding/controller.exe',
                             out / 'binding' / (descriptor['role'] + '.exe'),
                             inputs / kind, fixture[kind], work, folder, workers, repair)
    except BaseException as error:
        row['invocation_error'] = traceback.format_exc()
        row['interrupted'] = isinstance(error, KeyboardInterrupt)
    finally:
        row['clocks']['invoke_wall'] = time.perf_counter() - started
    folder.mkdir(parents=True, exist_ok=True)
    observed, identity, read_state = diagnostic.capture_observation(folder)
    row.update(observation=identity, observation_read=read_state,
               sidecars=diagnostic.sidecars(folder), cleanup=diagnostic.cleanup(folder, observed),
               source_unchanged_observed=diagnostic.observed_source_unchanged(observed))
    batch.save(folder.with_suffix('.runtime.json'), row)
    retained = retain_actual(work, folder, out / 'blobs', observed, row)
    started = time.perf_counter()
    try:
        if row['interrupted']:
            row['status'] = 'INTERRUPTED'
        elif observed is None:
            row['status'] = 'FAIL_MISSING_OR_UNREADABLE_OBSERVATION'
        elif observed.get('status') == 'FAIL':
            diagnostic.partial_observation(folder, observed,
                report['binding']['binaries'][descriptor['role']], fixture[kind], workers, repair)
            if row['retention'].get('attribution') == 'CURRENT_FAILED_OBSERVATION' and retained is not None:
                assert retained == observed['partial_exports']
            row['status'] = 'FAIL_PRODUCT_OR_OBSERVER'
        else:
            actual = ordinary(folder, report['binding']['binaries'][descriptor['role']],
                              fixture[kind], workers, repair)
            assert returned is not None and not row['invocation_error']
            assert actual == {key: value for key, value in returned.items() if key != 'desktop'}
            assert row['cleanup']['status'] == 'PROVEN' and row['source_unchanged_observed']
            assert row['retention']['status'] == 'PASS_ACTUAL_BYTE_RETENTION'
            assert row['retention']['attribution'] == 'CURRENT_SUCCESS'
            assert retained == actual['exports']
            comparable = p6.comparable(actual)
            if descriptor['phase'] == 'baseline':
                if report['baseline']:
                    assert comparable == report['baseline']['stable'], 'ordinary baseline outputs differ'
            else:
                assert comparable == report['baseline'][descriptor['role']], 'timed outputs differ from baseline'
            row['measurement'] = actual['measurement']
            row['status'] = 'PASS'
    except BaseException as error:
        row['status'] = 'FAIL_VALIDATION'
        row['validation_error'] = traceback.format_exc()
        if isinstance(error, KeyboardInterrupt):
            row['interrupted'] = True
    finally:
        row['clocks']['validation_wall'] = time.perf_counter() - started
    row['volume_after'] = diagnostic.volumes(volume_paths)
    if any(row['volume_after'][drive]['status'] != 'AVAILABLE' for drive in ('C', 'D')):
        row['status'] = 'FAIL_VOLUME_AVAILABILITY'
    if row['retention']['status'] != 'PASS_ACTUAL_BYTE_RETENTION' and row['status'] == 'PASS':
        row['status'] = 'FAIL_ACTUAL_BYTE_RETENTION'
    if row['status'] == 'PASS' and descriptor['phase'] == 'baseline':
        report['baseline'][descriptor['role']] = comparable
    row['may_continue'] = row['status'] == 'PASS'
    batch.save(folder.with_suffix('.runtime.json'), row)
    return row


def cells(rows, mode):
    expected = plan(mode)
    assert len(rows) == len(expected)
    assert all(row['status'] == 'PASS' and all(row[key] == value for key, value in descriptor.items())
               for row, descriptor in zip(rows, expected, strict=True))
    all_blocks = []
    for block, order in enumerate((WARMUP,) + PLAN, -1):
        positions = []
        for position, role in enumerate(order):
            selected = [row for row in rows if row['block'] == block and row['position'] == position]
            assert len(selected) == REPEATS[mode]
            assert [row['repeat'] for row in selected] == list(range(REPEATS[mode]))
            assert all(row['role'] == role for row in selected)
            observations = [{'relative': row['relative'], 'observation': row['observation'],
                             **row['measurement']} for row in selected]
            positions.append({'role': role, 'position': position,
                              'seconds': sum(value['seconds'] for value in observations),
                              'observations': observations})
        all_blocks.append(positions)
    return all_blocks[0], all_blocks[1:]


def collect_mode(out, assets, verifier, corpus, arch, mode, drive_root):
    assert os.name == 'nt' and os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    source, run = evidence.scope(), evidence.run_identity()
    run_valid(run)
    for path in (ROOT, out, assets, verifier, corpus):
        assert PureWindowsPath(str(path)).drive.upper() == 'C:', ('C: evidence/source required', str(path))
    assert PureWindowsPath(str(drive_root)).drive.upper() == 'D:' and not drive_root.exists()
    fixture = arithmetic.corpus(corpus)
    fresh.training_disjoint(load(assets / 'profile/training-input/fixtures.json'), fixture)
    out.mkdir(parents=True, exist_ok=False)
    binding = evidence.bind(out, assets, arch, verifier)
    (out / 'blobs').mkdir()
    placement = {'inputs': str(drive_root / 'inputs'), 'work': str(drive_root / 'owned-work'),
                 'evidence': str(out), 'collector': str(ROOT), 'canonical': str(corpus)}
    volume_paths = {'C': out, 'D': drive_root}
    before = diagnostic.volumes(volume_paths)
    input_bytes = sum(value['bytes'] for group in fixture.values() for value in group['inputs'].values())
    report = {
        'schema': SCHEMA, 'status': 'PREPARING', 'commit': evidence.revision(), 'arch': arch, 'mode': mode,
        'measurement_run': run, 'source': source, 'binding': binding, 'producer': evidence.context(),
        'producer_status_preserved': 'PASS_EXPERIMENT', 'diagnostic_basis': DIAGNOSTIC_BASIS,
        'historical_runtime_failure_run': PRODUCER['run_id'],
        'historical_ownership_failure_run': 51944090319,
        'prior_observations_reused': False, 'stable_commit': stable.STABLE,
        'fixture_manifest': arithmetic.CORPUS_IDENTITY, 'corpus_origin': arithmetic.CORPUS_ORIGIN,
        'placement': placement, 'volume_before': before, 'readiness': diagnostic.ready(before, input_bytes),
        'native_environment': {name: os.environ.get(name, '') for name in
            ('RUNNER_NAME', 'RUNNER_ARCH', 'RUNNER_OS', 'RUNNER_ENVIRONMENT', 'GITHUB_JOB')},
        'observer_sources': source_identities(), 'plan': plan(mode),
        'cell_plan': [list(order) for order in PLAN], 'warmup_plan': list(WARMUP), 'repeats': REPEATS[mode],
        'minimum_reference_aggregate_seconds': arithmetic.MIN_MEDIAN, 'ratio_limit': arithmetic.LIMIT,
        'product_completion_seconds': p6.PRODUCT_COMPLETION_SECONDS,
        'product_private_memory_limit_bytes': p6.LIMIT,
        'rows': [], 'baseline': {}, 'warmup': [], 'blocks': [], 'analysis': None,
        'runtime_qualified': False, 'full_product_qualified': False,
        'release_ready': False, 'selection_changed': False,
    }
    batch.save(out / 'mode-report.json', report)
    rows = []
    try:
        assert report['readiness']['ready'], 'required C:/D: volume readiness failed'
        drive_root.mkdir(parents=True, exist_ok=False)
        shutil.copytree(corpus, drive_root / 'inputs')
        assert arithmetic.corpus(drive_root / 'inputs') == fixture
        report['status'] = 'RUNNING'
        batch.save(out / 'mode-report.json', report)
        for descriptor in report['plan']:
            report['active_observation'] = descriptor
            batch.save(out / 'mode-report.json', report)
            row = collect_observation(out, report, descriptor, fixture,
                                      drive_root / 'owned-work', drive_root / 'inputs', volume_paths)
            rows.append(row)
            report['rows'].append({'sequence': row['sequence'], 'relative': row['relative'],
                                   'status': row['status'],
                                   'receipt': batch.info((out / row['relative']).with_suffix('.runtime.json'))})
            report.pop('active_observation', None)
            batch.save(out / 'mode-report.json', report)
            print('Retained runtime', arch, mode, row['sequence'], row['phase'], row['role'],
                  row['status'], json.dumps(row['clocks']), flush=True)
            print('RC5 sample', row['sequence'], row['pre_invocation_gap_ns'],
                  json.dumps(row['measurement']), flush=True)
            assert row['status'] == 'PASS', 'fixed runtime plan stopped at the first failed observation'
        assert len(rows) == len(report['plan'])
        report['warmup'], report['blocks'] = cells(rows, mode)
        report['analysis'] = arithmetic.analyze(report['blocks'])
        report['status'] = MODE_COMPLETE
    except BaseException as error:
        report.update(status=MODE_BLOCKED, failure=traceback.format_exc(),
                      interrupted=isinstance(error, KeyboardInterrupt) or any(row['interrupted'] for row in rows),
                      failure_stage='observation' if rows or report.get('active_observation') else 'input-preparation')
    finally:
        report['volume_after'] = diagnostic.volumes(volume_paths)
        unavailable = {drive: value for drive, value in report['volume_after'].items()
                       if value['status'] != 'AVAILABLE'}
        if unavailable:
            report['status'] = MODE_BLOCKED
            report['final_volume_error'] = {'status': 'UNAVAILABLE_AFTER_COLLECTION',
                                             'volumes': unavailable}
        report['input_copies_after'] = {}
        for name, path in (('canonical', corpus), ('D-inputs', drive_root / 'inputs')):
            try:
                assert arithmetic.corpus(path) == fixture
                report['input_copies_after'][name] = {'status': 'EXACT_FROZEN_BYTES'}
            except BaseException:
                report['input_copies_after'][name] = {'status': 'UNAVAILABLE_OR_CHANGED',
                                                     'error': traceback.format_exc()}
                report['status'] = MODE_BLOCKED
        try:
            assert evidence.scope() == source
            assert evidence.verify_binding(out, assets, arch, verifier) == binding
            report['post_collection_source_and_binding'] = 'PASS'
        except BaseException:
            report['post_collection_source_and_binding'] = 'FAIL'
            report['source_or_binding_error'] = traceback.format_exc()
            report['status'] = MODE_BLOCKED
        if report['status'] != MODE_COMPLETE:
            # Partial aggregates never become an admission input.
            report['warmup'], report['blocks'], report['analysis'] = [], [], None
        batch.save(out / 'mode-report.json', report)
    return replay_mode(out, assets, verifier, corpus, arch, mode)


def verify_retention(out, folder, row, observed, blobs, seen):
    retained = row['retention']
    if retained['status'] != 'PASS_ACTUAL_BYTE_RETENTION':
        assert row['status'] != 'PASS'
        assert retained['status'] in ('FAIL_ACTUAL_BYTE_RETENTION', 'UNAVAILABLE_NO_EXPORT_DIRECTORY')
        if retained['status'] == 'FAIL_ACTUAL_BYTE_RETENTION':
            assert retained['error']
        return None
    assert type(row['clocks']['retention_wall']) in (float, int)
    assert math.isfinite(row['clocks']['retention_wall']) and row['clocks']['retention_wall'] >= 0
    path = folder / 'retained-exports.json'
    assert batch.info(path) == retained['receipt']
    record = load(path)
    assert record['attribution'] == retained['attribution']
    files, costs = record['exports'], record['costs']
    distinct = {value['sha256']: value for value in files.values()}
    for name, value in files.items():
        assert not PureWindowsPath(name).is_absolute() and '..' not in PureWindowsPath(name).parts
        assert blobs.get(value['sha256']) == value, 'missing or changed retained actual export bytes'
    new = {key: value for key, value in distinct.items() if key not in seen}
    assert costs == {
        'scope': 'LOGICAL_RETENTION_FILE_OPERATIONS', 'physical_io_measured': False,
        'verification_cache_scope': 'current_invocation_only',
        'source_files': len(files), 'source_hash_bytes': sum(value['bytes'] for value in files.values()),
        'distinct_payloads': len(distinct), 'target_hash_files': len(distinct),
        'target_hash_bytes': sum(value['bytes'] for value in distinct.values()),
        'copied_payloads': len(new), 'copy_read_bytes': sum(value['bytes'] for value in new.values()),
        'copy_write_bytes': sum(value['bytes'] for value in new.values()),
    }, 'retention cost/history mismatch'
    seen.update(distinct)
    attribution = retained['attribution']
    if attribution == 'CURRENT_SUCCESS':
        assert observed is not None and observed['status'] == 'PASS'
        assert row['cleanup']['status'] == 'PROVEN' and files == observed['exports']
    elif attribution == 'CURRENT_FAILED_OBSERVATION':
        assert observed is not None and observed['status'] == 'FAIL'
        assert row['cleanup']['status'] == 'PROVEN' and files == observed['partial_exports']
    else:
        assert attribution == 'UNATTRIBUTED' and row['status'] != 'PASS'
    return files


def header(report, arch, mode, binding, fixture):
    assert report['schema'] == SCHEMA and report['status'] in (MODE_COMPLETE, MODE_BLOCKED)
    assert report['arch'] == arch and report['mode'] == mode
    assert report['commit'] == evidence.revision() and report['source'] == evidence.scope()
    assert report['binding'] == binding and report['producer'] == evidence.context()
    run_valid(report['measurement_run'])
    assert report['producer_status_preserved'] == 'PASS_EXPERIMENT'
    assert report['diagnostic_basis'] == DIAGNOSTIC_BASIS
    assert report['historical_runtime_failure_run'] == PRODUCER['run_id']
    assert report['historical_ownership_failure_run'] == 51944090319
    assert report['prior_observations_reused'] is False and report['stable_commit'] == stable.STABLE
    assert report['fixture_manifest'] == arithmetic.CORPUS_IDENTITY
    assert report['corpus_origin'] == arithmetic.CORPUS_ORIGIN
    assert report['observer_sources'] == source_identities()
    assert report['plan'] == plan(mode)
    assert report['cell_plan'] == [list(order) for order in PLAN]
    assert report['warmup_plan'] == list(WARMUP) and report['repeats'] == REPEATS[mode]
    assert report['minimum_reference_aggregate_seconds'] == arithmetic.MIN_MEDIAN == 8.0
    assert report['ratio_limit'] == arithmetic.LIMIT == 1.05
    assert report['product_completion_seconds'] == p6.PRODUCT_COMPLETION_SECONDS == 300
    assert report['product_private_memory_limit_bytes'] == p6.LIMIT == 768 * 1024**2
    no_selection(report)
    placement = report['placement']
    assert set(placement) == {'inputs', 'work', 'evidence', 'collector', 'canonical'}
    for key in ('inputs', 'work'):
        assert PureWindowsPath(placement[key]).drive.upper() == 'D:'
    for key in ('evidence', 'collector', 'canonical'):
        assert PureWindowsPath(placement[key]).drive.upper() == 'C:'
    assert PureWindowsPath(placement['inputs']).parent == PureWindowsPath(placement['work']).parent
    native = report['native_environment']
    assert native['RUNNER_ARCH'].upper() == arch.upper()
    assert native['RUNNER_OS'] == 'Windows' and native['RUNNER_ENVIRONMENT'] == 'github-hosted'
    assert native['RUNNER_NAME'] and native['GITHUB_JOB']
    for drive in ('C', 'D'):
        diagnostic.verify_volume(report['volume_before'][drive], drive)
        diagnostic.verify_volume(report['volume_after'][drive], drive)
    input_bytes = sum(value['bytes'] for group in fixture.values() for value in group['inputs'].values())
    assert report['readiness'] == diagnostic.ready(report['volume_before'], input_bytes)


def verify_job(folder, report, descriptor, fixture):
    path = folder.with_suffix('.job.json')
    if not path.is_file():
        return False
    job = load(path)
    _, kind, workers, repair = mode_spec(report['mode'])
    placement = report['placement']
    assert PureWindowsPath(job['source']) == PureWindowsPath(placement['inputs']) / kind
    assert PureWindowsPath(job['work']) == PureWindowsPath(placement['work'])
    assert PureWindowsPath(job['out']) == PureWindowsPath(placement['evidence']) / descriptor['relative']
    assert PureWindowsPath(job['exe']) == PureWindowsPath(placement['evidence']) / 'binding' / (descriptor['role'] + '.exe')
    assert job['fixture'] == fixture[kind] and job['workers'] == workers and job['repair'] is repair
    assert job['training_diagnostics'] is False
    return True


def replay_mode(out, assets, verifier, corpus, arch, mode):
    binding = evidence.verify_binding(out, assets, arch, verifier)
    fixture = arithmetic.corpus(corpus)
    fresh.training_disjoint(load(assets / 'profile/training-input/fixtures.json'), fixture)
    report = load(out / 'mode-report.json')
    header(report, arch, mode, binding, fixture)
    blobs, seen = fresh.blob_inventory(out / 'blobs'), set()
    entries, expected = report['rows'], plan(mode)
    assert len(entries) <= len(expected)
    assert [entry['sequence'] for entry in entries] == list(range(len(entries))), 'non-prefix observations'
    rows, baseline = [], {}
    _, kind, workers, repair = mode_spec(mode)
    failed_observations = []
    for descriptor, entry in zip(expected, entries):
        assert entry['relative'] == descriptor['relative']
        folder = out / entry['relative']
        path = folder.with_suffix('.runtime.json')
        assert batch.info(path) == entry['receipt']
        row = load(path)
        assert all(row[key] == value for key, value in descriptor.items())
        verify_gap(mode, row['pre_invocation_gap_ns'])
        assert row['status'] == entry['status'] and row['sidecars'] == diagnostic.sidecars(folder)
        job_present = verify_job(folder, report, descriptor, fixture)
        observed = diagnostic.replay_observation_capture(folder, row)
        assert row['cleanup'] == diagnostic.cleanup(folder, observed)
        assert row['source_unchanged_observed'] == diagnostic.observed_source_unchanged(observed)
        assert set(row['clocks']) == {'invoke_wall', 'retention_wall', 'validation_wall'}
        for key, value in row['clocks'].items():
            assert value is None or type(value) in (int, float) and math.isfinite(value) and value >= 0, key
        assert row['clocks']['invoke_wall'] > 0 and row['clocks']['validation_wall'] is not None
        for drive in ('C', 'D'):
            diagnostic.verify_volume(row['volume_before'][drive], drive)
            diagnostic.verify_volume(row['volume_after'][drive], drive)
        retained = verify_retention(out, folder, row, observed, blobs, seen)
        assert row['may_continue'] is (row['status'] == 'PASS')
        if row['status'] == 'PASS':
            assert job_present and not row['interrupted'] and not row['invocation_error'] and not row['validation_error']
            assert row['cleanup']['status'] == 'PROVEN' and row['source_unchanged_observed']
            assert all(row['volume_before'][drive]['status'] == row['volume_after'][drive]['status'] == 'AVAILABLE'
                       for drive in ('C', 'D'))
            actual = ordinary(folder, binding['binaries'][descriptor['role']], fixture[kind], workers, repair)
            assert row['measurement'] == actual['measurement']
            assert row['clocks']['invoke_wall'] >= actual['measurement']['seconds']
            assert retained == actual['exports'] and row['retention']['attribution'] == 'CURRENT_SUCCESS'
            comparable = p6.comparable(actual)
            if descriptor['phase'] == 'baseline':
                if baseline:
                    assert comparable == baseline['stable']
                baseline[descriptor['role']] = comparable
            else:
                assert comparable == baseline[descriptor['role']]
        else:
            assert row['status'] in {
                'INTERRUPTED', 'FAIL_MISSING_OR_UNREADABLE_OBSERVATION', 'FAIL_PRODUCT_OR_OBSERVER',
                'FAIL_VALIDATION', 'FAIL_VOLUME_AVAILABILITY', 'FAIL_ACTUAL_BYTE_RETENTION'}
            assert (row['interrupted'] or row['invocation_error'] or row['validation_error'] or
                    row['retention']['status'] != 'PASS_ACTUAL_BYTE_RETENTION' or any(
                        row['volume_after'][drive]['status'] != 'AVAILABLE' for drive in ('C', 'D')))
            if observed is not None and observed.get('status') == 'FAIL':
                diagnostic.partial_observation(folder, observed, binding['binaries'][descriptor['role']],
                                               fixture[kind], workers, repair)
            assert row['measurement'] is None or observed is not None and row['measurement'] == observed.get('measurement')
            failed_observations.append({'sequence': row['sequence'], 'relative': row['relative'],
                                        'status': row['status'], 'cleanup': row['cleanup']['status']})
        if len(rows) + 1 < len(entries):
            assert row['may_continue'], 'runtime plan continued after an unsuccessful observation'
        rows.append(row)
    assert report['baseline'] == baseline
    orphan_blobs = sorted(set(blobs) - seen)
    complete = report['status'] == MODE_COMPLETE
    assert set(report['input_copies_after']) == {'canonical', 'D-inputs'}
    if complete:
        assert len(rows) == len(expected) and not failed_observations and not orphan_blobs
        assert not report.get('active_observation') and report['readiness']['ready']
        assert report['input_copies_after'] == {
            'canonical': {'status': 'EXACT_FROZEN_BYTES'}, 'D-inputs': {'status': 'EXACT_FROZEN_BYTES'}}
        assert report['post_collection_source_and_binding'] == 'PASS'
        assert all(report['volume_after'][drive]['status'] == 'AVAILABLE' for drive in ('C', 'D'))
        warmup, blocks = cells(rows, mode)
        assert report['warmup'] == warmup and report['blocks'] == blocks
        analysis = arithmetic.analyze(blocks)
        assert report['analysis'] == analysis
    else:
        assert report['warmup'] == report['blocks'] == [] and report['analysis'] is None
        if report.get('final_volume_error'):
            unavailable = {drive: value for drive, value in report['volume_after'].items()
                           if value['status'] != 'AVAILABLE'}
            assert unavailable and report['final_volume_error'] == {
                'status': 'UNAVAILABLE_AFTER_COLLECTION', 'volumes': unavailable}
        assert report.get('failure') or report.get('source_or_binding_error') or report.get('final_volume_error') or any(
            row['status'] != 'EXACT_FROZEN_BYTES' for row in report['input_copies_after'].values())
        if report.get('active_observation'):
            assert len(entries) < len(expected) and report['active_observation'] == expected[len(entries)]
        analysis = None
    return {
        'schema': SCHEMA, 'status': REPLAY_COMPLETE if complete else REPLAY_BLOCKED,
        'commit': evidence.revision(), 'arch': arch, 'mode': mode,
        'producer': evidence.context(), 'producer_status_preserved': 'PASS_EXPERIMENT',
        'diagnostic_basis': DIAGNOSTIC_BASIS, 'measurement_run': report['measurement_run'],
        'binding': binding, 'executables': binding['binaries'],
        'fixture_manifest': arithmetic.CORPUS_IDENTITY, 'corpus_origin': arithmetic.CORPUS_ORIGIN,
        'mode_report': batch.info(out / 'mode-report.json'), 'observations': len(rows),
        'planned_observations': len(expected), 'repeats': REPEATS[mode],
        'failed_observations': failed_observations, 'unattributed_blob_hashes': orphan_blobs,
        'unsealed_active_observation': report.get('active_observation'),
        'analysis': analysis, 'paired_on_one_native_runner': True,
        'placement_policy': 'D_INPUTS_AND_OWNED_WORK_C_SOURCE_BINARIES_AND_EVIDENCE',
        'retention_policy': 'HASH_EVERY_OUTPUT_VERIFY_EACH_TARGET_ONCE_PER_INVOCATION',
        'prior_observations_reused': False, 'replay_platform': sys.platform,
        'runtime_qualified': False, 'full_product_qualified': False,
        'release_ready': False, 'selection_changed': False,
    }


def admit(analyses, images, arch):
    """Original size/benefit and Stable parity rules, without an old selection."""
    assert arch in ('x64', 'ARM64') and set(analyses) == {row[0] for row in MODES}
    assert set(images) == set(ROLES)
    assert all(type(image['bytes']) is int and image['bytes'] > 0 for image in images.values())
    performance = {}
    for mode, analysis in analyses.items():
        assert set(analysis['comparisons']) == set(arithmetic.PAIRS)
        pair = analysis['comparisons']['pgo_vs_ltcg']
        performance[mode] = {'status': pair['status'], 'candidate_over_reference': pair['median_ratio'],
                             'median_block_ratio': pair['median_block_ratio']}
    same_source = p6.optimization_verdict({
        'arch': arch, 'executables': {'reference': images['ltcg'], 'optimized': images['pgo']},
        'performance': performance})
    stable_pass = {role: all(analysis['comparisons'][role + '_vs_stable']['status'] == 'PASS'
                            for analysis in analyses.values()) for role in ('ltcg', 'pgo')}
    size_pass = images['ltcg']['bytes'] <= {'x64': 5065984, 'ARM64': 5993574}[arch]
    eligible = []
    if stable_pass['pgo'] and same_source['decision'] == 'PGO_ELIGIBLE':
        eligible.append('pgo')
    if stable_pass['ltcg'] and size_pass:
        eligible.append('ltcg')
    return {
        'status': 'RUNTIME_ELIGIBLE' if eligible else 'BLOCKED_RUNTIME_QUALIFICATION',
        'decision': 'PGO_RUNTIME_ELIGIBLE' if 'pgo' in eligible else
                    'LTCG_RUNTIME_ELIGIBLE' if 'ltcg' in eligible else 'NO_RUNTIME_ELIGIBLE_CANDIDATE',
        'eligible_roles': eligible, 'stable_comparison_pass': stable_pass,
        'same_source_pgo_policy': same_source, 'ltcg_size_pass': size_pass,
        'runtime_eligibility_evaluated': True, 'full_product_qualified': False,
        'release_ready': False, 'selection_changed': False, 'selected_executable_created': False,
        'required_followup': FOLLOWUP,
    }


def aggregate(out, assets, verifier, corpus, arch, modes):
    assert sys.platform == 'linux', 'independent aggregation requires Linux'
    source = evidence.scope()
    asset_proof = evidence.verify_assets(assets, arch, verifier)
    proofs, errors = {}, {}
    for mode, _, _, _ in MODES:
        folder = modes / mode
        try:
            actual = replay_mode(folder, assets, verifier, corpus, arch, mode)
            assert load(folder / 'mode-replay.json') == actual, 'missing or changed independent mode approval'
            assert actual['replay_platform'] == 'linux'
            assert actual['executables'] == asset_proof['binaries']
            assert actual['producer'] == evidence.context() and actual['producer_status_preserved'] == 'PASS_EXPERIMENT'
            assert actual['observations'] == actual['planned_observations'] == len(plan(mode))
            assert actual['status'] == REPLAY_COMPLETE and actual['analysis'] is not None
            assert not actual['failed_observations'] and not actual['unattributed_blob_hashes']
            assert not actual['unsealed_active_observation'] and actual['prior_observations_reused'] is False
            no_selection(actual)
            proofs[mode] = actual
        except Exception:
            errors[mode] = traceback.format_exc()
    verdict = {
        'schema': SCHEMA, 'commit': evidence.revision(), 'arch': arch, 'source': source,
        'measurement_run': evidence.run_identity(), 'producer': evidence.context(),
        'producer_status_preserved': 'PASS_EXPERIMENT', 'diagnostic_basis': DIAGNOSTIC_BASIS,
        'historical_runtime_failure_run': PRODUCER['run_id'], 'historical_ownership_failure_run': 51944090319,
        'asset_proof': asset_proof, 'executables': asset_proof['binaries'],
        'mode_replays': proofs, 'mode_errors': errors, 'prior_observations_reused': False,
        'fixture_manifest': arithmetic.CORPUS_IDENTITY, 'corpus_origin': arithmetic.CORPUS_ORIGIN,
        'timing_arithmetic': 'Only original within-mode paired cell times; no times or ratios combined across runners.',
        'runtime_qualified': False, 'full_product_qualified': False, 'release_ready': False,
        'selection_changed': False, 'selected_executable_created': False,
    }
    if errors:
        verdict.update(status='BLOCKED_MISSING_OR_INVALID_RUNTIME_MODES',
                       decision='NO_RUNTIME_ELIGIBLE_CANDIDATE', eligible_roles=[],
                       runtime_eligibility_evaluated=False, required_followup=FOLLOWUP)
    else:
        assert set(proofs) == {row[0] for row in MODES}
        assert len({json.dumps(proof['measurement_run'], sort_keys=True) for proof in proofs.values()}) == 1
        assert all(proof['measurement_run'] == verdict['measurement_run'] for proof in proofs.values())
        assert len({json.dumps(proof['binding'], sort_keys=True) for proof in proofs.values()}) == 1
        verdict.update(admit({name: proof['analysis'] for name, proof in proofs.items()},
                             asset_proof['binaries'], arch))
        verdict['runtime_qualified'] = bool(verdict['eligible_roles'])
        verdict['eligible_executables'] = {role: asset_proof['binaries'][role] for role in verdict['eligible_roles']}
    assert evidence.scope() == source
    out.mkdir(parents=True, exist_ok=False)
    batch.save(out / 'runtime-verdict.json', verdict)
    return verdict


def preflight():
    original_guards = arithmetic.preflight()
    rejected, checks = [], []

    def reject(name, operation):
        try:
            operation()
        except (AssertionError, KeyError, ValueError, FileNotFoundError):
            rejected.append(name)
        else:
            raise AssertionError(('invalid runtime evidence accepted', name))

    def synthetic_rows(mode):
        return [{**descriptor, 'status': 'PASS',
                 'observation': {'bytes': 1, 'sha256': '0' * 64},
                 'measurement': {'seconds': 10.0 / REPEATS[mode]}}
                for descriptor in plan(mode)]

    analyses = {}
    for mode, _, _, _ in MODES:
        rows = synthetic_rows(mode)
        assert len({row['relative'] for row in rows}) == len(rows)
        warmup, blocks = cells(rows, mode)
        assert len(warmup) == 6 and len(blocks) == 6
        assert collections.Counter(row['phase'] for row in rows) == {
            'baseline': 3, 'warmup': 6 * REPEATS[mode], 'measured': 36 * REPEATS[mode]}
        analyses[mode] = arithmetic.analyze(blocks)
        reject('incomplete-' + mode, lambda rows=rows, mode=mode: cells(rows[:-1], mode))
        bad = copy.deepcopy(rows); bad[-1]['status'] = 'INTERRUPTED'
        reject('interrupted-' + mode, lambda bad=bad, mode=mode: cells(bad, mode))
    assert sum(len(plan(mode)) for mode, _, _, _ in MODES) == 768
    checks.append('original-768-observation-plan-and-arithmetic')
    verify_gap('mixed-repair-4', 2_000_000_000)
    for wrong in (0, True, 1_999_999_999, 2e9, None):
        reject('invalid-mixed-gap-' + str(wrong), lambda v=wrong: verify_gap('mixed-repair-4', v))
    reject('unexpected-jpeg-gap', lambda: verify_gap('jpeg-128', 2_000_000_000))
    # A faster median does not compensate for unstable identical controls.
    _, noisy = cells(synthetic_rows('mixed-repair-4'), 'mixed-repair-4')
    for block in noisy:
        first, second = (r for r in block if r['role']=='pgo')
        first['seconds'] = 9.0
        second['seconds'] = first['seconds'] * 1.067581598845988  # observed spread in 52965890367
    pair = arithmetic.analyze(noisy)['comparisons']['pgo_vs_stable']
    assert pair['slowdown_gate_pass'] and pair['status']=='REVIEW_CONTROL_BIAS'
    checks.append('mixed-gap-and-control-bias-guards')
    images = {'stable': {'bytes': 100, 'sha256': '1' * 64},
              'ltcg': {'bytes': 100, 'sha256': '2' * 64},
              'pgo': {'bytes': 90, 'sha256': '3' * 64}}
    assert admit(analyses, images, 'x64')['eligible_roles'] == ['pgo', 'ltcg']
    reject('missing-mode-admission', lambda: admit({key: value for key, value in analyses.items()
                                                  if key != 'jpeg-128'}, images, 'x64'))
    bad = copy.deepcopy(analyses)
    for name in ('ltcg_vs_stable', 'pgo_vs_stable'):
        bad['mixed-repair-4']['comparisons'][name]['status'] = 'REVIEW_CONTROL_BIAS'
    assert admit(bad, images, 'x64')['eligible_roles'] == []
    checks.append('one-unaccepted-mode-blocks-both-Stable-comparisons')
    no_gain = copy.deepcopy(images); no_gain['pgo']['bytes'] = images['ltcg']['bytes']
    assert admit(analyses, no_gain, 'x64')['eligible_roles'] == ['ltcg']
    checks.append('original-PGO-size-or-speed-benefit-required')
    run = {'repository': PRODUCER['repository'], 'run_id': 987654321, 'run_attempt': 1,
           'commit': evidence.revision()}
    run_valid(run, current=False)
    for previous in (PRODUCER['run_id'], DIAGNOSTIC_BASIS['run_id']):
        reject('old-run-cannot-be-new-measurement-' + str(previous),
               lambda previous=previous: run_valid({**run, 'run_id': previous}, current=False))
    reject('wrong-commit', lambda: run_valid({**run, 'commit': '0' * 40}, current=False))
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        assert diagnostic.cleanup(root / 'missing', None)['status'] == 'UNCERTAIN'
        report = {'mode': 'jpeg-1', 'placement': {'inputs': 'D:/fixed/inputs', 'work': 'D:/fixed/work',
                                                 'evidence': 'C:/evidence'}}
        descriptor = plan('jpeg-1')[0]
        fixture = {'jpeg': {'inputs': {}, 'input_count': 0, 'streams': []}}
        folder = root / 'baseline/stable'
        job = {'source': 'D:/fixed/inputs/jpeg', 'work': 'D:/fixed/work',
               'out': 'C:/evidence/baseline/stable', 'exe': 'C:/evidence/binding/stable.exe',
               'fixture': fixture['jpeg'], 'workers': 1, 'repair': False, 'training_diagnostics': False}
        batch.save(folder.with_suffix('.job.json'), job)
        assert verify_job(folder, report, descriptor, fixture)
        batch.save(folder.with_suffix('.job.json'), {**job, 'work': 'C:/wrong/work'})
        reject('C-work-cannot-masquerade-as-D', lambda: verify_job(folder, report, descriptor, fixture))
        checks.append('actual-job-placement-rechecked-portably')
        exports = root / 'outputs'; exports.mkdir()
        (exports / 'one').write_bytes(b'payload')
        (exports / 'two').write_bytes(b'payload')
        files, costs = retention.retain_unique_with_costs(exports, root / 'blobs')
        record = {'attribution': 'UNATTRIBUTED', 'exports': files, 'costs': costs}
        batch.save(folder / 'retained-exports.json', record)
        row = {'status': 'FAIL_MISSING_OR_UNREADABLE_OBSERVATION', 'clocks': {'retention_wall': 1.0},
               'cleanup': {'status': 'UNCERTAIN'}, 'retention': {'status': 'PASS_ACTUAL_BYTE_RETENTION',
                   'receipt': batch.info(folder / 'retained-exports.json'), 'attribution': 'UNATTRIBUTED'}}
        seen = set(); blobs = fresh.blob_inventory(root / 'blobs')
        assert verify_retention(root, folder, row, None, blobs, seen) == files
        assert seen == set(blobs)
        files, costs = retention.retain_unique_with_costs(exports, root / 'blobs')
        assert costs['copied_payloads'] == 0
        record = {'attribution': 'UNATTRIBUTED', 'exports': files, 'costs': costs}
        batch.save(folder / 'retained-exports.json', record)
        row['retention']['receipt'] = batch.info(folder / 'retained-exports.json')
        assert verify_retention(root, folder, row, None, blobs, seen) == files
        record['costs']['copied_payloads'] = 1
        batch.save(folder / 'retained-exports.json', record)
        row['retention']['receipt'] = batch.info(folder / 'retained-exports.json')
        reject('invented-copy-count', lambda: verify_retention(root, folder, row, None, blobs, seen))
        checks.append('actual-retention-targets-and-per-invocation-copy-history')
    return {
        'schema': SCHEMA, 'status': 'PASS_RETAINED_RUNTIME_GUARDS',
        'original_arithmetic_guards': original_guards, 'checks': checks, 'expected_rejections': rejected,
        'observations_per_architecture': 768, 'counts_by_mode': {mode: len(plan(mode)) for mode, _, _, _ in MODES},
        'product_executions': 0, 'runtime_qualified': False, 'full_product_qualified': False,
        'selection_changed': False, 'release_ready': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preflight', 'collect-mode', 'replay-mode', 'aggregate'))
    parser.add_argument('--arch', choices=('x64', 'ARM64'))
    parser.add_argument('--mode', choices=tuple(row[0] for row in MODES))
    for name in ('out', 'assets', 'verifier', 'corpus', 'drive-root', 'modes', 'report'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    for name in ('out', 'assets', 'verifier', 'corpus', 'drive_root', 'modes', 'report'):
        value = getattr(args, name)
        if value is not None:
            setattr(args, name, value.resolve())
    if args.action == 'preflight':
        result = preflight()
    else:
        assert all((args.out, args.assets, args.verifier, args.corpus, args.arch))
        if args.action == 'aggregate':
            assert args.modes
            result = aggregate(args.out, args.assets, args.verifier, args.corpus, args.arch, args.modes)
        elif args.action == 'collect-mode':
            assert args.mode and args.drive_root
            result = collect_mode(args.out, args.assets, args.verifier, args.corpus, args.arch, args.mode, args.drive_root)
        else:
            assert args.mode
            result = replay_mode(args.out, args.assets, args.verifier, args.corpus, args.arch, args.mode)
    if args.report:
        batch.save(args.report, result)
    print(json.dumps(result), flush=True)
    if args.action == 'collect-mode' and result['status'] != REPLAY_COMPLETE:
        raise SystemExit(1)
    if args.action == 'aggregate' and not result['eligible_roles']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
