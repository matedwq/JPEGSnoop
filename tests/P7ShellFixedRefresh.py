#!/usr/bin/env python3
"""Fixed F5 input preparation and independent retained-evidence admission.

Portable imports only. Runtime receives an existing owned probe/held process;
this module never launches, closes, joins or restores a product/environment.
"""
import copy
import hashlib
import json
import math
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import time
import traceback

SCHEMA = 'jpeg-snoop-p7-fixed-Shell-F5-preparation-v1'
POLICY = 'one-fixed-F5-between-first-stable-PRE-and-POST-on-each-of-two-Opens-v1'
KIND = 'FIXED_SHELL_PREPARATION_INPUT'
PREPARATION_SECONDS = 60
VK_F5 = 0x74
F5_EVENTS = ((VK_F5, 0, 0), (VK_F5, 0, 2))
KEY_STATE_VKS = {'shift': 0x10, 'control': 0x11, 'alt': 0x12, 'left_windows': 0x5b, 'right_windows': 0x5c, 'F5': VK_F5}
OPEN_NAMES = ('open-1-initial', 'open-2-initial')
READINESS_NAMES = tuple(name for post in OPEN_NAMES for name in (post + '-before-fixed-F5', post))
STATE_NAMES = ('frame-before', *OPEN_NAMES, 'frame-after')
FINAL_STATUS = 'COMPLETE_FIXED_F5_PREPARATION_OPEN'

def require(condition, message):
    if not condition:
        raise AssertionError(message)


def identity(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def info(path):
    return identity(Path(path).read_bytes())


def save(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2) + '\n', encoding='utf-8')


def read_json(path):
    return json.loads(Path(path).read_bytes())


def error_entry(step):
    return {'step': step, 'error': traceback.format_exc()}


def verify_context(value, initial=None):
    require(type(value) is dict and value['alive'] is True, 'live held product required')
    process = value['process']
    require(set(process) == {'pid', 'creation_filetime'} and all(type(v) is int and v > 0 for v in process.values()), 'held PID/creation identity')
    require(value['window_pid'] == process['pid'] and type(value['window_thread']) is int and value['window_thread'] > 0,
            'actual owned modal HWND thread')
    require(value['window'] > 0 and value['class'] == '#32770' and value['title'] == 'Open Image / Video file',
            'exact ordinary Open modal window')
    require(value['owner'] == value['frame'] > 0 and value['frame_enabled'] is False and value['visible'] is True,
            'actual disabled modal owner')
    require(value['foreground'] == value['window'] and value['focus'] == value['filename_edit'] > 0
            and value['focus_root'] == value['window'] and value['focus_pid'] == process['pid']
            and value['focus_class'].lower() == 'edit' and value['focus_id'] in (1148, 1152),
            'existing filename focus and modal foreground without forced activation')
    require(type(value['filename_text']) is str and type(value['filename_selection']) is list
            and len(value['filename_selection']) == 2
            and all(type(v) is int and 0 <= v <= len(value['filename_text']) for v in value['filename_selection']),
            'actual filename text/selection readback')
    require(value['dpi'] == value['frame_dpi'] == 96 and value['caret_interval'] == 0xffffffff,
            'actual unchanged 96 DPI and caret environment')
    rect = value['rect']
    require(type(rect) is list and len(rect) == 4 and all(type(v) is int for v in rect), 'literal window rectangle')
    require(0 < rect[2] - rect[0] <= 8192 and 0 < rect[3] - rect[1] <= 8192, 'bounded unchanged modal geometry')
    if initial is not None: require(value == initial, 'F5 context/geometry/filename/focus readback differs')
    return value


def verify_released_keys(value):
    require(type(value) is dict and set(value) == set(KEY_STATE_VKS), 'exact six passive key-state getters')
    for name, row in value.items():
        require(type(row) is dict and set(row) == {'vk', 'raw_short', 'held'} and row['vk'] == KEY_STATE_VKS[name]
                and type(row['raw_short']) is int and -32768 <= row['raw_short'] <= 32767
                and type(row['held']) is bool and row['held'] == bool(row['raw_short'] & 0x8000),
                'typed actual asynchronous key-state readback')
        require(row['held'] is False, 'F5/modifier was already or remains held: ' + name)
    return value


def canonical_identity(value):
    return identity(json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('ascii'))


def retained_capture_caret(report, sequence, process, window):
    rows = report['external_capture_environment']
    require(type(rows) is list, 'retained capture preparation journal')
    matches = [row for row in rows if row.get('sequence') == sequence]
    require(len(matches) == 1, 'one actual caret preparation for every retained capture sequence')
    row = matches[0]
    require(type(row['sequence']) is int and row['sequence'] == sequence
            and type(row['pid']) is int and row['pid'] == process['pid']
            and type(row['target_hwnd']) is int and row['target_hwnd'] == window,
            'actual sequence/PID/HWND capture preparation binding')
    require(row['phase'] == 'static_after_redraw'
            and type(row['caret_before']) is int and type(row['caret_after']) is int
            and row['caret_before'] == row['caret_after'] == 0xffffffff
            and row['set_succeeded'] is True and row['focus_preserved'] is True,
            'preexisting strict caret getters/setter/focus evidence')
    return canonical_identity(row)


