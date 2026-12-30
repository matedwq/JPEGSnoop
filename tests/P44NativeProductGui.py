#!/usr/bin/env python3
"""Exercise both actual complete GUI applications with additive read-only observers.

The frozen original and integrated candidate retain every application body.
Only a declared observer include and initialization are added to build copies.
Full RGB frames, actual control state, reports, exports, profiles and shutdown
are compared without masks, tolerances or expected-output substitution.
"""
from __future__ import annotations
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
PIN = 'a3b71686340c479512bf4e1a47ba5fc873fcc6d7'
SCHEMA = 'jpeg-snoop-p44-actual-product-gui-v1'
SCOPE = 'ACTUAL_COMPLETE_APPLICATION_GUI_COMMAND_ROUTING'
CARET_INTERVAL = 0xffffffff
SHELL_PREPARATIONS = ('shell-cold', 'shell-preparation')
SHELL_CONTROLS = ('shell-control-a', 'shell-control-b')
SHELL_MODES = (*SHELL_PREPARATIONS, *SHELL_CONTROLS)
from P44ProductEditing import MODES as EDITING_MODES
from P44ProductBatchDrop import MODES as BATCH_DROP_MODES
MODES = ('first-run-decline', 'first-run-accept', *SHELL_MODES, 'document', 'batch-complete', 'batch-stop',
         *EDITING_MODES, *BATCH_DROP_MODES)
PHASES = {'startup-shell': ('first-run-decline', 'first-run-accept', *SHELL_MODES),
          'document-batch': ('document', 'batch-complete', 'batch-stop'),
          'dirty-new-open': ('edit-new', 'edit-open'),
          'dirty-close-save': ('edit-close', 'edit-save-as'),
          'direct-drop-admission': ('file-drop', 'failed-open'),
          'dirty-modeless-owner': ('edit-modeless-owner',),
          'active-drop-complete': ('batch-drop-complete',),
          'active-drop-stop': ('batch-drop-stop',)}
JPEG_SHA = '19bcaa9c56b61f56caff21f19bb216e3bb0bf09db2459e8449968353f917461b'
TIFF_SHA = '7f22c9177a7918ebb6fa6a226cd3f9878af3850eab98a681767b6580f47965f3'
SUPPORT = ('tests/P44NativeProductGui.py', 'tests/P44ProductRoutes.py', 'tests/P44ProductBatch.py',
           'tests/P44ProductEditing.py', 'tests/P44FileDropSource.cpp', 'tests/P44ProductBatchDrop.py',
           'tests/P44UiObserver.h', 'tests/P41UiCapture.h',
           'tests/NativeUiDesktopRunner.cpp', 'tests/P122RuntimeBaseline.py', 'tests/P122CommandBaseline.py',
           'tests/P24ProductBitmapGui.py', 'tests/P44NativeProductResources.py')


def digest(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def info(path):
    return digest(Path(path).read_bytes())


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')


def run(command, logfile, timeout=900, cwd=None):
    logfile = Path(logfile)
    logfile.parent.mkdir(parents=True, exist_ok=True)
    with logfile.open('wb') as stream:
        result = subprocess.run([str(x) for x in command], cwd=cwd, stdout=stream,
                                stderr=subprocess.STDOUT, timeout=timeout)
    assert result.returncode == 0, (result.returncode, command, str(logfile),
                                  logfile.read_text(encoding='utf-8', errors='replace')[-8000:])


def snapshot_sources(revision, folder):
    folder.mkdir(parents=True)
    raw = subprocess.check_output(['git', '-C', str(ROOT), 'archive', revision])
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        manifest = {member.name: digest(archive.extractfile(member).read())
                    for member in archive.getmembers() if member.isfile()}
        archive.extractall(folder, filter='data')
    assert {p.relative_to(folder).as_posix(): info(p) for p in folder.rglob('*') if p.is_file()} == manifest
    return manifest


def instrument(folder, legacy):
    relative = 'source/JPEGsnoop.cpp' if legacy else 'source/native_ui/Application.cpp'
    path = folder / relative
    original = path.read_bytes()
    newline = b'\r\n' if b'\r\n' in original else b'\n'
    include = ('#include "' + (ROOT / 'tests/P44UiObserver.h').as_posix() + '"').encode() + newline
    if legacy:
        declaration = b'BOOL CJPEGsnoopApp::InitInstance()'
    else:
        declaration = b'    int Run(int show, std::span<const std::wstring_view> arguments)'
    assert original.count(declaration) == 1
    anchor = declaration + newline + b'{' if legacy else declaration + b' {'
    assert original.count(anchor) == 1
    initialization = newline + b'        p44_observer::Initialize();'
    # Include at file scope; initialize before any application dialog can open.
    include_anchor = b'namespace jpegsnoop::ui {' if not legacy else declaration
    modified = original.replace(include_anchor, include + include_anchor, 1)
    modified = modified.replace(anchor, anchor + initialization, 1)
    assert modified.replace(include, b'', 1).replace(initialization, b'', 1) == original
    path.write_bytes(modified)
    return {'file': relative, 'before': digest(original), 'after': digest(modified),
            'include': include.decode(), 'initialization': initialization.decode()}


def audit_sources(folder, manifest, observer):
    for name, expected in manifest.items():
        raw = (folder / name).read_bytes()
        if name == observer['file']:
            assert digest(raw) == observer['after']
            raw = raw.replace(observer['include'].encode(), b'', 1).replace(observer['initialization'].encode(), b'', 1)
        assert digest(raw) == expected, ('application source changed', name)


def build(out, arch):
    from P44NativeProductResources import inspect
    revision = subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True).strip()
    sources = {name: info(ROOT / name) for name in SUPPORT}
    products, evidence = {}, {'candidate_commit': revision, 'original_commit': PIN, 'support': sources}
    for mode, commit in [('original', PIN), ('native', revision)]:
        folder = out / 'build' / mode
        snapshot = folder / 'source'
        manifest = snapshot_sources(commit, snapshot)
        observation = instrument(snapshot, mode == 'original')
        save(folder / 'source-manifest.json', manifest)
        save(folder / 'observer.json', observation)
        run(['pwsh', '-NoProfile', '-File', snapshot / 'Restore_WebP.ps1', '-Platform', arch],
            folder / 'restore.log', 1200, snapshot)
        if mode == 'original':
            product = folder / 'product'
            product.mkdir()
            run(['msbuild', snapshot / 'JPEGsnoop.vcxproj', '/m:2', '/p:Configuration=Release',
                 '/p:Platform=' + arch, '/p:OutDir=' + str(product) + os.sep,
                 '/p:IntDir=' + str(folder / 'objects') + os.sep, '/p:TargetName=JPEGsnoop', '/v:normal'],
                folder / 'build.log', 1200, snapshot)
            executable = product / 'JPEGsnoop.exe'
        else:
            run(['cmake', '-G', 'Ninja', '-S', snapshot / 'source/native_ui', '-B', folder / 'cmake',
                 '-DCMAKE_BUILD_TYPE=Release'], folder / 'configure.log', 180, snapshot)
            run(['cmake', '--build', folder / 'cmake', '--target', 'JPEGsnoopNativeGUI', '--parallel', '3'],
                folder / 'build.log', 1200, snapshot)
            executable = folder / 'cmake/product/JPEGsnoop.exe'
            inspect(executable, arch, folder / 'observed-native-admission.json')
        assert executable.is_file()
        audit_sources(snapshot, manifest, observation)
        source_archive = folder / 'observed-source.tar'
        with tarfile.open(source_archive, 'w') as archive:
            for name in sorted(manifest): archive.add(snapshot / name, arcname=name, recursive=False)
        products[mode] = executable
        evidence[mode] = {'exe': info(executable), 'manifest': info(folder / 'source-manifest.json'),
                          'observer': observation, 'source_archive': info(source_archive), 'reversible_additions_only': True}
    assert sources == {name: info(ROOT / name) for name in SUPPORT}
    runner = out / 'build/NativeUiDesktopRunner.exe'
    run(['cl', '/nologo', '/std:c++latest', '/EHsc', '/MT', '/W4', '/WX', '/utf-8', '/permissive-',
         ROOT / 'tests/NativeUiDesktopRunner.cpp', 'user32.lib', '/Fo' + str(out / 'build/desktop.obj'),
         '/Fe' + str(runner), '/link', '/SUBSYSTEM:CONSOLE'], out / 'build/desktop-build.log', 180)
    evidence['desktop_runner'] = info(runner)
    drop_source = out / 'build/P44FileDropSource.exe'
    run(['cl', '/nologo', '/std:c++latest', '/EHsc', '/MT', '/W4', '/WX', '/utf-8', '/permissive-',
         '/DUNICODE', '/D_UNICODE', ROOT / 'tests/P44FileDropSource.cpp',
         'user32.lib', 'ole32.lib', 'shell32.lib', 'uuid.lib',
         '/Fo' + str(out / 'build/drop-source.obj'), '/Fe' + str(drop_source), '/link', '/SUBSYSTEM:CONSOLE'],
        out / 'build/drop-source-build.log', 180)
    evidence['file_drop_source'] = info(drop_source)
    save(out / 'build.json', evidence)
    return products, runner


