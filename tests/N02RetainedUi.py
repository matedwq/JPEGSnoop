#!/usr/bin/env python3
"""Exact ordinary UI evidence for retained, explicitly unselected products.

The existing ordinary UI producer and full-surface comparators remain unchanged.
Its historical --selection interface receives an input binding which explicitly
is not a runtime selection. Failed observations retain their actual captures;
they cannot become a UI, runtime or release pass merely because their bytes can
be read independently.
"""
from __future__ import annotations

import argparse
import copy
from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import tempfile
import time
import traceback

import N62Evidence as evidence
import P7OrdinaryProductUi as ordinary
import P7ProductBatch as batch
from P7ShellIconException import POLICY as SHELL_POLICY, verify_records

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = 'N62-RETAINED-UNSELECTED-ORDINARY-UI-1'
INPUT_STATUS = 'RETAINED_UNSELECTED_UI_INPUT'
COMPLETE = 'PASS_RETAINED_UNSELECTED_ORDINARY_UI'
BLOCKED = 'BLOCKED_RETAINED_UNSELECTED_ORDINARY_UI'
REPLAY_COMPLETE = 'PASS_RETAINED_UNSELECTED_ORDINARY_UI_REPLAY'
REPLAY_BLOCKED = 'BLOCKED_RETAINED_UI_CAPTURE_IDENTITIES_REPLAYED'
ARCHES = ('x64', 'ARM64')
PRODUCTS = ('ltcg', 'pgo')
VERSION = evidence.VERSION
PRODUCER_COMMIT = '8ba09e9c6951db70f2061725c38dda0dabf25e48'
PRODUCER_RUN = 51944090409
FUNCTIONAL_RUN = 51968605446
UI_COUNTS = {'scenarios': 18, 'states': 272, 'complete_pixel_pairs': 268,
             'dynamic_composite_pairs': 4}
EXCLUDED_UI_TREES = (('workspace',), ('build', 'original', 'source'),
                     ('build', 'original', 'objects'))
FLAGS = ('selected', 'selection_changed', 'runtime_qualified', 'release_ready')
HISTORICAL_ARM_SHELL = {
    'run_id': 51932986627,
    'workflow_commit': '3139552238dd22df55fc0a1bc7f83238e786c565',
    'qualification_commit': 'f699eb94926bea73873c94bffeaba0fbd0c8c8e1',
    'reference': 'https://github.com/matedwq/JPEGSnoop/actions/runs/51932986627',
    'status_preserved': 'FAILED_OPEN_REPEATABILITY_UNWAIVED',
    'policy_change_authorized_here': False,
    'current_products_have_different_identities': True,
}
PENDING = ['complete-valid-runtime-evidence', 'native-ownership-and-original-stop',
           'remaining-release-gates', 'owner-120-144-168-192-dpi']


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def identity(value):
    assert set(value) == {'bytes', 'sha256'}
    assert type(value['bytes']) is int and value['bytes'] > 0
    assert type(value['sha256']) is str and re.fullmatch(r'[0-9a-f]{64}', value['sha256'])
    return value


def no_selection(value):
    assert all(value[key] is False for key in FLAGS), 'UI coverage cannot select or qualify a release'


def validate_run(value, commit, current=True):
    assert set(value) == {'repository', 'run_id', 'run_attempt', 'commit'}
    assert value['repository'] == 'matedwq/JPEGSnoop' and value['commit'] == commit
    assert type(value['run_id']) is int and value['run_id'] > 0
    assert value['run_id'] not in (PRODUCER_RUN, FUNCTIONAL_RUN)
    assert type(value['run_attempt']) is int and value['run_attempt'] > 0
    if current and os.environ.get('GITHUB_ACTIONS') == 'true':
        assert value == evidence.run_identity(), 'different UI workflow run or attempt'


