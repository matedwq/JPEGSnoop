#!/usr/bin/env python3
"""Bounded CommonDialog fixture state for exact ordinary-product observations.

ComDlg32 values/subkeys may be reconciled. The four startup hot roles also own
exactly the BagMRU root MRUListEx value between an immutable cold seed and a
proved joined boundary. Its raw outputs are compared across the fixed cohort;
all other folder-view fields remain read only. Ordinary capture gates remain
strict. Registry key write times and internal Shell caches are not restored.
"""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import math
import os
import sys
from pathlib import Path, PureWindowsPath
import subprocess
import time
import traceback
import P7ShellFixedRefresh as fixed_refresh

SCHEMA = 'jpeg-snoop-p7-shell-environment-v1'
COMMON = r'Software\Microsoft\Windows\CurrentVersion\Explorer\ComDlg32'
VIEWS = (r'Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\Bags',
         r'Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\BagMRU')
ROOTS = (COMMON, *VIEWS)
MODES = ('document', 'batch-complete', 'batch-stop',
         'edit-new', 'edit-open', 'edit-close', 'edit-save-as',
         'file-drop', 'failed-open', 'edit-modeless-owner',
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
        assert all(sum(tuple(modes).count(mode) for modes in phases.values()) == 1 for mode in MODES)
        verify_startup_schedule(phases)
        self.directory = self.out / 'shell-environment'
        self.directory.mkdir(exist_ok=False)
        self.registry, self.safe = Registry(), True
        self.report = {'schema': SCHEMA, 'status': 'FAIL', 'phases': list(phases), 'modes': list(MODES),
                       'scope': 'SHELL_FIXTURE_ORCHESTRATION',
                       'write_root': COMMON, 'readonly_roots': [VIEWS[0]], 'limits': LIMITS,
                       'readonly_bagmru_remainder': {'root': VIEWS[1], 'except_root_value': STARTUP_MRU_NAME},
                       'startup_owned_value': startup_mru_scope(),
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
            if phase == 'startup-shell':
                try:
                    self.report['startup_mru_cleanup'] = finish_startup_mru_scope(
                        self.registry, self.directory, row, process, desktop)
                    assert self.report['startup_mru_cleanup']['status'] in ('NOT_STARTED', 'RESTORED_NO_DRIFT'), (
                        'startup MRU scope cleanup failed or observed drift', self.report['startup_mru_cleanup'])
                except Exception:
                    row['startup_mru_cleanup_error'] = traceback.format_exc()
                    save(self.directory / 'owner.json', self.report)
                    raise
            save(self.directory / 'owner.json', self.report)
        if phase == 'startup-shell':
            self.report['startup_controls'] = verify_startup(self.api, self.out)
            self.report['startup_fixture'] = verify_startup_fixture(self.api, self.out, self.phases)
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
    if _active_startup is not None:
        _active_startup.bind(process)
        return
    if _active_role is not None:
        _active_role.bind(process)
        bind_prefix_to_role(_active_role)


def wrap_observe(api, original):
    assert not getattr(original, '_p7_shell_wrapper', False), 'ordinary observe configured twice'
    def observed(executable, mode, folder, work, fixture, expected_dpi):
        if mode not in MODES: return original(executable, mode, folder, work, fixture, expected_dpi)
        with Role(api, executable, mode, folder, work):
            return original(executable, mode, folder, work, fixture, expected_dpi)
    observed._p7_shell_wrapper = True
    return observed


# Startup is a separate fixed route. Later Role preparation and original
# prefixes use the fixed scope below; these eight applications already belong to P44.
STARTUP_SCHEMA = 'jpeg-snoop-p7-startup-shell-seed-v2'
STARTUP_POLICY = 'fixed-cold-seed-four-hot-MRU-output-matrices-v2'
STARTUP_MRU_ROOT = VIEWS[1]
STARTUP_MRU_NAME = 'MRUListEx'
STARTUP_MRU_JOURNAL = 'jpeg-snoop-p7-startup-root-MRU-restore-v1'
STARTUP_COLD_MODES = ('shell-cold', 'shell-preparation')
STARTUP_HOT_MODES = ('shell-control-a', 'shell-control-b')
STARTUP_ORDER = tuple((mode, role) for mode in (*STARTUP_COLD_MODES, *STARTUP_HOT_MODES)
                      for role in ('original', 'native'))
_active_startup = None
_startup_admission = None
_startup_early_failure = None


def startup_mru_scope():
    return {'root': STARTUP_MRU_ROOT, 'path': '', 'name': STARTUP_MRU_NAME, 'type': 3,
            'begins': 'immutable-cold-seed', 'ends': 'same-cold-seed-value-restored-after-drain',
            'key_creation_deletion': False, 'type_changes': False,
            'restores_product_cold_history': False, 'complete_internal_Shell_state_claim': False}


def startup_mru_value(tree):
    """Validate the declared raw fixture representation, without reordering it."""
    validate_tree(tree, STARTUP_MRU_ROOT)
    assert tree['exists'] and tree['keys'][0]['path'] == '', 'startup MRU root must already exist'
    values = tree['keys'][0]['values']
    matches = [value for value in values if value['name'] == STARTUP_MRU_NAME]
    assert len(matches) == 1 and matches[0]['type'] == 3, 'startup MRU must exist with REG_BINARY type'
    value = matches[0]
    raw = bytes.fromhex(value['hex'])
    assert len(raw) >= 8 and len(raw) % 4 == 0, 'nonempty DWORD MRU IDs plus terminal sentinel required'
    words = [int.from_bytes(raw[index:index + 4], 'little') for index in range(0, len(raw), 4)]
    assert words[-1] == 0xffffffff and 0xffffffff not in words[:-1], 'one final MRU sentinel'
    ids = words[:-1]
    assert len(ids) == len(set(ids)), 'MRU IDs must be unique'
    numeric = [value for value in values if value['name'].isascii() and value['name'].isdecimal()]
    assert all(value['name'] == str(int(value['name'])) and value['type'] == 3 for value in numeric)
    assert set(ids) == {int(value['name']) for value in numeric}, 'MRU IDs must match the existing root entries exactly'
    paths = {row['path'] for row in tree['keys']}
    assert all(str(number) in paths for number in ids), 'every declared root item must retain its child key'
    return value, ids


def startup_mru_after(current, target):
    """Full expected tree after the one allowed value write; no other edit."""
    current_value, current_ids = startup_mru_value(current)
    target_value, target_ids = startup_mru_value(target)
    assert set(current_ids) == set(target_ids) and len(current_ids) == len(target_ids)
    assert current_value['name'] == target_value['name'] and current_value['type'] == target_value['type']
    after = json.loads(raw_json(current))
    rows = after['keys'][0]['values']
    index = next(index for index, value in enumerate(rows) if value['name'] == STARTUP_MRU_NAME)
    rows[index] = json.loads(raw_json(target_value))
    return after


def verify_startup_mru_restore(path, target, expected_before):
    record = load(path)
    assert set(record) == {'schema', 'scope', 'before', 'target', 'expected_after', 'operation',
                           'completed_operations', 'after', 'restored'}
    assert record['schema'] == STARTUP_MRU_JOURNAL and record['scope'] == startup_mru_scope()
    expected_after = startup_mru_after(expected_before, target)
    before_value, _ = startup_mru_value(expected_before)
    target_value, _ = startup_mru_value(target)
    operation = None if before_value == target_value else {
        'operation': 'set', 'root': STARTUP_MRU_ROOT, 'path': '', 'value': target_value}
    assert record['before'] == expected_before and record['target'] == identity(raw_json(target))
    assert record['expected_after'] == expected_after and record['after'] == expected_after
    assert record['operation'] == operation
    assert type(record['completed_operations']) is int and record['completed_operations'] == int(operation is not None)
    assert record['restored'] is True
    events = [json.loads(line) for line in Path(path).with_suffix('.operations.jsonl').read_bytes().splitlines()]
    assert events == ([{'completed': 1}] if operation is not None else [])
    return {'journal': file_identity(path), 'writes': int(operation is not None),
            'raw_value': identity(bytes.fromhex(target_value['hex']))}


def verify_startup_view_outputs(seed, rows):
    """Predeclared two full-VIEWS matrices. Raw MRU bytes are never sorted."""
    assert [(row['mode'], row['role']) for row in rows] == list(STARTUP_ORDER[4:])
    assert all(set(row) == {'mode', 'role', 'post-preparation', 'after-app'} for row in rows)
    stages = {}
    for stage in ('post-preparation', 'after-app'):
        packets = []
        for row in rows:
            packet = row[stage]
            verify_startup_packet(seed, packet, stage)
            views = {root: packet['trees'][root] for root in VIEWS}
            packets.append((row['mode'], row['role'], packet, views))
        pairs = []
        for index, (left_mode, left_role, left_packet, left) in enumerate(packets):
            for right_mode, right_role, right_packet, right in packets[index + 1:]:
                assert left == right, ('startup full VIEWS outputs differ', stage,
                                       left_mode, left_role, right_mode, right_role)
                pairs.append({'left': [left_mode, left_role], 'right': [right_mode, right_role],
                              'left_packet': identity(raw_json(left_packet)),
                              'right_packet': identity(raw_json(right_packet)),
                              'full_views': identity(raw_json(left))})
        assert len(pairs) == 6
        stages[stage] = pairs
    return {'policy': STARTUP_POLICY, 'seed': identity(raw_json(seed)), 'stages': stages,
            'exact_full_views_pairs': 12, 'includes_raw_MRU_bytes': True,
            'COMMON_compared_as_output': False, 'output_replaces_next_input': False}


def prepares_shell_mode(mode):
    return mode in MODES or mode in STARTUP_HOT_MODES


def verify_startup_schedule(phases):
    expected = ('first-run-decline', 'first-run-accept', *STARTUP_COLD_MODES, *STARTUP_HOT_MODES)
    assert next(iter(phases)) == 'startup-shell' and tuple(phases['startup-shell']) == expected
    assert all(sum(mode in modes for modes in phases.values()) == 1 for mode in expected)
    return STARTUP_ORDER


def verify_startup_normal_record(record, mode, role, sid):
    """Pure held-handle admission; replay also binds the literal report files."""
    assert (mode, role) in STARTUP_ORDER
    assert record['schema'] == STARTUP_SCHEMA and record['policy'] == STARTUP_POLICY
    assert record['status'] == 'PASS' and record['phase'] == 'startup-shell'
    assert (record['mode'], record['role'], record['sid']) == (mode, role, sid)
    assert record['kind'] == ('STARTUP_HOT_ROLE' if mode in STARTUP_HOT_MODES else 'STARTUP_COLD_TRACE')
    assert record['normal_observe_return'] is True and record['primary_status'] == 'OBSERVED'
    assert record['profile_entry'] is None and record['profile_restored_snapshot'] is None
    assert record['profile_restored'] is True and record['default_directory_restored'] is True
    assert not any(key in record for key in ('error', 'cleanup_error', 'unproved_launch',
                                            'forced_owned_exit', 'forced_exit', 'operation_error',
                                            'cleanup_attempt_errors'))
    process = record['process']
    assert set(process) == {'pid', 'creation_filetime'}
    assert all(type(value) is int and value > 0 for value in process.values())
    assert record['cleanup'] == {'identity': process, 'wait': 'WAIT_OBJECT_0', 'exit_code': 0}
    times = record['joined_process_times']
    assert set(times) == {'creation_filetime', 'exit_filetime', 'kernel_filetime', 'user_filetime'}
    assert all(type(value) is int and value >= 0 for value in times.values())
    assert times['creation_filetime'] == process['creation_filetime'] < times['exit_filetime']
    for key in ('primary_report', 'exe'):
        value = record[key]
        assert set(value) == {'bytes', 'sha256'} and type(value['bytes']) is int and value['bytes'] > 0
        assert type(value['sha256']) is str and len(value['sha256']) == 64
        assert all(char in '0123456789abcdef' for char in value['sha256'])
    if mode in STARTUP_HOT_MODES:
        assert record['seed_restored'] is True and record['preparation_checked'] is True
        assert record['preparation']['process'] == process
        assert record['mru_restored'] is True
        assert set(record['mru_restore']) == {'bytes', 'sha256'}
        assert type(record['mru_restore']['bytes']) is int and record['mru_restore']['bytes'] > 0
        assert type(record['mru_restore']['sha256']) is str and len(record['mru_restore']['sha256']) == 64
        assert all(char in '0123456789abcdef' for char in record['mru_restore']['sha256'])
    return process


def verify_startup_seed(seed, completed, sid):
    assert set(seed) == {'schema', 'policy', 'sid', 'cold_completed', 'packet'}
    assert seed['schema'] == STARTUP_SCHEMA and seed['policy'] == STARTUP_POLICY and seed['sid'] == sid
    assert [(row['mode'], row['role']) for row in completed] == list(STARTUP_ORDER[:4])
    assert seed['cold_completed'] == completed
    validate_packet(seed['packet'])
    assert seed['packet']['sid'] == sid
    startup_mru_value(seed['packet']['trees'][STARTUP_MRU_ROOT])
    return identity(raw_json(seed))


def verify_startup_packet(seed, packet, stage):
    assert stage in ('before', 'start', 'post-preparation', 'after-app', 'restored')
    validate_packet(seed['packet']); validate_packet(packet)
    assert seed['sid'] == seed['packet']['sid'] == packet['sid']
    expected_mru_tree = seed['packet']['trees'][STARTUP_MRU_ROOT]
    current_mru_tree = packet['trees'][STARTUP_MRU_ROOT]
    restored_mru_tree = startup_mru_after(current_mru_tree, expected_mru_tree)
    assert packet['trees'][VIEWS[0]] == seed['packet']['trees'][VIEWS[0]], (
        'startup read-only Bags tree differs from the declared seed', stage)
    assert restored_mru_tree == expected_mru_tree, (
        'startup read-only BagMRU remainder differs from the declared seed', stage)
    full_views_equal = all(packet['trees'][root] == seed['packet']['trees'][root] for root in VIEWS)
    if stage in ('before', 'start', 'restored'):
        assert full_views_equal, ('startup MRU input/restoration differs from the immutable seed', stage)
    if stage in ('start', 'restored'):
        assert packet['trees'][COMMON] == seed['packet']['trees'][COMMON], (
            'startup CommonDialog seed readback differs', stage)
    value, ids = startup_mru_value(current_mru_tree)
    return {'stage': stage, 'packet': identity(raw_json(packet)), 'readonly_views_equal': full_views_equal,
            'readonly_remainder_equal': True, 'raw_MRU_value': identity(raw_json(value)),
            'MRU_ids_in_observed_order': ids, 'MRU_output_requires_cohort_matrix': stage in ('post-preparation', 'after-app'),
            'common_seed_required': stage in ('start', 'restored')}


class StartupAdmission:
    """One-way admission used by production orchestration and portable controls.

    P44 deliberately continues after a role error. This latch prevents the next
    call from replacing a failed seed or launching another startup application.
    """
    def __init__(self, sid, state=None):
        assert type(sid) is str and sid.startswith('S-1-')
        self.state = state if state is not None else {
            'schema': STARTUP_SCHEMA, 'policy': STARTUP_POLICY, 'sid': sid,
            'status': 'RUNNING', 'completed': [], 'active': None, 'seed': None, 'failure': None}
        self.check(sid)

    def check(self, sid=None):
        state = self.state
        assert set(state) == {'schema', 'policy', 'sid', 'status', 'completed', 'active', 'seed', 'failure'}
        assert state['schema'] == STARTUP_SCHEMA and state['policy'] == STARTUP_POLICY
        if sid is not None: assert state['sid'] == sid
        assert state['status'] in ('RUNNING', 'COMPLETE', 'FAILED')
        rows = state['completed']
        assert type(rows) is list and len(rows) <= len(STARTUP_ORDER)
        assert [(row['mode'], row['role']) for row in rows] == list(STARTUP_ORDER[:len(rows)])
        tokens = set(); prior_exit = 0
        for row in rows:
            assert set(row) == {'mode', 'role', 'receipt', 'process', 'joined_process_times'}
            process, times = row['process'], row['joined_process_times']
            assert set(process) == {'pid', 'creation_filetime'}
            assert all(type(value) is int and value > 0 for value in process.values())
            assert set(times) == {'creation_filetime', 'exit_filetime', 'kernel_filetime', 'user_filetime'}
            assert all(type(value) is int and value >= 0 for value in times.values())
            assert prior_exit < process['creation_filetime'] == times['creation_filetime'] < times['exit_filetime']
            prior_exit = times['exit_filetime']
            token = (process['pid'], process['creation_filetime'])
            assert token not in tokens; tokens.add(token)
            receipt = row['receipt']
            assert set(receipt) == {'bytes', 'sha256'} and type(receipt['bytes']) is int and receipt['bytes'] > 0
            assert type(receipt['sha256']) is str and len(receipt['sha256']) == 64
            assert all(char in '0123456789abcdef' for char in receipt['sha256'])
        if state['active'] is not None:
            assert len(rows) < len(STARTUP_ORDER)
            assert state['active'] == dict(zip(('mode', 'role'), STARTUP_ORDER[len(rows)]))
        if state['seed'] is not None:
            assert len(rows) >= 4
            assert set(state['seed']) == {'bytes', 'sha256'} and type(state['seed']['bytes']) is int and state['seed']['bytes'] > 0
            assert type(state['seed']['sha256']) is str and len(state['seed']['sha256']) == 64
            assert all(char in '0123456789abcdef' for char in state['seed']['sha256'])
        if len(rows) > 4: assert state['seed'] is not None
        if state['status'] == 'FAILED':
            assert type(state['failure']) is str and state['failure']
        else: assert state['failure'] is None
        if state['status'] == 'COMPLETE':
            assert len(rows) == 8 and state['active'] is None and state['seed'] is not None
        return state

    def begin(self, mode, role):
        state = self.check()
        assert state['status'] == 'RUNNING' and state['active'] is None, 'startup prerequisite failure is sticky'
        index = len(state['completed'])
        assert index < 8 and (mode, role) == STARTUP_ORDER[index], 'fixed startup role order'
        if index >= 4: assert state['seed'] is not None, 'hot role requires the immutable cold seed'
        else: assert state['seed'] is None
        state['active'] = {'mode': mode, 'role': role}

    def establish_seed(self, packet):
        state = self.check()
        assert state['status'] == 'RUNNING' and state['active'] is None
        assert len(state['completed']) == 4 and state['seed'] is None, 'startup seed is created exactly once'
        seed = {'schema': STARTUP_SCHEMA, 'policy': STARTUP_POLICY, 'sid': state['sid'],
                'cold_completed': json.loads(raw_json(state['completed'])), 'packet': packet}
        state['seed'] = verify_startup_seed(seed, state['completed'], state['sid'])
        return seed

    def complete(self, record, receipt):
        state = self.check()
        assert state['status'] == 'RUNNING' and state['active'] is not None
        mode, role = state['active']['mode'], state['active']['role']
        verify_startup_normal_record(record, mode, role, state['sid'])
        if mode in STARTUP_HOT_MODES: assert record['seed'] == state['seed']
        row = {'mode': mode, 'role': role, 'receipt': receipt,
               'process': record['process'], 'joined_process_times': record['joined_process_times']}
        # Validate the proposed transition before changing the live ledger.
        proposed = json.loads(raw_json(state))
        proposed['completed'].append(row); proposed['active'] = None
        if len(proposed['completed']) == 8: proposed['status'] = 'COMPLETE'
        StartupAdmission(state['sid'], proposed)
        state.update(proposed)

    def fail(self, reason):
        assert type(reason) is str and reason
        if self.state['status'] != 'FAILED':
            self.state['status'] = 'FAILED'; self.state['failure'] = reason
        return self.state


def load_startup_mru_seed(directory, sid):
    """A fallback target must retain the actual four normal cold receipt pins."""
    directory = Path(directory)
    state = StartupAdmission(sid, load(directory / 'admission.json')).state
    assert state['seed'] is not None and len(state['completed']) >= 4
    seed = load(directory / 'seed.json')
    assert verify_startup_seed(seed, state['completed'][:4], sid) == state['seed'] == file_identity(directory / 'seed.json')
    for entry, (mode, role) in zip(state['completed'][:4], STARTUP_ORDER[:4]):
        path = directory / 'roles' / role / mode / 'role.json'
        assert file_identity(path) == entry['receipt']
        record = load(path)
        verify_startup_normal_record(record, mode, role, sid)
        assert record['process'] == entry['process'] and record['joined_process_times'] == entry['joined_process_times']
    return seed, state


def finish_startup_mru_scope(registry, parent_directory, phase, process, desktop):
    """Parent fallback after the actual runner and all owned children drained.

    A recovery never upgrades a failed phase. Unexpected parent-side drift is
    itself FAIL even when the one value can be restored successfully.
    """
    directory = Path(parent_directory) / 'startup'
    directory.mkdir(exist_ok=True)
    path = directory / 'scope-cleanup.json'
    assert not path.exists()
    report = {'schema': STARTUP_SCHEMA, 'policy': STARTUP_POLICY, 'scope': startup_mru_scope(),
              'status': 'FAIL', 'scope_started': (directory / 'seed.json').exists(),
              'phase_status': phase['status'], 'drain': None, 'seed': None,
              'admission': None, 'before': None, 'after': None, 'restore': None,
              'unexpected_parent_drift': None}
    save(path, report)
    try:
        if not report['scope_started']:
            if (directory / 'admission.json').exists():
                state = StartupAdmission(registry.sid, load(directory / 'admission.json')).state
                assert state['seed'] is None, 'bound seed file disappeared'
            report['status'] = 'NOT_STARTED'
        else:
            assert phase['phase'] == 'startup-shell' and phase['joined'] is True
            assert process is not None, 'no original held runner handle; MRU fallback is blocked'
            actual = registry.dead(process)
            assert actual == phase['runner_dead'] and actual['identity'] == phase['runner_identity']
            assert actual['wait'] == 'WAIT_OBJECT_0' and type(actual['exit_code']) is int
            desktop_cleanup(desktop, actual['identity'])
            assert file_identity(desktop) == phase['desktop']
            report['drain'] = {'runner_dead': actual, 'desktop': file_identity(desktop)}
            seed, state = load_startup_mru_seed(directory, registry.sid)
            report['seed'] = file_identity(directory / 'seed.json')
            report['admission'] = file_identity(directory / 'admission.json')
            before = registry.packet(); validate_packet(before)
            assert before['sid'] == seed['sid']
            save(directory / 'scope-before.json', before)
            report['before'] = file_identity(directory / 'scope-before.json')
            report['unexpected_parent_drift'] = any(
                before['trees'][root] != seed['packet']['trees'][root] for root in VIEWS)
            restore_error = None
            try:
                registry.restore_startup_mru(seed['packet']['trees'][STARTUP_MRU_ROOT],
                    directory / 'restore-mru-scope.json', before['trees'][STARTUP_MRU_ROOT])
                report['restore'] = verify_startup_mru_restore(directory / 'restore-mru-scope.json',
                    seed['packet']['trees'][STARTUP_MRU_ROOT], before['trees'][STARTUP_MRU_ROOT])
            except Exception:
                restore_error = traceback.format_exc()
                report['restore_error'] = restore_error
            after = registry.packet(); validate_packet(after)
            save(directory / 'scope-after.json', after)
            report['after'] = file_identity(directory / 'scope-after.json')
            expected = json.loads(raw_json(before))
            expected['trees'][STARTUP_MRU_ROOT] = startup_mru_after(
                before['trees'][STARTUP_MRU_ROOT], seed['packet']['trees'][STARTUP_MRU_ROOT])
            assert after == expected, 'MRU fallback changed or raced with another packet field'
            assert all(after['trees'][root] == seed['packet']['trees'][root] for root in VIEWS)
            assert restore_error is None, 'a failed MRU restore is not promoted by its later readback'
            report['status'] = 'FAIL_DRIFT_RESTORED' if report['unexpected_parent_drift'] else 'RESTORED_NO_DRIFT'
    except Exception:
        report['error'] = traceback.format_exc()
    finally:
        save(path, report)
    return {'status': report['status'], 'report': file_identity(path)}


def verify_startup_mru_scope(out, owner, seed):
    directory = Path(out) / 'shell-environment/startup'
    path = directory / 'scope-cleanup.json'
    report = load(path)
    assert owner['startup_mru_cleanup'] == {'status': 'RESTORED_NO_DRIFT', 'report': file_identity(path)}
    assert set(report) == {'schema', 'policy', 'scope', 'status', 'scope_started', 'phase_status',
                           'drain', 'seed', 'admission', 'before', 'after', 'restore', 'unexpected_parent_drift'}
    assert report['schema'] == STARTUP_SCHEMA and report['policy'] == STARTUP_POLICY
    assert report['scope'] == startup_mru_scope() and report['status'] == 'RESTORED_NO_DRIFT'
    assert report['scope_started'] is True and report['unexpected_parent_drift'] is False
    assert report['phase_status'] == 'PASS'
    bound_seed, state = load_startup_mru_seed(directory, owner['sid'])
    assert bound_seed == seed and state['status'] == 'COMPLETE'
    assert report['seed'] == file_identity(directory / 'seed.json')
    assert report['admission'] == file_identity(directory / 'admission.json')
    phase = owner['phase_results'][0]
    assert phase['phase'] == 'startup-shell' and phase['status'] == 'PASS' and phase['joined'] is True
    assert phase['runner_dead'] == {'identity': phase['runner_identity'], 'wait': 'WAIT_OBJECT_0', 'exit_code': 0}
    desktop = Path(out) / 'desktop-startup-shell.jsonl'
    desktop_cleanup(desktop, phase['runner_identity'], successful=True)
    assert report['drain'] == {'runner_dead': phase['runner_dead'], 'desktop': file_identity(desktop)}
    assert phase['desktop'] == file_identity(desktop)
    before, after = load(directory / 'scope-before.json'), load(directory / 'scope-after.json')
    assert report['before'] == file_identity(directory / 'scope-before.json')
    assert report['after'] == file_identity(directory / 'scope-after.json')
    for packet in (before, after):
        validate_packet(packet); assert packet['sid'] == owner['sid']
        assert all(packet['trees'][root] == seed['packet']['trees'][root] for root in VIEWS)
    assert before == after
    restore = verify_startup_mru_restore(directory / 'restore-mru-scope.json',
        seed['packet']['trees'][STARTUP_MRU_ROOT], before['trees'][STARTUP_MRU_ROOT])
    assert report['restore'] == restore and restore['writes'] == 0
    return owner['startup_mru_cleanup']


class StartupSequence:
    """The child owns one immutable startup seed; no outcome-selected restart."""
    def __init__(self, api, out):
        self.api, self.out = api, Path(out)
        verify_startup_schedule(api.FINAL_PHASES)
        self.directory = self.out / 'shell-environment/startup'
        self.directory.mkdir(exist_ok=False)
        self.registry = Registry()
        owner = load(self.out / 'shell-environment/owner.json')
        assert owner['status'] == 'RUNNING' and owner['current_phase'] == 'startup-shell'
        assert owner['sid'] == self.registry.sid
        self.admission = StartupAdmission(self.registry.sid)
        self.save()

    def save(self):
        save(self.directory / 'admission.json', self.admission.state)

    def fail(self, reason):
        # Set the in-memory latch first: a failed write must not enable a later
        # invocation in P44's catch-and-continue observation loop.
        self.admission.fail(reason)
        self.save()

    def seed(self):
        path = self.directory / 'seed.json'
        state = self.admission.check()
        assert state['status'] == 'RUNNING'
        if state['seed'] is None:
            packet = self.registry.packet()
            seed = self.admission.establish_seed(packet)
            # The method has already changed the in-memory state; neither a
            # partial write nor an exception may replace this seed later.
            with path.open('xb') as stream: stream.write(raw_json(seed))
            assert file_identity(path) == state['seed']
            self.save()
        seed = load(path)
        assert verify_startup_seed(seed, state['completed'][:4], self.registry.sid) == state['seed'] == file_identity(path)
        return seed


class StartupRole:
    """A cold trace or hot fixture context around one unchanged P44 observation."""
    def __init__(self, sequence, executable, mode, folder, work, fixture):
        self.sequence, self.api = sequence, sequence.api
        self.registry = sequence.registry
        self.executable, self.mode, self.folder, self.work = Path(executable), mode, Path(folder), Path(work)
        self.out = self.work.parent
        relative = self.folder.relative_to(self.out)
        assert len(relative.parts) == 2 and relative.parts[1] == mode
        self.role = relative.parts[0]
        assert (mode, self.role) in STARTUP_ORDER
        self.hot = mode in STARTUP_HOT_MODES
        self.process_handle = None
        self.directory = sequence.directory / 'roles' / self.role / mode
        self.report = {'schema': STARTUP_SCHEMA, 'policy': STARTUP_POLICY, 'phase': 'startup-shell',
            'kind': 'STARTUP_HOT_ROLE' if self.hot else 'STARTUP_COLD_TRACE',
            'mode': mode, 'role': self.role, 'status': 'FAIL', 'sid': self.registry.sid,
            'exe': file_identity(executable), 'process': None, 'cleanup': None,
            'normal_observe_return': False, 'expected_input_folder': str(self.work / 'inputs'),
            'inputs': {key: fixture[key] for key in ('jpeg', 'concatenated')},
            'profile_entry': self.api.ui.registry_snapshot()}

    def __enter__(self):
        global _active_startup, _active_role
        assert _active_startup is None and _active_role is None and not _unsafe_role
        assert self.report['profile_entry'] is None
        owner = load(self.out / 'shell-environment/owner.json')
        assert owner['status'] == 'RUNNING' and owner['current_phase'] == 'startup-shell'
        assert owner['sid'] == self.registry.sid
        build = load(self.out / 'build.json')
        assert self.report['exe'] == build[self.role]['exe']
        assert build[self.role]['ordinary_executable'] is True and build[self.role]['observer_additions'] is False
        if self.hot:
            self.seed = self.sequence.seed()
            self.report['seed'] = self.sequence.admission.state['seed']
        self.sequence.admission.begin(self.mode, self.role)
        self.sequence.save()
        self.directory.mkdir(parents=True, exist_ok=False)
        before = self.registry.packet(); validate_packet(before)
        save(self.directory / 'before.json', before)
        if self.hot:
            verify_startup_packet(self.seed, before, 'before')
            self.registry.restore(self.seed['packet']['trees'][COMMON], self.directory / 'restore-before.json',
                                  before['trees'][COMMON])
            start = self.registry.packet()
            save(self.directory / 'start.json', start)
            verify_startup_packet(self.seed, start, 'start')
        save(self.directory / 'role.json', self.report)
        _active_startup = self
        if self.hot: _active_role = self
        return self

    def bind(self, process):
        actual = self.registry.process(process)
        if self.process_handle is not None:
            assert actual == self.report['process'] and process is self.process_handle
            return
        assert process.args == [str(self.executable)]
        self.process_handle = process
        self.report['process'] = actual
        completed = self.sequence.admission.state['completed']
        if completed:
            assert actual['creation_filetime'] > completed[-1]['joined_process_times']['exit_filetime']
        save(self.directory / 'role.json', self.report)

    def returned(self, observed):
        assert observed == load(self.folder / 'report.json')
        assert observed['status'] == 'OBSERVED' and type(observed['exit_code']) is int and observed['exit_code'] == 0
        assert observed['exe'] == self.report['exe'] and observed['mode'] == self.mode
        assert {key: observed['inputs'][key] for key in ('jpeg', 'concatenated')} == self.report['inputs']
        assert observed['database_after'] == observed['database_before']
        assert observed['profile_restored'] is True and observed['default_directory_restored'] is True
        assert 'error' not in observed
        self.report.update({'normal_observe_return': True, 'primary_status': observed['status'],
            'primary_report': file_identity(self.folder / 'report.json'),
            'profile_restored': observed['profile_restored'],
            'default_directory_restored': observed['default_directory_restored'],
            'profile_restored_snapshot': self.api.ui.registry_snapshot(),
            'application_profile_before': observed['profile_before'], 'database': observed['database_before']})

    def __exit__(self, kind, value, tb):
        global _active_startup, _active_role, _unsafe_role
        dead_proven = False
        if kind is not None:
            self.report['error'] = ''.join(traceback.format_exception(kind, value, tb))
        try:
            assert self.process_handle is not None, 'startup application creation/drain is unproved'
            self.report['cleanup'] = self.registry.dead(self.process_handle)
            assert self.report['cleanup']['identity'] == self.report['process']
            self.report['joined_process_times'] = _prefix_joined_times(self.registry, self.process_handle)
            dead_proven = True
            after_app = self.registry.packet(); validate_packet(after_app)
            errors = []
            try:
                save(self.directory / 'after-app.json', after_app)
            except Exception:
                errors.append({'stage': 'after-app-retention', 'error': traceback.format_exc()})
            if self.hot:
                # The two independent cleanup attempts follow held-handle
                # death. A failed COMMON restore cannot skip our one MRU value.
                self.report['mru_restored'] = False
                try:
                    self.registry.restore(self.seed['packet']['trees'][COMMON], self.directory / 'restore-after.json',
                                          after_app['trees'][COMMON])
                except Exception:
                    errors.append({'stage': 'COMMON-restore', 'error': traceback.format_exc()})
                mru_journal = self.directory / 'restore-mru-after.json'
                try:
                    self.registry.restore_startup_mru(self.seed['packet']['trees'][STARTUP_MRU_ROOT],
                                                     mru_journal, after_app['trees'][STARTUP_MRU_ROOT])
                    verify_startup_mru_restore(mru_journal, self.seed['packet']['trees'][STARTUP_MRU_ROOT],
                                              after_app['trees'][STARTUP_MRU_ROOT])
                    self.report['mru_restored'] = True
                except Exception:
                    errors.append({'stage': 'MRU-restore', 'error': traceback.format_exc()})
                finally:
                    if mru_journal.exists(): self.report['mru_restore'] = file_identity(mru_journal)
                if errors: self.report['cleanup_attempt_errors'] = errors
                restored = self.registry.packet()
                save(self.directory / 'restored.json', restored)
                try:
                    self.report['after_app_registry'] = verify_startup_packet(self.seed, after_app, 'after-app')
                    verify_startup_packet(self.seed, restored, 'restored')
                except Exception:
                    errors.append({'stage': 'full-packet-contract', 'error': traceback.format_exc()})
                if errors:
                    self.report['cleanup_attempt_errors'] = errors
                    raise AssertionError(('startup cleanup or output contract failed', errors))
                self.report['seed_restored'] = True
            elif errors:
                self.report['cleanup_attempt_errors'] = errors
                raise AssertionError(('startup cold evidence retention failed', errors))
            if kind is None:
                self.report['status'] = 'PASS'
                verify_startup_normal_record(self.report, self.mode, self.role, self.registry.sid)
        except Exception:
            self.report['status'] = 'FAIL'
            self.report['cleanup_error'] = traceback.format_exc()
            if not dead_proven: _unsafe_role = True
            raise
        finally:
            _active_startup = None
            if self.hot: _active_role = None
            save(self.directory / 'role.json', self.report)
        if kind is None:
            self.sequence.admission.complete(self.report, file_identity(self.directory / 'role.json'))
            self.sequence.save()
        return False


def finish_startup_preparation(api, probe):
    """Extra admission for the same two Opens, with no additional input/capture."""
    role = _active_startup
    assert role is not None and role.hot and _active_role is role
    assert role.process_handle is probe.process and 'preparation_checked' not in role.report
    folder = probe.folder / 'shell-preparation'
    link = role.report['preparation']
    assert link == probe.report['shell_process_preparation'] and file_identity(folder / 'report.json') == link['report']
    preparation = load(folder / 'report.json')
    assert preparation['status'] == 'PREPARED' and preparation['process'] == role.report['process']
    deadline = preparation['started_monotonic'] + PREPARATION_SECONDS
    assert time.monotonic() < deadline
    # Retain this fixed checkpoint before the strict RGB assertion can fail.
    # It remains a post-two-Open output, not a replacement for the cold seed.
    packet = role.registry.packet()
    save(role.directory / 'post-preparation.json', packet)
    role.report['post_preparation_registry'] = verify_startup_packet(role.seed, packet, 'post-preparation')
    save(role.directory / 'role.json', role.report)
    first, second = (preparation['states'][name] for name in ('open-1-initial', 'open-2-initial'))
    role.report['within_process_Open_repeatability'] = verify_open_repeatability(
        first['state'], second['state'], (folder / first['samples'][0]['file']).read_bytes(),
        (folder / second['samples'][0]['file']).read_bytes())
    role.report['preparation_checked_monotonic'] = time.monotonic()
    assert preparation['finished_monotonic'] <= role.report['preparation_checked_monotonic'] < deadline
    role.report['preparation_checked'] = True
    save(role.directory / 'role.json', role.report)


def wrap_startup(api, original):
    """Separate eight-role startup fixture; the old Role wrapper remains intact."""
    assert getattr(original, '_p7_prefix_wrapper', False) and not getattr(original, '_p7_startup_wrapper', False)
    verify_startup_schedule(api.FINAL_PHASES)
    def observed(executable, mode, folder, work, fixture, expected_dpi):
        global _startup_admission, _startup_early_failure
        if mode not in api.FINAL_PHASES['startup-shell']:
            return original(executable, mode, folder, work, fixture, expected_dpi)
        assert _startup_early_failure is None, 'earlier startup failure is sticky'
        if mode not in (*STARTUP_COLD_MODES, *STARTUP_HOT_MODES):
            try: return original(executable, mode, folder, work, fixture, expected_dpi)
            except Exception:
                _startup_early_failure = traceback.format_exc()
                raise
        try:
            out = Path(work).parent
            if _startup_admission is None:
                assert mode == STARTUP_COLD_MODES[0] and Path(folder).relative_to(out).parts == ('original', mode)
                _startup_admission = StartupSequence(api, out)
            assert _startup_admission.out == out
            with StartupRole(_startup_admission, executable, mode, folder, work, fixture) as role:
                result = original(executable, mode, folder, work, fixture, expected_dpi)
                role.returned(result)
            return result
        except Exception:
            error = traceback.format_exc()
            # Even construction/persistence failures before the coordinator
            # returned are sticky for all subsequent startup calls.
            _startup_early_failure = error
            if _startup_admission is not None: _startup_admission.fail(error)
            raise
    observed._p7_shell_wrapper = True
    observed._p7_prefix_wrapper = True
    observed._p7_startup_wrapper = True
    return observed


def _verify_startup_preparation(api, out, mode, role, record, observed, inputs):
    """Read the same preparation report/captures; never rerun an application."""
    folder = out / role / mode / 'shell-preparation'
    link = record['preparation']
    assert link == observed['shell_process_preparation']
    assert link['directory'] == 'shell-preparation' and link['process'] == record['process']
    assert file_identity(folder / 'report.json') == link['report']
    preparation = load(folder / 'report.json')
    assert preparation['schema'] == api.SCHEMA and preparation['scope'] == api.SCOPE
    assert preparation['kind'] == 'FIXED_PROCESS_SHELL_PREPARATION' and preparation['status'] == 'PREPARED'
    assert preparation['mode'] == 'process-shell-preparation' and preparation['role'] == role
    assert preparation['editing_mode'] == mode and preparation['process'] == record['process']
    assert preparation['exe'] == record['exe'] == observed['exe']
    assert preparation['bound_seconds'] == PREPARATION_SECONDS and preparation['fixed_open_cancel_cycles'] == 2
    start, end, checked = preparation['started_monotonic'], preparation['finished_monotonic'], record['preparation_checked_monotonic']
    assert all(type(value) is float and math.isfinite(value) for value in (start, end, checked))
    assert 0 < start < end <= checked < start + PREPARATION_SECONDS
    assert preparation['expected_input_folder'] == inputs and preparation['before'] == preparation['after']
    assert preparation['before']['inputs'] == record['inputs']
    assert preparation['before']['database'] == record['database'] and not preparation['before']['outputs']
    assert set(preparation['states']) == set(PREFIX_STATES)
    assert set(preparation['common_dialog_readiness']) == set(fixed_refresh.READINESS_NAMES)
    assert len(preparation['actions']) == 2
    prior = start
    for index, action in enumerate(preparation['actions'], 1):
        assert set(action) == {'index', 'command', 'cancel', 'hwnd', 'is_window_after',
                              'started_monotonic', 'finished_monotonic'}
        assert all(type(action[key]) is float and math.isfinite(action[key]) for key in
                   ('started_monotonic', 'finished_monotonic'))
        assert prior < action['started_monotonic'] < action['finished_monotonic'] < end
        prior = action['finished_monotonic']
        assert action['index'] == index and action['command'] == 0xe101 and action['cancel'] == 2
        assert type(action['hwnd']) is int and action['hwnd'] > 0 and action['is_window_after'] is False
        state = preparation['states'][f'open-{index}-initial']
        assert_input_folder(state['state'], inputs)
        for sample in state['samples']:
            number = str(int(Path(sample['file']).stem.rsplit('-', 1)[1]))
            scene = preparation['desktop_capture_scenes'][number]
            assert scene['before']['target_hwnd'] == scene['after']['target_hwnd'] == action['hwnd']
    assert all(scene[side]['process_pid'] == record['process']['pid']
               for scene in preparation['desktop_capture_scenes'].values() for side in ('before', 'after'))
    verify_mouse_caption(preparation)
    fixed_refresh.verify_preparation(folder, preparation, api.decode,
        {'phase': record['phase'], 'process': record['process'], 'exe': record['exe']}, assert_input_folder)
    images = verify_captures(api, folder, preparation)
    assert preparation['states']['frame-before']['state'] == preparation['states']['frame-after']['state']
    assert images['frame-before'] == images['frame-after']
    repeat = verify_open_repeatability(preparation['states']['open-1-initial']['state'],
        preparation['states']['open-2-initial']['state'], images['open-1-initial'], images['open-2-initial'])
    assert record['within_process_Open_repeatability'] == repeat
    return preparation, images, repeat


def verify_startup_fixture(api, out, phases):
    """Independent full receipt/capture replay for the fixed startup seed route."""
    out = Path(out); verify_startup_schedule(phases)
    directory = out / 'shell-environment/startup'
    owner = load(out / 'shell-environment/owner.json')
    assert owner['status'] in ('RUNNING', 'PASS')
    if owner['status'] == 'RUNNING': assert owner['current_phase'] == 'startup-shell'
    state = load(directory / 'admission.json')
    actual = StartupAdmission(owner['sid'], state)
    assert actual.state['status'] == 'COMPLETE' and actual.state['failure'] is None
    assert {path.name for path in directory.iterdir()} == {
        'admission.json', 'seed.json', 'roles', 'scope-cleanup.json', 'scope-before.json',
        'scope-after.json', 'restore-mru-scope.json', 'restore-mru-scope.operations.jsonl'}
    assert {path.name for path in (directory / 'roles').iterdir()} == {'original', 'native'}
    for role in ('original', 'native'):
        assert {path.name for path in (directory / 'roles' / role).iterdir()} == set((*STARTUP_COLD_MODES, *STARTUP_HOT_MODES))
    seed = load(directory / 'seed.json')
    assert verify_startup_seed(seed, state['completed'][:4], owner['sid']) == state['seed'] == file_identity(directory / 'seed.json')
    scope_cleanup = verify_startup_mru_scope(out, owner, seed)
    build = load(out / 'build.json')
    inputs = str(PureWindowsPath(owner['workspace']) / 'inputs')
    assert PureWindowsPath(owner['workspace']).name == 'workspace'
    desktop = api.ui.verify_desktop(out / 'desktop-startup-shell.jsonl')
    replay = StartupAdmission(owner['sid'])
    prepared, results, view_outputs = [], [], []
    common_profile = common_inputs = common_database = None
    for index, (mode, role) in enumerate(STARTUP_ORDER):
        folder = directory / 'roles' / role / mode
        record = load(folder / 'role.json')
        observed_folder = out / role / mode
        observed = load(observed_folder / 'report.json')
        assert file_identity(folder / 'role.json') == state['completed'][index]['receipt']
        verify_startup_normal_record(record, mode, role, owner['sid'])
        assert file_identity(observed_folder / 'report.json') == record['primary_report']
        assert observed['schema'] == api.SCHEMA and observed['scope'] == api.SCOPE
        assert observed['status'] == 'OBSERVED' and observed['mode'] == mode
        assert type(observed['exit_code']) is int and observed['exit_code'] == 0 and 'error' not in observed
        assert observed['profile_restored'] is True and observed['default_directory_restored'] is True
        assert record['profile_restored'] == observed['profile_restored']
        assert record['default_directory_restored'] == observed['default_directory_restored']
        assert record['exe'] == observed['exe'] == build[role]['exe']
        assert build[role]['ordinary_executable'] is True and build[role]['observer_additions'] is False
        assert record['expected_input_folder'] == inputs
        assert record['inputs'] == {key: observed['inputs'][key] for key in ('jpeg', 'concatenated')}
        assert record['database'] == observed['database_before'] == observed['database_after']
        assert record['application_profile_before'] == observed['profile_before']
        assert observed['actual_dpi_required'] == 96 and not observed['outputs']
        assert not (observed_folder / 'stdout.log').read_bytes() and not (observed_folder / 'stderr.log').read_bytes()
        if index == 0:
            common_profile, common_inputs, common_database = observed['profile_before'], record['inputs'], record['database']
        assert observed['profile_before'] == common_profile and record['inputs'] == common_inputs and record['database'] == common_database
        backend = observed['external_capture']
        assert backend['desktop'] == desktop['created'] and backend['backend'] == api.SCOPE
        assert backend['no_product_observer'] is True and backend['no_PrintWindow'] is True and backend['raw_flags'] == api.FLAGS
        assert all(scene[side]['process_pid'] == record['process']['pid']
                   for scene in observed['desktop_capture_scenes'].values() for side in ('before', 'after'))
        verify_captures(api, observed_folder, observed)
        before, after_app = load(folder / 'before.json'), load(folder / 'after-app.json')
        for packet in (before, after_app):
            validate_packet(packet); assert packet['sid'] == owner['sid']
        if index == 4:
            assert replay.establish_seed(seed['packet']) == seed
        replay.begin(mode, role)
        if mode in STARTUP_HOT_MODES:
            assert record['seed'] == state['seed']
            packets = {'before': before, 'after-app': after_app, **{
                name: load(folder / (name + '.json')) for name in ('start', 'post-preparation', 'restored')}}
            for stage, packet in packets.items():
                proof = verify_startup_packet(seed, packet, stage)
                if stage == 'post-preparation': assert proof == record['post_preparation_registry']
                if stage == 'after-app': assert proof == record['after_app_registry']
            verify_restore(folder / 'restore-before.json', seed['packet']['trees'][COMMON], before['trees'][COMMON])
            verify_restore(folder / 'restore-after.json', seed['packet']['trees'][COMMON], after_app['trees'][COMMON])
            assert record['mru_restore'] == file_identity(folder / 'restore-mru-after.json')
            verify_startup_mru_restore(folder / 'restore-mru-after.json',
                seed['packet']['trees'][STARTUP_MRU_ROOT], after_app['trees'][STARTUP_MRU_ROOT])
            view_outputs.append({'mode': mode, 'role': role,
                                 'post-preparation': packets['post-preparation'], 'after-app': after_app})
            preparation, images, repeat = _verify_startup_preparation(api, out, mode, role, record, observed, inputs)
            assert preparation['external_capture']['desktop'] == desktop['created']
            prepared.append((mode, role, preparation, images))
            results.append({'mode': mode, 'role': role, 'within_process_Open_repeatability': repeat,
                            'preparation': record['preparation']['report']})
        else:
            assert set(path.name for path in folder.iterdir()) == {'role.json', 'before.json', 'after-app.json'}
            assert 'preparation' not in record and 'shell_process_preparation' not in observed
        replay.complete(record, file_identity(folder / 'role.json'))
    assert replay.state == state
    pairs = []
    for index, (first_mode, first_role, first, first_images) in enumerate(prepared):
        for second_mode, second_role, second, second_images in prepared[index + 1:]:
            name = 'open-2-initial'
            first_state, second_state = first['states'][name]['state'], second['states'][name]['state']
            assert api.ui.contract(first_state, first_role == 'original') == api.ui.contract(second_state, second_role == 'original'), (
                'startup fixed second Open complete controls differ', first_mode, first_role, second_mode, second_role)
            assert first_images[name] == second_images[name], (
                'startup fixed second Open full RGB differs', first_mode, first_role, second_mode, second_role)
            pairs.append({'left': [first_mode, first_role], 'right': [second_mode, second_role],
                          'complete_RGB': identity(first_images[name]), 'complete_control_contract_equal': True})
    assert len(results) == 4 and len(pairs) == 6
    output_matrices = verify_startup_view_outputs(seed, view_outputs)
    return {'policy': STARTUP_POLICY, 'seed': state['seed'], 'admission': file_identity(directory / 'admission.json'),
            'cold_normal_held_joins': 4, 'hot_normal_held_joins': 4,
            'new_application_starts': 0, 'fixed_Open_Cancel_cycles': 8,
            'strict_intra_process_Open_pairs': 4, 'strict_second_Open_pairs': pairs,
            'hot_preparations': results, 'declared_registry_inputs_equal': True,
            'owned_startup_value': startup_mru_scope(), 'MRU_output_matrices': output_matrices,
            'MRU_scope_cleanup': scope_cleanup,
            'complete_internal_Shell_state_claim': False, 'cold_observations_retained': True}


MOUSE_CAPTION_POLICY = 'one-already-foreground-caption-click-before-fixed-Shell-captures-v1'



PREFIX_POLICY = 'one-ordinary-original-prefix-per-Shell-bearing-desktop-phase-v1'
PREFIX_MODE = 'original-shell-prefix'
PREFIX_KIND = 'FIXED_ORIGINAL_SHELL_PREFIX'
PREFIX_PHASES = {
    'document-batch': ('document', 'batch-complete', 'batch-stop'),
    'dirty-new-open': ('edit-new', 'edit-open'),
    'dirty-close-save': ('edit-close', 'edit-save-as'),
    'direct-drop-admission': ('file-drop', 'failed-open'),
    'dirty-modeless-owner': ('edit-modeless-owner',),
    'active-drop-complete': ('batch-drop-complete',),
    'active-drop-stop': ('batch-drop-stop',),
}
PREFIX_STATES = ('frame-before', 'open-1-initial', 'open-2-initial', 'frame-after')

# This policy owns immutable test inputs, not Shell caches or product outputs.
# The ordinary scenario calls remain in their original order and validate the
# same fixtures again. Only their initial creation moves before this prefix.
DOCUMENT_BATCH_INPUT_POLICY = 'document-batch-immutable-inputs-before-prefix-v2-separate-path-fd-times'
DOCUMENT_BATCH_INPUT_PHASE = 'document-batch'
DOCUMENT_BATCH_INPUT_ORDER = tuple((mode, role) for mode in
    ('document', 'batch-complete', 'batch-stop') for role in ('original', 'native'))
DOCUMENT_BATCH_DIRECTORIES = ('batch-complete', 'batch-complete/input', 'batch-complete/input/nested',
    'batch-complete/logs', 'batch-complete/recovered', 'batch-stop', 'batch-stop/input',
    'batch-stop/input/nested_Тест', 'batch-stop/input/nested_数据', 'batch-stop/logs', 'batch-stop/recovered')
DOCUMENT_BATCH_OUTPUT_DIRECTORIES = ('batch-complete/logs', 'batch-complete/recovered',
                                     'batch-stop/logs', 'batch-stop/recovered')
_document_batch_input_failure = None


def _document_batch_input_directory(out):
    return Path(out) / 'shell-environment/phase-inputs/document-batch'


def document_batch_expected_files(complete_payloads, stop_payload):
    """Source-declared byte recipe from actual payloads, never a fake workspace."""
    from P44ProductBatch import COMPLETE_JPEGS, STOP_JPEG
    assert type(complete_payloads) is tuple and len(complete_payloads) == 2
    assert all(type(raw) is bytes for raw in complete_payloads) and type(stop_payload) is bytes
    expected = {}
    for index, relative in enumerate(('root.jpg', 'nested/child.jpg')):
        assert identity(complete_payloads[index]) == COMPLETE_JPEGS[index]
        expected[f'batch-complete/payload-{index}.jpg'] = COMPLETE_JPEGS[index]
        expected['batch-complete/input/' + relative] = COMPLETE_JPEGS[index]
    expected['batch-complete/input/empty.jpg'] = identity(b'')
    assert identity(stop_payload) == STOP_JPEG
    joined = stop_payload + b'GAP' + stop_payload
    joined_identity = identity(joined)
    expected['batch-stop/payload-0.jpg'] = STOP_JPEG
    expected['batch-stop/two-jpeg-streams.bin'] = joined_identity
    for number in range(512):
        relative = ('nested_Тест' if number % 2 else 'nested_数据') + f'/stop{number:04d}.bin'
        expected['batch-stop/input/' + relative] = joined_identity
    assert len(expected) == 519 and sum(row['bytes'] for row in expected.values()) == 1511004832
    return dict(sorted(expected.items()))


def _document_batch_expected_files(work):
    """Live derivation is additional I/O, separate from manifest-object hashes."""
    work = Path(work)
    complete = tuple((work / 'batch-complete' / f'payload-{index}.jpg').read_bytes() for index in range(2))
    stop = (work / 'batch-stop/payload-0.jpg').read_bytes()
    assert (work / 'batch-stop/two-jpeg-streams.bin').read_bytes() == stop + b'GAP' + stop
    return document_batch_expected_files(complete, stop)


def _document_batch_retained_files(out):
    """Bind both roles' existing payload copies and complete input manifests."""
    out = Path(out)
    expected = None
    for role in ('original', 'native'):
        complete = tuple((out / role / 'batch-complete/batch' / f'payload-{index}.jpg').read_bytes() for index in range(2))
        stop = (out / role / 'batch-stop/batch/payload-0.jpg').read_bytes()
        stop_identity = identity(stop)
        actual = document_batch_expected_files(complete, stop)
        if expected is None: expected = actual
        else: assert actual == expected
        for mode, total in (('batch-complete', 2), ('batch-stop', 512)):
            report = load(out / role / mode / 'report.json')
            assert report['status'] == 'OBSERVED' and report['mode'] == mode
            batch = report['batch']; fixture = batch['fixture']
            assert batch['status'] == 'OBSERVED' and batch['cleanup_quiescent'] is True
            assert fixture['total'] == total
            inputs = {name.removeprefix(mode + '/input/'): row for name, row in actual.items()
                      if name.startswith(mode + '/input/')}
            assert fixture['input_manifest'] == batch['input_manifest_after'] == inputs
            payloads = {name.removeprefix(mode + '/'): row for name, row in actual.items()
                        if name.startswith(mode + '/payload-')}
            assert fixture['payloads'] == payloads
            assert set(fixture['files']) == set(inputs) - ({'empty.jpg'} if mode == 'batch-complete' else set())
            for name, row in fixture['files'].items():
                assert row['input'] == inputs[name]
                if mode == 'batch-complete':
                    assert row['images'] == 1 and row['width'] == 128 and row['height'] == 96
                    assert row['jpeg'] == inputs[name]
                else:
                    assert row['images'] == 2 and row['width'] == 1024 and row['height'] == 768
                    assert row['jpeg'] == stop_identity
    return expected


DOCUMENT_BATCH_STAT_BRIDGE = ('bytes', 'mtime_ns', 'device', 'file_id', 'hard_links', 'birthtime_ns')


def _document_batch_stat(value):
    """Raw path-stat fields; birthtime absence is explicit on portable hosts."""
    return {'bytes': value.st_size, 'mtime_ns': value.st_mtime_ns, 'ctime_ns': value.st_ctime_ns,
            'device': value.st_dev, 'file_id': value.st_ino, 'hard_links': value.st_nlink,
            'birthtime_ns': getattr(value, 'st_birthtime_ns', None)}


def _document_batch_fd_stat(value):
    row = _document_batch_stat(value)
    row['fd_ctime_ns'] = row.pop('ctime_ns')
    return row


def verify_document_batch_metadata_pair(path_before, fd_before, fd_after, path_after, platform_name):
    """Exact same-API stability and common-field bridge; no ctime equivalence."""
    assert platform_name in ('nt', 'posix')
    common = set(DOCUMENT_BATCH_STAT_BRIDGE)
    for row, ctime_key in ((path_before, 'ctime_ns'), (path_after, 'ctime_ns'),
                            (fd_before, 'fd_ctime_ns'), (fd_after, 'fd_ctime_ns')):
        assert type(row) is dict and set(row) == common | {ctime_key}
        assert all(type(row[key]) is int and row[key] >= 0 for key in set(row) - {'birthtime_ns'})
        assert row['file_id'] > 0 and row['hard_links'] > 0
        birth = row['birthtime_ns']
        assert (birth is None and platform_name == 'posix') or (type(birth) is int and birth >= 0)
    assert path_before == path_after, 'same path-stat metadata changed'
    assert fd_before == fd_after, 'same fd-stat metadata changed, including raw fd ctime'
    assert {key: path_before[key] for key in DOCUMENT_BATCH_STAT_BRIDGE} == {
        key: fd_before[key] for key in DOCUMENT_BATCH_STAT_BRIDGE}, 'path/fd common metadata differs'
    if platform_name == 'posix':
        assert path_before['ctime_ns'] == fd_before['fd_ctime_ns'], 'POSIX path/fd ctime differs'
    return {key: path_before[key] for key in DOCUMENT_BATCH_STAT_BRIDGE}

def snapshot_document_batch_inputs(work, stage, *, receipt_path=None):
    """Read seven owned objects and all 519 aliases in one bounded checkpoint.

    Raw path ctime and raw fd ctime have separate namespaces. Only the explicit
    common fields bridge path/fd APIs. Same-API values remain exactly stable.
    Optional failure receipts contain reached evidence, never a fabricated
    completed snapshot. A success receipt is saved once, outside the catch.
    """
    work = Path(work)
    started = time.monotonic()
    contract = {'platform': os.name, 'python_version': list(sys.version_info[:3]),
        'path_ctime_ns': 'raw os.stat().st_ctime_ns',
        'fd_ctime_ns': 'raw os.fstat().st_ctime_ns',
        'birthtime_ns': 'raw st_birthtime_ns; None when unavailable',
        'cross_api_fields': list(DOCUMENT_BATCH_STAT_BRIDGE),
        'handle_change_time_scope': 'within-checkpoint-only',
        'native_getters_used': False}
    reached = {'directories': {}, 'files': {}, 'path_observations': {},
               'physical_objects': [], 'current': None}
    try:
        expected = _document_batch_expected_files(work)
        directories = DOCUMENT_BATCH_DIRECTORIES
        immutable_directories = tuple(name for name in directories if '/input' in name)
        found_files, found_directories = set(), set()
        for name in ('batch-complete', 'batch-stop'):
            root = work / name
            assert root.is_dir() and not root.is_symlink()
            found_directories.add(name)
            for path in root.rglob('*'):
                assert not path.is_symlink(), 'fixture symlink is not an owned immutable input'
                relative = path.relative_to(work).as_posix()
                if path.is_dir(): found_directories.add(relative)
                else:
                    assert path.is_file()
                    found_files.add(relative)
        reached['found_files'] = sorted(found_files)
        reached['found_directories'] = sorted(found_directories)
        assert found_files == set(expected) and found_directories == set(directories), 'whole phase fixture membership'
        observed_directories = reached['directories']
        for name in directories:
            path = work / name
            observed_directories[name] = {'children': sorted(child.name for child in path.iterdir()),
                                         **_document_batch_stat(path.stat())}
        mutable = DOCUMENT_BATCH_OUTPUT_DIRECTORIES
        assert all(observed_directories[name]['children'] == [] for name in mutable), 'owned outputs must be empty at admission'
        files, objects = reached['files'], {}
        path_observations = reached['path_observations']
        for name, wanted in expected.items():
            path = work / name
            current = reached['current'] = {'path': name, 'wanted': wanted}
            before = current['path_before'] = _document_batch_stat(path.stat())
            assert before['bytes'] == wanted['bytes'] and before['file_id'] > 0 and before['hard_links'] > 0
            if os.name == 'nt': assert type(before['birthtime_ns']) is int
            token = (before['device'], before['file_id'])
            fresh = token not in objects
            if not fresh:
                assert objects[token]['stat'] == before, 'hard-link alias metadata differs'
                actual = objects[token]['identity']
                current['cached_representative'] = objects[token]['record']['representative']
            else:
                with path.open('rb') as stream:
                    fd_before = current['fd_before'] = _document_batch_fd_stat(os.fstat(stream.fileno()))
                    assert {key: fd_before[key] for key in DOCUMENT_BATCH_STAT_BRIDGE} == {
                        key: before[key] for key in DOCUMENT_BATCH_STAT_BRIDGE}, 'path/fd common metadata differs before read'
                    actual = current['content'] = {
                        'bytes': before['bytes'], 'sha256': hashlib.file_digest(stream, 'sha256').hexdigest()}
                    fd_after = current['fd_after'] = _document_batch_fd_stat(os.fstat(stream.fileno()))
                    assert fd_before == fd_after, 'same fd-stat metadata changed during hash read'
                object_record = {'representative': name, 'path_before': before,
                                 'fd_before': fd_before, 'fd_after': fd_after, 'content': actual}
                objects[token] = {'stat': before, 'identity': actual, 'record': object_record}
                reached['physical_objects'].append(object_record)
            after = current['path_after'] = _document_batch_stat(path.stat())
            object_record = objects[token]['record']
            if fresh: object_record['path_after'] = after
            verify_document_batch_metadata_pair(before, object_record['fd_before'],
                                                object_record['fd_after'], after, os.name)
            assert actual == wanted, ('phase immutable fixture bytes', name)
            files[name] = {**actual, **{key: value for key, value in before.items() if key != 'bytes'}}
            path_observations[name] = {'after': after}
        # A cached digest is bound to this unchanged object in this checkpoint.
        for name, row in files.items():
            current = reached['current'] = {'path': name, 'step': 'final-path-stat'}
            final = current['path_final'] = _document_batch_stat((work / name).stat())
            path_observations[name]['final'] = final
            assert final == {key: row[key] for key in (*DOCUMENT_BATCH_STAT_BRIDGE, 'ctime_ns')}
        for name, row in observed_directories.items():
            path = work / name
            current = reached['current'] = {'directory': name, 'step': 'final-directory-list-and-stat'}
            final = current['directory_final'] = {
                'children': sorted(child.name for child in path.iterdir()), **_document_batch_stat(path.stat())}
            assert final == row
        backing = files['batch-stop/two-jpeg-streams.bin']
        for name, row in files.items():
            if name.startswith('batch-stop/input/'):
                assert row == backing, 'all 512 stop names must remain aliases of the actual owned backing'
        assert backing['hard_links'] == 513 and len(objects) == 7
        finished = time.monotonic()
        assert 0 < started <= finished
        result = {'policy': DOCUMENT_BATCH_INPUT_POLICY, 'phase': DOCUMENT_BATCH_INPUT_PHASE, 'stage': stage,
                'status': 'OBSERVED', 'stat_time_contract': contract,
                'started_monotonic': started, 'finished_monotonic': finished, 'workspace': str(work),
                'files': files, 'path_observations': path_observations,
                'physical_objects': reached['physical_objects'], 'file_count': 519, 'logical_bytes': 1511004832,
                'manifest_physical_hash_reads': len(objects), 'manifest_physical_bytes': sum(row['identity']['bytes'] for row in objects.values()),
                'hash_accounting_scope': 'manifest-object-loop-only; fixture derivation performs additional reads',
                'immutable_directories': {name: observed_directories[name] for name in immutable_directories},
                'observed_mutable_directories': {name: observed_directories[name] for name in directories if name not in immutable_directories},
                'output_directories_empty': list(mutable), 'atime_invariance_claim': False,
                'through_cohort_timestamp_invariance_claim': False}
        verify_document_batch_input_snapshot(result, expected)
    except BaseException as error:
        if receipt_path is not None:
            failure = {'policy': DOCUMENT_BATCH_INPUT_POLICY, 'phase': DOCUMENT_BATCH_INPUT_PHASE,
                'stage': stage, 'status': 'FAIL', 'workspace': str(work),
                'started_monotonic': started, 'finished_monotonic': time.monotonic(),
                'stat_time_contract': contract, 'reached': reached,
                'error': traceback.format_exc(), 'completed_snapshot_claim': False}
            try:
                save(receipt_path, failure)
            except BaseException:
                error.add_note('snapshot evidence-write error (original collection exception preserved):\n' + traceback.format_exc())
        raise
    # Do not retry an unsuccessful evidence write or publish its admission.
    if receipt_path is not None: save(receipt_path, result)
    return result


def verify_document_batch_input_snapshot(record, expected):
    """Replay exact per-API observations and seven same-stream digest links."""
    assert set(record) == {'policy', 'phase', 'stage', 'status', 'stat_time_contract',
        'started_monotonic', 'finished_monotonic', 'workspace',
        'files', 'path_observations', 'physical_objects', 'file_count', 'logical_bytes',
        'manifest_physical_hash_reads', 'manifest_physical_bytes', 'hash_accounting_scope',
        'immutable_directories', 'observed_mutable_directories', 'output_directories_empty',
        'atime_invariance_claim', 'through_cohort_timestamp_invariance_claim'}
    assert record['policy'] == DOCUMENT_BATCH_INPUT_POLICY and record['phase'] == DOCUMENT_BATCH_INPUT_PHASE
    assert record['status'] == 'OBSERVED'
    contract = record['stat_time_contract']
    assert set(contract) == {'platform', 'python_version', 'path_ctime_ns', 'fd_ctime_ns',
        'birthtime_ns', 'cross_api_fields', 'handle_change_time_scope', 'native_getters_used'}
    assert contract['platform'] in ('nt', 'posix')
    assert type(contract['python_version']) is list and len(contract['python_version']) == 3
    assert all(type(value) is int and value >= 0 for value in contract['python_version'])
    assert contract['path_ctime_ns'] == 'raw os.stat().st_ctime_ns'
    assert contract['fd_ctime_ns'] == 'raw os.fstat().st_ctime_ns'
    assert contract['birthtime_ns'] == 'raw st_birthtime_ns; None when unavailable'
    assert contract['cross_api_fields'] == list(DOCUMENT_BATCH_STAT_BRIDGE)
    assert contract['handle_change_time_scope'] == 'within-checkpoint-only' and contract['native_getters_used'] is False
    assert type(record['stage']) is str and record['stage'] and type(record['workspace']) is str and record['workspace']
    assert all(type(record[key]) is float and math.isfinite(record[key]) for key in ('started_monotonic', 'finished_monotonic'))
    assert 0 < record['started_monotonic'] <= record['finished_monotonic']
    assert type(record['file_count']) is int and record['file_count'] == len(expected) == 519
    assert type(record['logical_bytes']) is int and record['logical_bytes'] == 1511004832
    assert type(record['manifest_physical_hash_reads']) is int and record['manifest_physical_hash_reads'] == 7
    assert type(record['manifest_physical_bytes']) is int and record['manifest_physical_bytes'] == 4507808
    assert record['hash_accounting_scope'] == 'manifest-object-loop-only; fixture derivation performs additional reads'
    assert record['atime_invariance_claim'] is False and record['through_cohort_timestamp_invariance_claim'] is False
    files = record['files']; assert set(files) == set(expected)
    metadata_keys = set(DOCUMENT_BATCH_STAT_BRIDGE) | {'ctime_ns'}
    objects, representatives = {}, {}
    for name, row in files.items():
        assert set(row) == metadata_keys | {'sha256'}
        assert all(type(row[key]) is int and row[key] >= 0 for key in metadata_keys - {'birthtime_ns'})
        birth = row['birthtime_ns']
        assert (birth is None and contract['platform'] == 'posix') or (type(birth) is int and birth >= 0)
        assert row['file_id'] > 0 and row['hard_links'] > 0
        assert {key: row[key] for key in ('bytes', 'sha256')} == expected[name]
        token = (row['device'], row['file_id'])
        if token in objects: assert objects[token] == row
        else:
            objects[token] = row
            representatives[token] = name
    assert len(objects) == 7 and sum(row['bytes'] for row in objects.values()) == record['manifest_physical_bytes']
    backing = files['batch-stop/two-jpeg-streams.bin']
    assert backing['hard_links'] == 513
    assert all(row == backing for name, row in files.items() if name.startswith('batch-stop/input/'))
    observations = record['path_observations']
    assert set(observations) == set(expected)
    physical = record['physical_objects']
    assert type(physical) is list and len(physical) == 7
    by_token = {}
    for row in physical:
        assert set(row) == {'representative', 'path_before', 'path_after', 'fd_before', 'fd_after', 'content'}
        name = row['representative']; assert name in files
        canonical = {key: files[name][key] for key in metadata_keys}
        token = (canonical['device'], canonical['file_id'])
        assert token not in by_token and representatives[token] == name
        assert row['path_before'] == canonical and row['path_after'] == observations[name]['after']
        assert row['content'] == {key: files[name][key] for key in ('bytes', 'sha256')}
        verify_document_batch_metadata_pair(row['path_before'], row['fd_before'],
                                            row['fd_after'], row['path_after'], contract['platform'])
        by_token[token] = row
    assert set(by_token) == set(objects)
    assert [row['representative'] for row in physical] == list(representatives.values())
    for name, row in files.items():
        canonical = {key: row[key] for key in metadata_keys}
        observed = observations[name]
        assert set(observed) == {'after', 'final'} and observed['after'] == observed['final'] == canonical
        physical_row = by_token[(row['device'], row['file_id'])]
        verify_document_batch_metadata_pair(canonical, physical_row['fd_before'],
                                            physical_row['fd_after'], observed['after'], contract['platform'])
    immutable = {name for name in DOCUMENT_BATCH_DIRECTORIES if '/input' in name}
    assert set(record['immutable_directories']) == immutable
    assert set(record['observed_mutable_directories']) == set(DOCUMENT_BATCH_DIRECTORIES) - immutable
    directories = {**record['immutable_directories'], **record['observed_mutable_directories']}
    all_paths = set(files) | set(DOCUMENT_BATCH_DIRECTORIES)
    for name, row in directories.items():
        assert set(row) == metadata_keys | {'children'}
        assert all(type(row[key]) is int and row[key] >= 0 for key in metadata_keys - {'birthtime_ns'})
        birth = row['birthtime_ns']
        assert (birth is None and contract['platform'] == 'posix') or (type(birth) is int and birth >= 0)
        assert row['file_id'] > 0 and row['hard_links'] > 0
        assert row['children'] == sorted(path.rsplit('/', 1)[-1] for path in all_paths
                                         if '/' in path and path.rsplit('/', 1)[0] == name)
    assert record['output_directories_empty'] == list(DOCUMENT_BATCH_OUTPUT_DIRECTORIES)
    assert all(directories[name]['children'] == [] for name in DOCUMENT_BATCH_OUTPUT_DIRECTORIES)
    return {'immutable_files': 519, 'fresh_physical_objects': 7, 'logical_bytes': 1511004832}


def document_batch_input_reference(out):
    directory = _document_batch_input_directory(out)
    preparation = load(directory / 'preparation.json')
    assert preparation['policy'] == DOCUMENT_BATCH_INPUT_POLICY and preparation['status'] == 'PREPARED'
    assert preparation['baseline'] == file_identity(directory / 'before-prefix.json')
    return {'policy': DOCUMENT_BATCH_INPUT_POLICY, 'directory': 'shell-environment/phase-inputs/document-batch',
            'preparation': file_identity(directory / 'preparation.json'), 'baseline': preparation['baseline']}


def prepare_document_batch_inputs(out, work):
    """One fixed creation before the existing document-batch original prefix."""
    global _document_batch_input_failure
    assert _document_batch_input_failure is None
    directory = _document_batch_input_directory(out)
    record = {'policy': DOCUMENT_BATCH_INPUT_POLICY, 'phase': DOCUMENT_BATCH_INPUT_PHASE,
              'status': 'FAIL', 'started_monotonic': time.monotonic(),
              'arguments': [{'mode': 'batch-complete', 'stop': False, 'count': None},
                            {'mode': 'batch-stop', 'stop': True, 'count': None}]}
    try:
        from P44ProductBatch import create_fixture
        directory.mkdir(parents=True, exist_ok=False)
        save(directory / 'preparation.json', record)
        assert not (Path(work) / 'batch-complete').exists() and not (Path(work) / 'batch-stop').exists(), 'fresh planned roots before prefix'
        for arguments in record['arguments']:
            root = Path(work) / arguments['mode']
            create_fixture(root, arguments['stop'])
            for name in ('logs', 'recovered'): (root / name).mkdir(exist_ok=False)
        baseline = snapshot_document_batch_inputs(work, 'before-prefix', receipt_path=directory / 'before-prefix.json')
        record['baseline'] = file_identity(directory / 'before-prefix.json')
        record['finished_monotonic'] = time.monotonic(); record['status'] = 'PREPARED'
        save(directory / 'preparation.json', record)
        save(directory / 'admissions.json', {'policy': DOCUMENT_BATCH_INPUT_POLICY, 'status': 'RUNNING',
            'reference': document_batch_input_reference(out), 'entries': []})
    except BaseException:
        _document_batch_input_failure = traceback.format_exc()
        record['status'] = 'FAIL'; record['error'] = _document_batch_input_failure
        failed = directory / 'before-prefix.json'
        if failed.is_file(): record['failed_snapshot'] = {'file': failed.name, **file_identity(failed)}
        if directory.exists(): save(directory / 'preparation.json', record)
        raise
    return document_batch_input_reference(out)


def admit_document_batch_inputs(out, work, mode, role):
    """Seven fixed checkpoints: before prefix, then each of the six old roles."""
    global _document_batch_input_failure
    assert _document_batch_input_failure is None, 'a failed input admission cannot be repaired by a later role'
    directory = _document_batch_input_directory(out)
    ledger, path = None, None
    try:
        ledger = load(directory / 'admissions.json')
        assert ledger['policy'] == DOCUMENT_BATCH_INPUT_POLICY and ledger['status'] == 'RUNNING'
        assert ledger['reference'] == document_batch_input_reference(out)
        index = len(ledger['entries'])
        assert index < 6 and (mode, role) == DOCUMENT_BATCH_INPUT_ORDER[index], 'fixed phase input admission order'
        path = directory / f'entry-{index + 1}.json'
        assert not path.exists()
        observed = snapshot_document_batch_inputs(work, f'{index + 1}:{role}/{mode}', receipt_path=path)
        baseline = load(directory / 'before-prefix.json')
        assert observed['workspace'] == baseline['workspace']
        assert observed['files'] == baseline['files'], 'phase immutable input bytes/identity/timestamps changed'
        assert observed['immutable_directories'] == baseline['immutable_directories'], 'phase immutable input directory changed'
        entry = {'index': index + 1, 'mode': mode, 'role': role, 'snapshot': file_identity(path),
                 'finished_monotonic': observed['finished_monotonic']}
        ledger['entries'].append(entry)
        if len(ledger['entries']) == 6: ledger['status'] = 'ALL_ENTRIES_ADMITTED'
        save(directory / 'admissions.json', ledger)
        return {**ledger['reference'], 'entry': entry}
    except BaseException:
        _document_batch_input_failure = traceback.format_exc()
        if ledger is not None:
            ledger['status'] = 'FAIL'; ledger['error'] = _document_batch_input_failure
            if path is not None and path.is_file():
                ledger['failed_snapshot'] = {'file': path.name, **file_identity(path)}
            save(directory / 'admissions.json', ledger)
        raise


def verify_document_batch_inputs(out):
    """Replay recorded NTFS metadata and actual retained bytes without writes."""
    out = Path(out); directory = _document_batch_input_directory(out)
    assert {path.name for path in directory.iterdir()} == {
        'preparation.json', 'before-prefix.json', 'admissions.json', *(f'entry-{index}.json' for index in range(1, 7))}
    reference = document_batch_input_reference(out)
    preparation = load(directory / 'preparation.json')
    baseline = load(directory / 'before-prefix.json')
    ledger = load(directory / 'admissions.json')
    assert ledger['policy'] == DOCUMENT_BATCH_INPUT_POLICY and ledger['status'] == 'ALL_ENTRIES_ADMITTED'
    assert ledger['reference'] == reference and 'error' not in ledger and 'failed_snapshot' not in ledger and 'error' not in preparation and 'failed_snapshot' not in preparation
    assert preparation['arguments'] == [{'mode': 'batch-complete', 'stop': False, 'count': None},
                                       {'mode': 'batch-stop', 'stop': True, 'count': None}]
    expected = _document_batch_retained_files(out)
    verify_document_batch_input_snapshot(baseline, expected)
    assert baseline['stat_time_contract']['platform'] == 'nt', 'actual Windows production metadata required'
    assert all(type(preparation[key]) is float and math.isfinite(preparation[key]) for key in ('started_monotonic', 'finished_monotonic'))
    for name, row in baseline['files'].items():
        assert {key: row[key] for key in ('bytes', 'sha256')} == expected[name]
        assert all(type(row[key]) is int and row[key] >= 0 for key in
                   ('bytes', 'mtime_ns', 'ctime_ns', 'device', 'file_id', 'hard_links'))
        assert row['file_id'] > 0 and row['hard_links'] > 0
    prefix = load(out / 'shell-environment/prefixes/document-batch/report.json')
    assert prefix['phase_fixture_inputs'] == reference
    assert 0 < preparation['started_monotonic'] <= baseline['started_monotonic'] <= baseline['finished_monotonic'] <= preparation['finished_monotonic'] < prefix['started_monotonic']
    assert len(ledger['entries']) == 6
    previous = prefix['finished_monotonic']
    for index, ((mode, role), entry) in enumerate(zip(DOCUMENT_BATCH_INPUT_ORDER, ledger['entries']), 1):
        path = directory / f'entry-{index}.json'; observed = load(path)
        verify_document_batch_input_snapshot(observed, expected)
        assert entry == {'index': index, 'mode': mode, 'role': role, 'snapshot': file_identity(path),
                         'finished_monotonic': observed['finished_monotonic']}
        assert observed['policy'] == baseline['policy'] == DOCUMENT_BATCH_INPUT_POLICY
        assert observed['phase'] == baseline['phase'] == DOCUMENT_BATCH_INPUT_PHASE
        assert observed['stage'] == f'{index}:{role}/{mode}' and baseline['stage'] == 'before-prefix'
        assert observed['workspace'] == baseline['workspace'] == str(PureWindowsPath(prefix['expected_input_folder']).parent)
        assert observed['stat_time_contract'] == baseline['stat_time_contract']
        assert observed['files'] == baseline['files'] and observed['immutable_directories'] == baseline['immutable_directories']
        assert observed['file_count'] == 519 and observed['logical_bytes'] == baseline['logical_bytes'] == 1511004832
        assert observed['manifest_physical_hash_reads'] == baseline['manifest_physical_hash_reads'] == 7
        assert observed['atime_invariance_claim'] is False and observed['through_cohort_timestamp_invariance_claim'] is False
        assert all(type(observed[key]) is float and math.isfinite(observed[key]) for key in ('started_monotonic', 'finished_monotonic'))
        assert previous <= observed['started_monotonic'] <= observed['finished_monotonic']
        record = load(out / 'shell-environment/roles' / role / mode / 'role.json')
        link = record['original_prefix']
        assert record['status'] == 'PASS' and link['phase_fixture_inputs'] == {**reference, 'entry': entry}
        primary = load(out / role / mode / 'report.json')
        preparation_link = record['preparation']
        assert preparation_link == primary['shell_process_preparation'] and preparation_link['directory'] == 'shell-preparation'
        preparation_path = out / role / mode / 'shell-preparation/report.json'
        assert preparation_link['report'] == file_identity(preparation_path)
        role_preparation = load(preparation_path)
        assert preparation_link['process'] == role_preparation['process'] == record['process']
        assert role_preparation['status'] == 'PREPARED' and role_preparation['role'] == role and role_preparation['editing_mode'] == mode
        assert type(link['admitted_monotonic']) is float and math.isfinite(link['admitted_monotonic'])
        assert type(role_preparation['started_monotonic']) is float and math.isfinite(role_preparation['started_monotonic'])
        assert observed['finished_monotonic'] <= link['admitted_monotonic'] <= role_preparation['started_monotonic']
        previous = link['admitted_monotonic']
        mutable = DOCUMENT_BATCH_OUTPUT_DIRECTORIES
        assert observed['output_directories_empty'] == list(mutable)
        assert all(observed['observed_mutable_directories'][name]['children'] == [] for name in mutable)
    return {'policy': DOCUMENT_BATCH_INPUT_POLICY, 'fixed_input_checkpoints': 7, 'immutable_paths': 519,
            'input_bytes_and_recorded_timestamps_equal_at_every_entry': True,
            'replay_byte_evidence': 'both retained role payloads and literal complete input manifests; joined GAP and empty bytes derived explicitly',
            'output_directory_timestamps_compared': False, 'through_cohort_timestamp_invariance_claim': False,
            'preparation': reference, 'admissions': file_identity(directory / 'admissions.json')}


def prefix_schedule(phases):
    actual = {phase: tuple(mode for mode in modes if mode in MODES)
              for phase, modes in phases.items() if any(mode in MODES for mode in modes)}
    assert actual == PREFIX_PHASES and list(actual) == list(PREFIX_PHASES)
    assert [mode for modes in actual.values() for mode in modes] == list(MODES)
    return actual


def verify_original_prefix_record(record, expected):
    """Pure admission; raw trees, scenes and report bytes are checked separately."""
    assert set(expected) == {'phase', 'first_mode', 'exe', 'canonical', 'sid',
                             'inputs', 'input_folder', 'database', 'profile_before'}
    assert expected['phase'] in PREFIX_PHASES and expected['first_mode'] == PREFIX_PHASES[expected['phase']][0]
    assert record['policy'] == PREFIX_POLICY and record['kind'] == PREFIX_KIND
    assert record['status'] == 'PREPARED_ORIGINAL_PREFIX' and record['mode'] == PREFIX_MODE
    assert record['role'] == 'original' and record['preparation_only'] is True
    assert record['ordinary_executable'] is True and record['observer_additions'] is False
    for key in ('phase', 'exe', 'canonical', 'sid', 'inputs', 'profile_before'):
        assert record[key] == expected[key], ('prefix binding', key)
    assert record['editing_mode'] == expected['first_mode']
    assert record['expected_input_folder'] == expected['input_folder']
    assert record['database_before'] == record['database_after'] == expected['database']
    assert record['profile_restored'] is True and record['default_directory_restored'] is True
    assert record['canonical_restored'] is True and record['launch_attempted'] is True
    assert not any(key in record for key in ('error', 'cleanup_error', 'forced_owned_exit', 'unproved_launch'))
    assert type(record['exit_code']) is int and record['exit_code'] == 0
    process = record['process']
    assert set(process) == {'pid', 'creation_filetime'}
    assert all(type(value) is int and value > 0 for value in process.values())
    assert record['dead'] == {'identity': process, 'wait': 'WAIT_OBJECT_0', 'exit_code': 0}
    times = record['joined_process_times']
    assert set(times) == {'creation_filetime', 'exit_filetime', 'kernel_filetime', 'user_filetime'}
    assert all(type(value) is int and value >= 0 for value in times.values())
    assert times['creation_filetime'] == process['creation_filetime'] < times['exit_filetime']
    start, finish, deadline = (record[key] for key in
                              ('started_monotonic', 'finished_monotonic', 'deadline_monotonic'))
    assert all(type(value) is float and math.isfinite(value) for value in (start, finish, deadline))
    assert 0 < start < finish < deadline and start < deadline == start + PREPARATION_SECONDS
    assert record['bound_seconds'] == PREPARATION_SECONDS and record['fixed_open_cancel_cycles'] == 2
    assert record['before'] == record['after'] == {
        'inputs': expected['inputs'], 'database': expected['database'], 'outputs': {}}
    assert set(record['states']) == set(PREFIX_STATES) and all(
        len(record['states'][name]['samples']) == 3 for name in PREFIX_STATES)
    assert len(record['actions']) == 2
    prior = start
    for index, action in enumerate(record['actions'], 1):
        assert action['index'] == index and action['command'] == 0xe101 and action['cancel'] == 2
        assert type(action['hwnd']) is int and action['hwnd'] > 0 and action['is_window_after'] is False
        assert all(type(action[key]) is float and math.isfinite(action[key]) for key in
                   ('started_monotonic', 'finished_monotonic'))
        assert prior < action['started_monotonic'] < action['finished_monotonic'] < finish
        prior = action['finished_monotonic']
    return {'policy': PREFIX_POLICY, 'phase': record['phase'], 'launches': 1,
            'ordinary_Open_Cancel': 2, 'states': 4, 'complete_RGB_samples': 12,
            'normal_held_handle_join': True, 'cold_prefix_is_not_AA_control': True}


def verify_prefix_role_link(prefix, link, primary, report_identity, phase, mode, role):
    assert phase in PREFIX_PHASES and mode in PREFIX_PHASES[phase]
    assert role in ('original', 'native')
    assert link['policy'] == PREFIX_POLICY and link['phase'] == phase == prefix['phase']
    assert link['mode'] == mode and link['role'] == role and link['report'] == report_identity
    assert link['directory'] == 'shell-environment/prefixes/' + phase
    assert link['process'] == prefix['process'] and link['joined_process_times'] == prefix['joined_process_times']
    admitted = link['admitted_monotonic']
    assert type(admitted) is float and math.isfinite(admitted) and admitted >= prefix['finished_monotonic']
    assert set(primary) == {'pid', 'creation_filetime'}
    assert all(type(value) is int and value > 0 for value in primary.values())
    assert primary != prefix['process'] and primary['creation_filetime'] > prefix['joined_process_times']['exit_filetime']
    assert prefix['dead'] == {'identity': prefix['process'], 'wait': 'WAIT_OBJECT_0', 'exit_code': 0}
    return {'phase': phase, 'mode': mode, 'role': role, 'prefix_joined_before_primary_creation': True}


def verify_open_repeatability(first_controls, second_controls, first_raw, second_raw):
    """Strict repeated Opens in one actual process, not a cross-process A/A claim."""
    assert type(first_raw) is bytes and type(second_raw) is bytes and first_raw and second_raw
    assert first_controls == second_controls, 'within-process preparation Open controls differ'
    assert first_raw == second_raw, 'within-process preparation Open full RGB differs'
    return {'scope': 'INTRA_PROCESS_OPEN_REPEATABILITY', 'complete_RGB': identity(first_raw),
            'complete_controls_equal': True, 'complete_RGB_equal': True,
            'cross_process_AA_claim': False}

def _prefix_joined_times(registry, process):
    """Read exit time only after the original held process handle is signaled."""
    assert registry.wait(W.HANDLE(int(process._handle)), 0) == 0
    rows = [W.FILETIME() for _ in range(4)]
    assert registry.process_times(W.HANDLE(int(process._handle)), *(C.byref(row) for row in rows))
    values = [(row.dwHighDateTime << 32) | row.dwLowDateTime for row in rows]
    result = dict(zip(('creation_filetime', 'exit_filetime', 'kernel_filetime', 'user_filetime'), values))
    assert result['creation_filetime'] == registry.process(process)['creation_filetime']
    assert 0 < result['creation_filetime'] < result['exit_filetime']
    return result


def _run_original_prefix(api, executable, first_mode, out, work, fixture, expected_dpi, owner, *, batch_boundary=False):
    """One separately retained ordinary original process before a phase's old roles."""
    global _unsafe_role
    import winreg
    import P122RuntimeBaseline as g
    phase = owner['current_phase']
    assert prefix_schedule(api.FINAL_PHASES)[phase][0] == first_mode
    assert _active_role is None and not _unsafe_role
    assert not batch_boundary or phase == DOCUMENT_BATCH_INPUT_PHASE
    directory = (out / 'shell-environment/batch-complete-prefix' if batch_boundary
                 else out / 'shell-environment/prefixes' / phase)
    directory.mkdir(parents=True, exist_ok=False); (directory / 'records').mkdir()
    registry = Registry()
    assert registry.sid == owner['sid']
    canonical_path = out / 'shell-environment/canonical.json'
    assert file_identity(canonical_path) == owner['canonical']
    canonical = load(canonical_path); validate_packet(canonical)
    assert canonical['sid'] == registry.sid and api.ui.registry_snapshot() is None
    db = work / 'database'; database = db / 'JPEGsnoop_db.dat'
    assert database.is_file()
    default = Path(os.environ['APPDATA']) / 'JPEGsnoop'
    def default_state():
        if not default.exists(): return {'exists': False, 'files': None}
        assert default.is_dir()
        return {'exists': True, 'files': {path.relative_to(default).as_posix(): file_identity(path)
                for path in default.rglob('*') if path.is_file()}}
    def data_state():
        return {'inputs': {'jpeg': file_identity(work / 'inputs/p44-fixture.jpg'),
                           'concatenated': file_identity(work / 'inputs/p44-concatenated.jpg')},
                'database': file_identity(database),
                'outputs': {path.name: file_identity(path) for path in (work / 'outputs').iterdir()}}
    started = time.monotonic(); deadline = started + PREPARATION_SECONDS
    report = {'schema': api.SCHEMA, 'scope': api.SCOPE, 'kind': PREFIX_KIND, 'policy': PREFIX_POLICY,
        'status': 'FAIL', 'mode': PREFIX_MODE, 'phase': phase, 'editing_mode': first_mode,
        'role': 'original', 'preparation_only': True, 'ordinary_executable': True, 'observer_additions': False,
        'exe': file_identity(executable), 'canonical': owner['canonical'], 'sid': registry.sid,
        'actual_dpi_required': expected_dpi,
        'states': {}, 'actions': [], 'inputs': {key: fixture[key] for key in ('jpeg', 'concatenated')},
        'expected_input_folder': str(work / 'inputs'), 'database_before': file_identity(database),
        'started_monotonic': started, 'deadline_monotonic': deadline, 'bound_seconds': PREPARATION_SECONDS,
        'fixed_open_cancel_cycles': 2, 'process': None, 'launch_attempted': False,
        'default_directory_before': default_state(), 'profile_entry': api.ui.registry_snapshot()}
    if batch_boundary:
        report['batch_boundary'] = 'after-document-pair-before-first-batch-complete'
    if phase == DOCUMENT_BATCH_INPUT_PHASE:
        report['phase_fixture_inputs'] = document_batch_input_reference(out)
        prepared = load(_document_batch_input_directory(out) / 'preparation.json')
        assert prepared['finished_monotonic'] < started, 'immutable phase inputs precede the existing prefix'
    save(directory / 'report.json', report)
    process, profile_created, joined = None, False, False
    class PrefixProbe(api.ExternalProbe):
        def alive(self):
            assert time.monotonic() < deadline, 'bounded original Shell prefix'
            return super().alive()
        def own(self, window):
            assert time.monotonic() < deadline, 'bounded original Shell prefix'
            self.alive()
            return super().own(window)
        def settle_common_dialog(self, window, name):
            return self.fixed_refresh.settle(window, name, super().settle_common_dialog)
        def capture(self, window, name):
            result = super().capture(window, name)
            if name in fixed_refresh.OPEN_NAMES:
                self.fixed_refresh.capture_finished(window, name)
            return result
    try:
        before = registry.packet(); validate_packet(before)
        save(directory / 'before.json', before)
        registry.restore(canonical['trees'][COMMON], directory / 'restore-before.json', before['trees'][COMMON])
        entry = registry.packet(); validate_packet(entry)
        save(directory / 'start.json', entry)
        assert entry['trees'][COMMON] == canonical['trees'][COMMON]
        assert all(entry['trees'][root] == before['trees'][root] for root in VIEWS)
        assert time.monotonic() < deadline
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG): profile_created = True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\General') as key:
            for name, value in [('EulaAccepted', 1), ('UpdateAuto', 0), ('DbSubmitNet', 0)]:
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            winreg.SetValueEx(key, 'UserDbPath', 0, winreg.REG_SZ, str(db) + os.sep)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\Coach') as key:
            for name in ('DecodeIdct', 'ReprocessAuto'): winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0)
        report['profile_before'] = api.ui.registry_snapshot()
        report['before'] = data_state()
        assert report['before'] == {'inputs': report['inputs'], 'database': report['database_before'], 'outputs': {}}
        # Journal known no-launch state before the actual Popen uncertainty boundary.
        save(directory / 'report.json', report)
        with (directory / 'stdout.log').open('xb') as stdout, (directory / 'stderr.log').open('xb') as stderr:
            assert time.monotonic() < deadline
            report['launch_attempted'] = True
            environment = dict(os.environ, P44_CAPTURE_DIRECTORY=str(directory / 'records'))
            process = subprocess.Popen([str(executable)], cwd=work / 'inputs', env=environment, stdout=stdout, stderr=stderr)
            report['process'] = registry.process(process)
            save(directory / 'report.json', report)
            p = PrefixProbe(process, directory, report, expected_dpi)
            frame = g.wait(p.frame, 'ordinary original prefix frame', max(.01, min(40, deadline - time.monotonic())))
            report['observed_startup'] = p.state(frame)
            g.activate(frame, report)
            assert g.move(frame, None, 40, 40, 900, 700, 0x14)
            p.prepare_environment(frame)
            p.fixed_refresh = fixed_refresh.FixedPreparation(p, registry, process, report['process'],
                                                             frame, assert_input_folder)
            prepare_mouse_caption(p, frame, deadline)
            p.capture(frame, 'frame-before')
            for index in (1, 2):
                name = f'open-{index}-initial'
                action_start = time.monotonic()
                p.command(frame, 0xe101)
                window = p.opened('Open Image / Video file')
                assert not p.g.enabled(frame) and p.get_window(window, 4) == frame
                p.settle_common_dialog(window, name)
                assert_input_folder(p.state(window), work / 'inputs')
                p.capture(window, name)
                p.press(window, 2)
                p.closed('Open Image / Video file', frame)
                p.g.wait(lambda: not p.g.iswindow(window), 'cancelled prefix Open HWND destroyed',
                         max(.01, min(30, deadline - time.monotonic())))
                assert not p.g.iswindow(window)
                report['actions'].append({'index': index, 'command': 0xe101, 'cancel': 2,
                    'hwnd': window, 'is_window_after': False,
                    'started_monotonic': action_start, 'finished_monotonic': time.monotonic()})
                p.fixed_refresh.complete_action(index, report['actions'][-1])
                save(directory / 'report.json', report)
            p.capture(frame, 'frame-after')
            p.fixed_refresh.complete()
            assert report['states']['frame-before']['state'] == report['states']['frame-after']['state']
            first = directory / report['states']['frame-before']['samples'][0]['file']
            last = directory / report['states']['frame-after']['samples'][0]['file']
            assert first.read_bytes() == last.read_bytes(), 'prefix Cancel changed the complete frame'
            assert g.post(frame, 0x10, 0, 0)
            assert time.monotonic() < deadline
            report['exit_code'] = process.wait(timeout=max(.01, min(30, deadline - time.monotonic())))
            assert report['exit_code'] == 0
            report['dead'] = registry.dead(process)
            assert report['dead']['identity'] == report['process']
            report['joined_process_times'] = _prefix_joined_times(registry, process)
            joined = True
            report['caret_end'] = p.get_blink()
            assert report['caret_end'] == api.caret_environment.INFINITE
        assert not (directory / 'stdout.log').read_bytes() and not (directory / 'stderr.log').read_bytes()
        assert file_identity(executable) == report['exe']
        report['after'] = data_state()
        assert report['after'] == report['before']
        report['readiness_samples'] = sum(len(rows) for rows in report['common_dialog_readiness'].values())
        report['sequence_count'] = p.sequence
        assert sum(len(state['samples']) for state in report['states'].values()) == 12
        assert p.sequence == 12 + report['readiness_samples']
    except Exception:
        report['error'] = traceback.format_exc()
        raise
    finally:
        try:
            if process is not None and not joined:
                if process.poll() is None:
                    process.kill(); process.wait(timeout=15)
                    report['forced_owned_exit'] = True
                report['dead'] = registry.dead(process)
                assert report['dead']['identity'] == report['process']
                report['joined_process_times'] = _prefix_joined_times(registry, process)
                joined = True
            elif process is None and report['launch_attempted']:
                report['unproved_launch'] = True
            assert joined or not report['launch_attempted'], 'prefix process drain unproved; cleanup blocked'
            report['profile_after'] = api.ui.registry_snapshot()
            if profile_created: g.erase(g.REG)
            report['profile_restored_snapshot'] = api.ui.registry_snapshot()
            report['profile_restored'] = report['profile_restored_snapshot'] is None
            assert report['profile_restored']
            before_default = report['default_directory_before']
            if not before_default['exists'] and default.exists():
                assert default.is_dir() and not any(default.iterdir()), 'unexpected prefix default directory contents'
                default.rmdir()
            report['default_directory_after'] = default_state()
            report['default_directory_restored'] = report['default_directory_after'] == before_default
            assert report['default_directory_restored']
            report['database_after'] = file_identity(database)
            assert report['database_after'] == report['database_before']
            after_app = registry.packet(); validate_packet(after_app)
            save(directory / 'after-app.json', after_app)
            registry.restore(canonical['trees'][COMMON], directory / 'restore-after.json', after_app['trees'][COMMON])
            restored = registry.packet(); validate_packet(restored)
            save(directory / 'restored.json', restored)
            assert restored['trees'][COMMON] == canonical['trees'][COMMON]
            assert all(restored['trees'][root] == after_app['trees'][root] for root in VIEWS)
            report['canonical_restored'] = True
        except Exception:
            if not joined and report['launch_attempted']: _unsafe_role = True
            report['cleanup_error'] = traceback.format_exc()
            raise
        finally:
            report['finished_monotonic'] = time.monotonic()
            try:
                if 'error' not in report and 'cleanup_error' not in report:
                    assert joined and report['exit_code'] == 0 and report['finished_monotonic'] < deadline
                    report['status'] = 'PREPARED_ORIGINAL_PREFIX'
            except Exception:
                report['error'] = traceback.format_exc()
                raise
            finally: save(directory / 'report.json', report)
    return report


