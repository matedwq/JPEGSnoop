#!/usr/bin/env python3
"""Portable negative controls for the P7 ordinary UI evidence adapter.

This runs no Windows application and makes no UI qualification claim. It
checks the exact frozen version patch, retained PE version resources, and the
separate external-desktop wire format before spending a native runner.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import traceback


def info(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def version_values(raw):
    """Return string value byte spans from a bounded VS_VERSIONINFO tree."""
    values = {}
    def align(n): return (n + 3) & ~3
    def visit(at, ceiling):
        assert at + 6 <= ceiling <= len(raw)
        size, count, kind = struct.unpack_from('<HHH', raw, at)
        assert size >= 8 and at + size <= ceiling and kind in (0, 1)
        end, key_end = at + size, at + 6
        while key_end + 2 <= end and raw[key_end:key_end + 2] != b'\0\0': key_end += 2
        assert key_end + 2 <= end
        key = raw[at + 6:key_end].decode('utf-16-le')
        value_at = align(key_end + 2)
        value_size = count * 2 if kind == 1 else count
        assert value_at + value_size <= end
        if key in ('FileVersion', 'ProductVersion'):
            assert kind == 1 and count > 1 and key not in values
            values[key] = (value_at, value_size, raw[value_at:value_at + value_size])
        child = align(value_at + value_size)
        while child < end:
            if end - child < 6:
                assert not any(raw[child:end]); break
            child_size = visit(child, end)
            child = align(child + child_size)
        return size
    visit(0, len(raw))
    assert set(values) == {'FileVersion', 'ProductVersion'}
    return values


def run(args):
    root = args.driver_root.resolve()
    path = root / 'tests/P7OrdinaryProductUi.py'
    assert path.is_file()
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location('p7_ordinary_preflight_driver', path)
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    support = {name: info((root / name).read_bytes()) for name in driver.SUPPORT}
    result = {'status': 'RUNNING', 'scope': 'PORTABLE_DRIVER_NEGATIVE_CONTROLS_ONLY',
              'driver_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
              'driver_support': support, 'windows_execution': False, 'cases': {}, 'references': []}
    def check(name, function):
        try:
            function()
            result['cases'][name] = {'status': 'PASS'}
        except Exception:
            result['cases'][name] = {'status': 'FAIL', 'error': traceback.format_exc()}
    def rejects(function):
        try: function()
        except AssertionError: return
        raise AssertionError('The malformed evidence was accepted')

    frozen = {name: subprocess.check_output(['git', 'show', driver.ui.PIN + ':' + name], cwd=root)
              for name in ('source/snoop.h', 'source/JPEGsnoop.rc')}
    result['frozen_source_pin'] = driver.ui.PIN
    result['frozen_source_bytes'] = {name: info(raw) for name, raw in frozen.items()}
    result['current_source_version'] = driver.version_of_source()
    version = result['current_source_version']
    if version == '1.8.6.8': version = '1.8.6.9'
    result['patch_target_version'] = version
    def write_sources(folder):
        for name, raw in frozen.items():
            target = folder / name; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(raw)
    with tempfile.TemporaryDirectory(prefix='jpegsnoop-p7-preflight-') as temporary:
        temporary = Path(temporary)
        def version_patch():
            folder = temporary / 'version-patch'; write_sources(folder)
            patch = driver.patch_version(folder, version)
            assert set(patch) == set(frozen)
            for name, before in frozen.items():
                raw = (folder / name).read_bytes()
                if name.endswith('snoop.h'):
                    expected = before.replace(b'#define VERSION_STR _T("1.8.6.8")',
                        ('#define VERSION_STR _T("' + version + '")').encode())
                else:
                    expected = before.replace(b'1,8,6,8', version.replace('.', ',').encode()).replace(b'1.8.6.8', version.encode())
                assert raw == expected and patch[name]['before'] == info(before) and patch[name]['after'] == info(raw)
        check('exact-frozen-version-only-patch', version_patch)
        for name, token in (('source/snoop.h', b'#define VERSION_STR _T("1.8.6.8")'),
                            ('source/JPEGsnoop.rc', b'1.8.6.8')):
            def unexpected_occurrence(name=name, token=token):
                folder = temporary / ('unexpected-' + Path(name).name); write_sources(folder)
                (folder / name).write_bytes(frozen[name] + b'\n' + token + b'\n')
                rejects(lambda: driver.patch_version(folder, version))
            check('reject-extra-version-occurrence-' + Path(name).name, unexpected_occurrence)

        from P121UiResourceBaseline import pe_resources
        for index, supplied in enumerate(args.reference_exe):
            exe = supplied.resolve(); before = exe.read_bytes()
            versions = [raw for keys, raw, _ in pe_resources(before) if keys[0] == 16]
            assert len(versions) == 1
            raw = versions[0]
            assert before.count(raw) == 1
            offset = before.index(raw)
            pe = struct.unpack_from('<I', before, 60)[0]
            assert before[:2] == b'MZ' and before[pe:pe + 4] == b'PE\0\0'
            machine = struct.unpack_from('<H', before, pe + 4)[0]
            assert machine in (0x8664, 0xaa64)
            result['references'].append({'path': str(exe), 'exe': info(before), 'machine': machine,
                                         'version_resource': info(raw), 'expected_version': '1.8.6.8'})
            prefix = f'retained-reference-{index}-'
            check(prefix + 'original-version', lambda: driver.verify_version(exe, '1.8.6.8'))
            check(prefix + 'reject-wrong-version', lambda: rejects(lambda: driver.verify_version(exe, version)))
            values = version_values(raw)
            for key, (at, size, text) in values.items():
                assert text == '1.8.6.8\0'.encode('utf-16-le')
                changed = bytearray(before)
                changed[offset + at:offset + at + size] = '1.8.6.9\0'.encode('utf-16-le')
                target = temporary / f'reference-{index}-wrong-{key}.exe'; target.write_bytes(changed)
                check(prefix + 'reject-wrong-' + key,
                      lambda target=target: rejects(lambda: driver.verify_version(target, '1.8.6.8')))
            signature = struct.pack('<I', 0xfeef04bd)
            assert raw.count(signature) == 1
            at = offset + raw.index(signature) + 8
            changed = bytearray(before); changed[at] ^= 1
            target = temporary / f'reference-{index}-wrong-fixed.exe'; target.write_bytes(changed)
            check(prefix + 'reject-wrong-fixed-version',
                  lambda target=target: rejects(lambda: driver.verify_version(target, '1.8.6.8')))
            assert exe.read_bytes() == before

    width, height = 9, 7
    raw = driver.MAGIC + struct.pack('<III', width, height, driver.FLAGS) + bytes(range(189))
    state = {'desktop_surface': {'method': 'BitBlt whole active owned desktop',
             'origin': [-4, -3], 'extent': [width, height]},
             'window': {'rect': [-3, -2, 4, 3], 'style': 0}}
    check('external-wire-and-negative-origin-surface', lambda: (driver.decode(raw), driver.verify_surface(raw, state)))
    malformed = {
        'truncated-header': raw[:19], 'wrong-magic': b'P41RGB01' + raw[8:],
        'wrong-flags': raw[:16] + struct.pack('<I', 7) + raw[20:],
        'truncated-raster': raw[:-1], 'extra-byte': raw + b'\0',
        'zero-width': raw[:8] + struct.pack('<I', 0) + raw[12:],
        'over-width': raw[:8] + struct.pack('<I', 8193) + raw[12:],
        'zero-height': raw[:12] + struct.pack('<I', 0) + raw[16:],
        'over-height': raw[:12] + struct.pack('<I', 8193) + raw[16:],
    }
    for name, value in malformed.items():
        check('reject-' + name, lambda value=value: rejects(lambda: driver.decode(value)))
    for name, change in (
        ('wrong-surface-extent', {'desktop_surface': {**state['desktop_surface'], 'extent': [8, 7]}}),
        ('off-surface-visible-window', {'window': {'rect': [0, 0, 20, 20], 'style': 0}}),
        ('reversed-visible-window', {'window': {'rect': [2, 2, 1, 1], 'style': 0}})):
        check('reject-' + name, lambda change=change: rejects(lambda: driver.verify_surface(raw, {**state, **change})))
    check('declared-minimized-off-surface-record', lambda: driver.verify_surface(raw,
          {**state, 'window': {'rect': [-32000, -32000, -31800, -31900], 'style': 0x20000000}}))
    result['source_unchanged'] = support == {name: info((root / name).read_bytes()) for name in driver.SUPPORT}
    result['status'] = 'PASS_PORTABLE_DRIVER_PREFLIGHT' if result['source_unchanged'] and all(
        row['status'] == 'PASS' for row in result['cases'].values()) else 'FAIL'
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, ensure_ascii=True, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'cases': len(result['cases']),
        'failed': [name for name, row in result['cases'].items() if row['status'] != 'PASS']}))
    return 0 if result['status'] == 'PASS_PORTABLE_DRIVER_PREFLIGHT' else 1


def run_caret(args):
    """Synthetic metadata only; no registry, PE, Git-history or product access."""
    import copy
    import os
    from types import SimpleNamespace
    from unittest.mock import patch

    root = args.driver_root.resolve()
    path = root / 'tests/P7OrdinaryProductUi.py'
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location('p7_ordinary_caret_preflight_driver', path)
    driver = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = driver
    spec.loader.exec_module(driver)
    source_paths = {name: root / name for name in driver.SUPPORT}
    source_paths['tests/P7OrdinaryProductUiPreflight.py'] = Path(__file__).resolve()
    before = {name: info(source.read_bytes()) for name, source in source_paths.items()}
    result = {'status': 'RUNNING', 'scope': 'SYNTHETIC_CARET_COHORT_METADATA_ONLY',
              'source_before': before, 'cases': {}, 'win32_calls': 0, 'registry_accesses': 0,
              'product_executions': 0, 'runner_launches': 0, 'compiler_executions': 0,
              'release_qualification': False, 'windows_execution': False,
              'proof_scope': 'Actual Python adapter/receipt/getter verifiers with synthetic metadata; no actual drain proof'}
    def check(name, function):
        try:
            function()
            result['cases'][name] = {'status': 'PASS'}
        except Exception:
            result['cases'][name] = {'status': 'FAIL', 'error': traceback.format_exc()}
    def rejects(function):
        try: function()
        except AssertionError: return
        raise AssertionError('The malformed synthetic caret evidence was accepted')
    def save(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value) + '\n', encoding='utf-8')
    def load(path):
        return json.loads(path.read_bytes())
    def desktop_write(folder, phase, values):
        path = folder / ('desktop-' + phase + '.jsonl')
        path.write_text(''.join(json.dumps({key: value}) + '\n' for key, value in values.items()), encoding='utf-8')
        return driver.ui.info(path)
    def desktop_values(folder, phase):
        values = {}
        for line in (folder / ('desktop-' + phase + '.jsonl')).read_text().splitlines():
            values.update(json.loads(line))
        return values
    phases = driver.FINAL_PHASES
    sid = 'S-1-5-21-123'
    def fixture(folder, count=8):
        folder.mkdir()
        save(folder / 'build.json', {'arch': 'x64', 'candidate_commit': '1' * 40})
        rows = []
        for index, (phase, modes) in enumerate(list(phases.items())[:count]):
            identity = {'pid': 1000 + index, 'creation_filetime': 100000000 + index}
            name = 'JPEGsnoopNativeUi_' + str(identity['pid']) + '_' + str(100 + index)
            values = {'input_before': 'Default', 'created': name, 'input_active': name,
                      'observer_exit': '0', 'owned_processes_remaining': '0',
                      'owned_cleanup_processes_remaining': '0', 'owned_cleanup_error': '0',
                      'owned_cleanup_terminated': '0', 'input_restored': 'Default', 'cleanup_error': '0'}
            rows.append({'phase': phase, 'status': 'PASS', 'joined': True, 'launch_attempted': True,
                         'runner_identity': identity, 'runner_return_code': 0,
                         'runner_dead': {'identity': copy.deepcopy(identity), 'wait': 'WAIT_OBJECT_0', 'exit_code': 0},
                         'desktop': desktop_write(folder, phase, values)})
            environment = {'arch': 'x64', 'expected_dpi': 96, 'phase': phase, 'modes': list(modes),
                           'caret_before': driver.caret_environment.INFINITE,
                           'caret_requested': driver.caret_environment.INFINITE,
                           'caret_during': driver.caret_environment.INFINITE,
                           'caret_end': driver.caret_environment.INFINITE,
                           'caret_restored_value': driver.caret_environment.INFINITE,
                           'caret_set_succeeded': True, 'caret_restored': True,
                           'cursor_restored': True, 'failures': []}
            save(folder / ('environment-' + phase + '.json'), environment)
        return rows
    def shell(rows, safe=True):
        return SimpleNamespace(safe=safe, registry=SimpleNamespace(sid=sid),
            report={'phases': list(phases), 'phase_results': rows, 'sid': sid})
    def gate(folder, rows, safe=True):
        return driver.CaretCohortGate(shell(rows, safe), folder, phases)
    def observed(mode, pids=None):
        expected = [('frame-at-test-viewport', True)]
        if mode == 'first-run-decline':
            expected = [('license-initial', False)]
        elif mode == 'first-run-accept':
            expected = [('license-initial', False), ('frame-at-test-viewport', True),
                        ('accepted-profile-relaunch', True)]
        if pids is None:
            pids = [71, 71, 72] if mode == 'first-run-accept' else [71]
        report = {'mode': mode, 'external_capture_environment': [], 'states': {},
                  'desktop_capture_scenes': {}, 'external_environment_preparation': []}
        for index, ((name, pane), pid) in enumerate(zip(expected, pids)):
            klass = 'SyntheticFrame' if pane else '#32770'
            report['external_environment_preparation'].append({
                'pid': pid, 'window_class': klass, 'phase': 'ordinary_initial_focus_only',
                'ordinary_pane_cycle': pane, 'focus_preserved': True,
                'caret_before': driver.caret_environment.INFINITE,
                'caret_after': driver.caret_environment.INFINITE})
            samples = []
            for sample in range(3):
                sequence = index * 3 + sample
                samples.append({'file': f'records/p7-desktop-{sequence:06d}.bin'})
                report['desktop_capture_scenes'][str(sequence)] = {
                    'before': {'process_pid': pid}, 'after': {'process_pid': pid}}
                report['external_capture_environment'].append({
                    'sequence': sequence, 'pid': pid, 'caret_before': driver.caret_environment.INFINITE,
                    'caret_after': driver.caret_environment.INFINITE,
                    'set_succeeded': True, 'focus_preserved': True})
            report['states'][name] = {'state': {'window': {'class': klass}}, 'samples': samples}
        return report

    with tempfile.TemporaryDirectory(prefix='synthetic-p7-caret-cohort-') as temporary:
        temporary = Path(temporary)
        good = temporary / 'complete'
        rows = fixture(good)
        events = []
        class MemoryCaret:
            snapshot = driver.caret_environment.Win32.snapshot
            def __init__(self):
                self.value, self.interval, self.calls = {'present': False}, 530, []
            def read_value(self):
                return copy.deepcopy(self.value)
            def runtime(self):
                return self.interval
            def write_value(self, value):
                self.calls.append(('raw', copy.deepcopy(value)))
                self.value = copy.deepcopy(value)
            def set_runtime(self, value):
                self.calls.append(('runtime', value))
                self.interval = value
                return {'requested': value, 'set_succeeded': True,
                        'last_error_on_failure': None, 'readback': value}
        memory = MemoryCaret()
        class SyntheticShell:
            def __init__(self):
                self.safe, self.registry = True, SimpleNamespace(sid=sid)
                self.report = {'phases': list(phases), 'phase_results': [], 'sid': sid,
                               'owner_pid': os.getpid(), 'status': 'RUNNING',
                               'host_restored': False, 'current_phase': None}
            def __enter__(self):
                events.append('shell-enter')
                return self
            def run_phase(self, phase, command, log, desktop):
                index = len(self.report['phase_results'])
                assert phase == list(phases)[index]
                assert command[2] == '600' and command[3] == '--' and command[6] == '--observe-pair'
                assert command[-2:] == ['--phase', phase]
                assert desktop == good / ('desktop-' + phase + '.jsonl')
                self.report['phase_results'].append(copy.deepcopy(rows[index]))
                self.report['current_phase'] = phase
                events.append(phase)
            def __exit__(self, kind, value, tb):
                assert memory.value == {'present': False} and memory.interval == 530
                self.report.update(status='PASS' if kind is None else 'FAIL',
                                   host_restored=True, current_phase=None)
                save(good / 'shell-environment/owner.json', self.report)
                events.append('shell-exit')
                return False
        def complete_owner():
            assert driver.caret_environment.KEY == r'Control Panel\Desktop'
            assert driver.caret_environment.VALUE == 'CursorBlinkRate'
            synthetic = SyntheticShell()
            with patch.object(driver.shell_environment, 'ShellEnvironmentOwner', return_value=synthetic), \
                 patch.object(driver.caret_environment, 'Win32', return_value=memory), \
                 patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process launch')):
                driver.run_phases(good, 'x64', Path('synthetic-original.exe'),
                                  Path('synthetic-native.exe'), Path('synthetic-runner.exe'))
            assert events == ['shell-enter', *phases, 'shell-exit']
            assert memory.calls == [('raw', driver.caret_environment.TARGET),
                                    ('runtime', driver.caret_environment.INFINITE),
                                    ('runtime', 530), ('raw', {'present': False})]
            receipt = driver.verify_caret_cohort(good, 'x64')
            assert [row['name'] for row in receipt['boundaries']] == ['before-phase', 'after-phase']
            assert receipt['status'] == 'RESTORED'
        check('single-owner-eight-phase-nesting-and-exact-restoration', complete_owner)
        def empty_prefix():
            empty = temporary / 'empty'
            empty.mkdir()
            value = gate(empty, [])
            assert value.sid == sid and value.safe and value.proof() == {'state': 'NO_LAUNCH_ATTEMPTED'}
        check('empty-prefix-before-any-launch', empty_prefix)
        def no_attempt(marker):
            folder = temporary / ('no-attempt-' + str(marker))
            prefix = fixture(folder, 1)
            row = {'phase': list(phases)[1], 'status': 'FAIL', 'joined': False, 'launch_attempted': False}
            if marker:
                row['unproved_launch'] = False
            first = gate(folder, prefix).proof()
            prefix.append(row)
            assert gate(folder, prefix).safe and gate(folder, prefix).proof() == first
            rejects(lambda: driver.caret_phase_proofs(folder, prefix, phases, complete=True))
        check('pre-try-save-failure-is-known-no-launch', lambda: no_attempt(False))
        check('log-open-failure-is-known-no-launch', lambda: no_attempt(True))
        def unknown_attempt():
            folder = temporary / 'unknown-attempt'
            prefix = fixture(folder, 1)
            prefix.append({'phase': list(phases)[1], 'status': 'FAIL', 'joined': False,
                           'launch_attempted': True, 'unproved_launch': True})
            rejects(lambda: gate(folder, prefix).proof())
        check('reject-attempted-unproved-launch-after-drained-prefix', unknown_attempt)
        def unsafe():
            value = gate(good, rows, False)
            assert value.safe is False
            rejects(value.proof)
        check('current-unsafe-shell-blocks-earlier-proof', unsafe)
        def wrong_sid():
            value = shell(rows)
            value.registry.sid = 'S-1-5-21-999'
            rejects(lambda: driver.CaretCohortGate(value, good, phases))
        check('reject-detached-owner-sid', wrong_sid)
        def wrong_creation():
            changed = copy.deepcopy(rows)
            changed[-1]['runner_identity']['creation_filetime'] += 1
            rejects(lambda: driver.caret_phase_proofs(good, changed, phases, complete=True))
        check('reject-held-identity-dead-receipt-mismatch', wrong_creation)
        def stale_desktop():
            changed = copy.deepcopy(rows)
            changed[-1]['desktop'] = copy.deepcopy(changed[0]['desktop'])
            rejects(lambda: driver.caret_phase_proofs(good, changed, phases, complete=True))
        check('reject-earlier-desktop-identity-for-later-phase', stale_desktop)
        def duplicate_runner():
            folder = temporary / 'duplicate-runner'
            changed = fixture(folder, 2)
            changed[1].update(runner_identity=copy.deepcopy(changed[0]['runner_identity']),
                              runner_dead=copy.deepcopy(changed[0]['runner_dead']))
            changed[1]['desktop'] = desktop_write(folder, changed[1]['phase'],
                                                  desktop_values(folder, changed[0]['phase']))
            rejects(lambda: driver.caret_phase_proofs(folder, changed, phases))
        check('reject-reused-runner-desktop-proof', duplicate_runner)
        def descendants():
            folder = temporary / 'descendants'
            changed = fixture(folder, 1)
            values = desktop_values(folder, changed[0]['phase'])
            values['owned_cleanup_processes_remaining'] = '1'
            changed[0]['desktop'] = desktop_write(folder, changed[0]['phase'], values)
            rejects(lambda: gate(folder, changed).proof())
        check('reject-actual-retained-nonzero-descendants', descendants)
        check('reject-incomplete-cohort', lambda: rejects(
            lambda: driver.caret_phase_proofs(good, rows[:-1], phases, complete=True)))
        check('reject-reordered-phase-prefix', lambda: rejects(
            lambda: driver.caret_phase_proofs(good, rows[1:2] + rows[:1] + rows[2:], phases, complete=True)))
        def drained_failure():
            folder = temporary / 'drained-failure'
            changed = fixture(folder, 2)
            changed[-1].update(status='FAIL', runner_return_code=1, error='synthetic phase failure')
            changed[-1]['runner_dead']['exit_code'] = 1
            values = desktop_values(folder, changed[-1]['phase'])
            values['observer_exit'] = '1'
            changed[-1]['desktop'] = desktop_write(folder, changed[-1]['phase'], values)
            assert gate(folder, changed).safe and gate(folder, changed).proof()['runner_return_code'] == 1
            rejects(lambda: driver.caret_phase_proofs(folder, changed, phases, complete=True))
        check('failed-terminal-drain-permits-cleanup-only', drained_failure)
        def all_initial():
            assert len(driver.ui.MODES) == 18
            for mode in driver.ui.MODES:
                driver.verify_caret_observations(observed(mode))
        check('all-eighteen-mode-initial-getter-topologies', all_initial)
        def initial_reset():
            report = observed('document')
            report['external_environment_preparation'][0]['caret_before'] = 530
            rejects(lambda: driver.verify_caret_observations(report))
        check('reject-initial-pre-pane-reset', initial_reset)
        def capture_reset():
            report = observed('document')
            report['external_capture_environment'][0]['caret_before'] = 530
            rejects(lambda: driver.verify_caret_observations(report))
        check('reject-pre-set-capture-reset', capture_reset)
        check('reject-accepted-relaunch-same-process', lambda: rejects(
            lambda: driver.verify_caret_observations(observed('first-run-accept', [71, 71, 71]))))
        check('reject-split-license-and-first-frame-processes', lambda: rejects(
            lambda: driver.verify_caret_observations(observed('first-run-accept', [71, 72, 73]))))
        def preparation(extra=False):
            report = observed('document')
            report.update(mode='process-shell-preparation', kind='FIXED_PROCESS_SHELL_PREPARATION')
            if not extra:
                del report['external_environment_preparation']
            return report
        check('nested-shell-probe-without-invented-initial-launch', lambda:
              driver.verify_caret_observations(preparation()))
        check('reject-nested-shell-invented-initial-preparation', lambda: rejects(
            lambda: driver.verify_caret_observations(preparation(True))))
        def copied(name):
            folder = temporary / name
            import shutil
            shutil.copytree(good, folder)
            return folder
        def end_reset():
            folder = copied('end-reset')
            path = folder / ('environment-' + list(phases)[-1] + '.json')
            environment = load(path); environment['caret_end'] = 530; save(path, environment)
            rejects(lambda: driver.verify_caret_cohort(folder, 'x64'))
        check('reject-inner-end-reset-before-restoration', end_reset)
        def owner_mutation(name, mutate):
            folder = copied(name)
            path = folder / 'caret-environment/owner.json'
            receipt = load(path); mutate(receipt); save(path, receipt)
            rejects(lambda: driver.verify_caret_cohort(folder, 'x64'))
        check('reject-false-owner-restoration', lambda: owner_mutation(
            'false-restoration', lambda row: row['cleanup'].update(restored=False)))
        check('reject-detached-final-drain-receipt', lambda: owner_mutation(
            'detached-drain', lambda row: row['cleanup'].update(
                proof=driver.caret_phase_proofs(good, rows, phases, complete=True)[0]['proof'])))
        def inner_failure():
            folder = copied('inner-failure')
            path = folder / ('environment-' + list(phases)[-1] + '.json')
            environment = load(path); environment['failures'] = [{'error': 'synthetic retained failure'}]
            save(path, environment)
            rejects(lambda: driver.verify_caret_cohort(folder, 'x64'))
        check('reject-retained-inner-role-failure', inner_failure)

    result['source_after'] = {name: info(source.read_bytes()) for name, source in source_paths.items()}
    result['source_unchanged'] = result['source_after'] == before
    result['count'] = len(result['cases'])
    assert result['count'] == 25
    result['status'] = 'PASS_PORTABLE_CARET_COHORT_PREFLIGHT' if result['source_unchanged'] and all(
        row['status'] == 'PASS' for row in result['cases'].values()) else 'FAIL'
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, ensure_ascii=True, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'cases': result['count'],
                     'failed': [name for name, row in result['cases'].items() if row['status'] != 'PASS']}))
    return 0 if result['status'] == 'PASS_PORTABLE_CARET_COHORT_PREFLIGHT' else 1



if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--driver-root', type=Path, default=Path(__file__).resolve().parents[1])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--reference-exe', type=Path, nargs='+')
    mode.add_argument('--caret-cohort-only', action='store_true')
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(run_caret(args) if args.caret_cohort_only else run(args))