def input_value(binding, arch, product, commit, run):
    assert arch in ARCHES and product in PRODUCTS
    assert re.fullmatch(r'[0-9a-f]{40}', commit)
    validate_run(run, commit, current=False)
    return {
        'schema': SCHEMA, 'status': INPUT_STATUS, 'arch': arch, 'product': product,
        'version': VERSION, 'commit': commit, 'measurement_run': copy.deepcopy(run),
        'producer_commit': commit, 'producer_run': run['run_id'], 'producer_attempt': run['run_attempt'],
        'exe': identity(binding['binaries'][product]),
        'controller': identity(binding['controller']),
        'published_stable': identity(binding['binaries']['stable']),
        'ui_reference': {'kind': 'FROZEN_VERSION_ALIGNED_MFC_ORACLE', 'commit': ordinary.ui.PIN},
        'binding_purpose': 'Exact input identity for the existing ordinary UI interface; no candidate selection.',
        'legacy_interface_filename': 'candidate-selection.json',
        **{key: False for key in FLAGS},
    }


def verify_input(value, binding, arch, product, commit, run):
    no_selection(value)
    assert value == input_value(binding, arch, product, commit, run), 'changed unselected UI input binding'


def oracle_sources():
    return {name: batch.info(ROOT / name) for name in ordinary.SUPPORT}


def excluded(parts):
    return any(tuple(parts[:len(prefix)]) == prefix for prefix in EXCLUDED_UI_TREES)


def ui_inventory(folder):
    """Exactly the retained UI tree, excluding only declared transient trees."""
    result = {}
    if not folder.exists():
        return result
    assert folder.is_dir() and not folder.is_symlink()
    for path in sorted(folder.rglob('*')):
        relative = path.relative_to(folder)
        if excluded(relative.parts):
            continue
        assert not path.is_symlink(), ('unexpected UI evidence symlink', str(relative))
        if path.is_file():
            result[relative.as_posix()] = batch.info(path)
    return result


def completeness(inventory):
    """Counts describe captured files; they are never substitutes for the oracle."""
    wanted = [('original', mode) for mode in ordinary.ui.MODES]
    wanted += [('native', mode) for mode in ordinary.ui.MODES]
    reports = [role + '/' + mode + '/report.json' for role, mode in wanted]
    return {
        'expected_scenarios': 18, 'expected_product_reports': 36,
        'retained_product_report_paths': [name for name in reports if name in inventory],
        'retained_files': len(inventory),
        'comparison_retained': 'comparison.json' in inventory,
        'build_provenance_retained': 'build.json' in inventory,
        'retained_file_bytes': sum(row['bytes'] for row in inventory.values()),
        'scope': 'FILE_PRESENCE_ONLY_NOT_UI_ADMISSION',
    }


def immutable_desktop_capture(path):
    """Recognize only the existing producer's read-only raw desktop records."""
    if path.parent.name != 'records' or not re.fullmatch(r'p7-desktop-[0-9]{6}\.bin', path.name):
        return False
    with path.open('rb') as stream:
        header = stream.read(20)
    if len(header) != 20 or header[:8] != ordinary.MAGIC:
        return False
    width, height, flags = struct.unpack_from('<III', header, 8)
    return (0 < width <= 8192 and 0 < height <= 8192 and flags == ordinary.FLAGS
            and path.stat().st_size == 20 + width * height * 3)


