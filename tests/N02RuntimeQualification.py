#!/usr/bin/env python3
"""Four-mode runtime eligibility for the exact retained RC products.

The producer's rejected PGO report and LTCG selection remain immutable.  This
separate receipt evaluates new, fixed observations of those same executable
bytes.  Runtime eligibility is not product qualification or release approval.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import os
from pathlib import Path
import statistics
import subprocess

import N02PerformanceFrozen as frozen
import N02PerformanceIsolation as prior
import P6NativeProductPgo as p6
from P7ProductBatch import info, save

ROOT = Path(__file__).resolve().parents[1]
PARENT = '96dfbfe42aadb9d67331f27754fc84942ce2aa38'
POLICY = 'N02-FROZEN-FOUR-MODE-1'
ALLOWED_CHANGES = {
    'tests/N02RuntimeQualification.py', 'tests/N02QualifiedCandidate.py',
    'tests/N02RuntimeQualificationGuards.py', 'tests/N02StopObservation.py',
    '.github/workflows/n02-runtime-qualification.yml',
    'docs/N0_2_VALIDATION_CONTRACT.md',
}
HISTORICAL_CHANGES = {
    '.github/workflows/n02-performance-frozen.yml',
    '.github/workflows/n02-performance-isolation.yml',
    '.github/workflows/n02-rc-stable-comparison.yml',
    'docs/N0_2_VALIDATION_CONTRACT.md', 'tests/N02PerformanceFrozen.py',
    'tests/N02PerformanceIsolation.py', 'tests/N02StableComparison.py',
    'tests/N02StopDiagnosis.py',
}
CORPUS_IDENTITY = {
    'bytes': 520600,
    'sha256': '3da3c6576d32f2db8a66510ad8d6e32cb9a368dc4b8b3c3e0d77827039bc51c4',
}
CORPUS_ORIGIN = {
    'run': 51817382662, 'commit': PARENT, 'artifact_id': 17861226284,
    'artifact_digest': 'f16506aac27713ed087bceb595703ed61dc107dee6a734ee63ece046b8a6e9b4',
    'artifact_name': 'frozen-performance-inputs',
}
MODES = p6.MODES
REPEATS = {'jpeg-1': 4, 'jpeg-128': 4, 'jpeg-repair-4': 4, 'mixed-repair-4': 6}
PAIRS = {
    'ltcg_vs_stable': ('stable', 'ltcg'),
    'pgo_vs_stable': ('stable', 'pgo'),
    'pgo_vs_ltcg': ('ltcg', 'pgo'),
}
MIN_MEDIAN = 8.0
LIMIT = 1.05
COMPLETE = 'FOUR_MODE_RUNTIME_OBSERVATIONS_COMPLETE'


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def revision():
    return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()


def scope():
    """Permit this stage's additions, retaining all production and old test bytes."""
    rows = subprocess.check_output(
        ['git', 'diff', '--name-status', PARENT, 'HEAD'], cwd=ROOT, text=True).splitlines()
    changed = {}
    for row in rows:
        status, name = row.split('\t')
        assert name in ALLOWED_CHANGES, ('unreviewed change', row)
        assert status == ('M' if name == 'docs/N0_2_VALIDATION_CONTRACT.md' else 'A'), row
        changed[name] = status
    assert {'tests/N02RuntimeQualification.py',
            '.github/workflows/n02-runtime-qualification.yml'} <= set(changed)
    historical = set(subprocess.check_output(
        ['git', 'diff', '--name-only', prior.PRODUCER, PARENT], cwd=ROOT, text=True).splitlines())
    assert historical == HISTORICAL_CHANGES, historical
    all_changes = set(subprocess.check_output(
        ['git', 'diff', '--name-only', prior.PRODUCER, 'HEAD'], cwd=ROOT, text=True).splitlines())
    assert all_changes <= HISTORICAL_CHANGES | ALLOWED_CHANGES, all_changes
    subprocess.run(['git', 'diff', '--exit-code', 'HEAD', '--'], cwd=ROOT, check=True)
    return {'producer_commit': prior.PRODUCER, 'qualification_commit': revision(),
            'production_sources_unchanged': True,
            'existing_controllers_and_oracles_unchanged': True,
            'stage_changes': changed}


def corpus(folder):
    assert info(folder / 'fixtures.json') == CORPUS_IDENTITY, 'unrecognized corpus manifest'
    return frozen.frozen(folder)


