#!/usr/bin/env python3
"""Bounded CommonDialog fixture state for exact ordinary-product observations.

Only ComDlg32 values/subkeys may be reconciled. Folder-view branches are read
only. The real applications, their initial-folder logic and every existing
ordinary capture remain unchanged. Registry key write times are not restored.
"""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath
import subprocess
import time
import traceback

SCHEMA = 'jpeg-snoop-p7-shell-environment-v1'
COMMON = r'Software\Microsoft\Windows\CurrentVersion\Explorer\ComDlg32'
VIEWS = (r'Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\Bags',
         r'Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\BagMRU')
ROOTS = (COMMON, *VIEWS)
MODES = ('edit-new', 'edit-open', 'edit-close', 'edit-save-as',
         'batch-drop-complete', 'batch-drop-stop')
LIMITS = {'keys': 512, 'values': 8192, 'depth': 16, 'bytes': 8 * 1024 * 1024,
          'value_bytes': 1024 * 1024, 'snapshot_seconds': 5, 'restore_seconds': 10}
PREPARATION_SECONDS = 60
_active_role = None
_unsafe_role = False


def raw_json(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':')) + '\n').encode()


def identity(raw): return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
def file_identity(path): return identity(Path(path).read_bytes())
def load(path): return json.loads(Path(path).read_bytes())


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw_json(value))


def validate_tree(tree, root=COMMON):
    """Validate the complete bounded representation before planning writes."""
    assert root in ROOTS and set(tree) == {'root', 'view', 'exists', 'keys'}
    assert tree['root'] == root and tree['view'] == 'native64' and type(tree['exists']) is bool
    keys = tree['keys']
    assert isinstance(keys, list) and len(keys) <= LIMITS['keys']
    if not tree['exists']:
        assert keys == []
        return
    assert keys and keys[0]['path'] == ''
    paths, total, values = [], 0, 0
    for key in keys:
        assert set(key) == {'path', 'values'} and isinstance(key['path'], str)
        path = key['path']; parts = path.split('\\') if path else []
        assert len(parts) <= LIMITS['depth'] and all(part and '\0' not in part and len(part) <= 255 for part in parts)
        assert not path or '\\'.join(parts[:-1]) in paths
        assert path not in paths and path.casefold() not in [item.casefold() for item in paths]
        paths.append(path)
        total += len(path.encode('utf-16-le'))
        names = []
        for value in key['values']:
            assert set(value) == {'name', 'type', 'hex'}
            name, kind, encoded = value['name'], value['type'], value['hex']
            assert isinstance(name, str) and '\0' not in name and len(name) <= 16383
            assert name.casefold() not in names
            names.append(name.casefold())
            assert type(kind) is int and 0 <= kind <= 11 and kind != 6, 'registry links are not fixture values'
            assert isinstance(encoded, str) and len(encoded) % 2 == 0
            raw = bytes.fromhex(encoded)
            assert raw.hex() == encoded and len(raw) <= LIMITS['value_bytes']
            # Preserve raw bytes. Refuse a malformed string instead of silently
            # adding terminators or expanding a REG_EXPAND_SZ during restore.
            if kind in (1, 2, 7):
                assert len(raw) % 2 == 0 and raw.endswith(b'\0\0' * (2 if kind == 7 else 1))
            if kind in (4, 5, 11): assert len(raw) == (8 if kind == 11 else 4)
            total += len(raw) + len(name.encode('utf-16-le')); values += 1
            assert total <= LIMITS['bytes'] and values <= LIMITS['values']
        assert [value['name'] for value in key['values']] == sorted(value['name'] for value in key['values'])
        assert total <= LIMITS['bytes']
    assert paths == sorted(paths)


def reconciliation(current, target):
    """Return a complete plan, without deleting/recreating existing keys."""
    validate_tree(current); validate_tree(target)
    old = {row['path']: {item['name']: item for item in row['values']} for row in current['keys']}
    new = {row['path']: {item['name']: item for item in row['values']} for row in target['keys']}
    # Recreating a deleted original key could change its security inheritance.
    # Such an unexpected mutation is not repaired under a values-only claim.
    assert set(new) <= set(old), 'an original registry key disappeared; refuse to recreate its security state'
    plan = []
    for path in sorted(new):
        # A value name is case-insensitive to Windows but its observed
        # spelling is preserved in this raw snapshot. Delete a changed
        # spelling before setting its saved form; never delete the new value.
        spellings = {name.casefold(): name for name in new[path]}
        for name in sorted(old[path]):
            if name not in new[path] or spellings.get(name.casefold(), name) != name:
                plan.append({'operation': 'delete_value', 'path': path, 'name': name})
        for name, value in new[path].items():
            if old[path].get(name) != value:
                plan.append({'operation': 'set', 'path': path, 'value': value})
    # Delete only keys absent from the saved baseline, deepest first. An
    # originally existing root is therefore never deleted or recreated.
    for path in sorted(old.keys() - new.keys(), key=lambda item: (item.count('\\'), item), reverse=True):
        plan.append({'operation': 'delete_key', 'path': path})
    return plan


def validate_packet(packet):
    assert set(packet) == {'schema', 'sid', 'limits', 'trees'}
    assert packet['schema'] == SCHEMA and packet['limits'] == LIMITS
    assert isinstance(packet['sid'], str) and packet['sid'].startswith('S-1-')
    assert all(part.isdecimal() for part in packet['sid'].split('-')[1:])
    assert set(packet['trees']) == set(ROOTS)
    for root, tree in packet['trees'].items(): validate_tree(tree, root)


def desktop_cleanup(path, runner_identity, successful=False):
    """The runner records this proof on both normal and 600s error paths."""
    assert set(runner_identity) == {'pid', 'creation_filetime'}
    assert all(type(value) is int and value > 0 for value in runner_identity.values())
    result = {}
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        value = json.loads(line)
        assert len(value) == 1 and not result.keys() & value.keys()
        result.update(value)
    prefix = f"JPEGsnoopNativeUi_{runner_identity['pid']}_"
    assert result['created'].startswith(prefix) and result['input_active'] == result['created']
    tick = result['created'][len(prefix):]
    assert tick.isascii() and tick.isdecimal() and tick == str(int(tick)) and int(tick) < 2 ** 64
    assert result['owned_cleanup_processes_remaining'] == result['owned_cleanup_error'] == '0'
    assert result['owned_cleanup_terminated'] in ('0', '1')
    assert result['input_restored'] == result['input_before'] and result['cleanup_error'] == '0'
    if successful:
        assert result['owned_cleanup_terminated'] == '0' and 'operation_error' not in result
        assert result['observer_exit'] == result['owned_processes_remaining'] == '0'
    return result