@contextmanager
def isolated_view(folder, captured):
    """Let the unmodified comparator rewrite only disposable derived receipts.

Windows JSON can contain CRLF while Linux recomputation writes LF. Original
bytes remain untouched. Only known p7-desktop binary records, which all existing
comparators read and never write, may share inodes. Every other file is copied.
    """
    # Keep the temporary view outside the uploaded envelope and on the same
    # volume as the raw captures so ordinary hardlinks do not duplicate GiB.
    with tempfile.TemporaryDirectory(prefix='n02-ui-replay-', dir=folder.parent.parent) as temporary:
        view = Path(temporary) / 'view'
        view.mkdir()
        for name, expected in captured.items():
            relative = Path(name)
            assert not relative.is_absolute() and '..' not in relative.parts
            original, destination = folder / relative, view / relative
            assert original.is_file() and not original.is_symlink()
            destination.parent.mkdir(parents=True, exist_ok=True)
            if immutable_desktop_capture(original):
                try:
                    os.link(original, destination)
                    continue
                except OSError:
                    # A filesystem which cannot link may use a real copy only
                    # when the measured free space covers it and a reserve.
                    assert shutil.disk_usage(view).free >= expected['bytes'] + 512 * 1024**2
            shutil.copyfile(original, destination)
        try:
            yield view
        finally:
            assert ui_inventory(folder) == captured, 'UI replay changed original retained evidence'


def exact_ui(folder, binding, arch, product, captured):
    """Run the established full oracle; require its original complete counts."""
    original_comparison = batch.info(folder / 'comparison.json')
    original_result = load(folder / 'comparison.json')
    ordinary.configure()
    with isolated_view(folder, captured) as view:
        result = ordinary.ui.compare(view, arch)
        shell = load(view / 'shell-environment/verification.json')
        assert shell == load(folder / 'shell-environment/verification.json'), \
            'independent Shell environment comparison changed'
    assert result == original_result, 'independent ordinary UI comparison changed'
    assert batch.info(folder / 'comparison.json') == original_comparison
    assert result['status'] == 'PASS' and result['actual_dpi'] == 96
    assert result['counts'] == UI_COUNTS
    assert batch.info(folder / 'build/native/JPEGsnoop.exe') == binding['binaries'][product]
    assert batch.info(folder / 'build/NativeUiDesktopRunner.exe') == binding['controller']
    surfaces = ordinary.batch_composite.verify_summary(result)
    assert surfaces['whole_desktop_pairs_retained'] == 272
    assert surfaces['all_raw_capture_triples_retained'] is True
    assert surfaces['dynamic_composite_pairs'] == 4
    assert surfaces['dynamic_foreground_pixel_parity_claimed'] is False
    primary = result['owner_accepted_shell_icon_differences']
    preparation = shell['owner_accepted_shell_icon_differences']
    assert verify_records(primary, arch, 'primary') == surfaces['owner_accepted_shell_icon_pairs']
    assert shell['counts']['second_open_exact_pairs'] + verify_records(preparation, arch, 'preparation') == 12
    return {
        'status': 'PASS_EXACT_ORDINARY_UI_FOR_UNSELECTED_PRODUCT',
        'exe': binding['binaries'][product], 'controller': binding['controller'],
        'original': load(folder / 'build.json')['original']['exe'],
        'actual_dpi': 96, 'counts': result['counts'], 'surfaces': surfaces,
        'owner_shell_policy': SHELL_POLICY,
        'owner_shell_differences': {'primary': primary, 'preparation': preparation},
        'comparison': original_comparison,
    }


# The two products independently initialize an absent UpdateLastChk from
# local time. Reserve one calendar day for all eight phases before launching
# either product. Never delay a running phase or retry an observation.
DAY_RESERVE = 90 * 60


def local_time(seconds):
    return datetime.fromtimestamp(seconds).astimezone()


def reserve_local_day(clock=time.time, local=local_time, wait=time.sleep, timer=time.monotonic):
    start = timer()
    while True:
        now = clock()
        current, horizon = local(now), local(now + DAY_RESERVE)
        elapsed = timer() - start
        assert 0 <= elapsed < DAY_RESERVE + 60, 'local calendar admission timed out'
        if current.date() == horizon.date():
            return {'start': current.isoformat(), 'horizon': horizon.isoformat(), 'wait_seconds': elapsed}
        if elapsed < 1 and clock is time.time:
            print('Waiting for local midnight before any UI product starts', current.isoformat(), flush=True)
        wait(30)


