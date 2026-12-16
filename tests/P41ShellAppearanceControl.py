"""Observe cold/warm Shell appearance with reversed original/native run order.

This diagnostic never turns pixel differences into a product PASS. It records
all three untouched captures and complete control/model state through the
already-built, hash-verified P4.1b hosts. No icon-cache clearing, screenshot
masking, tolerance, product patch, or preference mutation is performed.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import traceback

import P41MoreDialogs as cohort


def observe(evidence: Path, out: Path, arch: str, first: str):
    assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
    assert not out.exists()
    out.mkdir(parents=True)
    source = json.loads((evidence / 'p41-more-report.json').read_text(encoding='utf-8'))
    assert source['arch'] == arch
    assert source['source'] == cohort.source_gate(), 'exact previously built observer/product inputs'
    product = evidence / 'resource-product.exe'
    assert cohort.info(product) == cohort.first.RESOURCE_PRODUCTS[arch]
    executables = {mode: evidence / mode / 'P41MoreDialogs.exe' for mode in ('legacy', 'native')}
    assert {mode: cohort.info(exe) for mode, exe in executables.items()} == source['executables']
    assert source['manifests']['legacy'] == source['manifests']['native']
    case = next(row for row in cohort.CASES if row['name'] == 'settings-browse-accept-cancel')
    second = 'native' if first == 'legacy' else 'legacy'
    order = [first, second, second, first]
    report = {'schema': 'jpeg-snoop-shell-appearance-control-v1', 'status': 'RUNNING',
              'scope': 'DIAGNOSTIC_ONLY_NOT_PRODUCT_QUALIFICATION', 'arch': arch,
              'source_run': 49715044624, 'executables': source['executables'],
              'order': order, 'observations': [], 'environment_restored': False}
    environment = None
    try:
        environment = cohort.prepare_environment(out)
        report['environment'] = environment
        for index, mode in enumerate(order):
            folder = out / f'{index}-{mode}'
            assert cohort.registry_snapshot() == environment['registry_before']
            assert not Path(environment['default_directory']).exists()
            observed = cohort.run_case(executables[mode], product, folder, case, environment)
            assert not Path(environment['default_directory']).exists()
            assert cohort.registry_snapshot() == environment['registry_before']
            database = Path(environment['selected_directory']) / 'JPEGsnoop_db.dat'
            assert cohort.info(database) == environment['database']
            observed['side_effects'] = {'default_directory_created': False,
                                      'registry_unchanged': True, 'fixture_unchanged': True}
            cohort.save(folder / 'observation.json', observed)
            cohort.validate_observation(observed, case, environment)
            report['observations'].append({'sequence': index, 'mode': mode, 'directory': folder.name,
                                            'observation': cohort.info(folder / 'observation.json')})
        all_observations = [json.loads((out / row['directory'] / 'observation.json').read_text(encoding='utf-8'))
                            for row in report['observations']]
        report['snapshots'] = {}
        for name in cohort.snapshot_names(case):
            states = [row['snapshots'][name] for row in all_observations]
            controls = [{k: v for k, v in state.items() if k != 'raw'} for state in states]
            assert all(value == controls[0] for value in controls), ('different actual controls', name)
            report['snapshots'][name] = {'identical_controls': True,
                                        'raw': [state['raw'] for state in states],
                                        'identical_all_four': all(state['raw'] == states[0]['raw'] for state in states),
                                        'identical_last_three': all(state['raw'] == states[1]['raw'] for state in states[1:])}
        assert all(row['result'] == all_observations[0]['result'] for row in all_observations)
        report['status'] = 'OBSERVED'
    except Exception:
        report['status'] = 'FAIL'
        report['error'] = traceback.format_exc()
        raise
    finally:
        try:
            if environment:
                assert cohort.registry_snapshot() == environment['registry_before']
                assert not Path(environment['default_directory']).exists()
                selected = Path(environment['selected_directory'])
                database = selected / 'JPEGsnoop_db.dat'
                assert cohort.info(database) == environment['database']
                database.unlink()
                selected.rmdir()
                Path(environment['fixture_root']).rmdir()
                report['environment_restored'] = True
        finally:
            cohort.save(out / 'control.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--arch', choices=['x64', 'ARM64'], required=True)
    parser.add_argument('--first', choices=['legacy', 'native'], required=True)
    args = parser.parse_args()
    result = observe(args.evidence.resolve(), args.out.resolve(), args.arch, args.first)
    print(json.dumps({key: result[key] for key in ('scope', 'status', 'arch', 'order', 'snapshots', 'environment_restored')}, indent=2))