def verify_captures(api, folder, report):
    from PIL import Image
    api.verify_scenes(folder, report)
    result = {}
    for name, record in report['states'].items():
        assert len(record['samples']) == 3
        raw = []
        for sample in record['samples']:
            value = (folder / sample['file']).read_bytes()
            assert identity(value) == sample['raw']
            api.verify_surface(value, record['state'])
            assert sample['before'] == sample['after'] == record['state']
            raw.append(value)
        assert raw[0] == raw[1] == raw[2]
        width, height, _ = api.decode(raw[0])
        with Image.open(folder / (name + '.png')) as image:
            assert image.mode == 'RGB' and image.size == (width, height) and image.tobytes() == raw[0][20:]
        result[name] = raw[0]
    for attempts in report.get('common_dialog_readiness', {}).values():
        assert len(attempts) >= 3
        rows = [(sample['before'], (folder / sample['file']).read_bytes(), sample['after']) for sample in attempts[-3:]]
        assert rows[0] == rows[1] == rows[2] and rows[0][0] == rows[0][2]
    return result


def verify_startup(api, out, inputs=None):
    """Use the existing hot controls before accepting a registry baseline."""
    controls = api.ui.shell_controls(out)
    for role in ('original', 'native'): assert controls[role]['same_input_pairs'] == 8
    for mode in api.ui.SHELL_CONTROLS:
        reports = [load(out / role / mode / 'report.json') for role in ('original', 'native')]
        images = [verify_captures(api, out / role / mode, report) for role, report in zip(('original', 'native'), reports)]
        assert all(report['status'] == 'OBSERVED' for report in reports)
        assert reports[0]['states'].keys() == reports[1]['states'].keys()
        for name in reports[0]['states']:
            assert api.ui.contract(reports[0]['states'][name]['state'], True) == api.ui.contract(reports[1]['states'][name]['state'], False)
            assert images[0][name] == images[1][name], ('startup hot full RGB differs', mode, name)
            state = reports[0]['states'][name]['state']
            if api.ui.is_shell_dialog(state): assert_input_folder(state, inputs if inputs is not None else out / 'workspace/inputs')
    return controls


def assert_input_folder(state, inputs):
    addresses = [child for child in state['children'] if child['class'] == 'ToolbarWindow32' and child['id'] == 1001
                 and child['visible'] and child['enabled']]
    assert len(addresses) == 1 and addresses[0]['text'] == 'Address: ' + str(inputs), (
        'CommonDialog must already start in the saved input folder; no navigation is substituted', addresses, str(inputs))


class ShellEnvironmentOwner:
    """Own the entry baseline and restore only after an actual drain proof."""
    def __init__(self, api, out, phases):
        self.api, self.out, self.phases = api, Path(out), dict(phases)
        assert next(iter(phases)) == 'startup-shell'
        assert all(sum(mode in modes for modes in phases.values()) == 1 for mode in MODES)
        self.directory = self.out / 'shell-environment'
        self.directory.mkdir(exist_ok=False)
        self.registry, self.safe = Registry(), True
        self.report = {'schema': SCHEMA, 'status': 'FAIL', 'phases': list(phases), 'modes': list(MODES),
                       'scope': 'SHELL_FIXTURE_ORCHESTRATION',
                       'write_root': COMMON, 'readonly_roots': list(VIEWS), 'limits': LIMITS,
                       'sid': self.registry.sid, 'owner_pid': os.getpid(), 'phase_results': [],
                       'workspace': str(self.out / 'workspace'),
                       'current_phase': None, 'host_restored': False, 'values_types_presence_only': True}
        self.host = self.registry.packet()
        validate_packet(self.host)
        save(self.directory / 'host-before.json', self.host)
        self.report['host_before'] = file_identity(self.directory / 'host-before.json')
        self.report['status'] = 'RUNNING'
        save(self.directory / 'owner.json', self.report)

    def __enter__(self): return self

    def run_phase(self, phase, command, log, desktop):
        assert phase == list(self.phases)[len(self.report['phase_results'])]
        row = {'phase': phase, 'status': 'FAIL', 'joined': False, 'launch_attempted': False}
        self.report['phase_results'].append(row)
        self.report['current_phase'] = phase
        save(self.directory / 'owner.json', self.report)
        process = None
        try:
            with Path(log).open('xb') as stream:
                self.safe = False
                row['launch_attempted'] = True
                process = subprocess.Popen([str(argument) for argument in command], stdout=stream, stderr=subprocess.STDOUT)
                row['runner_identity'] = self.registry.process(process)
                save(self.directory / 'owner.json', self.report)
                row['runner_return_code'] = process.wait(timeout=630)
            assert row['runner_return_code'] == 0, ('ordinary UI phase failed', phase, row['runner_return_code'], str(log))
            desktop_cleanup(desktop, row['runner_identity'], successful=True)
            self.api.ui.verify_desktop(desktop)
            row['status'] = 'PASS'
        except Exception:
            row['error'] = traceback.format_exc()
            raise
        finally:
            if process is not None:
                if process.poll() is None:
                    process.kill(); process.wait(timeout=15)
                    row['outer_forced_runner_exit'] = True
                row['runner_dead'] = self.registry.dead(process)
            else:
                # No returned handle proves neither successful creation nor
                # absence of an OS process. An attempted launch therefore
                # remains unsafe until an actual owned drain is available.
                row['unproved_launch'] = row['launch_attempted']
            if Path(desktop).exists():
                try:
                    desktop_cleanup(desktop, row['runner_identity'])
                    assert process is not None and row['runner_dead']['identity'] == row['runner_identity']
                    row['joined'] = self.safe = True
                    row['desktop'] = file_identity(desktop)
                except Exception: row['cleanup_proof_error'] = traceback.format_exc()
            save(self.directory / 'owner.json', self.report)
        if phase == 'startup-shell':
            self.report['startup_controls'] = verify_startup(self.api, self.out)
            canonical = self.registry.packet()
            validate_packet(canonical)
            # Ensure later entry cleanup cannot require recreating an
            # original key/security descriptor before accepting this state.
            reconciliation(canonical['trees'][COMMON], self.host['trees'][COMMON])
            save(self.directory / 'canonical.json', canonical)
            self.report['canonical'] = file_identity(self.directory / 'canonical.json')
            save(self.directory / 'owner.json', self.report)

    def __exit__(self, kind, value, tb):
        try:
            assert self.safe, 'outer registry cleanup blocked: owned process drain is unproved'
            current = self.registry.packet(); validate_packet(current)
            save(self.directory / 'host-cleanup-before.json', current)
            self.registry.restore(self.host['trees'][COMMON], self.directory / 'host-restore.json', current['trees'][COMMON])
            after = self.registry.packet(); validate_packet(after)
            save(self.directory / 'host-after.json', after)
            assert after['trees'][COMMON] == self.host['trees'][COMMON]
            assert all(after['trees'][root] == current['trees'][root] for root in VIEWS), 'restore changed a read-only view branch'
            self.report['host_after'] = file_identity(self.directory / 'host-after.json')
            self.report['host_restored'] = True
            if kind is None:
                assert [row['phase'] for row in self.report['phase_results']] == list(self.phases)
                assert all(row['status'] == 'PASS' and row['joined'] for row in self.report['phase_results'])
                self.report['status'] = 'PASS'
            else: self.report['status'] = 'FAIL'
        except Exception:
            self.report['status'] = 'FAIL'
            self.report['cleanup_error'] = traceback.format_exc()
            raise
        finally:
            self.report['current_phase'] = None
            save(self.directory / 'owner.json', self.report)
        return False