def verify_profile_date(profile, day):
    def values(side):
        return [v for v in profile[side]['keys']['General']['values'] if v['name'] == 'UpdateLastChk']
    assert values('profile_before') == [], 'UpdateLastChk must start absent'
    assert values('profile_after') == [{'name': 'UpdateLastChk', 'type': 1, 'value': day}], 'wrong local date'


def verify_local_day(folder, receipt):
    start, horizon, finish = [datetime.fromisoformat(receipt[k]) for k in ('start', 'horizon', 'finish')]
    assert all(v.utcoffset() is not None for v in (start, horizon, finish))
    assert 0 <= receipt['wait_seconds'] < DAY_RESERVE + 60
    assert (horizon - start).total_seconds() == DAY_RESERVE
    assert start <= finish and start.date() == horizon.date() == finish.date(), 'UI crossed local midnight'
    for role in ('original', 'native'):
        for mode in ordinary.ui.MODES:
            verify_profile_date(load(folder / role / mode / 'report.json'), start.strftime('%Y%m%d'))


def collect(out, assets, verifier, arch, product):
    assert os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    assert os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    assert os.environ.get('VSCMD_ARG_TGT_ARCH', '').lower() == arch.lower()
    source, run, commit = evidence.scope(), evidence.run_identity(), evidence.revision()
    validate_run(run, commit)
    assert ordinary.version_of_source() == VERSION
    out.mkdir(parents=True, exist_ok=False)
    binding = evidence.bind(out, assets, arch, verifier)
    value = input_value(binding, arch, product, commit, run)
    batch.save(out / 'ui-input.json', value)
    report = {
        'schema': SCHEMA, 'status': 'RUNNING_UNSELECTED_UI', 'arch': arch, 'product': product,
        'commit': commit, 'run': run, 'source': source, 'binding': binding,
        'producer_commit': commit, 'producer_run': run['run_id'], 'producer_attempt': run['run_attempt'],
        'ui_input': batch.info(out / 'ui-input.json'), 'oracle_sources': oracle_sources(),
        'ui_reference': value['ui_reference'], 'counts_required': UI_COUNTS,
        'actual_dpi_required': 96, 'shell_policy': SHELL_POLICY,
        'historical_arm_shell': HISTORICAL_ARM_SHELL,
        'excluded_transient_trees': [list(row) for row in EXCLUDED_UI_TREES],
        'owner_dpi': {'status': 'PENDING_OWNER', 'required_dpi': [120, 144, 168, 192]},
        'required_followup': PENDING, 'ui_qualified': False,
        **{key: False for key in FLAGS},
    }
    batch.save(out / 'report.json', report)
    try:
        ordinary.configure()
        report['local_day'] = reserve_local_day()
        batch.save(out / 'report.json', report)
        result = ordinary.native(out / 'ui', arch, out / 'binding' / (product + '.exe'),
                                 out / 'binding/controller.exe', out / 'ui-input.json')
        report['local_day']['finish'] = local_time(time.time()).isoformat()
        verify_local_day(out / 'ui', report['local_day'])
        assert result['status'] == 'PASS' and result['counts'] == UI_COUNTS
        assert result['actual_dpi'] == 96
        report['status'] = COMPLETE
        report['ui_qualified'] = True
    except BaseException as error:
        report.update(status=BLOCKED, ui_qualified=False,
                      interrupted=isinstance(error, KeyboardInterrupt), error_type=type(error).__name__,
                      error=traceback.format_exc())
    finally:
        try:
            report['source_after'] = evidence.scope()
            assert report['source_after'] == source
            assert evidence.verify_binding(out, assets, arch, verifier) == binding
            report['binding_after_verified'] = True
        except BaseException:
            report.update(status=BLOCKED, ui_qualified=False, binding_after_verified=False,
                          evidence_error=traceback.format_exc())
        try:
            report['captured_ui_files'] = ui_inventory(out / 'ui')
            report['capture_completeness'] = completeness(report['captured_ui_files'])
        except BaseException:
            report.update(status=BLOCKED, ui_qualified=False, inventory_error=traceback.format_exc())
        batch.save(out / 'report.json', report)
    return replay(out, assets, verifier, arch, product)