def ensure_original_prefix(api, executable, mode, folder, work, fixture, expected_dpi):
    """Only the first original mode in each declared desktop phase may create a prefix."""
    assert _active_role is None and not _unsafe_role
    work, folder = Path(work), Path(folder); out = work.parent
    relative = folder.relative_to(out)
    assert len(relative.parts) == 2 and relative.parts[0] in ('original', 'native') and relative.parts[1] == mode
    role = relative.parts[0]
    owner = load(out / 'shell-environment/owner.json')
    assert owner['status'] == 'RUNNING'
    phase = owner['current_phase']; schedule = prefix_schedule(api.FINAL_PHASES)
    assert phase in schedule and mode in schedule[phase]
    build = load(out / 'build.json')
    original = out / 'build/original/product/JPEGsnoop.exe'
    assert build['original']['ordinary_executable'] is True and build['original']['observer_additions'] is False
    assert file_identity(original) == build['original']['exe']
    assert file_identity(executable) == build[role]['exe']
    directory = out / 'shell-environment/prefixes' / phase
    if not directory.exists():
        assert role == 'original' and mode == schedule[phase][0], 'missing prefix cannot be repaired later in a phase'
        assert Path(executable).resolve() == original.resolve()
        assert not (out / 'shell-environment/roles/original' / mode).exists()
        if phase == DOCUMENT_BATCH_INPUT_PHASE:
            prepare_document_batch_inputs(out, work)
        _run_original_prefix(api, original, mode, out, work, fixture, expected_dpi, owner)
    report = load(directory / 'report.json')
    expected = {'phase': phase, 'first_mode': schedule[phase][0], 'exe': build['original']['exe'],
        'canonical': owner['canonical'], 'sid': owner['sid'], 'inputs': {key: fixture[key] for key in ('jpeg', 'concatenated')},
        'input_folder': str(work / 'inputs'), 'database': file_identity(work / 'database/JPEGsnoop_db.dat'),
        'profile_before': report['profile_before']}
    verify_original_prefix_record(report, expected)
    assert api.ui.registry_snapshot() is None, 'prefix must leave no application profile before an old role'
    assert not any((work / 'outputs').iterdir())
    if phase == DOCUMENT_BATCH_INPUT_PHASE and mode == 'batch-complete':
        boundary_dir = out / 'shell-environment/batch-complete-prefix'
        ledger = load(_document_batch_input_directory(out) / 'admissions.json')
        if role == 'original':
            assert not boundary_dir.exists() and len(ledger['entries']) == 2
            assert [(row['mode'], row['role']) for row in ledger['entries']] == [
                ('document', 'original'), ('document', 'native')]
            for completed_role in ('original', 'native'):
                completed = load(out / 'shell-environment/roles' / completed_role / 'document/role.json')
                assert completed['status'] == 'PASS' and completed['cleanup']['exit_code'] == 0
            _run_original_prefix(api, original, schedule[phase][0], out, work, fixture,
                                 expected_dpi, owner, batch_boundary=True)
        else:
            assert boundary_dir.is_dir() and len(ledger['entries']) == 3
        boundary = load(boundary_dir / 'report.json')
        assert boundary['batch_boundary'] == 'after-document-pair-before-first-batch-complete'
        verify_original_prefix_record(boundary, expected)
        assert api.ui.registry_snapshot() is None and not any((work / 'outputs').iterdir())
    input_admission = admit_document_batch_inputs(out, work, mode, role) if phase == DOCUMENT_BATCH_INPUT_PHASE else None
    result = {'policy': PREFIX_POLICY, 'phase': phase, 'mode': mode, 'role': role,
        'directory': 'shell-environment/prefixes/' + phase, 'report': file_identity(directory / 'report.json'),
        'process': report['process'], 'joined_process_times': report['joined_process_times'],
        'admitted_monotonic': time.monotonic()}
    if input_admission is not None: result['phase_fixture_inputs'] = input_admission
    return result


