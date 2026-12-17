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


def synthetic_startup_packet():
    packet = MemoryRegistry(tree([value('SyntheticSeed', 3, b'seed')])).packet()
    packet['trees'][shell.STARTUP_MRU_ROOT] = tree([
        value('0', 3, b'SYNTHETIC opaque root item 0'),
        value('1', 3, b'SYNTHETIC opaque root item 1'),
        value(shell.STARTUP_MRU_NAME, 3, bytes.fromhex('0000000001000000ffffffff')),
    ], children=[{'path': '0', 'values': []}, {'path': '1', 'values': []}], root=shell.STARTUP_MRU_ROOT)
    return packet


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
    assert len(completed) == 24
    results.append({'case': 'caption-one-fixed-call-both-roles-all-twelve-modes', 'result': 'PASS_SYNTHETIC', 'calls': completed})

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


def original_prefix_controls(out, results, phases):
    """Exercise actual pure prefix admissions with synthetic metadata; no launch."""
    first_result = len(results)
    expected_schedule = {
        'document-batch': ('document', 'batch-complete', 'batch-stop'),
        'dirty-new-open': ('edit-new', 'edit-open'),
        'dirty-close-save': ('edit-close', 'edit-save-as'),
        'direct-drop-admission': ('file-drop', 'failed-open'),
        'dirty-modeless-owner': ('edit-modeless-owner',),
        'active-drop-complete': ('batch-drop-complete',),
        'active-drop-stop': ('batch-drop-stop',),
    }

    def reject(name, action, exception=AssertionError):
        try:
            action()
        except exception:
            pass
        else:
            raise AssertionError(('invalid original-prefix evidence accepted', name))
        results.append({'case': name, 'result': 'REJECTED_SYNTHETIC_METADATA'})

    assert shell.prefix_schedule(phases) == expected_schedule
    records, links = [], []
    for number, (phase, modes) in enumerate(expected_schedule.items()):
        expected = {
            'phase': phase, 'first_mode': modes[0],
            'exe': shell.identity(b'SYNTHETIC ordinary original PE identity'),
            'canonical': shell.identity(b'SYNTHETIC canonical raw registry packet'),
            'sid': 'SYNTHETIC-USER-NO-REGISTRY',
            'inputs': {'jpeg': shell.identity(b'SYNTHETIC JPEG fixture'),
                       'concatenated': shell.identity(b'SYNTHETIC concatenated fixture')},
            'input_folder': 'SYNTHETIC_INPUTS',
            'database': shell.identity(b'SYNTHETIC database bytes'),
            'profile_before': {'synthetic_accepted_profile': True},
        }
        process = {'pid': 100 + number, 'creation_filetime': 10000 + number * 10000}
        started = 100.0 + number * 100.0
        unchanged = {'inputs': copy.deepcopy(expected['inputs']),
                     'database': copy.deepcopy(expected['database']), 'outputs': {}}
        record = {
            'policy': 'one-ordinary-original-prefix-per-Shell-bearing-desktop-phase-v1',
            'kind': 'FIXED_ORIGINAL_SHELL_PREFIX', 'mode': 'original-shell-prefix',
            'status': 'PREPARED_ORIGINAL_PREFIX', 'role': 'original',
            'preparation_only': True, 'ordinary_executable': True, 'observer_additions': False,
            **{key: copy.deepcopy(expected[key]) for key in
               ('phase', 'exe', 'canonical', 'sid', 'inputs', 'profile_before')},
            'editing_mode': expected['first_mode'],
            'expected_input_folder': expected['input_folder'],
            'database_before': copy.deepcopy(expected['database']),
            'database_after': copy.deepcopy(expected['database']),
            'profile_restored': True, 'default_directory_restored': True,
            'canonical_restored': True, 'launch_attempted': True, 'exit_code': 0,
            'process': process,
            'dead': {'identity': copy.deepcopy(process), 'wait': 'WAIT_OBJECT_0', 'exit_code': 0},
            'joined_process_times': {'creation_filetime': process['creation_filetime'],
                'exit_filetime': process['creation_filetime'] + 400,
                'kernel_filetime': 10, 'user_filetime': 20},
            'started_monotonic': started, 'finished_monotonic': started + 20.0,
            'deadline_monotonic': started + 60.0, 'bound_seconds': 60,
            'fixed_open_cancel_cycles': 2, 'before': copy.deepcopy(unchanged),
            'after': copy.deepcopy(unchanged),
            'states': {name: {'samples': [{'synthetic_sample': index} for index in range(3)]}
                       for name in ('frame-before', 'open-1-initial', 'open-2-initial', 'frame-after')},
            'actions': [{'index': index, 'command': 0xe101, 'cancel': 2,
                         'hwnd': 1000 + number * 10 + index, 'is_window_after': False,
                         'started_monotonic': started + index * 3.0,
                         'finished_monotonic': started + index * 3.0 + 1.0}
                        for index in (1, 2)],
        }
        admitted = shell.verify_original_prefix_record(record, expected)
        assert admitted == {
            'policy': record['policy'], 'phase': phase, 'launches': 1,
            'ordinary_Open_Cancel': 2, 'states': 4, 'complete_RGB_samples': 12,
            'normal_held_handle_join': True, 'cold_prefix_is_not_AA_control': True,
        }
        identity = shell.identity(shell.raw_json(record))
        records.append({'record': record, 'expected': expected, 'report_identity': identity})
        for mode in modes:
            for role in ('original', 'native'):
                primary = {'pid': 1000 + len(links),
                           'creation_filetime': record['joined_process_times']['exit_filetime'] + len(links) + 1}
                link = {'policy': record['policy'], 'phase': phase, 'mode': mode, 'role': role,
                        'report': identity, 'directory': 'shell-environment/prefixes/' + phase,
                        'process': copy.deepcopy(process),
                        'joined_process_times': copy.deepcopy(record['joined_process_times']),
                        'admitted_monotonic': record['finished_monotonic'] + 1.0}
                admitted_link = shell.verify_prefix_role_link(record, link, primary, identity, phase, mode, role)
                assert admitted_link == {'phase': phase, 'mode': mode, 'role': role,
                                         'prefix_joined_before_primary_creation': True}
                links.append({'prefix_index': number, 'link': link, 'primary': primary})
    assert len(records) == 7 and len(links) == 24
    shell.save(out / 'original-prefix-synthetic-metadata.json', {
        'scope': 'SYNTHETIC_PURE_ADMISSION_ONLY', 'product_launches': 0,
        'Win32_calls': 0, 'raw_capture_parser_exercised': False,
        'records': records, 'links': links})
    results.append({'case': 'seven-phase-prefixes-twenty-four-qualified-role-links',
                    'result': 'PASS_SYNTHETIC_METADATA', 'prefix_records': 7, 'qualified_role_links': 24})

    missing = dict(phases); missing.pop('active-drop-stop')
    reject('prefix-schedule-missing-required-phase', lambda: shell.prefix_schedule(missing))
    unknown = {('unexpected-shell-phase' if phase == 'active-drop-stop' else phase): modes
               for phase, modes in phases.items()}
    reject('prefix-schedule-unknown-Shell-phase', lambda: shell.prefix_schedule(unknown))
    reject('prefix-schedule-reordered-phases', lambda: shell.prefix_schedule(dict(reversed(list(phases.items())))))
    per_mode = {phase + '/' + mode: (mode,) for phase, modes in expected_schedule.items() for mode in modes}
    assert len(per_mode) == 12 and tuple(mode for modes in per_mode.values() for mode in modes) == shell.MODES
    reject('prefix-schedule-twelve-per-mode-is-not-seven-per-phase', lambda: shell.prefix_schedule(per_mode))

    good, expected = records[0]['record'], records[0]['expected']
    def record_change(name, mutation):
        bad = copy.deepcopy(good)
        mutation(bad)
        reject(name, lambda: shell.verify_original_prefix_record(bad, expected))

    for name, mutation in (
        ('prefix-requires-ordinary-EXE', lambda r: r.update(ordinary_executable=False)),
        ('prefix-rejects-product-observer', lambda r: r.update(observer_additions=True)),
        ('prefix-requires-original-role', lambda r: r.update(role='native')),
        ('prefix-requires-zero-exit', lambda r: r.update(exit_code=1)),
        ('prefix-requires-held-normal-join', lambda r: r['dead'].update(wait='WAIT_TIMEOUT')),
        ('prefix-requires-profile-restoration', lambda r: r.update(profile_restored=False)),
        ('prefix-requires-canonical-restoration', lambda r: r.update(canonical_restored=False)),
        ('prefix-requires-exact-profile-baseline', lambda r: r['profile_before'].update(extra=True)),
        ('prefix-requires-exact-canonical-identity', lambda r: r['canonical'].update(sha256='0' * 64)),
        ('prefix-rejects-completion-at-deadline', lambda r: r.update(finished_monotonic=r['deadline_monotonic'])),
        ('prefix-rejects-extended-deadline', lambda r: r.update(deadline_monotonic=r['deadline_monotonic'] + 1.0)),
        ('prefix-requires-exactly-two-Open-cycles', lambda r: r.update(fixed_open_cancel_cycles=1)),
        ('prefix-requires-second-Cancel-command', lambda r: r['actions'][1].update(cancel=1)),
        ('prefix-requires-same-input-folder', lambda r: r.update(expected_input_folder='DIFFERENT_INPUTS')),
        ('prefix-requires-three-full-sample-slots', lambda r: r['states']['open-1-initial']['samples'].pop()),
        ('prefix-rejects-foreign-held-process', lambda r: r['dead']['identity'].update(pid=9999)),
        ('prefix-rejects-different-creation-readback', lambda r: r['joined_process_times'].update(creation_filetime=9999)),
    ):
        record_change(name, mutation)
    for key in ('error', 'cleanup_error', 'forced_owned_exit', 'unproved_launch'):
        record_change('prefix-rejects-present-failure-field-even-false-' + key,
                      lambda r, key=key: r.__setitem__(key, False))

    good_link, primary = links[0]['link'], links[0]['primary']
    report_identity = records[0]['report_identity']
    def link_change(name, mutation, exception=AssertionError):
        bad_link, bad_primary = copy.deepcopy(good_link), copy.deepcopy(primary)
        mutation(bad_link, bad_primary)
        reject(name, lambda: shell.verify_prefix_role_link(
            good, bad_link, bad_primary, report_identity, expected['phase'], expected['first_mode'], 'original'),
            exception)
    link_change('prefix-link-missing-report-identity', lambda link, process: link.pop('report'), KeyError)
    link_change('prefix-link-forged-report-identity', lambda link, process: link['report'].update(sha256='0' * 64))
    link_change('prefix-link-primary-creation-must-follow-exit',
                lambda link, process: process.update(creation_filetime=good['joined_process_times']['exit_filetime']))
    link_change('prefix-link-monotonic-admission-cannot-precede-join',
                lambda link, process: link.update(admitted_monotonic=good['finished_monotonic'] - .01))
    link_change('prefix-link-cannot-reuse-prefix-process', lambda link, process: process.update(good['process']))

    controls = {'window': {'class': 'SYNTHETIC_DIALOG', 'rect': [1, 2, 3, 4]},
                'children': [{'class': 'SYNTHETIC_BUTTON', 'id': 1, 'text': 'Open'}]}
    raw = b'SYNTHETIC_COMPLETE_BYTE_SEQUENCE_NOT_A_CAPTURE\x00\x01\x02\x03'
    equality = shell.verify_open_repeatability(controls, copy.deepcopy(controls), raw, bytes(bytearray(raw)))
    assert equality == {'scope': 'INTRA_PROCESS_OPEN_REPEATABILITY', 'complete_RGB': shell.identity(raw),
                        'complete_controls_equal': True, 'complete_RGB_equal': True, 'cross_process_AA_claim': False}
    results.append({'case': 'strict-within-process-Open-repeatability-equal',
                    'result': 'PASS_SYNTHETIC_BYTES', 'raw_capture_parser_exercised': False})
    changed_controls = copy.deepcopy(controls); changed_controls['children'][0]['text'] = 'Changed'
    reject('strict-Open-repeatability-control-difference',
           lambda: shell.verify_open_repeatability(controls, changed_controls, raw, raw))
    changed_raw = raw[:-1] + bytes([raw[-1] ^ 1])
    reject('strict-Open-repeatability-one-byte-difference',
           lambda: shell.verify_open_repeatability(controls, controls, raw, changed_raw))
    reject('strict-Open-repeatability-empty-raw',
           lambda: shell.verify_open_repeatability(controls, controls, b'', b''))
    assert len(results) - first_result == 35, 'all focused prefix/repeatability metadata controls'


