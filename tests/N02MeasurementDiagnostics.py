#!/usr/bin/env python3
"""Paired storage/retention diagnostics on immutable, previously built products.

The original profile producer, its independent Linux approval, failed runtime
observations and rejected controls remain immutable. This stage measures a new
prospective diagnostic schedule; it cannot select or qualify a release product.
"""
from __future__ import annotations

import argparse
import collections
import copy
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import traceback

import N02DiagnosticRetention as retention
import N02FreshRuntime as fresh
import N02PerformanceFrozen as frozen
import N02RuntimeQualification as runtime
import N02StableComparison as stable
import P6NativeProductPgo as p6
import P7ProductBatch as batch

ROOT = Path(__file__).resolve().parents[1]
POLICY = 'N02-MEASUREMENT-DIAGNOSTICS-1'
PRODUCER = {
    'repository': 'matedwq/JPEGSnoop',
    'commit': '8ba09e9c6951db70f2061725c38dda0dabf25e48',
    'run_id': 51944090409, 'run_attempt': 1,
}
PARENT = PRODUCER['commit']
ALLOWED = {
    'tests/N02MeasurementDiagnostics.py': 'A',
    'tests/N02DiagnosticRetention.py': 'A',
    'tests/N02RetainedFunctional.py': 'A',
    'tests/N02StopPoolDiagnostics.py': 'A',
    '.github/workflows/n02-measurement-diagnostics.yml': 'A',
    '.github/workflows/n02-stop-pool-diagnostics.yml': 'A',
    'docs/N0_2_VALIDATION_CONTRACT.md': 'M',
}
PINS = {
    'x64': {
        'profile': {'id': 17910362542, 'name': 'fresh-profile-x64',
                    'size_in_bytes': 186266608,
                    'digest': 'sha256:f4b61dc836852254cf2d33cfa562aed1e833500b169a2714c1cc55b990796d6d'},
        'profile-replay': {'id': 17910577447, 'name': 'fresh-profile-replay-x64',
                           'size_in_bytes': 1026,
                           'digest': 'sha256:674595e77f13e70f007899c1916771f1096037520e9420a60b81d98193a4d250'},
        'receipt': {'bytes': 369189, 'sha256': '8619a3acc5fce611472dad5d3dc6846258cba19443e75630320d490c065f937c'},
        'approval': {'bytes': 1710, 'sha256': '92f289ae5a39308d36b7f9075e1dc9fe90658c8747ad95e2c2e2c02568ffeb8d'},
    },
    'ARM64': {
        'profile': {'id': 17910234399, 'name': 'fresh-profile-ARM64',
                    'size_in_bytes': 186259654,
                    'digest': 'sha256:b9f3b7403bfc372242f0377e1e71e47e269991cdb204415c43db4abce0332175'},
        'profile-replay': {'id': 17911460236, 'name': 'fresh-profile-replay-ARM64',
                           'size_in_bytes': 1027,
                           'digest': 'sha256:5c7b7cfc37dab139642bb710e78be68a6d2d57d8c19714001bfa8b1b53d3fecb'},
        'receipt': {'bytes': 369196, 'sha256': 'e4c639fb7f1da6b8170123a4327d5600e4be80594027686b6ff458b41860aff7'},
        'approval': {'bytes': 1712, 'sha256': 'fa93c14bc52333b611e0c35fc8ca387b3d34dae45f75691c3aeb5781d099bfd9'},
    },
}
ROLES = ('stable', 'ltcg', 'pgo')
MODES = tuple(row for row in p6.MODES if row[0] in ('jpeg-1', 'mixed-repair-4'))
CONDITIONS = (('C', 'stable'), ('D', 'ltcg'), ('C', 'pgo'),
              ('D', 'stable'), ('C', 'ltcg'), ('D', 'pgo'))