def fixtures(folder):
    from PIL import Image
    folder.mkdir(parents=True, exist_ok=True)
    image = Image.new('RGB', (64, 48))
    image.putdata([((x * 3) % 256, (y * 5) % 256, ((x + y) * 2) % 256)
                   for y in range(48) for x in range(64)])
    path = folder / 'p44-fixture.jpg'
    encoded = io.BytesIO()
    image.save(encoded, format='JPEG', quality=90, subsampling=0, progressive=False)
    raw = encoded.getvalue()
    assert digest(raw)['sha256'] == JPEG_SHA
    if path.exists(): assert path.read_bytes() == raw
    else: path.write_bytes(raw)
    joined = folder / 'p44-concatenated.jpg'
    expected = raw + b'\0' * 32 + raw
    if joined.exists(): assert joined.read_bytes() == expected
    else: joined.write_bytes(expected)
    assert {item.name for item in folder.iterdir()} == {path.name, joined.name}
    return {'jpeg': info(path), 'concatenated': info(joined), 'second_offset': len(raw) + 32}


def registry_snapshot():
    import winreg
    import P122RuntimeBaseline as g
    def walk(key):
        values, subkeys = [], {}
        count, size, _ = winreg.QueryInfoKey(key)
        for index in range(size):
            name, value, kind = winreg.EnumValue(key, index)
            values.append({'name': name, 'type': kind, 'value': value.hex() if isinstance(value, bytes) else value})
        for index in range(count):
            name = winreg.EnumKey(key, index)
            with winreg.OpenKey(key, name) as child: subkeys[name] = walk(child)
        return {'values': sorted(values, key=lambda row: row['name']), 'keys': dict(sorted(subkeys.items()))}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, g.REG) as key: return walk(key)
    except FileNotFoundError: return None


class WindowOwnershipError(AssertionError):
    """Keep the original Win32 result before any diagnostic call can replace it."""
    def __init__(self, hwnd, expected, pid, thread, error):
        self.details = dict(hwnd=hwnd, expected_pid=expected, pid=pid, thread=thread, error=error)
        super().__init__('window ownership check failed', self.details)


