#!/usr/bin/env python3
"""Full-surface UI evidence from the exact ordinary release candidate.

No observer include, window subclass, injected DLL, hidden command or product
rebuild is used for the candidate. The comparison oracle is the frozen MFC
application with only its declared version strings/resource numbers updated.
"""
from __future__ import annotations
import argparse
import io
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import time

import P44NativeProductGui as ui
import P44ProductBatch as batch
import P44ProductBatchDrop as batch_drop
import P7ShellEnvironment as shell_environment
import P7CaretEnvironment as caret_environment
import P7BatchComposite as batch_composite
from P7ShellIconException import match as shell_icon_exception
from N02VersionPolicy import numeric_version, numeric_csv

ROOT = Path(__file__).resolve().parents[1]
MAGIC = b'P7DSK001'
FLAGS = 0x10000003  # External whole-desktop BitBlt plus controller-thread GdiFlush.
STATIC_POSTPAINT_SETTLE_SECONDS = .35
SCHEMA = 'jpeg-snoop-p7-ordinary-desktop-ui-v2'
SCOPE = 'EXACT_ORDINARY_PRODUCT_WITH_EXTERNAL_FULL_DESKTOP_CAPTURE'
SUPPORT = tuple(sorted(set(ui.SUPPORT) | {'tests/P7OrdinaryProductUi.py', 'tests/P7ShellEnvironment.py',
                                         'tests/P7CaretEnvironment.py', 'tests/P7BatchComposite.py',
                                         'tests/P7ShellFixedRefresh.py', 'tests/P7ShellIconException.py', 'tests/N02VersionPolicy.py'}))
FINAL_PHASES = {
    'startup-shell': ('first-run-decline', 'first-run-accept', 'shell-cold', 'shell-preparation',
                      'shell-control-a', 'shell-control-b'),
    'document-batch': ('document', 'batch-complete', 'batch-stop'),
    'dirty-new-open': ('edit-new', 'edit-open'),
    'dirty-close-save': ('edit-close', 'edit-save-as'),
    'direct-drop-admission': ('file-drop', 'failed-open'),
    'dirty-modeless-owner': ('edit-modeless-owner',),
    'active-drop-complete': ('batch-drop-complete',),
    'active-drop-stop': ('batch-drop-stop',),
}


def verify_caret_observations(report):
    """Check existing getters, including first-run relaunch and nested Shell preparation."""
    preparations = report['external_capture_environment']
    assert preparations, 'missing actual per-capture caret preparations'
    for row in preparations:
        assert type(row['caret_before']) is int and type(row['caret_after']) is int
        assert row['caret_before'] == row['caret_after'] == caret_environment.INFINITE
        assert row['set_succeeded'] is True and row['focus_preserved'] is True
    initial = report.get('external_environment_preparation', [])
    if report['mode'] == 'process-shell-preparation':
        assert report['kind'] == 'FIXED_PROCESS_SHELL_PREPARATION' and initial == []
        return
    prefix = report['mode'] == shell_environment.PREFIX_MODE
    if prefix:
        assert report['kind'] == shell_environment.PREFIX_KIND and report['role'] == 'original'
        assert report['preparation_only'] is True
    assert report['mode'] in ui.MODES or prefix
    expected = [('frame-before' if prefix else 'frame-at-test-viewport', True)]
    if report['mode'] == 'first-run-decline':
        expected = [('license-initial', False)]
    elif report['mode'] == 'first-run-accept':
        expected = [('license-initial', False), ('frame-at-test-viewport', True),
                    ('accepted-profile-relaunch', True)]
    assert len(initial) == len(expected), 'complete ordinary initial-focus getter records'
    if report['mode'] == 'first-run-accept':
        assert initial[0]['pid'] == initial[1]['pid'] and initial[2]['pid'] != initial[0]['pid'], \
            'accepted-profile relaunch has its actual second process'
    for row, (name, pane_cycle) in zip(initial, expected):
        state = report['states'][name]
        assert len(state['samples']) == 3
        pids = set()
        for sample in state['samples']:
            match = re.fullmatch(r'records/p7-desktop-(\d{6})\.bin', sample['file'])
            assert match
            scene = report['desktop_capture_scenes'][str(int(match[1]))]
            pids.add(scene['before']['process_pid'])
            assert scene['before']['process_pid'] == scene['after']['process_pid']
        assert type(row['pid']) is int and row['pid'] > 0 and pids == {row['pid']}
        assert row['window_class'] == state['state']['window']['class']
        assert row['phase'] == 'ordinary_initial_focus_only'
        assert row['ordinary_pane_cycle'] is pane_cycle and row['focus_preserved'] is True
        assert type(row['caret_before']) is int and type(row['caret_after']) is int
        assert row['caret_before'] == row['caret_after'] == caret_environment.INFINITE