def binding_receipts(folder, arch):
    images = prior.binding(folder, arch)
    original = load(folder / 'profile-report.json')
    return {
        'binaries': images,
        'files': {name: info(folder / name) for name in
                  ('profile-report.json', 'selection.json', 'controller.exe')},
        'clean_source_manifest': original['clean_source_manifest'],
        'historical_profile_decision': original['decision'],
        'historical_selection_mode': 'LTCG',
    }


def analyze(blocks):
    """Calculate all three pairings from original cell times, never ratio ratios."""
    assert len(blocks) == len(prior.PLAN), 'incomplete balanced schedule'
    samples = {role: [] for role in prior.ROLES}
    spreads = {role: [] for role in prior.ROLES}
    ratios = {name: [] for name in PAIRS}
    for expected, rows in zip(prior.PLAN, blocks, strict=True):
        assert tuple(row['role'] for row in rows) == expected, 'role/order mismatch'
        assert [row['position'] for row in rows] == list(range(6)), 'position mismatch'
        times = {role: [row['seconds'] for row in rows if row['role'] == role]
                 for role in prior.ROLES}
        for role, values in times.items():
            assert len(values) == 2 and all(
                type(value) in (int, float) and math.isfinite(value) and value > 0
                for value in values), ('invalid measured time', role)
            samples[role].extend(values)
            spreads[role].append(max(values) / min(values))
        for name, (reference, candidate) in PAIRS.items():
            ratios[name].append(sum(times[candidate]) / sum(times[reference]))
    medians = {role: statistics.median(values) for role, values in samples.items()}
    controls = {role: statistics.median(values) for role, values in spreads.items()}
    comparisons = {}
    for name, (reference, candidate) in PAIRS.items():
        ratio = medians[candidate] / medians[reference]
        block_ratio = statistics.median(ratios[name])
        duration = medians[reference] >= MIN_MEDIAN
        control = max(controls[reference], controls[candidate]) <= LIMIT
        speed = max(ratio, block_ratio) <= LIMIT
        status = ('INELIGIBLE_DURATION' if not duration else
                  'REVIEW_CONTROL_BIAS' if not control else
                  'REVIEW_SLOWDOWN' if not speed else 'PASS')
        comparisons[name] = {
            'status': status, 'reference': reference, 'candidate': candidate,
            'reference_duration_eligible': duration,
            'median_ratio': ratio, 'median_block_ratio': block_ratio,
            'slowdown_gate_pass': speed, 'control_gate_pass': control,
            'block_ratios': ratios[name],
        }
    return {'medians': medians, 'same_binary_median_spread': controls,
            'comparisons': comparisons}


def eligibility(analyses, binaries, arch):
    """Preserve the original four-mode size/benefit policy and add Stable parity."""
    assert arch in ('x64', 'ARM64')
    assert set(analyses) == {mode[0] for mode in MODES}, 'all four modes are required'
    assert set(binaries) == set(prior.ROLES)
    for image in binaries.values():
        assert type(image['bytes']) is int and image['bytes'] > 0
    profile = {'arch': arch,
               'executables': {'reference': binaries['ltcg'], 'optimized': binaries['pgo']},
               'performance': {}}
    for name, analysis in analyses.items():
        assert set(analysis['comparisons']) == set(PAIRS)
        pair = analysis['comparisons']['pgo_vs_ltcg']
        profile['performance'][name] = {
            'status': pair['status'], 'candidate_over_reference': pair['median_ratio'],
            'median_block_ratio': pair['median_block_ratio'],
        }
    original_policy = p6.optimization_verdict(profile)
    stable_pass = {role: all(analysis['comparisons'][role + '_vs_stable']['status'] == 'PASS'
                             for analysis in analyses.values()) for role in ('ltcg', 'pgo')}
    budget = {'x64': 5065984, 'ARM64': 5993574}[arch]
    ltcg_eligible = stable_pass['ltcg'] and binaries['ltcg']['bytes'] <= budget
    pgo_eligible = stable_pass['pgo'] and original_policy['decision'] == 'PGO_ELIGIBLE'
    eligible = [role for role, passed in (('pgo', pgo_eligible), ('ltcg', ltcg_eligible)) if passed]
    return {
        'status': 'RUNTIME_ELIGIBLE' if eligible else 'BLOCKED_RUNTIME_QUALIFICATION',
        'decision': ('PGO_RUNTIME_ELIGIBLE' if pgo_eligible else
                     'LTCG_RUNTIME_ELIGIBLE' if ltcg_eligible else 'NO_RUNTIME_ELIGIBLE_CANDIDATE'),
        'eligible_roles': eligible,
        'stable_comparison_pass': stable_pass,
        'same_source_pgo_policy': original_policy,
        'ltcg_size_pass': binaries['ltcg']['bytes'] <= budget,
        'historical_decision_preserved': 'RETAIN_LTCG_OR_REVIEW',
        'historical_selection_preserved': 'LTCG',
        'release_ready': False, 'selection_changed': False,
        'required_followup': ['exact-ordinary-functional', 'exact-ordinary-ui',
                              'native-ownership', 'remaining-release-gates', 'owner-dpi'],
    }