class Role:
    def __init__(self, api, executable, mode, folder, work):
        self.api, self.executable, self.mode, self.folder, self.work = api, Path(executable), mode, Path(folder), Path(work)
        self.out = self.work.parent
        relative = self.folder.relative_to(self.out)
        assert len(relative.parts) == 2 and relative.parts[0] in ('original', 'native') and relative.parts[1] == mode
        self.role = relative.parts[0]
        self.directory = self.out / 'shell-environment/roles' / self.role / mode
        self.directory.mkdir(parents=True, exist_ok=False)
        self.registry, self.process_handle = Registry(), None
        self.report = {'schema': SCHEMA, 'status': 'FAIL', 'mode': mode, 'role': self.role,
                       'exe': file_identity(executable), 'sid': self.registry.sid, 'process': None, 'cleanup': None}

    def __enter__(self):
        global _active_role
        assert _active_role is None and not _unsafe_role, 'previous role has no process-exit proof'
        owner = load(self.out / 'shell-environment/owner.json')
        assert owner['status'] == 'RUNNING' and owner['sid'] == self.registry.sid
        assert self.mode in self.api.FINAL_PHASES[owner['current_phase']]
        canonical_path = self.out / 'shell-environment/canonical.json'
        assert file_identity(canonical_path) == owner['canonical']
        self.canonical = load(canonical_path); validate_packet(self.canonical)
        assert self.canonical['sid'] == self.registry.sid
        self.report['canonical'] = owner['canonical']
        self.report['phase'] = owner['current_phase']
        before = self.registry.packet(); validate_packet(before)
        save(self.directory / 'before.json', before)
        self.registry.restore(self.canonical['trees'][COMMON], self.directory / 'restore-before.json', before['trees'][COMMON])
        after = self.registry.packet(); validate_packet(after)
        save(self.directory / 'start.json', after)
        assert after['trees'][COMMON] == self.canonical['trees'][COMMON]
        assert all(after['trees'][root] == before['trees'][root] for root in VIEWS)
        save(self.directory / 'role.json', self.report)
        _active_role = self
        return self

    def bind(self, process):
        actual = self.registry.process(process)
        if self.process_handle is not None:
            assert actual == self.report['process'] and process is self.process_handle
            return
        assert process.args == [str(self.executable)]
        self.process_handle = process
        self.report['process'] = actual
        save(self.directory / 'role.json', self.report)

    def __exit__(self, kind, value, tb):
        global _active_role, _unsafe_role
        dead_proven = False
        try:
            assert self.process_handle is not None, 'no process handle to prove application exit; defer cleanup to outer owner'
            self.report['cleanup'] = self.registry.dead(self.process_handle)
            assert self.report['cleanup']['identity'] == self.report['process']
            dead_proven = True
            after_app = self.registry.packet(); validate_packet(after_app)
            save(self.directory / 'after-app.json', after_app)
            self.registry.restore(self.canonical['trees'][COMMON], self.directory / 'restore-after.json', after_app['trees'][COMMON])
            restored = self.registry.packet(); validate_packet(restored)
            save(self.directory / 'restored.json', restored)
            assert restored['trees'][COMMON] == self.canonical['trees'][COMMON]
            assert all(restored['trees'][root] == after_app['trees'][root] for root in VIEWS)
            if kind is None:
                assert self.report['cleanup']['exit_code'] == 0 and self.report.get('preparation')
                self.report['status'] = 'PASS'
            else: self.report['error'] = ''.join(traceback.format_exception(kind, value, tb))
        except Exception:
            if not dead_proven: _unsafe_role = True
            self.report['cleanup_error'] = traceback.format_exc()
            raise
        finally:
            _active_role = None
            save(self.directory / 'role.json', self.report)
        return False


def bind_process(process):
    if _active_role is not None: _active_role.bind(process)


def wrap_observe(api, original):
    assert not getattr(original, '_p7_shell_wrapper', False), 'ordinary observe configured twice'
    def observed(executable, mode, folder, work, fixture, expected_dpi):
        if mode not in MODES: return original(executable, mode, folder, work, fixture, expected_dpi)
        with Role(api, executable, mode, folder, work):
            return original(executable, mode, folder, work, fixture, expected_dpi)
    observed._p7_shell_wrapper = True
    return observed


MOUSE_CAPTION_POLICY = 'one-already-foreground-caption-click-before-fixed-Shell-captures-v1'