_prefix_admission = None


def wrap_original_prefix(api, original):
    """Add a phase prefix outside the unchanged primary Role wrapper."""
    assert getattr(original, '_p7_shell_wrapper', False) and not getattr(original, '_p7_prefix_wrapper', False)
    def observed(executable, mode, folder, work, fixture, expected_dpi):
        global _prefix_admission
        if mode not in MODES: return original(executable, mode, folder, work, fixture, expected_dpi)
        assert _prefix_admission is None
        link = ensure_original_prefix(api, executable, mode, folder, work, fixture, expected_dpi)
        try:
            _prefix_admission = link
            return original(executable, mode, folder, work, fixture, expected_dpi)
        finally: _prefix_admission = None
    observed._p7_shell_wrapper = True
    observed._p7_prefix_wrapper = True
    return observed


def bind_prefix_to_role(role):
    assert _prefix_admission is not None, 'qualified Shell role requires its actual phase prefix'
    link = _prefix_admission
    path = role.out / link['directory'] / 'report.json'
    assert file_identity(path) == link['report']
    prefix = load(path)
    verify_prefix_role_link(prefix, link, role.report['process'], file_identity(path),
                            role.report['phase'], role.mode, role.role)
    if 'original_prefix' in role.report:
        assert role.report['original_prefix'] == link
    else:
        role.report['original_prefix'] = dict(link)
        save(role.directory / 'role.json', role.report)