class Probe:
    def __init__(self, process, folder, report, dpi):
        import ctypes as C
        from ctypes import wintypes as W
        import P122RuntimeBaseline as g
        self.C, self.W, self.g = C, W, g
        self.process, self.folder, self.report = process, folder, report
        self.expected_dpi, self.sequence = dpi, 0
        self.get_long = g.api(g.U, 'GetWindowLongPtrW', C.c_ssize_t, W.HWND, C.c_int)
        self.get_window = g.api(g.U, 'GetWindow', W.HWND, W.HWND, W.UINT)
        self.parent = g.api(g.U, 'GetParent', W.HWND, W.HWND)
        self.get_object = g.api(g.G, 'GetObjectW', C.c_int, W.HANDLE, C.c_int, C.c_void_p)
        self.redraw = g.api(g.U, 'RedrawWindow', W.BOOL, W.HWND, C.c_void_p, W.HANDLE, W.UINT)
        self.next_tab = g.api(g.U, 'GetNextDlgTabItem', W.HWND, W.HWND, W.HWND, W.BOOL)

    def own(self, window):
        assert window, 'null window handle'
        pid = self.W.DWORD()
        self.C.set_last_error(0)
        thread = self.g.pidof(window, self.C.byref(pid))
        if not thread or pid.value != self.process.pid:
            raise WindowOwnershipError(window, self.process.pid, pid.value, thread, self.C.get_last_error())
        return window

    def alive(self):
        assert self.process.poll() is None, ('application exited', self.process.returncode)

    def dialog(self, caption):
        self.alive()
        return next((w for w in self.g.owned(self.process.pid) if self.g.visible(w)
                     and self.g.txt(self.g.klass, w) == '#32770' and self.g.txt(self.g.title, w) == caption), None)

    def opened(self, caption):
        return self.g.wait(lambda: self.dialog(caption), caption, 40)

    def frame(self):
        self.alive()
        return next((w for w in self.g.owned(self.process.pid) if self.g.visible(w) and self.g.menu(w)
                     and [row['text'] for row in self.g.menurows(self.g.menu(w))] == self.g.ROOTS), None)

    def text(self, window):
        self.own(window)
        length = self.g.message(window, 0xe)
        assert 0 <= length <= 4 * 1024 * 1024
        text = self.C.create_unicode_buffer(length + 2)
        count = self.g.message(window, 0xd, len(text), self.C.addressof(text))
        assert count <= length + 1
        return text.value

    def control(self, window, identifier):
        return self.own(self.g.getdlgitem(self.own(window), identifier))

    def set_text(self, window, identifier, text):
        control = self.control(window, identifier)
        assert self.g.visible(control) and self.g.enabled(control)
        buffer = self.C.create_unicode_buffer(text)
        assert self.g.message(control, 0xc, 0, self.C.addressof(buffer))
        assert self.text(control) == text

    def press(self, window, identifier):
        control = self.control(window, identifier)
        assert self.g.visible(control) and self.g.enabled(control)
        assert self.g.txt(self.g.klass, control).lower() == 'button'
        assert self.g.post(window, 0x111, identifier, control)

    def toggle(self, window, identifier):
        control = self.control(window, identifier)
        assert self.g.visible(control) and self.g.enabled(control)
        self.g.message(control, 0xf5)

    def closed(self, caption, owner=None):
        self.g.wait(lambda: not self.dialog(caption) and (not owner or self.g.enabled(owner)), caption + ' closed', 40)

    def command(self, frame, command):
        self.own(frame)
        assert self.g.enabled(frame)
        assert self.g.post(frame, 0x111, command, 0)

    def focus(self, window):
        """Read focus using this qualification's declared observer backend."""
        return self.g.message(self.own(window), 0x8544)

    def capture_backend_ready(self, window):
        self.own(window)
        assert self.g.message(window, 0x854f) == 0x504434, 'read-only observer not attached'

    def read_raw_capture(self, window):
        """Return an existing, complete capture without consuming its sequence.

        A final-product driver can override this operation with an external
        PrintWindow capture of its exact admitted EXE. The P44 implementation
        remains the declared same-thread observer, including its health check
        and unchanged raw format. The caller retains sequence ownership.
        """
        assert self.g.message(self.own(window), 0x8542, window, self.sequence) == 1
        path = self.folder / 'records' / f'p41-ui-{self.sequence:06d}.bin'
        return path, path.read_bytes()

    def decode_capture(self, raw):
        # External capture must declare and validate its own completion
        # provenance; it cannot claim the same-thread observer's flags.
        return read_capture(raw)

    def capture_dimensions(self, state):
        rect = state['window']['rect']
        return [rect[2] - rect[0], rect[3] - rect[1]]

    def prepare_capture(self, window):
        assert self.redraw(window, None, None, 0x185)

    def prepare_environment(self, window):
        """Declared per-launch external test environment, after real UI init.

        The observer backend leaves its historical product behavior intact.
        An external driver can establish and read back the selected caret
        cadence here, after RichEdit initialization, using ordinary input for
        any declared focus transition. This is separate from capture itself.
        """
        pass

    def facts(self, window):
        self.own(window)
        g, C = self.g, self.C
        row = {'id': g.controlid(window), 'class': g.txt(g.klass, window), 'text': self.text(window),
               'rect': g.coords(g.rect, window), 'client': g.coords(g.client, window),
               'style': self.get_long(window, -16) & 0xffffffff, 'exstyle': self.get_long(window, -20) & 0xffffffff,
               'visible': bool(g.visible(window)), 'enabled': bool(g.enabled(window)), 'dpi': g.dpi(window)}
        assert row['dpi'] == self.expected_dpi, ('actual DPI differs', row['dpi'], self.expected_dpi)
        kind = row['class'].lower()
        if kind == 'button': row['check'] = g.message(window, 0xf0)
        if kind == 'edit':
            selected = g.message(window, 0xb0)
            row['selection'] = [selected & 65535, (selected >> 16) & 65535]
        if kind in ('edit', 'richedit50w'): row['first_line'] = g.message(window, 0xce)
        if kind == 'richedit50w': row['modified'] = bool(g.message(window, 0xb8))
        if kind == 'listbox':
            count = g.message(window, 0x18b)
            assert 0 <= count <= 300
            row['current_selection'] = g.message(window, 0x188)
            row['items'] = []
            for index in range(count):
                length = g.message(window, 0x18a, index)
                assert 0 <= length < 4096
                value = C.create_unicode_buffer(length + 1)
                assert g.message(window, 0x189, index, C.addressof(value)) == length
                row['items'].append({'text': value.value, 'data': g.message(window, 0x199, index)})
        font = g.message(window, 0x31)
        if font:
            raw = C.create_string_buffer(92)
            assert self.get_object(font, 92, raw) == 92
            row['font_hex'] = raw.raw.hex()
        return row

    def state(self, window):
        g = self.g
        focused = self.focus(window)
        children = g.collect(g.enumchild, self.own(window))
        parent_index = {window: -1, **{child: index for index, child in enumerate(children)}}
        tab_order, child = [], focused if focused in children else None
        if g.txt(g.klass, window) == '#32770':
            if child is None:
                child = next((candidate for candidate in children if g.visible(candidate) and g.enabled(candidate)
                              and self.get_long(candidate, -16) & 0x10000), None)
            while child is not None:
                child = self.next_tab(window, child, False)
                assert child, 'GetNextDlgTabItem failed for a valid dialog child'
                assert child in parent_index, 'dialog tab target outside observed hierarchy'
                index = parent_index[child]
                if index in tab_order:
                    assert index == tab_order[0]
                    break
                tab_order.append(index)
                assert len(tab_order) <= len(children)
        return {'window': self.facts(window),
                'children': [dict(self.facts(child), parent_index=parent_index.get(self.parent(child), -2)) for child in children],
                'focus_index': parent_index.get(focused, -2),
                'tab_order': tab_order,
                'menu': g.menurows(g.menu(window)) if g.menu(window) else []}

    def capture(self, window, name):
        from PIL import Image
        g = self.g
        self.own(window)
        assert name not in self.report['states']
        self.capture_backend_ready(window)
        # Ordinary idle processing is part of the real application. No focus,
        # selection, caret or control data is rewritten for capture.
        assert g.post(window, 0, 0, 0)
        time.sleep(.35)
        state = self.state(window)
        samples = []
        for index in range(3):
            if index: time.sleep(.15)
            before = self.state(window)
            self.prepare_capture(window)
            path, raw = self.read_raw_capture(window)
            width, height, flags = self.decode_capture(raw)
            assert [width, height] == self.capture_dimensions(state)
            after = self.state(window)
            samples.append({'file': path.relative_to(self.folder).as_posix(), 'raw': digest(raw),
                            'before': before, 'after': after})
            self.sequence += 1
            if index == 0: Image.frombytes('RGB', (width, height), raw[20:]).save(self.folder / (name + '.png'))
        record = {'state': state, 'samples': samples}
        self.report['states'][name] = record
        save(self.folder / 'report.json', self.report)
        assert all(sample['before'] == sample['after'] == state for sample in samples), ('unstable state', name)
        assert len({sample['raw']['sha256'] for sample in samples}) == 1, ('unstable complete RGB', name)

    def first_dialog_state(self, window, name, deadline):
        """Wait for one coherent child list before starting any RGB observation.

        EnumChildWindows gives us handles, not a lease on those controls.
        The Shell can replace a control while state() walks the tab order.
        Never keep part of a tree or revisit a completed capture.
        """
        trace = self.report.setdefault('common_dialog_topology', {})
        assert name not in trace
        attempts = trace[name] = []

        def children():
            self.alive()
            handles = self.g.collect(self.g.enumchild, self.own(window))
            assert len(handles) == len(set(handles)), 'duplicate dialog child'
            for child in handles:
                self.own(child)
            return handles

        previous = children()
        while time.monotonic() < deadline:
            time.sleep(.25)
            assert time.monotonic() < deadline, ('dialog topology timeout', name)
            current = children()
            row = {'pid': self.process.pid, 'dialog': window, 'sequence': self.sequence,
                   'previous': previous, 'current': current, 'checked_at': time.monotonic()}
            attempts.append(row)
            if not current or current != previous:
                row['status'] = 'CHANGING'
                previous = current
                continue
            try:
                state = self.state(window)
                trees = [i for i, child in enumerate(state['children'])
                         if child.get('class') == 'SysTreeView32' and child.get('visible')]
                if trees and len(state['children']) == len(current):
                    assert len(trees) == 1
                    index = trees[0]
                    self.wait_for_navigation(current[index], index, row, deadline)
                    state = self.state(window)
            except WindowOwnershipError as failure:
                detail = row['failure'] = failure.details
                child = detail['hwnd']
                # Only an already owned child destroyed before the first RGB
                # read can invalidate this census. A foreign PID always fails.
                if (child == window or child not in current or detail['thread'] or detail['pid']
                        or detail['error'] != 1400 or self.g.iswindow(child)):
                    raise
                remaining = children()
                if child in remaining or self.g.iswindow(child):
                    raise
                row.update(status='CHILD_DESTROYED', index=current.index(child), after=remaining,
                           detected_at=time.monotonic())
                previous = remaining
                continue
            previous = row['after'] = children()
            if previous != current:
                row['status'] = 'CHANGING_DURING_READ'
                continue
            assert len(state['children']) == len(current), 'incomplete dialog tree'
            row['status'] = 'READY'
            return state
        raise AssertionError(('Shell dialog child hierarchy did not settle', name, len(attempts)))

    def wait_for_navigation(self, tree, index, row, deadline):
        """A stable HWND can still contain only the Shell's hidden root.

        Observe the real tree by value. No TVM_SET*, input, focus, selection
        or image-dependent decision. Retain the first stable populated pair.
        """
        observations = row['navigation'] = []
        previous = None
        while time.monotonic() < deadline:
            self.alive()
            message = self.g.message
            self.own(tree)
            count = message(tree, 0x1105)  # TVM_GETCOUNT
            caret = message(tree, 0x110A, 9)  # TVM_GETNEXTITEM, TVGN_CARET
            # FIRSTVISIBLE is the top of the viewport, not the start of
            # the expanded tree. Keep the scroll anchor in the readings.
            top = message(tree, 0x110A, 5)  # TVGN_FIRSTVISIBLE
            visible, selected = [], []
            item = top
            while item:
                item = message(tree, 0x110A, 7, item)  # TVGN_PREVIOUSVISIBLE
                if item:
                    assert item not in visible and len(visible) < 1024, 'invalid navigation prefix'
                    visible.append(item)
            visible.reverse()
            item = top
            while item:
                assert item not in visible and len(visible) < 1024, 'invalid navigation enumeration'
                visible.append(item)
                item = message(tree, 0x110A, 6, item)  # TVGN_NEXTVISIBLE
            for item in visible:
                if message(tree, 0x1127, item, 2) & 2:  # TVM_GETITEMSTATE, TVIS_SELECTED
                    selected.append(item)
            self.own(tree)
            value = {'tree': tree, 'index': index, 'count': count, 'top': top, 'visible': visible,
                     'caret': caret, 'selected': selected}
            now = time.monotonic()
            observations.append({'time': now, 'value': value})
            assert now < deadline, 'navigation enumeration exceeded original deadline'
            populated = count >= len(visible) >= 2 and caret in visible and selected == [caret]
            if populated and previous == value:
                return
            previous = value
            time.sleep(.1)
        raise AssertionError('Shell navigation tree did not become ready')

    def settle_common_dialog(self, window, name):
        """Wait for the real Shell's asynchronous folder presentation.

        A modal window can exist before its breadcrumb, thumbnails and folder
        enumeration finish. Retain every complete readiness observation; only
        after three consecutive identical observations begin the separately
        enforced three-sample capture. Continuous changes remain a failure.
        """
        self.own(window)
        self.capture_backend_ready(window)
        observations, same, previous = [], 0, None
        deadline = time.monotonic() + 15
        self.report.setdefault('common_dialog_readiness', {})[name] = observations
        while time.monotonic() < deadline:
            if observations:
                time.sleep(.25)
                before = self.state(window)
            else:
                before = self.first_dialog_state(window, name, deadline)
            assert time.monotonic() < deadline, ('Shell dialog readiness timeout', name)
            self.prepare_capture(window)
            path, raw = self.read_raw_capture(window)
            self.decode_capture(raw)
            after = self.state(window)
            self.sequence += 1
            record = {'file': path.relative_to(self.folder).as_posix(), 'raw': digest(raw),
                      'before': before, 'after': after}
            observations.append(record)
            value = (before, raw)
            same = same + 1 if before == after and value == previous else 1 if before == after else 0
            previous = value if before == after else None
            save(self.folder / 'report.json', self.report)
            assert time.monotonic() < deadline, ('Shell dialog readiness timeout', name)
            if same >= 3: return
        raise AssertionError(('Shell dialog did not become exactly stable', name, len(observations)))

    def choose(self, frame, caption, path, name, command=None, cancel=False):
        if command is not None: self.command(frame, command)
        window = self.opened(caption)
        assert not self.g.enabled(frame), ('file dialog must be modal', caption)
        self.settle_common_dialog(window, name + '-initial')
        self.capture(window, name + '-initial')
        if cancel:
            self.press(window, 2)
        else:
            edit = self.g.wait(lambda: self.g.filename_edit(window), caption + ' filename edit', 15)
            self.own(edit)
            # Use the real Edit character route for both Open and Save. It
            # delivers their existing change notifications and filename cache.
            self.g.message(edit, 0xb1, 0, -1)
            encoded = str(path).encode('utf-16-le')
            for unit in struct.unpack('<' + 'H' * (len(encoded) // 2), encoded):
                self.g.message(edit, 0x102, unit, 1)
            assert self.text(edit) == str(path)
            self.settle_common_dialog(window, name + '-filename')
            self.capture(window, name + '-filename')
            self.press(window, 1)
        # Common dialogs can hide before their modal teardown re-enables the
        # owner. Cancel returns to the frame; accepting a filename can instead
        # open the next real modal (for example TIFF format selection).
        self.closed(caption, frame if cancel else None)


def read_capture(raw):
    assert len(raw) >= 20 and raw[:8] == b'P41RGB01'
    width, height, flags = struct.unpack_from('<III', raw, 8)
    assert 0 < width <= 4096 and 0 < height <= 4096 and flags == 7
    assert len(raw) == 20 + width * height * 3
    return width, height, flags


def document_scenario(probe, frame, work, fixture):
    p, g = probe, probe.g
    source = work / 'inputs/p44-fixture.jpg'
    targets = work / 'outputs'
    header = (ROOT / 'source/resource.h').read_text(encoding='utf-8-sig')
    ids = {name: int(value) for name, value in re.findall(r'^#define\s+(\w+)\s+(\d+)\s*$', header, re.M)}

    def steady(name):
        g.wait(lambda: g.enabled(frame), name + ' frame enabled', 40)
        p.capture(frame, name)

    def opened_file(path, name):
        p.choose(frame, 'Open Image / Video file', path, name, 0xe101)
        steady(name + '-loaded')
        text = p.text(next(w for w in g.collect(g.enumchild, frame) if g.txt(g.klass, w) == 'RICHEDIT50W'))
        assert str(path) in text and 'Marker: SOI' in text and 'Image Size = 64 x 48' in text
        return text

    def modal(command, caption, name, accept=False, changes=()):
        p.command(frame, ids[command])
        window = p.opened(caption)
        p.capture(window, name + '-initial')
        for identifier, text in changes: p.set_text(window, ids[identifier], text)
        if changes: p.capture(window, name + '-edited')
        p.press(window, 1 if accept else 2)
        p.closed(caption, frame)

    initial = opened_file(source, 'open-jpeg')
    assert info(source)['sha256'] == JPEG_SHA
    log_window = next(w for w in g.collect(g.enumchild, frame) if g.txt(g.klass, w) == 'RICHEDIT50W')
    (p.folder / 'analysis-opened.utf8').write_bytes(initial.encode('utf-8'))

    # Real application configuration: cancel discards edits, Save persists the
    # value, and reopening observes the result through the actual modal.
    modal('ID_OPTIONS_CONFIGURATION', 'JPEGsnoop Configuration', 'config-cancel',
          changes=(('IDC_RPTERRMAX_SCANDECODE', '77'),))
    modal('ID_OPTIONS_CONFIGURATION', 'JPEGsnoop Configuration', 'config-save', True,
          (('IDC_RPTERRMAX_SCANDECODE', '23'),))
    p.command(frame, ids['ID_OPTIONS_CONFIGURATION'])
    window = p.opened('JPEGsnoop Configuration')
    assert p.text(p.control(window, ids['IDC_RPTERRMAX_SCANDECODE'])) == '23'
    p.capture(window, 'config-reopened')
    p.press(window, 2)
    p.closed('JPEGsnoop Configuration', frame)

    report = targets / 'saved-report.txt'
    p.choose(frame, 'Save JPEGsnoop Log File', report, 'save-report', 0xe104)
    g.wait(lambda: g.enabled(frame) and report.is_file() and report.stat().st_size > 0, 'real saved report', 40)
    steady('report-saved')
    assert str(source).encode() in report.read_bytes() and b'Marker: SOI' in report.read_bytes()

    # Preserve the original unusual Cancel transition: JPEG settings Cancel
    # still opens the filename dialog; cancelling that dialog publishes none.
    p.command(frame, ids['ID_TOOLS_EXTRACTEMBEDDEDJPEG'])
    window = p.opened('Export JPEG Settings')
    p.capture(window, 'jpeg-cancel-settings')
    p.press(window, 2)
    p.closed('Export JPEG Settings')
    p.choose(frame, 'Save Exported JPEG file as', None, 'jpeg-cancel-filename', cancel=True)
    steady('jpeg-cancel-complete')
    assert sorted(x.name for x in targets.iterdir()) == ['saved-report.txt']

    # A successful manual export goes through the original resource options,
    # actual common filename dialog and the complete application document.
    p.command(frame, ids['ID_TOOLS_EXTRACTEMBEDDEDJPEG'])
    window = p.opened('Export JPEG Settings')
    p.capture(window, 'jpeg-export-settings')
    p.press(window, 1)
    p.closed('Export JPEG Settings')
    jpeg = targets / 'exported.jpg'
    p.choose(frame, 'Save Exported JPEG file as', jpeg, 'jpeg-export-filename')
    g.wait(lambda: g.enabled(frame) and jpeg.is_file(), 'manual JPEG export', 40)
    assert jpeg.read_bytes() == source.read_bytes()
    steady('jpeg-exported')
    p.command(frame, ids['ID_FILE_REPROCESS'])
    steady('jpeg-reprocessed')
    assert str(source) in p.text(log_window) and 'Marker: EOI' in p.text(log_window)

    tiff = targets / 'exported-rgb8.tif'
    p.choose(frame, 'Output TIFF Filename', tiff, 'tiff-filename', ids['ID_TOOLS_EXPORTTIFF'])
    window = p.opened('Export as TIFF')
    assert p.text(p.control(window, ids['IDC_EDIT_FNAME'])) == str(tiff)
    assert g.message(p.control(window, ids['IDC_RAD_RGB8']), 0xf0) == 1
    p.capture(window, 'tiff-format')
    p.press(window, 1)
    p.closed('Export as TIFF', frame)
    g.wait(lambda: tiff.is_file() and tiff.stat().st_size > 0, 'manual TIFF export', 40)
    assert info(tiff)['sha256'] == TIFF_SHA
    steady('tiff-exported')

    from P44ProductRoutes import document_routes
    document_routes(p, frame, work, ids)

    # Find actual successive JPEGs and inspect the resulting offset via the
    # real dialog. Addressed commands do not substitute a search result.
    joined = work / 'inputs/p44-concatenated.jpg'
    opened_file(joined, 'open-concatenated')
    p.command(frame, ids['ID_TOOLS_SEARCHFORWARD'])
    steady('search-forward')
    p.command(frame, ids['ID_FILE_OFFSET'])
    window = p.opened('Starting File Offset')
    observed = p.text(p.control(window, ids['IDC_OFFSETVAL']))
    assert int(observed, 16) == fixture['second_offset'], ('actual forward offset', observed)
    p.capture(window, 'search-forward-offset')
    p.press(window, 2)
    p.closed('Starting File Offset', frame)
    p.command(frame, ids['ID_TOOLS_SEARCHREVERSE'])
    steady('search-reverse')
    modal('ID_FILE_OFFSET', 'Starting File Offset', 'offset-cancel', False,
          (('IDC_OFFSETVAL', f"{fixture['second_offset']:X}"),))
    modal('ID_FILE_OFFSET', 'Starting File Offset', 'offset-accept', True,
          (('IDC_OFFSETVAL', f"{fixture['second_offset']:X}"),))
    steady('offset-applied')

    # New is an application/document command. Observe all controls, menu
    # enablement and preview after it; do not synthesize an empty image model.
    p.command(frame, 0xe100)
    steady('new-after-loaded')
    assert p.text(log_window) == '' and 'Untitled' in g.txt(g.title, frame)
    p.command(frame, ids['ID_TOOLS_EXTRACTEMBEDDEDJPEG'])
    window = p.opened('Export JPEG Settings')
    p.capture(window, 'new-retained-preview-export-settings')
    p.press(window, 2)
    p.closed('Export JPEG Settings')
    p.choose(frame, 'Save Exported JPEG file as', None, 'new-export-filename-cancel', cancel=True)
    steady('new-export-cancelled')
    assert info(source)['sha256'] == JPEG_SHA and info(joined) == fixture['concatenated']
    assert sorted(x.name for x in targets.iterdir()) == ['exported-rgb8.tif', 'exported.jpg', 'saved-report.txt']


def observe(executable, mode, folder, work, fixture, expected_dpi):
    import winreg
    import P122RuntimeBaseline as g
    folder.mkdir(parents=True)
    (folder / 'records').mkdir()
    assert registry_snapshot() is None, 'refuse to overwrite an existing JPEGsnoop profile'
    db = work / 'database'
    db.mkdir(exist_ok=True)
    database = db / 'JPEGsnoop_db.dat'
    if not database.exists(): g.seed_database(ROOT, db)
    before_db = info(database)
    default = Path(os.environ['APPDATA']) / 'JPEGsnoop'
    default_existed = default.exists()
    default_before = {p.relative_to(default).as_posix(): info(p) for p in default.rglob('*') if p.is_file()} if default_existed else None
    report = {'schema': SCHEMA, 'scope': SCOPE, 'mode': mode, 'status': 'FAIL', 'states': {}, 'application_results': {},
              'exe': info(executable), 'actual_dpi_required': expected_dpi, 'inputs': fixture, 'database_before': before_db}
    process, created = None, False
    accepted_profile = not mode.startswith('first-run-')
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG): created = True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\General') as key:
            for name, value in [('EulaAccepted', int(accepted_profile)), ('UpdateAuto', 0), ('DbSubmitNet', 0)]:
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            winreg.SetValueEx(key, 'UserDbPath', 0, winreg.REG_SZ, str(db) + os.sep)
        if accepted_profile:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\Coach') as key:
                for name in ('DecodeIdct', 'ReprocessAuto'): winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0)
        if mode == 'failed-open':
            from P44ProductEditing import retain_shortcut_fixture
            shortcut = retain_shortcut_fixture(work, folder / 'shortcut-fixture')
            assert shortcut['target']['raw'] == fixture['jpeg']
            report['application_results']['shortcut_fixture'] = shortcut
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\Recent File List') as key:
                winreg.SetValueEx(key, 'File1', 0, winreg.REG_SZ, shortcut['shortcut']['path'])
        report['profile_before'] = registry_snapshot()
        environment = dict(os.environ, P44_CAPTURE_DIRECTORY=str(folder / 'records'))
        with (folder / 'stdout.log').open('wb') as stdout, (folder / 'stderr.log').open('wb') as stderr:
            process = subprocess.Popen([str(executable)], cwd=work / 'inputs', env=environment, stdout=stdout, stderr=stderr)
            p = Probe(process, folder, report, expected_dpi)
            if not accepted_profile:
                license_window = p.opened('JPEGsnoop License Agreement')
                p.prepare_environment(license_window)
                p.capture(license_window, 'license-initial')
                if mode == 'first-run-accept':
                    p.toggle(license_window, 1005)
                    assert g.message(p.control(license_window, 1005), 0xf0) == 1
                    p.capture(license_window, 'license-agreed')
                    p.press(license_window, 1)
                else:
                    p.press(license_window, 2)
            if mode != 'first-run-decline':
                frame = g.wait(p.frame, 'actual complete application frame', 40)
                report['observed_startup'] = p.state(frame)
                g.activate(frame, report)
                # An explicit user-size scenario, applied to each real frame.
                # Initial OS-assigned cascade positions remain recorded above.
                assert g.move(frame, None, 40, 40, 900, 700, 0x14)
                p.prepare_environment(frame)
                p.capture(frame, 'frame-at-test-viewport')
                finished = False
                if mode == 'document': document_scenario(p, frame, work, fixture)
                elif mode in SHELL_MODES:
                    p.choose(frame, 'Open Image / Video file', work / 'inputs/p44-fixture.jpg', 'control-load', 0xe101)
                    p.capture(frame, 'control-loaded')
                    # Fixed repetitions, never retry-until-equal. Two process
                    # pairs retain the observed Shell cache preparation. Two
                    # further pairs must prove exact original A/A and native
                    # B/B at the same immutable folder, file, profile and
                    # viewport, including the complete HWND enumeration.
                    for repeat in range(3):
                        p.choose(frame, 'Open Image / Video file', None, f'control-open-{repeat}', 0xe101, cancel=True)
                        p.choose(frame, 'Save JPEGsnoop Log File', None, f'control-save-{repeat}', 0xe104, cancel=True)
                elif mode in BATCH_DROP_MODES:
                    from P44ProductBatchDrop import batch_drop_scenario
                    header = (ROOT / 'source/resource.h').read_text(encoding='utf-8-sig')
                    ids = {name: int(value) for name, value in re.findall(r'^#define\s+(\w+)\s+(\d+)\s*$', header, re.M)}
                    batch_drop_scenario(p, frame, work, ids, mode, work.parent / 'build/P44FileDropSource.exe')
                elif mode.startswith('batch-'):
                    from P44ProductBatch import batch_scenario
                    header = (ROOT / 'source/resource.h').read_text(encoding='utf-8-sig')
                    ids = {name: int(value) for name, value in re.findall(r'^#define\s+(\w+)\s+(\d+)\s*$', header, re.M)}
                    p.choose(frame, 'Open Image / Video file', work / 'inputs/p44-fixture.jpg', 'batch-preexisting-document', 0xe101)
                    g.wait(lambda: g.enabled(frame), 'preexisting document loaded', 40)
                    p.capture(frame, 'batch-preexisting-analysis')
                    batch_scenario(p, frame, work, ids, mode == 'batch-stop')
                elif mode in EDITING_MODES:
                    from P44ProductEditing import editing_scenario
                    header = (ROOT / 'source/resource.h').read_text(encoding='utf-8-sig')
                    ids = {name: int(value) for name, value in re.findall(r'^#define\s+(\w+)\s+(\d+)\s*$', header, re.M)}
                    finished = editing_scenario(p, frame, work, ids, mode, work.parent / 'build/P44FileDropSource.exe')
                if not finished: assert g.post(frame, 0x10, 0, 0)
                else: assert mode == 'edit-close' and process.poll() == 0
            report['exit_code'] = process.wait(timeout=30)
            # The original MFC startup path retains IDCANCEL as its process
            # exit code when the first-run license is declined. This is an
            # observed application contract, not a generic zero-exit rule.
            report['profile_after'] = registry_snapshot()
            assert report['exit_code'] == (2 if mode == 'first-run-decline' else 0)
            if mode == 'first-run-accept':
                # A second real process consumes the accepted profile written
                # by the first. No registry or configuration value changes
                # between these launches.
                before_restart = registry_snapshot()
                prior_sequence = p.sequence
                process = subprocess.Popen([str(executable)], cwd=work / 'inputs', env=environment, stdout=stdout, stderr=stderr)
                p = Probe(process, folder, report, expected_dpi)
                p.sequence = prior_sequence
                def accepted_restart():
                    assert not p.dialog('JPEGsnoop License Agreement'), 'accepted license not persisted'
                    return p.frame()
                frame = g.wait(accepted_restart, 'actual second launch with accepted profile', 40)
                report['relaunch_startup'] = p.state(frame)
                g.activate(frame, report)
                assert g.move(frame, None, 40, 40, 900, 700, 0x14)
                p.prepare_environment(frame)
                p.capture(frame, 'accepted-profile-relaunch')
                assert g.post(frame, 0x10, 0, 0)
                code = process.wait(timeout=30)
                assert code == 0
                report['application_results']['accepted_relaunch'] = {
                    'exit_code': code, 'profile_before': before_restart, 'profile_after': registry_snapshot()}
        assert not (folder / 'stderr.log').read_bytes() and not (folder / 'stdout.log').read_bytes()
        assert info(executable) == report['exe']
        report['profile_after'] = registry_snapshot()
        report['database_after'] = info(database)
        assert report['database_after'] == before_db
        assert info(work / 'inputs/p44-fixture.jpg') == fixture['jpeg']
        assert info(work / 'inputs/p44-concatenated.jpg') == fixture['concatenated']
        outputs = work / 'outputs'
        expected = {'exported-rgb8.tif', 'exported.jpg', 'saved-report.txt'} if mode == 'document' else \
            {'edited-document.jpg'} if mode == 'edit-save-as' else set()
        assert {p.name for p in outputs.iterdir()} == expected
        report['outputs'] = {p.name: info(p) for p in sorted(outputs.iterdir())}
        if expected:
            (folder / 'outputs').mkdir()
            for path in outputs.iterdir(): shutil.copyfile(path, folder / 'outputs' / path.name)
        report['status'] = 'OBSERVED'
    except Exception:
        report['error'] = traceback.format_exc()
        if process is not None and process.poll() is None:
            try: report['failure_windows'] = g.startup_windows(process.pid)
            except Exception:
                # A Shell HWND may disappear during failure enumeration.
                # Preserve the primary observation error and the diagnostic
                # failure separately; never turn either into success.
                report['failure_windows_error'] = traceback.format_exc()
        raise
    finally:
        if process is not None and process.poll() is None: process.kill(); process.wait(timeout=15)
        if created: g.erase(g.REG)
        report['profile_restored'] = registry_snapshot() is None
        assert report['profile_restored']
        if not default_existed and default.exists():
            assert default.is_dir() and not any(default.iterdir()), 'unexpected default directory contents'
            default.rmdir()
        elif default_existed:
            assert {p.relative_to(default).as_posix(): info(p) for p in default.rglob('*') if p.is_file()} == default_before
        report['default_directory_restored'] = default.exists() == default_existed
        # Only these explicitly declared outputs belong to this test process.
        # Keep partial artifacts for diagnosis before the next application.
        output_evidence = folder / 'outputs'
        for path in (work / 'outputs').iterdir():
            assert path.is_file() and not path.is_symlink()
            output_evidence.mkdir(exist_ok=True)
            if not (output_evidence / path.name).exists(): shutil.copyfile(path, output_evidence / path.name)
            path.unlink()
        save(folder / 'report.json', report)
    return report


