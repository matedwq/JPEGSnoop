"""Focused synthetic contract negatives; no product build, run or timing."""
from copy import deepcopy
import json
import math
import NativeApplicationMixedConfirmation as confirmation
import NativeApplicationQualification as qualification
import NativeApplicationTiming as timing


def analysis(reference=10.0, candidate=10.1, control_bad=False):
    blocks = []
    for block in range(8):
        count = {'reference': 0, 'candidate': 0}; rows = []
        for role in timing.plan(block):
            value = reference if role == 'reference' else candidate
            if control_bad and count[role]: value *= 1.2
            count[role] += 1
            rows.append({'role': role, 'seconds': value})
        blocks.append(rows)
    return timing.analyze(blocks)


def stamp_calls(report, *, grouped=False):
    end = 0
    for rows in [report['warmup'], *report['blocks']]:
        order = ((p, r) for p in range(4) for r in range(96)) if grouped else (
            (p, r) for r in range(96) for p in range(4))
        for position, repetition in order:
            call = rows[position]['invocations'][repetition]
            start = end + 1000
            end = start + math.ceil(call['seconds'] * 1e9) + 1000
            call.update(repetition=repetition, invocation_start_ns=start, invocation_end_ns=end)


def long_report(reference=10.0, candidate=10.1):
    profiles = list(confirmation.mixed.PROFILES)
    streams = [{'profile': name, 'format': name.split('_')[0].upper(), 'offset': i * 2048,
                'bytes': 2048, 'sha256': str(i) * 64} for i, name in enumerate(profiles)]
    inputs = {f'mixed{i:04}.bin': {'bytes': 2048 * 9, 'sha256': 'a' * 64} for i in range(24)}
    fixture = {'profiles': profiles, 'count': 24, 'inputs': inputs, 'streams': {name: streams for name in inputs},
               'expected_files': 216, 'input_bytes': 2048 * 9 * 24}
    files = [{'source_id': name, 'source_offset_candidates': [stream['offset']], 'engine': stream['format'],
              'bytes': stream['bytes'], 'sha256': stream['sha256'], 'export_path': stream['format'] + '/' + name + str(i)}
             for name in inputs for i, stream in enumerate(streams)]
    logs = {name + '_report.txt': {'bytes': 1, 'sha256': 'b' * 64} for name in inputs}
    result = {'schema': 1, 'status': 'COMPLETE_MEASUREMENT_ONLY', 'architecture': 'ARM64',
        'policy': confirmation.policy(), 'completed_processes': 3456, 'phase_seconds': 0,
        'fixture': fixture, 'files': files, 'public_log_bytes': logs, 'semantic_summary': ['synthetic counts'],
        'warmup': [], 'blocks': []}
    for block in range(-1, 8):
        rows = []
        for position, role in enumerate(timing.plan(block)):
            seconds = (reference if role == 'reference' else candidate) / 96
            calls = []
            for repetition in range(96):
                one = {'evidence': f'status/block{block}/{position}-{role}-{repetition}',
                    'seconds': seconds, 'process_seconds': seconds * .95, 'exact_outputs_checked': True,
                    'outputs': 216, 'memory': {'elapsed_seconds': seconds * .95, 'samples': 1,
                        'private_limit_bytes': confirmation.mixed.MEMORY_LIMIT,
                        'terminal_sample': True, 'peak_working_set_bytes': 1024,
                        'peak_private_bytes': 1024, 'peak_pagefile_bytes': 1024},
                    'output_manifest': confirmation.manifest_identity(files),
                    'log_manifest': confirmation.manifest_identity(logs),
                    'semantic_summary': confirmation.manifest_identity(result['semantic_summary'])}
                if role == 'candidate': one['statistics'] = {'requests': 216, 'admitted': 216, 'complete': 168,
                    'partial': 48, 'unavailable': 0, 'failed': 0, 'fallbacks': 48, 'input_bytes': 4096,
                    'maximum_native': 1}
                calls.append(one)
            rows.append({'role': role, 'position': position, 'seconds': sum(one['seconds'] for one in calls), 'invocations': calls})
        if block == -1: result['warmup'] = rows
        else: result['blocks'].append(rows)
    stamp_calls(result)
    result['phase_seconds'] = sum(row['seconds'] for rows in [result['warmup'], *result['blocks']] for row in rows) + 1
    result['analysis'] = timing.analyze(result['blocks'])
    result['duration_eligibility'] = {'reference_median_seconds': result['analysis']['median_seconds']['reference'],
        'minimum_seconds': 8.0, 'eligible': result['analysis']['median_seconds']['reference'] >= 8.0}
    return result


