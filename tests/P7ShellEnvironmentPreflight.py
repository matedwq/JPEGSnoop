#!/usr/bin/env python3
"""Portable negative controls for the fixture protocol, not a Windows verdict."""
from __future__ import annotations
import argparse
import copy
import ctypes
import json
from pathlib import Path

import P7ShellEnvironment as shell


def tree(values=(), children=(), exists=True, root=shell.COMMON):
    return {'root': root, 'view': 'native64', 'exists': exists,
            'keys': ([{'path': '', 'values': sorted(values, key=lambda value: value['name'])}, *children] if exists else [])}


def value(name, kind, raw): return {'name': name, 'type': kind, 'hex': raw.hex()}


class MemoryRegistry(shell.Registry):
    """Exercise the real reconciliation/restore body with observable writes."""
    def __init__(self, initial, fail_at=None, discard_sets=False):
        self.trees = {shell.COMMON: copy.deepcopy(initial), **{root: tree(exists=False, root=root) for root in shell.VIEWS}}
        self.sid, self.hive, self.writes = 'S-1-5-21-42', None, []
        self.fail_at, self.discard_sets = fail_at, discard_sets

    def tree(self, root): return copy.deepcopy(self.trees[root])

    def row(self, path):
        return next(row for row in self.trees[shell.COMMON]['keys'] if row['path'] == path)

    def handle(self, root, relative='', access=0x20019):
        assert root == shell.COMMON and access == 2
        self.row(relative)
        return relative

    def close_key(self, handle): return 0

    def write(self, operation):
        self.writes.append(operation)
        return len(self.writes) != self.fail_at

    def delete_key(self, hive, path, view, reserved):
        assert hive is None and view == 0x100 and reserved == 0
        assert path == shell.COMMON or path.startswith(shell.COMMON + '\\')
        relative = path[len(shell.COMMON):].lstrip('\\')
        if not self.write(('delete_key', relative)): return 5
        keys = self.trees[shell.COMMON]['keys']
        assert not any(row['path'] != relative and (not relative or row['path'].startswith(relative + '\\')) for row in keys)
        keys.remove(self.row(relative))
        if not relative: self.trees[shell.COMMON]['exists'] = False
        return 0

    def delete_value(self, handle, name):
        if not self.write(('delete_value', handle, name)): return 5
        row = self.row(handle)
        found = next(item for item in row['values'] if item['name'].casefold() == name.casefold())
        row['values'].remove(found)
        return 0

    def set_value(self, handle, name, reserved, kind, buffer, size):
        assert reserved == 0
        if not self.write(('set', handle, name, kind, size)): return 5
        if self.discard_sets: return 0
        row = self.row(handle)
        old = next((item for item in row['values'] if item['name'].casefold() == name.casefold()), None)
        replacement = value(old['name'] if old else name, kind, ctypes.string_at(buffer, size))
        if old: row['values'].remove(old)
        row['values'].append(replacement); row['values'].sort(key=lambda item: item['name'])
        return 0