def retained_stable_trace(report, folder, name, process, window, decode):
    """Bind the entire retained trace and its FIRST completed stable triple."""
    require(name in report.get('common_dialog_readiness', {}), 'retained readiness trace is present')
    rows = report['common_dialog_readiness'][name]
    require(type(rows) is list and 3 <= len(rows) <= 60, 'existing fifteen-second readiness trace bound')
    names, previous, same, terminal, final_raw = set(), None, 0, [], None
    for index, row in enumerate(rows):
        relative = safe_name(row['file']); require(relative.startswith('records/'), 'retained readiness raw path')
        require(relative not in names, 'no repeated readiness observation filename'); names.add(relative)
        path = Path(folder) / relative
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(Path(folder).resolve()),
                'owned retained readiness path')
        raw = path.read_bytes(); require(identity(raw) == row['raw'], 'every readiness raw identity')
        decode(raw)
        sequence = str(int(path.stem.rsplit('-', 1)[1]))
        scene = report['desktop_capture_scenes'][sequence]
        caret = retained_capture_caret(report, int(sequence), process, window)
        for side in ('before', 'after'):
            require(scene[side]['process_pid'] == process['pid'] and scene[side]['target_hwnd'] == window
                    and scene[side]['caret_interval'] == 0xffffffff, 'actual owned readiness scene/caret')
        stable = row['before'] == row['after']
        value = (row['before'], raw)
        same = same + 1 if stable and value == previous else 1 if stable else 0
        previous = value if stable else None
        require(same < 3 or index == len(rows) - 1, 'no readiness observations after first completed stable triple')
        terminal.append({'file': relative, 'raw': row['raw'],
                         'before': canonical_identity(row['before']), 'after': canonical_identity(row['after']),
                         'scene': canonical_identity(scene), 'caret_preparation': caret, 'sequence': int(sequence)})
        final_raw = raw
    require(same == 3, 'exact last three equal complete readiness observations')
    terminal_scene = report['desktop_capture_scenes'][str(terminal[-3]['sequence'])]['before']
    for row in terminal[-3:]:
        scene = report['desktop_capture_scenes'][str(row['sequence'])]
        require(scene['before'] == scene['after'] == terminal_scene, 'terminal readiness full scenes exactly stable')
    return {'name': name, 'observation_count': len(rows), 'entire_trace': canonical_identity(rows),
            'terminal_records': terminal[-3:], 'terminal_state': canonical_identity(rows[-1]['before']),
            'terminal_raw': identity(final_raw), 'terminal_scene': canonical_identity(terminal_scene), 'selection': 'FIRST_COMPLETED_STABLE_THREE',
            'all_prior_observations_retained': True}


def fixed_refresh(backend, index, deadline, persist):
    """Actual one-key operation; portable guards inject only its backend."""
    require(type(index) is int and index in (1, 2), 'two fixed target Open ordinals')
    require(type(deadline) is float and math.isfinite(deadline), 'finite float original preparation deadline')
    record = {'schema': SCHEMA, 'kind': KIND, 'index': index, 'status': 'FAIL', 'deadline': deadline,
              'readiness': {}, 'readbacks': {}, 'keys': {}, 'errors': [], 'input': None,
              'cleanup_keyup': None, 'internal_refresh_confirmed': False,
              'started_monotonic': backend.now()}
    inserted = None
    def keep():
        try: persist(copy.deepcopy(record)); return True
        except BaseException:
            record['errors'].append(error_entry('persist')); record['status'] = 'FAIL'; return False
    try:
        require(backend.now() < deadline, 'original preparation deadline before PRE readiness')
        record['readiness']['PRE'] = backend.settle('PRE')
        initial = record['readbacks']['before_F5'] = backend.read()
        verify_context(initial)
        record['keys']['before_F5'] = backend.keys(); verify_released_keys(record['keys']['before_F5'])
        require(keep(), 'retain complete PRE trace binding before input')
        require(backend.now() < deadline, 'original preparation deadline before F5')
        record['input'] = {'events': [list(v) for v in F5_EVENTS], 'attempted': False,
                           'started_monotonic': backend.now()}
        require(keep(), 'retain input intent before one F5')
        record['input']['attempted'] = True
        actual = backend.send_f5(deadline)
        # Retain the actual count in memory before any journal can fail.
        inserted = actual.get('inserted_events')
        record['input'].update(actual, finished_monotonic=backend.now()); keep()
        require(set(actual) == {'requested_events', 'inserted_events', 'last_error_on_failure'}
                and type(inserted) is int and 0 <= inserted <= 2 and actual['requested_events'] == 2,
                'actual SendInput result shape')
        require(inserted == 2 and actual['last_error_on_failure'] is None,
                'both F5 events inserted; no retry and no internal-refresh claim')
        record['readbacks']['after_insertion'] = backend.read(); keep()
        verify_context(record['readbacks']['after_insertion'], initial)
        require(backend.now() < deadline, 'original preparation deadline before POST readiness')
        record['readiness']['POST'] = backend.settle('POST'); keep()
        record['readbacks']['after_POST_readiness'] = backend.read()
        verify_context(record['readbacks']['after_POST_readiness'], initial)
        record['keys']['after_POST_readiness'] = backend.keys()
        verify_released_keys(record['keys']['after_POST_readiness'])
    except BaseException:
        record['errors'].append(error_entry('operation'))
    finally:
        if type(inserted) is int and inserted == 1:
            # A successful key-down with missing key-up must not leave F5
            # held. This is one cleanup-only release, never another refresh.
            cleanup = record['cleanup_keyup'] = {'attempted': False, 'event': [VK_F5, 0, 2]}
            try:
                cleanup['owned_foreground'] = backend.release_owner()
                require(cleanup['owned_foreground'] is True, 'cleanup key-up requires actual owned foreground')
                keep(); cleanup['attempted'] = True
                cleanup.update(backend.release_f5())
                require(cleanup['requested_events'] == cleanup['inserted_events'] == 1
                        and cleanup['last_error_on_failure'] is None, 'single cleanup key-up insertion')
            except BaseException: record['errors'].append(error_entry('cleanup-keyup'))
        record['input_api_calls'] = copy.deepcopy(backend.api_calls)
        record['finished_monotonic'] = backend.now()
        if not record['errors']:
            try:
                require(inserted == 2 and list(record['readiness']) == ['PRE', 'POST']
                        and record['cleanup_keyup'] is None and record['finished_monotonic'] < deadline,
                        'one complete fixed delivery with two retained stable traces')
                record['status'] = 'OBSERVED_F5_DELIVERY_AND_STABLE_READBACK'
            except BaseException: record['errors'].append(error_entry('completion'))
        keep()
    require(not record['errors'], 'fixed F5 retained an operation/cleanup failure')
    return record