def observe_pair(original, native, out, arch, expected_dpi, phase):
    # The N6.2 host creates a new desktop per phase. Initialize its Shell
    # before either application starts, preserving the exact observer.
    if 'JPS_PHASE_SHELL' in os.environ:
        import N62DesktopShell as desktop
        assert os.environ['JPS_PHASE_SHELL'] == desktop.identity()['sha256']
        return desktop.prepared(out, arch, phase, lambda: _observe_pair(
            original, native, out, arch, expected_dpi, phase))
    return _observe_pair(original, native, out, arch, expected_dpi, phase)


def _observe_pair(original, native, out, arch, expected_dpi, phase):
    import ctypes as C
    from ctypes import wintypes as W
    import P122RuntimeBaseline as g
    work = out / 'workspace'
    fixture = fixtures(work / 'inputs')
    (work / 'outputs').mkdir(exist_ok=True)
    assert not any((work / 'outputs').iterdir())
    get_blink = g.api(g.U, 'GetCaretBlinkTime', W.UINT)
    set_blink = g.api(g.U, 'SetCaretBlinkTime', W.BOOL, W.UINT)
    before_blink = get_blink()
    during_blink, set_blink_succeeded = None, False
    before_cursor = W.POINT()
    assert g.getcursor(C.byref(before_cursor))
    failures = []
    try:
        # Same disposable-session caret environment used by the frame gate.
        # No product pixels are removed, altered or replaced.
        set_blink_succeeded = bool(set_blink(CARET_INTERVAL))
        during_blink = get_blink()
        assert set_blink_succeeded and during_blink == CARET_INTERVAL, (
            'requested caret interval differs from actual Windows readback', CARET_INTERVAL, during_blink)
        assert g.setcursor(0, 0)
        for mode in PHASES[phase]:
            if mode == 'failed-open':
                from P44ProductEditing import prepare_shortcut_fixture
                prepare_shortcut_fixture(work)
            if mode in BATCH_DROP_MODES:
                from P44ProductBatch import create_fixture
                create_fixture(work / mode, True, 512)
                for name in ('logs', 'recovered'): (work / mode / name).mkdir(exist_ok=True)
            elif mode.startswith('batch-'):
                from P44ProductBatch import create_fixture
                create_fixture(work / mode, mode == 'batch-stop')
                for name in ('logs', 'recovered'): (work / mode / name).mkdir(exist_ok=True)
            for variant, executable in [('original', original), ('native', native)]:
                try: observe(executable, mode, out / variant / mode, work, fixture, expected_dpi)
                except Exception: failures.append({'mode': mode, 'variant': variant, 'error': traceback.format_exc()})
    finally:
        end_blink = get_blink()
        restored = bool(set_blink(before_blink))
        restored_blink = get_blink()
        restored_cursor = bool(g.setcursor(before_cursor.x, before_cursor.y))
        save(out / ('environment-' + phase + '.json'), {'arch': arch, 'expected_dpi': expected_dpi,
             'phase': phase, 'modes': list(PHASES[phase]),
             'caret_before': before_blink, 'caret_requested': CARET_INTERVAL,
             'caret_set_succeeded': set_blink_succeeded, 'caret_during': during_blink, 'caret_end': end_blink,
             'caret_restored_value': restored_blink, 'caret_restored': restored and restored_blink == before_blink,
             'cursor_restored': restored_cursor, 'failures': failures, 'fixtures': fixture})
        assert restored and restored_blink == before_blink and restored_cursor
    assert not failures, failures