def verify_prefix_application_profile(mode, prefix_profile, observed, folder, workspace):
    """Admit the unchanged producer's one declared failed-open profile addition."""
    assert mode in MODES and observed['mode'] == mode
    expected = prefix_profile
    if mode == 'failed-open':
        assert set(prefix_profile) == {'values', 'keys'}
        assert isinstance(prefix_profile['keys'], dict) and 'Recent File List' not in prefix_profile['keys']
        fixture = observed['application_results']['shortcut_fixture']
        assert set(fixture) == {'method', 'hresults', 'target', 'shortcut'}
        assert fixture['method'] == 'IShellLinkW SetPath/GetPath and IPersistFile Save'
        results = fixture['hresults']
        assert set(results) == {'initialize', 'create', 'set_path', 'get_path', 'persist', 'save'}
        assert all(type(value) is int for value in results.values())
        assert results['initialize'] in (0, 1)
        assert all(results[name] == 0 for name in ('create', 'set_path', 'get_path', 'persist', 'save'))
        directory = Path(folder) / 'shortcut-fixture'
        assert {path.name for path in directory.iterdir()} == {
            'creation.json', 'shortcut-target.jpg', 'owned-image-shortcut.lnk'}
        assert raw_json(load(directory / 'creation.json')) == raw_json(fixture)
        shared = PureWindowsPath(workspace) / 'shortcut-fixture'
        assert shared.is_absolute() and PureWindowsPath(workspace).name == 'workspace'
        for key, name in (('target', 'shortcut-target.jpg'), ('shortcut', 'owned-image-shortcut.lnk')):
            item = fixture[key]
            assert set(item) == {'path', 'raw', 'mtime_ns'}
            assert type(item['mtime_ns']) is int and item['mtime_ns'] > 0
            assert item['path'] == str(shared / name)
            assert file_identity(directory / name) == item['raw']
        assert fixture['target']['raw'] == observed['inputs']['jpeg']
        link = (directory / 'owned-image-shortcut.lnk').read_bytes()
        assert len(link) > 76 and link[:20] == bytes.fromhex('4c0000000114020000000000c000000000000046')
        # Keep the prefix's complete plain profile. Add only the literal
        # REG_SZ/File1 subtree written by P44NativeProductGui.observe.
        expected = {**prefix_profile, 'keys': {**prefix_profile['keys'],
            'Recent File List': {'keys': {}, 'values': [
                {'name': 'File1', 'type': 1, 'value': fixture['shortcut']['path']}]}}}
    # Canonical serialization preserves every value and its JSON type; no
    # profile field is deleted, normalized or ignored for comparison.
    assert raw_json(observed['profile_before']) == raw_json(expected), (
        'source-declared application profile differs from complete prefix baseline', mode)