def safe_name(name):
    require(type(name) is str and name and '\\' not in name and '\0' not in name, 'safe retained path')
    p, w = PurePosixPath(name), PureWindowsPath(name)
    require(not p.is_absolute() and not w.drive and not w.root and ':' not in name
            and str(p) == name and all(x not in ('', '.', '..') for x in name.split('/')),
            'relative canonical retained path')
    require(len(name) <= 1024 and all(ord(c) >= 32 for c in name), 'bounded retained path')
    return name


class RefreshBackend:
    def __init__(self, context, probe, window, frame, settle, name):
        self.context, self.probe, self.window, self.frame = context, probe, window, frame
        self.base_settle, self.name = settle, name
        self.anchor, self.sent, self.released, self.inserted = None, False, False, None
        self.stages, self.api_calls = [], []
        self.key_getter = probe.g.api(probe.g.U, 'GetAsyncKeyState', probe.W.SHORT, probe.C.c_int)

    def now(self): return time.monotonic()

    def read(self):
        p, g = self.probe, self.probe.g
        p.alive(); p.own(self.window); p.own(self.frame)
        require(g.iswindow(self.window) and g.iswindow(self.frame), 'existing modal and frame')
        process = self.context.registry.process(p.process)
        require(p.process is self.context.process_handle and process == self.context.context['process'], 'actual held target identity')
        pid, focus_pid = p.W.DWORD(), p.W.DWORD()
        thread = g.pidof(self.window, p.C.byref(pid))
        focus = p.focus(self.window)
        require(focus and g.pidof(focus, p.C.byref(focus_pid)), 'actual focus readback')
        edit = g.filename_edit(self.window)
        require(edit and edit == focus, 'existing filename Edit has focus; do not move it')
        facts = p.facts(edit)
        cursor = p.W.POINT(); require(g.getcursor(p.C.byref(cursor)), 'actual cursor readback')
        value = {'process': process, 'alive': p.process.poll() is None,
            'window': self.window, 'window_pid': pid.value, 'window_thread': thread,
            'class': g.txt(g.klass, self.window), 'title': g.txt(g.title, self.window),
            'owner': p.get_window(self.window, 4), 'frame': self.frame,
            'frame_enabled': bool(g.enabled(self.frame)), 'visible': bool(g.visible(self.window)),
            'rect': g.coords(g.rect, self.window), 'frame_rect': g.coords(g.rect, self.frame),
            'dpi': g.dpi(self.window), 'frame_dpi': g.dpi(self.frame),
            'foreground': g.foreground(), 'focus': focus, 'focus_pid': focus_pid.value,
            'focus_root': g.getancestor(focus, 2), 'focus_id': g.controlid(focus),
            'focus_class': g.txt(g.klass, focus), 'filename_edit': edit,
            'filename_text': facts['text'], 'filename_selection': facts['selection'],
            'cursor': [cursor.x, cursor.y], 'caret_interval': p.get_blink()}
        if self.anchor is None:
            verify_context(value); self.anchor = copy.deepcopy(value)
        return value

    def keys(self):
        values = {}
        for name, vk in KEY_STATE_VKS.items():
            raw = int(self.key_getter(vk))
            values[name] = {'vk': vk, 'raw_short': raw, 'held': bool(raw & 0x8000)}
        return values

    def settle(self, stage):
        require(stage in ('PRE', 'POST') and self.stages == ([] if stage == 'PRE' else ['PRE']), 'fixed two distinct readiness traces')
        key = self.name + '-before-fixed-F5' if stage == 'PRE' else self.name
        p = self.probe
        require(key not in p.report.get('common_dialog_readiness', {}), 'do not overwrite a retained readiness trace')
        self.stages.append(stage)
        started, sequence_start = self.now(), p.sequence
        self.base_settle(self.window, key)
        finished, sequence_end = self.now(), p.sequence
        value = retained_stable_trace(p.report, p.folder, key, self.context.context['process'], self.window, p.decode_capture)
        terminal = p.report['common_dialog_readiness'][key][-1]['before']
        self.context.assert_input_folder(terminal, self.context.context['expected_input_folder'])
        value.update(started_monotonic=started, finished_monotonic=finished,
                     sequence_start=sequence_start, sequence_end=sequence_end, retained_report='report.json')
        if stage == 'PRE':
            # A reversible encoding of the already admitted terminal raw;
            # this reads no new surface and makes no alternate sample choice.
            from PIL import Image
            source = p.folder / value['terminal_records'][-1]['file']
            raw = source.read_bytes()
            require(identity(raw) == value['terminal_raw'], 'PRE PNG is bound to the fixed terminal raw')
            width, height, flags = p.decode_capture(raw)
            png = p.folder / (key + '.png')
            require(not png.exists(), 'one new literal PRE PNG per fixed Open')
            with Image.frombytes('RGB', (width, height), raw[20:]) as converted:
                converted.save(png, 'PNG')
            with Image.open(png) as decoded:
                require(decoded.mode == 'RGB' and decoded.size == (width, height)
                        and decoded.tobytes() == raw[20:], 'PRE PNG decodes to the complete original RGB')
            value['terminal_png'] = {'path': png.relative_to(p.folder).as_posix(), 'identity': info(png),
                'source_raw': {'path': source.relative_to(p.folder).as_posix(), 'identity': identity(raw)},
                'extent': [width, height], 'decoded_full_RGB_equal': True, 'new_capture': False}
        return value

    def release_owner(self):
        p, g, a = self.probe, self.probe.g, self.anchor
        if a is None or p.process is not self.context.process_handle or p.process.poll() is not None:
            return False
        if self.context.registry.process(p.process) != a['process']:
            return False
        if not g.iswindow(self.window) or not g.iswindow(self.frame) or g.foreground() != self.window:
            return False
        pid = p.W.DWORD(); thread = g.pidof(self.window, p.C.byref(pid))
        frame_pid = p.W.DWORD(); g.pidof(self.frame, p.C.byref(frame_pid))
        return (pid.value == frame_pid.value == a['process']['pid'] and thread == a['window_thread']
                and p.get_window(self.window, 4) == self.frame
                and g.txt(g.klass, self.window) == a['class']
                and g.txt(g.title, self.window) == a['title'])

    def _send(self, events, deadline=None):
        # Literal INPUT packing from the pinned g.keyboard helper. Keep the
        # actual SendInput result instead of losing it behind its assert.
        p, g, C = self.probe, self.probe.g, self.probe.C
        receipt = {'events': [list(v) for v in events], 'called': False, 'cleanup_only': deadline is None}
        self.api_calls.append(receipt)
        require(g.foreground() == self.window and self.release_owner() is True, 'actual owned foreground before input')
        input_size = C.sizeof(g.INPUT)
        require(input_size == 40, 'unchanged native INPUT layout')
        inputs = (g.INPUT * len(events))()
        for index, (vk, scan, flags) in enumerate(events):
            inputs[index].type = 1
            inputs[index].payload.keyboard = g.KEYBDINPUT(vk, scan, flags, 0, 0)
        C.set_last_error(0)
        called_at = self.now()
        if deadline is not None:
            require(called_at < deadline, 'fresh original preparation deadline immediately before SendInput')
        receipt['called_monotonic'] = called_at
        receipt['called'] = True
        inserted = int(g.sendinput(len(inputs), inputs, input_size))
        result = {'requested_events': len(inputs), 'inserted_events': inserted,
                  'last_error_on_failure': None if inserted == len(inputs) else C.get_last_error()}
        receipt.update(result)
        return result

    def send_f5(self, deadline):
        require(self.sent is False and self.stages == ['PRE'], 'one F5 after retained PRE, no retry')
        verify_context(self.read(), self.anchor)
        self.sent = True
        result = self._send(F5_EVENTS, deadline); self.inserted = result['inserted_events']
        return result

    def release_f5(self):
        require(self.sent is True and self.inserted == 1 and self.released is False, 'one cleanup-only release after partial insertion')
        self.released = True
        return self._send(((VK_F5, 0, 2),))


