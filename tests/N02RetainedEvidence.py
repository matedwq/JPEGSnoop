#!/usr/bin/env python3
"""Bind retained products through the unchanged historical asset verifier.

The verifier runs in its own exact, independent 935b6a8 checkout and executes
its real scope check.  Current qualification source/run identities are kept
separate from that verifier and from the original 8ba profile producer.  No
historical scope, receipt, observation or eligibility decision is rewritten.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import shutil
import subprocess
import sys

import N02MeasurementDiagnostics as historical
import P7ProductBatch as batch

ROOT = Path(__file__).resolve().parents[1]
POLICY = 'N02-RETAINED-PRODUCT-EVIDENCE-1'
PARENT = '935b6a85c43d0bd74350500defd25af8c2f493b8'
CHECKER_TREE = '3c8a46ab631edd83566bda9082d272b830517a08'
BUNDLE_RUN = 51968605446
PRODUCER = dict(historical.PRODUCER)
ARCHES = ('x64', 'ARM64')
# PARENT remains the historical asset verifier. The UI controller change
# has its own exact base, independently of the assets and their producer.
UI_BASE = '0bf7cb913f091963f504fb8c2f32739c74933c73'
ALLOWED = {
    'tests/N02RetainedEvidence.py': 'M',
    'tests/N02RetainedUi.py': 'M',
    'tests/P44NativeProductGui.py': 'M',
    'tests/P44ProductBatch.py': 'M',
    'tests/P44BatchFixtureTest.py': 'A',
    'tests/P7DialogReadinessTest.py': 'A',
    '.github/workflows/n02-shell-readiness.yml': 'A',
    'docs/N0_2_VALIDATION_CONTRACT.md': 'M',
}
UI_COMMIT = 'e7f968482483dd4fdc6f4316b4a65a6a18a864a5'
INTEGRATION = '69c52f5599dc21716bb677d1d55a3d644f0fcef4'
FINAL_CHANGES = {
    '.github/workflows/n02-retained-qualification.yml': 'M',
    'README.md': 'M', 'VERSION.txt': 'M',
    'docs/N0_2_VALIDATION_CONTRACT.md': 'M', 'docs/OWNER_DPI_CHECK_RU.md': 'M',
    'tests/CheckOwnerDpi.ps1': 'M', 'tests/N02FinalCandidate.py': 'A',
    'tests/P44NativeProductGui.py': 'M',
    'tests/N02ShellNavigation.py': 'A', 'tests/N02MemoryHandshakeTest.py': 'A',
    '.github/workflows/native-application-integration.yml': 'M',
    'tests/NativeApplicationBatchCli.cpp': 'M', 'tests/WindowsNativeBatchDriver.inl': 'M',
    'tests/P34NativeForensic.py': 'M', 'tests/WindowsNativeBatchMemory.h': 'A',
    'tests/WindowsNativeBatchRegression.py': 'M', 'tests/NativeApplicationTiming.py': 'M',
    'tests/NativeApplicationValidationTiming.py': 'M', 'tests/NativeApplicationQualification.py': 'M',
    'tests/NativeApplicationMixedConfirmation.py': 'M', 'tests/NativeApplicationMixedConfirmationGuards.py': 'M',
    'tests/N02RetainedEvidence.py': 'M', 'tests/N02RetainedFunctional.py': 'M',
}
BUNDLES = {
    'x64': {
        'id': 17919104047, 'name': 'diagnostic-retained-assets-x64',
        'size_in_bytes': 187305919,
        'digest': 'sha256:f3f247f950a3c33144f1f020ba7e9a4c5d7667978292e19ce577ac43d5b4895e',
    },
    'ARM64': {
        'id': 17919916587, 'name': 'diagnostic-retained-assets-ARM64',
        'size_in_bytes': 187330465,
        'digest': 'sha256:86f439da9f2d2ab6e20f91901264a614b9a09fc013e35fe46ed313942bc3c274',
    },
}
IMMUTABLE = (
    'tests/N02MeasurementDiagnostics.py', 'tests/N02DiagnosticRetention.py',
    'tests/N02FreshRuntime.py', 'tests/N02PerformanceFrozen.py',
    'tests/N02RuntimeQualification.py', 'tests/N02QualifiedCandidate.py',
    'tests/P6NativeProductPgo.py', 'tests/P7ProductBatch.py',
    'tests/NativeUiDesktopRunner.cpp', 'tests/P7OrdinaryProductUi.py',
    'tests/P7ShellEnvironment.py', 'tests/P7ShellFixedRefresh.py',
    'tests/P7ShellIconException.py',
)


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def git(*args, cwd=ROOT):
    return subprocess.check_output(['git', *args], cwd=cwd).decode().strip()


def revision():
    return git('rev-parse', 'HEAD')


def raw_info(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def git_info(name):
    raw = subprocess.check_output(['git', 'show', PARENT + ':' + name], cwd=ROOT)
    return raw_info(raw)


def reviewed_changes(base, tip, allowed):
    subprocess.run(['git', 'merge-base', '--is-ancestor', base, tip], cwd=ROOT, check=True)
    changes = {}
    for line in git('diff', '--name-status', base, tip).splitlines():
        status, name = line.split('\t')
        assert name in allowed and status == allowed[name], ('unreviewed stage change', line)
        changes[name] = status
    assert changes == allowed, 'this stage requires its complete reviewed file set'
    return changes


def scope():
    assert git('rev-parse', PARENT + '^{tree}') == CHECKER_TREE
    assert git('rev-parse', UI_BASE + '^{tree}') == '402f80caee02a6c7af612d2c28ea025e028bd466'
    assert git('rev-parse', UI_COMMIT + '^{tree}') == '686ddbce151f892ed9fbd20c9caa4c21dd149045'
    ui_changes = reviewed_changes(UI_BASE, UI_COMMIT, ALLOWED)
    assert git('rev-parse', INTEGRATION + '^{tree}') == '44944b7e457632cc6f8487bea658773155909f42'
    subprocess.run(['git', 'merge-base', '--is-ancestor', UI_COMMIT, INTEGRATION], cwd=ROOT, check=True)
    changes = reviewed_changes(INTEGRATION, 'HEAD', FINAL_CHANGES)
    # Timing launchers may request the terminal sample, but the entire
    # fixed schedule, thresholds, commands and arithmetic must stay intact.
    for name in ('tests/NativeApplicationTiming.py', 'tests/NativeApplicationValidationTiming.py'):
        prior = subprocess.check_output(['git', 'show', INTEGRATION + ':' + name], cwd=ROOT)
        current = (ROOT / name).read_bytes()
        assert current.count(b',final_sample=True') == 1
        assert current.replace(b',final_sample=True', b'') == prior
    # The producer and RC have exactly the same application, dependencies and build files.
    assert not git('diff', '--name-only', PRODUCER['commit'], 'HEAD', '--', '.',
                   ':(exclude)tests', ':(exclude)docs', ':(exclude).github',
                   ':(exclude)README.md', ':(exclude)VERSION.txt')
    subprocess.run(['git', 'diff', '--exit-code', 'HEAD', '--'], cwd=ROOT, check=True)
    identities = {name: git_info(name) for name in IMMUTABLE}
    assert all(batch.info(ROOT / name) == value for name, value in identities.items()), 'changed oracle bytes'
    controller = 'tests/P44NativeProductGui.py'
    prior = subprocess.check_output(['git', 'show', UI_BASE + ':' + controller], cwd=ROOT)
    current = (ROOT / controller).read_bytes()
    start = b'    def alive(self):'
    assert current[current.index(start):current.index(b'    def first_dialog_state(')] == \
        prior[prior.index(start):prior.index(b'    def settle_common_dialog(')], 'state or capture changed'
    # Only the pre-capture census may change. The entire subsequent
    # readiness, capture, scenario and comparator implementation remains pinned.
    base = subprocess.check_output(['git', 'show', INTEGRATION + ':' + controller], cwd=ROOT)
    start = b'    def settle_common_dialog('
    assert current[current.index(start):] == base[base.index(start):]
    start = b'    def first_dialog_state('
    assert current[:current.index(start)] == base[:base.index(start)]
    start = b'    def choose('
    assert current[current.index(start):] == prior[prior.index(start):], 'scenario or comparator changed'
    fixture = 'tests/P44ProductBatch.py'
    baseline = subprocess.check_output(['git', 'show', UI_BASE + ':' + fixture], cwd=ROOT)
    updated = (ROOT / fixture).read_bytes()
    prefix = baseline[:baseline.index(b'            for number in range(total):')]
    suffix = baseline[baseline.index(b'        else:\n            relative = ('):]
    assert updated.startswith(prefix) and updated.endswith(suffix), 'Batch manifest, scenario or verification changed'
    retained = 'tests/N02RetainedUi.py'
    original = subprocess.check_output(['git', 'show', UI_BASE + ':' + retained], cwd=ROOT)
    exact = original[original.index(b'def exact_ui('):original.index(b'def collect(')]
    assert exact in (ROOT / retained).read_bytes(), 'exact UI replay changed'
    return {
        'parent': INTEGRATION, 'commit': revision(), 'changes': changes,
        'ui_commit': UI_COMMIT, 'ui_changes': ui_changes,
        'production_sources_unchanged': True, 'dialog_readiness_controller': raw_info(current),
        'capture_and_comparison_unchanged': True,
        'batch_fixture_controller': raw_info(updated), 'batch_manifest_and_verification_unchanged': True,
        'immutable_helpers': identities,
    }


def run_identity():
    assert os.environ.get('GITHUB_ACTIONS') == 'true'
    result = {
        'repository': os.environ['GITHUB_REPOSITORY'],
        'run_id': int(os.environ['GITHUB_RUN_ID']),
        'run_attempt': int(os.environ['GITHUB_RUN_ATTEMPT']),
        'commit': revision(),
    }
    assert result['repository'] == PRODUCER['repository']
    assert result['run_id'] > 0 and result['run_attempt'] > 0
    assert result['run_id'] not in (PRODUCER['run_id'], BUNDLE_RUN), 'new observations require their own run'
    assert result['commit'] != PARENT and result['commit'] != PRODUCER['commit']
    return result


def expected_bundle(arch):
    assert arch in ARCHES
    return {
        'schema': 'N02-RETAINED-ASSET-BUNDLE-1', 'arch': arch,
        'repository': PRODUCER['repository'], 'commit': PARENT,
        'run_id': BUNDLE_RUN, 'run_attempt': 1,
        'artifact': {**BUNDLES[arch], 'expired': False,
                     'workflow_run_id': BUNDLE_RUN, 'head_sha': PARENT},
        'original_producer': PRODUCER,
        'scope': 'Exact existing profile products; no new profile training or runtime selection.',
    }


def validate_bundle(value, arch):
    assert value == expected_bundle(arch), 'foreign retained asset bundle provenance'
    return value


def ensure_verifier(verifier):
    """Create an independent immutable checkout, or verify an existing one."""
    verifier = Path(verifier).resolve()
    assert verifier != ROOT and not ROOT.is_relative_to(verifier), 'verifier must have a separate work tree'
    if os.name == 'nt':
        assert PureWindowsPath(str(ROOT)).drive.upper() == 'C:'
        assert PureWindowsPath(str(verifier)).drive.upper() == 'C:'
    if not verifier.exists():
        verifier.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['git', '-c', 'core.autocrlf=false', 'clone', '--no-hardlinks',
                        '--no-checkout', '--', str(ROOT), str(verifier)], check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        subprocess.run(['git', '-C', str(verifier), '-c', 'core.autocrlf=false',
                        'checkout', '--detach', PARENT], check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert (verifier / '.git').is_dir(), 'linked worktree or non-repository verifier refused'
    assert Path(git('rev-parse', '--show-toplevel', cwd=verifier)).resolve() == verifier
    assert git('rev-parse', 'HEAD', cwd=verifier) == PARENT
    assert git('rev-parse', 'HEAD^{tree}', cwd=verifier) == CHECKER_TREE
    assert git('rev-parse', '--is-shallow-repository', cwd=verifier) == 'false'
    assert not (verifier / '.git/objects/info/alternates').exists()
    assert git('status', '--porcelain', '--untracked-files=all', cwd=verifier) == '', 'verifier work tree changed'
    assert all(path.stat().st_nlink == 1 for path in (verifier / '.git/objects').rglob('*')
               if path.is_file()), 'verifier Git objects must not share hardlinks'
    for name in IMMUTABLE:
        assert batch.info(verifier / name) == git_info(name), ('changed pinned verifier dependency', name)
    return verifier


def checker_command(verifier, *arguments):
    command = [sys.executable, '-B', str(verifier / 'tests/N02MeasurementDiagnostics.py'), *map(str, arguments)]
    # Environment is inherited unchanged.  In particular, no GitHub run/SHA or
    # source-scope variable is replaced to impersonate the old producer.
    process = subprocess.run(command, cwd=verifier, capture_output=True, text=True, check=True)
    assert not process.stderr.strip(), 'historical verifier emitted unexpected diagnostics'
    value = json.loads(process.stdout)
    assert isinstance(value, dict), 'historical verifier must emit one JSON object'
    return value


def asset_paths(assets, arch):
    return historical.asset_paths(Path(assets), arch)


def verify_assets(assets, arch, verifier):
    scope()
    assets = Path(assets).resolve()
    bundle = validate_bundle(load(assets / 'bundle-metadata.json'), arch)
    verifier = ensure_verifier(verifier)
    assert not assets.is_relative_to(verifier) and not verifier.is_relative_to(assets)
    checker_scope = checker_command(verifier, 'scope')
    assert checker_scope == {
        'parent': PRODUCER['commit'], 'commit': PARENT, 'changes': historical.ALLOWED,
        'production_sources_unchanged': True, 'old_observers_and_oracles_unchanged': True,
    }
    original = checker_command(verifier, 'verify-assets', '--assets', assets, '--arch', arch)
    assert original['schema'] == historical.POLICY
    assert original['status'] == 'PASS_RETAINED_FRESH_PROFILE_ASSETS'
    assert original['arch'] == arch and original['producer'] == PRODUCER
    assert original['actual_profile_inventory_rehashed'] is True
    assert original['original_linux_approval_preserved'] is True
    assert all(original[key] is False for key in ('release_ready', 'runtime_qualified', 'selection_changed'))
    assert git('status', '--porcelain', '--untracked-files=all', cwd=verifier) == ''
    assert all(batch.info(path) == (original['controller'] if role == 'controller' else original['binaries'][role])
               for role, path in asset_paths(assets, arch).items())
    return {
        'schema': POLICY, 'status': 'PASS_RETAINED_PRODUCT_INPUTS', 'arch': arch,
        'producer': PRODUCER, 'bundle': bundle,
        'verifier': {'commit': PARENT, 'tree': CHECKER_TREE, 'scope': checker_scope,
                     'driver': git_info('tests/N02MeasurementDiagnostics.py'),
                     'independent_checkout': True, 'real_historical_scope_executed': True},
        'asset_proof': original, 'binaries': original['binaries'], 'controller': original['controller'],
        'profile_receipt': original['profile_receipt'],
        'original_linux_approval': original['original_linux_approval'],
        'bundle_zip_rehashed_by_this_stage': False,
        'release_ready': False, 'runtime_qualified': False, 'selection_changed': False,
    }


def binding_sources(assets, arch):
    assets = Path(assets)
    return {**historical.binding_sources(assets, arch),
            'bundle-metadata.json': assets / 'bundle-metadata.json'}


def verify_binding(out, assets, arch, verifier):
    proof = verify_assets(assets, arch, verifier)
    files = {name: batch.info(path) for name, path in binding_sources(assets, arch).items()}
    assert batch.manifest(Path(out) / 'binding') == files, 'changed or incomplete retained product binding'
    return {**proof, 'status': 'PASS_RETAINED_PRODUCT_BINDING', 'binding_files': files}


def bind(out, assets, arch, verifier):
    verify_assets(assets, arch, verifier)
    folder = Path(out) / 'binding'
    folder.mkdir(parents=True, exist_ok=False)
    for name, path in binding_sources(assets, arch).items():
        shutil.copyfile(path, folder / name)
    return verify_binding(out, assets, arch, verifier)


def preflight():
    rejected = []
    for arch in ARCHES:
        good = expected_bundle(arch)
        assert validate_bundle(good, arch) == good
        for label, mutate in (
            ('foreign-producer', lambda row: row['original_producer'].update(commit='0' * 40)),
            ('foreign-bundle-run', lambda row: row.update(run_id=1)),
            ('foreign-attempt', lambda row: row.update(run_attempt=2)),
            ('wrong-artifact-digest', lambda row: row['artifact'].update(digest='sha256:' + '0' * 64)),
        ):
            bad = copy.deepcopy(good); mutate(bad)
            try:
                validate_bundle(bad, arch)
            except AssertionError:
                rejected.append(arch + '/' + label)
            else:
                raise AssertionError(('foreign asset provenance accepted', arch, label))
    assert PRODUCER == {
        'repository': 'matedwq/JPEGSnoop', 'commit': '8ba09e9c6951db70f2061725c38dda0dabf25e48',
        'run_id': 51944090409, 'run_attempt': 1,
    }
    return {'schema': POLICY, 'status': 'PASS_RETAINED_EVIDENCE_PREFLIGHT',
            'expected_rejections': rejected, 'historical_verifier_commit': PARENT,
            'producer': PRODUCER, 'runtime_qualified': False, 'selection_changed': False,
            'release_ready': False, 'product_execution_claimed': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('scope', 'preflight', 'prepare-verifier', 'verify-assets', 'bundle-metadata'))
    parser.add_argument('--arch', choices=ARCHES)
    for name in ('assets', 'verifier', 'report'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    if args.action == 'scope':
        result = scope()
    elif args.action == 'preflight':
        result = preflight()
    elif args.action == 'prepare-verifier':
        assert args.verifier
        scope()
        verifier = ensure_verifier(args.verifier)
        result = {'status': 'PASS_IMMUTABLE_VERIFIER_CHECKOUT', 'commit': PARENT,
                  'tree': CHECKER_TREE, 'scope': checker_command(verifier, 'scope')}
    elif args.action == 'bundle-metadata':
        assert args.arch
        result = expected_bundle(args.arch)
    else:
        assert args.assets and args.arch and args.verifier
        result = verify_assets(args.assets, args.arch, args.verifier)
    if args.report:
        batch.save(args.report, result)
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
