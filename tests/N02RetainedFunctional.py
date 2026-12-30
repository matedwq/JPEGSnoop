#!/usr/bin/env python3
"""Full ordinary functional evidence for both retained corrected-source products.

The original producer and its rejected/incomplete runtime evidence remain
immutable. Functional coverage does not select either LTCG or PGO, replace a
timing verdict, or qualify a release. Existing 49-case oracles are reused.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import traceback

import N62Evidence as diagnostic
import N02QualifiedCandidate as qualified
import N02StableComparison as direct
import P7HistoricalContracts as contracts
import P7ProductBatch as batch
import P7ThreeWayProduct as three

ROOT = Path(__file__).resolve().parents[1]
VERIFIER = ROOT / 'tests'
SCHEMA = 'N62-RETAINED-ORDINARY-FUNCTIONAL-1'
PRODUCER = '8ba09e9c6951db70f2061725c38dda0dabf25e48'
PRODUCER_RUN = 51944090409
ARCHES = ('x64', 'ARM64')
PRODUCTS = ('ltcg', 'pgo')
ROLES = ('reference', 'candidate')
COMPLETE = 'PASS_RETAINED_ORDINARY_FUNCTIONAL_MATRIX'


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def revision():
    return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()


def current_run():
    assert os.environ.get('GITHUB_ACTIONS') == 'true'
    value = {'repository': os.environ['GITHUB_REPOSITORY'],
             'run_id': int(os.environ['GITHUB_RUN_ID']),
             'run_attempt': int(os.environ['GITHUB_RUN_ATTEMPT'])}
    validate_run(value, current=False)
    return value


def validate_run(value, current=True):
    assert set(value) == {'repository', 'run_id', 'run_attempt'}
    assert value['repository'] == 'matedwq/JPEGSnoop'
    assert type(value['run_id']) is int and value['run_id'] > 0
    assert type(value['run_attempt']) is int and value['run_attempt'] > 0
    assert value['run_id'] != PRODUCER_RUN, 'functional coverage must identify its own workflow run'
    if current and os.environ.get('GITHUB_ACTIONS') == 'true':
        assert value == current_run(), 'different functional workflow run or attempt'


def no_selection(report):
    for key in ('release_ready', 'runtime_qualified', 'selection_changed', 'timing_comparison_claimed'):
        assert report[key] is False, ('functional evidence cannot claim', key)


def images_for(binding, product):
    assert product in PRODUCTS
    return {'reference': binding['binaries']['stable'], 'candidate': binding['binaries'][product]}


def collect(out, assets, arch, product):
    assert os.name == 'nt' and os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    source = diagnostic.scope()
    run = current_run()
    out.mkdir(parents=True, exist_ok=False)
    binding = diagnostic.bind(out, assets, arch, VERIFIER)
    images = images_for(binding, product)
    paths = {'reference': out / 'binding/stable.exe',
             'candidate': out / 'binding' / (product + '.exe')}
    report = {
        'schema': SCHEMA, 'status': 'RUNNING', 'arch': arch, 'product': product,
        'commit': revision(), 'source': source, 'measurement_run': run,
        'producer_commit': revision(), 'producer_run': binding['producer']['run_id'],
        'producer_attempt': binding['producer']['run_attempt'],
        'stable_commit': direct.STABLE, 'binding': binding, 'executables': images,
        'cases': {}, 'release_ready': False, 'runtime_qualified': False,
        'selection_changed': False, 'timing_comparison_claimed': False,
        'runtime_failure_run_preserved': PRODUCER_RUN,
    }
    batch.save(out / 'report.json', report)
    blobs = out / 'blobs'
    try:
        cases = three.fixtures(out / 'inputs', False)
        assert len(cases) == 49
        for case in cases:
            state = direct.case_metadata(case)
            state['inputs'] = batch.retain(case['source'], blobs)
            report['active_case'] = case['label']
            report['cases'][case['label']] = state
            batch.save(out / 'report.json', report)
            folder = out / 'observations' / case['label']
            folder.mkdir(parents=True)
            for role in ROLES:
                report['active_role'] = role
                batch.invoke(out / 'binding/controller.exe', paths[role], case['source'],
                             out / 'owned-work', folder / role, blobs,
                             diagnostic_cohort=contracts.diagnostic_cohort(case), **case['options'])
                if case['kind'] == 'repair' and case['mode'] == 'standalone':
                    batch.invoke(out / 'binding/controller.exe', paths[role], case['source'],
                                 out / 'owned-work', folder / (role + '-repeat'), blobs,
                                 preserve_outputs=True, **case['options'])
                assert batch.manifest(case['source']) == state['inputs']
            state['result'] = qualified.verify_case(folder, state, arch, images, blobs)
            batch.save(out / 'report.json', report)
            print('Retained ordinary functional', arch, product, case['label'], 'PASS', flush=True)
        assert diagnostic.verify_binding(out, assets, arch, VERIFIER) == binding
        assert diagnostic.scope() == source
        report.pop('active_case', None)
        report.pop('active_role', None)
        report['status'] = COMPLETE
        batch.save(out / 'report.json', report)
        return replay(out, assets, arch, product)
    except BaseException as error:
        report.update(status='INTERRUPTED' if isinstance(error, KeyboardInterrupt) else 'FAIL',
                      error=traceback.format_exc())
        # Preserve the active case and actual retained observer files. An
        # interrupted desktop is never inferred to have completed cleanup.
        batch.save(out / 'report.json', report)
        raise


def replay(out, assets, arch, product):
    binding = diagnostic.verify_binding(out, assets, arch, VERIFIER)
    report = load(out / 'report.json')
    assert report['schema'] == SCHEMA and report['status'] == COMPLETE
    assert report['arch'] == arch and report['product'] == product
    assert report['commit'] == revision() and report['source'] == diagnostic.scope()
    validate_run(report['measurement_run'])
    assert report['producer_commit'] == revision() and report['producer_run'] == binding['producer']['run_id']
    assert report['producer_attempt'] == 1 and report['runtime_failure_run_preserved'] == PRODUCER_RUN
    assert report['stable_commit'] == direct.STABLE and report['binding'] == binding
    no_selection(report)
    images = images_for(binding, product)
    assert report['executables'] == images
    with tempfile.TemporaryDirectory() as temporary:
        cases = three.fixtures(Path(temporary) / 'inputs', False)
        assert len(cases) == 49 and set(report['cases']) == {case['label'] for case in cases}
        for case in cases:
            state = report['cases'][case['label']]
            assert state['inputs'] == batch.manifest(case['source'])
            for entry in state['inputs'].values():
                three.bytes_for(out / 'blobs', entry)
            assert all(state[key] == value for key, value in direct.case_metadata(case).items())
            assert state['result'] == qualified.verify_case(
                out / 'observations' / case['label'], state, arch, images, out / 'blobs')
    comparisons = 0
    for historical_role, first, last in three.worker_pairs(report['cases']):
        if historical_role != 'candidate':
            continue
        for role in ROLES:
            assert report['cases'][first]['result']['inventories'][role] == report['cases'][last]['result']['inventories'][role]
            comparisons += 1
    assert comparisons == 62
    return {
        'schema': SCHEMA, 'status': 'PASS_RETAINED_ORDINARY_FUNCTIONAL_REPLAY',
        'arch': arch, 'product': product, 'commit': revision(),
        'measurement_run': report['measurement_run'],
        'producer_commit': revision(), 'producer_run': binding['producer']['run_id'],
        'producer_attempt': binding['producer']['run_attempt'],
        'binding': binding, 'executables': images, 'cases': 49,
        'worker_comparisons': comparisons, 'report': batch.info(out / 'report.json'),
        'release_ready': False, 'runtime_qualified': False, 'selection_changed': False,
        'timing_comparison_claimed': False, 'replay_platform': sys.platform,
        'required_followup': ['complete-valid-runtime-evidence', 'exact-ordinary-ui',
                              'native-ownership-and-original-stop', 'owner-dpi'],
    }


def cross(root, assets):
    assert sys.platform == 'linux'
    proofs, reports = {}, {}
    for arch in ARCHES:
        for product in PRODUCTS:
            folder = root / arch / product
            proof = replay(folder, assets / arch, arch, product)
            assert load(folder / 'functional-replay.json') == proof
            proofs[arch + '/' + product] = proof
            reports[arch + '/' + product] = load(folder / 'report.json')
    assert len({json.dumps(row['measurement_run'], sort_keys=True) for row in reports.values()}) == 1
    reference = reports['x64/ltcg']
    for label, case in reference['cases'].items():
        for key, report in reports.items():
            other = report['cases'][label]
            assert case['inputs'] == other['inputs'], (key, label)
            for role in ROLES:
                assert case['result']['inventories'][role] == other['result']['inventories'][role], (key, label, role)
    return {
        'schema': SCHEMA, 'status': 'PASS_RETAINED_LTCG_PGO_FUNCTIONAL_CROSS_ARCHITECTURE',
        'commit': revision(), 'products': proofs, 'cases_per_product': 49,
        'release_ready': False, 'runtime_qualified': False, 'selection_changed': False,
        'timing_comparison_claimed': False,
    }


def preflight():
    # This wrapper must reject accidental admission claims and absent products.
    # Exact byte/repair/truth guards remain in the unchanged underlying oracle.
    good = {key: False for key in ('release_ready', 'runtime_qualified',
                                   'selection_changed', 'timing_comparison_claimed')}
    no_selection(good)
    rejected = []
    for key in good:
        try:
            no_selection({**good, key: True})
        except AssertionError:
            rejected.append(key)
        else:
            raise AssertionError(('functional claim admitted', key))
    with tempfile.TemporaryDirectory() as temporary:
        cases = three.fixtures(Path(temporary) / 'inputs', False)
        assert len(cases) == len({case['label'] for case in cases}) == 49
        metadata = {case['label']: direct.case_metadata(case) for case in cases}
        assert sum(2 for role, _, _ in three.worker_pairs(metadata) if role == 'candidate') == 62
    return {'status': 'PASS_RETAINED_FUNCTIONAL_WRAPPER_PREFLIGHT', 'schema': SCHEMA,
            'cases': 49, 'worker_comparisons': 62, 'expected_rejections': rejected,
            'product_execution_claimed': False, **good}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('collect', 'replay', 'cross', 'preflight'))
    parser.add_argument('--arch', choices=ARCHES)
    parser.add_argument('--product', choices=PRODUCTS)
    for name in ('assets', 'out', 'report'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    for name in ('assets', 'out', 'report'):
        value = getattr(args, name)
        if value is not None:
            setattr(args, name, value.resolve())
    if args.action == 'preflight':
        result = preflight()
    elif args.action == 'cross':
        assert args.out and args.assets
        result = cross(args.out, args.assets)
    else:
        assert args.out and args.assets and args.arch and args.product
        result = (collect if args.action == 'collect' else replay)(args.out, args.assets, args.arch, args.product)
    if args.report:
        batch.save(args.report, result)
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