def bind_post_capture(probe, name, record, process, window):
    require(record['status'] == 'OBSERVED_F5_DELIVERY_AND_STABLE_READBACK' and not record['errors'], 'successful fixed delivery/readback before ordinary capture link')
    for stage in ('PRE', 'POST'):
        old = record['readiness'][stage]
        fresh = retained_stable_trace(probe.report, probe.folder, old['name'], process, window, probe.decode_capture)
        require(all(old[key] == value for key, value in fresh.items()), 'PRE/POST traces preserved through ordinary capture')
    state = probe.report['states'][name]
    require(len(state['samples']) == 3 and canonical_identity(state['state']) == record['readiness']['POST']['terminal_state'],
            'ordinary strict capture follows the recorded stable POST state')
    samples = []
    for sample in state['samples']:
        path = probe.folder / safe_name(sample['file']); raw = path.read_bytes()
        require(identity(raw) == sample['raw'] == record['readiness']['POST']['terminal_raw'],
                'all three ordinary POST images equal the stable POST readiness image')
        require(sample['before'] == sample['after'] == state['state'], 'ordinary complete POST controls stable')
        probe.decode_capture(raw)
        sequence = str(int(path.stem.rsplit('-', 1)[1]))
        scene = probe.report['desktop_capture_scenes'][sequence]
        caret = retained_capture_caret(probe.report, int(sequence), process, window)
        require(scene['before'] == scene['after'] and canonical_identity(scene['before']) == record['readiness']['POST']['terminal_scene'],
                'every ordinary POST full scene equals the stable POST readiness scene')
        samples.append({'file': sample['file'], 'raw': sample['raw'], 'before': canonical_identity(sample['before']),
                        'after': canonical_identity(sample['after']), 'caret_preparation': caret})
    return {'state_name': name, 'state': canonical_identity(state['state']), 'samples': samples,
            'retained_full_controls': 'states/' + name, 'all_three_whole_desktops_retained': True}