def replay(out, assets, verifier, arch, product):
    binding = evidence.verify_binding(out, assets, arch, verifier)
    report = load(out / 'report.json')
    assert report['schema'] == SCHEMA and report['status'] in (COMPLETE, BLOCKED)
    assert report['arch'] == arch and report['product'] == product
    assert report['commit'] == evidence.revision()
    assert report['source'] == report['source_after'] == evidence.scope()
    validate_run(report['run'], report['commit'])
    assert report['binding'] == binding and report['binding_after_verified'] is True
    assert (report['producer_commit'], report['producer_run'], report['producer_attempt']) == (
        report['commit'], report['run']['run_id'], report['run']['run_attempt'])
    no_selection(report)
    assert report['oracle_sources'] == oracle_sources()
    assert report['counts_required'] == UI_COUNTS and report['actual_dpi_required'] == 96
    assert report['shell_policy'] == SHELL_POLICY and report['historical_arm_shell'] == HISTORICAL_ARM_SHELL
    assert report['excluded_transient_trees'] == [list(row) for row in EXCLUDED_UI_TREES]
    assert report['owner_dpi'] == {'status': 'PENDING_OWNER', 'required_dpi': [120, 144, 168, 192]}
    assert report['required_followup'] == PENDING
    path = out / 'ui-input.json'
    assert batch.info(path) == report['ui_input']
    value = load(path)
    verify_input(value, binding, arch, product, report['commit'], report['run'])
    assert report['ui_reference'] == value['ui_reference']
    legacy_input = out / 'ui/candidate-selection.json'
    if legacy_input.is_file():
        assert batch.info(legacy_input) == report['ui_input']
        verify_input(load(legacy_input), binding, arch, product, report['commit'], report['run'])
    captured = ui_inventory(out / 'ui')
    assert captured == report['captured_ui_files'], 'missing or changed actual UI capture bytes'
    assert report['capture_completeness'] == completeness(captured)
    ui = None
    complete = report['status'] == COMPLETE
    assert report['ui_qualified'] is complete
    if complete:
        assert legacy_input.is_file()
        assert not any(key in report for key in ('error', 'evidence_error', 'inventory_error'))
        ui = exact_ui(out / 'ui', binding, arch, product, captured)
        verify_local_day(out / 'ui', report['local_day'])
    else:
        assert report.get('error') or report.get('evidence_error') or report.get('inventory_error')
    return {
        'schema': SCHEMA, 'status': REPLAY_COMPLETE if complete else REPLAY_BLOCKED,
        'arch': arch, 'product': product, 'commit': report['commit'], 'run': report['run'],
        'producer_commit': report['commit'], 'producer_run': report['run']['run_id'], 'producer_attempt': report['run']['run_attempt'],
        'binding': binding, 'ui_input': report['ui_input'], 'report': batch.info(out / 'report.json'),
        'ui': ui, 'ui_qualified': complete, 'capture_completeness': report['capture_completeness'],
        'local_day': report.get('local_day'),
        'replay_scope': 'COMPLETE_UNCHANGED_ORDINARY_UI_ORACLE' if complete else
                        'RETAINED_FILE_IDENTITIES_ONLY_NO_EQUIVALENCE_CLAIM',
        'preserved_failure': None if complete else {
            'error_type': report.get('error_type'), 'error': report.get('error'),
            'interrupted': report.get('interrupted', False)},
        'historical_arm_shell': HISTORICAL_ARM_SHELL, 'owner_dpi': report['owner_dpi'],
        'required_followup': PENDING, 'replay_platform': sys.platform,
        **{key: False for key in FLAGS},
    }


