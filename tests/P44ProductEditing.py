#!/usr/bin/env python3
"""Actual Replace, document prompts, failed admission and external file drops.

The report becomes dirty only through the application's real Replace dialog.
File drag uses a separate ordinary OLE source and physical pointer input. No
observer mutator, remote allocation or direct document callback is used.
"""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re
import shutil
import subprocess
import time

MODES = ('edit-new', 'edit-open', 'edit-close', 'edit-save-as', 'file-drop', 'failed-open', 'edit-modeless-owner')
EXPECTED_DOCUMENT_STATES = {
    'edit-new': ('new-dirty', 'new-cancel-preserved', 'new-yes-completed',
                 'new-no-loaded-a', 'new-no-dirty', 'new-no-completed'),
    'edit-open': ('open-dirty', 'open-filename-cancel-preserved', 'already-open-dirty-preserved',
                  'open-save-cancel-preserved', 'open-no-completed-b', 'open-b-dirty', 'open-yes-completed-a'),
    'edit-close': ('close-dirty', 'close-cancel-preserved'),
    'edit-save-as': ('save-as-untitled', 'untitled-dqt-report', 'save-as-dirty',
                     'save-as-cancel-preserved', 'save-as-new-completed'),
    'file-drop': ('drop-a-dirty', 'drop-dirty-opens-b-without-save-prompt', 'drop-b-dirty',
                  'drop-already-open-reprocesses-b', 'drop-multiple-opens-first-only', 'drop-file-menu-recent-order'),
    'failed-open': ('shortcut-recent-before-open', 'shortcut-resolved-target',
                    'shortcut-recent-after-open', 'shortcut-restored-a') + tuple(
        label + suffix for label in ('missing', 'sharing') for suffix in (
        '-loaded-owned-admission-source', '-restored-a', '-dirty-a', '-recent-before-failure',
        '-mru-cancel-preserved', '-recent-after-cancel', '-old-document-preserved', '-recent-after-failure',
        '-cancel-still-preserved', '-recovered-new')),
    'edit-modeless-owner': ('modeless-dirty', 'modeless-cancel-retained-document', 'modeless-final-new'),
}
EXPECTED_QUESTION_ANSWERS = {
    'edit-new': {'new-cancel-question': 2, 'new-yes-question': 6, 'new-no-question': 7},
    'edit-open': {'open-cancel-save-question': 2, 'open-no-save-question': 7, 'open-yes-save-question': 6},
    'edit-close': {'close-cancel-question': 2, 'close-yes-question': 6},
    'edit-save-as': {'save-as-cancel-question': 6, 'save-as-accept-question': 6},
    'file-drop': {},
    'failed-open': {label + suffix: answer for label in ('missing', 'sharing') for suffix, answer in (
        ('-mru-cancel-question', 2), ('-failed-open-save-question', 7),
        ('-recovery-cancel-question', 2), ('-recovery-yes-question', 6))},
    # The direct Find-owner modal has its separate existing route/owner checks.
    'edit-modeless-owner': {'modeless-cleanup-new-question': 7},
}