def mouse_caption_controls(out, results):
    """Synthetic Win32 adapter only; exercise the actual new wrapper/replay body."""
    from unittest.mock import patch

    class Number:
        def __init__(self, value=0): self.value = value
    class Point:
        def __init__(self, x=0, y=0): self.x, self.y = x, y
    class FFI:
        @staticmethod
        def byref(value): return value
    class Types:
        DWORD, POINT = Number, Point
    class Clock:
        def __init__(self): self.value = 100.0
        def monotonic(self): return self.value

    class FakeGui:
        rect, klass, title = object(), object(), object()
        def __init__(self, probe, scenario):
            self.probe, self.scenario = probe, scenario
            self.cursor, self.caption_calls, self.restore_calls = [0, 0], [], []
        def iswindow(self, window): return window in (42, 43, 44)
        def visible(self, window): return True
        def enabled(self, window): return True
        def isiconic(self, window): return False
        def getancestor(self, window, flag):
            assert flag == 2
            return 42 if window in (42, 43, 44) else window
        def foreground(self): return 99 if self.scenario == 'wrong-foreground' else 42
        def foreground_info(self):
            return {'hwnd': self.foreground(), 'pid': 101, 'class': 'Frame', 'title': 'Untitled - JPEGsnoop'}
        def pidof(self, window, output): output.value = 101; return 202
        def txt(self, function, window):
            if function is self.klass: return 'Frame' if window == 42 else 'Log'
            assert function is self.title
            return 'Untitled - JPEGsnoop'
        def coords(self, function, window):
            assert function is self.rect
            return [40, 40, 940, 740]
        def dpi(self, window): return 96
        def controlid(self, window): return 0xe900
        def getcursor(self, point): point.x, point.y = self.cursor; return True
        def setcursor(self, x, y):
            self.restore_calls.append([x, y])
            if self.scenario == 'failed-cursor-restore': return False
            self.cursor = [x, y]; return True
        def caption_click(self, window):
            assert window == 42
            self.caption_calls.append(window)
            self.cursor = [340, 52]
            self.probe.clock.value += .1
            if self.scenario == 'caption-exception':
                raise AssertionError('synthetic inherited caption failure')
            if self.scenario not in ('missed-cursor-restore', 'failed-cursor-restore'):
                self.cursor = [0, 0]
            if self.scenario == 'focus-changed': self.probe.focus_handle = 44
            if self.scenario == 'expired-after': self.probe.clock.value = 159.01
            return [340, 52]
        def window_at(self, point): return 99 if self.scenario == 'covered-caption-after' else 42
        def message(self, window, message, first, second):
            assert (window, message, first, second) == (42, 0x0084, 0, 340 | (52 << 16))
            return 2

    class FakeProbe:
        C, W = FFI, Types
        def __init__(self, scenario, role='original', mode='edit-new'):
            self.clock, self.focus_handle = Clock(), 43
            self.process = Number(); self.process.pid = 101
            self.report = {'process': {'pid': 101, 'creation_filetime': 12345}, 'role': role,
                           'editing_mode': mode, 'started_monotonic': 99.0}
            self.g = FakeGui(self, scenario)
            if scenario == 'expired-before': self.clock.value = 159.0
        def alive(self): return None
        def own(self, window):
            assert self.g.scenario != 'foreign-owner' and window in (42, 43, 44), 'synthetic foreign owner'
            return window
        def focus(self, window): return self.focus_handle

    def attempt(scenario, role='original', mode='edit-new'):
        probe = FakeProbe(scenario, role, mode); caught = None
        with patch.object(shell, 'time', probe.clock):
            try: shell.prepare_mouse_caption(probe, 42, 159.0)
            except AssertionError as error: caught = str(error)
        return probe, probe.report['mouse_caption_precondition'], caught

    def captured(probe):
        preparation = copy.deepcopy(probe.report)
        preparation['actions'] = [{'started_monotonic': 102.0}]
        preparation['finished_monotonic'] = 110.0
        state = {'window': {'class': 'Frame', 'rect': [40, 40, 940, 740], 'dpi': 96},
                 'children': [{'id': 0xe900, 'class': 'Log'}], 'focus_index': 0}
        preparation['states'], preparation['desktop_capture_scenes'] = {}, {}
        for offset, name in ((0, 'frame-before'), (3, 'frame-after')):
            samples = []
            for number in range(offset, offset + 3):
                samples.append({'file': f'records/p7-desktop-{number:06d}.bin'})
                scene = {'target_hwnd': 42, 'process_pid': 101, 'foreground': {'hwnd': 42, 'pid': 101}}
                preparation['desktop_capture_scenes'][str(number)] = {'before': copy.deepcopy(scene), 'after': copy.deepcopy(scene)}
            preparation['states'][name] = {'state': copy.deepcopy(state), 'samples': samples}
        return preparation

    completed = []
    for role in ('original', 'native'):
        for mode in shell.MODES:
            probe, row, error = attempt('success', role, mode)
            assert error is None and row['status'] == 'PREPARED'
            assert probe.g.caption_calls == [42] and probe.g.restore_calls == [] and probe.g.cursor == [0, 0]
            preparation = captured(probe)
            assert shell.verify_mouse_caption(preparation) == preparation['mouse_caption_precondition']
            completed.append({'role': role, 'mode': mode, 'caption_calls': len(probe.g.caption_calls)})
    assert len(completed) == 12
    results.append({'case': 'caption-one-fixed-call-both-roles-all-six-modes', 'result': 'PASS_SYNTHETIC', 'calls': completed})

    for scenario in ('foreign-owner', 'wrong-foreground', 'expired-before', 'focus-changed',
                     'caption-exception', 'missed-cursor-restore', 'failed-cursor-restore',
                     'expired-after', 'covered-caption-after'):
        probe, row, error = attempt(scenario)
        assert error is not None and row['status'] == 'FAIL' and row['operation_error']
        if scenario in ('foreign-owner', 'wrong-foreground', 'expired-before'):
            assert probe.g.caption_calls == probe.g.restore_calls == []
        else: assert probe.g.caption_calls == [42]
        if scenario in ('caption-exception', 'missed-cursor-restore', 'failed-cursor-restore'):
            assert row['cursor_restore_fallback'] is True and probe.g.restore_calls == [[0, 0]]
            if scenario == 'failed-cursor-restore':
                assert row['cleanup_errors'] and row['fallback_set_succeeded'] is False and probe.g.cursor != [0, 0]
            else: assert row['cursor_after'] == probe.g.cursor == [0, 0]
        else: assert probe.g.restore_calls == []
        if scenario == 'focus-changed': assert probe.focus_handle == 44, 'no focus forcing in wrapper or cleanup'
        shell.save(out / ('caption-' + scenario + '.json'), {'synthetic_only': True, 'record': row,
                                                          'caption_calls': probe.g.caption_calls,
                                                          'cursor_restore_calls': probe.g.restore_calls})
        results.append({'case': 'caption-' + scenario, 'result': 'REJECTED_WITH_RETAINED_FAILURE'})

    probe, _, _ = attempt('success')
    good = captured(probe)
    for name in ('missing', 'duplicate-call', 'extended-deadline', 'cursor-fallback', 'wrong-scene', 'changed-focus'):
        bad = copy.deepcopy(good)
        if name == 'missing': bad.pop('mouse_caption_precondition')
        elif name == 'duplicate-call': bad['mouse_caption_precondition']['caption_calls'] = 2
        elif name == 'extended-deadline': bad['mouse_caption_precondition']['deadline_monotonic'] += 1
        elif name == 'cursor-fallback': bad['mouse_caption_precondition']['cursor_restore_fallback'] = True
        elif name == 'wrong-scene': bad['desktop_capture_scenes']['1']['after']['target_hwnd'] = 99
        else: bad['states']['frame-before']['state']['children'][0]['id'] = 0xe910
        try: shell.verify_mouse_caption(bad)
        except (AssertionError, KeyError): pass
        else: raise AssertionError(('forged caption preparation accepted', name))
        results.append({'case': 'caption-replay-' + name, 'result': 'REJECTED'})


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    results = []
    def positive(name, current, target):
        registry = MemoryRegistry(current)
        journal = out / (name + '.json')
        registry.restore(target, journal, copy.deepcopy(current))
        assert registry.tree(shell.COMMON) == target
        shell.verify_restore(journal, target, current)
        results.append({'case': name, 'result': 'PASS', 'writes': registry.writes})
        return registry
    def rejected(name, current, target, expected=None):
        registry = MemoryRegistry(current)
        try: registry.restore(target, out / (name + '.json'), current if expected is None else expected)
        except (AssertionError, ValueError, TypeError): pass
        else: raise AssertionError(('negative control accepted', name))
        assert not registry.writes and registry.tree(shell.COMMON) == current
        results.append({'case': name, 'result': 'REJECTED_BEFORE_WRITE'})

    values = [value('', 0, b'\0\xff'), value('Binary', 3, b'\0\xff\0'),
              value('DWORD', 4, b'\x00\x01\x00\x00'), value('QWORD', 11, bytes(range(8))),
              value('String', 1, 'x\0'.encode('utf-16-le')),
              value('Expand', 2, '%USERPROFILE%\0'.encode('utf-16-le')),
              value('Multi', 7, 'first\0second\0\0'.encode('utf-16-le'))]
    target = tree(values)
    current = tree([value('Extra', 3, b'new'), value('Binary', 3, b'changed')],
                   [{'path': 'New', 'values': [value('Child', 3, b'owned')]}, {'path': 'New\\Nested', 'values': []}])
    restored = positive('literal-types-bytes-and-extra-child-cleanup', current, target)
    assert not any(row[:2] == ('delete_key', '') for row in restored.writes)
    positive('no-op', target, target)
    positive('originally-absent-root', current, tree(exists=False))
    positive('present-empty-root-is-preserved', current, tree())
    renamed = positive('value-name-spelling', tree([value('mru', 3, b'old')]), tree([value('MRU', 3, b'new')]))
    assert [row[0] for row in renamed.writes] == ['delete_value', 'set']

    rejected('missing-original-child-no-recreate', tree(), tree(children=[{'path': 'Original', 'values': []}]))
    rejected('missing-original-root-no-recreate', tree(exists=False), tree())
    rejected('concurrent-change-before-plan', target, tree(), expected=tree())
    for name, bad in (
            ('link', tree([value('SymbolicLinkValue', 6, b'outside')])),
            ('unterminated-string', tree([value('Text', 1, b'x\0')])),
            ('malformed-dword', tree([value('Number', 4, b'\1')])),
            ('duplicate-value-case', tree([value('a', 3, b'1'), value('A', 3, b'2')])),
            ('missing-parent', tree(children=[{'path': 'Absent\\Child', 'values': []}])),
            ('oversized-value', tree([value('Big', 3, b'x' * (shell.LIMITS['value_bytes'] + 1))])),
            ('too-many-keys', tree(children=[{'path': f'k{index:04d}', 'values': []} for index in range(shell.LIMITS['keys'])]))):
        rejected(name, tree(), bad)
    too_deep = tree(children=[{'path': '\\'.join(['d'] * depth), 'values': []} for depth in range(1, shell.LIMITS['depth'] + 2)])
    rejected('excess-depth', tree(), too_deep)
    too_much = tree([value(str(index), 3, b'x' * shell.LIMITS['value_bytes']) for index in range(8)])
    rejected('total-budget-includes-value-names', tree(), too_much)
    wrong_root = tree(); wrong_root['root'] = shell.VIEWS[0]
    rejected('readonly-root-not-writable', tree(), wrong_root)
    bad_current = tree([value('SymbolicLinkValue', 6, b'outside')])
    rejected('invalid-current-no-deletion', bad_current, tree())

    for name, registry in (('write-error-is-retained', MemoryRegistry(current, fail_at=2)),
                           ('readback-error-is-retained', MemoryRegistry(tree(), discard_sets=True))):
        before = registry.tree(shell.COMMON); path = out / (name + '.json')
        try: registry.restore(target, path, before)
        except AssertionError: pass
        else: raise AssertionError(('injected failure accepted', name))
        record = shell.load(path)
        assert record['restored'] is False and record['error']
        results.append({'case': name, 'result': 'FAIL_RETAINED', 'completed': record['completed_operations']})

    runner_identity = {'pid': 42, 'creation_filetime': 1869}
    proof = {'created': 'JPEGsnoopNativeUi_42_1869', 'input_active': 'JPEGsnoopNativeUi_42_1869',
             'input_before': 'Default', 'input_restored': 'Default', 'cleanup_error': '0',
             'owned_cleanup_processes_remaining': '0', 'owned_cleanup_error': '0',
             'owned_cleanup_terminated': '0', 'operation_error': '1460'}
    proof_path = out / 'timeout-drain.jsonl'
    proof_path.write_bytes(b''.join(shell.raw_json({key: val}) for key, val in proof.items()))
    shell.desktop_cleanup(proof_path, runner_identity)
    try: shell.desktop_cleanup(proof_path, runner_identity, successful=True)
    except AssertionError: pass
    else: raise AssertionError('timeout was admitted as a successful observation')
    results.append({'case': 'timeout-proof-is-cleanup-only', 'result': 'PASS'})
    for key in ('owned_cleanup_processes_remaining', 'owned_cleanup_error'):
        bad = dict(proof); bad[key] = '1'
        path = out / (key + '.jsonl'); path.write_bytes(b''.join(shell.raw_json({k: v}) for k, v in bad.items()))
        try: shell.desktop_cleanup(path, runner_identity)
        except AssertionError: pass
        else: raise AssertionError(('unsafe drain accepted', key))
        results.append({'case': key, 'result': 'REJECTED'})
    for name, changes in (
            ('cleanup-from-another-runner', {'created': 'JPEGsnoopNativeUi_43_1869', 'input_active': 'JPEGsnoopNativeUi_43_1869'}),
            ('cleanup-did-not-activate-owned-desktop', {'input_active': 'Default'})):
        bad = dict(proof); bad.update(changes)
        path = out / (name + '.jsonl'); path.write_bytes(b''.join(shell.raw_json({k: v}) for k, v in bad.items()))
        try: shell.desktop_cleanup(path, runner_identity)
        except AssertionError: pass
        else: raise AssertionError(('unbound desktop proof accepted', name))
        results.append({'case': name, 'result': 'REJECTED'})

    for safe in (True, False):
        owner = object.__new__(shell.ShellEnvironmentOwner)
        owner.directory = out / ('outer-timeout-safe' if safe else 'outer-timeout-unproved'); owner.directory.mkdir()
        owner.registry = MemoryRegistry(current)
        owner.host = owner.registry.packet(); owner.host['trees'][shell.COMMON] = target
        owner.safe, owner.report = safe, {'status': 'RUNNING', 'host_restored': False}
        try: owner.__exit__(TimeoutError, TimeoutError('600-second controller timeout'), None)
        except AssertionError: assert not safe
        else: assert safe
        report = shell.load(owner.directory / 'owner.json')
        assert report['status'] == 'FAIL' and report['host_restored'] is safe
        if safe: assert owner.registry.tree(shell.COMMON) == target
        else: assert not owner.registry.writes and owner.registry.tree(shell.COMMON) == current
        results.append({'case': 'outer-timeout-safe' if safe else 'outer-timeout-unproved', 'result': 'PASS'})

    owner = object.__new__(shell.ShellEnvironmentOwner)
    owner.directory = out / 'unproved-launch'; owner.directory.mkdir()
    owner.registry = MemoryRegistry(current); owner.host = owner.registry.packet()
    owner.host['trees'][shell.COMMON] = target
    owner.safe, owner.phases = True, {'startup-shell': ()}
    owner.report = {'status': 'RUNNING', 'host_restored': False, 'phase_results': []}
    original_popen = shell.subprocess.Popen
    def failed_constructor(*args, **kwargs): raise OSError('no returned process handle')
    shell.subprocess.Popen = failed_constructor
    try:
        try: owner.run_phase('startup-shell', ['owned-runner'], owner.directory / 'run.log', owner.directory / 'desktop.jsonl')
        except OSError: pass
        else: raise AssertionError('constructor failure was accepted')
    finally: shell.subprocess.Popen = original_popen
    assert not owner.safe and owner.report['phase_results'][0]['unproved_launch']
    try: owner.__exit__(OSError, OSError('unproved creation'), None)
    except AssertionError: pass
    else: raise AssertionError('registry cleanup was allowed without a process handle or drain')
    assert not owner.registry.writes and not owner.report['host_restored']
    results.append({'case': 'constructor-failure-is-not-exit-proof', 'result': 'REJECTED_WITHOUT_WRITES'})

    import P7OrdinaryProductUi as ordinary
    ordinary.configure(); wrapped = ordinary.ui.observe; ordinary.configure()
    assert ordinary.ui.observe is wrapped
    assert len(ordinary.ui.MODES) == 18 and len(ordinary.ui.PHASES) == 8
    expected_modes = ('edit-new', 'edit-open', 'edit-close', 'edit-save-as',
                      'batch-drop-complete', 'batch-drop-stop')
    assert shell.MODES == expected_modes
    assert all(sum(mode in modes for modes in ordinary.FINAL_PHASES.values()) == 1 for mode in expected_modes)
    results.append({'case': 'full-configuration-and-single-wrapper', 'result': 'PASS'})

    # Exercise the actual wrapper for all 18 modes without a process or registry.
    events = []
    marker = object()
    class RoutingRole:
        def __init__(self, *arguments):
            assert arguments == (ordinary, *invocation[:4])
        def __enter__(self): events.append('enter'); return self
        def __exit__(self, kind, value, tb):
            assert kind is None
            events.append('exit')
            return False
    def routed_observe(*arguments):
        assert arguments == invocation
        events.append('observe')
        return marker
    original_role = shell.Role
    shell.Role = RoutingRole
    try:
        routed = shell.wrap_observe(ordinary, routed_observe)
        for mode in ordinary.ui.MODES:
            events.clear()
            invocation = ('image', mode, 'folder', 'work', {}, 96)
            assert routed(*invocation) is marker
            assert events == (['enter', 'observe', 'exit'] if mode in expected_modes else ['observe']), mode
    finally: shell.Role = original_role
    results.append({'case': 'six-mode-role-routing-all-eighteen-modes', 'result': 'PASS'})

    # Missing or duplicated Batch phases must fail before registry access.
    original_registry = shell.Registry
    def unexpected_registry(): raise RuntimeError('invalid phase plan reached the registry')
    shell.Registry = unexpected_registry
    try:
        for mode in expected_modes[-2:]:
            for action in ('missing', 'duplicate'):
                phases = dict(ordinary.FINAL_PHASES)
                phase = next(name for name, modes in phases.items() if mode in modes)
                if action == 'missing':
                    phases[phase] = tuple(item for item in phases[phase] if item != mode)
                else:
                    phases['document-batch'] += (mode,)
                name = mode + '-' + action
                folder = out / name
                try: shell.ShellEnvironmentOwner(ordinary, folder, phases)
                except AssertionError: pass
                else: raise AssertionError(('invalid Batch phase plan accepted', name))
                assert not folder.exists()
                results.append({'case': name, 'result': 'REJECTED_BEFORE_REGISTRY'})
    finally: shell.Registry = original_registry
    mouse_caption_controls(out, results)
    report = {'status': 'PASS_PORTABLE_PROTOCOL_ONLY', 'windows_registry_runtime': 'NOT_RUN',
              'windows_timeout_runtime': 'NOT_RUN', 'cases': results}
    shell.save(out / 'preflight.json', report)
    print(json.dumps({'status': report['status'], 'cases': len(results), 'report': str(out / 'preflight.json')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    run(parser.parse_args().out.resolve())