def verify_original_prefixes(api, out, phases):
    """Replay seven separate ordinary prefixes and every role's admission link."""
    out = Path(out); directory = out / 'shell-environment'
    owner = load(directory / 'owner.json'); build = load(out / 'build.json')
    schedule = prefix_schedule(phases)
    root = directory / 'prefixes'
    assert {path.name for path in root.iterdir()} == set(schedule) and all(path.is_dir() for path in root.iterdir())
    assert owner['status'] == 'PASS' and owner['host_restored'] is True
    canonical = load(directory / 'canonical.json'); validate_packet(canonical)
    assert file_identity(directory / 'canonical.json') == owner['canonical']
    assert build['original']['ordinary_executable'] is True and build['original']['observer_additions'] is False
    inputs = str(PureWindowsPath(owner['workspace']) / 'inputs')
    output = {'policy': PREFIX_POLICY, 'fixed_phases': list(schedule), 'prefixes': [],
              'role_links': [], 'within_process_Open_repeatability': [],
              'cold_to_qualified_descriptive_only': [], 'cold_prefix_is_not_AA_control': True}
    tokens = set()
    for phase, modes in schedule.items():
        folder = root / phase; record = load(folder / 'report.json')
        first = load(out / 'original' / modes[0] / 'report.json')
        expected = {'phase': phase, 'first_mode': modes[0], 'exe': build['original']['exe'],
            'canonical': owner['canonical'], 'sid': owner['sid'], 'input_folder': inputs,
            'inputs': {key: first['inputs'][key] for key in ('jpeg', 'concatenated')},
            'database': first['database_before'], 'profile_before': first['profile_before']}
        facts = verify_original_prefix_record(record, expected)
        assert record['schema'] == api.SCHEMA and record['scope'] == api.SCOPE
        assert record['actual_dpi_required'] == first['actual_dpi_required'] == 96
        assert record['profile_entry'] is None and record['profile_restored_snapshot'] is None
        assert record['default_directory_before'] == record['default_directory_after']
        assert type(record['caret_end']) is int and record['caret_end'] == api.caret_environment.INFINITE
        assert not (folder / 'stdout.log').read_bytes() and not (folder / 'stderr.log').read_bytes()
        process = record['process']; token = (process['pid'], process['creation_filetime'])
        assert token not in tokens; tokens.add(token)
        packets = {name: load(folder / (name + '.json')) for name in ('before', 'start', 'after-app', 'restored')}
        for packet in packets.values():
            validate_packet(packet); assert packet['sid'] == owner['sid']
        assert packets['start']['trees'][COMMON] == packets['restored']['trees'][COMMON] == canonical['trees'][COMMON]
        for one, two in (('before', 'start'), ('after-app', 'restored')):
            assert all(packets[one]['trees'][root_name] == packets[two]['trees'][root_name] for root_name in VIEWS)
        verify_restore(folder / 'restore-before.json', canonical['trees'][COMMON], packets['before']['trees'][COMMON])
        verify_restore(folder / 'restore-after.json', canonical['trees'][COMMON], packets['after-app']['trees'][COMMON])
        assert set(record['common_dialog_readiness']) == set(fixed_refresh.READINESS_NAMES)
        verify_mouse_caption(record)
        fixed_refresh.verify_preparation(folder, record, api.decode,
            {'phase': phase, 'process': process, 'exe': build['original']['exe']}, assert_input_folder)
        images = verify_captures(api, folder, record)
        assert set(images) == set(PREFIX_STATES)
        assert record['states']['frame-before']['state'] == record['states']['frame-after']['state']
        assert images['frame-before'] == images['frame-after']
        assert record['readiness_samples'] == sum(len(rows) for rows in record['common_dialog_readiness'].values())
        assert record['sequence_count'] == 12 + record['readiness_samples'] == len(record['desktop_capture_scenes'])
        desktop = api.ui.verify_desktop(out / ('desktop-' + phase + '.jsonl'))
        assert record['external_capture']['desktop'] == desktop['created']
        assert record['external_capture']['backend'] == api.SCOPE and record['external_capture']['no_product_observer'] is True
        assert record['external_capture']['no_PrintWindow'] is True and record['external_capture']['raw_flags'] == api.FLAGS
        for scene in record['desktop_capture_scenes'].values():
            for side in ('before', 'after'):
                assert scene[side]['process_pid'] == process['pid']
        for index, action in enumerate(record['actions'], 1):
            state = record['states'][f'open-{index}-initial']
            assert_input_folder(state['state'], inputs)
            for sample in state['samples']:
                number = str(int(Path(sample['file']).stem.rsplit('-', 1)[1]))
                scene = record['desktop_capture_scenes'][number]
                assert scene['before']['target_hwnd'] == scene['after']['target_hwnd'] == action['hwnd']
        output['prefixes'].append({**facts, 'report': file_identity(folder / 'report.json'),
                                   'process': process, 'readiness_samples': record['readiness_samples']})
        for mode in modes:
            mode_profile = None
            for role in ('original', 'native'):
                primary = load(directory / 'roles' / role / mode / 'role.json')
                observed = load(out / role / mode / 'report.json')
                assert primary['status'] == 'PASS' and primary['phase'] == phase
                assert primary['mode'] == mode and primary['role'] == role
                assert primary['exe'] == build[role]['exe'] == observed['exe']
                verify_prefix_application_profile(mode, record['profile_before'], observed,
                                                  out / role / mode, owner['workspace'])
                if role == 'original':
                    mode_profile = observed['profile_before']
                else:
                    assert raw_json(observed['profile_before']) == raw_json(mode_profile), (
                        'original/native complete declared profile inputs differ', mode)
                assert observed['database_before'] == record['database_before']
                assert {key: observed['inputs'][key] for key in ('jpeg', 'concatenated')} == record['inputs']
                link = primary['original_prefix']
                linked = verify_prefix_role_link(record, link, primary['process'],
                                                 file_identity(folder / 'report.json'), phase, mode, role)
                primary_token = (primary['process']['pid'], primary['process']['creation_filetime'])
                assert primary_token not in tokens; tokens.add(primary_token)
                assert observed['external_capture']['desktop'] == record['external_capture']['desktop']
                output['role_links'].append(linked)
                preparation_path = out / role / mode / 'shell-preparation'
                preparation = load(preparation_path / 'report.json')
                assert preparation['process'] == primary['process']
                assert preparation['exe'] == primary['exe'] and preparation['role'] == role
                assert preparation['editing_mode'] == mode and preparation['status'] == 'PREPARED'
                warm_images = verify_captures(api, preparation_path, preparation)
                first_controls = preparation['states']['open-1-initial']['state']
                second_controls = preparation['states']['open-2-initial']['state']
                repeat = verify_open_repeatability(first_controls, second_controls,
                    warm_images['open-1-initial'], warm_images['open-2-initial'])
                output['within_process_Open_repeatability'].append({'mode': mode, 'role': role, **repeat})
                comparisons = {}
                for name in PREFIX_STATES:
                    comparisons[name] = {
                        'complete_controls_equal': api.ui.contract(record['states'][name]['state'], True) ==
                            api.ui.contract(preparation['states'][name]['state'], role == 'original'),
                        'complete_RGB_equal': images[name] == warm_images[name],
                        'cold_full_RGB': identity(images[name]), 'qualified_full_RGB': identity(warm_images[name])}
                output['cold_to_qualified_descriptive_only'].append({
                    'phase': phase, 'mode': mode, 'role': role, 'states': comparisons,
                    'AA_control_claim': False, 'qualification_comparison': False})
    assert len(output['prefixes']) == 7 and len(output['role_links']) == 24
    assert len(output['within_process_Open_repeatability']) == 24
    output['counts'] = {'ordinary_original_prefix_processes': 7, 'ordinary_Open_Cancel': 14,
                        'states': 28, 'mandatory_complete_RGB_samples': 84,
                        'readiness_samples': sum(row['readiness_samples'] for row in output['prefixes']),
                        'primary_role_links': 24, 'strict_intra_process_Open_pairs': 24}
    output['document_batch_input_admissions'] = verify_document_batch_inputs(out)
    return output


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
        assert report['role'] in ('original', 'native') and prepares_shell_mode(report['editing_mode'])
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
    assert row['mode'] == preparation['editing_mode'] and prepares_shell_mode(row['mode'])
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
        def settle_common_dialog(self, window, name):
            return self.fixed_refresh.settle(window, name, super().settle_common_dialog)
        def capture(self, window, name):
            result = super().capture(window, name)
            if name in fixed_refresh.OPEN_NAMES:
                self.fixed_refresh.capture_finished(window, name)
            return result
    report = {'schema': api.SCHEMA, 'scope': api.SCOPE, 'kind': 'FIXED_PROCESS_SHELL_PREPARATION',
              'status': 'FAIL', 'mode': 'process-shell-preparation', 'role': role.role,
              'editing_mode': role.mode, 'process': role.report['process'], 'exe': role.report['exe'],
              'expected_input_folder': str(role.work / 'inputs'), 'states': {}, 'actions': [],
              'bound_seconds': PREPARATION_SECONDS, 'fixed_open_cancel_cycles': 2,
              'started_monotonic': started, 'deadline_monotonic': deadline, 'phase': role.report['phase']}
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
        p.fixed_refresh = fixed_refresh.FixedPreparation(p, role.registry, role.process_handle, role.report['process'],
                                                         frame, assert_input_folder)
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
            p.fixed_refresh.complete_action(index, report['actions'][-1])
            save(directory / 'report.json', report)
        p.capture(frame, 'frame-after')
        p.fixed_refresh.complete()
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
    assert owner['write_root'] == COMMON and owner['readonly_roots'] == [VIEWS[0]] and owner['limits'] == LIMITS
    assert owner['readonly_bagmru_remainder'] == {'root': VIEWS[1], 'except_root_value': STARTUP_MRU_NAME}
    assert owner['startup_owned_value'] == startup_mru_scope()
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
        assert not any(key in row for key in ('error', 'cleanup_proof_error', 'outer_forced_runner_exit',
                                             'unproved_launch', 'startup_mru_cleanup_error'))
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
            assert set(preparation['common_dialog_readiness']) == set(fixed_refresh.READINESS_NAMES)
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
            fixed_refresh.verify_preparation(preparation_folder, preparation, api.decode,
                {'phase': record['phase'], 'process': process, 'exe': record['exe']}, assert_input_folder)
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
    assert counts == {'roles': 24, 'fixed_open_cancel_cycles': 48, 'second_open_exact_pairs': 12}
    return counts