CONTEXT_KEYS = ('kind', 'phase', 'mode', 'editing_mode', 'role', 'process', 'exe',
                'expected_input_folder', 'started_monotonic', 'deadline_monotonic', 'bound_seconds')


def finite_tick(value):
    require(type(value) is float and math.isfinite(value) and value > 0, 'positive finite monotonic float')
    return value


def validate_identity(value):
    require(type(value) is dict and set(value) == {'bytes', 'sha256'}
            and type(value['bytes']) is int and value['bytes'] > 0
            and type(value['sha256']) is str and re.fullmatch('[0-9a-f]{64}', value['sha256']),
            'exact typed file identity')
    return value


def preparation_context(report):
    value = {key: copy.deepcopy(report[key]) for key in CONTEXT_KEYS}
    process = value['process']
    require(type(process) is dict and set(process) == {'pid', 'creation_filetime'}
            and all(type(v) is int and v > 0 for v in process.values()), 'preparation held identity')
    validate_identity(value['exe'])
    require(value['kind'] in ('FIXED_ORIGINAL_SHELL_PREFIX', 'FIXED_PROCESS_SHELL_PREPARATION'),
            'only the two declared Shell preparation routes')
    require(value['role'] in ('original', 'native') and type(value['phase']) is str and value['phase']
            and type(value['editing_mode']) is str and value['editing_mode']
            and type(value['expected_input_folder']) is str and value['expected_input_folder'],
            'actual preparation role/phase/input binding')
    if value['kind'] == 'FIXED_ORIGINAL_SHELL_PREFIX':
        require(value['mode'] == 'original-shell-prefix' and value['role'] == 'original', 'ordinary original prefix route')
    else:
        require(value['mode'] == 'process-shell-preparation', 'same-process preparation route')
    start, deadline = finite_tick(value['started_monotonic']), finite_tick(value['deadline_monotonic'])
    require(type(value['bound_seconds']) is int and value['bound_seconds'] == PREPARATION_SECONDS
            and start < deadline == start + PREPARATION_SECONDS, 'literal existing sixty-second sum')
    return value


def owned_file(folder, name):
    folder = Path(folder)
    path = folder / safe_name(name)
    require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(folder.resolve()),
            'owned regular evidence file')
    return path


def capture_sequence(sample):
    name = safe_name(sample['file'])
    match = re.fullmatch(r'records/p7-desktop-(\d{6})\.bin', name)
    require(match is not None, 'exact whole-desktop capture filename')
    return int(match[1])


