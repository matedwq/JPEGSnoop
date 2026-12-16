"""Prospective long observations using the exact retained Windows executables.

The committed plan is fixed after the preceding run finishes. It names only
the remaining unqualified ARM64 mixed-family control. Both architectures'
qualified JPEG controls and the complete x64 verdict are retained. Every new
observation sums sixteen fresh ordinary-return processes. This helper cannot
replace a previous measured slowdown with PASS.
"""
import argparse
import json
from pathlib import Path
import platform
import shutil
import struct
import time

from P12HistoricalBaseline import input_manifest, sha
from P12HistoricalVideoPerformance import photo_outputs
from NativeApplicationTiming import BLOCKS, CASES, LIMIT, ROLES, analyze, fixture, plan, qualify
from NativeApplicationValidation import counters, public_summary
from NativeApplicationValidationTiming import (
    COUNT, WORKERS, exact_outputs, mixed_fixture)
import WindowsNativeBatchRegression as batch

REPEATS = 16
METHODS = ('NativeCodecTimingConfirmation.py', 'NativeApplicationTiming.py',
           'NativeApplicationValidationTiming.py', 'NativeApplicationValidation.py',
           'P12HistoricalVideoPerformance.py', 'P12HistoricalBaseline.py',
           'WindowsNativeBatchRegression.py')
RECIPES = {label: ('jpeg', repair, workers, count)
           for label, repair, workers, count in CASES}
RECIPES.update({f'mixed-repair1-w{workers}': ('mixed', True, workers, COUNT)
                for workers in WORKERS})


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def retained_reports(evidence, design, arch):
    expected = design['retained_evidence'][arch]
    names = ('evidence/report.json', 'recovery.json', 'active-stop.json',
             'timing-control.json', 'mixed-codec-timing.json')
    hashes = {name: sha((evidence / name).read_bytes()) for name in names}
    assert hashes == expected['report_sha256'], (arch, hashes)
    reports = {name: read(evidence / name) for name in names}
    assert reports['evidence/report.json']['status'] == 'PASS'
    for name in ('recovery.json', 'active-stop.json'):
        assert reports[name]['status'] == 'PASS', name
    jpeg = reports['timing-control.json']
    calculated = qualify(jpeg['cases'], jpeg['longer_confirmations'])
    assert jpeg['status'] == 'PASS' and jpeg['qualification'] == calculated
    assert all(value.startswith('PASS') for value in calculated.values())
    return reports, hashes


def retained_case(evidence, label):
    filename = 'mixed-codec-timing.json' if RECIPES[label][0] == 'mixed' else 'timing-control.json'
    report = read(evidence / filename)
    previous = {'raw': report['cases'][label]}
    if label in report.get('longer_confirmations', {}):
        previous['four_process_confirmation'] = report['longer_confirmations'][label]
    assert all(item['status'] in ('PASS', 'REVIEW_CONTROL_BIAS', 'REVIEW_SLOWDOWN')
               for item in previous.values()), (label, previous)
    return previous