def verify(api, out, phases):
    result = {'status': 'FAIL', 'schema': SCHEMA, 'scope': 'SHELL_FIXTURE_ONLY',
              'existing_editing_comparisons_unchanged': True}
    try:
        result['counts'] = _verify(api, Path(out), phases)
        result['original_prefixes'] = verify_original_prefixes(api, Path(out), phases)
        result['startup_fixture'] = verify_startup_fixture(api, Path(out), phases)
        assert result['startup_fixture'] == load(Path(out) / 'shell-environment/owner.json')['startup_fixture']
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

    def restore_startup_mru(self, target, journal, expected_current):
        """One existing REG_BINARY value only; callers first prove owned death."""
        journal = Path(journal)
        assert not journal.exists() and not journal.with_suffix('.operations.jsonl').exists()
        expected_after = startup_mru_after(expected_current, target)
        before_value, _ = startup_mru_value(expected_current)
        target_value, _ = startup_mru_value(target)
        current = self.tree(STARTUP_MRU_ROOT)
        assert current == expected_current == self.tree(STARTUP_MRU_ROOT), 'MRU changed before the bounded restore'
        operation = None if before_value == target_value else {
            'operation': 'set', 'root': STARTUP_MRU_ROOT, 'path': '', 'value': target_value}
        record = {'schema': STARTUP_MRU_JOURNAL, 'scope': startup_mru_scope(),
                  'before': current, 'target': identity(raw_json(target)), 'expected_after': expected_after,
                  'operation': operation, 'completed_operations': 0, 'after': None, 'restored': False}
        save(journal, record)
        deadline = time.monotonic() + LIMITS['restore_seconds']
        try:
            with journal.with_suffix('.operations.jsonl').open('x', encoding='utf-8') as stream:
                assert time.monotonic() < deadline
                if operation is not None:
                    handle = self.handle(STARTUP_MRU_ROOT, '', 2)
                    assert handle is not None, 'existing MRU root disappeared; no key creation permitted'
                    try:
                        # Re-query the complete tree immediately before the sole
                        # value write; this is not an atomic registry CAS claim.
                        assert self.tree(STARTUP_MRU_ROOT) == expected_current
                        raw = bytes.fromhex(target_value['hex'])
                        data = (C.c_ubyte * len(raw)).from_buffer_copy(raw)
                        assert self.set_value(handle, STARTUP_MRU_NAME, 0, 3, data, len(raw)) == 0
                    finally:
                        assert self.close_key(handle) == 0
                    record['completed_operations'] = 1
                    stream.write('{"completed":1}\n'); stream.flush()
            assert time.monotonic() < deadline
            record['after'] = self.tree(STARTUP_MRU_ROOT)
            assert record['after'] == expected_after == self.tree(STARTUP_MRU_ROOT)
            record['restored'] = True
        except Exception:
            record['error'] = traceback.format_exc()
            raise
        finally:
            save(journal, record)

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