def startup_seed_controls(out, results, phases):
    """Exercise actual startup admissions with synthetic receipts, not Windows."""
    first_result = len(results)
    sid = 'S-1-5-21-42'
    order = (
        ('shell-cold', 'original'), ('shell-cold', 'native'),
        ('shell-preparation', 'original'), ('shell-preparation', 'native'),
        ('shell-control-a', 'original'), ('shell-control-a', 'native'),
        ('shell-control-b', 'original'), ('shell-control-b', 'native'),
    )
    assert shell.verify_startup_schedule(phases) == order
    assert shell.STARTUP_ORDER == order
    packet = synthetic_startup_packet()
    directory = out / 'startup-seed-synthetic'
    directory.mkdir()

    def reject(name, action, exception=AssertionError):
        try:
            action()
        except exception:
            pass
        else:
            raise AssertionError(('invalid startup-seed evidence accepted', name))
        results.append({'case': name, 'result': 'REJECTED_SYNTHETIC_METADATA'})

    def record(index, seed_identity=None):
        mode, role = order[index]
        process = {'pid': 4100 + index, 'creation_filetime': 10000 + index * 1000}
        row = {
            'schema': shell.STARTUP_SCHEMA, 'policy': shell.STARTUP_POLICY,
            'status': 'PASS', 'phase': 'startup-shell', 'mode': mode, 'role': role, 'sid': sid,
            'kind': 'STARTUP_HOT_ROLE' if index >= 4 else 'STARTUP_COLD_TRACE',
            'normal_observe_return': True, 'primary_status': 'OBSERVED',
            'profile_entry': None, 'profile_restored_snapshot': None,
            'profile_restored': True, 'default_directory_restored': True,
            'process': process,
            'cleanup': {'identity': copy.deepcopy(process), 'wait': 'WAIT_OBJECT_0', 'exit_code': 0},
            'joined_process_times': {'creation_filetime': process['creation_filetime'],
                'exit_filetime': process['creation_filetime'] + 400,
                'kernel_filetime': 10, 'user_filetime': 20},
            'primary_report': shell.identity(('SYNTHETIC primary report ' + str(index)).encode()),
            'exe': shell.identity(('SYNTHETIC ' + role + ' executable identity; no PE').encode()),
        }
        if index >= 4:
            row.update(seed=copy.deepcopy(seed_identity), seed_restored=True, preparation_checked=True,
                       preparation={'process': copy.deepcopy(process)}, mru_restored=True,
                       mru_restore=shell.identity(b'SYNTHETIC MRU restore journal identity; no registry'))
        return row

    def completed_cold(count=4):
        admission = shell.StartupAdmission(sid)
        rows = []
        for index in range(count):
            admission.begin(*order[index])
            row = record(index)
            admission.complete(row, shell.identity(shell.raw_json(row)))
            rows.append(row)
        return admission, rows

    def hot_ready():
        admission, rows = completed_cold()
        seed = admission.establish_seed(copy.deepcopy(packet))
        return admission, rows, seed

    admission, records, seed = hot_ready()
    shell.save(directory / 'seed.json', seed)
    seed_identity = shell.file_identity(directory / 'seed.json')
    assert seed_identity == admission.state['seed']
    assert shell.verify_startup_seed(seed, admission.state['completed'], sid) == seed_identity
    for stage in ('before', 'start', 'post-preparation', 'after-app', 'restored'):
        observed = shell.verify_startup_packet(seed, copy.deepcopy(packet), stage)
        assert observed['readonly_views_equal'] is True and observed['stage'] == stage
    for index in range(4, 8):
        admission.begin(*order[index])
        row = record(index, seed_identity)
        admission.complete(row, shell.identity(shell.raw_json(row)))
        records.append(row)
    assert admission.state['status'] == 'COMPLETE' and admission.state['active'] is None
    assert [(row['mode'], row['role']) for row in admission.state['completed']] == list(order)
    shell.save(directory / 'complete-metadata.json', {
        'scope': 'SYNTHETIC_STARTUP_ADMISSION_ONLY', 'product_launches': 0, 'Win32_calls': 0,
        'raw_capture_parser_exercised': False, 'records': records, 'admission': admission.state})
    results.append({'case': 'startup-eight-held-normal-roles-one-immutable-seed',
                    'result': 'PASS_SYNTHETIC_METADATA', 'cold_roles': 4, 'hot_roles': 4})

    changed_common = copy.deepcopy(packet)
    changed_common['trees'][shell.COMMON] = tree([value('SyntheticSeed', 3, b'application-output')])
    for stage in ('before', 'post-preparation', 'after-app'):
        observed = shell.verify_startup_packet(seed, changed_common, stage)
        assert observed['common_seed_required'] is False and observed['readonly_views_equal'] is True
    results.append({'case': 'startup-common-application-changes-retained-at-nonrestore-stages',
                    'result': 'PASS_SYNTHETIC_METADATA'})

    missing = dict(phases)
    missing['startup-shell'] = tuple(mode for mode in missing['startup-shell'] if mode != 'shell-control-b')
    reject('startup-schedule-missing-second-hot-mode', lambda: shell.verify_startup_schedule(missing))
    duplicate = dict(phases); duplicate['document-batch'] += ('shell-control-a',)
    reject('startup-schedule-duplicate-hot-mode', lambda: shell.verify_startup_schedule(duplicate))
    reordered = dict(phases); rows = list(reordered['startup-shell']); rows[-2:] = reversed(rows[-2:])
    reordered['startup-shell'] = tuple(rows)
    reject('startup-schedule-reordered-hot-modes', lambda: shell.verify_startup_schedule(reordered))

    early, _ = completed_cold(3)
    before = copy.deepcopy(early.state)
    reject('startup-seed-before-four-normal-cold-completions',
           lambda: early.establish_seed(copy.deepcopy(packet)))
    assert early.state == before
    seeded, _, actual_seed = hot_ready()
    before = copy.deepcopy(seeded.state)
    reject('startup-seed-cannot-be-replaced', lambda: seeded.establish_seed(copy.deepcopy(changed_common)))
    assert seeded.state == before
    forged_seed = copy.deepcopy(actual_seed)
    forged_seed['cold_completed'][0]['receipt']['sha256'] = '0' * 64
    reject('startup-seed-cold-receipt-link-mismatch',
           lambda: shell.verify_startup_seed(forged_seed, seeded.state['completed'], sid))
    absent, _ = completed_cold()
    reject('startup-hot-cannot-start-without-seed', lambda: absent.begin(*order[4]))
    wrong_order = shell.StartupAdmission(sid)
    reject('startup-first-role-cannot-be-native', lambda: wrong_order.begin(*order[1]))

    for name, mutate in (
        ('startup-rejects-forced-exit-field-even-false', lambda row: row.update(forced_owned_exit=False)),
        ('startup-rejects-unproved-launch-field-even-false', lambda row: row.update(unproved_launch=False)),
        ('startup-rejects-nonzero-held-exit', lambda row: row['cleanup'].update(exit_code=1)),
        ('startup-rejects-foreign-held-handle', lambda row: row['cleanup']['identity'].update(pid=9999)),
        ('startup-rejects-missing-normal-return', lambda row: row.update(normal_observe_return=False)),
        ('startup-rejects-unrestored-profile', lambda row: row.update(profile_restored=False)),
    ):
        active = shell.StartupAdmission(sid); active.begin(*order[0])
        row = record(0); mutate(row)
        before = copy.deepcopy(active.state)
        reject(name, lambda active=active, row=row:
               active.complete(row, shell.identity(shell.raw_json(row))))
        assert active.state == before

    for name, mutate in (
        ('startup-hot-rejects-wrong-seed-identity', lambda row: row['seed'].update(sha256='0' * 64)),
        ('startup-hot-requires-checked-preparation', lambda row: row.update(preparation_checked=False)),
        ('startup-hot-requires-same-prepared-process',
         lambda row: row['preparation']['process'].update(creation_filetime=1)),
    ):
        active, _, _ = hot_ready(); active.begin(*order[4])
        row = record(4, active.state['seed']); mutate(row)
        before = copy.deepcopy(active.state)
        reject(name, lambda active=active, row=row:
               active.complete(row, shell.identity(shell.raw_json(row))))
        assert active.state == before

    overlap, _, _ = hot_ready(); overlap.begin(*order[4])
    row = record(4, overlap.state['seed'])
    prior_exit = overlap.state['completed'][-1]['joined_process_times']['exit_filetime']
    row['process']['creation_filetime'] = prior_exit
    row['cleanup']['identity'] = copy.deepcopy(row['process'])
    row['preparation']['process'] = copy.deepcopy(row['process'])
    row['joined_process_times']['creation_filetime'] = prior_exit
    row['joined_process_times']['exit_filetime'] = prior_exit + 400
    before = copy.deepcopy(overlap.state)
    reject('startup-next-creation-must-follow-prior-normal-exit',
           lambda: overlap.complete(row, shell.identity(shell.raw_json(row))))
    assert overlap.state == before, 'rejected proposed transition changed live admission'

    for stage in ('before', 'start', 'post-preparation', 'after-app', 'restored'):
        drift = copy.deepcopy(packet)
        drift['trees'][shell.VIEWS[0]] = tree([value('SyntheticView', 4, b'\x01\x00\x00\x00')],
                                            root=shell.VIEWS[0])
        reject('startup-readonly-view-drift-' + stage,
               lambda drift=drift, stage=stage: shell.verify_startup_packet(seed, drift, stage))
    for stage in ('start', 'restored'):
        reject('startup-common-readback-mismatch-' + stage,
               lambda stage=stage: shell.verify_startup_packet(seed, changed_common, stage))

    missing_role = copy.deepcopy(admission.state); missing_role['completed'].pop()
    reject('startup-complete-receipt-missing-final-hot-role',
           lambda: shell.StartupAdmission(sid, missing_role))
    duplicate_complete, _, _ = hot_ready(); duplicate_complete.begin(*order[4])
    row = record(4, duplicate_complete.state['seed'])
    receipt = shell.identity(shell.raw_json(row))
    duplicate_complete.complete(row, receipt)
    before = copy.deepcopy(duplicate_complete.state)
    reject('startup-completed-role-cannot-be-applied-twice',
           lambda: duplicate_complete.complete(row, receipt))
    assert duplicate_complete.state == before
    duplicate_complete.fail('synthetic completion failure')
    first_failure = copy.deepcopy(duplicate_complete.state)
    duplicate_complete.fail('later cleanup error must not replace first failure')
    assert duplicate_complete.state == first_failure
    reject('startup-failed-role-remains-blocked-after-cleanup',
           lambda: duplicate_complete.begin(*order[5]))

    assert len(results) - first_result == 30, 'all focused startup pure-admission controls'

    # The following cases run the actual coordinator/context/wrapper. Only the
    # Win32 registry/process boundary and the product observation are synthetic.
    # No capture, PE parser, desktop, profile API, or product process is invoked.
    from types import SimpleNamespace
    from unittest import mock

    class HeldRegistry(MemoryRegistry):
        def __init__(self):
            super().__init__(copy.deepcopy(packet['trees'][shell.COMMON]))
            self.trees.update({root: copy.deepcopy(packet['trees'][root]) for root in shell.VIEWS})
            self.handles = {}

        def process(self, process):
            assert self.handles[process._handle] is process
            return copy.deepcopy(process.identity)

        def wait(self, handle, milliseconds):
            assert milliseconds == 0
            process = self.handles[int(handle.value)]
            return 0 if process.signaled else 258

        def process_times(self, handle, *pointers):
            process = self.handles[int(handle.value)]
            values = (process.identity['creation_filetime'], process.exit_filetime, 10, 20)
            for pointer, number in zip(pointers, values):
                target = ctypes.cast(pointer, ctypes.POINTER(shell.W.FILETIME)).contents
                target.dwLowDateTime = number & 0xffffffff
                target.dwHighDateTime = number >> 32
            return True

        def dead(self, process):
            assert self.wait(shell.W.HANDLE(int(process._handle)), 0) == 0
            return {'identity': self.process(process), 'wait': 'WAIT_OBJECT_0', 'exit_code': process.exit_code}

    scenarios = (
        'normal-hot-context',
        'observation-failure-restores-seed',
        'unproved-held-death-blocks-restore',
        'failed-COMMON-restore-remains-failed',
        'readonly-VIEWS-before-entry-blocks-write',
        'readonly-VIEWS-after-app-still-restores-COMMON',
        'mutated-immutable-seed-blocks-observation',
        'existing-seed-file-cannot-be-replaced',
        'returned-primary-report-must-match-retained-bytes',
    )
    original_globals = {name: getattr(shell, name) for name in (
        '_active_startup', '_active_role', '_unsafe_role', '_startup_admission', '_startup_early_failure')}
    cleanup_summaries = []
    for scenario in scenarios:
        folder = directory / scenario
        folder.mkdir()
        work = folder / 'workspace'; work.mkdir()
        executable = folder / 'synthetic-original.exe'
        executable.write_bytes(b'SYNTHETIC NONEXECUTABLE BYTES; NEVER LAUNCHED')
        executable_identity = shell.file_identity(executable)
        api = SimpleNamespace(FINAL_PHASES=phases,
                              ui=SimpleNamespace(registry_snapshot=lambda: None))
        owner = {'status': 'RUNNING', 'current_phase': 'startup-shell', 'sid': sid,
                 'workspace': str(work)}
        shell.save(folder / 'shell-environment/owner.json', owner)
        shell.save(folder / 'build.json', {
            role: {'exe': executable_identity, 'ordinary_executable': True, 'observer_additions': False}
            for role in ('original', 'native')})
        registry = HeldRegistry()
        calls = []
        product = SimpleNamespace(
            args=[str(executable)], _handle=7414,
            identity={'pid': 4104, 'creation_filetime': 14000},
            exit_filetime=14400, exit_code=0,
            signaled=scenario != 'unproved-held-death-blocks-restore')
        registry.handles[product._handle] = product
        fixture = {'jpeg': shell.identity(b'SYNTHETIC JPEG'), 'concatenated': shell.identity(b'SYNTHETIC JOINED')}
        database = shell.identity(b'SYNTHETIC DATABASE')
        mode, role_name = order[4]
        observation_folder = folder / role_name / mode

        def set_common(raw):
            registry.trees[shell.COMMON] = tree([value('SyntheticSeed', 3, raw)])

        def drift_views():
            registry.trees[shell.VIEWS[0]] = tree([value('SyntheticView', 4, b'\x01\x00\x00\x00')],
                                                  root=shell.VIEWS[0])

        def synthetic_observe(exe, observed_mode, path, actual_work, actual_fixture, dpi):
            calls.append('SYNTHETIC_OBSERVATION')
            assert (exe, observed_mode, path, actual_work, actual_fixture, dpi) == (
                executable, mode, observation_folder, work, fixture, 96)
            active = shell._active_startup
            assert active is shell._active_role and active.hot
            active.bind(product)
            active.bind(product)  # The nested PreparationProbe binds this same handle again.
            assert active.process_handle is product
            active.report['preparation'] = {'process': copy.deepcopy(product.identity)}
            active.report['preparation_checked'] = True  # No claim that a UI preparation was executed here.
            set_common(b'SYNTHETIC PRODUCT COMMON OUTPUT')
            if scenario == 'readonly-VIEWS-after-app-still-restores-COMMON':
                drift_views()
            if scenario == 'observation-failure-restores-seed':
                raise ValueError('SYNTHETIC observation failure after a returned owned handle')
            observed = {
                'status': 'OBSERVED', 'exit_code': 0, 'exe': executable_identity, 'mode': mode,
                'inputs': fixture, 'database_before': database, 'database_after': database,
                'profile_before': {'synthetic_accepted_profile': True},
                'profile_restored': True, 'default_directory_restored': True,
            }
            shell.save(observation_folder / 'report.json', observed)
            if scenario == 'returned-primary-report-must-match-retained-bytes':
                observed = copy.deepcopy(observed)
                observed['profile_before']['synthetic_return_value_only'] = True
            return observed

        synthetic_observe._p7_prefix_wrapper = True
        error = None
        try:
            shell._active_startup = shell._active_role = None
            shell._unsafe_role = False
            shell._startup_admission = None
            shell._startup_early_failure = None
            with mock.patch.object(shell, 'Registry', return_value=registry), \
                 mock.patch.object(shell.subprocess, 'Popen',
                                   side_effect=AssertionError('portable startup guard attempted Popen')) as blocked_popen:
                sequence = shell.StartupSequence(api, folder)
                for index in range(4):
                    sequence.admission.begin(*order[index])
                    row = record(index)
                    sequence.admission.complete(row, shell.identity(shell.raw_json(row)))
                sequence.save()
                seed_path = sequence.directory / 'seed.json'
                if scenario == 'existing-seed-file-cannot-be-replaced':
                    collision_bytes = b'{"SYNTHETIC":"preexisting file must remain literal"}\n'
                    seed_path.write_bytes(collision_bytes)
                else:
                    actual_seed = sequence.seed()
                    assert shell.file_identity(seed_path) == sequence.admission.state['seed']
                    if scenario == 'mutated-immutable-seed-blocks-observation':
                        changed_seed = copy.deepcopy(actual_seed)
                        changed_seed['packet']['trees'][shell.COMMON] = tree([value('SyntheticSeed', 3, b'forged')])
                        shell.save(seed_path, changed_seed)
                if scenario == 'readonly-VIEWS-before-entry-blocks-write':
                    drift_views()
                if scenario not in ('existing-seed-file-cannot-be-replaced',
                                    'mutated-immutable-seed-blocks-observation'):
                    set_common(b'SYNTHETIC BEFORE HOT ENTRY')
                if scenario == 'failed-COMMON-restore-remains-failed':
                    registry.fail_at = 2  # Entry restore succeeds; the independent after-app restore fails.
                shell._startup_admission = sequence
                wrapped = shell.wrap_startup(api, synthetic_observe)
                try:
                    wrapped(executable, mode, observation_folder, work, fixture, 96)
                except (AssertionError, ValueError, FileExistsError) as caught:
                    error = caught
                saved_admission = shell.load(sequence.directory / 'admission.json')
                assert saved_admission == sequence.admission.state
                role_path = sequence.directory / 'roles' / role_name / mode / 'role.json'
                saved_role = shell.load(role_path) if role_path.exists() else None
                if scenario == 'normal-hot-context':
                    assert error is None and calls == ['SYNTHETIC_OBSERVATION']
                    assert saved_role['status'] == 'PASS' and saved_role['seed_restored'] is True
                    assert len(saved_admission['completed']) == 5 and saved_admission['failure'] is None
                    assert saved_admission['completed'][-1]['receipt'] == shell.file_identity(role_path)
                    assert registry.tree(shell.COMMON) == packet['trees'][shell.COMMON]
                    assert len(registry.writes) == 2
                    result = 'PASS_SYNTHETIC_RUNTIME_BOUNDARY'
                else:
                    assert error is not None and saved_admission['status'] == 'FAILED'
                    assert saved_admission['failure'] and shell._startup_early_failure
                    calls_before, writes_before = list(calls), list(registry.writes)
                    try:
                        wrapped(executable, order[5][0], folder / order[5][1] / order[5][0], work, fixture, 96)
                    except AssertionError:
                        pass
                    else:
                        raise AssertionError('a failed startup sequence admitted a later old-loop call')
                    assert calls == calls_before and registry.writes == writes_before
                    assert sequence.admission.state == saved_admission
                    if scenario in ('readonly-VIEWS-before-entry-blocks-write',
                                    'mutated-immutable-seed-blocks-observation',
                                    'existing-seed-file-cannot-be-replaced'):
                        assert calls == [] and registry.writes == []
                    else:
                        assert calls == ['SYNTHETIC_OBSERVATION'] and saved_role['status'] == 'FAIL'
                    if scenario in ('observation-failure-restores-seed',
                                    'readonly-VIEWS-after-app-still-restores-COMMON',
                                    'returned-primary-report-must-match-retained-bytes'):
                        assert registry.tree(shell.COMMON) == packet['trees'][shell.COMMON]
                        assert len(registry.writes) == 2
                    elif scenario == 'unproved-held-death-blocks-restore':
                        assert len(registry.writes) == 1 and shell._unsafe_role is True
                        assert registry.tree(shell.COMMON) != packet['trees'][shell.COMMON]
                        assert saved_role.get('seed_restored') is not True and saved_role['cleanup_error']
                    elif scenario == 'failed-COMMON-restore-remains-failed':
                        assert len(registry.writes) == 2 and registry.tree(shell.COMMON) != packet['trees'][shell.COMMON]
                        assert saved_role.get('seed_restored') is not True and saved_role['cleanup_error']
                    elif scenario == 'existing-seed-file-cannot-be-replaced':
                        assert seed_path.read_bytes() == collision_bytes
                    if scenario.startswith('readonly-VIEWS-'):
                        assert registry.tree(shell.VIEWS[0]) != packet['trees'][shell.VIEWS[0]]
                    result = 'REJECTED_SYNTHETIC_RUNTIME_BOUNDARY'
                assert blocked_popen.call_count == 0
                assert shell._active_startup is None and shell._active_role is None
                cleanup_summaries.append({
                    'scenario': scenario, 'result': result, 'synthetic_observer_calls': len(calls),
                    'registry_write_attempts': len(registry.writes),
                    'common_equals_seed': registry.tree(shell.COMMON) == packet['trees'][shell.COMMON],
                    'admission_status': saved_admission['status'],
                    'actual_seed_file': shell.file_identity(seed_path),
                    'role_status': saved_role['status'] if saved_role else None,
                    'product_launches': 0, 'Win32_calls': 0,
                    'actual_capture_preparation_exercised': False,
                })
                results.append({'case': 'startup-context-' + scenario, 'result': result})
        finally:
            for name, previous in original_globals.items():
                setattr(shell, name, previous)
    shell.save(directory / 'synthetic-cleanup-results.json', cleanup_summaries)
    assert len(cleanup_summaries) == 9

    assert len(results) - first_result == 39, 'all focused startup seed/cleanup controls'