def class_kind(row, legacy):
    name, identifier = row['class'], row['id']
    replacements = {0: 'JPEGsnoop.Native.MainFrame', 0xe900: 'JPEGsnoop.Native.Splitter',
                    0xe910: 'JPEGsnoop.NativeImageView', 0xe81b: 'JPEGsnoop.Native.DockBar',
                    0xe81c: 'JPEGsnoop.Native.DockBar', 0xe81d: 'JPEGsnoop.Native.DockBar',
                    0xe81e: 'JPEGsnoop.Native.DockBar'}
    if legacy and name.startswith('Afx'):
        assert identifier in replacements, ('unmapped replaced framework window', identifier, name)
        return replacements[identifier]
    if not legacy and name.startswith('JPEGsnoop.'):
        assert name == replacements.get(identifier), ('unexpected native owner class', identifier, name)
    return name


def contract(state, legacy):
    # Framework owner class names change by design. Every other observed
    # property, child order, text, position, font, selection and flag remains.
    value = json.loads(json.dumps(state))
    for row in [value['window'], *value['children']]: row['class'] = class_kind(row, legacy)
    return value


def is_shell_dialog(state):
    return state['window']['class'] == '#32770' and any(row['class'] == 'SHELLDLL_DefView' for row in state['children'])


def dynamic_composite_pair(out, mode, name, reports, captures):
    # The historical same-window observer has no dynamic owner backdrop.
    # An external desktop adapter must explicitly declare its separate policy.
    return None