def caret_phase_proofs(out, rows, phases, complete=False):
    """Re-read every actual drained prefix member; never substitute an earlier runner."""
    out = Path(out)
    names = list(phases)
    assert names and type(rows) is list and len(rows) <= len(names)
    assert [row['phase'] for row in rows] == names[:len(rows)], 'exact ordered cohort phase prefix'
    proofs, identities, desktops = [], set(), set()
    for index, row in enumerate(rows):
        assert type(row['launch_attempted']) is bool and type(row['joined']) is bool
        path = out / ('desktop-' + row['phase'] + '.jsonl')
        if not row['launch_attempted']:
            assert not complete and index == len(rows) - 1 and row['status'] == 'FAIL' and not row['joined']
            assert row.get('unproved_launch', False) is False and not path.exists(), 'no unproved attempted launch'
            assert not any(key in row for key in ('runner_identity', 'runner_dead', 'runner_return_code',
                                                  'desktop', 'outer_forced_runner_exit', 'cleanup_proof_error'))
            break
        assert row['joined'] is True and row['status'] in ('PASS', 'FAIL')
        assert 'unproved_launch' not in row and 'cleanup_proof_error' not in row
        assert row['status'] == 'PASS' or (not complete and index == len(rows) - 1), 'no work after a failed phase'
        dead = row['runner_dead']
        code = dead['exit_code']
        if 'runner_return_code' in row:
            assert row['runner_return_code'] == code, 'held-handle and waited runner exit disagree'
        forced = row.get('outer_forced_runner_exit', False)
        assert type(forced) is bool
        successful = row['status'] == 'PASS'
        if successful:
            assert row['runner_return_code'] == 0 and not any(
                key in row for key in ('error', 'outer_forced_runner_exit'))
        assert ui.info(path) == row['desktop'], 'actual phase desktop identity'
        cleanup = shell_environment.desktop_cleanup(path, row['runner_identity'], successful=successful)
        proof = {'state': 'DRAINED', 'launch_attempted': True, 'joined': True,
                 'runner_identity': row['runner_identity'], 'runner_dead': dead,
                 'runner_return_code': code, 'desktop': row['desktop'], 'desktop_cleanup': cleanup,
                 'outer_forced_runner_exit': forced}
        caret_environment.validate_runner_proof(proof)
        token = tuple(proof['runner_identity'][name] for name in ('pid', 'creation_filetime'))
        assert token not in identities and cleanup['created'] not in desktops, 'distinct actual phase runners'
        identities.add(token); desktops.add(cleanup['created'])
        proofs.append({'phase': row['phase'], 'proof': proof})
    if complete:
        assert len(proofs) == len(rows) == len(names), 'complete drained ordinary cohort'
    return proofs


class CaretCohortGate:
    """Adapt the existing held-runner receipts without launching or waiting again."""
    def __init__(self, shell_owner, out, phases):
        self.shell_owner, self.out, self.phases = shell_owner, Path(out), dict(phases)
        self.sid = shell_owner.registry.sid
        assert self.sid == shell_owner.report['sid'], 'actual Shell owner SID'

    @property
    def safe(self):
        if self.shell_owner.safe is not True:
            return False
        self.proof()
        return True

    def proof(self):
        assert self.shell_owner.safe is True, 'caret cleanup requires the current Shell owner drain'
        report = self.shell_owner.report
        assert report['phases'] == list(self.phases)
        proofs = caret_phase_proofs(self.out, report['phase_results'], self.phases)
        return proofs[-1]['proof'] if proofs else {'state': 'NO_LAUNCH_ATTEMPTED'}


def caret_context(out, arch, phases):
    build = json.loads((Path(out) / 'build.json').read_bytes())
    assert build['arch'] == arch
    return {'scope': 'ONE_CARET_OWNER_FOR_COMPLETE_ORDINARY_UI_COHORT',
            'arch': arch, 'candidate_commit': build['candidate_commit'],
            'build': ui.info(Path(out) / 'build.json'),
            'phases': {name: list(modes) for name, modes in phases.items()}}


def verify_caret_cohort(out, arch):
    out = Path(out)
    assert ui.PHASES == FINAL_PHASES, 'caret receipt requires the complete ordinary cohort'
    shell = json.loads((out / 'shell-environment/owner.json').read_bytes())
    assert shell['phases'] == list(FINAL_PHASES) and shell['status'] == 'PASS'
    assert shell['host_restored'] is True and shell['current_phase'] is None
    proofs = caret_phase_proofs(out, shell['phase_results'], FINAL_PHASES, complete=True)
    receipt = caret_environment.verify_receipt(out / 'caret-environment', 'persisted-and-runtime',
        caret_context(out, arch, FINAL_PHASES), proofs[-1]['proof'])
    assert receipt['owner_pid'] == shell['owner_pid'] and receipt['sid'] == shell['sid']
    for phase, modes in FINAL_PHASES.items():
        environment = json.loads((out / ('environment-' + phase + '.json')).read_bytes())
        assert environment['arch'] == arch and environment['expected_dpi'] == 96
        assert environment['phase'] == phase and environment['modes'] == list(modes)
        assert all(type(environment[name]) is int and environment[name] == caret_environment.INFINITE
                   for name in ('caret_before', 'caret_requested', 'caret_during', 'caret_end',
                                'caret_restored_value')), 'whole phase caret environment was not preserved'
        assert environment['caret_set_succeeded'] is True and environment['caret_restored'] is True
        assert environment['cursor_restored'] is True and environment['failures'] == []
    return receipt