def _caption_context(probe, frame):
    g = probe.g
    probe.alive(); probe.own(frame)
    assert g.iswindow(frame) and g.visible(frame) and g.enabled(frame) and not g.isiconic(frame)
    assert g.getancestor(frame, 2) == frame and g.foreground() == frame
    process = probe.W.DWORD()
    thread = g.pidof(frame, probe.C.byref(process))
    assert thread and process.value == probe.process.pid
    focus = probe.focus(frame)
    probe.own(focus)
    assert g.getancestor(focus, 2) == frame
    foreground = g.foreground_info()
    assert foreground['hwnd'] == frame and foreground['pid'] == probe.process.pid
    return {'hwnd': frame, 'pid': process.value, 'thread': thread,
            'class': g.txt(g.klass, frame), 'title': g.txt(g.title, frame),
            'rect': g.coords(g.rect, frame), 'dpi': g.dpi(frame),
            'focus': {'hwnd': focus, 'id': g.controlid(focus), 'class': g.txt(g.klass, focus)},
            'foreground': foreground}


def prepare_mouse_caption(probe, frame, deadline):
    """One physical mouse precondition; no UI-state message or focus setter."""
    report, g = probe.report, probe.g
    assert 'mouse_caption_precondition' not in report
    row = {'policy': MOUSE_CAPTION_POLICY, 'status': 'FAIL',
           'process': report['process'], 'role': report['role'], 'mode': report['editing_mode'],
           'frame_hwnd': frame, 'deadline_monotonic': deadline, 'started_monotonic': time.monotonic(),
           'helper': 'P122RuntimeBaseline.caption_click', 'caption_calls': 0,
           'helper_returned': False, 'cursor_restore_fallback': False, 'cleanup_errors': []}
    report['mouse_caption_precondition'] = row
    cursor = None
    def read_cursor():
        point = probe.W.POINT()
        assert g.getcursor(probe.C.byref(point)), 'caption cursor readback failed'
        return [point.x, point.y]
    try:
        assert report['role'] in ('original', 'native') and report['editing_mode'] in MODES
        assert report['process']['pid'] == probe.process.pid
        assert type(deadline) in (int, float) and math.isfinite(deadline)
        assert deadline == report['started_monotonic'] + PREPARATION_SECONDS
        assert report['started_monotonic'] <= row['started_monotonic'] < deadline
        row['before'] = _caption_context(probe, frame)
        cursor = read_cursor(); row['cursor_before'] = cursor
        assert time.monotonic() < deadline
        row['caption_calls'] = 1
        row['click_point'] = g.caption_click(frame)
        row['helper_returned'] = True
        row['helper_finished_monotonic'] = time.monotonic()
        assert row['helper_finished_monotonic'] < deadline, 'caption exceeded existing preparation deadline'
        row['after'] = _caption_context(probe, frame)
        assert row['after'] == row['before'], 'caption changed frame/foreground/focus'
        point = row['click_point']
        assert type(point) is list and len(point) == 2 and all(type(v) is int for v in point)
        x, y, right, bottom = row['before']['rect']
        assert x < point[0] < right and y < point[1] < bottom
        hit = g.window_at(probe.W.POINT(*point))
        row['hit_after'] = {'hwnd': hit, 'root': g.getancestor(hit, 2) if hit else None}
        assert hit and row['hit_after']['root'] == frame, 'caption point became foreign/covered'
        row['hit_test_after'] = g.message(frame, 0x0084, 0, (point[0] & 0xffff) | ((point[1] & 0xffff) << 16))
        assert row['hit_test_after'] == 2, 'caption point no longer HTCAPTION'
        assert time.monotonic() < deadline, 'caption exceeded existing preparation deadline'
    except Exception:
        row['operation_error'] = traceback.format_exc()
        raise
    finally:
        if cursor is not None:
            try: row['cursor_after_helper'] = read_cursor()
            except Exception: row['cleanup_errors'].append({'step': 'cursor-readback', 'error': traceback.format_exc()})
            if row.get('cursor_after_helper') != cursor:
                row['cursor_restore_fallback'] = True
                try:
                    row['fallback_set_succeeded'] = bool(g.setcursor(*cursor))
                    assert row['fallback_set_succeeded'], 'caption fallback cursor restore failed'
                except Exception: row['cleanup_errors'].append({'step': 'cursor-restore', 'error': traceback.format_exc()})
            try: row['cursor_after'] = read_cursor()
            except Exception: row['cleanup_errors'].append({'step': 'final-cursor-readback', 'error': traceback.format_exc()})
        row['finished_monotonic'] = time.monotonic()
    try:
        assert not row['cleanup_errors'] and row['cursor_after'] == cursor, 'caption cursor restoration unproved'
        assert row['cursor_restore_fallback'] is False, 'unchecked inherited caption restoration failed'
        assert row['started_monotonic'] <= row['helper_finished_monotonic'] <= row['finished_monotonic'] < deadline
        row['status'] = 'PREPARED'
        return row
    except Exception:
        row['operation_error'] = traceback.format_exc()
        raise


