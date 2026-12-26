#!/usr/bin/env python3
"""Fresh profiles and fixed four-mode runtime admission for corrected source.

The retained P6 feasibility report is never promoted to a timing qualification.
Each runtime mode measures three exact binaries together on one native runner;
only within-runner paired observations enter the existing eligibility policy.
All selected products remain pending exact functional, UI and ownership gates.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
import zipfile

import N02PerformanceFrozen as frozen
import N02PerformanceIsolation as schedule
import N02RuntimeQualification as arithmetic
import N02StableComparison as stable
import N02VersionPolicy as version
import P6NativeProductPgo as p6
import P7ProductBatch as batch
import P8CleanSource as clean

ROOT = Path(__file__).resolve().parents[1]
PARENT = 'c42c5efd4790ff64fdcee828ca3e43dbc62d27e1'
POLICY = 'N02-FRESH-PROFILE-FOUR-MODE-1'
VERSION = '1.8.6.9.1'
STABLE_TREE = 'a1aabeb098b54f5fd6a9af9785d2a705f48ab370'
CLEAN_PATHS = {'bytes': 8151, 'sha256': '4025e1a660e925a8c2afcbdaabab4edbce7e1532e47f8dff78a6186d8425a132'}
STABLE_IGNORE = {'bytes': 107, 'sha256': '802ed6ff2a7f2137b37f498ce0ae10fd54b076412c8379d2307079c19446ac89'}
EXTRA = {'source/RepairVerification.h', 'source/native_app/ValidationEvidence.h',
         'source/native_app/ValidationRoutes.h'}
ALLOWED = {
    'tests/N02FreshRuntime.py': 'A',
    'tests/N02FreshRuntimeGuards.py': 'A',
    '.github/workflows/n02-fresh-runtime.yml': 'A',
    '.github/workflows/native-application-integration.yml': 'M',
    'docs/N0_2_VALIDATION_CONTRACT.md': 'M',
}
MODES = p6.MODES
REPEATS = arithmetic.REPEATS
ROLES = schedule.ROLES
PLAN = schedule.PLAN
WARMUP = schedule.WARMUP
PROFILE_COMPLETE = 'FRESH_PROFILE_PREPARED_PENDING_RUNTIME'
MODE_COMPLETE = 'FRESH_MODE_OBSERVATIONS_COMPLETE'
FOLLOWUP = [
    'exact-selected-49-case-ordinary-functional',
    'exact-selected-strict-ordinary-ui-including-open-repeatability',
    'native-ownership-and-original-stop',
    'cross-architecture-final-product-qualification',
    'owner-dpi',
]


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def raw_info(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def revision():
    return git('rev-parse', 'HEAD').decode().strip()


def current_run():
    assert os.environ.get('GITHUB_ACTIONS') == 'true', 'collection requires its actual Actions run'
    value = {'repository': os.environ['GITHUB_REPOSITORY'],
             'run_id': int(os.environ['GITHUB_RUN_ID']),
             'run_attempt': int(os.environ['GITHUB_RUN_ATTEMPT'])}
    validate_run(value, compare_current=False)
    return value


def validate_run(value, compare_current=True):
    assert set(value) == {'repository', 'run_id', 'run_attempt'}
    assert re.fullmatch(r'[\w.\-]+/[\w.\-]+', value['repository'])
    assert type(value['run_id']) is int and value['run_id'] > 0
    assert type(value['run_attempt']) is int and value['run_attempt'] > 0
    if compare_current and os.environ.get('GITHUB_ACTIONS') == 'true':
        assert value == current_run(), 'evidence from a different workflow run or attempt'
    return value


def scope():
    changes = {}
    for line in git('diff', '--name-status', PARENT, 'HEAD').decode().splitlines():
        status, name = line.split('\t')
        assert name in ALLOWED and status == ALLOWED[name], ('unreviewed change', line)
        changes[name] = status
    assert {'tests/N02FreshRuntime.py', '.github/workflows/n02-fresh-runtime.yml'} <= set(changes)
    subprocess.run(['git', 'diff', '--exit-code', 'HEAD', '--'], cwd=ROOT, check=True)
    return {
        'parent': PARENT, 'commit': revision(), 'changes': changes,
        'production_sources_unchanged_from_corrected_parent': True,
        'existing_controllers_and_oracles_unchanged': True,
        'corrected_production': {name: batch.info(ROOT / name)
            for name in ('source/JpegCarver.cpp', 'source/SafeExport.h')},
    }


def paths_identity(names):
    return raw_info(('\n'.join(sorted(names)) + '\n').encode('utf-8'))


def verify_clean_manifest(manifest, source_scope):
    """Current bytes and a pinned path inventory; no old-history fetch on replay."""
    assert manifest['schema'] == POLICY
    assert manifest['status'] == 'PREPARED_NOT_QUALIFIED' and manifest['release_ready'] is False
    assert manifest['commit'] == source_scope['commit'] and manifest['source'] == source_scope
    assert manifest['version'] == VERSION and manifest['numeric_version'] == list(version.numeric_version(VERSION))
    assert manifest['stable_closure_commit'] == stable.STABLE
    assert manifest['stable_closure_tree'] == STABLE_TREE
    assert manifest['closure_paths'] == CLEAN_PATHS
    files = manifest['files']
    assert len(files) == 225 and paths_identity(files) == CLEAN_PATHS
    assert EXTRA <= set(files)
    for name, entry in files.items():
        assert not Path(name).is_absolute() and '..' not in Path(name).parts
        assert not name.startswith(('tests/', 'docs/', '.github/'))
        if name == 'README.md':
            expected = raw_info(clean.readme(VERSION).encode())
        elif name == '.gitignore':
            expected = STABLE_IGNORE
        else:
            expected = batch.info(ROOT / name)
        assert {key: entry[key] for key in ('bytes', 'sha256')} == expected, name
        assert entry['reasons'] == [
            'clean release build documentation' if name in ('README.md', '.gitignore')
            else 'reviewed stable closure plus existing N02 headers, current corrected source bytes']
    definitions = (ROOT / 'source/native_forensic/Definitions.h').read_text(encoding='utf-8-sig')
    assert re.findall(r'^#define\s+VERSION_STR\s+L"([^"]+)"$', definitions, re.M) == [VERSION]
    resource = (ROOT / 'source/NativeJPEGsnoop.rc').read_text(encoding='utf-8-sig')
    for field in ('FILEVERSION', 'PRODUCTVERSION'):
        assert re.findall(r'^\s*' + field + r'\s+([\d,]+)\s*$', resource, re.M) == [version.numeric_csv(VERSION)]
    return manifest


def prepare(out):
    source_scope = scope()
    assert git('rev-parse', stable.STABLE + '^{tree}').decode().strip() == STABLE_TREE
    old = set(git('ls-tree', '-r', '--name-only', '-z', stable.STABLE).decode().split('\0')) - {''}
    assert len(old) == 222 and not old & EXTRA
    names = old | EXTRA
    assert paths_identity(names) == CLEAN_PATHS
    out.mkdir(parents=True, exist_ok=False)
    source = out / 'source'
    source.mkdir()
    files = {}
    for name in sorted(names):
        raw = (clean.readme(VERSION).encode() if name == 'README.md' else
               git('show', stable.STABLE + ':' + name) if name == '.gitignore' else
               (ROOT / name).read_bytes())
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        files[name] = {**raw_info(raw), 'reasons': [
            'clean release build documentation' if name in ('README.md', '.gitignore')
            else 'reviewed stable closure plus existing N02 headers, current corrected source bytes']}
    manifest = {
        'schema': POLICY, 'status': 'PREPARED_NOT_QUALIFIED', 'release_ready': False,
        'version': VERSION, 'numeric_version': list(version.numeric_version(VERSION)),
        'commit': revision(), 'source': source_scope,
        'stable_closure_commit': stable.STABLE, 'stable_closure_tree': STABLE_TREE,
        'closure_paths': CLEAN_PATHS, 'files': files,
        'required_next_gate': 'Fresh native builds, actual compiler closure and exact product qualification.',
    }
    verify_clean_manifest(manifest, source_scope)
    archive = out / ('JPEGsnoop-' + VERSION + '-source.zip')
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as stream:
        for name in sorted(files):
            entry = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            stream.writestr(entry, (source / name).read_bytes(),
                           compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    manifest['archive'] = batch.info(archive)
    batch.save(out / 'manifest.json', manifest)
    assert clean.verify(out) == manifest
    assert scope() == source_scope
    return {'status': 'PASS_FRESH_CLEAN_SOURCE_PREPARATION', 'schema': POLICY,
            'commit': revision(), 'files': 225, 'manifest': batch.info(out / 'manifest.json'),
            'archive': manifest['archive'], 'release_ready': False}


def retain_exports(work, folder, blobs):
    """Run after the observer, including failures, before the next work cleanup."""
    primary_failure = sys.exception()
    try:
        exports = work / 'exports'
        if not exports.is_dir():
            return None
        retained = batch.retain(exports, blobs)
        observed_path = folder / 'observation.json'
        observed = load(observed_path) if observed_path.is_file() else None
        recorded = (observed.get('exports' if observed['status'] == 'PASS' else 'partial_exports')
                    if observed is not None else None)
        if recorded is None:
            # A controller can fail before the observer clears owned-work.
            # Keep these bytes without attributing a previous run's leftovers
            # to this invocation. This is never an admissible observation.
            batch.save(folder / 'unattributed-exports.json', {
                'status': 'UNATTRIBUTED_WORK_EXPORT_BYTES',
                'reason': 'No current observer export inventory; files may belong to an earlier invocation.',
                'observation': batch.info(observed_path) if observed_path.is_file() else None,
                'exports': retained, 'product_result_claimed': False,
            })
            return None
        batch.save(folder / 'retained-exports.json', retained)
        assert retained == recorded
        return retained
    except Exception as retention_failure:
        diagnostic = {
            'status': 'FAIL_EXPORT_RETENTION',
            'original_failure': ''.join(traceback.format_exception(primary_failure)) if primary_failure else None,
            'retention_failure': ''.join(traceback.format_exception(retention_failure)),
        }
        try:
            batch.save(folder / 'retention-failure.json', diagnostic)
        except Exception:
            print(json.dumps(diagnostic), file=sys.stderr, flush=True)
        # Python preserves the active observer/controller exception as the
        # context; the outer producer failure report retains this entire chain.
        raise


def blob_inventory(folder):
    values = batch.manifest(folder)
    for name, entry in values.items():
        assert name == entry['sha256'] and re.fullmatch(r'[0-9a-f]{64}', name), name
    return values


def check_exports(observation, folder, blobs, seen):
    retained = load(folder / 'retained-exports.json')
    assert retained == observation['exports'] and retained
    for entry in retained.values():
        assert blobs.get(entry['sha256']) == entry, ('missing or changed actual export bytes', entry)
        seen.add(entry['sha256'])


def completion(observed, folder, fixture, workers):
    from NativeApplicationValidation import public_summary
    text = (folder / 'complete-log.txt').read_text(encoding='utf-8')
    expected = (f"Batch workers: requested {workers}, started {min(workers, fixture['input_count'])}, "
                f"input files {fixture['input_count']}")
    assert [line for line in text.splitlines() if line.startswith('Batch workers:')] == [expected]
    assert 'Batch processing started...' in text and 'Batch processing complete' in text
    assert 'Batch processing failed:' not in text and 'Batch processing stopped:' not in text
    assert observed['summary'] == public_summary(text)
    assert not any(Path(name).name.lower().startswith('.jpegsnoop.writing.')
                   for name in list(observed['exports']) + list(observed['logs']))


def observation(folder, executable, fixture, workers, repair, blobs, seen, training=False):
    job = load(folder.with_suffix('.job.json'))
    assert job['fixture'] == fixture and job['workers'] == workers and job['repair'] is repair
    assert job['training_diagnostics'] is training
    assert folder.with_suffix('.controller.log').is_file()
    if not training:
        observed = frozen.observation(folder, executable, fixture, workers, repair)
    else:
        observed = load(folder / 'observation.json')
        assert observed['status'] == 'PASS' and observed['exit_code'] == 0
        assert observed['ordinary_gui_route'] and observed['instrumented_training'] is True
        assert observed['exe'] == executable and observed['source'] == fixture['inputs']
        assert observed['workers'] == workers and observed['repair'] is repair and observed['dpi'] == 96
        assert observed['profile_restored'] and observed['default_directory_restored']
        assert observed['completion_limit_seconds'] == p6.TRAINING_COMPLETION_SECONDS
        assert 0 <= observed['setup_closed_seconds'] <= observed['start_observed_seconds'] < 30
        measured = observed['measurement']
        assert all(math.isfinite(value) for value in measured.values() if type(value) in (int, float))
        assert 0 < measured['seconds'] < p6.TRAINING_COMPLETION_SECONDS
        assert measured['samples'] > 0 and measured['poll_seconds'] == .01
        assert 0 < measured['peak_private_bytes'] <= p6.LIMIT
        assert 0 <= measured['peak_pagefile_bytes'] <= p6.LIMIT and measured['cpu_seconds'] >= 0
        assert observed['logs'] == batch.manifest(folder / 'reports')
        assert not (folder / 'stdout.log').read_bytes() and not (folder / 'stderr.log').read_bytes()
        p6.desktop_facts(folder.with_suffix('.desktop.jsonl'))
        counts = Counter((entry['bytes'], entry['sha256']) for entry in observed['exports'].values())
        assert all(counts[(entry['bytes'], entry['sha256'])] >= 2 for entry in fixture['streams'])
    completion(observed, folder, fixture, workers)
    check_exports(observed, folder, blobs, seen)
    return observed


def profile_inventory(out):
    """Exactly the portable retained artifact; generated build/work are excluded."""
    excluded = {'fresh-profile.json', 'profile-replay.json', 'desktop.obj', 'controller.obj'}
    result = {}
    for path in sorted(out.rglob('*')):
        name = path.relative_to(out).as_posix()
        if name.split('/', 1)[0] in ('build', 'owned-work') or name in excluded:
            continue
        assert not path.is_symlink(), name
        if path.is_file():
            result[name] = batch.info(path)
    return result


def profile(out, source, arch):
    assert os.name == 'nt' and os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    source_scope = scope()
    producer_run = current_run()
    manifest = clean.verify(source)
    verify_clean_manifest(manifest, source_scope)
    assert batch.info(source / ('JPEGsnoop-' + VERSION + '-source.zip')) == manifest['archive']
    original_invoke = p6.invoke

    def retained_invoke(runner, exe, inputs, fixture, work, folder, workers, repair,
                        training_diagnostics=False):
        try:
            return original_invoke(runner, exe, inputs, fixture, work, folder,
                                   workers, repair, training_diagnostics=training_diagnostics)
        finally:
            retain_exports(work, folder, out / 'blobs')

    try:
        p6.invoke = retained_invoke
        produced = p6.pipeline(out, arch, feasibility=True, clean_source=source)
    except Exception:
        path = out / 'report.json'
        if path.exists():
            failed = load(path)
            failed.update(status='FAIL', error=traceback.format_exc())
            batch.save(path, failed)
        raise
    finally:
        p6.invoke = original_invoke
    assert produced['status'] == 'PASS_FEASIBILITY' and produced['feasibility_only'] is True
    p6.run(['cl', '/nologo', '/std:c++latest', '/EHsc', '/MT', '/W4', '/WX',
            '/utf-8', '/permissive-', ROOT / 'tests/NativeUiDesktopRunner.cpp',
            'user32.lib', '/Fo' + str(out / 'controller.obj'), '/Fe' + str(out / 'controller.exe'),
            '/link', '/SUBSYSTEM:CONSOLE'], out / 'controller-build.log', 180)
    receipt = {
        'schema': POLICY, 'status': PROFILE_COMPLETE, 'commit': revision(), 'arch': arch,
        'source': source_scope, 'producer_run': producer_run,
        'clean_source_manifest': batch.info(out / 'clean-source-manifest.json'),
        'producer_report': batch.info(out / 'report.json'),
        'producer_status_preserved': 'PASS_FEASIBILITY',
        'producer_decision_preserved': 'PERFORMANCE_AND_FINAL_SOURCE_QUALIFICATION_PENDING',
        'executables': {'ltcg': batch.info(out / 'reference/JPEGsnoop.exe'),
                        'pgo': batch.info(out / 'optimized/JPEGsnoop.exe'),
                        'instrumented': batch.info(out / 'instrumented/JPEGsnoop.exe')},
        'ordinary_controller': batch.info(out / 'controller.exe'),
        'training_controller': batch.info(out / 'NativeUiDesktopRunner.exe'),
        'controller_source': batch.info(ROOT / 'tests/NativeUiDesktopRunner.cpp'),
        'training_seed': p6.TRAIN_SEED, 'sanity_holdout_seed': p6.HOLD_SEED,
        'final_frozen_holdout_disjointness_required_before_runtime': True,
        'evidence': profile_inventory(out), 'release_ready': False,
        'runtime_qualified': False, 'selected': False,
    }
    assert scope() == source_scope
    batch.save(out / 'fresh-profile.json', receipt)
    proof = replay_profile(out, arch)
    return {'status': PROFILE_COMPLETE, 'schema': POLICY, 'arch': arch, 'commit': revision(),
            'producer_run': producer_run, 'profile_receipt': proof['profile_receipt'],
            'producer_report': proof['producer_report'], 'local_evidence_replay_passed': True,
            'runtime_qualified': False, 'release_ready': False}


def resource_admission(out, role, arch):
    """Recompute PE/resource/dependency facts on Linux from the retained EXE."""
    from N01DependencyCensus import pe_imports
    from P121UiResourceBaseline import pe_resources
    from P7OrdinaryProductUi import verify_version
    import xml.etree.ElementTree as ET
    image = out / role / 'JPEGsnoop.exe'
    verify_version(image, VERSION)
    raw = image.read_bytes()
    imports = pe_imports(raw, {'x64': 0x8664, 'ARM64': 0xaa64}[arch])
    libraries = imports['normal_import_dlls'] + imports['delay_import_dlls']
    assert libraries and not any(re.search(r'mfc|atl|msvcp|vcruntime|ucrtbase|api-ms-win-crt|libwebp|pgort', name, re.I)
                                 for name in libraries)
    resources = pe_resources(raw)
    origins = load(ROOT / 'source/native_ui/ResourceOrigins.json')
    expected = {(row['type'], row['id'], row['language']):
                {'bytes': row['bytes'], 'sha256': row['sha256']} for row in origins['resources']}
    assert {tuple(keys): raw_info(value) for keys, value, _ in resources if keys[0] not in (16, 24)} == expected
    assert all(page == 0 for keys, _, page in resources if keys[0] not in (16, 24))
    manifests = [value for keys, value, _ in resources if keys[0] == 24]
    assert len(manifests) == 1
    tree = ET.fromstring(manifests[0])
    for key in ('dpiAware', 'longPathAware'):
        assert [node.text for node in tree.iter() if node.tag.rsplit('}', 1)[-1] == key] == ['true']
    identities = [node.attrib for node in tree.iter() if node.tag.rsplit('}', 1)[-1] == 'assemblyIdentity']
    assert any(row.get('name') == 'Microsoft.Windows.Common-Controls' and row.get('version') == '6.0.0.0'
               for row in identities)
    admission = load(out / (role + '-admission.json'))
    import_text = (out / (role + '-admission.imports.txt')).read_text(encoding='utf-8-sig')
    listed = sorted(set(re.findall(r'^\s+([\w.\-]+\.dll)\s*$', import_text, re.M | re.I)))
    assert {name.lower() for name in listed} == {name.lower() for name in libraries}
    assert admission == {
        'status': 'PASS', 'scope': 'EXECUTABLE_BUILD_ADMISSION_ONLY', 'arch': arch,
        'exe': batch.info(image), 'preserved_templates': len(expected),
        'embedded_manifest': manifests[0].decode('utf-8-sig'), 'imports': listed,
    }
    return resources, imports


def replay_profile(out, arch):
    source_scope = scope()
    receipt = load(out / 'fresh-profile.json')
    assert receipt['schema'] == POLICY and receipt['status'] == PROFILE_COMPLETE
    assert receipt['commit'] == revision() and receipt['source'] == source_scope and receipt['arch'] == arch
    validate_run(receipt['producer_run'])
    assert receipt['release_ready'] is False and receipt['runtime_qualified'] is False and receipt['selected'] is False
    assert receipt['evidence'] == profile_inventory(out), 'missing or changed retained profile evidence'
    assert receipt['producer_report'] == batch.info(out / 'report.json')
    assert receipt['clean_source_manifest'] == batch.info(out / 'clean-source-manifest.json')
    assert receipt['ordinary_controller'] == batch.info(out / 'controller.exe')
    assert receipt['training_controller'] == batch.info(out / 'NativeUiDesktopRunner.exe')
    assert receipt['controller_source'] == batch.info(ROOT / 'tests/NativeUiDesktopRunner.cpp')
    assert receipt['executables'] == {
        role: batch.info(out / directory / 'JPEGsnoop.exe')
        for role, directory in [('ltcg', 'reference'), ('pgo', 'optimized'), ('instrumented', 'instrumented')]}
    assert receipt['training_seed'] == p6.TRAIN_SEED and receipt['sanity_holdout_seed'] == p6.HOLD_SEED
    assert receipt['final_frozen_holdout_disjointness_required_before_runtime'] is True
    verify_clean_manifest(load(out / 'clean-source-manifest.json'), source_scope)
    tracked = set(git('ls-files', '-z').decode().split('\0')) - {''}
    assert set(load(out / 'sources.json')) == tracked, 'incomplete producer source inventory'
    replayed = p6.replay(out)
    assert replayed['status'] == 'PASS' and replayed['pgo_eligible'] is False
    report = load(out / 'report.json')
    assert report['arch'] == arch and report['status'] == receipt['producer_status_preserved'] == 'PASS_FEASIBILITY'
    assert report['decision'] == receipt['producer_decision_preserved'] == 'PERFORMANCE_AND_FINAL_SOURCE_QUALIFICATION_PENDING'
    assert report['feasibility_only'] is True and report['clean_source_build'] is True
    assert report['training_seed'] == p6.TRAIN_SEED and report['holdout_seed'] == p6.HOLD_SEED
    assert not report['performance'] and report['initial_pgd'] != report['merged_pgd']
    assert report['completion_limits'] == {'instrumented_training': p6.TRAINING_COMPLETION_SECONDS,
                                          'ordinary_reference_and_optimized': p6.PRODUCT_COMPLETION_SECONDS}
    build_log = (out / 'USE-build.log').read_text(encoding='utf-8-sig')
    assert not re.search(r'(?i)LNK(?:1268|1257|1269|1270|1271|1272|1273|1274|1275)|profile.*(?:ignored|not found|mismatch|out of date|invalid)', build_log)
    usage = re.search(r'(?i)(\d+)\s+of\s+(\d+)\s+functions\s+\([\d.]+%\)\s+were optimized using profile data', build_log)
    assert usage and 0 < int(usage[1]) <= int(usage[2])
    assert report['profile_use'] == {'used': int(usage[1]), 'total': int(usage[2])}
    assert not re.search(r'(?i)counter.*overflow|overflow.*counter',
                         (out / 'profile-detail.log').read_text(encoding='utf-8-sig'))
    assert report['pgc'] and not list(out.rglob('*.pgc')), 'stale live profile counters retained'
    profiles = {f'{index:03}.pgc.evidence' for index in range(len(report['pgc']))} | {'merged.pgd.evidence'}
    assert set(batch.manifest(out / 'profile-evidence')) == profiles
    assert resource_admission(out, 'reference', arch) == resource_admission(out, 'optimized', arch)
    with tempfile.TemporaryDirectory() as temporary:
        for role, mode in [('reference', 'OFF'), ('optimized', 'USE')]:
            actual = p6.dependency_evidence(out / role / 'JPEGsnoop.exe', out / (mode + '-product.map'),
                                            out / (mode + '-build.log'), arch, Path(temporary) / (role + '.json'))
            assert actual == report['dependencies'][role]
    inputs = {}
    for name in ('training', 'holdout'):
        folder = out / (name + '-input')
        inputs[name] = frozen.validate_fixture(load(folder / 'fixtures.json'), 128, 4, folder)
    assert training_disjoint(inputs['training'], inputs['holdout'])
    blobs, seen = blob_inventory(out / 'blobs'), set()
    assert set(report['training']) == set(report['holdout']) == {mode[0] for mode in MODES}
    count = 0
    for name, kind, workers, repair in MODES:
        directory = out / 'training' / name
        actual = observation(directory, receipt['executables']['instrumented'], inputs['training'][kind],
                             workers, repair, blobs, seen, training=True)
        expected = report['training'][name]
        assert actual == {key: value for key, value in expected.items() if key != 'desktop'}
        assert p6.desktop_facts(directory.with_suffix('.desktop.jsonl')) == expected['desktop']
        count += 1
        comparable = []
        for role in p6.ROLES:
            directory = out / 'holdout' / name / role
            actual = observation(directory, report['executables'][role], inputs['holdout'][kind],
                                 workers, repair, blobs, seen)
            expected = report['holdout'][name][role]
            assert actual == {key: value for key, value in expected.items() if key != 'desktop'}
            assert p6.desktop_facts(directory.with_suffix('.desktop.jsonl')) == expected['desktop']
            comparable.append(p6.comparable(actual))
            count += 1
        assert comparable[0] == comparable[1]
    assert count == 12 and seen == set(blobs), 'missing or orphan profile export blobs'
    return {
        'schema': POLICY, 'status': 'PASS_FRESH_PROFILE_EVIDENCE_REPLAY', 'arch': arch,
        'commit': revision(), 'producer_run': receipt['producer_run'],
        'profile_receipt': batch.info(out / 'fresh-profile.json'),
        'producer_report': receipt['producer_report'], 'clean_source_manifest': receipt['clean_source_manifest'],
        'executables': receipt['executables'], 'ordinary_controller': receipt['ordinary_controller'],
        'training_observations': 4, 'sanity_holdout_observations': 8,
        'training_input_manifest': batch.info(out / 'training-input/fixtures.json'),
        'sanity_holdout_input_manifest': batch.info(out / 'holdout-input/fixtures.json'),
        'producer_status_preserved': 'PASS_FEASIBILITY', 'release_ready': False,
        'runtime_qualified': False, 'replay_platform': sys.platform,
    }


def training_disjoint(training, held):
    learned = {row['sha256'] for group in training.values() for row in group['streams']}
    tested = {row['sha256'] for group in held.values() for row in group['streams']}
    assert learned and tested and learned.isdisjoint(tested), 'training overlaps held-out payload bytes'
    return True


def approval(actual, expected):
    assert actual == {**expected, 'replay_platform': 'linux'}, 'missing, foreign or inconsistent independent Linux replay'


def verify_binding(out, profile_folder, corpus, arch):
    fixture = arithmetic.corpus(corpus)
    profile_proof = replay_profile(profile_folder, arch)
    binding = out / 'binding'
    approval(load(binding / 'profile-replay.json'), profile_proof)
    receipt = load(profile_folder / 'fresh-profile.json')
    assert (binding / 'fresh-profile.json').read_bytes() == (profile_folder / 'fresh-profile.json').read_bytes()
    assert batch.info(binding / 'controller.exe') == receipt['ordinary_controller']
    images = {role: batch.info(binding / (role + '.exe')) for role in ROLES}
    assert images['stable'] == stable.IDENTITIES[arch]['reference']
    assert {role: images[role] for role in ('ltcg', 'pgo')} == {
        role: receipt['executables'][role] for role in ('ltcg', 'pgo')}
    from P7OrdinaryProductUi import verify_version
    verify_version(binding / 'stable.exe', '1.8.6.9')
    from N01DependencyCensus import pe_imports
    pe_imports((binding / 'stable.exe').read_bytes(), {'x64': 0x8664, 'ARM64': 0xaa64}[arch])
    training_disjoint(load(profile_folder / 'training-input/fixtures.json'), fixture)
    assert set(batch.manifest(binding)) == {
        'profile-replay.json', 'fresh-profile.json', 'controller.exe',
        'stable.exe', 'ltcg.exe', 'pgo.exe'}
    return {
        'profile_receipt': profile_proof['profile_receipt'], 'profile_replay': batch.info(binding / 'profile-replay.json'),
        'producer_run': profile_proof['producer_run'],
        'producer_report': profile_proof['producer_report'], 'clean_source_manifest': profile_proof['clean_source_manifest'],
        'executables': images, 'ordinary_controller': receipt['ordinary_controller'],
        'training_disjoint_from_actual_frozen_payloads': True,
        'files': batch.manifest(binding),
    }, fixture


def collect_mode(out, profile_folder, profile_replay, stable_exe, corpus, arch, mode):
    assert os.name == 'nt' and os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    assert os.environ.get('GITHUB_ACTIONS') == 'true' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    source_scope = scope()
    approved = replay_profile(profile_folder, arch)
    approval(load(profile_replay), approved)
    assert batch.info(stable_exe) == stable.IDENTITIES[arch]['reference']
    arithmetic.corpus(corpus)
    out.mkdir(parents=True, exist_ok=False)
    binding_folder = out / 'binding'
    binding_folder.mkdir()
    for original, target in [
        (profile_replay, 'profile-replay.json'), (profile_folder / 'fresh-profile.json', 'fresh-profile.json'),
        (profile_folder / 'controller.exe', 'controller.exe'), (stable_exe, 'stable.exe'),
        (profile_folder / 'reference/JPEGsnoop.exe', 'ltcg.exe'),
        (profile_folder / 'optimized/JPEGsnoop.exe', 'pgo.exe'),
    ]:
        shutil.copyfile(original, binding_folder / target)
    binding, fixture = verify_binding(out, profile_folder, corpus, arch)
    _, kind, workers, repair = next(row for row in MODES if row[0] == mode)
    report = {
        'schema': POLICY, 'status': 'RUNNING', 'commit': revision(), 'arch': arch, 'mode': mode,
        'measurement_run': current_run(),
        'source': source_scope, 'binding': binding, 'fixture_manifest': arithmetic.CORPUS_IDENTITY,
        'corpus_origin': arithmetic.CORPUS_ORIGIN, 'stable_commit': stable.STABLE,
        'plan': [list(row) for row in PLAN], 'warmup_plan': list(WARMUP), 'repeats': REPEATS[mode],
        'baseline': {}, 'warmup': [], 'blocks': [], 'invocations': 0,
        'release_ready': False, 'selection_changed': False,
    }
    batch.save(out / 'mode-report.json', report)
    seen = set()

    def invoke(role, folder):
        try:
            result = p6.invoke(binding_folder / 'controller.exe', binding_folder / (role + '.exe'),
                               corpus / kind, fixture[kind], out / 'owned-work', folder, workers, repair)
        finally:
            retained = retain_exports(out / 'owned-work', folder, out / 'blobs')
        assert retained == result['exports']
        blobs = {entry['sha256']: entry for entry in retained.values()}
        actual = observation(folder, binding['executables'][role], fixture[kind],
                             workers, repair, blobs, seen)
        assert actual == {key: value for key, value in result.items() if key != 'desktop'}
        return actual

    try:
        for role in ROLES:
            actual = invoke(role, out / 'holdout' / role)
            report['baseline'][role] = p6.comparable(actual)
        assert report['baseline']['stable'] == report['baseline']['ltcg'] == report['baseline']['pgo']
        batch.save(out / 'mode-report.json', report)
        for block, order in enumerate((WARMUP,) + PLAN, -1):
            rows = []
            for position, role in enumerate(order):
                observations = []
                for repeat in range(REPEATS[mode]):
                    folder = out / 'timing' / f'b{block}-p{position}-s{repeat}'
                    actual = invoke(role, folder)
                    assert p6.comparable(actual) == report['baseline'][role]
                    observations.append({'relative': folder.relative_to(out).as_posix(),
                                         'observation': batch.info(folder / 'observation.json'),
                                         **actual['measurement']})
                    report['invocations'] += 1
                rows.append({'role': role, 'position': position,
                             'seconds': sum(value['seconds'] for value in observations),
                             'observations': observations})
            if block < 0:
                report['warmup'] = rows
            else:
                report['blocks'].append(rows)
            batch.save(out / 'mode-report.json', report)
            print('Fresh fixed runtime', arch, mode, 'block', block, 'complete', flush=True)
        assert arithmetic.corpus(corpus) == fixture and scope() == source_scope
        report.update(status=MODE_COMPLETE, analysis=arithmetic.analyze(report['blocks']))
        batch.save(out / 'mode-report.json', report)
        return replay_mode(out, profile_folder, corpus, arch, mode)
    except Exception:
        report.update(status='FAIL', error=traceback.format_exc())
        batch.save(out / 'mode-report.json', report)
        raise


def mode_header(report, arch, mode, binding):
    assert report['schema'] == POLICY and report['status'] == MODE_COMPLETE
    assert report['arch'] == arch and report['mode'] == mode
    assert report['commit'] == revision() and report['source'] == scope()
    assert report['binding'] == binding, 'foreign fresh profile or binary binding'
    assert validate_run(report['measurement_run']) == binding['producer_run']
    assert report['fixture_manifest'] == arithmetic.CORPUS_IDENTITY
    assert report['corpus_origin'] == arithmetic.CORPUS_ORIGIN and report['stable_commit'] == stable.STABLE
    assert report['plan'] == [list(row) for row in PLAN] and report['warmup_plan'] == list(WARMUP)
    assert report['repeats'] == REPEATS[mode]
    assert report['release_ready'] is False and report['selection_changed'] is False


def replay_mode(out, profile_folder, corpus, arch, mode):
    binding, fixture = verify_binding(out, profile_folder, corpus, arch)
    report = load(out / 'mode-report.json')
    mode_header(report, arch, mode, binding)
    _, kind, workers, repair = next(row for row in MODES if row[0] == mode)
    blobs, seen = blob_inventory(out / 'blobs'), set()
    assert set(report['baseline']) == set(ROLES)
    for role in ROLES:
        actual = observation(out / 'holdout' / role, binding['executables'][role],
                             fixture[kind], workers, repair, blobs, seen)
        assert p6.comparable(actual) == report['baseline'][role]
    assert report['baseline']['stable'] == report['baseline']['ltcg'] == report['baseline']['pgo']
    expected_invocations = 6 * (len(PLAN) + 1) * REPEATS[mode]
    assert report['invocations'] == expected_invocations
    count = 3
    for block, (order, rows) in enumerate(zip((WARMUP,) + PLAN,
            [report['warmup']] + report['blocks'], strict=True), -1):
        assert tuple(row['role'] for row in rows) == order
        assert [row['position'] for row in rows] == list(range(6))
        for position, row in enumerate(rows):
            assert len(row['observations']) == REPEATS[mode]
            assert row['seconds'] == sum(value['seconds'] for value in row['observations'])
            for repeat, value in enumerate(row['observations']):
                relative = f'timing/b{block}-p{position}-s{repeat}'
                assert value['relative'] == relative
                folder = out / relative
                assert batch.info(folder / 'observation.json') == value['observation']
                actual = observation(folder, binding['executables'][row['role']], fixture[kind],
                                     workers, repair, blobs, seen)
                assert p6.comparable(actual) == report['baseline'][row['role']]
                assert actual['measurement'] == {key: value[key] for key in actual['measurement']}
                count += 1
    assert count == expected_invocations + 3 and seen == set(blobs), 'missing or orphan runtime export blobs'
    analysis = arithmetic.analyze(report['blocks'])
    assert report['analysis'] == analysis
    return {
        'schema': POLICY, 'status': 'PASS_FRESH_MODE_EVIDENCE_REPLAY', 'arch': arch, 'mode': mode,
        'commit': revision(), 'producer_run': binding['producer_run'],
        'measurement_run': report['measurement_run'], 'profile_receipt': binding['profile_receipt'],
        'profile_replay': binding['profile_replay'], 'executables': binding['executables'],
        'fixture_manifest': arithmetic.CORPUS_IDENTITY, 'report': batch.info(out / 'mode-report.json'),
        'observations': count, 'repeats': REPEATS[mode], 'analysis': analysis,
        'paired_on_one_native_runner': True, 'release_ready': False,
        'selection_changed': False, 'replay_platform': sys.platform,
    }


def aggregate(proofs, arch, profile_receipt, images):
    """Pure admission rules; every architecture/mode must bind one fresh profile."""
    assert set(proofs) == {mode[0] for mode in MODES}, 'all four independently replayed modes required'
    for name, proof in proofs.items():
        assert proof['schema'] == POLICY and proof['status'] == 'PASS_FRESH_MODE_EVIDENCE_REPLAY'
        assert proof['arch'] == arch and proof['mode'] == name
        assert proof['profile_receipt'] == profile_receipt, 'cross-profile runtime evidence'
        assert validate_run(proof['measurement_run'], compare_current=False) == proof['producer_run']
        assert proof['executables'] == images, 'cross-binary runtime evidence'
        assert proof['fixture_manifest'] == arithmetic.CORPUS_IDENTITY
        assert proof['repeats'] == REPEATS[name]
        assert proof['observations'] == 3 + 6 * (len(PLAN) + 1) * REPEATS[name]
        assert proof['release_ready'] is False and proof['selection_changed'] is False
        assert proof['paired_on_one_native_runner'] is True and proof['replay_platform'] == 'linux'
    assert len({proof['commit'] for proof in proofs.values()}) == 1
    assert len({json.dumps(proof['producer_run'], sort_keys=True) for proof in proofs.values()}) == 1
    assert len({json.dumps(proof['profile_replay'], sort_keys=True) for proof in proofs.values()}) == 1
    performance = {}
    for name, proof in proofs.items():
        pair = proof['analysis']['comparisons']['pgo_vs_ltcg']
        performance[name] = {'status': pair['status'], 'candidate_over_reference': pair['median_ratio'],
                             'median_block_ratio': pair['median_block_ratio']}
    same_source = p6.optimization_verdict({
        'arch': arch, 'executables': {'reference': images['ltcg'], 'optimized': images['pgo']},
        'performance': performance})
    stable_pass = {role: all(proof['analysis']['comparisons'][role + '_vs_stable']['status'] == 'PASS'
                            for proof in proofs.values()) for role in ('ltcg', 'pgo')}
    budget = {'x64': 5065984, 'ARM64': 5993574}[arch]
    eligible = []
    if stable_pass['pgo'] and same_source['decision'] == 'PGO_ELIGIBLE':
        eligible.append('pgo')
    if stable_pass['ltcg'] and images['ltcg']['bytes'] <= budget:
        eligible.append('ltcg')
    return {
        'status': 'RUNTIME_ELIGIBLE' if eligible else 'BLOCKED_RUNTIME_QUALIFICATION',
        'decision': 'PGO_RUNTIME_ELIGIBLE' if 'pgo' in eligible else
                    'LTCG_RUNTIME_ELIGIBLE' if 'ltcg' in eligible else 'NO_RUNTIME_ELIGIBLE_CANDIDATE',
        'eligible_roles': eligible, 'stable_comparison_pass': stable_pass,
        'same_source_pgo_policy': same_source, 'ltcg_size_pass': images['ltcg']['bytes'] <= budget,
        'release_ready': False, 'full_product_qualified': False,
        'required_followup': FOLLOWUP,
    }


def select(out, profile_folder, modes, corpus, arch):
    assert sys.platform == 'linux', 'selection requires the independent Linux replay host'
    source_scope = scope()
    profile_proof = replay_profile(profile_folder, arch)
    proofs = {}
    for name, _, _, _ in MODES:
        folder = modes / name
        actual = replay_mode(folder, profile_folder, corpus, arch, name)
        approval(load(folder / 'mode-replay.json'), actual)
        proofs[name] = actual
    images = proofs[MODES[0][0]]['executables']
    result = aggregate(proofs, arch, profile_proof['profile_receipt'], images)
    verdict = {
        'schema': POLICY, 'commit': revision(), 'arch': arch, 'source': source_scope,
        'producer_run': profile_proof['producer_run'],
        'profile_receipt': profile_proof['profile_receipt'], 'profile_replay': profile_proof,
        'executables': images, 'mode_replays': proofs, 'fixture_manifest': arithmetic.CORPUS_IDENTITY,
        'corpus_origin': arithmetic.CORPUS_ORIGIN,
        'timing_arithmetic': 'Only within-mode paired cell times; no ratios or absolute times combined across runners.',
        'producer_status_preserved': 'PASS_FEASIBILITY',
        'producer_decision_preserved': 'PERFORMANCE_AND_FINAL_SOURCE_QUALIFICATION_PENDING',
        'old_profile_or_runtime_receipts_apply_to_new_binaries': False,
        **result,
    }
    out.mkdir(parents=True, exist_ok=False)
    batch.save(out / 'runtime-verdict.json', verdict)
    batch.save(out / 'profile-replay.json', profile_proof)
    for name in ('fresh-profile.json', 'clean-source-manifest.json'):
        shutil.copyfile(profile_folder / name, out / name)
    shutil.copyfile(profile_folder / 'report.json', out / 'producer-report.json')
    for name, _, _, _ in MODES:
        folder = out / 'modes' / name
        folder.mkdir(parents=True)
        for evidence in ('mode-report.json', 'mode-replay.json'):
            shutil.copyfile(modes / name / evidence, folder / evidence)
    if not result['eligible_roles']:
        return verdict
    role = result['eligible_roles'][0]
    image = profile_folder / ('optimized' if role == 'pgo' else 'reference') / 'JPEGsnoop.exe'
    filename = version.filename(VERSION, arch)
    shutil.copyfile(image, out / filename)
    assert batch.info(out / filename) == images[role]
    selection = {
        'schema': POLICY, 'status': 'SELECTED_PENDING_FINAL_QUALIFICATION',
        'commit': revision(), 'arch': arch, 'version': VERSION, 'filename': filename,
        'producer_run': profile_proof['producer_run'],
        'exe': images[role], 'mode': 'PGO' if role == 'pgo' else 'LTCG',
        'profile_role': 'optimized' if role == 'pgo' else 'reference',
        'profile_report': profile_proof['producer_report'],
        'fresh_profile_receipt': profile_proof['profile_receipt'],
        'clean_source_manifest': profile_proof['clean_source_manifest'],
        'runtime_verdict': batch.info(out / 'runtime-verdict.json'),
        'runtime_qualified': True, 'full_product_qualified': False, 'release_ready': False,
        'required_gates': FOLLOWUP,
    }
    batch.save(out / 'candidate-selection.json', selection)
    return selection


def preflight():
    """Guard contracts only; artificial data never become a product receipt."""
    existing_policy_guards = arithmetic.preflight()
    rejected = []

    def reject(name, call):
        try:
            call()
        except (AssertionError, KeyError, ValueError, FileNotFoundError):
            rejected.append(name)
        else:
            raise AssertionError(('negative guard accepted', name))

    identity = {'bytes': 1, 'sha256': '0' * 64}
    images = {'stable': identity, 'ltcg': {'bytes': 100, 'sha256': '1' * 64},
              'pgo': {'bytes': 90, 'sha256': '2' * 64}}
    blocks = [[{'role': role, 'position': position, 'seconds': 10.0}
               for position, role in enumerate(order)] for order in PLAN]
    analysis = arithmetic.analyze(blocks)
    proofs = {name: {
        'schema': POLICY, 'status': 'PASS_FRESH_MODE_EVIDENCE_REPLAY',
        'arch': 'x64', 'mode': name, 'commit': 'guard-input', 'profile_receipt': identity,
        'producer_run': {'repository': 'guard/input', 'run_id': 1, 'run_attempt': 1},
        'measurement_run': {'repository': 'guard/input', 'run_id': 1, 'run_attempt': 1},
        'profile_replay': identity, 'executables': images, 'fixture_manifest': arithmetic.CORPUS_IDENTITY,
        'repeats': REPEATS[name], 'observations': 3 + 6 * (len(PLAN) + 1) * REPEATS[name],
        'analysis': analysis, 'paired_on_one_native_runner': True,
        'release_ready': False, 'selection_changed': False, 'replay_platform': 'linux',
    } for name, _, _, _ in MODES}
    aggregate(proofs, 'x64', identity, images)
    reject('missing-mode', lambda: aggregate({key: value for key, value in proofs.items() if key != 'jpeg-1'},
                                           'x64', identity, images))
    for label, field, value in [
        ('cross-profile', 'profile_receipt', {'bytes': 1, 'sha256': '3' * 64}),
        ('cross-architecture', 'arch', 'ARM64'),
        ('missing-observation', 'observations', 0),
        ('native-receipt-as-linux', 'replay_platform', 'win32'),
        ('cross-source', 'commit', 'foreign-source'),
        ('cross-run-attempt', 'measurement_run', {'repository': 'guard/input', 'run_id': 1, 'run_attempt': 2}),
    ]:
        bad = copy.deepcopy(proofs)
        bad['jpeg-1'][field] = value
        reject(label, lambda bad=bad: aggregate(bad, 'x64', identity, images))
    expected = {'status': 'guard-only', 'replay_platform': 'win32'}
    approval({**expected, 'replay_platform': 'linux'}, expected)
    reject('missing-independent-approval', lambda: approval({}, expected))
    reject('native-independent-approval', lambda: approval(expected, expected))
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        batch.save(root / 'retained-exports.json', {'export.bin': identity})
        reject('missing-actual-export-blob', lambda: check_exports({'exports': {'export.bin': identity}},
                                                                  root, {}, set()))
        reject('missing-observation-evidence', lambda: frozen.observation(root, identity, {}, 1, False))
        work, folder, blobs = root / 'work', root / 'invocation', root / 'blobs'
        (work / 'exports').mkdir(parents=True)
        (work / 'exports/example.bin').write_bytes(b'guard-only previous work')
        assert retain_exports(work, folder, blobs) is None
        unattributed = load(folder / 'unattributed-exports.json')
        assert unattributed['status'] == 'UNATTRIBUTED_WORK_EXPORT_BYTES'
        assert unattributed['product_result_claimed'] is False
        assert not (folder / 'retained-exports.json').exists()
        assert set(blob_inventory(blobs)) == {raw_info(b'guard-only previous work')['sha256']}
        batch.save(folder / 'observation.json', {'status': 'PASS', 'exports': {}})
        try:
            try:
                raise RuntimeError('guard-only original controller failure')
            finally:
                retain_exports(work, folder, blobs)
        except AssertionError as failure:
            assert isinstance(failure.__context__, RuntimeError)
            retained_failure = load(folder / 'retention-failure.json')
            assert 'guard-only original controller failure' in retained_failure['original_failure']
            assert 'AssertionError' in retained_failure['retention_failure']
        else:
            raise AssertionError('retention failure hid the primary controller failure')
    reject('training-holdout-overlap', lambda: training_disjoint(
        {'jpeg': {'streams': [identity]}}, {'jpeg': {'streams': [identity]}}))
    assert len(rejected) == 12
    return {'status': 'PASS_FRESH_RUNTIME_PREFLIGHT', 'schema': POLICY,
            'negative_guards': rejected, 'product_observations': 0,
            'existing_policy_guards': existing_policy_guards,
            'failure_retention_checks': ['unattributed-without-current-observation',
                                         'original-error-chain-preserved'],
            'product_qualification_claimed': False, 'release_ready': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['scope', 'prepare', 'profile', 'replay-profile',
                                         'collect-mode', 'replay-mode', 'select', 'preflight'])
    parser.add_argument('--arch', choices=['x64', 'ARM64'])
    parser.add_argument('--mode', choices=[row[0] for row in MODES])
    for name in ('out', 'source', 'profile', 'profile-replay', 'stable', 'corpus', 'modes', 'report'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    for name in ('out', 'source', 'profile', 'profile_replay', 'stable', 'corpus', 'modes', 'report'):
        value = getattr(args, name)
        if value is not None:
            setattr(args, name, value.resolve())
    if args.action == 'scope':
        result = scope()
    elif args.action == 'preflight':
        result = preflight()
    elif args.action == 'prepare':
        assert args.out
        result = prepare(args.out)
    elif args.action == 'profile':
        assert args.out and args.source and args.arch
        result = profile(args.out, args.source, args.arch)
    elif args.action == 'replay-profile':
        assert args.out and args.arch
        result = replay_profile(args.out, args.arch)
    elif args.action == 'collect-mode':
        assert all((args.out, args.profile, args.profile_replay, args.stable, args.corpus, args.arch, args.mode))
        result = collect_mode(args.out, args.profile, args.profile_replay, args.stable,
                              args.corpus, args.arch, args.mode)
    elif args.action == 'replay-mode':
        assert all((args.out, args.profile, args.corpus, args.arch, args.mode))
        result = replay_mode(args.out, args.profile, args.corpus, args.arch, args.mode)
    else:
        assert all((args.out, args.profile, args.modes, args.corpus, args.arch))
        result = select(args.out, args.profile, args.modes, args.corpus, args.arch)
    if args.report:
        batch.save(args.report, result)
    print(json.dumps(result))
    if args.action == 'select' and result['status'] == 'BLOCKED_RUNTIME_QUALIFICATION':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