def decode(raw):
    assert len(raw) >= 20 and raw[:8] == MAGIC
    width, height, flags = struct.unpack_from('<III', raw, 8)
    assert 0 < width <= 8192 and 0 < height <= 8192 and flags == FLAGS
    assert len(raw) == 20 + width * height * 3
    return width, height, flags


def verify_surface(raw, state):
    width, height, flags = decode(raw)
    surface = state['desktop_surface']
    assert surface['method'] == 'BitBlt whole active owned desktop'
    assert [width, height] == surface['extent'] and flags == FLAGS
    assert len(surface['origin']) == 2
    x, y = surface['origin']
    left, top, right, bottom = state['window']['rect']
    # A minimized frame is retained in the live Batch records. Its icon rect
    # may lie outside the visible surface; no image crop is substituted.
    if not state['window']['style'] & 0x20000000:
        assert x <= left < right <= x + width and y <= top < bottom <= y + height


def verify_scenes(folder, report):
    """Bind every retained RGB surface to the observed isolated desktop."""
    verify_caret_observations(report)
    captures = {}
    def visit(value):
        if isinstance(value, dict):
            name = value.get('file')
            if isinstance(name, str) and name.startswith('records/p7-desktop-'):
                match = re.fullmatch(r'records/p7-desktop-(\d{6})\.bin', name)
                assert match and 'raw' in value
                sequence = str(int(match[1]))
                assert sequence not in captures or captures[sequence] == value
                captures[sequence] = value
            for item in value.values(): visit(item)
        elif isinstance(value, list):
            for item in value: visit(item)
    visit(report)
    stable = {sample['file'] for state in report['states'].values() for sample in state['samples']}
    repainted = set(stable)
    for attempts in report.get('common_dialog_readiness', {}).values():
        stable.update(sample['file'] for sample in attempts[-3:])
        repainted.update(sample['file'] for sample in attempts)
    scenes = report['desktop_capture_scenes']
    preparations = report['external_capture_environment']
    environment = {str(row['sequence']): row for row in preparations}
    assert len(environment) == len(preparations), 'exactly one caret preparation per actual surface'
    assert captures and scenes.keys() == captures.keys() == environment.keys()
    assert {path.name for path in (folder / 'records').iterdir()} == {
        Path(sample['file']).name for sample in captures.values()}
    for sequence, sample in captures.items():
        raw = (folder / sample['file']).read_bytes()
        decode(raw)
        assert ui.digest(raw) == sample['raw']
        scene = scenes[sequence]
        preparation = environment[sequence]
        assert preparation['pid'] == scene['before']['process_pid']
        assert preparation['target_hwnd'] == scene['before']['target_hwnd']
        expected_phase = 'static_after_redraw' if sample['file'] in repainted else 'live_without_redraw'
        assert preparation['phase'] == expected_phase
        assert preparation['set_succeeded'] and preparation['caret_after'] == 0xffffffff
        assert preparation['focus_preserved']
        if sample['file'] in stable: assert scene['before'] == scene['after']
        for side in ('before', 'after'):
            observed = scene[side]
            assert observed['caret_interval'] == 0xffffffff
            pid, target = observed['process_pid'], observed['target_hwnd']
            assert isinstance(pid, int) and pid > 0 and isinstance(target, int) and target > 0
            assert pid == scene['before']['process_pid'] and target == scene['before']['target_hwnd']
            windows = observed['visible_windows']
            assert windows and len({row['hwnd'] for row in windows}) == len(windows)
            assert all(row['pid'] == pid and row['thread'] > 0 for row in windows)
            targets = [row for row in windows if row['hwnd'] == target]
            assert len(targets) == 1 and targets[0]['minimized'] == observed['observed_minimized']
            foreground = observed['foreground']
            assert (observed['observed_minimized'] and not foreground['hwnd']) or foreground.get('pid') == pid
            state = sample.get(side)
            if state is not None:
                verify_surface(raw, state)
                assert targets[0]['rect'] == state['window']['rect']
                assert targets[0]['class'] == state['window']['class']


