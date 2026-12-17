#!/usr/bin/env python3
"""Actual fixed-refresh functions with explicitly synthetic backends/evidence.

No product, compiler, Win32, network or complete UI qualification executes.
The existing 201 Shell controls remain in their separate unchanged file.
"""
import argparse
import copy
import ctypes
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import types
from unittest import mock

import P7ShellFixedRefresh as f
import P7OrdinaryProductUi as ordinary

require = f.require
KEY_STATE_VKS, VK_F5, F5_EVENTS = f.KEY_STATE_VKS, f.VK_F5, f.F5_EVENTS
ROOT = Path(__file__).resolve().parents[1]
SOURCES = ('tests/P7ShellFixedRefresh.py', 'tests/P7ShellFixedRefreshPreflight.py',
           'tests/P7ShellEnvironment.py', 'tests/P7OrdinaryProductUi.py',
           'tests/P7ShellEnvironmentPreflight.py')

class Backend:
    def __init__(self, fault='none'):
        self.fault, self.clock, self.reads = fault, 1.0, 0
        self.events, self.inputs, self.releases, self.saved, self.api_calls = [], [], [], [], []
        self.persist_failed = False
    def now(self): return self.clock
    def read(self):
        self.reads += 1; self.events.append('read')
        value = {'process': {'pid': 12, 'creation_filetime': 40}, 'alive': True,
            'window': 100, 'window_pid': 12, 'window_thread': 13,
            'class': '#32770', 'title': 'Open Image / Video file',
            'owner': 90, 'frame': 90, 'frame_enabled': False, 'visible': True,
            'rect': [48, 91, 673, 571], 'frame_rect': [40, 40, 940, 740],
            'dpi': 96, 'frame_dpi': 96, 'foreground': 100, 'focus': 101,
            'focus_pid': 12, 'focus_root': 100, 'focus_id': 1148,
            'focus_class': 'Edit', 'filename_edit': 101, 'filename_text': '', 'filename_selection': [0, 0],
            'cursor': [0, 0], 'caret_interval': 0xffffffff}
        if self.fault == 'wrong-pid': value['window_pid'] = 99
        if self.fault == 'wrong-foreground': value['foreground'] = 90
        if self.fault == 'wrong-filename-focus': value['filename_edit'] = 102
        if self.fault == 'after-input-read' and self.reads == 2: raise AssertionError('synthetic read failure')
        if self.fault == 'POST-context' and self.reads == 3: value['filename_text'] = 'unexpected'
        return value
    def keys(self):
        self.events.append('keys')
        held = ((self.fault == 'held-before' and not self.inputs)
                or (self.fault == 'held-after-POST' and self.inputs))
        return {name: {'vk': vk, 'raw_short': -32768 if held and name == 'control' else 0,
                       'held': bool(held and name == 'control')} for name, vk in KEY_STATE_VKS.items()}
    def settle(self, label):
        self.events.append(label)
        if self.fault == label + '-fail': raise AssertionError('synthetic ' + label + ' readiness failure')
        return {'explicitly_synthetic_backend_trace': label}
    def send_f5(self, deadline):
        self.events.append('send'); self.inputs.append([list(v) for v in F5_EVENTS])
        if self.fault == 'input-exception': raise AssertionError('synthetic SendInput exception')
        count = 0 if self.fault == 'zero-input' else 1 if self.fault.startswith('partial') else 2
        if self.fault in ('expire-after-input', 'partial-input'): self.clock = 61.0
        return {'requested_events': 2, 'inserted_events': count, 'last_error_on_failure': 5 if count != 2 else None}
    def release_owner(self):
        self.events.append('release-owner'); return self.fault != 'partial-unsafe'
    def release_f5(self):
        self.events.append('keyup'); self.releases.append([VK_F5, 0, 2])
        count = 0 if self.fault == 'partial-release-fails' else 1
        return {'requested_events': 1, 'inserted_events': count, 'last_error_on_failure': 5 if count != 1 else None}
    def persist(self, row):
        fault = ((self.fault == 'persist-PRE' and 'PRE' in row['readiness'])
                 or (self.fault == 'persist-intent' and row['input'] is not None and row['input']['attempted'] is False)
                 or (self.fault == 'persist-after-input' and (row['input'] or {}).get('inserted_events') == 2))
        if fault and not self.persist_failed:
            self.persist_failed = True; raise OSError('synthetic retention failure')
        self.saved.append(copy.deepcopy(row))