def startup_mru_output_controls(out, results, phases):
    """Actual MRU validators/cleanup with an explicit synthetic Win32 boundary."""
    from types import SimpleNamespace
    from unittest import mock
    import time

    first_result = len(results)
    directory = out / 'startup-mru-output-synthetic'; directory.mkdir()
    packet = synthetic_startup_packet()
    sid = packet['sid']
    seed_tree = packet['trees'][shell.STARTUP_MRU_ROOT]
    swapped = '0100000000000000ffffffff'
    writes_allowed = {'product_launches': 0, 'Win32_calls': 0, 'real_registry_writes': 0}

    def changed_mru(source, encoded=swapped):
        altered = copy.deepcopy(source)
        root = altered['trees'][shell.STARTUP_MRU_ROOT]
        next(row for row in root['keys'][0]['values'] if row['name'] == shell.STARTUP_MRU_NAME)['hex'] = encoded
        return altered

    def reject(name, action):
        try: action()
        except AssertionError: pass
        else: raise AssertionError(('invalid startup MRU contract accepted', name))
        results.append({'case': 'startup-MRU-' + name, 'result': 'REJECTED_SYNTHETIC_CONTRACT'})

    def metadata(index, seed_identity=None, executable=None):
        mode, role = shell.STARTUP_ORDER[index]
        process = {'pid': 6100 + index, 'creation_filetime': 100000 + index * 1000}
        row = {'schema': shell.STARTUP_SCHEMA, 'policy': shell.STARTUP_POLICY,
            'status': 'PASS', 'phase': 'startup-shell', 'mode': mode, 'role': role, 'sid': sid,
            'kind': 'STARTUP_HOT_ROLE' if index >= 4 else 'STARTUP_COLD_TRACE',
            'normal_observe_return': True, 'primary_status': 'OBSERVED',
            'profile_entry': None, 'profile_restored_snapshot': None,
            'profile_restored': True, 'default_directory_restored': True,
            'process': process,
            'cleanup': {'identity': copy.deepcopy(process), 'wait': 'WAIT_OBJECT_0', 'exit_code': 0},
            'joined_process_times': {'creation_filetime': process['creation_filetime'],
                'exit_filetime': process['creation_filetime'] + 400, 'kernel_filetime': 10, 'user_filetime': 20},
            'primary_report': shell.identity(('SYNTHETIC primary metadata ' + str(index)).encode()),
            'exe': executable or shell.identity(('SYNTHETIC ' + role + ' non-PE bytes').encode())}
        if index >= 4:
            row.update(seed=copy.deepcopy(seed_identity), seed_restored=True, preparation_checked=True,
                preparation={'process': copy.deepcopy(process)}, mru_restored=True,
                mru_restore=shell.identity(b'SYNTHETIC metadata-only MRU journal'))
        return row

    def cold_admission():
        admission = shell.StartupAdmission(sid)
        for index in range(4):
            row = metadata(index)
            admission.begin(*shell.STARTUP_ORDER[index])
            admission.complete(row, shell.identity(shell.raw_json(row)))
        seed = admission.establish_seed(copy.deepcopy(packet))
        return admission, seed

    admission, seed = cold_admission()
    rows = [{'mode': mode, 'role': role, 'post-preparation': changed_mru(packet),
             'after-app': copy.deepcopy(packet)} for mode, role in shell.STARTUP_ORDER[4:]]
    for index, row in enumerate(rows):
        for stage in ('post-preparation', 'after-app'):
            row[stage]['trees'][shell.COMMON] = tree([value('SyntheticOutput', 3, bytes([index]))])
    before_seed = shell.raw_json(seed)
    matrix = shell.verify_startup_view_outputs(seed, rows)
    assert matrix['exact_full_views_pairs'] == 12
    assert all(len(matrix['stages'][stage]) == 6 for stage in ('post-preparation', 'after-app'))
    assert matrix['includes_raw_MRU_bytes'] is True and matrix['output_replaces_next_input'] is False
    assert shell.raw_json(seed) == before_seed
    results.append({'case': 'startup-MRU-two-full-output-matrices-without-promoting-output',
                    'result': 'PASS_SYNTHETIC_CONTRACT', 'pairs': 12})

    for stage in ('before', 'start', 'restored'):
        reject('changed-input-' + stage,
               lambda stage=stage: shell.verify_startup_packet(seed, changed_mru(packet), stage))

    malformed = []
    missing = copy.deepcopy(packet)
    root_values = missing['trees'][shell.STARTUP_MRU_ROOT]['keys'][0]['values']
    root_values[:] = [row for row in root_values if row['name'] != shell.STARTUP_MRU_NAME]
    malformed.append(('missing-owned-value', missing))
    wrong_type = copy.deepcopy(packet)
    next(row for row in wrong_type['trees'][shell.STARTUP_MRU_ROOT]['keys'][0]['values']
         if row['name'] == shell.STARTUP_MRU_NAME)['type'] = 0
    malformed.append(('wrong-owned-value-type', wrong_type))
    malformed.extend([
        ('missing-terminal-sentinel', changed_mru(packet, '000000000100000000000000')),
        ('duplicate-ID', changed_mru(packet, '0000000000000000ffffffff')),
        ('new-ID', changed_mru(packet, '0000000002000000ffffffff')),
    ])
    for name, bad in malformed:
        reject(name, lambda bad=bad: shell.verify_startup_packet(seed, bad, 'after-app'))
    other_mru = changed_mru(packet)
    other_mru['trees'][shell.STARTUP_MRU_ROOT]['keys'][0]['values'][0]['hex'] = b'changed item bytes'.hex()
    reject('nonowned-BagMRU-field', lambda: shell.verify_startup_packet(seed, other_mru, 'after-app'))
    bags = changed_mru(packet)
    bags['trees'][shell.VIEWS[0]] = tree([value('SyntheticView', 4, b'\x01\0\0\0')], root=shell.VIEWS[0])
    reject('Bags-field', lambda: shell.verify_startup_packet(seed, bags, 'post-preparation'))
    for stage in ('post-preparation', 'after-app'):
        mismatch = copy.deepcopy(rows)
        replacement = packet if stage == 'post-preparation' else changed_mru(packet)
        mismatch[1][stage]['trees'][shell.STARTUP_MRU_ROOT] = copy.deepcopy(replacement['trees'][shell.STARTUP_MRU_ROOT])
        reject('valid-permutation-differs-in-' + stage,
               lambda mismatch=mismatch: shell.verify_startup_view_outputs(seed, mismatch))
    reject('missing-fourth-output', lambda: shell.verify_startup_view_outputs(seed, rows[:-1]))
    reordered = copy.deepcopy(rows); reordered[0], reordered[1] = reordered[1], reordered[0]
    reject('reordered-output-roles', lambda: shell.verify_startup_view_outputs(seed, reordered))
    retained_error = metadata(4, admission.state['seed']); retained_error['cleanup_attempt_errors'] = []
    reject('recorded-cleanup-error-even-empty',
           lambda: shell.verify_startup_normal_record(retained_error, *shell.STARTUP_ORDER[4], sid))

    class MruRegistry(MemoryRegistry):
        """Only Win32 storage/process primitives are fake; cleanup bodies are real."""
        def __init__(self, initial=None):
            super().__init__((initial or packet)['trees'][shell.COMMON])
            self.trees.update({root: copy.deepcopy((initial or packet)['trees'][root]) for root in shell.VIEWS})
            self.handles, self.tree_reads = {}, []
            self.mru_behavior, self.fail_common = 'normal', False

        def tree(self, root):
            self.tree_reads.append(root)
            return super().tree(root)

        def handle(self, root, relative='', access=0x20019):
            if root == shell.COMMON: return super().handle(root, relative, access)
            assert root == shell.STARTUP_MRU_ROOT and relative == '' and access == 2
            assert self.trees[root]['exists']
            return ('SYNTHETIC_MRU_HANDLE', '')

        def set_value(self, handle, name, reserved, kind, buffer, size):
            if not isinstance(handle, tuple):
                if self.fail_common:
                    self.write(('common-failed', handle, name)); return 5
                return super().set_value(handle, name, reserved, kind, buffer, size)
            assert handle == ('SYNTHETIC_MRU_HANDLE', '') and name == shell.STARTUP_MRU_NAME
            assert reserved == 0 and kind == 3
            self.write(('mru-set', name, kind, size))
            if self.mru_behavior == 'error-before': return 5
            if self.mru_behavior == 'discard': return 0
            next(row for row in self.trees[shell.STARTUP_MRU_ROOT]['keys'][0]['values']
                 if row['name'] == name)['hex'] = ctypes.string_at(buffer, size).hex()
            if self.mru_behavior == 'foreign-Bags':
                self.trees[shell.VIEWS[0]] = tree([value('Unexpected', 3, b'changed')], root=shell.VIEWS[0])
            return 5 if self.mru_behavior == 'error-after' else 0

        def process(self, process):
            assert self.handles[process._handle] is process
            return copy.deepcopy(process.identity)

        def wait(self, handle, milliseconds):
            assert milliseconds == 0
            return 0 if self.handles[int(handle.value)].signaled else 258

        def process_times(self, handle, *pointers):
            process = self.handles[int(handle.value)]
            numbers = (process.identity['creation_filetime'], process.exit_filetime, 10, 20)
            for pointer, number in zip(pointers, numbers):
                target = ctypes.cast(pointer, ctypes.POINTER(shell.W.FILETIME)).contents
                target.dwLowDateTime, target.dwHighDateTime = number & 0xffffffff, number >> 32
            return True

        def dead(self, process):
            assert self.wait(shell.W.HANDLE(int(process._handle)), 0) == 0
            return {'identity': self.process(process), 'wait': 'WAIT_OBJECT_0', 'exit_code': process.exit_code}

    writer_folder = directory / 'actual-single-value-writer'; writer_folder.mkdir()
    writer = MruRegistry(changed_mru(packet))
    initial = writer.tree(shell.STARTUP_MRU_ROOT)
    journal = writer_folder / 'restore.json'
    writer.restore_startup_mru(seed_tree, journal, initial)
    proof = shell.verify_startup_mru_restore(journal, seed_tree, initial)
    assert proof['writes'] == 1 and writer.tree(shell.STARTUP_MRU_ROOT) == seed_tree
    assert writer.writes == [('mru-set', shell.STARTUP_MRU_NAME, 3, 12)]
    noop = writer_folder / 'noop.json'
    writer.restore_startup_mru(seed_tree, noop, seed_tree)
    assert shell.verify_startup_mru_restore(noop, seed_tree, seed_tree)['writes'] == 0
    assert len(writer.writes) == 1
    results.append({'case': 'startup-MRU-real-writer-one-existing-value-and-noop-journal',
                    'result': 'PASS_SYNTHETIC_WIN32_BOUNDARY', **writes_allowed})
    stale = MruRegistry(packet)
    reject('writer-stale-expected-current',
           lambda: stale.restore_startup_mru(seed_tree, writer_folder / 'stale.json', initial))
    assert stale.writes == []
    discarded = MruRegistry(changed_mru(packet)); discarded.mru_behavior = 'discard'
    reject('writer-success-without-readback',
           lambda: discarded.restore_startup_mru(seed_tree, writer_folder / 'discard.json', initial))
    assert len(discarded.writes) == 1 and shell.load(writer_folder / 'discard.json')['restored'] is False
    errored = MruRegistry(changed_mru(packet)); errored.mru_behavior = 'error-after'
    reject('writer-error-not-promoted-by-applied-bytes',
           lambda: errored.restore_startup_mru(seed_tree, writer_folder / 'error-after.json', initial))
    assert errored.tree(shell.STARTUP_MRU_ROOT) == seed_tree
    assert shell.load(writer_folder / 'error-after.json')['restored'] is False
    for name in ('forged-target', 'missing-event', 'boolean-operation-count'):
        path = writer_folder / (name + '.json')
        altered = shell.load(journal)
        event_bytes = journal.with_suffix('.operations.jsonl').read_bytes()
        if name == 'forged-target': altered['target'] = shell.identity(b'SYNTHETIC foreign target')
        elif name == 'missing-event': event_bytes = b''
        else: altered['completed_operations'] = True
        shell.save(path, altered); path.with_suffix('.operations.jsonl').write_bytes(event_bytes)
        reject('replay-' + name, lambda path=path: shell.verify_startup_mru_restore(path, seed_tree, initial))

    original_globals = {name: getattr(shell, name) for name in (
        '_active_startup', '_active_role', '_unsafe_role', '_startup_admission', '_startup_early_failure')}
    runtime_results = []
    contexts = ('normal-permutation', 'primary-plus-COMMON-restore-failure',
                'MRU-error-after-applied-bytes', 'unproved-held-death', 'after-app-retention-failure')
    real_save = shell.save
    with mock.patch.object(shell.subprocess, 'Popen', side_effect=AssertionError('MRU guards cannot launch products')) as blocked:
        try:
            for scenario in contexts:
                case = directory / ('context-' + scenario); case.mkdir()
                work = case / 'workspace'; work.mkdir()
                executable = case / 'not-an-executable.bin'; executable.write_bytes(b'SYNTHETIC NEVER EXECUTED')
                exe_id = shell.file_identity(executable)
                registry = MruRegistry()
                process = SimpleNamespace(args=[str(executable)], _handle=8614,
                    identity={'pid': 6104, 'creation_filetime': 104000}, exit_filetime=104400,
                    signaled=scenario != 'unproved-held-death', exit_code=0)
                registry.handles[process._handle] = process
                api = SimpleNamespace(FINAL_PHASES=phases, ui=SimpleNamespace(registry_snapshot=lambda: None))
                shell.save(case / 'shell-environment/owner.json',
                    {'status': 'RUNNING', 'current_phase': 'startup-shell', 'sid': sid, 'workspace': str(work)})
                shell.save(case / 'build.json', {role: {'exe': exe_id, 'ordinary_executable': True,
                    'observer_additions': False} for role in ('original', 'native')})
                fixture = {'jpeg': shell.identity(b'SYNTHETIC JPEG'), 'concatenated': shell.identity(b'SYNTHETIC joined')}
                database = shell.identity(b'SYNTHETIC database')
                mode, role_name = shell.STARTUP_ORDER[4]
                observed_folder = case / role_name / mode
                calls = []

                def synthetic_observe(exe, mode_arg, folder_arg, work_arg, fixture_arg, dpi):
                    assert (exe, mode_arg, folder_arg, work_arg, fixture_arg, dpi) == (
                        executable, mode, observed_folder, work, fixture, 96)
                    calls.append('SYNTHETIC_OBSERVATION')
                    active = shell._active_startup
                    active.bind(process)
                    active.report['preparation'] = {'process': copy.deepcopy(process.identity)}
                    active.report['preparation_checked'] = True
                    registry.trees[shell.COMMON] = tree([value('SyntheticSeed', 3, b'product output')])
                    registry.trees[shell.STARTUP_MRU_ROOT] = changed_mru(packet)['trees'][shell.STARTUP_MRU_ROOT]
                    if scenario == 'primary-plus-COMMON-restore-failure':
                        registry.fail_common = True
                        raise ValueError('SYNTHETIC primary RGB failure preserved independently')
                    if scenario == 'MRU-error-after-applied-bytes': registry.mru_behavior = 'error-after'
                    observed = {'status': 'OBSERVED', 'exit_code': 0, 'exe': exe_id, 'mode': mode,
                        'inputs': fixture, 'database_before': database, 'database_after': database,
                        'profile_before': {'synthetic': True},
                        'profile_restored': True, 'default_directory_restored': True}
                    shell.save(observed_folder / 'report.json', observed)
                    return observed

                synthetic_observe._p7_prefix_wrapper = True
                def save_with_one_failure(path, data):
                    if scenario == 'after-app-retention-failure' and Path(path).name == 'after-app.json':
                        raise OSError('SYNTHETIC retained after-app file write failed')
                    return real_save(path, data)

                shell._active_startup = shell._active_role = None
                shell._unsafe_role = False
                shell._startup_admission = None
                shell._startup_early_failure = None
                with mock.patch.object(shell, 'Registry', return_value=registry):
                    sequence = shell.StartupSequence(api, case)
                    for index in range(4):
                        row = metadata(index, executable=exe_id)
                        sequence.admission.begin(*shell.STARTUP_ORDER[index])
                        sequence.admission.complete(row, shell.identity(shell.raw_json(row)))
                    sequence.save(); sequence.seed()
                    shell._startup_admission = sequence
                    wrapped = shell.wrap_startup(api, synthetic_observe)
                    error = None
                    with mock.patch.object(shell, 'save', side_effect=save_with_one_failure):
                        try: wrapped(executable, mode, observed_folder, work, fixture, 96)
                        except (AssertionError, ValueError, OSError) as caught: error = caught
                    record_path = sequence.directory / 'roles' / role_name / mode / 'role.json'
                    record = shell.load(record_path)
                    if scenario == 'normal-permutation':
                        assert error is None and record['status'] == 'PASS'
                        assert record['after_app_registry']['readonly_views_equal'] is False
                        assert record['after_app_registry']['readonly_remainder_equal'] is True
                        assert sequence.admission.state['completed'][-1]['receipt'] == shell.file_identity(record_path)
                        result = 'PASS_SYNTHETIC_RUNTIME_BOUNDARY'
                    else:
                        assert error is not None and record['status'] == 'FAIL'
                        assert sequence.admission.state['status'] == 'FAILED'
                        before_calls, before_writes = list(calls), list(registry.writes)
                        try: wrapped(executable, mode, case / 'native' / mode, work, fixture, 96)
                        except AssertionError: pass
                        else: raise AssertionError('a failed MRU context allowed the next role')
                        assert calls == before_calls and registry.writes == before_writes
                        result = 'REJECTED_SYNTHETIC_RUNTIME_BOUNDARY'
                    if scenario != 'unproved-held-death':
                        assert registry.tree(shell.STARTUP_MRU_ROOT) == seed_tree
                        assert len([row for row in registry.writes if row[0] == 'mru-set']) == 1
                    else:
                        assert registry.tree(shell.STARTUP_MRU_ROOT) != seed_tree and registry.writes == []
                        assert shell._unsafe_role is True
                    if scenario == 'primary-plus-COMMON-restore-failure':
                        assert 'SYNTHETIC primary RGB failure' in record['error'] and record['cleanup_error']
                        assert record['mru_restored'] is True and record.get('seed_restored') is not True
                        assert any(row['stage'] == 'COMMON-restore' for row in record['cleanup_attempt_errors'])
                    elif scenario == 'MRU-error-after-applied-bytes':
                        assert record['mru_restored'] is False and record.get('seed_restored') is not True
                        assert registry.tree(shell.COMMON) == packet['trees'][shell.COMMON]
                    elif scenario == 'after-app-retention-failure':
                        assert any(row['stage'] == 'after-app-retention' for row in record['cleanup_attempt_errors'])
                        assert registry.tree(shell.COMMON) == packet['trees'][shell.COMMON]
                    runtime_results.append({'case': scenario, 'status': record['status'],
                        'admission': sequence.admission.state['status'], 'writes': registry.writes, **writes_allowed})
                    results.append({'case': 'startup-MRU-context-' + scenario, 'result': result})

            # The actual fixed preparation method writes its output packet
            # before the real strict repeated-Open comparator throws.
            case = directory / 'post-preparation-before-RGB-failure'; case.mkdir()
            preparation_folder = case / 'shell-preparation'; preparation_folder.mkdir()
            (preparation_folder / 'first.raw').write_bytes(b'SYNTHETIC complete raw A')
            (preparation_folder / 'second.raw').write_bytes(b'SYNTHETIC complete raw B')
            process = SimpleNamespace()
            process_id = {'pid': 7100, 'creation_filetime': 500000}
            preparation = {'status': 'PREPARED', 'process': process_id,
                'started_monotonic': time.monotonic() - 1.0, 'finished_monotonic': time.monotonic(),
                'states': {name: {'state': {'synthetic_controls': True}, 'samples': [{'file': filename}]}
                           for name, filename in (('open-1-initial', 'first.raw'), ('open-2-initial', 'second.raw'))}}
            shell.save(preparation_folder / 'report.json', preparation)
            link = {'directory': 'shell-preparation', 'process': process_id,
                    'report': shell.file_identity(preparation_folder / 'report.json')}
            registry = MruRegistry(changed_mru(packet))
            role = SimpleNamespace(hot=True, process_handle=process, directory=case / 'role', registry=registry,
                seed=seed, report={'process': process_id, 'preparation': link})
            role.directory.mkdir()
            probe = SimpleNamespace(folder=case, process=process, report={'shell_process_preparation': link})
            shell._active_startup = shell._active_role = role
            reject('post-preparation-retained-before-strict-RGB-failure',
                   lambda: shell.finish_startup_preparation(SimpleNamespace(), probe))
            observed_packet = shell.load(role.directory / 'post-preparation.json')
            assert observed_packet == changed_mru(packet) and registry.writes == []
            assert shell.load(role.directory / 'role.json')['post_preparation_registry']['packet'] == shell.identity(shell.raw_json(observed_packet))
            assert 'preparation_checked' not in role.report
            shell._active_startup = shell._active_role = None

            def scope_fixture(name, phase_status='FAIL', initial=None):
                case = directory / ('scope-' + name); case.mkdir()
                parent = case / 'shell-environment'; parent.mkdir()
                startup = parent / 'startup'; startup.mkdir()
                state = shell.StartupAdmission(sid)
                local_seed = None
                for index, (mode, role_name) in enumerate(shell.STARTUP_ORDER):
                    if index == 4:
                        local_seed = state.establish_seed(copy.deepcopy(packet))
                        shell.save(startup / 'seed.json', local_seed)
                        if phase_status == 'FAIL':
                            state.begin(mode, role_name)
                            state.fail('SYNTHETIC failed first hot observation; parent cleanup only')
                            break
                    row = metadata(index, state.state['seed'])
                    path = startup / 'roles' / role_name / mode / 'role.json'
                    shell.save(path, row)
                    state.begin(mode, role_name); state.complete(row, shell.file_identity(path))
                shell.save(startup / 'admission.json', state.state)
                registry = MruRegistry(initial)
                runner = SimpleNamespace(_handle=9010, identity={'pid': 9010, 'creation_filetime': 90000},
                    signaled=True, exit_filetime=220000, exit_code=0 if phase_status == 'PASS' else 1)
                registry.handles[runner._handle] = runner
                created = 'JPEGsnoopNativeUi_9010_17'
                desktop = case / 'desktop-startup-shell.jsonl'
                items = {'created': created, 'input_active': created, 'input_before': 'Default',
                    'input_restored': 'Default', 'owned_cleanup_processes_remaining': '0',
                    'owned_cleanup_error': '0', 'owned_cleanup_terminated': '0', 'cleanup_error': '0',
                    'observer_exit': '0', 'owned_processes_remaining': '0'}
                desktop.write_bytes(b''.join(shell.raw_json({key: item}) for key, item in items.items()))
                phase = {'phase': 'startup-shell', 'status': phase_status, 'joined': True,
                    'runner_identity': runner.identity, 'runner_dead': registry.dead(runner),
                    'desktop': shell.file_identity(desktop)}
                return case, parent, startup, registry, runner, desktop, phase, local_seed

            scope_cases = ('normal-noop', 'failed-phase-drift-restored', 'unproved-drain',
                'mutated-seed', 'incomplete-seed-admission', 'mutated-cold-receipt',
                'foreign-field-during-restore', 'normal-phase-late-drift', 'error-after-applied-bytes')
            for name in scope_cases:
                phase_status = 'PASS' if name in ('normal-noop', 'normal-phase-late-drift') else 'FAIL'
                use_drift = name in ('failed-phase-drift-restored', 'foreign-field-during-restore',
                                    'normal-phase-late-drift', 'error-after-applied-bytes')
                case, parent, startup, registry, runner, desktop, phase, local_seed = scope_fixture(
                    name, phase_status, changed_mru(packet) if use_drift else packet)
                if name == 'unproved-drain': phase['joined'] = False; runner.signaled = False
                elif name == 'mutated-seed':
                    changed = shell.load(startup / 'seed.json')
                    changed['packet'] = changed_mru(changed['packet'])
                    shell.save(startup / 'seed.json', changed)
                elif name == 'incomplete-seed-admission':
                    changed = shell.load(startup / 'admission.json')
                    changed.update(status='RUNNING', completed=changed['completed'][:4],
                                   active=None, seed=None, failure=None)
                    shell.save(startup / 'admission.json', changed)
                elif name == 'mutated-cold-receipt':
                    path = startup / 'roles/original/shell-cold/role.json'
                    changed = shell.load(path); changed['exe'] = shell.identity(b'SYNTHETIC foreign bytes')
                    shell.save(path, changed)
                elif name == 'foreign-field-during-restore': registry.mru_behavior = 'foreign-Bags'
                elif name == 'error-after-applied-bytes': registry.mru_behavior = 'error-after'
                registry.tree_reads.clear()
                original_phase = copy.deepcopy(phase)
                summary = shell.finish_startup_mru_scope(registry, parent, phase, runner, desktop)
                retained = shell.load(startup / 'scope-cleanup.json')
                assert phase == original_phase and summary['report'] == shell.file_identity(startup / 'scope-cleanup.json')
                if name == 'normal-noop':
                    assert summary['status'] == 'RESTORED_NO_DRIFT' and registry.writes == []
                    owner = {'sid': sid, 'startup_mru_cleanup': summary, 'phase_results': [phase]}
                    assert shell.verify_startup_mru_scope(case, owner, local_seed) == summary
                    result = 'PASS_SYNTHETIC_RUNTIME_BOUNDARY'
                else:
                    assert summary['status'].startswith('FAIL')
                    result = 'REJECTED_SYNTHETIC_RUNTIME_BOUNDARY'
                if name in ('unproved-drain', 'mutated-seed', 'incomplete-seed-admission', 'mutated-cold-receipt'):
                    assert registry.tree_reads == [] and registry.writes == []
                    assert retained['restore'] is None and retained['error']
                if name in ('failed-phase-drift-restored', 'normal-phase-late-drift'):
                    assert summary['status'] == 'FAIL_DRIFT_RESTORED'
                    assert retained['unexpected_parent_drift'] is True
                    assert registry.tree(shell.STARTUP_MRU_ROOT) == seed_tree and retained['restore']['writes'] == 1
                if name == 'foreign-field-during-restore':
                    assert registry.tree(shell.STARTUP_MRU_ROOT) == seed_tree
                    assert registry.tree(shell.VIEWS[0]) != packet['trees'][shell.VIEWS[0]] and retained['error']
                if name == 'error-after-applied-bytes':
                    assert registry.tree(shell.STARTUP_MRU_ROOT) == seed_tree
                    assert retained['restore_error'] and retained['after'] and retained['status'] == 'FAIL'
                results.append({'case': 'startup-MRU-parent-scope-' + name, 'result': result})
            assert blocked.call_count == 0
        finally:
            for name, previous in original_globals.items(): setattr(shell, name, previous)
    shell.save(directory / 'synthetic-runtime-results.json', {
        'scope': 'PORTABLE_MRU_CONTRACT_WITH_SYNTHETIC_WIN32_BOUNDARY', **writes_allowed,
        'actual_capture_parser_exercised': False, 'cases': runtime_results})
    assert len(results) - first_result == 38, 'all new startup MRU output/cleanup controls'