class ExternalProbe(ui.Probe):
    def __init__(self, *args, **kwargs):
        shell_environment.bind_process(args[0] if args else kwargs['process'])
        super().__init__(*args, **kwargs)
        self.raw_paths = {}
        self.prepared_capture = None
        C, W, g = self.C, self.W, self.g
        class GuiThreadInfo(C.Structure):
            _fields_ = [('cbSize', W.DWORD), ('flags', W.DWORD)] + [
                (name, W.HWND) for name in ('hwndActive', 'hwndFocus', 'hwndCapture',
                    'hwndMenuOwner', 'hwndMoveSize', 'hwndCaret')] + [('rcCaret', W.RECT)]
        self.GuiThreadInfo = GuiThreadInfo
        self.gui_thread_library = C.WinDLL('user32', use_last_error=True)
        self.gui_thread = g.api(self.gui_thread_library, 'GetGUIThreadInfo', W.BOOL, W.DWORD, C.POINTER(GuiThreadInfo))
        self.metrics = g.api(g.U, 'GetSystemMetrics', C.c_int, C.c_int)
        self.get_dc = g.api(g.U, 'GetDC', W.HDC, W.HWND)
        self.release_dc = g.api(g.U, 'ReleaseDC', C.c_int, W.HWND, W.HDC)
        self.gdi = C.WinDLL('gdi32', use_last_error=True)
        self.bitblt = g.api(self.gdi, 'BitBlt', W.BOOL,
            W.HDC, C.c_int, C.c_int, C.c_int, C.c_int, W.HDC, C.c_int, C.c_int, W.DWORD)
        self.thread_id = g.api(C.WinDLL('kernel32', use_last_error=True), 'GetCurrentThreadId', W.DWORD)
        self.thread_desktop = g.api(g.U, 'GetThreadDesktop', W.HANDLE, W.DWORD)
        self.input_desktop = g.api(g.U, 'OpenInputDesktop', W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
        self.close_desktop = g.api(g.U, 'CloseDesktop', W.BOOL, W.HANDLE)
        self.object_info = g.api(g.U, 'GetUserObjectInformationW', W.BOOL,
                                W.HANDLE, C.c_int, W.LPVOID, W.DWORD, C.POINTER(W.DWORD))
        self.get_blink = g.api(g.U, 'GetCaretBlinkTime', W.UINT)
        self.set_blink = g.api(g.U, 'SetCaretBlinkTime', W.BOOL, W.UINT)
        self.dwm_flush = g.api(C.WinDLL('dwmapi', use_last_error=True), 'DwmFlush', W.LONG)

    def prepare_environment(self, window):
        # Record the ordinary initial focus route. Queued move/resize and
        # focus processing can still restore RichEdit's stored interval.
        # Apply the capture cadence only after the later fixed settle/paint.
        before = self.get_blink()
        focus_before = self.focus(window)
        if self.g.menu(window):
            self.command(window, 0xe150)  # Actual View > Next Pane command.
            self.g.wait(lambda: self.focus(window) and self.g.controlid(self.focus(window)) == 0xe910,
                        'ordinary image-pane focus transition', 10)
            self.command(window, 0xe151)  # Actual View > Previous Pane command.
            self.g.wait(lambda: self.focus(window) and self.g.controlid(self.focus(window)) == 0xe900,
                        'ordinary log-pane focus transition', 10)
            assert self.focus(window) == focus_before
        self.report.setdefault('external_environment_preparation', []).append({
            'pid': self.process.pid, 'window_class': self.g.txt(self.g.klass, window),
            'caret_before': before, 'caret_after': self.get_blink(),
            'phase': 'ordinary_initial_focus_only',
            'ordinary_pane_cycle': bool(self.g.menu(window)),
            'focus_preserved': self.focus(window) == focus_before})
        assert self.focus(window) == focus_before
        if shell_environment.prepares_shell_mode(self.report['mode']) and self.g.menu(window):
            shell_environment.prepare_process(sys.modules[__name__], self, window)
            if self.report['mode'] in shell_environment.STARTUP_HOT_MODES:
                shell_environment.finish_startup_preparation(sys.modules[__name__], self)

    def desktop_name(self, handle):
        buffer = self.C.create_unicode_buffer(512)
        size = self.W.DWORD()
        assert handle and self.object_info(handle, 2, buffer, self.C.sizeof(buffer), self.C.byref(size))
        assert buffer.value and size.value <= self.C.sizeof(buffer)
        return buffer.value

    def surface(self):
        width, height = self.metrics(78), self.metrics(79)
        assert 0 < width <= 8192 and 0 < height <= 8192
        return {'method': 'BitBlt whole active owned desktop',
                'origin': [self.metrics(76), self.metrics(77)], 'extent': [width, height]}

    def capture_backend_ready(self, window):
        self.own(window)
        thread_name = self.desktop_name(self.thread_desktop(self.thread_id()))
        active = self.input_desktop(0, False, 1)  # DESKTOP_READOBJECTS only.
        assert active
        try:
            assert self.desktop_name(active) == thread_name
        finally:
            assert self.close_desktop(active)
        assert thread_name.startswith('JPEGsnoopNativeUi_')
        metadata = {'backend': SCOPE, 'desktop': thread_name, 'surface': self.surface(),
                    'no_product_observer': True, 'no_PrintWindow': True, 'raw_flags': FLAGS,
                    'preparation': 'infinite caret after fixed settle, full stable-state repaint and fixed postpaint settle; live reads do not redraw',
                    'static_postpaint_settle_seconds': STATIC_POSTPAINT_SETTLE_SECONDS,
                    'barrier': 'synchronous RedrawWindow and controller-thread DwmFlush/GdiFlush'}
        if 'external_capture' in self.report:
            assert self.report['external_capture'] == metadata
        self.report['external_capture'] = metadata

    def prepare_caret(self, window, phase):
        # One actual setter per surface, after any declared repaint. Keep a
        # failed setter/readback as evidence before raising the failure.
        entry = {'sequence': self.sequence, 'pid': self.process.pid, 'target_hwnd': window,
                 'phase': phase, 'caret_before': self.get_blink(), 'caret_after': None,
                 'set_succeeded': False, 'focus_preserved': False}
        self.report.setdefault('external_capture_environment', []).append(entry)
        try:
            focus_before = self.focus(window)
            entry['set_succeeded'] = bool(self.set_blink(0xffffffff))
            entry['caret_after'] = self.get_blink()
            entry['focus_preserved'] = self.focus(window) == focus_before
            assert entry['set_succeeded'] and entry['caret_after'] == 0xffffffff, entry
            assert entry['focus_preserved'], entry
        except Exception:
            ui.save(self.folder / 'report.json', self.report)
            raise
        self.prepared_capture = (self.sequence, window)

    def scene(self, window):
        g, C, W = self.g, self.C, self.W
        visible = []
        for handle in g.collect(g.enum):
            if not g.visible(handle): continue
            process = W.DWORD(); thread = g.pidof(handle, C.byref(process))
            assert thread and process.value == self.process.pid, ('foreign visible window on owned desktop', handle)
            visible.append({'hwnd': handle, 'pid': process.value, 'thread': thread,
                            'rect': g.coords(g.rect, handle),
                            'class': g.txt(g.klass, handle), 'minimized': bool(g.isiconic(handle))})
        assert any(row['hwnd'] == window for row in visible)
        foreground = g.foreground_info()
        # The explicit minimize/restore Batch route can expose only the
        # isolated desktop. All ordinary visible captures require app focus.
        minimized = bool(g.isiconic(window))
        assert (minimized and not foreground['hwnd']) or foreground.get('pid') == self.process.pid, foreground
        return {'process_pid': self.process.pid, 'target_hwnd': window, 'caret_interval': self.get_blink(),
                'visible_windows': visible, 'foreground': foreground, 'observed_minimized': minimized}

    def prepare_capture(self, window):
        # Both products expose the entire stable window after the same
        # ordinary repaint. No pixels or controls are replaced or hidden.
        self.own(window)
        assert self.redraw(window, None, None, 0x585)
        self.g.message(window, 0)
        assert self.dwm_flush() == 0
        # One fixed postpaint interval for each static sample. No adaptive
        # choice of a capture or comparison-dependent retry is introduced.
        time.sleep(STATIC_POSTPAINT_SETTLE_SECONDS)
        self.prepare_caret(window, 'static_after_redraw')

    def focus(self, window):
        self.own(window)
        pid = self.W.DWORD()
        thread = self.g.pidof(window, self.C.byref(pid))
        assert thread and pid.value == self.process.pid
        info = self.GuiThreadInfo(); info.cbSize = self.C.sizeof(info)
        assert self.gui_thread(thread, self.C.byref(info))
        return info.hwndFocus

    def state(self, window):
        result = super().state(window)
        result['desktop_surface'] = self.surface()
        return result

    def capture_dimensions(self, state):
        return state['desktop_surface']['extent']

    def capture(self, window, name):
        return batch_composite.capture(self, window, name, super().capture)

    def decode_capture(self, raw):
        return decode(raw)

    def read_raw_capture(self, window):
        from PIL import Image
        self.capture_backend_ready(window)
        if self.prepared_capture != (self.sequence, window):
            # Live Batch evidence deliberately has no repaint or extra wait.
            self.prepare_caret(window, 'live_without_redraw')
        before_scene = self.scene(window)
        C, g = self.C, self.g
        surface = self.surface()
        x, y = surface['origin']; width, height = surface['extent']
        screen = self.get_dc(None); assert screen
        dc, bitmap, previous = None, None, None
        try:
            dc = g.compatible(screen); assert dc
            bits = C.c_void_p()
            information = g.BI(C.sizeof(g.BI), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
            bitmap = g.dib(dc, C.byref(information), 0, C.byref(bits), None, 0)
            assert bitmap and bits.value
            previous = g.select(dc, bitmap)
            assert previous and previous != C.c_void_p(-1).value
            assert self.bitblt(dc, 0, 0, width, height, screen, x, y, 0x40cc0020)
            assert g.flush()
            rgb = Image.frombytes('RGB', (width, height), C.string_at(bits, width * height * 4), 'raw', 'BGRX').tobytes()
            raw = MAGIC + struct.pack('<III', width, height, FLAGS) + rgb
            decode(raw)
        finally:
            if previous and previous != C.c_void_p(-1).value: g.select(dc, previous)
            if bitmap: assert g.delete(bitmap)
            if dc: assert g.deletedc(dc)
            assert self.release_dc(None, screen)
        after_scene = self.scene(window)
        self.report.setdefault('desktop_capture_scenes', {})[str(self.sequence)] = {
            'before': before_scene, 'after': after_scene}
        # Static triples require unchanged scenes in replay. Live Batch and
        # Shell readiness records retain both owned scenes while they change.
        path = self.folder / 'records' / f'p7-desktop-{self.sequence:06d}.bin'
        identity = ui.digest(raw)['sha256']
        previous_path = self.raw_paths.get(identity)
        if previous_path is not None:
            # Keep every observation filename and complete byte stream while
            # avoiding three physical copies of an identical desktop surface.
            assert previous_path.read_bytes() == raw
            os.link(previous_path, path)
        else:
            with path.open('xb') as stream: stream.write(raw)
            self.raw_paths[identity] = path
        if before_scene['caret_interval'] != 0xffffffff or after_scene['caret_interval'] != 0xffffffff:
            ui.save(self.folder / 'report.json', self.report)
            raise AssertionError(('actual capture caret interval changed', self.sequence, before_scene, after_scene))
        return path, raw


def version_of_source():
    text = (ROOT / 'source/native_forensic/Definitions.h').read_text(encoding='utf-8-sig')
    values = re.findall(r'^#define\s+VERSION_STR\s+L"(1\.8\.7|\d+(?:\.\d+){3,4})"$', text, re.M)
    assert len(values) == 1
    numeric_version(values[0])
    return values[0]


def patch_version(folder, version):
    before_version = '1.8.6.8'
    replacements = {'source/snoop.h': [(b'#define VERSION_STR _T("1.8.6.8")',
        ('#define VERSION_STR _T("' + version + '")').encode(), 1)],
        'source/JPEGsnoop.rc': [(b'1,8,6,8', numeric_csv(version).encode(), 2),
                              (b'1.8.6.8', version.encode(), 6)]}
    result = {}
    for name, rules in replacements.items():
        path = folder / name; before = path.read_bytes(); after = before
        for old, new, count in rules:
            assert after.count(old) == count, (name, old, after.count(old), count)
            after = after.replace(old, new)
        path.write_bytes(after)
        result[name] = {'before': ui.digest(before), 'after': ui.digest(after),
                        'from': before_version, 'to': version}
    return result


def version_tree(raw):
    """Parse bounded VS_VERSIONINFO nodes without searching for loose strings."""
    assert 8 <= len(raw) <= 0xffff
    def aligned(position): return (position + 3) & ~3
    def node(start, ceiling, depth):
        assert depth <= 3 and start % 4 == 0 and start + 6 <= ceiling <= len(raw)
        length, count, kind = struct.unpack_from('<HHH', raw, start)
        end = start + length
        assert length >= 8 and end <= ceiling and kind in (0, 1)
        key_end = start + 6
        while key_end + 2 <= end and raw[key_end:key_end + 2] != b'\0\0': key_end += 2
        assert key_end + 2 <= end
        key = raw[start + 6:key_end].decode('utf-16-le')
        assert key
        value_at = aligned(key_end + 2)
        size = count * 2 if kind == 1 else count
        assert value_at <= end and size <= end - value_at
        assert not any(raw[key_end + 2:value_at])
        value = raw[value_at:value_at + size]
        position = aligned(value_at + size)
        assert not any(raw[value_at + size:min(position, end)])
        children, names = {}, set()
        while position < end:
            assert end - position >= 8
            child, child_end = node(position, end, depth + 1)
            folded = child['key'].casefold()
            assert folded not in names, ('duplicate version key', child['key'])
            names.add(folded); children[child['key']] = child
            position = aligned(child_end)
            assert not any(raw[child_end:min(position, end)])
        return {'key': key, 'kind': kind, 'value': value, 'children': children}, end
    root, end = node(0, len(raw), 0)
    assert end == len(raw) and root['key'] == 'VS_VERSION_INFO' and root['kind'] == 0
    assert len(root['value']) == 52
    assert set(root['children']) <= {'StringFileInfo', 'VarFileInfo'}
    return root


def verify_version(exe, version):
    from P121UiResourceBaseline import pe_resources
    versions = [raw for keys, raw, _ in pe_resources(exe.read_bytes()) if keys[0] == 16]
    assert len(versions) == 1
    root = version_tree(versions[0])
    fixed = struct.unpack('<13I', root['value'])
    assert fixed[:2] == (0xfeef04bd, 0x10000)
    parts = numeric_version(version)
    assert len(parts) == 4 and all(0 <= part <= 0xffff for part in parts)
    a, b, c, d = parts
    assert fixed[2:6] == ((a << 16) | b, (c << 16) | d, (a << 16) | b, (c << 16) | d)
    strings = root['children']['StringFileInfo']
    assert strings['kind'] == 1 and not strings['value'] and strings['children']
    expected = (version + '\0').encode('utf-16-le')
    for key, table in strings['children'].items():
        assert re.fullmatch(r'[0-9a-fA-F]{8}', key) and table['kind'] == 1 and not table['value']
        assert {'FileVersion', 'ProductVersion'} <= set(table['children'])
        for value in table['children'].values():
            assert value['kind'] == 1 and not value['children']
        for name in ('FileVersion', 'ProductVersion'):
            assert table['children'][name]['value'] == expected, ('incorrect named version', key, name)


def build_original(out, arch):
    folder = out / 'build/original'; snapshot = folder / 'source'
    manifest = ui.snapshot_sources(ui.PIN, snapshot)
    version = version_of_source()
    patches = patch_version(snapshot, version)
    for name, expected in manifest.items():
        assert ui.info(snapshot / name) == (patches[name]['after'] if name in patches else expected)
    ui.save(folder / 'source-manifest.json', manifest)
    ui.save(folder / 'version-only-patch.json', patches)
    ui.run(['pwsh', '-NoProfile', '-File', snapshot / 'Restore_WebP.ps1', '-Platform', arch],
           folder / 'restore.log', 1200, snapshot)
    product = folder / 'product'; product.mkdir()
    ui.run(['msbuild', snapshot / 'JPEGsnoop.vcxproj', '/m:2', '/p:Configuration=Release',
            '/p:Platform=' + arch, '/p:OutDir=' + str(product) + os.sep,
            '/p:IntDir=' + str(folder / 'objects') + os.sep, '/p:TargetName=JPEGsnoop', '/v:normal'],
           folder / 'build.log', 1200, snapshot)
    exe = product / 'JPEGsnoop.exe'; verify_version(exe, version)
    archive = folder / 'version-only-source.tar'
    with tarfile.open(archive, 'w') as stream:
        for name in sorted(manifest): stream.add(snapshot / name, arcname=name, recursive=False)
    return exe, {'exe': ui.info(exe), 'source_manifest': ui.info(folder / 'source-manifest.json'),
                 'source_archive': ui.info(archive), 'patches': patches,
                 'ordinary_executable': True, 'observer_additions': False}


def verify_build(out, arch):
    from P121UiResourceBaseline import pe_resources
    evidence = json.loads((out / 'build.json').read_text())
    assert evidence['original_commit'] == ui.PIN and evidence['version'] == version_of_source()
    assert evidence['candidate_commit'] == subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    assert evidence['support'] == {name: ui.info(ROOT / name) for name in SUPPORT}
    original = out / 'build/original'
    source = subprocess.check_output(['git', 'archive', ui.PIN], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(source)) as stream:
        expected = {item.name: stream.extractfile(item).read() for item in stream.getmembers() if item.isfile()}
    manifest = json.loads((original / 'source-manifest.json').read_text())
    assert manifest == {name: ui.digest(raw) for name, raw in expected.items()}
    assert ui.info(original / 'source-manifest.json') == evidence['original']['source_manifest']
    assert ui.info(original / 'version-only-source.tar') == evidence['original']['source_archive']
    with tarfile.open(original / 'version-only-source.tar') as stream:
        actual = {item.name: stream.extractfile(item).read() for item in stream.getmembers() if item.isfile()}
    assert actual.keys() == expected.keys()
    version = evidence['version']
    for name in expected:
        raw = expected[name]
        if name == 'source/snoop.h':
            raw = raw.replace(b'#define VERSION_STR _T("1.8.6.8")', ('#define VERSION_STR _T("' + version + '")').encode())
        elif name == 'source/JPEGsnoop.rc':
            raw = raw.replace(b'1,8,6,8', numeric_csv(version).encode()).replace(b'1.8.6.8', version.encode())
        assert actual[name] == raw, ('oracle change outside version declaration', name)
    for role, exe in (('original', original / 'product/JPEGsnoop.exe'), ('native', out / 'build/native/JPEGsnoop.exe')):
        assert ui.info(exe) == evidence[role]['exe']
        assert evidence[role]['ordinary_executable'] and not evidence[role]['observer_additions']
        raw = exe.read_bytes()
        assert raw[:2] == b'MZ'
        pe = struct.unpack_from('<I', raw, 60)[0]
        assert struct.unpack_from('<H', raw, pe + 4)[0] == {'x64': 0x8664, 'ARM64': 0xaa64}[arch]
        if role == 'native':
            origins = json.loads((ROOT / 'source/native_ui/ResourceOrigins.json').read_text())
            expected_resources = {(row['type'], row['id'], row['language']):
                {'bytes': row['bytes'], 'sha256': row['sha256']} for row in origins['resources']}
            actual_resources = {tuple(keys): ui.digest(value) for keys, value, _ in pe_resources(raw) if keys[0] not in (16, 24)}
            assert actual_resources == expected_resources
        verify_version(exe, version)
    selection = json.loads((out / 'candidate-selection.json').read_text())
    assert selection['exe'] == evidence['native']['exe']
    assert selection['commit'] == evidence['candidate_commit'] and selection['arch'] == arch
    assert ui.info(out / 'build/NativeUiDesktopRunner.exe') == evidence['desktop_runner']
    assert ui.info(out / 'build/P44FileDropSource.exe') == evidence['file_drop_source']
    for phase in ui.PHASES:
        desktop = ui.verify_desktop(out / ('desktop-' + phase + '.jsonl'))
        for role in ('original', 'native'):
            for mode in ui.PHASES[phase]:
                observed = json.loads((out / role / mode / 'report.json').read_text())
                backend = observed['external_capture']
                assert backend['backend'] == SCOPE and backend['no_product_observer'] and backend['no_PrintWindow']
                assert backend['desktop'] == desktop['created']
                assert backend['raw_flags'] == FLAGS
                assert backend['static_postpaint_settle_seconds'] == STATIC_POSTPAINT_SETTLE_SECONDS
                preparations = observed['external_environment_preparation']
                assert preparations and all(row['phase'] == 'ordinary_initial_focus_only' and row['focus_preserved']
                                            for row in preparations)
                verify_scenes(out / role / mode, observed)
                batch_composite.verify_report(out / role / mode, observed, ui=ui)
                for record in observed['states'].values():
                    assert record['state']['desktop_surface'] == backend['surface']
                    for sample in record['samples']:
                        verify_surface((out / role / mode / sample['file']).read_bytes(), record['state'])
    shell_environment.verify(sys.modules[__name__], out, ui.PHASES)
    verify_caret_cohort(out, arch)
    return evidence


def configure():
    # Explicit backend selection in this separate controller only. The P44
    # observer workflow continues to import its unchanged native backend.
    assert ui.PHASES == FINAL_PHASES, 'final ordinary UI cohort is incomplete'
    assert tuple(ui.MODES) == tuple(mode for modes in FINAL_PHASES.values() for mode in modes)
    ui.Probe, ui.read_capture, ui.verify_build = ExternalProbe, decode, verify_build
    ui.SCHEMA, ui.SCOPE = SCHEMA, SCOPE
    ui.dynamic_composite_pair = batch_composite.compare_pair
    ui.shell_icon_exception = shell_icon_exception
    batch.verify_capture_surface = verify_surface
    batch_drop.verify_capture_surface = verify_surface
    if not getattr(ui.observe, '_p7_shell_wrapper', False):
        ui.observe = shell_environment.wrap_observe(sys.modules[__name__], ui.observe)
    if not getattr(ui.observe, '_p7_prefix_wrapper', False):
        ui.observe = shell_environment.wrap_original_prefix(sys.modules[__name__], ui.observe)
    if not getattr(ui.observe, '_p7_startup_wrapper', False):
        ui.observe = shell_environment.wrap_startup(sys.modules[__name__], ui.observe)


def run_phases(out, arch, original, native, runner):
    """Own one caret treatment inside the existing complete Shell cohort."""
    assert ui.PHASES == FINAL_PHASES
    with shell_environment.ShellEnvironmentOwner(sys.modules[__name__], out, ui.PHASES) as owner:
        gate = CaretCohortGate(owner, out, ui.PHASES)
        with caret_environment.CaretEnvironmentOwner(out / 'caret-environment', 'persisted-and-runtime',
                gate, caret_context(out, arch, ui.PHASES)) as caret_owner:
            caret_owner.apply()
            caret_owner.boundary('before-phase')
            try:
                for phase in ui.PHASES:
                    desktop = out / ('desktop-' + phase + '.jsonl')
                    owner.run_phase(phase, [runner, desktop, '600', '--', sys.executable, Path(__file__).resolve(),
                        '--observe-pair', original, native, '--out', out, '--arch', arch, '--phase', phase],
                        out / ('observe-' + phase + '.log'), desktop)
            finally:
                if gate.safe:
                    caret_owner.boundary('after-phase')


def native(out, arch, candidate, runner, selection):
    assert os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    out = out.resolve(); out.mkdir(parents=True, exist_ok=False)
    chosen = json.loads(selection.read_text())
    assert chosen['arch'] == arch and chosen['exe'] == ui.info(candidate)
    assert chosen['commit'] == subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    shutil.copyfile(selection, out / 'candidate-selection.json')
    original, provenance = build_original(out, arch)
    directory = out / 'build/native'; directory.mkdir()
    image = directory / 'JPEGsnoop.exe'; shutil.copyfile(candidate, image)
    verify_version(image, version_of_source())
    controller = out / 'build/NativeUiDesktopRunner.exe'; shutil.copyfile(runner, controller)
    drop_source = out / 'build/P44FileDropSource.exe'
    ui.run(['cl', '/nologo', '/std:c++latest', '/EHsc', '/MT', '/W4', '/WX', '/utf-8', '/permissive-',
            '/DUNICODE', '/D_UNICODE', ROOT / 'tests/P44FileDropSource.cpp',
            'user32.lib', 'ole32.lib', 'shell32.lib', 'uuid.lib',
            '/Fo' + str(out / 'build/drop-source.obj'), '/Fe' + str(drop_source),
            '/link', '/SUBSYSTEM:CONSOLE'], out / 'build/drop-source-build.log', 180)
    ui.save(out / 'build.json', {'schema': SCHEMA, 'version': version_of_source(), 'arch': arch,
        'candidate_commit': chosen['commit'], 'original_commit': ui.PIN,
        'support': {name: ui.info(ROOT / name) for name in SUPPORT},
        'original': provenance, 'native': {'exe': ui.info(image), 'ordinary_executable': True, 'observer_additions': False},
        'desktop_runner': ui.info(controller), 'file_drop_source': ui.info(drop_source)})
    run_phases(out, arch, original, image, controller)
    return ui.compare(out, arch)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native', choices=['x64', 'ARM64'])
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--runner', type=Path)
    parser.add_argument('--selection', type=Path)
    parser.add_argument('--observe-pair', type=Path, nargs=2)
    parser.add_argument('--phase', choices=list(ui.PHASES))
    parser.add_argument('--out', type=Path)
    parser.add_argument('--arch', choices=['x64', 'ARM64'])
    parser.add_argument('--verify', type=Path)
    args = parser.parse_args(); configure()
    if args.observe_pair:
        ui.observe_pair(*args.observe_pair, args.out.resolve(), args.arch, 96, args.phase)
    elif args.verify:
        print(json.dumps(ui.compare(args.verify.resolve(), args.arch)))
    else:
        assert args.native and args.candidate and args.runner and args.selection and args.out
        print(json.dumps(native(args.out, args.native, args.candidate.resolve(), args.runner.resolve(), args.selection.resolve())))