class Clock:
    def __init__(self): self.value = 20.0
    def tick(self):
        self.value += .001
        return self.value


def synthetic_context(process, window=100, frame=90):
    return {'process': copy.deepcopy(process), 'alive': True, 'window': window,
        'window_pid': process['pid'], 'window_thread': 13, 'class': '#32770',
        'title': 'Open Image / Video file', 'owner': frame, 'frame': frame,
        'frame_enabled': False, 'visible': True, 'rect': [48, 91, 673, 571],
        'frame_rect': [40, 40, 940, 740], 'dpi': 96, 'frame_dpi': 96,
        'foreground': window, 'focus': 101, 'focus_pid': process['pid'],
        'focus_root': window, 'focus_id': 1148, 'focus_class': 'Edit',
        'filename_edit': 101, 'filename_text': '', 'filename_selection': [0, 0],
        'cursor': [0, 0], 'caret_interval': 0xffffffff}


class SyntheticProbe:
    """Only generate declared fake complete records, never instantiate a UI probe."""
    def __init__(self, folder, report, handle, clock):
        self.folder, self.report, self.process, self.clock = folder, report, handle, clock
        self.sequence = 0
        self.C, self.W = ctypes, types.SimpleNamespace(SHORT=ctypes.c_short)
        self.g = types.SimpleNamespace(U=object(), api=lambda *args: lambda vk: 0,
                                       getancestor=lambda window, flag: window)
        self.decode_capture = ordinary.decode
        (folder / 'records').mkdir(parents=True)

    def sample(self, window, colour):
        sequence = self.sequence; self.sequence += 1
        name = f'records/p7-desktop-{sequence:06d}.bin'
        raw = struct.pack('<8sIII', ordinary.MAGIC, 2, 2, ordinary.FLAGS) + bytes(colour) * 4
        (self.folder / name).write_bytes(raw)
        state = {'window': {'class': '#32770' if window == 100 else 'SYNTHETIC_FRAME', 'rect': [0, 0, 2, 2]},
                 'children': [{'class': 'ToolbarWindow32', 'id': 1001, 'visible': True,
                               'enabled': True, 'text': 'Address: ' + self.report['expected_input_folder']}],
                 'explicitly_synthetic_controls': True}
        scene = {'process_pid': self.report['process']['pid'], 'target_hwnd': window,
                 'caret_interval': 0xffffffff, 'explicitly_synthetic_complete_scene': [window, 42]}
        self.report.setdefault('desktop_capture_scenes', {})[str(sequence)] = {
            'before': copy.deepcopy(scene), 'after': copy.deepcopy(scene)}
        self.report.setdefault('external_capture_environment', []).append({
            'sequence': sequence, 'pid': self.report['process']['pid'], 'target_hwnd': window,
            'phase': 'static_after_redraw', 'caret_before': 0xffffffff, 'caret_after': 0xffffffff,
            'set_succeeded': True, 'focus_preserved': True})
        self.clock.tick()
        return {'file': name, 'raw': f.identity(raw), 'before': state, 'after': copy.deepcopy(state)}

    def settle(self, window, name):
        colour = (5, 10, 15) if name.endswith('-before-fixed-F5') else (6, 11, 16)
        self.report.setdefault('common_dialog_readiness', {})[name] = [self.sample(window, colour) for _ in range(3)]
        f.save(self.folder / 'report.json', self.report)

    def capture(self, window, name):
        samples = [self.sample(window, (6, 11, 16)) for _ in range(3)]
        self.report['states'][name] = {'state': copy.deepcopy(samples[0]['before']), 'samples': samples}
        f.save(self.folder / 'report.json', self.report)


class SyntheticBoundBackend(f.RefreshBackend):
    """Keep real constructor/settle/PNG/send orchestration; fake OS getter/input calls."""
    def read(self):
        value = synthetic_context(self.context.context['process'], self.window, self.frame)
        if self.anchor is None:
            f.verify_context(value); self.anchor = copy.deepcopy(value)
        return value
    def _send(self, events, deadline=None):
        called = self.now()
        require(deadline is None or called < deadline, 'synthetic backend stays in declared deadline')
        result = {'requested_events': len(events), 'inserted_events': len(events), 'last_error_on_failure': None}
        self.api_calls.append({'events': [list(row) for row in events], 'called': True,
            'cleanup_only': deadline is None, 'called_monotonic': called, **result})
        return result