def failed_open_prefix_profile_controls(out, results):
    """Use actual admission on synthetic retained files; no product/registry."""
    first_result = len(results)
    workspace = r'C:\SYNTHETIC\workspace'
    shared = shell.PureWindowsPath(workspace) / 'shortcut-fixture'
    target_bytes = b'SYNTHETIC JPEG FIXTURE BYTES; NOT AN IMAGE-DECODE TEST'
    link_bytes = bytes.fromhex('4c0000000114020000000000c000000000000046') + b'\0' * 57
    fixture_root = out / 'failed-open-prefix-profile-synthetic'
    fixture_root.mkdir()

    def plain_profile():
        return {'values': [], 'keys': {
            'Coach': {'keys': {}, 'values': [
                {'name': 'DecodeIdct', 'type': 4, 'value': 0},
                {'name': 'ReprocessAuto', 'type': 4, 'value': 0}]},
            'General': {'keys': {}, 'values': [
                {'name': 'DbSubmitNet', 'type': 4, 'value': 0},
                {'name': 'EulaAccepted', 'type': 4, 'value': 1},
                {'name': 'UpdateAuto', 'type': 4, 'value': 0},
                {'name': 'UserDbPath', 'type': 1, 'value': workspace + '\\database\\'}]}}}

    def make_case(name):
        folder = fixture_root / name
        directory = folder / 'shortcut-fixture'
        directory.mkdir(parents=True)
        (directory / 'shortcut-target.jpg').write_bytes(target_bytes)
        (directory / 'owned-image-shortcut.lnk').write_bytes(link_bytes)
        fixture = {
            'method': 'IShellLinkW SetPath/GetPath and IPersistFile Save',
            'hresults': dict.fromkeys(('initialize', 'create', 'set_path', 'get_path', 'persist', 'save'), 0),
            'target': {'path': str(shared / 'shortcut-target.jpg'),
                       'raw': shell.identity(target_bytes), 'mtime_ns': 1000000001},
            'shortcut': {'path': str(shared / 'owned-image-shortcut.lnk'),
                         'raw': shell.identity(link_bytes), 'mtime_ns': 1000000002}}
        prefix = plain_profile()
        profile = copy.deepcopy(prefix)
        profile['keys']['Recent File List'] = {'keys': {}, 'values': [
            {'name': 'File1', 'type': 1, 'value': fixture['shortcut']['path']}]}
        observed = {'mode': 'failed-open', 'profile_before': profile,
                    'application_results': {'shortcut_fixture': fixture},
                    'inputs': {'jpeg': shell.identity(target_bytes)}}
        shell.save(directory / 'creation.json', fixture)
        return {'folder': folder, 'directory': directory, 'prefix': prefix,
                'observed': observed, 'mode': 'failed-open'}

    def call(case):
        return shell.verify_prefix_application_profile(case['mode'], case['prefix'],
            case['observed'], case['folder'], workspace)

    def fixture(case):
        return case['observed']['application_results']['shortcut_fixture']

    def repin_creation(case):
        shell.save(case['directory'] / 'creation.json', fixture(case))

    def reject(name, mutate, exception=AssertionError):
        case = make_case(name)
        mutate(case)
        try:
            call(case)
        except exception:
            pass
        else:
            raise AssertionError(('malformed failed-open/profile evidence accepted', name))
        results.append({'case': name, 'result': 'REJECTED_SYNTHETIC_RETAINED_FIXTURE'})

    pair = [make_case('accepted-' + role) for role in ('original', 'native')]
    for case in pair:
        before = shell.raw_json({'prefix': case['prefix'], 'observed': case['observed']})
        assert call(case) is None
        assert before == shell.raw_json({'prefix': case['prefix'], 'observed': case['observed']})
    assert shell.raw_json(pair[0]['observed']['profile_before']) == shell.raw_json(pair[1]['observed']['profile_before'])
    results.append({'case': 'declared-failed-open-shortcut-full-profile-both-roles',
                    'result': 'PASS_SYNTHETIC_RETAINED_FIXTURE', 'actual_helper_calls': 2,
                    'product_launches': 0, 'Win32_calls': 0, 'JPEG_or_LNK_execution': False})

    others = [mode for mode in shell.MODES if mode != 'failed-open']
    assert len(others) == 11
    for mode in others:
        profile = plain_profile()
        assert shell.verify_prefix_application_profile(mode, profile,
            {'mode': mode, 'profile_before': copy.deepcopy(profile)},
            fixture_root / 'unused-no-fixture-required', workspace) is None
    assert not (fixture_root / 'unused-no-fixture-required').exists()
    results.append({'case': 'eleven-other-modes-retain-complete-plain-prefix-profile',
                    'result': 'PASS_SYNTHETIC_METADATA', 'actual_helper_calls': 11, 'modes': others})

    reject('failed-open-missing-declared-MRU-subtree',
           lambda case: case['observed']['profile_before']['keys'].pop('Recent File List'))
    reject('failed-open-extra-MRU-File2',
           lambda case: case['observed']['profile_before']['keys']['Recent File List']['values'].append(
               {'name': 'File2', 'type': 1, 'value': str(shared / 'shortcut-target.jpg')}))
    reject('failed-open-MRU-type-bool-is-not-REG_SZ-integer',
           lambda case: case['observed']['profile_before']['keys']['Recent File List']['values'][0].update(type=True))
    reject('failed-open-MRU-File1-wrong-literal-path',
           lambda case: case['observed']['profile_before']['keys']['Recent File List']['values'][0].update(
               value=str(shared / 'shortcut-target.jpg')))
    reject('failed-open-unrelated-General-value-drift',
           lambda case: case['observed']['profile_before']['keys']['General']['values'][0].update(value=1))
    reject('failed-open-extra-profile-root-value',
           lambda case: case['observed']['profile_before']['values'].append(
               {'name': 'Unexpected', 'type': 4, 'value': 0}))
    reject('failed-open-prefix-must-remain-plain-without-MRU',
           lambda case: case['prefix']['keys'].update({'Recent File List': copy.deepcopy(
               case['observed']['profile_before']['keys']['Recent File List'])}))
    reject('failed-open-missing-shortcut-fixture-metadata',
           lambda case: case['observed']['application_results'].pop('shortcut_fixture'), KeyError)

    def mismatched_creation(case):
        changed = copy.deepcopy(fixture(case))
        changed['shortcut']['mtime_ns'] += 1
        shell.save(case['directory'] / 'creation.json', changed)
    reject('failed-open-creation-manifest-differs-from-report', mismatched_creation)

    def changed_link_bytes(case):
        (case['directory'] / 'owned-image-shortcut.lnk').write_bytes(link_bytes + b'unbound')
    reject('failed-open-shortcut-file-SHA-not-retained-identity', changed_link_bytes)

    def foreign_shared_path(case):
        path = str(shell.PureWindowsPath(r'C:\OTHER\workspace') / 'shortcut-fixture/owned-image-shortcut.lnk')
        fixture(case)['shortcut']['path'] = path
        case['observed']['profile_before']['keys']['Recent File List']['values'][0]['value'] = path
        repin_creation(case)
    reject('failed-open-coordinated-foreign-workspace-path', foreign_shared_path)

    def invalid_link_header(case):
        raw = b'X' + link_bytes[1:]
        (case['directory'] / 'owned-image-shortcut.lnk').write_bytes(raw)
        fixture(case)['shortcut']['raw'] = shell.identity(raw)
        repin_creation(case)
    reject('failed-open-repinned-invalid-Shell-link-header', invalid_link_header)

    def different_target(case):
        raw = target_bytes + b'different-target'
        (case['directory'] / 'shortcut-target.jpg').write_bytes(raw)
        fixture(case)['target']['raw'] = shell.identity(raw)
        repin_creation(case)
    reject('failed-open-repinned-target-is-not-the-declared-input-JPEG', different_target)

    def failed_creation_call(case):
        fixture(case)['hresults']['save'] = -2147467259
        repin_creation(case)
    reject('failed-open-retained-Shell-link-creation-failure', failed_creation_call)

    def other_mode_with_MRU(case):
        case['mode'] = case['observed']['mode'] = 'document'
    reject('other-mode-cannot-adopt-failed-open-profile-exception', other_mode_with_MRU)
    reject('failed-open-observed-mode-must-match-route', lambda case: case['observed'].update(mode='file-drop'))
    assert len(results) - first_result == 18, 'all focused failed-open/profile source-admission controls'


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
    expected_modes = ('document', 'batch-complete', 'batch-stop',
                      'edit-new', 'edit-open', 'edit-close', 'edit-save-as',
                      'file-drop', 'failed-open', 'edit-modeless-owner',
                      'batch-drop-complete', 'batch-drop-stop')
    assert shell.MODES == expected_modes
    assert all(sum(tuple(modes).count(mode) for modes in ordinary.FINAL_PHASES.values()) == 1 for mode in expected_modes)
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
    results.append({'case': 'twelve-mode-role-routing-all-eighteen-modes', 'result': 'PASS'})

    # Every later mode must occur exactly once, before any registry access.
    original_registry = shell.Registry
    def unexpected_registry(): raise RuntimeError('invalid phase plan reached the registry')
    shell.Registry = unexpected_registry
    try:
        for mode in expected_modes:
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
                else: raise AssertionError(('invalid later phase plan accepted', name))
                assert not folder.exists()
                results.append({'case': name, 'result': 'REJECTED_BEFORE_REGISTRY'})
    finally: shell.Registry = original_registry
    mouse_caption_controls(out, results)
    original_prefix_controls(out, results, ordinary.FINAL_PHASES)
    startup_seed_controls(out, results, ordinary.FINAL_PHASES)
    startup_mru_output_controls(out, results, ordinary.FINAL_PHASES)
    failed_open_prefix_profile_controls(out, results)
    report = {'status': 'PASS_PORTABLE_PROTOCOL_ONLY', 'windows_registry_runtime': 'NOT_RUN',
              'windows_timeout_runtime': 'NOT_RUN', 'cases': results}
    shell.save(out / 'preflight.json', report)
    print(json.dumps({'status': report['status'], 'cases': len(results), 'report': str(out / 'preflight.json')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    run(parser.parse_args().out.resolve())