def digest(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def create_shell_link(link, target):
    """Create only this owned fixture through the documented Shell COM API.

    https://learn.microsoft.com/en-us/windows/win32/shell/links
    IShellLinkW::SetPath/GetPath and IPersistFile::Save run in this controller,
    before either application is launched. They do not open the document.
    """
    from uuid import UUID
    assert link.is_absolute() and target.is_absolute() and target.is_file() and not link.exists()
    assert len(str(link)) < 260 and len(str(target)) < 260

    class Guid(C.Structure):
        _fields_ = [('data1', C.c_uint32), ('data2', C.c_uint16), ('data3', C.c_uint16),
                    ('data4', C.c_ubyte * 8)]

    def guid(value): return Guid.from_buffer_copy(UUID(value).bytes_le)
    def method(pointer, index, result, *parameters):
        assert pointer
        table = C.cast(pointer, C.POINTER(C.POINTER(C.c_void_p))).contents
        return C.WINFUNCTYPE(result, C.c_void_p, *parameters)(table[index])

    assert C.sizeof(Guid) == 16
    shell_class = guid('00021401-0000-0000-c000-000000000046')
    shell_interface = guid('000214f9-0000-0000-c000-000000000046')
    persist_interface = guid('0000010b-0000-0000-c000-000000000046')
    ole = C.WinDLL('ole32', use_last_error=True)
    ole.CoInitializeEx.argtypes, ole.CoInitializeEx.restype = [C.c_void_p, W.DWORD], C.c_int32
    ole.CoUninitialize.argtypes, ole.CoUninitialize.restype = [], None
    ole.CoCreateInstance.argtypes = [C.POINTER(Guid), C.c_void_p, W.DWORD,
                                     C.POINTER(Guid), C.POINTER(C.c_void_p)]
    ole.CoCreateInstance.restype = C.c_int32
    initialized = ole.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED.
    assert initialized in (0, 1), ('owned Shell-link COM initialization', initialized)
    shell, persist = C.c_void_p(), C.c_void_p()
    results = {'initialize': initialized}
    try:
        results['create'] = ole.CoCreateInstance(C.byref(shell_class), None, 1,
                                                C.byref(shell_interface), C.byref(shell))
        assert results['create'] == 0 and shell
        results['set_path'] = method(shell, 20, C.c_int32, W.LPCWSTR)(shell, str(target))
        assert results['set_path'] == 0
        resolved = C.create_unicode_buffer(260)
        results['get_path'] = method(shell, 3, C.c_int32, W.LPWSTR, C.c_int, C.c_void_p, W.DWORD)(
            shell, resolved, len(resolved), None, 0)
        assert results['get_path'] == 0 and PureWindowsPath(resolved.value) == PureWindowsPath(str(target))
        results['persist'] = method(shell, 0, C.c_int32, C.POINTER(Guid), C.POINTER(C.c_void_p))(
            shell, C.byref(persist_interface), C.byref(persist))
        assert results['persist'] == 0 and persist
        results['save'] = method(persist, 6, C.c_int32, W.LPCWSTR, W.BOOL)(persist, str(link), True)
        assert results['save'] == 0 and link.is_file()
    finally:
        if persist: method(persist, 2, W.ULONG)(persist)
        if shell: method(shell, 2, W.ULONG)(shell)
        ole.CoUninitialize()
    return results


def prepare_shortcut_fixture(work):
    """One immutable shortcut shared by the original/native MRU observations."""
    folder = work / 'shortcut-fixture'
    folder.mkdir()
    target, link = folder / 'shortcut-target.jpg', folder / 'owned-image-shortcut.lnk'
    target.write_bytes((work / 'inputs/p44-fixture.jpg').read_bytes())
    results = create_shell_link(link, target)
    manifest = {'method': 'IShellLinkW SetPath/GetPath and IPersistFile Save', 'hresults': results,
                'target': {'path': str(target), 'raw': digest(target.read_bytes()), 'mtime_ns': target.stat().st_mtime_ns},
                'shortcut': {'path': str(link), 'raw': digest(link.read_bytes()), 'mtime_ns': link.stat().st_mtime_ns}}
    (folder / 'creation.json').write_text(json.dumps(manifest, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')
    return manifest


def retain_shortcut_fixture(work, evidence):
    source = work / 'shortcut-fixture'
    manifest = json.loads((source / 'creation.json').read_text(encoding='utf-8'))
    assert {path.name for path in source.iterdir()} == {'creation.json', 'shortcut-target.jpg', 'owned-image-shortcut.lnk'}
    for key, name in (('target', 'shortcut-target.jpg'), ('shortcut', 'owned-image-shortcut.lnk')):
        path = source / name
        assert manifest[key] == {'path': str(path), 'raw': digest(path.read_bytes()), 'mtime_ns': path.stat().st_mtime_ns}
    evidence.mkdir()
    for path in source.iterdir(): shutil.copyfile(path, evidence / path.name)
    return manifest


def physical_file_drop(p, frame, log, paths, helper, name):
    """Drag an actual CF_HDROP object from an external source to this log."""
    g = p.g
    assert paths and len(paths) <= 3 and all(path.is_absolute() and path.is_file() for path in paths)
    evidence = p.folder / (name + '-drop.json')
    assert not evidence.exists()
    event = {'files': [str(path) for path in paths], 'inputs_before': [digest(path.read_bytes()) for path in paths],
             'helper': digest(helper.read_bytes()), 'evidence': evidence.name}
    process, down = None, False

    def buttons(flags):
        events = (g.INPUT * len(flags))()
        for index, flag in enumerate(flags):
            events[index].type = 0
            events[index].payload.mouse = g.MOUSEINPUT(0, 0, 0, flag, 0, 0)
        assert g.sendinput(len(events), events, C.sizeof(g.INPUT)) == len(events), 'physical file-drag input'

    try:
        with (p.folder / (name + '-drop.stdout.log')).open('wb') as stdout, \
             (p.folder / (name + '-drop.stderr.log')).open('wb') as stderr:
            process = subprocess.Popen([str(helper), str(evidence), str(log), str(p.process.pid), *map(str, paths)],
                                       stdout=stdout, stderr=stderr)

            def source_window():
                assert process.poll() is None, ('file-drag source exited', process.returncode)
                return next((window for window in g.owned(process.pid) if g.visible(window)
                             and g.txt(g.klass, window) == 'P44.Owned.FileDrop.Source'), None)

            ready_by = time.monotonic() + 15
            source = g.wait(source_window, 'ordinary external file-drag source', 15)
            event['source_window'] = {'class': g.txt(g.klass, source), 'title': g.txt(g.title, source)}
            g.activate(source, event)
            client = g.coords(g.client, source)
            point = W.POINT((client[2] - client[0]) // 2, (client[3] - client[1]) // 2)
            convert = g.api(g.U, 'ClientToScreen', W.BOOL, W.HWND, C.POINTER(W.POINT))
            assert convert(source, C.byref(point))
            start = (point.x, point.y)
            rectangle = g.coords(g.rect, log)
            target = ((rectangle[0] + rectangle[2]) // 2, (rectangle[1] + rectangle[3]) // 2)
            assert g.setcursor(*start) and g.window_at(W.POINT(*start)) == source
            prop = g.api(g.U, 'GetPropW', W.HANDLE, W.HWND, W.LPCWSTR)
            while prop(source, 'P44.SourcePositioned') != source:
                assert process.poll() is None and time.monotonic() < ready_by, 'drag source did not process pointer'
                time.sleep(.005)
            assert time.monotonic() < ready_by and g.window_at(W.POINT(*start)) == source
            assert not prop(source, 'P44.ButtonDown')
            event['source_positioned'] = True
            buttons((2,)); down = True
            # The source begins DoDragDrop only upon its real WM_LBUTTONDOWN.
            # A fixed physical path and held-button interval produce one drag.
            time.sleep(.2)
            assert prop(source, 'P44.ButtonDown') == source, 'source did not accept the physical press'
            event['press_acknowledged'] = True
            for fraction in (.25, .5, .75, 1):
                assert g.setcursor(round(start[0] + (target[0] - start[0]) * fraction),
                                   round(start[1] + (target[1] - start[1]) * fraction))
                time.sleep(.1)
            under = g.window_at(W.POINT(*target))
            assert under == log, ('physical file drop must end over the declared log', under, log)
            buttons((4,)); down = False
            event['exit_code'] = process.wait(timeout=20)
            assert event['exit_code'] == 0, ('ordinary OLE source rejected or failed drop', event)
        observed = json.loads(evidence.read_text())
        assert observed['method'] == 'physical OLE CF_HDROP'
        assert observed['source_positioned'] is True
        assert observed['target_pid'] == p.process.pid and observed['target_hwnd'] == log
        assert observed['button_down_received'] and observed['release_on_owned_target']
        assert observed['query_continue_calls'] > 0 and observed['hresult'] == 0x40100 and observed['effect'] == 1
        assert observed['files'] == event['files'] and observed['release_point'] == list(target)
        event['raw'] = digest(evidence.read_bytes())
        event['inputs_after'] = [digest(path.read_bytes()) for path in paths]
        assert event['inputs_before'] == event['inputs_after']
        assert not (p.folder / (name + '-drop.stdout.log')).read_bytes()
        assert not (p.folder / (name + '-drop.stderr.log')).read_bytes()
        g.activate(frame, event)
    finally:
        if down: buttons((4,))
        assert g.setcursor(0, 0)
        if process is not None and process.poll() is None: process.kill(); process.wait(timeout=10)
        p.report.setdefault('physical_file_drops', {})[name] = event
    return event


class Editing:
    def __init__(self, p, frame, work, ids, helper):
        self.p, self.g, self.frame, self.work, self.ids, self.helper = p, p.g, frame, work, ids, helper
        self.a = work / 'inputs/p44-fixture.jpg'
        self.b = work / 'inputs/p44-concatenated.jpg'
        self.log = next(window for window in self.g.collect(self.g.enumchild, frame)
                        if self.g.txt(self.g.klass, window) == 'RICHEDIT50W')
        self.observations = p.report['application_results']['document_contracts'] = {}

    def text(self): return self.p.text(self.log)
    def modified(self): return bool(self.g.message(self.log, 0xb8))

    def mark(self, name, *, modified, text=None):
        assert self.g.enabled(self.frame) and not self.p.dialog('JPEGsnoop'), name
        if text is not None: assert self.text() == text, ('actual report text', name)
        assert self.modified() == modified, ('actual inherited modified flag', name, modified)
        self.p.capture(self.frame, name)
        assert self.modified() == modified, ('modified flag changed during capture', name)
        observed = self.text().encode('utf-8')
        path = self.p.folder / (name + '.utf8')
        path.write_bytes(observed)
        self.observations[name] = {'title': self.g.txt(self.g.title, self.frame), 'modified': self.modified(),
                                   'text_file': path.name, 'text': digest(observed)}
        return self.text()

    def loaded(self, path, name):
        self.g.wait(lambda: self.g.enabled(self.frame) and str(path) in self.text()
                    and 'Marker: EOI' in self.text() and not self.modified(), 'actual document analysis ' + name, 40)
        return self.mark(name, modified=False)

    def open(self, path, name):
        self.p.choose(self.frame, 'Open Image / Video file', path, name + '-filename', 0xe101)
        return self.loaded(path, name)

    def replace(self, name, find='JPEGsnoop', replacement='P44 Edited'):
        original = self.text()
        expected, count = re.subn(re.escape(find), replacement, original, flags=re.I)
        assert count > 0 and expected != original
        self.p.command(self.frame, 0xe129)
        window = self.p.opened('Replace')
        self.p.set_text(window, 1152, find)
        self.p.set_text(window, 1153, replacement)
        for identifier in (1040, 1041):
            control = self.g.getdlgitem(window, identifier)
            if control and self.g.message(control, 0xf0): self.p.toggle(window, identifier)
        self.p.capture(window, name + '-replace-configured')
        self.p.press(window, 1025)
        self.g.wait(lambda: self.text() == expected and self.modified(), 'actual Replace All report mutation', 20)
        self.p.press(window, 2)
        self.p.closed('Replace', self.frame)
        return self.mark(name, modified=True, text=expected)

    def modal(self, text, name, buttons):
        def actual():
            window = self.p.dialog('JPEGsnoop')
            if window:
                values = [self.p.text(child) for child in self.g.collect(self.g.enumchild, window)
                          if self.g.txt(self.g.klass, child).lower() == 'static' and self.p.text(child)]
                if values == [text]: return window
            return None
        window = self.g.wait(actual, 'actual message: ' + text, 30)
        assert not self.g.enabled(self.frame)
        observed_buttons = [self.g.controlid(child) for child in self.g.collect(self.g.enumchild, window)
                            if self.g.txt(self.g.klass, child).lower() == 'button' and self.g.visible(child)]
        assert sorted(observed_buttons) == sorted(buttons)
        self.p.capture(window, name)
        return window

    def question(self, name, answer):
        title = self.g.txt(self.g.title, self.frame)
        assert title.endswith(' - JPEGsnoop')
        window = self.modal('Save changes to ' + title[:-len(' - JPEGsnoop')] + '?', name, (6, 7, 2))
        transition = {'hwnd': window, 'answer': answer, 'is_window': bool(self.g.iswindow(window))}
        self.p.report.setdefault('question_dismissals', {})[name] = transition
        assert transition['is_window']
        self.p.press(window, answer)
        # WM_COMMAND is posted asynchronously. Finish this exact question's
        # lifetime before inspecting the next modal; its caption is also
        # JPEGsnoop, so waiting for the shared caption would wait on the next
        # prompt instead. Keep all subsequent text/button/capture checks.
        def dismissed():
            transition['is_window'] = bool(self.g.iswindow(window))
            if transition['is_window']: self.p.alive()
            return not transition['is_window']
        self.g.wait(dismissed, 'save-question HWND destroyed: ' + name, 30)

    def protected(self, name):
        # The actual hosted MessageBox MB_OK surface has an OK-labelled
        # control with ID 2, as retained in both qualified product lanes.
        window = self.modal('NOTE: Attempt to overwrite source file prevented', name, (2,))
        self.p.press(window, 2)

    def new_finished(self, name):
        self.g.wait(lambda: self.g.enabled(self.frame) and not self.text()
                    and self.g.txt(self.g.title, self.frame) == 'Untitled - JPEGsnoop', name, 30)
        self.mark(name, modified=False, text='')

    def drop(self, paths, name):
        physical_file_drop(self.p, self.frame, self.log, paths, self.helper, name)
        return self.loaded(paths[0], name)

    def mru(self, name):
        self.g.activate(self.frame, {})
        self.g.keyboard(self.frame, [(0x12, 0, 0), (0x46, 0, 0), (0x46, 0, 2), (0x12, 0, 2)])
        self.g.wait(lambda: any(self.g.visible(window) and self.g.txt(self.g.klass, window) == '#32768'
                               for window in self.g.owned(self.p.process.pid)), 'actual File popup', 10)
        rows = self.g.menurows(self.g.menu(self.frame))
        recent = [row for row in self.g.flatten(rows) if row.get('id') is not None and 0xe110 <= row['id'] <= 0xe11f]
        self.g.keyboard(self.frame, [(0x1b, 0, 0), (0x1b, 0, 2)])
        self.g.wait(lambda: not any(self.g.visible(window) and self.g.txt(self.g.klass, window) == '#32768'
                                   for window in self.g.owned(self.p.process.pid)), 'File popup dismissed', 10)
        self.p.report['application_results'].setdefault('mru_menus', {})[name] = recent
        self.mark(name, modified=self.modified())
        return recent


def editing_scenario(p, frame, work, ids, mode, helper):
    e, g = Editing(p, frame, work, ids, helper), p.g
    a_before, b_before = e.a.read_bytes(), e.b.read_bytes()
    e.open(e.a, 'editing-loaded-a')
    closed = False
    if mode == 'edit-new':
        dirty = e.replace('new-dirty')
        p.command(frame, 0xe100); e.question('new-cancel-question', 2)
        p.closed('JPEGsnoop', frame); e.mark('new-cancel-preserved', modified=True, text=dirty)
        p.command(frame, 0xe100); e.question('new-yes-question', 6)
        e.protected('new-yes-protected-source'); e.new_finished('new-yes-completed')
        e.open(e.a, 'new-no-loaded-a'); e.replace('new-no-dirty')
        p.command(frame, 0xe100); e.question('new-no-question', 7); e.new_finished('new-no-completed')
    elif mode == 'edit-open':
        dirty = e.replace('open-dirty')
        p.choose(frame, 'Open Image / Video file', None, 'open-filename-cancel', 0xe101, cancel=True)
        e.mark('open-filename-cancel-preserved', modified=True, text=dirty)
        p.choose(frame, 'Open Image / Video file', e.a, 'already-open-filename', 0xe101)
        g.wait(lambda: g.enabled(frame), 'already-open file returned without a save question', 30)
        e.mark('already-open-dirty-preserved', modified=True, text=dirty)
        p.choose(frame, 'Open Image / Video file', e.b, 'open-cancel-new-filename', 0xe101)
        e.question('open-cancel-save-question', 2); p.closed('JPEGsnoop', frame)
        e.mark('open-save-cancel-preserved', modified=True, text=dirty)
        p.choose(frame, 'Open Image / Video file', e.b, 'open-no-new-filename', 0xe101)
        e.question('open-no-save-question', 7); e.loaded(e.b, 'open-no-completed-b')
        e.replace('open-b-dirty')
        p.choose(frame, 'Open Image / Video file', e.a, 'open-yes-new-filename', 0xe101)
        e.question('open-yes-save-question', 6); e.protected('open-yes-protected-source')
        e.loaded(e.a, 'open-yes-completed-a')
    elif mode == 'edit-close':
        dirty = e.replace('close-dirty')
        assert g.post(frame, 0x10, 0, 0)
        e.question('close-cancel-question', 2); p.closed('JPEGsnoop', frame)
        e.mark('close-cancel-preserved', modified=True, text=dirty)
        assert g.post(frame, 0x10, 0, 0)
        e.question('close-yes-question', 6); e.protected('close-yes-protected-source')
        assert p.process.wait(timeout=30) == 0
        closed = True
    elif mode == 'edit-save-as':
        p.command(frame, 0xe100); e.new_finished('save-as-untitled')
        p.choose(frame, 'Open Executable file for Search', e.a, 'untitled-dqt-source', ids['ID_TOOLS_SEARCHEXECUTABLEFORDQT'])
        g.wait(lambda: '  Done Search' in e.text(), 'actual unbound DQT report', 30)
        e.mark('untitled-dqt-report', modified=False)
        dirty = e.replace('save-as-dirty', 'Searching Executable', 'P44 Edited Search')
        p.command(frame, 0xe100); e.question('save-as-cancel-question', 6)
        p.choose(frame, 'Save As', None, 'save-as-filename-cancel', cancel=True)
        e.mark('save-as-cancel-preserved', modified=True, text=dirty)
        p.command(frame, 0xe100); e.question('save-as-accept-question', 6)
        output = work / 'outputs/edited-document.jpg'
        p.choose(frame, 'Save As', output, 'save-as-rtf-output')
        e.new_finished('save-as-new-completed')
        raw = output.read_bytes()
        assert raw.startswith(b'{\\rtf1') and b'P44 Edited Search' in raw
        p.report['application_results']['inherited_rtf_save'] = digest(raw)
    elif mode == 'file-drop':
        e.replace('drop-a-dirty'); e.drop([e.b], 'drop-dirty-opens-b-without-save-prompt')
        e.replace('drop-b-dirty'); e.drop([e.b], 'drop-already-open-reprocesses-b')
        e.drop([e.a, e.b], 'drop-multiple-opens-first-only')
        e.mru('drop-file-menu-recent-order')
    elif mode == 'failed-open':
        shortcut = p.report['application_results']['shortcut_fixture']
        link, target = Path(shortcut['shortcut']['path']), Path(shortcut['target']['path'])
        recent = e.mru('shortcut-recent-before-open')
        matches = [row for row in recent if link.stem in row['text']]
        assert len(matches) == 1 and matches[0]['id'] == 0xe111, recent
        p.command(frame, matches[0]['id'])
        e.loaded(target, 'shortcut-resolved-target')
        after = e.mru('shortcut-recent-after-open')
        assert [row['id'] for row in after] == [0xe110, 0xe111, 0xe112]
        assert all(path.stem in row['text'] for path, row in zip((target, e.a, link), after)), after
        e.open(e.a, 'shortcut-restored-a')
        folder = work / 'admission-fixtures'
        folder.mkdir(exist_ok=True)
        missing, locked = folder / 'missing-previous.jpg', folder / 'locked-previous.jpg'
        assert not missing.exists() and not locked.exists()
        try:
            for path, label in ((missing, 'missing'), (locked, 'sharing')):
                path.write_bytes(a_before)
                e.drop([path], label + '-loaded-owned-admission-source')
                e.open(e.a, label + '-restored-a')
                dirty = e.replace(label + '-dirty-a')
                recent = e.mru(label + '-recent-before-failure')
                matches = [row for row in recent if path.stem in row['text']]
                assert len(matches) == 1, (path, recent)
                p.command(frame, matches[0]['id'])
                e.question(label + '-mru-cancel-question', 2); p.closed('JPEGsnoop', frame)
                e.mark(label + '-mru-cancel-preserved', modified=True, text=dirty)
                assert e.mru(label + '-recent-after-cancel') == recent
                handle = None
                if label == 'missing': path.unlink()
                else:
                    kernel = C.WinDLL('kernel32', use_last_error=True)
                    create = g.api(kernel, 'CreateFileW', W.HANDLE, W.LPCWSTR, W.DWORD, W.DWORD,
                                   C.c_void_p, W.DWORD, W.DWORD, W.HANDLE)
                    close = g.api(kernel, 'CloseHandle', W.BOOL, W.HANDLE)
                    handle = create(str(path), 0x40000000, 0, None, 3, 0x80, None)
                    assert handle and handle != C.c_void_p(-1).value, ('owned share-denial fixture', C.get_last_error())
                try:
                    p.command(frame, matches[0]['id'])
                    e.question(label + '-failed-open-save-question', 7)
                    # Keep the exact original/native FileException text as
                    # observed evidence. Do not substitute a guessed wording.
                    window = g.wait(lambda: p.dialog('JPEGsnoop') if p.dialog('JPEGsnoop') and
                                    not g.getdlgitem(p.dialog('JPEGsnoop'), 6) else None,
                                    label + ' actual admission exception', 30)
                    values = [p.text(child) for child in g.collect(g.enumchild, window)
                              if g.txt(g.klass, child).lower() == 'static' and p.text(child)]
                    assert len(values) == 1 and str(path) in values[0]
                    p.report['application_results'].setdefault('admission_errors', {})[label] = values[0]
                    p.capture(window, label + '-file-admission-error')
                    p.press(window, 2); p.closed('JPEGsnoop', frame)
                    e.mark(label + '-old-document-preserved', modified=True, text=dirty)
                    e.mru(label + '-recent-after-failure')
                    p.command(frame, 0xe100); e.question(label + '-recovery-cancel-question', 2)
                    p.closed('JPEGsnoop', frame); e.mark(label + '-cancel-still-preserved', modified=True, text=dirty)
                    p.command(frame, 0xe100); e.question(label + '-recovery-yes-question', 6)
                    e.protected(label + '-old-source-mirror-still-protected'); e.new_finished(label + '-recovered-new')
                finally:
                    if handle is not None: assert close(handle)
                    if not path.exists(): path.write_bytes(a_before)
                    assert path.read_bytes() == a_before
                    path.unlink()
        finally:
            for path in (missing, locked):
                if path.exists():
                    assert path.read_bytes() == a_before
                    path.unlink()
            assert not any(folder.iterdir())
            folder.rmdir()
    elif mode == 'edit-modeless-owner':
        dirty = e.replace('modeless-dirty')
        p.command(frame, 0xe124)
        find = p.opened('Find')
        p.set_text(find, 1152, 'P44 Edited')
        p.capture(find, 'modeless-find-initial')
        observations = p.report['application_results']['modeless_owner'] = {}
        for key, caption, code in [('ctrl-new', 'JPEGsnoop', 0x4e),
                                   ('ctrl-open', 'Open Image / Video file', 0x4f)]:
            activation = {}
            g.activate(find, activation)
            before = p.state(find)
            assert g.enabled(find) and g.enabled(frame) and g.foreground() == find
            g.chord(find, 0x11, code)
            # Observe the original's physical accelerator reachability. A
            # modeless dialog may consume a chord; record that real no-action
            # behavior rather than injecting a document command afterwards.
            deadline, modal = time.monotonic() + 40, None
            while time.monotonic() < deadline:
                p.alive()
                modal = p.dialog(caption)
                if modal: break
                time.sleep(.05)
            observed = {'physical_chord': [0x11, code], 'routed': modal is not None,
                        'observation_bound_seconds': 40, 'before_find': before}
            if modal:
                observed['owner_is_find'] = p.get_window(modal, 4) == find
                observed['during_frame_enabled'] = bool(g.enabled(frame))
                observed['during_find'] = p.state(find)
                assert observed['owner_is_find'] and not observed['during_frame_enabled']
                assert not observed['during_find']['window']['enabled']
                if key == 'ctrl-new':
                    title = g.txt(g.title, frame)
                    assert title.endswith(' - JPEGsnoop')
                    expected = 'Save changes to ' + title[:-len(' - JPEGsnoop')] + '?'
                    modal = e.modal(expected, 'modeless-new-save-question', (6, 7, 2))
                else:
                    p.settle_common_dialog(modal, 'modeless-open-initial')
                    p.capture(modal, 'modeless-open-initial')
                p.press(modal, 2)
                p.closed(caption, frame)
                g.wait(lambda: g.enabled(find), 'modeless owner re-enabled after Cancel', 10)
            else:
                assert g.enabled(frame) and g.enabled(find)
                assert not any(g.visible(window) and g.txt(g.klass, window) == '#32770' and window != find
                               for window in g.owned(p.process.pid)), 'unexpected modal from physical chord'
            assert e.text() == dirty and e.modified()
            observed['after_find'] = p.state(find)
            observed['after_frame_enabled'] = bool(g.enabled(frame))
            observed['after_foreground_is_find'] = g.foreground() == find
            observations[key] = observed
            p.capture(find, 'modeless-' + key + '-returned-find')
        p.press(find, 2); p.closed('Find', frame)
        e.mark('modeless-cancel-retained-document', modified=True, text=dirty)
        p.command(frame, 0xe100); e.question('modeless-cleanup-new-question', 7)
        e.new_finished('modeless-final-new')
    else: raise AssertionError(mode)
    assert e.a.read_bytes() == a_before and e.b.read_bytes() == b_before
    if mode == 'failed-open':
        for key in ('target', 'shortcut'):
            path = Path(shortcut[key]['path'])
            assert shortcut[key] == {'path': str(path), 'raw': digest(path.read_bytes()), 'mtime_ns': path.stat().st_mtime_ns}
        p.report['application_results']['shortcut_fixture_preserved'] = True
    p.report['application_results']['document_source_bytes_preserved'] = True
    return closed


def verify_question_dismissals(report):
    """Validate each existing question's answer and actual destroyed HWND.

    Ordinary desktop reports retain the HWND associated with each capture,
    so bind every sample to that same question. The legacy P44 same-thread
    capture metadata has no HWND identity; it supports only the fixed
    question/answer and destroyed-window readback checks here.
    """
    expected = EXPECTED_QUESTION_ANSWERS[report['mode']]
    observed = report.get('question_dismissals', {})
    assert set(observed) == set(expected)
    scenes = report.get('desktop_capture_scenes')
    if report['scope'] == 'EXACT_ORDINARY_PRODUCT_WITH_EXTERNAL_FULL_DESKTOP_CAPTURE':
        assert isinstance(scenes, dict)
    for name, answer in expected.items():
        row = observed[name]
        assert set(row) == {'hwnd', 'answer', 'is_window'}
        assert type(row['hwnd']) is int and row['hwnd'] > 0
        assert row['answer'] == answer and row['is_window'] is False
        samples = report['states'][name]['samples']
        assert len(samples) == 3
        if scenes is not None:
            for sample in samples:
                match = re.fullmatch(r'records/p7-desktop-(\d{6})\.bin', sample['file'])
                assert match
                scene = scenes[str(int(match[1]))]
                assert scene['before']['target_hwnd'] == scene['after']['target_hwnd'] == row['hwnd']


def verify_editing(folder, report, helper):
    verify_question_dismissals(report)
    contracts = report['application_results']['document_contracts']
    assert contracts and report['application_results']['document_source_bytes_preserved']
    assert set(contracts) == {'editing-loaded-a', *EXPECTED_DOCUMENT_STATES[report['mode']]}
    for name, expected in contracts.items():
        state = report['states'][name]['state']
        logs = [child for child in state['children'] if child['class'] == 'RICHEDIT50W']
        assert len(logs) == 1 and state['window']['text'] == expected['title']
        assert logs[0]['modified'] == expected['modified']
        raw = (folder / expected['text_file']).read_bytes()
        assert digest(raw) == expected['text'] and raw.decode('utf-8') == logs[0]['text']
    drops = report.get('physical_file_drops', {})
    expected_drops = {'drop-dirty-opens-b-without-save-prompt': ['p44-concatenated.jpg'],
                      'drop-already-open-reprocesses-b': ['p44-concatenated.jpg'],
                      'drop-multiple-opens-first-only': ['p44-fixture.jpg', 'p44-concatenated.jpg']} if report['mode'] == 'file-drop' else \
        {label + '-loaded-owned-admission-source': [filename] for label, filename in
         [('missing', 'missing-previous.jpg'), ('sharing', 'locked-previous.jpg')]} if report['mode'] == 'failed-open' else {}
    assert set(drops) == set(expected_drops)
    for name, event in drops.items():
        assert [PureWindowsPath(path).name for path in event['files']] == expected_drops[name]
        expected_inputs = [report['inputs']['concatenated' if name == 'p44-concatenated.jpg' else 'jpeg']
                           for name in expected_drops[name]]
        assert event['inputs_before'] == expected_inputs
        assert event['exit_code'] == 0 and event['inputs_before'] == event['inputs_after']
        assert event['helper'] == helper
        raw = (folder / event['evidence']).read_bytes()
        assert digest(raw) == event['raw']
        source = json.loads(raw)
        assert source['method'] == 'physical OLE CF_HDROP' and source['files'] == event['files']
        assert event['source_positioned'] is event['press_acknowledged'] is source['source_positioned'] is True
        assert source['button_down_received'] and source['release_on_owned_target']
        assert source['query_continue_calls'] > 0 and source['hresult'] == 0x40100 and source['effect'] == 1
    if report['mode'] == 'edit-save-as':
        raw = (folder / 'outputs/edited-document.jpg').read_bytes()
        assert raw.startswith(b'{\\rtf1') and b'P44 Edited Search' in raw
        assert digest(raw) == report['application_results']['inherited_rtf_save']
    elif report['mode'] == 'failed-open':
        observed = report['application_results']['shortcut_fixture']
        assert report['application_results']['shortcut_fixture_preserved']
        assert observed['method'] == 'IShellLinkW SetPath/GetPath and IPersistFile Save'
        assert observed['hresults']['initialize'] in (0, 1)
        assert {key: value for key, value in observed['hresults'].items() if key != 'initialize'} == {
            key: 0 for key in ('create', 'set_path', 'get_path', 'persist', 'save')}
        directory = folder / 'shortcut-fixture'
        assert {path.name for path in directory.iterdir()} == {'creation.json', 'shortcut-target.jpg', 'owned-image-shortcut.lnk'}
        assert json.loads((directory / 'creation.json').read_text(encoding='utf-8')) == observed
        for key, name in (('target', 'shortcut-target.jpg'), ('shortcut', 'owned-image-shortcut.lnk')):
            assert PureWindowsPath(observed[key]['path']).name == name
            assert digest((directory / name).read_bytes()) == observed[key]['raw']
        assert observed['target']['raw'] == report['inputs']['jpeg']
        link = (directory / 'owned-image-shortcut.lnk').read_bytes()
        assert len(link) > 76 and link[:20] == bytes.fromhex('4c0000000114020000000000c000000000000046')
        before = report['profile_before']['keys']['Recent File List']
        assert before == {'keys': {}, 'values': [{'name': 'File1', 'type': 1, 'value': observed['shortcut']['path']}]}
        assert observed['target']['path'] in (folder / 'shortcut-resolved-target.utf8').read_text(encoding='utf-8')
    elif report['mode'] == 'edit-modeless-owner':
        observations = report['application_results']['modeless_owner']
        assert set(observations) == {'ctrl-new', 'ctrl-open'}
        for key, code in [('ctrl-new', 0x4e), ('ctrl-open', 0x4f)]:
            observed = observations[key]
            assert observed['physical_chord'] == [0x11, code]
            assert observed['observation_bound_seconds'] == 40
            assert observed['before_find']['window']['enabled'] and observed['before_find']['window']['text'] == 'Find'
            assert observed['after_find']['window']['enabled'] and observed['after_frame_enabled']
            if observed['routed']:
                assert observed['owner_is_find'] and not observed['during_frame_enabled']
                assert not observed['during_find']['window']['enabled']
                required = 'modeless-new-save-question' if key == 'ctrl-new' else 'modeless-open-initial'
                assert required in report['states']
            else:
                excluded = 'modeless-new-save-question' if key == 'ctrl-new' else 'modeless-open-initial'
                assert excluded not in report['states']