def preflight():
    """Validate only the new binding/capture boundary; no product is executed."""
    binding = {'binaries': {role: {'bytes': 1024 + index, 'sha256': str(index + 1) * 64}
                           for index, role in enumerate(('stable', 'ltcg', 'pgo'))},
               'controller': {'bytes': 512, 'sha256': '4' * 64}}
    commit = '5' * 40
    run = {'repository': 'matedwq/JPEGSnoop', 'run_id': 1, 'run_attempt': 1, 'commit': commit}
    rejected = []

    def reject(label, operation):
        try:
            operation()
        except (AssertionError, KeyError, ValueError):
            rejected.append(label)
        else:
            raise AssertionError(('invalid UI binding or capture admitted', label))

    for arch in ARCHES:
        for product in PRODUCTS:
            good = input_value(binding, arch, product, commit, run)
            verify_input(good, binding, arch, product, commit, run)
    good = input_value(binding, 'ARM64', 'pgo', commit, run)
    for field in FLAGS:
        altered = copy.deepcopy(good); altered[field] = True
        reject('no-' + field + '-claim', lambda altered=altered:
               verify_input(altered, binding, 'ARM64', 'pgo', commit, run))
    for field, changed in (('status', 'SELECTED_PENDING_FINAL_QUALIFICATION'),
                           ('arch', 'x64'), ('product', 'ltcg'),
                           ('commit', '6' * 40), ('producer_run', FUNCTIONAL_RUN),
                           ('exe', binding['binaries']['ltcg']),
                           ('measurement_run', {**run, 'run_attempt': 2})):
        altered = copy.deepcopy(good); altered[field] = changed
        reject('foreign-' + field, lambda altered=altered:
               verify_input(altered, binding, 'ARM64', 'pgo', commit, run))
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        keep = ('native/document/report.json', 'native/document/capture.raw',
                'original/shell-control-a/preparation/raw.bin', 'build.json',
                'build/original/version-only-source.tar', 'build/original/product/JPEGsnoop.exe',
                'build/NativeUiDesktopRunner.exe', 'comparison.json')
        discard = ('workspace/output.bin', 'build/original/source/snoop.cpp',
                   'build/original/objects/snoop.obj')
        for name in keep + discard:
            path = folder / name; path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())
        captured = ui_inventory(folder)
        assert set(captured) == set(keep)
        assert completeness(captured)['scope'] == 'FILE_PRESENCE_ONLY_NOT_UI_ADMISSION'
        assert completeness(captured)['retained_product_report_paths'] == ['native/document/report.json']
        path = folder / 'native/document/capture.raw'
        path.write_bytes(b'changed capture')
        reject('changed-actual-capture', lambda: require_equal(ui_inventory(folder), captured))
        path.unlink()
        reject('missing-actual-capture', lambda: require_equal(ui_inventory(folder), captured))
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary) / 'original'; folder.mkdir()
        comparison = folder / 'comparison.json'
        semantic = {'fixture': 'synthetic newline isolation', 'values': [1, 2, 3]}
        unix_json = json.dumps(semantic, indent=2) + '\n'
        original_raw = unix_json.replace('\n', '\r\n').encode()
        comparison.write_bytes(original_raw)
        raw = folder / 'native/document/records/p7-desktop-000001.bin'
        raw.parent.mkdir(parents=True)
        raw.write_bytes(ordinary.MAGIC + struct.pack('<III', 2, 1, ordinary.FLAGS) + b'abcdef')
        assert immutable_desktop_capture(raw)
        unrelated = folder / 'native/document/output.bin'
        unrelated.write_bytes(raw.read_bytes())
        assert not immutable_desktop_capture(unrelated)
        captured = ui_inventory(folder)
        with isolated_view(folder, captured) as view:
            assert (view / 'comparison.json').read_bytes() == original_raw
            assert not os.path.samefile(comparison, view / 'comparison.json')
            assert not os.path.samefile(unrelated, view / 'native/document/output.bin')
            # Simulate the unchanged comparator's Linux serialization without
            # altering or normalizing any byte of the original Windows receipt.
            (view / 'comparison.json').write_bytes(unix_json.encode())
            assert load(view / 'comparison.json') == load(comparison) == semantic
            assert (view / 'comparison.json').read_bytes() != original_raw
        assert comparison.read_bytes() == original_raw and ui_inventory(folder) == captured
    # Exercise the local date boundary without changing the host clock.
    midnight = datetime.fromisoformat('2026-12-27T00:00:00-08:00')
    stamp = midnight.timestamp()
    elapsed = 0
    def wait(seconds):
        nonlocal elapsed
        elapsed += seconds
    def simulate(start):
        return reserve_local_day(lambda: stamp + start + elapsed,
                                 lambda t: datetime.fromtimestamp(t, midnight.tzinfo),
                                 wait, lambda: elapsed)
    assert simulate(-DAY_RESERVE - 1)['wait_seconds'] == 0
    day = simulate(-60)
    assert day['wait_seconds'] == 60 and day['start'] == midnight.isoformat()
    day['finish'] = day['horizon']
    profile = {'profile_before': {'keys': {'General': {'values': []}}},
               'profile_after': {'keys': {'General': {'values': [
                   {'name': 'UpdateLastChk', 'type': 1, 'value': '20261227'}]}}}}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for role in ('original', 'native'):
            for mode in ordinary.ui.MODES:
                batch.save(root / role / mode / 'report.json', profile)
        verify_local_day(root, day)
        reject('crossed-midnight', lambda: verify_local_day(root, {**day, 'finish': '2026-12-28T00:00:00-08:00'}))
        reject('unreserved-day', lambda: verify_local_day(root, {**day, 'horizon': day['start']}))
        prior = copy.deepcopy(profile)
        prior['profile_after']['keys']['General']['values'][0]['value'] = '20261226'
        batch.save(root / 'original/file-drop/report.json', prior)
        reject('different-real-date', lambda: verify_local_day(root, day))
        batch.save(root / 'native/file-drop/report.json', prior)
        reject('both-wrong-date', lambda: verify_local_day(root, day))
        seeded = {**profile, 'profile_before': profile['profile_after']}
        reject('preseeded-update-date', lambda: verify_profile_date(seeded, '20261227'))
    assert sum(len(values) for values in ordinary.FINAL_PHASES.values()) == 18
    assert ordinary.ui.PHASES == ordinary.FINAL_PHASES
    return {
        'schema': SCHEMA, 'status': 'PASS_RETAINED_UI_BINDING_AND_CAPTURE_PREFLIGHT',
        'input_combinations': 4, 'expected_rejections': rejected,
        'capture_inventory_exclusions_verified': True,
        'windows_crlf_receipts_preserved_during_linux_recomputation': True,
        'ordinary_ui_oracle_changed': False, 'product_executions': 0,
        'ui_qualified': False, **{key: False for key in FLAGS},
    }


def require_equal(actual, expected):
    assert actual == expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('collect', 'replay', 'preflight'))
    parser.add_argument('--arch', choices=ARCHES)
    parser.add_argument('--product', choices=PRODUCTS)
    for name in ('assets', 'verifier', 'out', 'report'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    for name in ('assets', 'verifier', 'out', 'report'):
        value = getattr(args, name)
        if value is not None:
            setattr(args, name, value.resolve())
    if args.action == 'preflight':
        result = preflight()
    else:
        assert all((args.assets, args.verifier, args.out, args.arch, args.product))
        operation = collect if args.action == 'collect' else replay
        result = operation(args.out, args.assets, args.verifier, args.arch, args.product)
    if args.report:
        batch.save(args.report, result)
    print(json.dumps(result), flush=True)
    if result['status'] == REPLAY_BLOCKED:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