def shell_controls(out):
    evidence = {'preparatory_pairs': list(SHELL_PREPARATIONS), 'hot_pairs': list(SHELL_CONTROLS),
                'original': {'same_input_pairs': 0, 'complete_hwnd_order_exact': True},
                'native': {'same_input_pairs': 0, 'complete_hwnd_order_exact': True}}
    for variant in ('original', 'native'):
        runs = [json.loads((out / variant / mode / 'report.json').read_text()) for mode in SHELL_CONTROLS]
        assert all(report['status'] == 'OBSERVED' for report in runs)
        assert set(runs[0]['states']) == set(runs[1]['states'])
        for name, first in runs[0]['states'].items():
            second = runs[1]['states'][name]
            if not is_shell_dialog(first['state']): continue
            a = (out / variant / 'shell-control-a' / first['samples'][0]['file']).read_bytes()
            b = (out / variant / 'shell-control-b' / second['samples'][0]['file']).read_bytes()
            assert a == b, ('fixed same-input Shell A/A pixels differ', variant, name)
            assert contract(first['state'], variant == 'original') == contract(second['state'], variant == 'original'), (
                'fixed same-input Shell A/A complete HWND or tab-order contract differs', variant, name)
            evidence[variant]['same_input_pairs'] += 1
    save(out / 'shell-control.json', evidence)
    return evidence