BLOCKS = (CONDITIONS + CONDITIONS[::-1], CONDITIONS[::-1] + CONDITIONS)
WARMUP = CONDITIONS


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def raw_info(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def revision():
    return git('rev-parse', 'HEAD').decode().strip()


def scope():
    changes = {}
    for line in git('diff', '--name-status', PARENT, 'HEAD').decode().splitlines():
        status, name = line.split('\t')
        assert name in ALLOWED and status == ALLOWED[name], ('unreviewed change', line)
        changes[name] = status
    assert {'tests/N02MeasurementDiagnostics.py',
            '.github/workflows/n02-measurement-diagnostics.yml'} <= set(changes)
    subprocess.run(['git', 'diff', '--exit-code', 'HEAD', '--'], cwd=ROOT, check=True)
    return {
        'parent': PARENT, 'commit': revision(), 'changes': changes,
        'production_sources_unchanged': True, 'old_observers_and_oracles_unchanged': True,
    }


def run_identity():
    assert os.environ.get('GITHUB_ACTIONS') == 'true'
    value = {'repository': os.environ['GITHUB_REPOSITORY'],
             'run_id': int(os.environ['GITHUB_RUN_ID']),
             'run_attempt': int(os.environ['GITHUB_RUN_ATTEMPT']),
             'commit': revision()}
    assert value['repository'] == PRODUCER['repository']
    assert value['run_id'] > 0 and value['run_attempt'] > 0
    assert value['run_id'] != PRODUCER['run_id'], 'new diagnostics cannot masquerade as the producer run'
    return value


def expected_metadata(arch):
    return {
        'schema': 'N02-RETAINED-PROFILE-INPUTS-1', 'producer': PRODUCER, 'arch': arch,
        'artifacts': [{**PINS[arch][name], 'relative_path': name,
                       'workflow_run_id': PRODUCER['run_id'], 'head_sha': PRODUCER['commit'],
                       'expired': False} for name in ('profile', 'profile-replay')],
        'stable_commit': stable.STABLE, 'stable_tag': 'v1.8.6.9',
    }


def producer_snapshot(expected):
    """Read the exact git-show producer:path blobs in one read-only git batch."""
    names = sorted(set(git('ls-tree', '-r', '--name-only', '-z', PRODUCER['commit']).decode().split('\0')) - {''})
    assert set(expected) == set(names), 'incomplete original producer source snapshot'
    assert all('\n' not in name and not PurePosixPath(name).is_absolute()
               and '..' not in PurePosixPath(name).parts for name in names)
    requests = ''.join(PRODUCER['commit'] + ':' + name + '\n' for name in names).encode()
    process = subprocess.run(['git', 'cat-file', '--batch'], input=requests,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT, check=True)
    raw, cursor = process.stdout, 0
    for name in names:
        end = raw.index(b'\n', cursor)
        _, kind, length = raw[cursor:end].split()
        assert kind == b'blob', name
        size = int(length)
        cursor = end + 1
        payload = raw[cursor:cursor + size]
        assert len(payload) == size and raw_info(payload) == expected[name], name
        cursor += size
        assert raw[cursor:cursor + 1] == b'\n'
        cursor += 1
    assert cursor == len(raw)
    return len(names)


def asset_paths(assets, arch):
    return {
        'stable': assets / 'stable' / ('JPEGsnoop-1.8.6.9-' + arch + '.exe'),
        'ltcg': assets / 'profile/reference/JPEGsnoop.exe',
        'pgo': assets / 'profile/optimized/JPEGsnoop.exe',
        'controller': assets / 'profile/controller.exe',
    }


def verify_assets(assets, arch):
    """Rebind immutable approved producer evidence without calling its old scope."""
    scope()
    assert arch in PINS
    metadata = load(assets / 'artifact-metadata.json')
    assert metadata == expected_metadata(arch), 'foreign artifact metadata'
    folder = assets / 'profile'
    receipt_path = folder / 'fresh-profile.json'
    approval_path = assets / 'profile-replay/_profile-replay.json'
    assert batch.info(receipt_path) == PINS[arch]['receipt'], 'foreign original profile receipt'
    assert batch.info(approval_path) == PINS[arch]['approval'], 'foreign original Linux approval'
    receipt, approved = load(receipt_path), load(approval_path)
    assert receipt['schema'] == fresh.POLICY and receipt['status'] == fresh.PROFILE_COMPLETE
    assert receipt['commit'] == PRODUCER['commit'] and receipt['arch'] == arch
    producer_run = {key: PRODUCER[key] for key in ('repository', 'run_id', 'run_attempt')}
    assert receipt['producer_run'] == producer_run
    assert receipt['release_ready'] is False and receipt['runtime_qualified'] is False and receipt['selected'] is False
    assert receipt['evidence'] == fresh.profile_inventory(folder), 'missing or changed actual retained profile byte'
    assert approved['status'] == 'PASS_FRESH_PROFILE_EVIDENCE_REPLAY'
    assert approved['schema'] == fresh.POLICY and approved['arch'] == arch
    assert approved['commit'] == PRODUCER['commit'] and approved['producer_run'] == producer_run
    assert approved['replay_platform'] == 'linux' and approved['profile_receipt'] == PINS[arch]['receipt']
    assert approved['release_ready'] is False and approved['runtime_qualified'] is False
    assert approved['training_observations'] == 4 and approved['sanity_holdout_observations'] == 8
    assert approved['producer_status_preserved'] == receipt['producer_status_preserved'] == 'PASS_FEASIBILITY'
    for name in ('executables', 'ordinary_controller', 'producer_report', 'clean_source_manifest'):
        assert approved[name] == receipt[name]
    assert batch.info(folder / 'report.json') == receipt['producer_report']
    report = load(folder / 'report.json')
    assert report['status'] == 'PASS_FEASIBILITY' and report['feasibility_only'] is True
    assert report['decision'] == 'PERFORMANCE_AND_FINAL_SOURCE_QUALIFICATION_PENDING'
    assert report['commit'] == PRODUCER['commit'] and report['arch'] == arch
    assert report['release_ready'] is False and not report['performance']
    source_count = producer_snapshot(load(folder / 'sources.json'))
    assert batch.info(ROOT / 'tests/NativeUiDesktopRunner.cpp') == receipt['controller_source']
    for filename, key in [('training-input/fixtures.json', 'training_input_manifest'),
                          ('holdout-input/fixtures.json', 'sanity_holdout_input_manifest')]:
        assert batch.info(folder / filename) == approved[key]
    paths = asset_paths(assets, arch)
    images = {role: batch.info(paths[role]) for role in ROLES}
    assert images['stable'] == stable.IDENTITIES[arch]['reference']
    assert {role: images[role] for role in ('ltcg', 'pgo')} == {
        role: receipt['executables'][role] for role in ('ltcg', 'pgo')}
    assert batch.info(paths['controller']) == receipt['ordinary_controller']
    # These are pure PE reads. The original profile/observation replay itself
    # remains the pinned producer's Linux receipt, never a fabricated current one.
    from BinarySizeAudit import inspect
    from P7OrdinaryProductUi import verify_version
    for role, path in paths.items():
        assert inspect(path)['machine'] == {'x64': 0x8664, 'ARM64': 0xaa64}[arch]
        if role != 'controller':
            verify_version(path, '1.8.6.9' if role == 'stable' else '1.8.6.9.1')
    return {
        'schema': POLICY, 'status': 'PASS_RETAINED_FRESH_PROFILE_ASSETS',
        'arch': arch, 'producer': PRODUCER, 'binaries': images,
        'controller': receipt['ordinary_controller'], 'controller_source': receipt['controller_source'],
        'profile_receipt': PINS[arch]['receipt'], 'original_linux_approval': PINS[arch]['approval'],
        'producer_report': receipt['producer_report'], 'clean_source_manifest': receipt['clean_source_manifest'],
        'producer_source_snapshot': batch.info(folder / 'sources.json'), 'producer_source_files': source_count,
        'artifact_metadata': metadata,
        'archive_zip_rehashed_by_this_stage': False,
        'actual_profile_inventory_rehashed': True, 'original_linux_approval_preserved': True,
        'release_ready': False, 'runtime_qualified': False, 'selection_changed': False,
    }


def binding_sources(assets, arch):
    return {
        **{role + '.exe': path for role, path in asset_paths(assets, arch).items()},
        'fresh-profile.json': assets / 'profile/fresh-profile.json',
        'profile-replay.json': assets / 'profile-replay/_profile-replay.json',
        'producer-report.json': assets / 'profile/report.json',
        'clean-source-manifest.json': assets / 'profile/clean-source-manifest.json',
        'producer-sources.json': assets / 'profile/sources.json',
        'artifact-metadata.json': assets / 'artifact-metadata.json',
    }


def verify_binding(out, assets, arch):
    proof = verify_assets(assets, arch)
    expected = {name: batch.info(path) for name, path in binding_sources(assets, arch).items()}
    assert batch.manifest(out / 'binding') == expected, 'changed diagnostic binary/evidence binding'
    return {**proof, 'status': 'PASS_RETAINED_PROFILE_BINDING', 'binding_files': expected}


def bind(out, assets, arch):
    verify_assets(assets, arch)
    folder = out / 'binding'
    folder.mkdir(parents=True, exist_ok=False)
    for name, path in binding_sources(assets, arch).items():
        shutil.copyfile(path, folder / name)
    return verify_binding(out, assets, arch)


def plan():
    rows = []
    for mode, _, _, _ in MODES:
        for block, order in enumerate((WARMUP,) + BLOCKS, -1):
            for position, (drive, role) in enumerate(order):
                sequence = len(rows)
                rows.append({
                    'sequence': sequence, 'mode': mode, 'block': block, 'position': position,
                    'drive': drive, 'role': role,
                    'relative': f'observations/{mode}/b{block}-p{position}-{drive}-{role}',
                    'retention_order': ['old', 'unique'] if sequence % 2 == 0 else ['unique', 'old'],
                })
    assert len(rows) == 60
    return rows


def volume_facts(path):
    """Read actual volume readiness; unavailable facts never become assumptions."""
    result = {'path': str(path), 'drive': PureWindowsPath(str(path)).drive.upper(),
              'status': 'UNAVAILABLE'}
    if os.name != 'nt':
        return {**result, 'reason': 'native Windows volume APIs unavailable'}
    try:
        import ctypes as C
        from ctypes import wintypes as W
        kernel = C.WinDLL('kernel32', use_last_error=True)
        anchor = PureWindowsPath(str(path)).anchor
        assert anchor and result['drive'] in ('C:', 'D:')
        get_space = kernel.GetDiskFreeSpaceExW
        get_space.argtypes = [W.LPCWSTR] + [C.POINTER(C.c_ulonglong)] * 3
        get_space.restype = W.BOOL
        available, total, free = (C.c_ulonglong() for _ in range(3))
        assert get_space(anchor, C.byref(available), C.byref(total), C.byref(free)), C.get_last_error()
        get_volume = kernel.GetVolumeInformationW
        get_volume.argtypes = [W.LPCWSTR, W.LPWSTR, W.DWORD, C.POINTER(W.DWORD),
                              C.POINTER(W.DWORD), C.POINTER(W.DWORD), W.LPWSTR, W.DWORD]
        get_volume.restype = W.BOOL
        label, filesystem = C.create_unicode_buffer(261), C.create_unicode_buffer(64)
        serial, component, flags = W.DWORD(), W.DWORD(), W.DWORD()
        assert get_volume(anchor, label, len(label), C.byref(serial), C.byref(component),
                          C.byref(flags), filesystem, len(filesystem)), C.get_last_error()
        drive_type = kernel.GetDriveTypeW
        drive_type.argtypes, drive_type.restype = [W.LPCWSTR], W.UINT
        result.update(status='AVAILABLE', root=anchor, label=label.value, filesystem=filesystem.value,
                      serial=f'{serial.value:08x}', flags=flags.value,
                      maximum_component_length=component.value, drive_type=int(drive_type(anchor)),
                      available_bytes=available.value, total_bytes=total.value, free_bytes=free.value)
    except Exception:
        result['error'] = traceback.format_exc()
    return result


def verify_volume(value, drive):
    assert value['drive'] == drive + ':' and value['status'] in ('AVAILABLE', 'UNAVAILABLE')
    assert PureWindowsPath(value['path']).drive.upper() == drive + ':'
    if value['status'] == 'AVAILABLE':
        assert value['filesystem'] and re.fullmatch(r'[0-9a-f]{8}', value['serial'])
        assert PureWindowsPath(value['root']).drive.upper() == drive + ':'
        assert all(type(value[key]) is int and value[key] >= 0
                   for key in ('available_bytes', 'total_bytes', 'free_bytes', 'flags',
                               'maximum_component_length', 'drive_type'))
        assert 0 <= value['available_bytes'] <= value['free_bytes'] <= value['total_bytes']
    else:
        assert value.get('error') or value.get('reason')


def volumes(paths):
    return {drive: volume_facts(path) for drive, path in paths.items()}


def ready(before, input_bytes):
    required = {'C': input_bytes * 4 + 512 * 1024**2,
                'D': input_bytes * 3 + 512 * 1024**2}
    for drive in ('C', 'D'):
        verify_volume(before[drive], drive)
    return {'required_free_bytes': required,
            'ready': all(before[drive]['status'] == 'AVAILABLE' and
                         before[drive]['available_bytes'] >= required[drive] for drive in ('C', 'D'))}


def cleanup(folder, observed):
    path = folder.with_suffix('.desktop.jsonl')
    facts = {}
    parse_error = None
    try:
        if not path.is_file():
            raise FileNotFoundError('desktop receipt unavailable')
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            row = json.loads(line)
            assert len(row) == 1
            key, value = next(iter(row.items()))
            assert key not in facts
            facts[key] = value
    except FileNotFoundError:
        parse_error = 'DESKTOP_RECEIPT_UNAVAILABLE'
    except Exception as error:
        # The raw receipt is retained separately. Use a path-independent code
        # so Linux can reproduce uncertainty without copying a Windows traceback.
        parse_error = 'INVALID_DESKTOP_RECEIPT:' + type(error).__name__
    checks = {
        'desktop_entered': bool(facts.get('created')) and facts.get('input_active') == facts.get('created'),
        'input_restored': bool(facts.get('input_before')) and facts.get('input_restored') == facts.get('input_before'),
        'owned_processes_joined': facts.get('owned_processes_remaining') == '0',
        'cleanup_error_zero': facts.get('cleanup_error') == '0',
        'owned_cleanup_joined': facts.get('owned_cleanup_processes_remaining') == '0',
        'owned_cleanup_error_zero': facts.get('owned_cleanup_error') == '0',
        'observer_finished': 'observer_exit' in facts,
        'profile_restored': observed is not None and observed.get('profile_restored') is True,
        'default_directory_restored': observed is not None and observed.get('default_directory_restored') is True,
    }
    return {
        'status': 'PROVEN' if not parse_error and all(checks.values()) else 'UNCERTAIN',
        'checks': checks, 'desktop': batch.info(path) if path.is_file() else None,
        'observer_exit': facts.get('observer_exit'),
        'parse_error': parse_error,
    }


def observed_source_unchanged(observed):
    if observed is None:
        return False
    if observed.get('status') == 'PASS':
        return True  # The unchanged P6 observer checks source and database before writing PASS.
    return (observed.get('failure_source_unchanged') is True and
            observed.get('failure_database_unchanged') is True)


def sidecars(folder):
    names = ('.job.json', '.controller.log', '.desktop.jsonl')
    return {name: batch.info(folder.with_suffix(name)) if folder.with_suffix(name).is_file() else None
            for name in names}


def parse_observation_bytes(raw):
    if raw is None:
        return None, {'status': 'UNAVAILABLE', 'reason': 'NO_OBSERVATION_BYTES_CAPTURED'}
    try:
        observed = json.loads(raw.decode('utf-8-sig'))
        assert isinstance(observed, dict), 'observation must be an object'
        return observed, {'status': 'READABLE'}
    except Exception as error:
        return None, {'status': 'UNREADABLE', 'error_type': type(error).__name__}


def capture_observation(folder):
    path = folder / 'observation.json'
    if not path.is_file():
        return None, None, parse_observation_bytes(None)[1]
    # A killed observer can leave a partial JSON write. Preserve precisely the
    # bytes read now, even if the original file changes during uncertain cleanup.
    try:
        raw = path.read_bytes()
    except OSError as error:
        diagnostic = folder / 'observation-read-error.txt'
        diagnostic.write_text(traceback.format_exc(), encoding='utf-8')
        return None, None, {'status': 'UNAVAILABLE', 'reason': 'OBSERVATION_CAPTURE_READ_ERROR',
                            'error_type': type(error).__name__, 'evidence': batch.info(diagnostic)}
    (folder / 'observation-capture.bin').write_bytes(raw)
    observed, state = parse_observation_bytes(raw)
    return observed, raw_info(raw), state


def replay_observation_capture(folder, row):
    path = folder / 'observation-capture.bin'
    if row['observation'] is None:
        assert not path.exists()
        raw = None
    else:
        raw = path.read_bytes()
        assert raw_info(raw) == row['observation']
    observed, state = parse_observation_bytes(raw)
    if row['observation_read'].get('reason') == 'OBSERVATION_CAPTURE_READ_ERROR':
        assert raw is None and row['observation_read']['status'] == 'UNAVAILABLE'
        assert row['observation_read']['error_type']
        assert row['observation_read']['evidence'] == batch.info(folder / 'observation-read-error.txt')
    else:
        assert state == row['observation_read']
    if row['cleanup']['status'] == 'PROVEN':
        assert raw is not None and (folder / 'observation.json').read_bytes() == raw
    return observed


def ordinary_observation(folder, executable, fixture, workers, repair):
    observed = frozen.observation(folder, executable, fixture, workers, repair)
    job = load(folder.with_suffix('.job.json'))
    assert job['fixture'] == fixture and job['workers'] == workers and job['repair'] is repair
    assert job['training_diagnostics'] is False
    assert folder.with_suffix('.controller.log').is_file()
    fresh.completion(observed, folder, fixture, workers)
    return observed


def partial_observation(folder, observed, executable, fixture, workers, repair):
    """Verify an actual failed observer without applying success predicates."""
    assert observed['status'] == 'FAIL' and observed['exe'] == executable
    assert observed['source'] == fixture['inputs'] and observed['workers'] == workers
    assert observed['repair'] is repair and observed['ordinary_gui_route'] is True
    assert observed['instrumented_training'] is False
    assert observed['completion_limit_seconds'] == p6.PRODUCT_COMPLETION_SECONDS
    if 'partial_logs' in observed:
        assert observed['partial_logs'] == batch.manifest(folder / 'partial-reports')
    assert observed.get('error'), 'failed observation has no retained reason'


def old_costs(manifest, before):
    distinct = {entry['sha256']: entry for entry in manifest.values()}
    new = {key: value for key, value in distinct.items() if key not in before}
    return {
        'scope': 'LOGICAL_RETENTION_FILE_OPERATIONS', 'physical_io_measured': False,
        'verification_cache_scope': 'no_target_verification_deduplication',
        'source_files': len(manifest), 'source_hash_bytes': sum(entry['bytes'] for entry in manifest.values()),
        'distinct_payloads': len(distinct), 'target_hash_files': len(manifest),
        'target_hash_bytes': sum(entry['bytes'] for entry in manifest.values()),
        'copied_payloads': len(new), 'copy_read_bytes': sum(entry['bytes'] for entry in new.values()),
        'copy_write_bytes': sum(entry['bytes'] for entry in new.values()),
    }


def benchmark_retention(work, folder, out, order, attribution, row):
    exports = work / 'exports'
    result = {}
    if not exports.is_dir():
        row['retention_status'] = 'UNAVAILABLE_NO_EXPORT_DIRECTORY'
        return result
    for name in order:
        blobs = out / ('blobs-' + name)
        blobs.mkdir(exist_ok=True)
        # A directory listing records new copies without another byte read.
        before = {path.name for path in blobs.iterdir()}
        started = time.perf_counter()
        try:
            if name == 'old':
                manifest = batch.retain(exports, blobs)
                costs = old_costs(manifest, before)
            else:
                manifest, costs = retention.retain_unique_with_costs(exports, blobs)
            row['clocks']['retained_' + name + '_wall'] = time.perf_counter() - started
            path = folder / ('retained-' + name + '.json')
            batch.save(path, {'attribution': attribution, 'exports': manifest})
            result[name] = manifest
            row['retention'][name] = {'receipt': batch.info(path), 'costs': costs}
        except Exception:
            row['clocks']['retained_' + name + '_wall'] = time.perf_counter() - started
            row['retention_status'] = 'FAIL'
            row['retention_error'] = traceback.format_exc()
            break
    if len(result) == 2:
        if result['old'] == result['unique']:
            row['retention_status'] = 'PASS_EXACT_FILENAME_AND_BYTE_PARITY'
        else:
            row['retention_status'] = 'FAIL'
            row['retention_error'] = 'Actual export manifests differ between the two fixed retention implementations.'
    return result


def blob_inventory(folder):
    result = batch.manifest(folder)
    assert all(name == value['sha256'] and re.fullmatch(r'[0-9a-f]{64}', name)
               for name, value in result.items())
    return result


def verify_retention(out, folder, row, observed, stores, seen):
    maps = {}
    for name, value in row['retention'].items():
        clock = row['clocks']['retained_' + name + '_wall']
        assert type(clock) in (int, float) and math.isfinite(clock) and clock >= 0
        path = folder / ('retained-' + name + '.json')
        assert batch.info(path) == value['receipt']
        record = load(path)
        assert record['attribution'] == row['export_attribution']
        manifest = record['exports']
        previous = set(seen[name])
        for entry in manifest.values():
            assert stores[name].get(entry['sha256']) == entry, 'missing or changed actual retained export bytes'
            seen[name].add(entry['sha256'])
        costs = value['costs']
        assert costs['scope'] == 'LOGICAL_RETENTION_FILE_OPERATIONS' and costs['physical_io_measured'] is False
        assert all(type(costs[key]) is int and costs[key] >= 0 for key in (
            'source_files', 'source_hash_bytes', 'distinct_payloads', 'target_hash_files',
            'target_hash_bytes', 'copied_payloads', 'copy_read_bytes', 'copy_write_bytes'))
        assert costs['source_files'] == len(manifest)
        assert costs['source_hash_bytes'] == sum(entry['bytes'] for entry in manifest.values())
        distinct = {entry['sha256']: entry for entry in manifest.values()}
        new = {key: entry for key, entry in distinct.items() if key not in previous}
        assert costs['distinct_payloads'] == len(distinct)
        assert costs['verification_cache_scope'] == (
            'no_target_verification_deduplication' if name == 'old' else 'current_invocation_only')
        assert costs['target_hash_files'] == (len(manifest) if name == 'old' else len(distinct))
        assert costs['target_hash_bytes'] == sum(
            entry['bytes'] for entry in (manifest if name == 'old' else distinct).values())
        assert costs['copied_payloads'] == len(new)
        assert costs['copy_read_bytes'] == costs['copy_write_bytes'] == sum(entry['bytes'] for entry in new.values())
        maps[name] = manifest
    if row['retention_status'] == 'PASS_EXACT_FILENAME_AND_BYTE_PARITY':
        assert set(maps) == {'old', 'unique'} and maps['old'] == maps['unique']
        if row['export_attribution'] == 'CURRENT_SUCCESS':
            assert observed is not None and observed['status'] == 'PASS'
            assert maps['old'] == observed['exports']
        elif row['export_attribution'] == 'CURRENT_FAILED_OBSERVATION':
            assert observed is not None and observed['status'] == 'FAIL'
            assert maps['old'] == observed['partial_exports']
        else:
            assert row['export_attribution'] == 'UNATTRIBUTED'
    return maps


def summarize(rows, complete):
    """Describe measured phases; no runtime admission or cherry-picked ratios."""
    failures = [{'sequence': row['sequence'], 'mode': row['mode'], 'drive': row['drive'],
                 'role': row['role'], 'status': row['status'],
                 'cleanup': row['cleanup']['status']} for row in rows if row['status'] != 'PASS']
    groups = {}
    if complete and not failures:
        for mode, _, _, _ in MODES:
            for drive, role in CONDITIONS:
                chosen = [row for row in rows if row['mode'] == mode and row['drive'] == drive
                          and row['role'] == role and row['block'] >= 0]
                assert len(chosen) == 4
                groups[mode + '/' + drive + '/' + role] = {
                    'observations': 4,
                    'product_seconds': [row['product_measurement']['seconds'] for row in chosen],
                    'product_median_seconds': statistics.median(
                        row['product_measurement']['seconds'] for row in chosen),
                    'invoke_median_seconds': statistics.median(row['clocks']['invoke_wall'] for row in chosen),
                    'retained_old_median_seconds': statistics.median(
                        row['clocks']['retained_old_wall'] for row in chosen),
                    'retained_unique_median_seconds': statistics.median(
                        row['clocks']['retained_unique_wall'] for row in chosen),
                    'validation_median_seconds': statistics.median(row['clocks']['validation_wall'] for row in chosen),
                }
    return {
        'status': 'COMPLETE_PHASE_DIAGNOSTICS' if complete and not failures else
                  'COMPLETE_WITH_FAILED_OBSERVATIONS' if complete else 'INCOMPLETE_DIAGNOSTIC_PLAN',
        'planned_observations': 60, 'retained_observations': len(rows),
        'successful_observations': sum(row['status'] == 'PASS' for row in rows),
        'failed_observations': failures, 'groups': groups,
        'group_statistics_withheld_for_incomplete_or_failed_plan': bool(not complete or failures),
        'performance_admission_applied': False, 'selection_changed': False, 'release_ready': False,
    }


def collect(out, assets, corpus, arch, drive_root):
    assert os.name == 'nt' and os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    source_scope, current_run = scope(), run_identity()
    for path in (ROOT, out, assets, corpus):
        assert PureWindowsPath(str(path)).drive.upper() == 'C:', ('collector/observer/assets/evidence must stay on C:', str(path))
    assert PureWindowsPath(str(drive_root)).drive.upper() == 'D:'
    assert not drive_root.exists(), 'refuse to replace a prior diagnostic D: root'
    fixture = runtime.corpus(corpus)
    fresh.training_disjoint(load(assets / 'profile/training-input/fixtures.json'), fixture)
    out.mkdir(parents=True, exist_ok=False)
    binding = bind(out, assets, arch)
    for name in ('old', 'unique'):
        (out / ('blobs-' + name)).mkdir()
    placement = {
        'C': {'inputs': str(corpus), 'work': str(out / 'owned-work/C')},
        'D': {'inputs': str(drive_root / 'inputs'), 'work': str(drive_root / 'owned-work')},
    }
    paths = {'C': out, 'D': drive_root}
    before = volumes(paths)
    readiness = ready(before, sum(entry['bytes'] for group in fixture.values() for entry in group['inputs'].values()))
    report = {
        'schema': POLICY, 'status': 'PREPARING', 'arch': arch, 'commit': revision(),
        'source': source_scope, 'diagnostic_run': current_run, 'binding': binding,
        'evidence_root': str(out), 'collector_root': str(ROOT),
        'producer': PRODUCER, 'fixture_manifest': runtime.CORPUS_IDENTITY,
        'corpus_origin': runtime.CORPUS_ORIGIN, 'placement': placement,
        'volume_before': before, 'readiness': readiness,
        'plan': plan(), 'rows': [], 'baseline': {},
        'observer': batch.info(ROOT / 'tests/P6NativeProductPgo.py'),
        'old_retention': batch.info(ROOT / 'tests/P7ProductBatch.py'),
        'unique_retention': batch.info(ROOT / 'tests/N02DiagnosticRetention.py'),
        'product_completion_seconds': p6.PRODUCT_COMPLETION_SECONDS,
        'product_private_memory_limit_bytes': p6.LIMIT,
        'release_ready': False, 'runtime_qualified': False, 'selection_changed': False,
        'original_failures_and_incomplete_trials_preserved': True,
        'new_diagnostic_observations_do_not_complete_old_runtime_blocks': True,
    }
    batch.save(out / 'diagnostic-report.json', report)
    if not readiness['ready']:
        report.update(status='BLOCKED_VOLUME_READINESS', volume_after=volumes(paths))
        report['summary'] = summarize([], False)
        batch.save(out / 'diagnostic-report.json', report)
        return replay(out, assets, corpus, arch)
    try:
        drive_root.mkdir(parents=True, exist_ok=False)
        shutil.copytree(corpus, drive_root / 'inputs')
        assert runtime.corpus(drive_root / 'inputs') == fixture
    except (Exception, KeyboardInterrupt) as error:
        report.update(status='BLOCKED_INPUT_PREPARATION', volume_after=volumes(paths),
                      preparation_error=traceback.format_exc(),
                      preparation_interrupted=isinstance(error, KeyboardInterrupt))
        report['summary'] = summarize([], False)
        batch.save(out / 'diagnostic-report.json', report)
        return replay(out, assets, corpus, arch)
    report['status'] = 'RUNNING'
    batch.save(out / 'diagnostic-report.json', report)
    stop = False
    for condition in report['plan']:
        folder = out / condition['relative']
        mode, kind, workers, repair = next(value for value in MODES if value[0] == condition['mode'])
        drive, role = condition['drive'], condition['role']
        inputs, work = (Path(placement[drive][key]) for key in ('inputs', 'work'))
        row = {
            **condition, 'status': 'RUNNING',
            'clocks': {'invoke_wall': None, 'retained_old_wall': None,
                       'retained_unique_wall': None, 'validation_wall': None},
            'retention': {}, 'retention_status': 'NOT_STARTED',
            'product_measurement': None, 'invocation_error': None,
            'volume_before': volumes(paths), 'interrupted': False,
        }
        batch.save(folder.with_suffix('.diagnostic.json'), row)
        result = None
        started = time.perf_counter()
        try:
            result = p6.invoke(out / 'binding/controller.exe', out / 'binding' / (role + '.exe'),
                               inputs / kind, fixture[kind], work, folder, workers, repair)
        except KeyboardInterrupt:
            row['invocation_error'] = traceback.format_exc()
            row['interrupted'] = True
        except Exception:
            row['invocation_error'] = traceback.format_exc()
        finally:
            row['clocks']['invoke_wall'] = time.perf_counter() - started
        validation_started = time.perf_counter()
        folder.mkdir(parents=True, exist_ok=True)
        observed, row['observation'], row['observation_read'] = capture_observation(folder)
        row['sidecars'] = sidecars(folder)
        row['cleanup'] = cleanup(folder, observed)
        row['source_unchanged_observed'] = observed_source_unchanged(observed)
        row['export_attribution'] = (
            'CURRENT_SUCCESS' if observed is not None and observed.get('status') == 'PASS' else
            'CURRENT_FAILED_OBSERVATION' if observed is not None and 'partial_exports' in observed else
            'UNATTRIBUTED')
        row['clocks']['validation_wall'] = time.perf_counter() - validation_started
        batch.save(folder.with_suffix('.diagnostic.json'), row)
        # On interrupted/uncertain cleanup these are explicitly unattributed
        # best-effort snapshots. A live writer can make retention fail; no
        # success or restored-desktop claim is inferred from retained files.
        if row['cleanup']['status'] != 'PROVEN':
            row['export_attribution'] = 'UNATTRIBUTED'
        retained = benchmark_retention(work, folder, out, row['retention_order'],
                                       row['export_attribution'], row)
        started = time.perf_counter()
        try:
            if observed is None:
                row['status'] = ('INTERRUPTED' if row['interrupted'] else
                                 'FAILED_UNREADABLE_OBSERVATION' if row['observation_read']['status'] == 'UNREADABLE'
                                 or row['observation_read'].get('reason') == 'OBSERVATION_CAPTURE_READ_ERROR'
                                 else 'FAILED_NO_OBSERVATION')
            elif observed['status'] == 'PASS':
                actual = ordinary_observation(folder, binding['binaries'][role], fixture[kind], workers, repair)
                assert result is not None and actual == {key: value for key, value in result.items() if key != 'desktop'}
                assert row['cleanup']['status'] == 'PROVEN'
                assert row['retention_status'] == 'PASS_EXACT_FILENAME_AND_BYTE_PARITY'
                assert retained['old'] == retained['unique'] == actual['exports']
                row['product_measurement'] = actual['measurement']
                comparable = p6.comparable(actual)
                if condition['block'] == -1 and condition['position'] == 0:
                    report['baseline'][mode] = comparable
                if mode in report['baseline']:
                    assert comparable == report['baseline'][mode], 'condition output/report bytes differ from the fixed first baseline'
                    row['byte_comparison'] = 'MATCH_FIXED_BASELINE'
                else:
                    row['byte_comparison'] = 'UNAVAILABLE_FIXED_INITIAL_BASELINE_FAILED'
                row['status'] = 'PASS'
            else:
                partial_observation(folder, observed, binding['binaries'][role], fixture[kind], workers, repair)
                if row['export_attribution'] == 'CURRENT_FAILED_OBSERVATION' and len(retained) == 2:
                    assert retained['old'] == retained['unique'] == observed['partial_exports']
                row['status'] = 'FAILED_PRODUCT_OR_OBSERVER'
        except Exception:
            row['status'] = 'FAILED_VALIDATION'
            row['validation_error'] = traceback.format_exc()
        finally:
            row['clocks']['validation_wall'] += time.perf_counter() - started
        row['volume_after'] = volumes(paths)
        row['may_continue'] = (
            not row['interrupted'] and row['cleanup']['status'] == 'PROVEN' and
            row['source_unchanged_observed'] and
            row['retention_status'] == 'PASS_EXACT_FILENAME_AND_BYTE_PARITY' and
            all(row['volume_after'][key]['status'] == 'AVAILABLE' for key in ('C', 'D')))
        if row['may_continue'] and observed is not None and observed['status'] == 'FAIL':
            row['may_continue'] = observed.get('failure_database_unchanged') is True
        batch.save(folder.with_suffix('.diagnostic.json'), row)
        report['rows'].append({
            'sequence': condition['sequence'], 'relative': condition['relative'],
            'status': row['status'], 'receipt': batch.info(folder.with_suffix('.diagnostic.json')),
        })
        batch.save(out / 'diagnostic-report.json', report)
        print('Measurement diagnostic', arch, mode, condition['block'], condition['position'],
              drive, role, row['status'], json.dumps(row['clocks']), flush=True)
        if not row['may_continue']:
            stop = True
            break
    report['volume_after'] = volumes(paths)
    report['source_copies_after'] = {}
    for drive in ('C', 'D'):
        try:
            assert runtime.corpus(Path(placement[drive]['inputs'])) == fixture
            report['source_copies_after'][drive] = {'status': 'EXACT_FROZEN_BYTES'}
        except Exception:
            report['source_copies_after'][drive] = {'status': 'UNAVAILABLE_OR_CHANGED', 'error': traceback.format_exc()}
            stop = True
    assert scope() == source_scope
    rows = [load((out / entry['relative']).with_suffix('.diagnostic.json')) for entry in report['rows']]
    complete = not stop and len(rows) == len(report['plan'])
    report['status'] = 'DIAGNOSTIC_PLAN_COMPLETE' if complete else 'BLOCKED_DIAGNOSTIC_PREFIX'
    report['summary'] = summarize(rows, complete)
    batch.save(out / 'diagnostic-report.json', report)
    return replay(out, assets, corpus, arch)


def replay(out, assets, corpus, arch):
    binding = verify_binding(out, assets, arch)
    fixture = runtime.corpus(corpus)
    report = load(out / 'diagnostic-report.json')
    assert report['schema'] == POLICY and report['arch'] == arch
    assert report['source'] == scope() and report['commit'] == revision()
    assert report['binding'] == binding and report['producer'] == PRODUCER
    diagnostic_run = report['diagnostic_run']
    assert diagnostic_run['commit'] == revision() and diagnostic_run['repository'] == PRODUCER['repository']
    assert type(diagnostic_run['run_id']) is int and diagnostic_run['run_id'] > 0
    assert type(diagnostic_run['run_attempt']) is int and diagnostic_run['run_attempt'] > 0
    assert diagnostic_run['run_id'] != PRODUCER['run_id']
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        assert diagnostic_run == run_identity()
    assert report['fixture_manifest'] == runtime.CORPUS_IDENTITY and report['corpus_origin'] == runtime.CORPUS_ORIGIN
    assert report['plan'] == plan()
    assert PureWindowsPath(report['evidence_root']).drive.upper() == 'C:'
    assert PureWindowsPath(report['collector_root']).drive.upper() == 'C:'
    for name, path in [('observer', 'tests/P6NativeProductPgo.py'),
                       ('old_retention', 'tests/P7ProductBatch.py'),
                       ('unique_retention', 'tests/N02DiagnosticRetention.py')]:
        assert report[name] == batch.info(ROOT / path)
    assert report['product_completion_seconds'] == 300 and report['product_private_memory_limit_bytes'] == p6.LIMIT
    assert all(report[key] is False for key in ('release_ready', 'runtime_qualified', 'selection_changed'))
    assert report['original_failures_and_incomplete_trials_preserved'] is True
    assert report['new_diagnostic_observations_do_not_complete_old_runtime_blocks'] is True
    for drive in ('C', 'D'):
        assert PureWindowsPath(report['placement'][drive]['inputs']).drive.upper() == drive + ':'
        assert PureWindowsPath(report['placement'][drive]['work']).drive.upper() == drive + ':'
        verify_volume(report['volume_before'][drive], drive)
        verify_volume(report['volume_after'][drive], drive)
    assert report['readiness'] == ready(report['volume_before'],
        sum(entry['bytes'] for group in fixture.values() for entry in group['inputs'].values()))
    entries = report['rows']
    assert len(entries) <= len(report['plan'])
    assert [entry['sequence'] for entry in entries] == list(range(len(entries))), 'non-prefix or duplicate diagnostics'
    stores = {name: blob_inventory(out / ('blobs-' + name)) for name in ('old', 'unique')}
    seen = {name: set() for name in stores}
    rows, baseline = [], {}
    for expected, entry in zip(report['plan'], entries):
        assert entry['relative'] == expected['relative']
        folder = out / entry['relative']
        assert entry['receipt'] == batch.info(folder.with_suffix('.diagnostic.json'))
        row = load(folder.with_suffix('.diagnostic.json'))
        assert all(row[key] == value for key, value in expected.items())
        assert entry['status'] == row['status'] and row['sidecars'] == sidecars(folder)
        job_path = folder.with_suffix('.job.json')
        if job_path.is_file():
            job = load(job_path)
            _, kind, workers, repair = next(value for value in MODES if value[0] == row['mode'])
            placement = report['placement'][row['drive']]
            assert PureWindowsPath(job['source']) == PureWindowsPath(placement['inputs']) / kind
            assert PureWindowsPath(job['work']) == PureWindowsPath(placement['work'])
            assert PureWindowsPath(job['out']) == PureWindowsPath(report['evidence_root']) / row['relative']
            assert PureWindowsPath(job['exe']) == PureWindowsPath(report['evidence_root']) / 'binding' / (row['role'] + '.exe')
            assert job['fixture'] == fixture[kind] and job['workers'] == workers and job['repair'] is repair
            assert job['training_diagnostics'] is False
        observed = replay_observation_capture(folder, row)
        assert row['cleanup'] == cleanup(folder, observed)
        assert row['source_unchanged_observed'] == observed_source_unchanged(observed)
        for drive in ('C', 'D'):
            verify_volume(row['volume_before'][drive], drive)
            verify_volume(row['volume_after'][drive], drive)
        assert set(row['clocks']) == {'invoke_wall', 'retained_old_wall', 'retained_unique_wall', 'validation_wall'}
        for name, value in row['clocks'].items():
            assert value is None or type(value) in (int, float) and math.isfinite(value) and value >= 0, name
        assert row['clocks']['invoke_wall'] > 0 and row['clocks']['validation_wall'] is not None
        maps = verify_retention(out, folder, row, observed, stores, seen)
        mode, kind, workers, repair = next(value for value in MODES if value[0] == row['mode'])
        if row['status'] == 'PASS':
            assert all(type(value) in (int, float) and math.isfinite(value) and value >= 0
                       for value in row['clocks'].values())
            actual = ordinary_observation(folder, binding['binaries'][row['role']], fixture[kind], workers, repair)
            assert row['cleanup']['status'] == 'PROVEN' and not row['invocation_error']
            assert row['export_attribution'] == 'CURRENT_SUCCESS'
            assert row['product_measurement'] == actual['measurement']
            assert row['clocks']['invoke_wall'] >= actual['measurement']['seconds']
            assert maps['old'] == maps['unique'] == actual['exports']
            comparable = p6.comparable(actual)
            if row['block'] == -1 and row['position'] == 0:
                baseline[mode] = comparable
            if mode in baseline:
                assert row['byte_comparison'] == 'MATCH_FIXED_BASELINE' and comparable == baseline[mode]
            else:
                assert row['byte_comparison'] == 'UNAVAILABLE_FIXED_INITIAL_BASELINE_FAILED'
        else:
            assert (row['invocation_error'] or row.get('validation_error') or row.get('retention_error')
                    or row['observation_read']['status'] != 'READABLE')
            if observed is not None and observed['status'] == 'FAIL':
                partial_observation(folder, observed, binding['binaries'][row['role']], fixture[kind], workers, repair)
            assert row['product_measurement'] is None or (
                observed is not None and observed.get('measurement') == row['product_measurement'])
        expected_continue = (
            not row['interrupted'] and row['cleanup']['status'] == 'PROVEN' and
            row['source_unchanged_observed'] and
            row['retention_status'] == 'PASS_EXACT_FILENAME_AND_BYTE_PARITY' and
            all(row['volume_after'][key]['status'] == 'AVAILABLE' for key in ('C', 'D')))
        if expected_continue and observed is not None and observed['status'] == 'FAIL':
            expected_continue = observed.get('failure_database_unchanged') is True
        assert row['may_continue'] is expected_continue
        if row['sequence'] + 1 < len(entries):
            assert row['may_continue'], 'plan continued after unproven cleanup or invalid retention'
        rows.append(row)
    assert report['baseline'] == baseline
    # A failed retention attempt can have created a verified blob before
    # failing to emit its map; preserve it, but never call it observed output.
    orphan_blobs = {name: sorted(set(stores[name]) - seen[name]) for name in stores}
    complete = report['status'] == 'DIAGNOSTIC_PLAN_COMPLETE'
    if complete:
        assert len(rows) == 60 and all(row['may_continue'] for row in rows)
        assert report['source_copies_after'] == {
            'C': {'status': 'EXACT_FROZEN_BYTES'}, 'D': {'status': 'EXACT_FROZEN_BYTES'}}
        assert not any(orphan_blobs.values())
    elif report['status'] == 'BLOCKED_VOLUME_READINESS':
        assert not rows and not report['readiness']['ready']
    elif report['status'] == 'BLOCKED_INPUT_PREPARATION':
        assert not rows and report['readiness']['ready']
        assert report['preparation_error'] and type(report['preparation_interrupted']) is bool
    else:
        assert report['status'] == 'BLOCKED_DIAGNOSTIC_PREFIX'
        assert rows and (not rows[-1]['may_continue'] or any(
            value['status'] != 'EXACT_FROZEN_BYTES' for value in report['source_copies_after'].values()))
    summary = summarize(rows, complete)
    assert report['summary'] == summary
    return {
        'schema': POLICY,
        'status': 'PASS_COMPLETE_DIAGNOSTIC_EVIDENCE_REPLAY' if complete else 'PASS_BLOCKED_DIAGNOSTIC_EVIDENCE_REPLAY',
        'arch': arch, 'commit': revision(), 'diagnostic_run': diagnostic_run, 'producer': PRODUCER,
        'binding': binding, 'report': batch.info(out / 'diagnostic-report.json'),
        'fixture_manifest': runtime.CORPUS_IDENTITY, 'summary': summary,
        'retained_unattributed_blob_hashes': orphan_blobs, 'replay_platform': sys.platform,
        'product_qualification_claimed': False, 'runtime_qualified': False,
        'performance_admission_applied': False, 'selection_changed': False, 'release_ready': False,
    }


def preflight():
    retention_guards = retention.preflight()
    expected = plan()
    assert len(expected) == 60 and len({row['relative'] for row in expected}) == 60
    for mode, _, _, _ in MODES:
        warmup = [row for row in expected if row['mode'] == mode and row['block'] == -1]
        assert collections.Counter((row['drive'], row['role']) for row in warmup) == collections.Counter(CONDITIONS)
        for block in (0, 1):
            selected = [row for row in expected if row['mode'] == mode and row['block'] == block]
            assert collections.Counter((row['drive'], row['role']) for row in selected) == collections.Counter(CONDITIONS * 2)
            order = [(row['drive'], row['role']) for row in selected]
            assert order == order[::-1]
        for drive, role in CONDITIONS:
            selected = [row for row in expected if row['mode'] == mode and row['drive'] == drive
                        and row['role'] == role and row['block'] >= 0]
            assert collections.Counter(row['retention_order'][0] for row in selected) == {'old': 2, 'unique': 2}
    rejected = []

    def reject(name, function):
        try:
            function()
        except (AssertionError, KeyError, ValueError, FileNotFoundError):
            rejected.append(name)
        else:
            raise AssertionError(('negative diagnostic guard accepted', name))

    for arch in PINS:
        metadata = expected_metadata(arch)
        assert metadata['producer']['commit'] == PRODUCER['commit']
        bad = copy.deepcopy(metadata)
        bad['producer']['run_attempt'] = 2
        reject('foreign-producer-attempt-' + arch, lambda bad=bad, arch=arch: require_equal(bad, expected_metadata(arch)))
        bad = copy.deepcopy(metadata)
        bad['artifacts'][0]['digest'] = 'sha256:' + '0' * 64
        reject('foreign-profile-artifact-' + arch, lambda bad=bad, arch=arch: require_equal(bad, expected_metadata(arch)))
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        state = cleanup(root / 'absent', None)
        assert state['status'] == 'UNCERTAIN'
        path = root / 'partial.desktop.jsonl'
        path.write_text('{"created":"diagnostic"}\n{"input_before":"Default"}\n', encoding='utf-8')
        assert cleanup(root / 'partial', {'profile_restored': True,
                                         'default_directory_restored': True})['status'] == 'UNCERTAIN'
        reject('missing-retained-actual-export', lambda: require_equal({'sha': {'bytes': 1, 'sha256': 'sha'}}, {}))
        broken = root / 'truncated'
        broken.mkdir()
        (broken / 'observation.json').write_bytes(b'{"status":')
        parsed, identity, state = capture_observation(broken)
        assert parsed is None and state == {'status': 'UNREADABLE', 'error_type': 'JSONDecodeError'}
        captured = {'observation': identity, 'observation_read': state,
                    'cleanup': {'status': 'UNCERTAIN'}}
        assert replay_observation_capture(broken, captured) is None
        # A later original-file write cannot turn an interrupted capture into
        # a passing observation or supply a missing cleanup proof.
        (broken / 'observation.json').write_bytes(b'{"status":"PASS"}')
        assert replay_observation_capture(broken, captured) is None
        reject('later-write-cannot-promote-partial-capture', lambda: replay_observation_capture(
            broken, {**captured, 'cleanup': {'status': 'PROVEN'}}))
    assert observed_source_unchanged(None) is False
    assert observed_source_unchanged({'status': 'FAIL', 'failure_source_unchanged': True}) is False
    assert summarize([], False)['groups'] == {}
    return {
        'schema': POLICY, 'status': 'PASS_MEASUREMENT_DIAGNOSTIC_GUARDS',
        'plan_observations_per_architecture': 60, 'measured_observations_per_condition': 4,
        'negative_guards': rejected, 'retention_guards': retention_guards,
        'truncated_observation_bytes_preserved_without_success_claim': True,
        'cleanup_unknown_blocks_continuation': True,
        'product_observations': 0, 'product_qualification_claimed': False, 'release_ready': False,
    }


def require_equal(actual, expected):
    assert actual == expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['preflight', 'scope', 'verify-assets', 'collect', 'replay'])
    parser.add_argument('--arch', choices=['x64', 'ARM64'])
    for name in ('assets', 'corpus', 'out', 'drive-root', 'report'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    for name in ('assets', 'corpus', 'out', 'drive_root', 'report'):
        value = getattr(args, name)
        if value is not None:
            setattr(args, name, value.resolve())
    if args.action == 'scope':
        result = scope()
    elif args.action == 'verify-assets':
        assert args.assets and args.arch
        result = verify_assets(args.assets, args.arch)
    elif args.action == 'preflight':
        result = preflight()
    elif args.action == 'collect':
        assert all((args.assets, args.corpus, args.out, args.drive_root, args.arch))
        result = collect(args.out, args.assets, args.corpus, args.arch, args.drive_root)
    else:
        assert all((args.assets, args.corpus, args.out, args.arch))
        result = replay(args.out, args.assets, args.corpus, args.arch)
    if args.report:
        batch.save(args.report, result)
    print(json.dumps(result))
    if args.action == 'collect' and result['status'] == 'PASS_BLOCKED_DIAGNOSTIC_EVIDENCE_REPLAY':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
