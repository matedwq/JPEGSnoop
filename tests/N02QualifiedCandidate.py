#!/usr/bin/env python3
"""Provisional selection and exact ordinary-product gates after runtime replay.

The original producer report and selection are retained byte for byte.  A new
selection names the qualification commit separately from the binary producer.
Full runtime replay is mandatory when making this new selection; subsequent
compact receipt checks do not claim to replay absent raw timing observations.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
from pathlib import Path
import shutil
import tempfile

import N02RuntimeQualification as runtime
import N02StableComparison as direct
import P7HistoricalContracts as contracts
import P7ProductBatch as batch
import P7ThreeWayProduct as three
from RC2Layout import rc2_observation

ARCHES = ('x64', 'ARM64')
ROLES = ('reference', 'candidate')
VERSION = '1.8.6.9.1'
SCHEMA = 'N02-RUNTIME-SELECTED-CANDIDATE-1'
BINDING_FILES = ('stable.exe', 'ltcg.exe', 'pgo.exe', 'controller.exe',
                 'profile-report.json', 'selection.json')
UI_COUNTS = {'scenarios': 18, 'states': 272, 'complete_pixel_pairs': 268,
             'dynamic_composite_pairs': 4}
REQUIRED_GATES = ['ordinary-direct-stable-full-49', 'ordinary-exact-ui-96-dpi',
                  'native-ownership', 'remaining-release-gates', 'owner-120-144-192-dpi']


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def choose_role(eligibility):
    eligible = eligibility['eligible_roles']
    assert type(eligible) is list
    assert eligible == [role for role in ('pgo', 'ltcg') if role in eligible]
    assert eligibility['status'] == 'RUNTIME_ELIGIBLE' and eligible, 'no runtime-eligible candidate'
    assert eligibility['release_ready'] is False and eligibility['selection_changed'] is False
    return 'pgo' if 'pgo' in eligible else 'ltcg'


def compact_runtime(folder, arch):
    """Verify retained receipt/decision bindings; raw replay happens in select()."""
    source = runtime.scope()
    report = load(folder / 'runtime-report.json')
    assert report['schema'] == runtime.POLICY and report['status'] == runtime.COMPLETE
    assert report['commit'] == runtime.revision() and report['producer'] == direct.PRODUCER
    assert report['arch'] == arch and report['scope'] == source
    assert report['release_ready'] is False and report['selection_changed'] is False
    receipts = runtime.binding_receipts(folder / 'binding', arch)
    assert report['binding'] == receipts and report['binaries'] == receipts['binaries']
    assert report['fixture_manifest'] == runtime.CORPUS_IDENTITY
    assert report['corpus_origin'] == runtime.CORPUS_ORIGIN
    assert report['modes'] == [list(mode) for mode in runtime.MODES]
    assert report['plan'] == [list(order) for order in runtime.prior.PLAN]
    assert report['repeats'] == runtime.REPEATS
    assert report['minimum_reference_aggregate_seconds'] == runtime.MIN_MEDIAN
    assert report['ratio_limit'] == runtime.LIMIT
    assert set(report['cases']) == {mode[0] for mode in runtime.MODES}
    actual = runtime.verdict(report)
    assert report['verdict'] == actual
    report_identity = batch.info(folder / 'runtime-report.json')
    assert load(folder / 'runtime-verdict.json') == {**actual, 'report': report_identity}
    proof = {
        'status': 'PASS_FOUR_MODE_RUNTIME_EVIDENCE_REPLAY', 'policy': runtime.POLICY,
        'arch': arch, 'commit': runtime.revision(), 'producer': direct.PRODUCER,
        'observations': 768, 'fixture_manifest': runtime.CORPUS_IDENTITY,
        'report': report_identity,
        'runtime_verdict': batch.info(folder / 'runtime-verdict.json'),
        'eligibility': actual, 'release_ready': False, 'selection_changed': False,
    }
    assert load(folder / 'runtime-replay.json') == proof
    return report, proof, receipts


def selection_value(folder, arch):
    report, proof, receipts = compact_runtime(folder, arch)
    role = choose_role(proof['eligibility'])
    original = load(folder / 'binding/profile-report.json')
    return {
        'schema': SCHEMA, 'status': 'SELECTED_PENDING_FINAL_QUALIFICATION',
        'release_ready': False, 'arch': arch, 'version': VERSION,
        'commit': runtime.revision(), 'qualification_commit': runtime.revision(),
        'producer_commit': direct.PRODUCER, 'producer_run': int(direct.RUN),
        'source_identity': report['scope'],
        'mode': 'QUALIFIED_EXISTING_PGO' if role == 'pgo' else 'LTCG',
        'runtime_role': role, 'profile_role': 'optimized' if role == 'pgo' else 'reference',
        'profile_original_decision': original['decision'],
        'historical_selection_preserved': receipts['files']['selection.json'],
        'historical_selection_mode': 'LTCG',
        'runtime_decision': proof['eligibility']['decision'],
        'exe': report['binaries'][role], 'filename': direct.selected_name(arch),
        'profile_report': receipts['files']['profile-report.json'],
        'clean_source_manifest': receipts['clean_source_manifest'],
        'controller': receipts['files']['controller.exe'],
        'published_stable': {'commit': direct.STABLE, 'exe': report['binaries']['stable']},
        'qualification_evidence': {
            name: batch.info(folder / name) for name in
            ('runtime-report.json', 'runtime-verdict.json', 'runtime-replay.json')},
        'raw_runtime_evidence': {
            'report': proof['report'], 'runtime_verdict': proof['runtime_verdict'],
            'corpus_origin': runtime.CORPUS_ORIGIN,
            'scope': 'Full retained-observation and frozen-byte replay at selection; raw files remain in the runtime artifact.'},
        'required_gates': REQUIRED_GATES,
    }


def verify_selected(folder, arch):
    value = load(folder / 'candidate-selection.json')
    assert value == selection_value(folder, arch)
    assert batch.info(folder / value['filename']) == value['exe']
    assert value['exe'] == batch.info(folder / 'binding' / (value['runtime_role'] + '.exe'))
    from P7OrdinaryProductUi import verify_version, version_of_source
    assert version_of_source() == VERSION
    verify_version(folder / value['filename'], VERSION)
    assert set(batch.manifest(folder / 'binding')) == set(BINDING_FILES)
    return value


def select(runtime_folder, corpus, arch, out):
    # This is deliberately a complete independent replay, not trust in a
    # prior green job or a stored decision field.
    proof = runtime.replay(runtime_folder, corpus, arch)
    out.mkdir(parents=True, exist_ok=False)
    batch.save(out / 'runtime-replay.json', proof)
    # Preserve the independent audit even when no product is eligible.  The
    # candidate receipt and executable are only written after this gate.
    role = choose_role(proof['eligibility'])
    (out / 'binding').mkdir()
    for name in BINDING_FILES:
        shutil.copyfile(runtime_folder / 'binding' / name, out / 'binding' / name)
    shutil.copyfile(runtime_folder / 'report.json', out / 'runtime-report.json')
    shutil.copyfile(runtime_folder / 'runtime-verdict.json', out / 'runtime-verdict.json')
    shutil.copyfile(out / 'binding' / (role + '.exe'), out / direct.selected_name(arch))
    batch.save(out / 'candidate-selection.json', selection_value(out, arch))
    return verify_selected(out, arch)


def replay_selection(selected, runtime_folder, corpus, arch):
    proof = runtime.replay(runtime_folder, corpus, arch)
    value = verify_selected(selected, arch)
    assert proof == load(selected / 'runtime-replay.json')
    assert batch.info(runtime_folder / 'report.json') == batch.info(selected / 'runtime-report.json')
    assert batch.info(runtime_folder / 'runtime-verdict.json') == batch.info(selected / 'runtime-verdict.json')
    for name in BINDING_FILES:
        assert batch.info(runtime_folder / 'binding' / name) == batch.info(selected / 'binding' / name)
    return {'status': 'PASS_RUNTIME_SELECTED_CANDIDATE_REPLAY', 'arch': arch,
            'commit': runtime.revision(), 'producer': direct.PRODUCER,
            'selection': batch.info(selected / 'candidate-selection.json'),
            'exe': value['exe'], 'mode': value['mode'], 'runtime_replay': proof,
            'release_ready': False}


def verify_observation(folder, case, expected, blobs):
    observed = load(folder / 'observation.json')
    assert observed['status'] == 'PASS' and observed['exit_code'] == 0
    assert observed['scope'] == 'UNMODIFIED_ORDINARY_GUI_EXE'
    assert observed['exe'] == expected and observed['inputs'] == case['inputs']
    assert observed['options'] == direct.normalized(three.DEFAULT_OPTIONS | case['options'])
    assert observed['profile_restored'] and observed['default_directory_restored']
    three.verify_completion(folder, observed, case)
    three.verify_diagnostics(folder, observed, case)
    batch.desktop_facts(batch.sidecar(folder, '.desktop.jsonl'))
    for entry in observed['logs'].values():
        three.bytes_for(blobs, entry)
    return observed


def verify_case(folder, case, arch, images, blobs):
    observations, inventories, truth, repeats = {}, {}, {}, {}
    identities = {}
    for role in ROLES:
        path = folder / role
        obs = verify_observation(path, case, images[role], blobs)
        observations[role] = obs
        identities[role] = batch.info(path / 'observation.json')
        obs = rc2_observation(obs, role)
        value = three.inventory(obs, blobs)
        inventories[role] = value
        # Both products are modern Stable/RC; historical .6 exceptions do not apply.
        truth[role] = three.check_truth(case, value, obs, blobs, role='candidate', arch=arch)
        if case['kind'] == 'repair' and case['mode'] == 'standalone':
            repeated_path = folder / (role + '-repeat')
            repeated = verify_observation(repeated_path, case, images[role], blobs)
            repeated = rc2_observation(repeated, role)
            identities[role + '-repeat'] = batch.info(repeated_path / 'observation.json')
            assert repeated['outputs_before'] == obs['exports'] and repeated['logs_before'] == obs['logs']
            assert all(repeated['exports'].get(name) == entry for name, entry in obs['exports'].items())
            added = {name: entry for name, entry in repeated['exports'].items() if name not in obs['exports']}
            assert len(added) == 3
            assert collections.Counter((entry['bytes'], entry['sha256']) for entry in added.values()) == collections.Counter(
                (entry['bytes'], entry['sha256']) for entry in obs['exports'].values())
            for entry in repeated['exports'].values():
                three.bytes_for(blobs, entry)
            repeats[role] = added
    before, after = (observations[role] for role in ROLES)
    delta = three.compare(inventories['reference'], inventories['candidate'])
    assert delta['status'] == 'PASS' and inventories['reference'] == inventories['candidate'], delta
    assert before['logs'] == after['logs'], 'public per-input reports changed'
    diagnostics = contracts.compare_diagnostics(before['diagnostics'], after['diagnostics'], case['options']['workers'])
    if repeats:
        assert repeats['reference'] == repeats['candidate'], 'standalone repeat changed'
    return {'status': 'PASS', 'inventories': inventories, 'truth': truth,
            'diagnostics': diagnostics, 'reports': before['logs'],
            'repeat_added': repeats, 'observations': identities}


def functional(selected, out, arch):
    assert os.name == 'nt' and os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    value = verify_selected(selected, arch)
    out.mkdir(parents=True, exist_ok=False)
    shutil.copytree(selected, out / 'selected')
    blobs = out / 'blobs'
    blobs.mkdir()
    root = out / 'selected'
    images = {'reference': value['published_stable']['exe'], 'candidate': value['exe']}
    executables = {'reference': root / 'binding/stable.exe', 'candidate': root / value['filename']}
    report = {
        'status': 'RUNNING', 'schema': SCHEMA, 'release_ready': False,
        'arch': arch, 'commit': runtime.revision(), 'producer': direct.PRODUCER,
        'stable_commit': direct.STABLE, 'selected_files': batch.manifest(root),
        'selection': batch.info(root / 'candidate-selection.json'),
        'executables': images, 'cases': {},
    }
    batch.save(out / 'report.json', report)
    cases = three.fixtures(out / 'inputs', False)
    assert len(cases) == 49
    for case in cases:
        source = case['source']
        inputs = batch.retain(source, blobs)
        state = direct.case_metadata(case)
        state['inputs'] = inputs
        folder = out / 'observations' / case['label']
        folder.mkdir(parents=True)
        for role in ROLES:
            batch.invoke(root / 'binding/controller.exe', executables[role], source,
                         out / 'owned-work', folder / role, blobs,
                         diagnostic_cohort=contracts.diagnostic_cohort(case), **case['options'])
            if case['kind'] == 'repair' and case['mode'] == 'standalone':
                batch.invoke(root / 'binding/controller.exe', executables[role], source,
                             out / 'owned-work', folder / (role + '-repeat'), blobs,
                             preserve_outputs=True, **case['options'])
            assert batch.manifest(source) == inputs
        state['result'] = verify_case(folder, state, arch, images, blobs)
        report['cases'][case['label']] = state
        batch.save(out / 'report.json', report)
        print('Runtime-selected direct Stable functional', arch, case['label'], 'PASS', flush=True)
    report['status'] = 'PASS_RUNTIME_SELECTED_DIRECT_STABLE_FUNCTIONAL'
    batch.save(out / 'report.json', report)
    return replay_functional(out, arch)


def replay_functional(out, arch, selected=None):
    value = verify_selected(out / 'selected', arch)
    if selected is not None:
        assert verify_selected(selected, arch) == value
        assert batch.manifest(selected) == batch.manifest(out / 'selected')
    report = load(out / 'report.json')
    assert report['schema'] == SCHEMA and report['status'] == 'PASS_RUNTIME_SELECTED_DIRECT_STABLE_FUNCTIONAL'
    assert report['release_ready'] is False and report['arch'] == arch
    assert report['commit'] == runtime.revision() and report['producer'] == direct.PRODUCER
    assert report['stable_commit'] == direct.STABLE
    assert report['selected_files'] == batch.manifest(out / 'selected')
    assert report['selection'] == batch.info(out / 'selected/candidate-selection.json')
    images = {'reference': value['published_stable']['exe'], 'candidate': value['exe']}
    assert report['executables'] == images
    # The existing 49-case historical generators are independently reproduced;
    # every observed source span, output and repair is checked from retained blobs.
    with tempfile.TemporaryDirectory() as temporary:
        cases = three.fixtures(Path(temporary) / 'inputs', False)
        assert len(cases) == 49 and set(report['cases']) == {case['label'] for case in cases}
        for case in cases:
            state = report['cases'][case['label']]
            assert state['inputs'] == batch.manifest(case['source'])
            assert all(state[key] == expected for key, expected in direct.case_metadata(case).items())
            assert state['result'] == verify_case(out / 'observations' / case['label'], state,
                                                  arch, images, out / 'blobs')
    comparisons = 0
    for historical_role, first, last in three.worker_pairs(report['cases']):
        if historical_role != 'candidate':
            continue
        for role in ROLES:
            assert report['cases'][first]['result']['inventories'][role] == report['cases'][last]['result']['inventories'][role], (role, first, last)
            comparisons += 1
    return {'status': 'PASS_RUNTIME_SELECTED_DIRECT_STABLE_FUNCTIONAL_REPLAY',
            'arch': arch, 'commit': runtime.revision(), 'producer': direct.PRODUCER,
            'cases': 49, 'worker_comparisons': comparisons, 'executables': images,
            'selection': report['selection'], 'release_ready': False}


def cross(root, selected=None):
    proofs = {arch: replay_functional(root / arch, arch,
                                      selected / arch if selected is not None else None)
              for arch in ARCHES}
    left, right = (load(root / arch / 'report.json') for arch in ARCHES)
    assert set(left['cases']) == set(right['cases']) and len(left['cases']) == 49
    for label, before in left['cases'].items():
        after = right['cases'][label]
        assert before['inputs'] == after['inputs'], label
        for role in ROLES:
            assert before['result']['inventories'][role] == after['result']['inventories'][role], (label, role)
    return {'status': 'PASS_RUNTIME_SELECTED_FUNCTIONAL_CROSS_ARCHITECTURE',
            'commit': runtime.revision(), 'cases': 49, 'architectures': proofs,
            'release_ready': False}


def replay_ui(folder, selected, arch):
    value = verify_selected(selected, arch)
    from P7FinalCandidate import ui
    result = ui(folder, selected, arch)
    assert result['status'] == 'PASS_ORDINARY_UI_REPLAY_WITH_OWNER_SHELL_POLICY'
    assert result['counts'] == UI_COUNTS and result['actual_dpi'] == 96
    assert result['exe'] == value['exe'] and result['commit'] == runtime.revision()
    assert result['surfaces']['whole_desktop_pairs_retained'] == 272
    assert result['surfaces']['dynamic_composite_pairs'] == 4
    assert result['surfaces']['all_raw_capture_triples_retained'] is True
    assert result['surfaces']['dynamic_foreground_pixel_parity_claimed'] is False
    return {'status': 'PASS_RUNTIME_SELECTED_ORDINARY_UI_REPLAY',
            'arch': arch, 'commit': runtime.revision(), 'producer': direct.PRODUCER,
            'selection': batch.info(selected / 'candidate-selection.json'), 'ui': result,
            'owner_dpi': 'PENDING_120_144_192', 'native_ownership': 'SEPARATE_GATE',
            'release_ready': False}


def preflight():
    checks = []
    for eligible, wanted in [(['pgo', 'ltcg'], 'pgo'), (['pgo'], 'pgo'), (['ltcg'], 'ltcg')]:
        assert choose_role({'eligible_roles': eligible, 'status': 'RUNTIME_ELIGIBLE',
                            'release_ready': False, 'selection_changed': False}) == wanted
        checks.append('selection-' + '-'.join(eligible))
    for eligible in ([], ['pgo', 'pgo'], ['ltcg', 'pgo'], ['stable'], 'pgo'):
        try:
            choose_role({'eligible_roles': eligible, 'status': 'RUNTIME_ELIGIBLE',
                         'release_ready': False, 'selection_changed': False})
        except AssertionError:
            checks.append('reject-invalid-eligibility')
        else:
            raise AssertionError(('invalid eligibility admitted', eligible))
    for field, value in [('status', 'BLOCKED_RUNTIME_QUALIFICATION'),
                         ('release_ready', True), ('selection_changed', True)]:
        decision = {'eligible_roles': ['pgo'], 'status': 'RUNTIME_ELIGIBLE',
                    'release_ready': False, 'selection_changed': False, field: value}
        try:
            choose_role(decision)
        except AssertionError:
            checks.append('reject-' + field)
        else:
            raise AssertionError(('invalid decision admitted', field))
    return {'status': 'PASS_PROVISIONAL_SELECTION_GUARDS', 'checks': checks,
            'synthetic_guards_only': True, 'product_execution_claimed': False,
            'release_ready': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('select', 'verify-selected', 'replay-selection', 'functional',
                                         'replay-functional', 'cross', 'replay-ui', 'preflight'))
    parser.add_argument('--arch', choices=ARCHES)
    for name in ('runtime', 'corpus', 'selected', 'out', 'folder', 'report'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    for name in ('runtime', 'corpus', 'selected', 'out', 'folder', 'report'):
        if getattr(args, name) is not None:
            setattr(args, name, getattr(args, name).resolve())
    if args.mode == 'preflight':
        result = preflight()
    elif args.mode == 'select':
        result = select(args.runtime, args.corpus, args.arch, args.out)
    elif args.mode == 'verify-selected':
        value = verify_selected(args.selected, args.arch)
        result = {'status': 'PASS_COMPACT_SELECTION_BINDINGS_ONLY', 'selection': value,
                  'raw_timing_replayed_here': False, 'release_ready': False}
    elif args.mode == 'replay-selection':
        result = replay_selection(args.selected, args.runtime, args.corpus, args.arch)
    elif args.mode == 'functional':
        result = functional(args.selected, args.out, args.arch)
    elif args.mode == 'replay-functional':
        result = replay_functional(args.out, args.arch, args.selected)
    elif args.mode == 'replay-ui':
        result = replay_ui(args.out or args.folder, args.selected, args.arch)
    else:
        result = cross(args.out or args.folder, args.selected)
    if args.report:
        batch.save(args.report, result)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