def verdict(report):
    analyses = {name: analyze(case['blocks']) for name, case in report['cases'].items()}
    result = eligibility(analyses, report['binaries'], report['arch'])
    return {
        'schema': POLICY, 'arch': report['arch'], 'commit': report['commit'],
        'producer': report['producer'], 'scope': report['scope'],
        'binaries': report['binaries'], 'binding': report['binding'],
        'fixture_manifest': report['fixture_manifest'], 'corpus_origin': CORPUS_ORIGIN,
        'results': analyses, **result,
        'interpretation': ('New four-mode ordinary-product runtime eligibility for the exact '
                           'retained bytes; the historical producer report is not rewritten.'),
    }


def collect(out, assets, frozen_corpus, arch):
    assert os.name == 'nt' and os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    source = scope()
    fixture = corpus(frozen_corpus)
    images = prior.prepare(out, assets, arch)
    receipts = binding_receipts(out / 'binding', arch)
    report = {
        'schema': POLICY, 'status': 'RUNNING', 'release_ready': False, 'selection_changed': False,
        'commit': revision(), 'producer': prior.PRODUCER, 'arch': arch, 'scope': source,
        'binaries': images, 'binding': receipts, 'fixture': fixture,
        'fixture_manifest': CORPUS_IDENTITY, 'corpus_origin': CORPUS_ORIGIN,
        'modes': [list(mode) for mode in MODES], 'plan': [list(order) for order in prior.PLAN],
        'repeats': REPEATS, 'minimum_reference_aggregate_seconds': MIN_MEDIAN,
        'ratio_limit': LIMIT, 'cases': {},
    }
    save(out / 'report.json', report)
    for name, kind, workers, repair in MODES:
        case = {'warmup': [], 'blocks': [], 'baseline': {}, 'invocations': 0}
        report['cases'][name] = case
        for role in prior.ROLES:
            observation = p6.invoke(
                out / 'binding/controller.exe', out / 'binding' / (role + '.exe'),
                frozen_corpus / kind, fixture[kind], out / 'owned-work',
                out / 'holdout' / name / role, workers, repair)
            case['baseline'][role] = p6.comparable(observation)
        assert case['baseline']['stable'] == case['baseline']['ltcg'] == case['baseline']['pgo']
        for block, order in enumerate((prior.WARMUP,) + prior.PLAN, -1):
            rows = []
            for position, role in enumerate(order):
                observations = []
                for repeat in range(REPEATS[name]):
                    folder = out / 'timing' / name / f'b{block}-p{position}-s{repeat}'
                    observation = p6.invoke(
                        out / 'binding/controller.exe', out / 'binding' / (role + '.exe'),
                        frozen_corpus / kind, fixture[kind], out / 'owned-work',
                        folder, workers, repair)
                    assert p6.comparable(observation) == case['baseline'][role]
                    observations.append({'relative': folder.relative_to(out).as_posix(),
                                         'observation': info(folder / 'observation.json'),
                                         **observation['measurement']})
                    case['invocations'] += 1
                rows.append({'role': role, 'position': position,
                             'seconds': sum(value['seconds'] for value in observations),
                             'observations': observations})
            if block < 0:
                case['warmup'] = rows
            else:
                case['blocks'].append(rows)
            save(out / 'report.json', report)
            print('Four-mode runtime qualification', arch, name, block, flush=True)
        case['analysis'] = analyze(case['blocks'])
        save(out / 'report.json', report)
        print(json.dumps({'mode': name, **case['analysis']}), flush=True)
    assert corpus(frozen_corpus) == fixture
    assert binding_receipts(out / 'binding', arch) == receipts
    report['status'] = COMPLETE
    report['verdict'] = verdict(report)
    save(out / 'report.json', report)
    save(out / 'runtime-verdict.json', {**report['verdict'], 'report': info(out / 'report.json')})
    return replay(out, frozen_corpus, arch)