def verify_build(out, arch):
    from P121UiResourceBaseline import pe_resources
    evidence = json.loads((out / 'build.json').read_text())
    assert evidence['original_commit'] == PIN
    assert evidence['support'] == {name: info(ROOT / name) for name in SUPPORT}
    current = subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True).strip()
    assert evidence['candidate_commit'] == current, ('candidate checkout differs', evidence['candidate_commit'], current)
    origins = json.loads((ROOT / 'source/native_ui/ResourceOrigins.json').read_text())
    resources = {(row['type'], row['id'], row['language']): {'bytes': row['bytes'], 'sha256': row['sha256']}
                 for row in origins['resources']}
    for mode, commit in [('original', PIN), ('native', current)]:
        folder = out / 'build' / mode
        archive = subprocess.check_output(['git', '-C', str(ROOT), 'archive', commit])
        with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
            expected = {member.name: digest(stream.extractfile(member).read())
                        for member in stream.getmembers() if member.isfile()}
        manifest = json.loads((folder / 'source-manifest.json').read_text())
        assert manifest == expected and info(folder / 'source-manifest.json') == evidence[mode]['manifest']
        observer = json.loads((folder / 'observer.json').read_text())
        assert observer == evidence[mode]['observer']
        assert info(folder / 'observed-source.tar') == evidence[mode]['source_archive']
        with tarfile.open(folder / 'observed-source.tar') as source_archive:
            actual = {}
            for member in source_archive.getmembers():
                assert member.isfile() and member.name not in actual
                raw = source_archive.extractfile(member).read()
                if member.name == observer['file']:
                    assert digest(raw) == observer['after']
                    raw = raw.replace(observer['include'].encode(), b'', 1).replace(observer['initialization'].encode(), b'', 1)
                actual[member.name] = digest(raw)
            assert actual == manifest
        executable = folder / ('product/JPEGsnoop.exe' if mode == 'original' else 'cmake/product/JPEGsnoop.exe')
        raw = executable.read_bytes()
        assert digest(raw) == evidence[mode]['exe'] and raw[:2] == b'MZ'
        pe = struct.unpack_from('<I', raw, 60)[0]
        assert struct.unpack_from('<H', raw, pe + 4)[0] == {'x64': 0x8664, 'ARM64': 0xaa64}[arch]
        if mode == 'native':
            actual = {tuple(keys): digest(value) for keys, value, codepage in pe_resources(raw) if keys[0] not in (16, 24)}
            assert actual == resources
    assert info(out / 'build/NativeUiDesktopRunner.exe') == evidence['desktop_runner']
    assert info(out / 'build/P44FileDropSource.exe') == evidence['file_drop_source']
    for phase in PHASES: verify_desktop(out / ('desktop-' + phase + '.jsonl'))
    return evidence


def verify_desktop(path):
    desktop = {}
    for line in path.read_text().splitlines():
        row = json.loads(line)
        assert len(row) == 1 and not set(row) & set(desktop)
        desktop.update(row)
    assert desktop['input_active'] == desktop['created'] and desktop['input_restored'] == desktop['input_before']
    assert desktop['station'] == 'WinSta0' and int(desktop['session']) > 0 and int(desktop['station_flags']) & 1
    assert all(desktop[key] == '0' for key in ('observer_exit', 'cleanup_error', 'owned_processes_remaining'))
    assert desktop['kill_owned_descendants_on_close'] == '1'
    return desktop


shell_icon_exception = None  # Historical P44 comparator remains exact by default.