def invoke(exe, source, destination, evidence, kind, expected, role, workers, repair):
    metrics = {}
    evidence.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    try:
        out, logs, status = batch.invoke(exe, source, destination,
            formats='JPG' if kind == 'jpeg' else '*', workers=workers,
            auto_repair=repair, timeout=300, memory_metrics=metrics, private_limit=LIMIT)
    except BaseException:
        if destination.exists(): shutil.copytree(destination, evidence / 'failed-invocation')
        raise
    seconds = time.perf_counter() - started
    shutil.copyfile(destination / 'native_status.txt', evidence / 'native_status.txt')
    shutil.copytree(logs, evidence / 'logs')
    try:
        if kind == 'jpeg':
            files = photo_outputs(out, expected)
            count = len(expected)
        else:
            files = exact_outputs(out, source, expected)
            count = expected['count']
        assert f'Batch workers: requested {workers}, started {workers}, input files {count}' in status
    except BaseException:
        shutil.copytree(out, evidence / 'unexpected-exports')
        raise
    (evidence / 'export-manifest.json').write_text(json.dumps(files, indent=2), encoding='utf-8')
    row = {'seconds': seconds, 'process_seconds': metrics['elapsed_seconds'],
        'memory': metrics, 'files': files, 'logs': input_manifest(logs),
        'summary': public_summary(status), 'exact_outputs_checked': True}
    if role == 'candidate':
        stats = counters(status)
        if kind == 'mixed':
            assert stats['requests'] == 9 * count and stats['complete'] > 0 and stats['fallbacks'] > 0, stats
            if workers == 1:
                assert stats['complete'] == 7 * count and stats['partial'] == 2 * count, stats
        else:
            assert stats['requests'] == 0, stats
        row['native_validation'] = stats
    shutil.rmtree(destination)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('evidence', 'run-metadata', 'plan', 'root', 'report'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--arch', choices=('x64', 'ARM64'), required=True)
    args = parser.parse_args()
    evidence, root, output = args.evidence.resolve(), args.root.resolve(), args.report.resolve()
    design, run_metadata = read(args.plan), read(args.run_metadata)
    assert args.arch == design['measurement_architecture'] == 'ARM64'
    methods = {name: sha(Path(__file__).with_name(name).read_bytes()) for name in METHODS}
    assert methods == design['method_sha256']
    assert design['complete_processes_per_observation'] == REPEATS
    assert design['blocks'] == BLOCKS
    labels = design['modes']
    assert labels and len(labels) == len(set(labels)) and set(labels) <= set(RECIPES)
    assert run_metadata['id'] == design['source_run']
    assert run_metadata['head_sha'] == design['source_head']
    assert run_metadata['status'] == 'completed'
    source_reports, source_hashes = retained_reports(evidence, design, args.arch)
    ownership = source_reports['evidence/report.json']
    native = ownership['native_windows']
    assert native['product_native_validation']['status'] == 'PASS'
    assert native['reference']['pin'] == 'a3b71686340c479512bf4e1a47ba5fc873fcc6d7'
    executables = {'reference': evidence / 'evidence/reference/LegacyForensic.exe',
                  'candidate': evidence / 'build/NativeApplicationBatchCli.exe'}
    binary_hashes = {role: sha(exe.read_bytes()) for role, exe in executables.items()}
    assert binary_hashes == design['retained_evidence'][args.arch]['binary_sha256']
    assert binary_hashes['reference'] == native['reference']['exe']['sha256']
    assert binary_hashes['candidate'] == native['binary']['sha256']
    assert native['binary']['architecture'] == args.arch
    for exe in executables.values():
        raw = exe.read_bytes()
        pe = struct.unpack_from('<I', raw, 0x3c)[0]
        assert struct.unpack_from('<H', raw, pe + 4)[0] == {'x64': 0x8664, 'ARM64': 0xaa64}[args.arch]
    root.mkdir(parents=True, exist_ok=False)
    output.parent.mkdir(parents=True, exist_ok=True)
    jpeg = None
    if any(RECIPES[label][0] == 'jpeg' for label in labels):
        (root / 'jpeg').mkdir()
        jpeg = fixture(root / 'jpeg')
    mixed = None
    if any(RECIPES[label][0] == 'mixed' for label in labels):
        mixed = json.loads(json.dumps(mixed_fixture(root / 'mixed', evidence / 'evidence/validation')))
    prior_reports = {name: source_reports[name]
                     for name in ('timing-control.json', 'mixed-codec-timing.json')}
    remaining = {label for name, previous in prior_reports.items()
                 for label, row in previous['cases'].items()
                 if not (previous['qualification'][label] if name == 'timing-control.json'
                         else row['status']).startswith('PASS')}
    assert set(labels) == remaining, (labels, remaining)
    result = {'status': 'RUNNING', 'architecture': args.arch, 'host': platform.platform(),
        'plan': design, 'plan_sha256': sha(args.plan.read_bytes()), 'binary_sha256': binary_hashes,
        'source_run_metadata': run_metadata,
        'source_report_sha256': source_hashes,
        'method_sha256': methods,
        'scope': 'Same retained EXEs; sixteen complete normal-return processes per fixed balanced observation; every output and full public log checked; all earlier raw verdicts preserved',
        'prior_reports': prior_reports, 'cases': {}}
    def save(): output.write_text(json.dumps(result, indent=2), encoding='utf-8')
    save()
    for label in labels:
        kind, repair, workers, count = RECIPES[label]
        if kind == 'jpeg':
            source, expected = jpeg[:2] if count == 24 else jpeg[2:]
        else:
            source, expected = root / 'mixed', mixed
        before = input_manifest(source)
        previous = retained_case(evidence, label)
        prior_raw = previous['raw']
        if kind == 'jpeg':
            assert before == prior_raw['inputs'], label
        else:
            assert mixed == prior_reports['mixed-codec-timing.json']['fixture'], label
        case = {'status': 'RUNNING', 'inputs': before, 'repair': repair, 'workers': workers,
            'kind': kind, 'previous': previous, 'blocks': [], 'warmup': []}
        result['cases'][label] = case
        save()
        golden = None
        for block in range(-1, BLOCKS):
            rows = []
            for position, role in enumerate(plan(block)):
                invocations = []
                for repetition in range(REPEATS):
                    record = output.parent / 'status' / label / f'block{block}' / f'{position}-{role}-{repetition}'
                    one = invoke(executables[role], source, root / 'replayed-path', record,
                        kind, expected, role, workers, repair)
                    exact = {field: one.pop(field) for field in ('files', 'logs', 'summary')}
                    if golden is None:
                        golden = exact
                        assert golden['files'] == prior_raw['files'], label
                    assert exact == golden, (label, block, position, repetition, role)
                    one['output_count'] = len(golden['files'])
                    invocations.append(one)
                # The exact corpus is checked around each sixteen-process
                # observation. Every individual invocation verifies all output
                # bytes, counts, paths and public per-input report bytes.
                assert input_manifest(source) == before, label
                row = {'role': role, 'position': position,
                    'seconds': sum(item['seconds'] for item in invocations), 'invocations': invocations}
                rows.append(row)
                print('Long retained-binary timing', label, block, position, role,
                      round(row['seconds'], 6), flush=True)
            if block < 0: case['warmup'] = rows
            else: case['blocks'].append(rows)
            save()
        case.update(analyze(case['blocks']))
        case['files'] = golden['files']
        case['public_logs'] = golden['logs']
        case['semantic_summary'] = golden['summary']
        case['earlier_slowdown_gates_pass'] = all(item['slowdown_gate_pass'] for item in previous.values())
        case['qualification'] = 'PASS_LONGER_CONFIRMATION' if (
            case['status'] == 'PASS' and case['earlier_slowdown_gates_pass']) else 'REVIEW'
        save()
        print('Long retained-binary timing summary ' + json.dumps({
            key: case[key] for key in ('status', 'qualification', 'candidate_over_reference',
                'median_block_ratio', 'same_binary_median_spread', 'earlier_slowdown_gates_pass')
        } | {'case': label}), flush=True)
    qualification = {}
    for name, previous in prior_reports.items():
        for label, row in previous['cases'].items():
            if label in result['cases']:
                qualification[label] = result['cases'][label]['qualification']
            elif name == 'timing-control.json':
                qualification[label] = previous['qualification'][label]
            else:
                qualification[label] = 'PASS' if row['status'] == 'PASS' else 'REVIEW'
    result['qualification'] = qualification
    result['binary_sha256_after'] = {role: sha(exe.read_bytes()) for role, exe in executables.items()}
    assert result['binary_sha256_after'] == binary_hashes
    result['status'] = 'PASS' if all(value.startswith('PASS') for value in qualification.values()) else 'REVIEW'
    save()
    assert result['status'] == 'PASS', qualification


def cross(root, output):
    arm = read(root / 'ARM64/confirmation.json')
    retained, hashes = retained_reports(root / 'x64', arm['plan'], 'x64')
    jpeg, mixed = retained['timing-control.json'], retained['mixed-codec-timing.json']
    native = retained['evidence/report.json']['native_windows']
    checks = {'architectures': jpeg['architecture'] == mixed['architecture'] == 'x64' and
                  arm['architecture'] == 'ARM64',
        'retained_x64_timing': jpeg['status'] == mixed['status'] == 'PASS',
        'confirmed_arm64_timing': arm['status'] == 'PASS',
        'fixed_cases': set(arm['cases']) == set(arm['plan']['modes']),
        'x64_binary_hashes': arm['plan']['retained_evidence']['x64']['binary_sha256'] == {
            'reference': native['reference']['exe']['sha256'], 'candidate': native['binary']['sha256']}}
    for name in ('timing-control.json', 'mixed-codec-timing.json'):
        a, b = retained[name], arm['prior_reports'][name]
        checks[name + '-same_cases'] = set(a['cases']) == set(b['cases'])
        if name == 'mixed-codec-timing.json':
            checks[name + '-same_fixture'] = a['fixture'] == b['fixture']
        for label, row in a['cases'].items():
            checks[label + '-retained_exports'] = row['files'] == b['cases'][label]['files']
            if name == 'timing-control.json':
                checks[label + '-retained_inputs'] = row['inputs'] == b['cases'][label]['inputs']
            if label in arm['cases']:
                checks[label + '-confirmed_exports'] = row['files'] == arm['cases'][label]['files']
                expected_inputs = row['inputs'] if name == 'timing-control.json' else a['fixture']['inputs']
                checks[label + '-confirmed_inputs'] = expected_inputs == arm['cases'][label]['inputs']
    result = {'status': 'PASS' if all(checks.values()) else 'FAIL', 'checks': checks,
        'native_performance_verdicts': {'x64_retained': [jpeg['status'], mixed['status']],
                                       'ARM64_confirmed': arm['status']},
        'retained_x64_report_sha256': hashes,
        'retained_x64_reports': {'jpeg': jpeg, 'mixed': mixed},
        'scope': 'Existing x64 PASS retained without rerunning; exact corpus/export comparison with retained ARM64 JPEG and newly confirmed ARM64 mixed control; raw verdicts preserved'}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2), encoding='utf-8')
    assert result['status'] == 'PASS', checks


if __name__ == '__main__':
    import sys
    if len(sys.argv) == 4 and sys.argv[1] == '--cross-arch':
        cross(Path(sys.argv[2]), Path(sys.argv[3]))
    else: main()
