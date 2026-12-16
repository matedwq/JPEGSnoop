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
    report = {'status': 'PASS_PORTABLE_PROTOCOL_ONLY', 'windows_registry_runtime': 'NOT_RUN',
              'windows_timeout_runtime': 'NOT_RUN', 'cases': results}
    shell.save(out / 'preflight.json', report)
    print(json.dumps({'status': report['status'], 'cases': len(results), 'report': str(out / 'preflight.json')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    run(parser.parse_args().out.resolve())