def compare(out, arch):
    from PIL import Image
    build_evidence = verify_build(out, arch)
    differences, counts = [], {'scenarios': 0, 'states': 0, 'complete_pixel_pairs': 0,
                               'dynamic_composite_pairs': 0}
    dynamic_composites = []
    accepted_shell_icons = []
    environments = [json.loads((out / ('environment-' + phase + '.json')).read_text()) for phase in PHASES]
    assert all(value['arch'] == arch and value['caret_restored'] and not value['failures'] for value in environments)
    assert all(value['caret_set_succeeded'] and value['caret_requested'] == value['caret_during'] == CARET_INTERVAL
               and value['cursor_restored'] for value in environments)
    assert [name for value in environments for name in value['modes']] == list(MODES)
    assert len({value['expected_dpi'] for value in environments}) == 1
    assert all(value['fixtures'] == environments[0]['fixtures'] for value in environments)
    shell_evidence = shell_controls(out)
    cold_differences = []
    for mode in MODES:
        reports = [json.loads((out / variant / mode / 'report.json').read_text()) for variant in ('original', 'native')]
        left, right = reports
        assert all(report['status'] == 'OBSERVED' and report['schema'] == SCHEMA and report['scope'] == SCOPE
                   and report['mode'] == mode and report['profile_restored'] and report['default_directory_restored'] for report in reports)
        for variant, report in zip(('original', 'native'), reports):
            assert report['exe'] == build_evidence[variant]['exe']
            assert report['exit_code'] == (2 if mode == 'first-run-decline' else 0)
            for name, attempts in report.get('common_dialog_readiness', {}).items():
                assert len(attempts) >= 3
                records = []
                for sample in attempts:
                    relative = PurePosixPath(sample['file'])
                    assert not relative.is_absolute() and '..' not in relative.parts
                    raw = (out / variant / mode / relative).read_bytes()
                    read_capture(raw)
                    assert digest(raw) == sample['raw']
                    records.append((sample['before'], raw, sample['after']))
                assert records[-3] == records[-2] == records[-1]
                assert records[-1][0] == records[-1][2]
        assert set(left['states']) == set(right['states'])
        for key in ('exit_code', 'inputs', 'actual_dpi_required', 'profile_before', 'profile_after', 'outputs',
                    'database_before', 'database_after', 'application_results'):
            if left[key] != right[key]: differences.append({'mode': mode, 'property': key, 'original': left[key], 'native': right[key]})
        for name, first in left['states'].items():
            second = right['states'][name]
            is_cold_shell = mode in SHELL_PREPARATIONS and is_shell_dialog(first['state']) and is_shell_dialog(second['state'])
            state_differences = cold_differences if is_cold_shell else differences
            if contract(first['state'], True) != contract(second['state'], False):
                state_differences.append({'mode': mode, 'state': name, 'property': 'complete-control-state'})
            captures = []
            for index, (variant, record) in enumerate(zip(('original', 'native'), (first, second))):
                folder = out / variant / mode
                assert len(record['samples']) == 3
                raw_images = []
                for sample in record['samples']:
                    relative = PurePosixPath(sample['file'])
                    assert not relative.is_absolute() and '..' not in relative.parts
                    raw = (folder / relative).read_bytes()
                    width, height, _ = read_capture(raw)
                    assert digest(raw) == sample['raw']
                    assert sample['before'] == sample['after'] == record['state']
                    raw_images.append(raw)
                assert raw_images[0] == raw_images[1] == raw_images[2]
                with Image.open(folder / (name + '.png')) as image:
                    assert image.mode == 'RGB' and image.size == (width, height) and image.tobytes() == raw_images[0][20:]
                captures.append(raw_images[0])
            composite = dynamic_composite_pair(out, mode, name, reports, captures)
            if composite is not None:
                assert not is_cold_shell
                dynamic_composites.append(composite)
            elif captures[0] != captures[1]:
                approved = None
                if not is_cold_shell and shell_icon_exception is not None:
                    approved = shell_icon_exception(arch, environments[0]['expected_dpi'], 'primary', mode, name,
                        captures[0], captures[1], contract(first['state'], True) == contract(second['state'], False),
                        is_shell_dialog(first['state']) and is_shell_dialog(second['state']))
                if approved is not None:
                    accepted_shell_icons.append(approved)
                else:
                    state_differences.append({'mode': mode, 'state': name, 'property': 'complete-RGB',
                                        'original': digest(captures[0]), 'native': digest(captures[1])})
            if not is_cold_shell:
                counts['states'] += 1
                counts['dynamic_composite_pairs' if composite is not None else 'complete_pixel_pairs'] += 1
        for name, expected in left['outputs'].items():
            a = out / 'original' / mode / 'outputs' / name
            b = out / 'native' / mode / 'outputs' / name
            assert info(a) == expected and info(b) == right['outputs'][name]
            if a.read_bytes() != b.read_bytes(): differences.append({'mode': mode, 'property': 'exact-output', 'file': name})
        if mode == 'document':
            from P44ProductRoutes import verify_document_routes
            for variant, report in zip(('original', 'native'), reports):
                directory = out / variant / mode / 'outputs'
                verify_document_routes(directory.parent, report)
                assert report['outputs']['exported.jpg']['sha256'] == JPEG_SHA
                assert report['outputs']['exported-rgb8.tif']['sha256'] == TIFF_SHA
                with Image.open(directory / 'exported-rgb8.tif') as image:
                    image.load()
                    assert image.size == (64, 48) and image.format == 'TIFF'
        elif mode in BATCH_DROP_MODES:
            from P44ProductBatchDrop import verify_batch_drop
            batches = [verify_batch_drop(out / variant / mode, report, build_evidence['file_drop_source'])
                       for variant, report in zip(('original', 'native'), reports)]
            for key in ('fixture', 'workers', 'stop_requested', 'input_directory', 'title_before', 'final_status',
                        'dropped_document', 'dropped_document_after', 'database_before', 'database_after'):
                if batches[0][key] != batches[1][key]:
                    differences.append({'mode': mode, 'property': 'active-drop-' + key})
            if mode == 'batch-drop-complete' and batches[0]['preserved_output_files'] != batches[1]['preserved_output_files']:
                differences.append({'mode': mode, 'property': 'active-drop-complete-exact-output-filenames-and-bytes'})
        elif mode in EDITING_MODES:
            from P44ProductEditing import verify_editing
            for variant, report in zip(('original', 'native'), reports):
                verify_editing(out / variant / mode, report, build_evidence['file_drop_source'])
        elif mode.startswith('batch-'):
            from P44ProductBatch import verify_batch
            batches = [verify_batch(out / variant / mode, report) for variant, report in zip(('original', 'native'), reports)]
            for key in ('fixture', 'workers', 'stop_requested', 'input_directory', 'title_before', 'final_status'):
                if batches[0][key] != batches[1][key]:
                    differences.append({'mode': mode, 'property': 'batch-' + key,
                                        'original': batches[0][key], 'native': batches[1][key]})
            if mode == 'batch-complete':
                if batches[0]['outputs'] != batches[1]['outputs']:
                    differences.append({'mode': mode, 'property': 'exact-completed-batch-output-manifest'})
                for kind in ('logs', 'recovered'):
                    original = out / 'original' / mode / 'batch' / kind
                    native = out / 'native' / mode / 'batch' / kind
                    for path in original.rglob('*'):
                        if path.is_file():
                            relative = path.relative_to(original)
                            if not (native / relative).is_file() or path.read_bytes() != (native / relative).read_bytes():
                                differences.append({'mode': mode, 'property': 'exact-completed-batch-file', 'file': str(relative)})
        counts['scenarios'] += 1
    report = {'schema': SCHEMA, 'scope': SCOPE, 'arch': arch, 'actual_dpi': environments[0]['expected_dpi'],
              'status': 'FAIL' if differences else 'PASS',
              'comparison': ('EXACT_STATIC_DESKTOP_RGB_AND_DYNAMIC_BATCH_COMPOSITES' if dynamic_composites
                             else 'EXACT_FULL_RGB_AND_APPLICATION_OBSERVATIONS'),
              'counts': counts, 'differences': differences, 'dynamic_composites': dynamic_composites,
              'shell_fixed_controls': shell_evidence, 'shell_preparatory_diagnostic_differences': cold_differences,
              'batch_dynamic_scope': (
                  'All whole-desktop samples and literal logs retained. Deterministic desktops compare exactly; '
                  'the four declared dynamic composites require stable triples, exact foreground/static owner '
                  'controls and complete batch/output validation. No cross-process foreground-pixel parity is '
                  'claimed for those four composites.' if dynamic_composites else
                  'Whole live frames and logs retained; actual scheduling, timings and Stop subset independently validated against real outputs. Static dialogs and completed deterministic output bytes compare exactly.')}
    if shell_icon_exception is not None:
        report['owner_accepted_shell_icon_differences'] = accepted_shell_icons
        if accepted_shell_icons:
            report['comparison'] = 'STATIC_RGB_WITH_OWNER_SHELL_DISPOSITION_AND_DYNAMIC_BATCH_COMPOSITES'
    save(out / 'comparison.json', report)
    assert not differences, ('actual application parity', len(differences), str(out / 'comparison.json'))
    return report


def native(out, arch, expected_dpi):
    assert os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    out = out.resolve()
    assert not out.exists(), 'exclusive artifact directory'
    out.mkdir(parents=True)
    executables, runner = build(out, arch)
    for phase in PHASES:
        desktop = out / ('desktop-' + phase + '.jsonl')
        run([runner, desktop, '600', '--', sys.executable, Path(__file__).resolve(),
             '--observe-pair', executables['original'], executables['native'], '--out', out,
             '--arch', arch, '--expected-dpi', str(expected_dpi), '--phase', phase],
            out / ('observe-' + phase + '.log'), 630)
        verify_desktop(desktop)
    return compare(out, arch)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native', choices=['x64', 'ARM64'])
    parser.add_argument('--observe-pair', nargs=2, type=Path)
    parser.add_argument('--phase', choices=list(PHASES))
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--arch', choices=['x64', 'ARM64'])
    parser.add_argument('--expected-dpi', type=int, choices=[96, 120, 144, 192], default=96)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.native:
        assert args.out
        result = native(args.out, args.native, args.expected_dpi)
    elif args.observe_pair:
        assert args.out and args.arch and args.phase
        observe_pair(*args.observe_pair, args.out, args.arch, args.expected_dpi, args.phase)
        result = {'status': 'OBSERVED'}
    elif args.verify:
        assert args.arch
        result = compare(args.verify.resolve(), args.arch)
    else: parser.error('choose --native, --observe-pair, or --verify')
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == '__main__': main()