def replay(out, frozen_corpus, arch):
    source = scope()
    fixture = corpus(frozen_corpus)
    report = load(out / 'report.json')
    assert report['schema'] == POLICY and report['status'] == COMPLETE
    assert not report['release_ready'] and not report['selection_changed']
    assert report['commit'] == revision() and report['producer'] == prior.PRODUCER
    assert report['arch'] == arch and report['scope'] == source
    receipts = binding_receipts(out / 'binding', arch)
    assert report['binding'] == receipts and report['binaries'] == receipts['binaries']
    assert report['fixture'] == fixture and report['fixture_manifest'] == CORPUS_IDENTITY
    assert report['corpus_origin'] == CORPUS_ORIGIN
    assert report['plan'] == [list(order) for order in prior.PLAN]
    assert report['modes'] == [list(mode) for mode in MODES] and report['repeats'] == REPEATS
    assert report['minimum_reference_aggregate_seconds'] == MIN_MEDIAN and report['ratio_limit'] == LIMIT
    assert set(report['cases']) == {mode[0] for mode in MODES}
    total = 0
    for name, kind, workers, repair in MODES:
        case = report['cases'][name]
        assert set(case['baseline']) == set(prior.ROLES)
        for role in prior.ROLES:
            observation = frozen.observation(out / 'holdout' / name / role,
                                             report['binaries'][role], fixture[kind], workers, repair)
            assert p6.comparable(observation) == case['baseline'][role]
            total += 1
        assert case['baseline']['stable'] == case['baseline']['ltcg'] == case['baseline']['pgo']
        assert case['invocations'] == 6 * (len(prior.PLAN) + 1) * REPEATS[name]
        seen = 0
        for block, (order, rows) in enumerate(zip(
                (prior.WARMUP,) + prior.PLAN, [case['warmup']] + case['blocks'], strict=True), -1):
            assert tuple(row['role'] for row in rows) == order
            for position, row in enumerate(rows):
                assert row['position'] == position and len(row['observations']) == REPEATS[name]
                assert row['seconds'] == sum(value['seconds'] for value in row['observations'])
                for repeat, value in enumerate(row['observations']):
                    expected = f'timing/{name}/b{block}-p{position}-s{repeat}'
                    assert value['relative'] == expected
                    folder = out / expected
                    assert info(folder / 'observation.json') == value['observation']
                    observation = frozen.observation(folder, report['binaries'][row['role']],
                                                     fixture[kind], workers, repair)
                    assert p6.comparable(observation) == case['baseline'][row['role']]
                    assert observation['measurement'] == {key: value[key] for key in observation['measurement']}
                    seen += 1
        assert seen == case['invocations']
        total += seen
        assert analyze(case['blocks']) == case['analysis']
    assert total == 768
    actual = verdict(report)
    assert report['verdict'] == actual
    assert load(out / 'runtime-verdict.json') == {**actual, 'report': info(out / 'report.json')}
    return {'status': 'PASS_FOUR_MODE_RUNTIME_EVIDENCE_REPLAY', 'policy': POLICY,
            'arch': arch, 'commit': revision(), 'producer': prior.PRODUCER,
            'observations': total, 'fixture_manifest': CORPUS_IDENTITY,
            'report': info(out / 'report.json'),
            'runtime_verdict': info(out / 'runtime-verdict.json'), 'eligibility': actual,
            'release_ready': False, 'selection_changed': False}