def pipeline_fixture(folder, prefix):
    """Exercise actual FixedPreparation plus all evidence validators; no real UI."""
    folder.mkdir()
    clock = Clock()
    handle = types.SimpleNamespace(poll=lambda: None)
    process = {'pid': 12, 'creation_filetime': 40}
    registry = types.SimpleNamespace(process=lambda held: copy.deepcopy(process) if held is handle else {'pid': 99, 'creation_filetime': 41})
    started = clock.tick()
    report = {'kind': 'FIXED_ORIGINAL_SHELL_PREFIX' if prefix else 'FIXED_PROCESS_SHELL_PREPARATION',
        'phase': 'document-batch', 'mode': 'original-shell-prefix' if prefix else 'process-shell-preparation',
        'editing_mode': 'document', 'role': 'original' if prefix else 'native',
        'process': process, 'exe': f.identity(b'EXPLICITLY_SYNTHETIC_EXECUTABLE_IDENTITY_NO_PE'),
        'expected_input_folder': r'C:\SYNTHETIC\workspace\inputs', 'started_monotonic': started,
        'deadline_monotonic': started + 60, 'bound_seconds': 60, 'states': {}, 'actions': [],
        'mouse_caption_precondition': {'frame_hwnd': 90, 'process': copy.deepcopy(process),
                                       'before': {'hwnd': 90, 'pid': process['pid']}}}
    probe = SyntheticProbe(folder, report, handle, clock)
    with mock.patch.object(f, 'RefreshBackend', SyntheticBoundBackend), mock.patch.object(f.time, 'monotonic', clock.tick):
        owner = f.FixedPreparation(probe, registry, handle, process, 90, ordinary.shell_environment.assert_input_folder)
        probe.capture(90, 'frame-before')
        for index, name in enumerate(f.OPEN_NAMES, 1):
            action_start = clock.tick()
            owner.settle(100, name, probe.settle)
            probe.capture(100, name)
            owner.capture_finished(100, name)
            action = {'index': index, 'command': 0xe101, 'cancel': 2, 'hwnd': 100,
                      'is_window_after': False, 'started_monotonic': action_start, 'finished_monotonic': clock.tick()}
            report['actions'].append(action)
            owner.complete_action(index, action)
        probe.capture(90, 'frame-after')
        facts = owner.complete()
        report['finished_monotonic'] = clock.tick()
        f.save(folder / 'report.json', report)
        require(f.verify_preparation(folder, report, ordinary.decode, owner.expected,
                    ordinary.shell_environment.assert_input_folder) == facts, 'actual producer and replay agree')
        require(facts['operations'] == 2 and facts['readiness_traces'] == 4 and facts['strict_samples'] == 12
                and probe.sequence == 24 and len(list((folder / 'records').iterdir())) == 24,
                'four real fake-data traces and twelve original fake-data strict samples, no extra selection')
    return probe, owner


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    before = {name: f.info(ROOT / name) for name in SOURCES}
    result = {'status': 'FAIL', 'scope': 'EXPLICITLY_SYNTHETIC_FIXED_REFRESH_PROTOCOL_ONLY',
              'source_inputs': before, 'cases': [], 'product_executions': 0, 'compiler_executions': 0,
              'Win32_calls': 0, 'network_calls': 0, 'complete_UI_qualification_replays': 0}
    cases = result['cases']
    def accept(name, callback):
        callback(); cases.append({'case': name, 'expected': 'ACCEPT', 'status': 'PASS'})
    def reject(name, callback, retained=lambda: None):
        caught = None
        try: callback()
        except (AssertionError, KeyError) as error: caught = str(error)
        require(caught is not None, 'expected rejection: ' + name)
        retained(); cases.append({'case': name, 'expected': 'REJECT', 'status': 'PASS', 'error': caught})
    def audit(event, args):
        if event.startswith('socket.') or event in ('subprocess.Popen', 'os.system'):
            raise AssertionError('external execution/network forbidden in synthetic preflight')
    sys.addaudithook(audit)
    try:
        with mock.patch.object(subprocess, 'Popen', side_effect=AssertionError('process forbidden')) as processes, \
             mock.patch.object(ctypes, 'WinDLL', create=True, side_effect=AssertionError('Win32 forbidden')) as win32, \
             tempfile.TemporaryDirectory(prefix='synthetic-', dir=out) as temporary:
            temp = Path(temporary)
            for ordinal in (1, 2):
                def normal(ordinal=ordinal):
                    b = Backend(); row = f.fixed_refresh(b, ordinal, 60.0, b.persist)
                    require(row['status'] == 'OBSERVED_F5_DELIVERY_AND_STABLE_READBACK'
                            and b.inputs == [[[VK_F5, 0, 0], [VK_F5, 0, 2]]] and not b.releases
                            and row['internal_refresh_confirmed'] is False, 'one delivery without effect assumption')
                    require(b.events.index('PRE') < b.events.index('send') < b.events.index('POST'), 'fixed operation ordering')
                accept('fixed-operation-open-' + str(ordinal), normal)
            failures = [
                ('wrong-pid', 0, 0), ('wrong-foreground', 0, 0), ('wrong-filename-focus', 0, 0),
                ('held-before', 0, 0), ('expired-before', 0, 0), ('PRE-fail', 0, 0),
                ('persist-PRE', 0, 0), ('persist-intent', 0, 0), ('zero-input', 1, 0),
                ('partial-input', 1, 1), ('partial-unsafe', 1, 0), ('partial-release-fails', 1, 1),
                ('input-exception', 1, 0), ('after-input-read', 1, 0), ('expire-after-input', 1, 0),
                ('POST-fail', 1, 0), ('POST-context', 1, 0), ('held-after-POST', 1, 0),
                ('persist-after-input', 1, 0)]
            for fault, count, releases in failures:
                backend = Backend(fault)
                if fault == 'expired-before': backend.clock = 61.0
                def retained(backend=backend, count=count, releases=releases, fault=fault):
                    require(len(backend.inputs) == count and len(backend.releases) == releases
                            and backend.saved[-1]['status'] == 'FAIL', 'actual bounded failure and cleanup evidence')
                    require(backend.events.count('PRE') <= 1 and backend.events.count('POST') <= 1
                            and backend.events.count('send') <= 1, 'no input/readiness retry')
                    if releases: require(backend.releases == [[VK_F5, 0, 2]], 'cleanup never repeats key-down')
                    if fault == 'persist-intent': require(backend.saved[-1]['input']['attempted'] is False, 'persist failure before input')
                reject('operation-' + fault, lambda backend=backend: f.fixed_refresh(backend, 1, 60.0, backend.persist), retained)
            backend = Backend()
            reject('third-fixed-Open-forbidden', lambda: f.fixed_refresh(backend, 3, 60.0, backend.persist),
                   lambda: require(not backend.inputs and not backend.events, 'no third operation'))

            built = {}
            for prefix in (True, False):
                label = 'original-prefix' if prefix else 'same-process-role'
                def positive(prefix=prefix, label=label):
                    built[label] = pipeline_fixture(temp / label, prefix)
                accept('actual-producer-and-sidecar-replay-' + label, positive)
            baseline, owner = built['same-process-role']

            def mutation(name, change):
                folder = temp / ('mutation-' + name); shutil.copytree(baseline.folder, folder)
                report = f.read_json(folder / 'report.json')
                link = report['fixed_refresh']['operations'][0]
                path = folder / link['path']; record = f.read_json(path)
                change(folder, report, record)
                f.save(path, record)
                # Except the explicitly invalid identity case, forged metadata
                # receives its correct byte hash so semantic admission is tested.
                if name != 'receipt-byte-identity': link['identity'] = f.info(path)
                return f.verify_preparation(folder, report, ordinary.decode, owner.expected,
                                            ordinary.shell_environment.assert_input_folder)

            def context_change(field, value):
                def changed(folder, report, record):
                    record['context'][field] = value
                    record['context_identity'] = f.canonical_identity(record['context'])
                return changed
            def caret_before(folder, report, record):
                sequence = record['readiness']['PRE']['sequence_start']
                report['external_capture_environment'][sequence]['caret_before'] = 530
            def terminal_scene(folder, report, record):
                sequence = str(record['readiness']['PRE']['sequence_end'] - 1)
                for side in ('before', 'after'):
                    report['desktop_capture_scenes'][sequence][side]['explicitly_synthetic_complete_scene'][1] += 1
            def extra_stable(folder, report, record):
                rows = report['common_dialog_readiness'][f.READINESS_NAMES[0]]
                row = copy.deepcopy(rows[-1]); row['file'] = 'records/p7-desktop-000100.bin'
                (folder / row['file']).write_bytes((folder / rows[-1]['file']).read_bytes())
                report['desktop_capture_scenes']['100'] = copy.deepcopy(report['desktop_capture_scenes'][str(f.capture_sequence(rows[-1]))])
                prep = copy.deepcopy(report['external_capture_environment'][f.capture_sequence(rows[-1])]); prep['sequence'] = 100
                report['external_capture_environment'].append(prep); rows.append(row)
            def wrong_post(folder, report, record):
                sample = report['states'][f.OPEN_NAMES[0]]['samples'][0]
                path = folder / sample['file']; raw = path.read_bytes(); path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
                sample['raw'] = f.info(path)
            def forged_frame(folder, report, record):
                for value in record['readbacks'].values(): value['owner'] = value['frame'] = 999
            def finished_before_receipts(folder, report, record):
                second = f.read_json(folder / report['fixed_refresh']['operations'][1]['path'])
                action_end, completed = report['actions'][-1]['finished_monotonic'], second['completed_action_monotonic']
                report['finished_monotonic'] = (action_end + completed) / 2
                require(action_end < report['finished_monotonic'] < completed,
                        'old action-before-finish still holds; only the new completed-receipt join is violated')
            def foreign_PRE_folder(folder, report, record):
                name = f.READINESS_NAMES[0]
                for row in report['common_dialog_readiness'][name]:
                    row['before']['children'][0]['text'] = row['after']['children'][0]['text'] = 'Address: C:\\FOREIGN'
                fresh = f.retained_stable_trace(report, folder, name, report['process'], 100, ordinary.decode)
                record['readiness']['PRE'].update(fresh)
            changes = [
                ('missing-operation', lambda d, r, x: r['fixed_refresh']['operations'].pop()),
                ('receipt-byte-identity', lambda d, r, x: r['fixed_refresh']['operations'][0]['identity'].update(sha256='0' * 64)),
                ('operation-order', lambda d, r, x: r['fixed_refresh']['operations'].reverse()),
                ('foreign-phase-context', context_change('phase', 'active-drop-stop')),
                ('foreign-executable-context', context_change('exe', f.identity(b'OTHER_SYNTHETIC_EXECUTABLE'))),
                ('extended-deadline', lambda d, r, x: x.update(deadline=x['deadline'] + 1.0)),
                ('partial-input-cannot-replay-PASS', lambda d, r, x: x['input'].update(inserted_events=1)),
                ('extra-actual-input-call', lambda d, r, x: x['input_api_calls'].append(copy.deepcopy(x['input_api_calls'][0]))),
                ('cleanup-cannot-replay-PASS', lambda d, r, x: x.update(cleanup_keyup={'attempted': True})),
                ('foreign-modal-PID', lambda d, r, x: x['readbacks']['before_F5'].update(window_pid=99)),
                ('held-modifier', lambda d, r, x: x['keys']['after_POST_capture']['control'].update(raw_short=-32768, held=True)),
                ('late-dispatch-tick', lambda d, r, x: x['input_api_calls'][0].update(called_monotonic=x['deadline'])),
                ('caret-reset-corrected-before-PRE', caret_before),
                ('terminal-full-scene-differs', terminal_scene),
                ('samples-after-first-stable-three', extra_stable),
                ('POST-capture-full-RGB-differs', wrong_post),
                ('foreign-frame-even-with-consistent-readbacks', forged_frame),
                ('receipt-completes-after-report-finish', finished_before_receipts),
                ('foreign-PRE-folder-with-correct-trace-hash', foreign_PRE_folder),
                ('missing-mandatory-producer-verification', lambda d, r, x: r.pop('fixed_refresh_verification')),
            ]
            for name, change in changes:
                reject('retained-' + name, lambda name=name, change=change: mutation(name, change))

            for value, name in ((60, 'integer'), (float('nan'), 'NaN'), (float('inf'), 'infinity')):
                bad = copy.deepcopy(baseline.report); bad['deadline_monotonic'] = value
                reject('deadline-type-' + name, lambda bad=bad: f.preparation_context(bad))
            old_handle = owner.probe.process
            owner.probe.process = types.SimpleNamespace(poll=lambda: None)
            try: reject('same-receipt-different-Popen-object', owner.bound)
            finally: owner.probe.process = old_handle
            old_process = owner.registry.process
            owner.registry.process = lambda process: {'pid': 12, 'creation_filetime': 41}
            try: reject('held-creation-identity-changed', owner.bound)
            finally: owner.registry.process = old_process

            overwrite = object.__new__(f.RefreshBackend)
            overwrite.name, overwrite.stages, overwrite.probe = f.OPEN_NAMES[0], [], baseline
            overwrite.window = 100
            overwrite.base_settle = mock.Mock(side_effect=AssertionError('must not overwrite'))
            reject('existing-PRE-trace-not-overwritten', lambda: overwrite.settle('PRE'),
                   lambda: require(overwrite.base_settle.call_count == 0, 'blocked before old settle call'))

            # The actual native packing and immediate dispatch gate, with only
            # user32 represented by a fake call. No DLL is loaded.
            class Keyboard(ctypes.Structure):
                _fields_ = [('wVk', ctypes.c_ushort), ('wScan', ctypes.c_ushort), ('dwFlags', ctypes.c_uint32),
                            ('time', ctypes.c_uint32), ('dwExtraInfo', ctypes.c_void_p)]
            class Payload(ctypes.Union):
                _fields_ = [('keyboard', Keyboard), ('native_envelope', ctypes.c_ubyte * 32)]
            class Input(ctypes.Structure):
                _fields_ = [('type', ctypes.c_uint32), ('payload', Payload)]
            calls = []
            def fake_send(count, inputs, size):
                calls.append({'count': count, 'size': size, 'events': [
                    (inputs[i].type, inputs[i].payload.keyboard.wVk, inputs[i].payload.keyboard.wScan,
                     inputs[i].payload.keyboard.dwFlags) for i in range(count)]})
                return count
            fake_g = types.SimpleNamespace(INPUT=Input, KEYBDINPUT=Keyboard, foreground=lambda: 100, sendinput=fake_send)
            packing = object.__new__(f.RefreshBackend); packing.window, packing.api_calls = 100, []
            packing.probe = types.SimpleNamespace(g=fake_g, C=types.SimpleNamespace(
                sizeof=ctypes.sizeof, set_last_error=lambda value: None, get_last_error=lambda: 0))
            packing.release_owner = lambda: True; packing.now = lambda: 61.0
            reject('actual-late-dispatch-blocked-after-packing', lambda: packing._send(F5_EVENTS, 60.0),
                   lambda: require(calls == [] and packing.api_calls[-1]['called'] is False, 'no late actual call'))
            def packing_positive():
                packing.now = lambda: 59.0
                row = packing._send(F5_EVENTS, 60.0)
                require(row['inserted_events'] == 2 and calls == [{'count': 2, 'size': 40,
                    'events': [(1, VK_F5, 0, 0), (1, VK_F5, 0, 2)]}]
                    and packing.api_calls[-1]['called_monotonic'] == 59.0, 'actual complete packing and dispatch receipt')
            accept('actual-two-event-packing-and-dispatch', packing_positive)
            require(processes.call_count == win32.call_count == 0, 'synthetic guards crossed process/Win32 boundary')
        require({name: f.info(ROOT / name) for name in SOURCES} == before, 'source unchanged by portable controls')
        require(len(cases) == 52 and len(cases) == len({row['case'] for row in cases}), 'fixed 52 unique named guard cases')
        result.update(status='PASS_PORTABLE_FIXED_REFRESH_ONLY', source_unchanged=True,
                      counts={'total': len(cases), 'accept': sum(row['expected'] == 'ACCEPT' for row in cases),
                              'reject': sum(row['expected'] == 'REJECT' for row in cases)})
    except BaseException:
        result['error'] = f.traceback.format_exc()
        raise
    finally:
        f.save(out / 'preflight.json', result)
        print(json.dumps({key: result[key] for key in ('status', 'counts', 'error') if key in result}), flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    run(parser.parse_args().out.resolve())