def verify_mouse_caption(preparation):
    """Bind the one completed gesture to its role, deadline and existing frames."""
    row = preparation['mouse_caption_precondition']
    assert row['policy'] == MOUSE_CAPTION_POLICY and row['status'] == 'PREPARED'
    assert row['process'] == preparation['process'] and row['role'] == preparation['role']
    assert row['mode'] == preparation['editing_mode'] and row['mode'] in MODES
    assert row['helper'] == 'P122RuntimeBaseline.caption_click' and type(row['caption_calls']) is int and row['caption_calls'] == 1
    assert row['helper_returned'] is True and row['cursor_restore_fallback'] is False
    assert row['cleanup_errors'] == [] and 'operation_error' not in row
    assert row['cursor_before'] == row['cursor_after_helper'] == row['cursor_after']
    assert type(row['cursor_before']) is list and len(row['cursor_before']) == 2
    assert all(type(value) is int for value in row['cursor_before'])
    start = preparation['started_monotonic']
    times = [start, row['started_monotonic'], row['helper_finished_monotonic'], row['finished_monotonic'],
             preparation['actions'][0]['started_monotonic'], preparation['finished_monotonic'],
             row['deadline_monotonic']]
    assert all(type(value) in (int, float) and math.isfinite(value) for value in times)
    assert 0 < start <= times[1] <= times[2] <= times[3] < times[4] < times[5] < times[6] == start + PREPARATION_SECONDS
    assert row['before'] == row['after'] and row['frame_hwnd'] == row['before']['hwnd']
    frame = row['frame_hwnd']; before = row['before']
    assert type(frame) is int and frame > 0 and before['pid'] == row['process']['pid']
    assert type(before['thread']) is int and before['thread'] > 0
    assert before['foreground']['hwnd'] == frame and before['foreground']['pid'] == before['pid']
    assert type(before['focus']['hwnd']) is int and before['focus']['hwnd'] > 0
    assert type(row['click_point']) is list and len(row['click_point']) == 2 and all(type(v) is int for v in row['click_point'])
    assert row['hit_after']['root'] == frame and type(row['hit_after']['hwnd']) is int and row['hit_after']['hwnd'] > 0
    assert type(row['hit_test_after']) is int and row['hit_test_after'] == 2
    x, y, right, bottom = before['rect']; scale = before['dpi'] or 96
    points = [[x + dx, y + round(dy * scale / 96)] for dy in (12, 18, 24, 30)
              for dx in ((right - x) // 3, (right - x) // 2, (right - x) // 4)]
    assert row['click_point'] in points and x < row['click_point'][0] < right and y < row['click_point'][1] < bottom
    for name in ('frame-before', 'frame-after'):
        state = preparation['states'][name]['state']
        assert state['window']['class'] == before['class'] and state['window']['rect'] == before['rect']
        assert state['window']['dpi'] == before['dpi']
        index = state['focus_index']
        assert type(index) is int and 0 <= index < len(state['children'])
        assert {key: state['children'][index][key] for key in ('id', 'class')} == {
            key: before['focus'][key] for key in ('id', 'class')}
        assert len(preparation['states'][name]['samples']) == 3
        for sample in preparation['states'][name]['samples']:
            sequence = str(int(Path(sample['file']).stem.rsplit('-', 1)[1]))
            scene = preparation['desktop_capture_scenes'][sequence]
            for side in ('before', 'after'):
                assert scene[side]['target_hwnd'] == frame and scene[side]['process_pid'] == before['pid']
                assert scene[side]['foreground']['hwnd'] == frame and scene[side]['foreground']['pid'] == before['pid']
    return row


def prepare_process(api, probe, frame):
    """Two ordinary cancelled Opens in this exact process; never navigate."""
    role = _active_role
    assert role is not None and role.process_handle is probe.process
    assert probe.report['mode'] == role.mode and 'shell_process_preparation' not in probe.report
    directory = probe.folder / 'shell-preparation'
    directory.mkdir(); (directory / 'records').mkdir()
    started = time.monotonic()
    deadline = started + PREPARATION_SECONDS
    class PreparationProbe(api.ExternalProbe):
        def own(self, window):
            assert time.monotonic() < deadline, 'bounded per-process Shell preparation'
            self.alive()
            return super().own(window)
        def alive(self):
            assert time.monotonic() < deadline, 'bounded per-process Shell preparation'
            super().alive()
    report = {'schema': api.SCHEMA, 'scope': api.SCOPE, 'kind': 'FIXED_PROCESS_SHELL_PREPARATION',
              'status': 'FAIL', 'mode': 'process-shell-preparation', 'role': role.role,
              'editing_mode': role.mode, 'process': role.report['process'], 'exe': role.report['exe'],
              'expected_input_folder': str(role.work / 'inputs'), 'states': {}, 'actions': [],
              'bound_seconds': PREPARATION_SECONDS, 'fixed_open_cancel_cycles': 2,
              'started_monotonic': started}
    p = PreparationProbe(probe.process, directory, report, probe.expected_dpi)
    def data_state():
        files = {'jpeg': file_identity(role.work / 'inputs/p44-fixture.jpg'),
                 'concatenated': file_identity(role.work / 'inputs/p44-concatenated.jpg')}
        assert files == {key: probe.report['inputs'][key] for key in files}
        return {'profile': api.ui.registry_snapshot(), 'inputs': files,
                'database': file_identity(role.work / 'database/JPEGsnoop_db.dat'),
                'outputs': {path.name: file_identity(path) for path in (role.work / 'outputs').iterdir()}}
    try:
        report['before'] = data_state()
        assert report['before']['database'] == probe.report['database_before'] and not report['before']['outputs']
        prepare_mouse_caption(p, frame, deadline)
        p.capture(frame, 'frame-before')
        for index in (1, 2):
            name = f'open-{index}-initial'
            action_start = time.monotonic()
            p.command(frame, 0xe101)
            window = p.opened('Open Image / Video file')
            assert not p.g.enabled(frame) and p.get_window(window, 4) == frame
            p.settle_common_dialog(window, name)
            assert_input_folder(p.state(window), role.work / 'inputs')
            p.capture(window, name)
            p.press(window, 2)
            p.closed('Open Image / Video file', frame)
            p.g.wait(lambda: not p.g.iswindow(window), 'cancelled preparation Open HWND destroyed',
                     max(.01, min(30, deadline - time.monotonic())))
            assert not p.g.iswindow(window)
            report['actions'].append({'index': index, 'command': 0xe101, 'cancel': 2,
                                      'hwnd': window, 'is_window_after': False,
                                      'started_monotonic': action_start, 'finished_monotonic': time.monotonic()})
            save(directory / 'report.json', report)
        p.capture(frame, 'frame-after')
        report['after'] = data_state()
        assert report['after'] == report['before']
        assert report['states']['frame-before']['state'] == report['states']['frame-after']['state']
        first = directory / report['states']['frame-before']['samples'][0]['file']
        last = directory / report['states']['frame-after']['samples'][0]['file']
        assert first.read_bytes() == last.read_bytes(), 'cancelled preparation changed the complete application frame'
        report['finished_monotonic'] = time.monotonic()
        assert started < report['finished_monotonic'] < deadline
        report['status'] = 'PREPARED'
    except Exception:
        report['error'] = traceback.format_exc()
        raise
    finally: save(directory / 'report.json', report)
    link = {'directory': 'shell-preparation', 'report': file_identity(directory / 'report.json'),
            'process': role.report['process']}
    probe.report['shell_process_preparation'] = link
    role.report['preparation'] = link
    save(role.directory / 'role.json', role.report)


def verify_restore(path, target, expected_before):
    record = load(path)
    validate_tree(record['before']); validate_tree(record['after'])
    assert record['before'] == expected_before and record['after'] == target
    assert record['target'] == identity(raw_json(target)) and record['restored'] and 'error' not in record
    expected = reconciliation(expected_before, target)
    assert record['operations'] == expected and record['completed_operations'] == len(expected)
    events = [json.loads(line) for line in Path(path).with_suffix('.operations.jsonl').read_bytes().splitlines()]
    assert events == [{'completed': index} for index in range(1, len(expected) + 1)]


def _verify(api, out, phases):
    """Independent replay of raw state, cleanup and the fixed second Open."""
    out = Path(out); directory = out / 'shell-environment'
    owner = load(directory / 'owner.json')
    assert owner['schema'] == SCHEMA and owner['status'] == 'PASS' and owner['host_restored']
    assert owner['scope'] == 'SHELL_FIXTURE_ORCHESTRATION'
    assert owner['phases'] == list(phases) and owner['modes'] == list(MODES)
    assert owner['write_root'] == COMMON and owner['readonly_roots'] == list(VIEWS) and owner['limits'] == LIMITS
    assert owner['values_types_presence_only'] is True and owner['current_phase'] is None
    assert type(owner['owner_pid']) is int and owner['owner_pid'] > 0
    for key, name in (('host_before', 'host-before.json'), ('host_after', 'host-after.json'), ('canonical', 'canonical.json')):
        assert file_identity(directory / name) == owner[key]
    host, canonical, after = [load(directory / name) for name in ('host-before.json', 'canonical.json', 'host-after.json')]
    cleanup_before = load(directory / 'host-cleanup-before.json')
    for packet in (host, canonical, after, cleanup_before):
        validate_packet(packet); assert packet['sid'] == owner['sid']
    assert after['trees'][COMMON] == host['trees'][COMMON]
    assert all(after['trees'][root] == cleanup_before['trees'][root] for root in VIEWS)
    verify_restore(directory / 'host-restore.json', host['trees'][COMMON], cleanup_before['trees'][COMMON])
    assert [row['phase'] for row in owner['phase_results']] == list(phases)
    for row in owner['phase_results']:
        assert row['status'] == 'PASS' and row['joined'] and row['launch_attempted'] and row['runner_return_code'] == 0
        assert not any(key in row for key in ('error', 'cleanup_proof_error', 'outer_forced_runner_exit', 'unproved_launch'))
        assert row['runner_dead'] == {'identity': row['runner_identity'], 'wait': 'WAIT_OBJECT_0', 'exit_code': 0}
        path = out / ('desktop-' + row['phase'] + '.jsonl')
        assert file_identity(path) == row['desktop']
        desktop_cleanup(path, row['runner_identity'], successful=True)
    inputs = str(PureWindowsPath(owner['workspace']) / 'inputs')
    assert PureWindowsPath(owner['workspace']).name == 'workspace'
    assert owner['startup_controls'] == verify_startup(api, out, inputs)
    counts = {'roles': 0, 'fixed_open_cancel_cycles': 0, 'second_open_exact_pairs': 0}
    assert {path.name for path in (directory / 'roles').iterdir()} == {'original', 'native'}
    for role in ('original', 'native'):
        assert {path.name for path in (directory / 'roles' / role).iterdir()} == set(MODES)
    processes = set()
    for mode in MODES:
        prepared = []
        for role in ('original', 'native'):
            folder = directory / 'roles' / role / mode
            record = load(folder / 'role.json')
            observed = load(out / role / mode / 'report.json')
            assert record['schema'] == SCHEMA and record['status'] == 'PASS'
            assert (record['mode'], record['role'], record['sid']) == (mode, role, owner['sid'])
            assert record['canonical'] == owner['canonical'] and record['exe'] == observed['exe']
            assert record['phase'] in phases and mode in phases[record['phase']]
            process = record['process']
            assert set(process) == {'pid', 'creation_filetime'} and all(type(value) is int and value > 0 for value in process.values())
            token = (process['pid'], process['creation_filetime'])
            assert token not in processes; processes.add(token)
            assert record['cleanup'] == {'identity': process, 'wait': 'WAIT_OBJECT_0', 'exit_code': 0}
            packets = {name: load(folder / (name + '.json')) for name in ('before', 'start', 'after-app', 'restored')}
            for packet in packets.values():
                validate_packet(packet); assert packet['sid'] == owner['sid']
            assert packets['start']['trees'][COMMON] == packets['restored']['trees'][COMMON] == canonical['trees'][COMMON]
            for a, b in (('before', 'start'), ('after-app', 'restored')):
                assert all(packets[a]['trees'][root] == packets[b]['trees'][root] for root in VIEWS)
            verify_restore(folder / 'restore-before.json', canonical['trees'][COMMON], packets['before']['trees'][COMMON])
            verify_restore(folder / 'restore-after.json', canonical['trees'][COMMON], packets['after-app']['trees'][COMMON])
            link = record['preparation']
            assert link == observed['shell_process_preparation'] and link['directory'] == 'shell-preparation' and link['process'] == process
            preparation_folder = out / role / mode / 'shell-preparation'
            assert file_identity(preparation_folder / 'report.json') == link['report']
            preparation = load(preparation_folder / 'report.json')
            assert preparation['kind'] == 'FIXED_PROCESS_SHELL_PREPARATION' and preparation['status'] == 'PREPARED'
            assert preparation['schema'] == api.SCHEMA and preparation['scope'] == api.SCOPE
            assert preparation['role'] == role and preparation['editing_mode'] == mode
            assert preparation['process'] == process and preparation['exe'] == record['exe']
            assert preparation['bound_seconds'] == PREPARATION_SECONDS and preparation['fixed_open_cancel_cycles'] == 2
            start, end = preparation['started_monotonic'], preparation['finished_monotonic']
            assert 0 < start < end <= start + PREPARATION_SECONDS
            assert preparation['expected_input_folder'] == inputs and preparation['before'] == preparation['after']
            assert preparation['before']['inputs'] == {key: observed['inputs'][key] for key in ('jpeg', 'concatenated')}
            assert preparation['before']['database'] == observed['database_before'] and not preparation['before']['outputs']
            assert set(preparation['states']) == {'frame-before', 'open-1-initial', 'open-2-initial', 'frame-after'}
            assert set(preparation['common_dialog_readiness']) == {'open-1-initial', 'open-2-initial'}
            assert len(preparation['actions']) == 2
            prior = start
            for index, action in enumerate(preparation['actions'], 1):
                assert set(action) == {'index', 'command', 'cancel', 'hwnd', 'is_window_after',
                                       'started_monotonic', 'finished_monotonic'}
                assert prior < action['started_monotonic'] < action['finished_monotonic'] < end
                prior = action['finished_monotonic']
                assert action['index'] == index and action['command'] == 0xe101 and action['cancel'] == 2
                assert type(action['hwnd']) is int and action['hwnd'] > 0 and action['is_window_after'] is False
                state = preparation['states'][f'open-{index}-initial']
                assert_input_folder(state['state'], inputs)
                for sample in state['samples']:
                    sequence = str(int(Path(sample['file']).stem.rsplit('-', 1)[1]))
                    scene = preparation['desktop_capture_scenes'][sequence]
                    assert scene['before']['target_hwnd'] == scene['after']['target_hwnd'] == action['hwnd']
            for report in (preparation, observed):
                assert all(scene[side]['process_pid'] == process['pid'] for scene in report['desktop_capture_scenes'].values()
                           for side in ('before', 'after'))
            verify_mouse_caption(preparation)
            images = verify_captures(api, preparation_folder, preparation)
            assert preparation['states']['frame-before']['state'] == preparation['states']['frame-after']['state']
            assert images['frame-before'] == images['frame-after']
            prepared.append((preparation, images))
            counts['roles'] += 1; counts['fixed_open_cancel_cycles'] += 2
        first, second = prepared
        # Only these new setup observations live outside the unchanged
        # ordinary states. The second fixed Open and both surrounding frames
        # are additional strict A/B surfaces, never a convenient retry.
        for name in ('frame-before', 'open-2-initial', 'frame-after'):
            assert api.ui.contract(first[0]['states'][name]['state'], True) == api.ui.contract(second[0]['states'][name]['state'], False), (
                'fixed preparation A/B complete controls differ', mode, name)
            assert first[1][name] == second[1][name], ('fixed preparation A/B full RGB differs', mode, name)
        counts['second_open_exact_pairs'] += 1
    assert counts == {'roles': 12, 'fixed_open_cancel_cycles': 24, 'second_open_exact_pairs': 6}
    return counts


def verify(api, out, phases):
    result = {'status': 'FAIL', 'schema': SCHEMA, 'scope': 'SHELL_FIXTURE_ONLY',
              'existing_editing_comparisons_unchanged': True}
    try:
        result['counts'] = _verify(api, Path(out), phases)
        result['status'] = 'PASS'
    except Exception:
        result['error'] = traceback.format_exc()
        raise
    finally: save(Path(out) / 'shell-environment/verification.json', result)
    return result


class Registry:
    """Native 64-bit HKCU raw reads and one literal writable subtree."""
    def __init__(self):
        assert os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
        assert C.sizeof(C.c_void_p) == 8
        import winreg
        self.winreg = winreg
        self.advapi = C.WinDLL('advapi32', use_last_error=True)
        self.kernel = C.WinDLL('kernel32', use_last_error=True)
        self.open_key = self.api(self.advapi, 'RegOpenKeyExW', W.LONG,
                                 W.HKEY, W.LPCWSTR, W.DWORD, W.DWORD, C.POINTER(W.HKEY))
        self.close_key = self.api(self.advapi, 'RegCloseKey', W.LONG, W.HKEY)
        self.query = self.api(self.advapi, 'RegQueryValueExW', W.LONG,
                              W.HKEY, W.LPCWSTR, W.LPVOID, C.POINTER(W.DWORD), W.LPVOID, C.POINTER(W.DWORD))
        self.enum_value = self.api(self.advapi, 'RegEnumValueW', W.LONG, W.HKEY, W.DWORD,
                                   W.LPWSTR, C.POINTER(W.DWORD), W.LPVOID, W.LPVOID, W.LPVOID, W.LPVOID)
        self.set_value = self.api(self.advapi, 'RegSetValueExW', W.LONG,
                                  W.HKEY, W.LPCWSTR, W.DWORD, W.DWORD, W.LPVOID, W.DWORD)
        self.delete_value = self.api(self.advapi, 'RegDeleteValueW', W.LONG, W.HKEY, W.LPCWSTR)
        self.delete_key = self.api(self.advapi, 'RegDeleteKeyExW', W.LONG, W.HKEY, W.LPCWSTR, W.DWORD, W.DWORD)
        self.current_process = self.api(self.kernel, 'GetCurrentProcess', W.HANDLE)
        self.close_handle = self.api(self.kernel, 'CloseHandle', W.BOOL, W.HANDLE)
        self.wait = self.api(self.kernel, 'WaitForSingleObject', W.DWORD, W.HANDLE, W.DWORD)
        self.process_id = self.api(self.kernel, 'GetProcessId', W.DWORD, W.HANDLE)
        self.process_times = self.api(self.kernel, 'GetProcessTimes', W.BOOL, W.HANDLE,
                                       C.POINTER(W.FILETIME), C.POINTER(W.FILETIME), C.POINTER(W.FILETIME), C.POINTER(W.FILETIME))
        self.exit_code = self.api(self.kernel, 'GetExitCodeProcess', W.BOOL, W.HANDLE, C.POINTER(W.DWORD))
        self.hive = W.HKEY(C.c_void_p(-2147483647).value)  # HKEY_CURRENT_USER
        self.sid = self.user_sid()

    @staticmethod
    def api(library, name, result, *arguments):
        function = getattr(library, name)
        function.restype, function.argtypes = result, arguments
        return function

    def user_sid(self):
        token = W.HANDLE()
        open_token = self.api(self.advapi, 'OpenProcessToken', W.BOOL, W.HANDLE, W.DWORD, C.POINTER(W.HANDLE))
        get_info = self.api(self.advapi, 'GetTokenInformation', W.BOOL, W.HANDLE, C.c_int, W.LPVOID, W.DWORD, C.POINTER(W.DWORD))
        convert = self.api(self.advapi, 'ConvertSidToStringSidW', W.BOOL, W.LPVOID, C.POINTER(W.LPWSTR))
        free = self.api(self.kernel, 'LocalFree', W.HANDLE, W.HANDLE)
        assert open_token(self.current_process(), 8, C.byref(token))
        try:
            size = W.DWORD()
            assert not get_info(token, 1, None, 0, C.byref(size)) and C.get_last_error() == 122
            assert 0 < size.value <= 65536
            buffer = C.create_string_buffer(size.value)
            assert get_info(token, 1, buffer, len(buffer), C.byref(size))
            sid = C.c_void_p.from_buffer(buffer).value
            text = W.LPWSTR()
            assert convert(sid, C.byref(text))
            try: return text.value
            finally: assert not free(C.cast(text, W.HANDLE))
        finally: assert self.close_handle(token)

    def handle(self, root, relative='', access=0x20019):
        assert root in ROOTS and '\0' not in relative
        handle = W.HKEY()
        # OPEN_LINK prevents following a registry link outside the fixed root;
        # a REG_LINK value is rejected by the complete snapshot validator.
        error = self.open_key(self.hive, root + ('\\' + relative if relative else ''), 8, access | 0x100, C.byref(handle))
        if error == 2: return None
        assert error == 0, ('registry open', root, relative, error)
        return handle

    def tree(self, root):
        assert root in ROOTS
        deadline, rows, total, values = time.monotonic() + LIMITS['snapshot_seconds'], [], 0, 0
        names_buffer = C.create_unicode_buffer(16384)
        def walk(relative, depth):
            nonlocal total, values
            assert time.monotonic() < deadline and depth <= LIMITS['depth']
            handle = self.handle(root, relative)
            if handle is None:
                assert not relative and not rows, ('key disappeared during snapshot', root, relative)
                return False
            try:
                child_count, value_count, _ = self.winreg.QueryInfoKey(handle.value)
                assert len(rows) < LIMITS['keys'] and value_count + values <= LIMITS['values']
                assert child_count + len(rows) < LIMITS['keys']
                row = {'path': relative, 'values': []}; rows.append(row)
                total += len(relative.encode('utf-16-le'))
                for index in range(value_count):
                    assert time.monotonic() < deadline
                    count = W.DWORD(len(names_buffer))
                    assert self.enum_value(handle, index, names_buffer, C.byref(count), None, None, None, None) == 0
                    name = names_buffer[:count.value]
                    kind, size = W.DWORD(), W.DWORD()
                    assert self.query(handle, name, None, C.byref(kind), None, C.byref(size)) == 0
                    assert size.value <= LIMITS['value_bytes']
                    raw = C.create_string_buffer(max(1, size.value)); original_kind, original_size = kind.value, size.value
                    assert self.query(handle, name, None, C.byref(kind), raw, C.byref(size)) == 0
                    assert (kind.value, size.value) == (original_kind, original_size)
                    assert kind.value != 6, 'refuse registry symbolic links'
                    row['values'].append({'name': name, 'type': kind.value, 'hex': raw.raw[:size.value].hex()})
                    total += size.value + len(name.encode('utf-16-le')); values += 1
                    assert total <= LIMITS['bytes']
                row['values'].sort(key=lambda value: value['name'])
                children = sorted(self.winreg.EnumKey(handle.value, index) for index in range(child_count))
                assert len(set(children)) == child_count
            finally: assert self.close_key(handle) == 0
            for child in children: walk(relative + ('\\' if relative else '') + child, depth + 1)
            return True
        present = walk('', 0)
        result = {'root': root, 'view': 'native64', 'exists': present, 'keys': sorted(rows, key=lambda row: row['path'])}
        validate_tree(result, root)
        return result

    def packet(self):
        trees = {root: self.tree(root) for root in ROOTS}
        # Detect a changing subtree before it can become a write baseline.
        assert trees == {root: self.tree(root) for root in ROOTS}, 'registry changed during bounded snapshot'
        return {'schema': SCHEMA, 'sid': self.sid, 'limits': LIMITS, 'trees': trees}

    def restore(self, target, journal, expected_current):
        journal = Path(journal)
        assert not journal.exists(), 'exclusive registry restore evidence'
        validate_tree(target)
        validate_tree(expected_current)
        current = self.tree(COMMON)
        assert current == expected_current == self.tree(COMMON), 'registry changed before reconciliation'
        plan = reconciliation(current, target)
        row = {'target': identity(raw_json(target)), 'before': current, 'operations': plan,
               'completed_operations': 0, 'after': None, 'restored': False}
        save(journal, row)
        try:
            deadline = time.monotonic() + LIMITS['restore_seconds']
            with journal.with_suffix('.operations.jsonl').open('xb') as events:
                for operation in plan:
                    assert time.monotonic() < deadline, 'bounded registry reconciliation'
                    path = operation['path']
                    if operation['operation'] == 'delete_key':
                        assert self.delete_key(self.hive, COMMON + ('\\' + path if path else ''), 0x100, 0) == 0
                    else:
                        handle = self.handle(COMMON, path, 2)
                        assert handle is not None
                        try:
                            if operation['operation'] == 'delete_value':
                                assert self.delete_value(handle, operation['name']) == 0
                            else:
                                value = operation['value']; raw = bytes.fromhex(value['hex'])
                                buffer = C.create_string_buffer(raw, max(1, len(raw)))
                                assert self.set_value(handle, value['name'], 0, value['type'], buffer, len(raw)) == 0
                        finally: assert self.close_key(handle) == 0
                    row['completed_operations'] += 1
                    events.write(raw_json({'completed': row['completed_operations']})); events.flush()
            row['after'] = self.tree(COMMON)
            assert row['after'] == target == self.tree(COMMON), 'literal post-restore registry readback differs'
            row['restored'] = True
        except Exception:
            row['error'] = traceback.format_exc()
            raise
        finally: save(journal, row)
        return row

    def process(self, process):
        handle = W.HANDLE(int(process._handle))
        created, exited, kernel, user = (W.FILETIME() for _ in range(4))
        assert self.process_id(handle) == process.pid
        assert self.process_times(handle, C.byref(created), C.byref(exited), C.byref(kernel), C.byref(user))
        creation = (created.dwHighDateTime << 32) | created.dwLowDateTime
        assert creation > 0
        return {'pid': process.pid, 'creation_filetime': creation}

    def dead(self, process):
        assert self.wait(W.HANDLE(int(process._handle)), 0) == 0, 'owned application must be joined before registry restore'
        code = W.DWORD()
        assert self.exit_code(W.HANDLE(int(process._handle)), C.byref(code))
        return {'identity': self.process(process), 'wait': 'WAIT_OBJECT_0', 'exit_code': code.value}