def verify_trace_receipt(folder, report, receipt, name, context, window, decode, pre, assert_input_folder):
    fresh = retained_stable_trace(report, folder, name, context['process'], window, decode)
    extra = {'started_monotonic', 'finished_monotonic', 'sequence_start', 'sequence_end', 'retained_report'}
    if pre: extra.add('terminal_png')
    require(set(receipt) == set(fresh) | extra and all(receipt[key] == value for key, value in fresh.items()),
            'complete sidecar-to-retained-readiness binding')
    rows = report['common_dialog_readiness'][name]
    assert_input_folder(rows[-1]['before'], context['expected_input_folder'])
    numbers = [capture_sequence(row) for row in rows]
    require(numbers == list(range(numbers[0], numbers[0] + len(numbers))), 'contiguous original readiness sequence')
    require(type(receipt['sequence_start']) is int and type(receipt['sequence_end']) is int
            and receipt['sequence_start'] == numbers[0] and receipt['sequence_end'] == numbers[-1] + 1
            and receipt['retained_report'] == 'report.json', 'actual trace range and retained parent location')
    start, finish = finite_tick(receipt['started_monotonic']), finite_tick(receipt['finished_monotonic'])
    require(context['started_monotonic'] <= start <= finish < context['deadline_monotonic'], 'bounded trace calls')
    if pre:
        from PIL import Image
        png = receipt['terminal_png']
        expected_path = name + '.png'
        raw_path = receipt['terminal_records'][-1]['file']
        raw = owned_file(folder, raw_path).read_bytes()
        width, height, flags = decode(raw)
        path = owned_file(folder, expected_path)
        require(png == {'path': expected_path, 'identity': info(path),
                        'source_raw': {'path': raw_path, 'identity': identity(raw)},
                        'extent': [width, height], 'decoded_full_RGB_equal': True, 'new_capture': False},
                'PRE PNG identity and fixed terminal raw binding')
        with Image.open(path) as image:
            require(image.mode == 'RGB' and image.size == (width, height) and image.tobytes() == raw[20:],
                    'retained PRE PNG is a lossless full-frame encoding')
    return numbers