def main():
    passed = []
    def rejected(name, function):
        try: function()
        except (AssertionError, KeyError, ValueError): passed.append(name)
        else: raise AssertionError('Negative accepted: ' + name)
    primary = {'mixed-repair1-w1': analysis(), 'mixed-repair1-w4': analysis()}
    assert confirmation.accepted(confirmation.qualify(primary, analysis(), True))
    noisy = deepcopy(primary); noisy['mixed-repair1-w4'] = analysis(control_bad=True)
    original = deepcopy(noisy)
    assert confirmation.qualify(noisy, analysis(), True)['mixed-repair1-w4'] == 'PASS_LONGER_CONFIRMATION'
    assert noisy == original
    passed += ['positive-primary-and-long', 'positive-control-review-preserved']
    for name, short, long, duration in (
        ('primary-valid-slowdown', analysis(candidate=11), analysis(), True),
        ('primary-slowdown-with-control-review', analysis(candidate=11, control_bad=True), analysis(), True),
        ('long-slowdown', analysis(), analysis(candidate=11), True),
        ('long-control-review', analysis(), analysis(control_bad=True), True),
        ('reference-duration', analysis(), analysis(), False)):
        current = deepcopy(primary); current['mixed-repair1-w4'] = short
        assert not confirmation.accepted(confirmation.qualify(current, long, duration)), name
        passed.append(name)
    blocked_w1 = deepcopy(primary); blocked_w1['mixed-repair1-w1'] = analysis(control_bad=True)
    assert not confirmation.accepted(confirmation.qualify(blocked_w1, analysis(), True))
    passed.append('primary-w1-not-exempted')
    rejected('missing-primary-case', lambda: confirmation.qualify({'mixed-repair1-w4': analysis()}, analysis(), True))
    raw = long_report()
    actual, duration = confirmation.analyze_report(raw)
    assert actual['status'] == 'PASS' and duration['eligible']
    passed.append('full-3456-synthetic-raw-positive')
    schedule = raw['policy']['schedule']
    for b in range(-1, 8):
        for r in range(96):
            start = ((b + 1) * 96 + r) * 4
            assert schedule[start:start + 4] == [
                {'block': b, 'position': p, 'role': role, 'repetition': r}
                for p, role in enumerate(timing.plan(b))]
    passed.append('each-repetition-has-four-balanced-positions')
    grouped = deepcopy(raw)
    stamp_calls(grouped, grouped=True)
    rejected('grouped-96-under-interleaved-label', lambda: confirmation.analyze_report(grouped))
    grouped['policy']['schedule'].sort(key=lambda row: (row['block'], row['position'], row['repetition']))
    rejected('legacy-position-first-schedule', lambda: confirmation.analyze_report(grouped))
    short_duration = long_report(reference=7, candidate=7.05)
    assert not confirmation.analyze_report(short_duration)[1]['eligible']
    passed.append('duration-derived-from-reference-raw')
    # A complete internally consistent old cohort is still not a v2 result.
    legacy48 = deepcopy(raw)
    legacy48['policy'].update(complete_processes_per_observation=48,
        warmup_processes=192, measured_processes=1536, total_processes=1728)
    legacy48['policy']['schedule'] = [one for one in legacy48['policy']['schedule']
                                      if one['repetition'] < 48]
    legacy48['completed_processes'] = 1728
    for rows in [legacy48['warmup'], *legacy48['blocks']]:
        for row in rows:
            row['invocations'] = row['invocations'][:48]
            for one in row['invocations']:
                one['seconds'] *= 2
                one['process_seconds'] *= 2
                one['memory']['elapsed_seconds'] = one['process_seconds']
            row['seconds'] = sum(one['seconds'] for one in row['invocations'])
    legacy48['phase_seconds'] = sum(row['seconds'] for rows in
        [legacy48['warmup'], *legacy48['blocks']] for row in rows) + 1
    legacy48['analysis'] = timing.analyze(legacy48['blocks'])
    legacy48['duration_eligibility'] = {
        'reference_median_seconds': legacy48['analysis']['median_seconds']['reference'],
        'minimum_seconds': 8.0,
        'eligible': legacy48['analysis']['median_seconds']['reference'] >= 8.0}
    assert len(legacy48['policy']['schedule']) == legacy48['completed_processes'] == 1728
    assert sum(len(row['invocations']) for rows in [legacy48['warmup'], *legacy48['blocks']]
               for row in rows) == 1728
    assert legacy48['analysis']['status'] == 'PASS' and legacy48['duration_eligibility']['eligible']
    rejected('complete-legacy-48-policy-not-v2', lambda: confirmation.analyze_report(legacy48))
    disguised48 = deepcopy(legacy48)
    disguised48['policy'] = confirmation.policy()
    disguised48['completed_processes'] = 3456
    rejected('legacy-48-invocations-under-v2-label', lambda: confirmation.analyze_report(disguised48))
    mutations = (
        ('stale-revision', lambda value: value['policy'].update(revision='MIXED_CONFIRMATION_V2')),
        ('wrong-repetition', lambda value: value['blocks'][2][1]['invocations'][15].update(repetition=14)),
        ('missing-clock', lambda value: value['blocks'][0][0]['invocations'][1].pop('invocation_start_ns')),
        ('overlap-in-warmup', lambda value: value['warmup'][1]['invocations'][0].update(invocation_start_ns=1)),
        ('block-clock-reset', lambda value: value['blocks'][1][0]['invocations'][0].update(invocation_start_ns=1)),
        ('score-outside-clock', lambda value: value['warmup'][0]['invocations'][0].update(invocation_end_ns=2000)),
        ('clock-outside-phase', lambda value: value['blocks'][-1][-1]['invocations'][-1].update(invocation_end_ns=10**12)),
        ('missing-invocation', lambda value: value['blocks'][0][0]['invocations'].pop()),
        ('changed-schedule', lambda value: value['policy']['schedule'][0].update(role='reference')),
        ('stored-analysis-tampered', lambda value: value['analysis'].update(candidate_over_reference=0.1)),
        ('duration-report-forgery', lambda value: value['duration_eligibility'].update(reference_median_seconds=99)),
        ('phase-shorter-than-processes', lambda value: value.update(phase_seconds=1)),
        ('missing-native-count', lambda value: value['blocks'][0][1]['invocations'][0]['statistics'].update(requests=215)))
    for name, mutate in mutations:
        value = deepcopy(raw); mutate(value)
        rejected(name, lambda value=value: confirmation.analyze_report(value))
    ctx = {'source_sha': 'c' * 40, 'repository': 'test/repository', 'run_id': '100', 'run_attempt': '1'}
    sources = {'test-input': {'bytes': 1, 'sha256': 'd' * 64}}
    before = {'schema': 1, 'status': 'BOUND_BEFORE_BUILD', 'lane': 'x64', 'context': ctx, 'sources': sources, 'time_ns': 1}
    paths = qualification.binary_paths('x64')
    after = {'schema': 2, 'status': qualification.PENDING, 'lane': 'x64', 'context': ctx, 'sources': sources,
        'time_ns': 2, 'previous_job_status': 'success', 'errors': [],
        'binaries': {name: {'compiled_path': path, 'retained_path': path} for name, path in paths.items()}}
    qualification.verify_lane_header(before, after, 'x64', ctx, sources, pending=True)
    passed.append('pending-producer-is-valid-input-only')
    rejected('pending-cannot-be-qualified-lane', lambda: qualification.verify_lane_header(before, after, 'x64', ctx, sources))
    blocked = deepcopy(after); blocked['status'] = 'BLOCKED'
    rejected('blocked-producer-never-accepted', lambda: qualification.verify_lane_header(before, blocked, 'x64', ctx, sources, pending=True))
    for field, value in (('source_sha', 'e' * 40), ('run_id', '101'), ('run_attempt', '2'), ('repository', 'other/repository')):
        changed = deepcopy(after); changed['context'][field] = value
        rejected('stale-producer-' + field, lambda changed=changed: qualification.verify_lane_header(before, changed, 'x64', ctx, sources, pending=True))
    changed = deepcopy(after); changed['sources']['second-file'] = {'bytes': 1, 'sha256': 'e' * 64}
    rejected('producer-source-changed', lambda: qualification.verify_lane_header(before, changed, 'x64', ctx, sources, pending=True))
    producer = {'status': qualification.PENDING, 'before': {'bytes': 1, 'sha256': 'a' * 64}}
    cb = {'schema': 1, 'status': 'BOUND_CONFIRMATION_BEFORE_EXECUTION', 'architecture': 'x64', 'context': ctx,
        'sources': sources, 'producer': producer, 'binaries': {'candidate': {'bytes': 1, 'sha256': 'b' * 64}}, 'time_ns': 3}
    ca = deepcopy(cb); ca.update(status=confirmation.PENDING, time_ns=4, errors=[])
    confirmation.verify_binding(cb, ca, 'x64', ctx, sources, producer)
    passed.append('confirmation-binding-positive')
    for name, mutate in (
        ('consumer-stale-attempt', lambda value: value['context'].update(run_attempt='2')),
        ('consumer-stale-producer', lambda value: value['producer']['before'].update(sha256='f' * 64)),
        ('consumer-pe-changed', lambda value: value['binaries']['candidate'].update(sha256='f' * 64)),
        ('consumer-qualified-type-forgery', lambda value: value.update(status='PASS'))):
        value = deepcopy(ca); mutate(value)
        rejected(name, lambda value=value: confirmation.verify_binding(cb, value, 'x64', ctx, sources, producer))
    rejected('missing-confirmation-architecture', lambda: confirmation.cross_result({'x64': {}}, {}))
    assert len(confirmation.policy()['schedule']) == 3456
    print(json.dumps({'status': 'PASS_SCOPED_PORTABLE_GUARDS', 'checks': passed, 'count': len(passed),
        'product_executions': 0, 'timing_measurements': 0}, indent=2))


if __name__ == '__main__': main()