def preflight():
    """Synthetic guard checks only; these do not stand in for product results."""
    def blocks(stable=10.0, ltcg=10.0, pgo=10.0):
        times = {'stable': stable, 'ltcg': ltcg, 'pgo': pgo}
        return [[{'role': role, 'position': position, 'seconds': times[role]}
                 for position, role in enumerate(order)] for order in prior.PLAN]

    checks = []

    def rejects(label, operation):
        try:
            operation()
        except (AssertionError, ValueError):
            checks.append(label)
        else:
            raise AssertionError(('invalid qualification accepted', label))

    images = {'stable': {'bytes': 100}, 'ltcg': {'bytes': 100}, 'pgo': {'bytes': 90}}
    good = {mode[0]: analyze(blocks()) for mode in MODES}
    assert eligibility(good, images, 'x64')['eligible_roles'] == ['pgo', 'ltcg']
    checks.append('complete-controlled-four-mode-policy')
    rejects('missing-mode', lambda: eligibility({k: v for k, v in good.items() if k != 'jpeg-1'}, images, 'x64'))
    rejects('missing-block', lambda: analyze(blocks()[:-1]))
    wrong = blocks(); wrong[0][0], wrong[0][1] = wrong[0][1], wrong[0][0]
    rejects('wrong-role-order', lambda: analyze(wrong))
    wrong = blocks(); wrong[0][0]['position'] = 4
    rejects('wrong-position', lambda: analyze(wrong))
    for invalid in (float('nan'), float('inf'), 0, -1, True):
        bad = blocks(); bad[0][0]['seconds'] = invalid
        rejects('non-positive-nonfinite-or-boolean-time', lambda bad=bad: analyze(bad))
    biased = blocks()
    for row in biased:
        next(value for value in row if value['role'] == 'pgo')['seconds'] *= 1.2
    assert analyze(biased)['comparisons']['pgo_vs_ltcg']['status'] == 'REVIEW_CONTROL_BIAS'
    checks.append('control-bias-blocks-pgo')
    slow = {mode[0]: analyze(blocks(pgo=10.6)) for mode in MODES}
    assert not eligibility(slow, images, 'x64')['same_source_pgo_policy']['performance_pass']
    assert eligibility(slow, images, 'x64')['eligible_roles'] == ['ltcg']
    checks.append('slowdown-blocks-pgo')
    short = {mode[0]: analyze(blocks(stable=7.99)) for mode in MODES}
    assert not eligibility(short, images, 'x64')['eligible_roles']
    checks.append('short-stable-duration-blocks-both')
    short = {mode[0]: analyze(blocks(ltcg=7.99, pgo=7.9)) for mode in MODES}
    assert eligibility(short, images, 'x64')['eligible_roles'] == ['ltcg']
    checks.append('short-ltcg-duration-blocks-pgo-admission')
    large = copy.deepcopy(images); large['pgo']['bytes'] = 111
    assert eligibility(good, large, 'x64')['eligible_roles'] == ['ltcg']
    checks.append('size-growth-blocks-pgo')
    equal = copy.deepcopy(images); equal['pgo']['bytes'] = equal['ltcg']['bytes']
    assert eligibility(good, equal, 'x64')['eligible_roles'] == ['ltcg']
    checks.append('no-size-or-speed-benefit-blocks-pgo')
    stable_regression = {mode[0]: analyze(blocks(ltcg=12.0, pgo=11.0)) for mode in MODES}
    decision = eligibility(stable_regression, images, 'x64')
    assert decision['same_source_pgo_policy']['decision'] == 'PGO_ELIGIBLE' and not decision['eligible_roles']
    checks.append('same-source-win-cannot-hide-stable-regression')
    varying = blocks()
    for row, reference, candidate in zip(varying, (10, 20, 30, 40, 50, 60),
                                         (20, 20, 30, 30, 30, 30), strict=True):
        for value in row:
            if value['role'] == 'ltcg': value['seconds'] = reference
            if value['role'] == 'pgo': value['seconds'] = candidate
    pair = analyze(varying)['comparisons']['pgo_vs_ltcg']
    assert pair['block_ratios'] == [2, 1, 1, .75, .6, .5] and pair['median_block_ratio'] == .875
    assert pair['median_ratio'] != pair['median_block_ratio']
    checks.append('direct-original-block-pgo-ltcg-ratios')
    assert sum(6 * (len(prior.PLAN) + 1) * REPEATS[name] + 3 for name, *_ in MODES) == 768
    return {'status': 'PASS_RUNTIME_POLICY_GUARDS', 'synthetic_guards_only': True,
            'product_execution_claimed': False, 'checks': checks,
            'observations_per_architecture': 768, 'release_ready': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('collect', 'replay', 'preflight'))
    parser.add_argument('--out', type=Path)
    parser.add_argument('--arch', choices=('x64', 'ARM64'))
    parser.add_argument('--corpus', type=Path)
    parser.add_argument('--assets', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    if args.mode == 'preflight':
        result = preflight()
    else:
        assert args.out and args.arch and args.corpus
        if args.mode == 'collect':
            assert args.assets
            result = collect(args.out.resolve(), args.assets.resolve(), args.corpus.resolve(), args.arch)
        else:
            result = replay(args.out.resolve(), args.corpus.resolve(), args.arch)
    if args.report:
        save(args.report.resolve(), result)
    print(json.dumps(result), flush=True)
    if args.mode != 'preflight' and not result['eligibility']['eligible_roles']:
        raise SystemExit('No runtime-eligible candidate; complete evidence retained for review')


if __name__ == '__main__':
    main()