def _verify_preparation(folder, report, decode, expected, assert_input_folder):
    """Actual receipt/raw verifier shared by producer completion and replay."""
    folder = Path(folder)
    context = preparation_context(report)
    require(type(expected) is dict and set(expected) == {'phase', 'process', 'exe'}
            and all(context[key] == value for key, value in expected.items()), 'outer held process/phase/EXE binding')
    summary = report['fixed_refresh']
    require(set(summary) == {'schema', 'policy', 'operations'} and summary['schema'] == SCHEMA
            and summary['policy'] == POLICY, 'mandatory current fixed-F5 preparation contract')
    require(set(report['common_dialog_readiness']) == set(READINESS_NAMES)
            and set(report['states']) == set(STATE_NAMES), 'exact four traces and unchanged four strict states')
    require(type(summary['operations']) is list and len(summary['operations']) == 2
            and len(report['actions']) == 2, 'exact two preparation operations/actions')
    require({p.name for p in (folder / 'fixed-refresh').iterdir()} == {'open-1.json', 'open-2.json'},
            'no unlinked or additional operation receipts')
    timeline = [capture_sequence(row) for row in report['states']['frame-before']['samples']]
    require(len(timeline) == 3, 'unchanged initial frame triple')
    caption = report['mouse_caption_precondition']
    frame = caption['frame_hwnd']
    require(type(frame) is int and frame > 0 and caption['process'] == context['process']
            and caption['before']['hwnd'] == frame and caption['before']['pid'] == context['process']['pid'],
            'existing caption and held-process frame binding')
    for name in ('frame-before', 'frame-after'):
        for sample in report['states'][name]['samples']:
            scene = report['desktop_capture_scenes'][str(capture_sequence(sample))]
            require(all(scene[side]['target_hwnd'] == frame and scene[side]['process_pid'] == context['process']['pid']
                        for side in ('before', 'after')), 'both original frame capture targets bind the F5 owner')
    previous_end = context['started_monotonic']
    for index, (name, link, action) in enumerate(zip(OPEN_NAMES, summary['operations'], report['actions']), 1):
        relative = f'fixed-refresh/open-{index}.json'
        require(set(link) == {'index', 'path', 'identity'} and type(link['index']) is int
                and link['index'] == index and link['path'] == relative, 'ordered operation receipt link')
        path = owned_file(folder, relative)
        require(path.stat().st_size <= 4 * 1024**2 and info(path) == validate_identity(link['identity']),
                'bounded literal operation receipt identity')
        record = read_json(path)
        require(record['schema'] == SCHEMA and record['kind'] == KIND and record['status'] == FINAL_STATUS
                and record['index'] == index and type(record['index']) is int
                and record['context'] == context and record['context_identity'] == canonical_identity(context),
                'complete immutable context and operation schema')
        require(record['errors'] == [] and record['cleanup_keyup'] is None
                and record['internal_refresh_confirmed'] is False, 'no hidden failure or claimed internal refresh')
        require(record['deadline'] == context['deadline_monotonic']
                and type(record['deadline']) is float and record['action'] == action, 'deadline and original action binding')
        require(set(action) == {'index', 'command', 'cancel', 'hwnd', 'is_window_after',
                               'started_monotonic', 'finished_monotonic'}
                and type(action['index']) is int and action['index'] == index
                and action['command'] == 0xe101 and action['cancel'] == 2
                and action['is_window_after'] is False and type(action['hwnd']) is int and action['hwnd'] > 0,
                'unchanged ordered Open/Cancel action')
        window = action['hwnd']
        require(set(record['readiness']) == {'PRE', 'POST'}, 'exact PRE and POST receipts')
        pre, post = record['readiness']['PRE'], record['readiness']['POST']
        pre_numbers = verify_trace_receipt(folder, report, pre, name + '-before-fixed-F5', context, window, decode, True, assert_input_folder)
        post_numbers = verify_trace_receipt(folder, report, post, name, context, window, decode, False, assert_input_folder)
        require(set(record['readbacks']) == {'before_F5', 'after_insertion', 'after_POST_readiness', 'after_POST_capture'},
                'all four actual context readbacks')
        initial = record['readbacks']['before_F5']
        verify_context(initial)
        require(initial['process'] == context['process'] and initial['window'] == window
                and initial['frame'] == initial['owner'] == frame, 'actual modal/held/frame identity')
        for value in record['readbacks'].values(): verify_context(value, initial)
        require(set(record['keys']) == {'before_F5', 'after_POST_readiness', 'after_POST_capture'}, 'all key-state checkpoints')
        for value in record['keys'].values(): verify_released_keys(value)
        input_row = record['input']
        require(set(input_row) == {'events', 'attempted', 'started_monotonic', 'requested_events', 'inserted_events',
                                   'last_error_on_failure', 'finished_monotonic'}
                and input_row['events'] == [list(v) for v in F5_EVENTS] and input_row['attempted'] is True
                and type(input_row['requested_events']) is int and type(input_row['inserted_events']) is int
                and input_row['requested_events'] == input_row['inserted_events'] == 2
                and input_row['last_error_on_failure'] is None, 'one successful actual two-event insertion')
        require(type(record['input_api_calls']) is list and len(record['input_api_calls']) == 1,
                'one actual SendInput call and no cleanup/retry on success')
        call = record['input_api_calls'][0]
        require(set(call) == {'events', 'called', 'cleanup_only', 'called_monotonic', 'requested_events',
                             'inserted_events', 'last_error_on_failure'}
                and call['events'] == input_row['events'] and call['called'] is True and call['cleanup_only'] is False
                and type(call['requested_events']) is int and type(call['inserted_events']) is int
                and call['requested_events'] == call['inserted_events'] == 2 and call['last_error_on_failure'] is None,
                'actual normal dispatch journal')
        ticks = [previous_end, action['started_monotonic'], record['started_monotonic'],
                 pre['started_monotonic'], pre['finished_monotonic'], input_row['started_monotonic'],
                 call['called_monotonic'], input_row['finished_monotonic'], post['started_monotonic'],
                 post['finished_monotonic'], record['finished_monotonic'], record['finished_with_capture_monotonic'],
                 action['finished_monotonic'], record['completed_action_monotonic']]
        for tick in ticks: finite_tick(tick)
        require(ticks == sorted(ticks) and ticks[-1] < context['deadline_monotonic'],
                'source-call chronology inside the original preparation deadline')
        previous_end = ticks[-1]
        # Recompute the original capture binding without constructing a Win32 probe.
        retained_record = copy.deepcopy(record)
        retained_record['status'] = 'OBSERVED_F5_DELIVERY_AND_STABLE_READBACK'
        class RetainedProbe:
            pass
        retained = RetainedProbe()
        retained.report, retained.folder, retained.decode_capture = report, folder, decode
        require(record['post_capture'] == bind_post_capture(retained, name, retained_record, context['process'], window),
                'all original POST samples/state/scenes remain exactly bound')
        samples = report['states'][name]['samples']
        timeline.extend(pre_numbers + post_numbers + [capture_sequence(sample) for sample in samples])
    timeline.extend(capture_sequence(row) for row in report['states']['frame-after']['samples'])
    require(len(report['states']['frame-after']['samples']) == 3
            and timeline == list(range(len(timeline))), 'no missing, duplicated or reordered preparation capture sequences')
    require(set(report['desktop_capture_scenes']) == {str(number) for number in timeline},
            'all preparation scene sequences are accounted for')
    return {'schema': SCHEMA, 'policy': POLICY, 'operations': 2, 'normal_SendInput_calls': 2,
            'normal_inserted_events': 4, 'readiness_traces': 4,
            'readiness_observations': sum(len(v) for v in report['common_dialog_readiness'].values()),
            'strict_states': 4, 'strict_samples': 12, 'internal_refresh_confirmed': False}


def verify_preparation(folder, report, decode, expected, assert_input_folder):
    facts = _verify_preparation(folder, report, decode, expected, assert_input_folder)
    require(report['fixed_refresh_verification'] == facts, 'producer and independent fixed-F5 replay facts')
    finish = finite_tick(report['finished_monotonic'])
    require(report['started_monotonic'] < finish < report['deadline_monotonic'], 'final preparation completion inside deadline')
    for link in report['fixed_refresh']['operations']:
        record = read_json(owned_file(folder, link['path']))
        require(record['completed_action_monotonic'] <= finish,
                'both completed Open receipts precede the actual preparation finish')
    return facts


class FixedPreparation:
    """Use an existing held process; own only two input receipts, never its life."""
    def __init__(self, probe, registry, process_handle, process_identity, frame, assert_input_folder):
        self.probe, self.registry, self.process_handle, self.frame = probe, registry, process_handle, frame
        self.context = preparation_context(probe.report)
        self.assert_input_folder = assert_input_folder
        require(probe.process is process_handle and self.context['process'] == process_identity
                and registry.process(process_handle) == process_identity, 'exact existing held process at preparation binding')
        self.expected_process = copy.deepcopy(process_identity)
        self.expected = {key: copy.deepcopy(self.context[key]) for key in ('phase', 'process', 'exe')}
        self.backends = {}
        self.directory = probe.folder / 'fixed-refresh'
        require('fixed_refresh' not in probe.report and 'fixed_refresh_verification' not in probe.report,
                'one preparation input owner per report')
        self.directory.mkdir(exist_ok=False)
        probe.report['fixed_refresh'] = {'schema': SCHEMA, 'policy': POLICY, 'operations': []}
        save(probe.folder / 'report.json', probe.report)

    def bound(self):
        require(self.probe.process is self.process_handle and self.process_handle.poll() is None
                and self.registry.process(self.process_handle) == self.expected_process
                and preparation_context(self.probe.report) == self.context,
                'actual live held process and immutable preparation context')

    def persist(self, index, record):
        record = copy.deepcopy(record)
        record['context'] = copy.deepcopy(self.context)
        record['context_identity'] = canonical_identity(self.context)
        path = self.directory / f'open-{index}.json'
        save(path, record)
        links = self.probe.report['fixed_refresh']['operations']
        links[index - 1]['identity'] = info(path)
        save(self.probe.folder / 'report.json', self.probe.report)

    def settle(self, window, name, base_settle):
        self.bound()
        index = len(self.backends) + 1
        require(index in (1, 2) and name == OPEN_NAMES[index - 1], 'only two ordered preparation Open names')
        require(self.probe.g.getancestor(window, 2) == window, 'existing modal root')
        self.probe.report['fixed_refresh']['operations'].append(
            {'index': index, 'path': f'fixed-refresh/open-{index}.json', 'identity': None})
        backend = RefreshBackend(self, self.probe, window, self.frame, base_settle, name)
        self.backends[index] = backend
        fixed_refresh(backend, index, self.context['deadline_monotonic'], lambda row: self.persist(index, row))

    def capture_finished(self, window, name):
        self.bound()
        index = OPEN_NAMES.index(name) + 1
        require(index == len(self.backends) and index in self.backends, 'capture follows its one fixed Open')
        backend = self.backends[index]
        require(backend.window == window, 'capture uses the same owned modal')
        record = read_json(self.directory / f'open-{index}.json')
        try:
            require('post_capture' not in record, 'one unchanged strict capture per fixed Open')
            record['post_capture'] = bind_post_capture(self.probe, name, record, self.expected_process, window)
            record['readbacks']['after_POST_capture'] = backend.read()
            verify_context(record['readbacks']['after_POST_capture'], record['readbacks']['before_F5'])
            record['keys']['after_POST_capture'] = backend.keys()
            verify_released_keys(record['keys']['after_POST_capture'])
            record['finished_with_capture_monotonic'] = time.monotonic()
            require(record['finished_with_capture_monotonic'] < self.context['deadline_monotonic'],
                    'unchanged bound includes original strict capture')
            record['status'] = 'OBSERVED_FIXED_F5_WITH_ORIGINAL_POST_CAPTURE'
        except BaseException:
            record['status'] = 'FAIL'; record['errors'].append(error_entry('original-POST-capture'))
            raise
        finally:
            self.persist(index, record)

    def complete_action(self, index, action):
        self.bound()
        require(index == len(self.backends) and action == self.probe.report['actions'][index - 1],
                'actual unchanged Open/Cancel action')
        record = read_json(self.directory / f'open-{index}.json')
        try:
            require(record['status'] == 'OBSERVED_FIXED_F5_WITH_ORIGINAL_POST_CAPTURE' and 'action' not in record,
                    'one Cancel binding after successful original capture')
            record['action'] = copy.deepcopy(action)
            record['completed_action_monotonic'] = time.monotonic()
            require(record['completed_action_monotonic'] < self.context['deadline_monotonic'], 'Cancel remains within original bound')
            record['status'] = FINAL_STATUS
        except BaseException:
            record['status'] = 'FAIL'; record['errors'].append(error_entry('original-Open-Cancel-binding'))
            raise
        finally:
            self.persist(index, record)

    def complete(self):
        self.bound()
        require(len(self.backends) == 2 and 'fixed_refresh_verification' not in self.probe.report,
                'exactly two operations completed once')
        facts = _verify_preparation(self.probe.folder, self.probe.report, self.probe.decode_capture, self.expected, self.assert_input_folder)
        require(time.monotonic() < self.context['deadline_monotonic'], 'complete preparation evidence inside unchanged bound')
        self.probe.report['fixed_refresh_verification'] = facts
        save(self.probe.folder / 'report.json', self.probe.report)
        return facts


