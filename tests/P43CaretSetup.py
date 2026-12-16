"""Original A/A caret environment diagnosis; never product qualification."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def identity(path):
    payload = path.read_bytes()
    return {'bytes': len(payload), 'sha256': hashlib.sha256(payload).hexdigest()}


def observe(exe, folder, protocol, control, force_redraw):
    import ctypes as C
    from ctypes import wintypes as W
    import winreg
    import P122RuntimeBaseline as g

    folder.mkdir(parents=True)
    records = folder / 'records'; records.mkdir()
    db = folder / 'db'; db.mkdir(); g.seed_database(ROOT, db)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, g.REG): pass
    except FileNotFoundError: pass
    else: raise AssertionError('refuse to change an existing product profile')
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    get_blink = g.api(g.U, 'GetCaretBlinkTime', W.UINT)
    set_blink = g.api(g.U, 'SetCaretBlinkTime', W.BOOL, W.UINT)
    redraw = g.api(g.U, 'RedrawWindow', W.BOOL, W.HWND, C.c_void_p, W.HANDLE, W.UINT)
    create = g.api(g.U, 'CreateWindowExW', W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD,
                   C.c_int, C.c_int, C.c_int, C.c_int, W.HWND, W.HMENU, W.HINSTANCE, C.c_void_p)
    destroy = g.api(g.U, 'DestroyWindow', W.BOOL, W.HWND)
    procedure_type = C.WINFUNCTYPE(C.c_ssize_t, W.HWND, W.UINT, C.c_size_t, C.c_ssize_t)
    default_proc = g.api(g.U, 'DefWindowProcW', C.c_ssize_t, W.HWND, W.UINT, C.c_size_t, C.c_ssize_t)
    @procedure_type
    def controller_proc(window, message, first, second):
        return default_proc(window, message, first, second)
    class WindowClass(C.Structure):
        _fields_ = [('style', W.UINT), ('procedure', procedure_type), ('class_extra', C.c_int),
                    ('window_extra', C.c_int), ('instance', W.HINSTANCE), ('icon', W.HANDLE),
                    ('cursor', W.HANDLE), ('background', W.HBRUSH), ('menu', W.LPCWSTR), ('name', W.LPCWSTR)]
    register = g.api(g.U, 'RegisterClassW', W.ATOM, C.POINTER(WindowClass))
    unregister = g.api(g.U, 'UnregisterClassW', W.BOOL, W.LPCWSTR, W.HINSTANCE)
    peek = g.api(g.U, 'PeekMessageW', W.BOOL, C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT, W.UINT)
    translate = g.api(g.U, 'TranslateMessage', W.BOOL, C.POINTER(W.MSG))
    dispatch = g.api(g.U, 'DispatchMessageW', C.c_ssize_t, C.POINTER(W.MSG))
    module = g.api(C.WinDLL('kernel32'), 'GetModuleHandleW', W.HINSTANCE, W.LPCWSTR)(None)
    window_class = WindowClass(0, controller_proc, 0, 0, module, None, None, 6, None, 'P43CaretController')
    registered = False
    class Gui(C.Structure):
        _fields_ = [('size', W.DWORD), ('flags', W.DWORD), ('active', W.HWND), ('focus', W.HWND),
                    ('capture', W.HWND), ('menu', W.HWND), ('move', W.HWND), ('caret', W.HWND),
                    ('caret_rect', W.RECT)]
    get_gui = g.api(g.U, 'GetGUIThreadInfo', W.BOOL, W.DWORD, C.POINTER(Gui))
    original_interval = get_blink()
    process = None; controller = None; created = False; frame = None; find = None
    report = {'status': 'FAIL', 'protocol': protocol, 'control': control, 'force_redraw': force_redraw,
              'exe': identity(exe), 'readbacks': [], 'samples': [], 'original_interval_ms': original_interval}

    def facts(stage):
        gui = Gui(); gui.size = C.sizeof(gui)
        assert get_gui(g.pidof(frame, None), C.byref(gui))
        return {'stage': stage, 'time_ns': time.perf_counter_ns(), 'flags': gui.flags,
                'focus': gui.focus, 'focus_class': g.txt(g.klass, gui.focus),
                'caret': gui.caret, 'caret_class': g.txt(g.klass, gui.caret),
                'caret_rect': [gui.caret_rect.left, gui.caret_rect.top, gui.caret_rect.right, gui.caret_rect.bottom],
                'controller_blink_ms': get_blink(), 'owner_blink_ms': g.message(frame, 0x8547) & 0xffffffff,
                'foreground': g.foreground_info()}

    def readback(stage):
        row = facts(stage); report['readbacks'].append(row); return row

    def activate_controller():
        assert g.move(controller, C.c_void_p(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
        g.setforeground(controller)
        if g.foreground() != controller:
            report['controller_caption_click'] = g.caption_click(controller)
        deadline = time.monotonic() + 5
        while g.foreground() != controller and time.monotonic() < deadline:
            message = W.MSG()
            while peek(C.byref(message), None, 0, 0, 1):
                translate(C.byref(message)); dispatch(C.byref(message))
            time.sleep(.01)
        assert g.foreground() == controller, 'ordinary controller activation'

    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG): created = True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\General') as key:
            for name, value in [('EulaAccepted', 1), ('UpdateAuto', 0), ('DbSubmitNet', 0)]:
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            winreg.SetValueEx(key, 'UserDbPath', 0, winreg.REG_SZ, str(db) + os.sep)
        assert set_blink(original_interval)
        assert g.setcursor(0, 0)
        environment = dict(os.environ, P43_CAPTURE_DIRECTORY=str(records))
        process = subprocess.Popen([str(exe)], cwd=folder, env=environment,
                                   stdout=(folder/'stdout.log').open('wb'), stderr=(folder/'stderr.log').open('wb'))
        def find_frame():
            assert process.poll() is None, ('original exited', process.returncode)
            return next((h for h in g.owned(process.pid) if g.visible(h) and g.menu(h) and
                         [row['text'] for row in g.menurows(g.menu(h))] == g.ROOTS), None)
        frame = g.wait(find_frame, 'original frame ready')
        g.activate(frame, report)
        assert g.move(frame, None, 40, 40, 900, 700, 0x14)
        readback('ready')
        children = g.collect(g.enumchild, frame)
        log = next(h for h in children if g.txt(g.klass, h) == 'RICHEDIT50W')
        image = next(h for h in children if g.controlid(h) == 0xe910)
        if control == 'find-edit':
            assert g.message(frame, 0x8543, 1) == 1
            g.message(frame, 0x111, 0xe124)
            find = g.wait(lambda: next((h for h in g.owned(process.pid) if g.visible(h) and
                                       g.txt(g.title, h) == 'Find'), None), 'real Find')
            edit = g.getdlgitem(find, 1152); assert edit
        target = find or frame
        readback('control-ready')
        if protocol == 'infinite-before-focus':
            assert set_blink(0xffffffff)
            readback('set-before-focus')
        if find:
            cancel = g.getdlgitem(find, 2); assert cancel
            g.message(find, 0x28, cancel, 1)
            assert readback('focus-away')['focus'] == cancel
            g.message(find, 0x28, edit, 1)
            assert readback('focus-edit')['focus'] == edit
        else:
            g.message(frame, 0x111, 0xe150)
            assert readback('focus-image')['focus'] == image
            g.message(frame, 0x111, 0xe151)
            assert readback('focus-log')['focus'] == log
        if protocol == 'infinite-after-focus':
            assert set_blink(0xffffffff)
            readback('set-after-focus')
        elif protocol == 'infinite-before-reactivation':
            assert register(C.byref(window_class)); registered = True
            controller = create(0x80, window_class.name, 'P43 owned environment controller',
                                0x90000000 | 0x00c00000, 500, 400, 300, 120, None, None, module, None)
            assert controller
            activate_controller()
            readback('target-deactivated')
            assert set_blink(0xffffffff)
            readback('set-while-deactivated')
            g.activate(target, report)
            assert destroy(controller); controller = None
            readback('target-reactivated-controller-destroyed')
        assert g.foreground() == target
        assert readback('before-samples')['focus'] == (edit if find else log)
        assert g.post(frame, 0, 0, 0)
        time.sleep(.35)
        readback('settled-before-samples')
        for index in range(16):
            if force_redraw:
                for window in g.owned(process.pid):
                    if g.visible(window): assert redraw(window, None, None, 0x585)
            before = facts('before-capture')
            assert g.message(frame, 0x8546, 5, index) == 1
            after = facts('after-capture')
            path = records / f'p43-screen-{index:06d}.bin'
            raw = path.read_bytes()
            width, height, flags = struct.unpack_from('<III', raw, 8)
            assert raw[:8] == b'P43DSK01' and flags == (7 | (5 << 8)) and len(raw) == 20 + width*height*3
            report['samples'].append({'record': path.relative_to(folder).as_posix(),
                'sha256': hashlib.sha256(raw).hexdigest(), 'rgb_sha256': hashlib.sha256(raw[20:]).hexdigest(),
                'dimensions': [width, height], 'before': before, 'after': after})
            time.sleep(.13)
        report['full_rgb_states'] = sorted({row['rgb_sha256'] for row in report['samples']})
        if find:
            g.message(find, 0x111, 2, g.getdlgitem(find, 2))
            g.wait(lambda: not g.iswindow(find), 'Find closed')
        g.message(frame, 0x10)
        assert process.wait(timeout=20) == 0
        assert identity(exe) == report['exe']
        report['status'] = 'DIAGNOSTIC_OBSERVED_NOT_QUALIFICATION'
    except Exception as error:
        report['error'] = repr(error)
        raise
    finally:
        if controller: assert destroy(controller)
        if registered: assert unregister(window_class.name, module)
        if process is not None and process.poll() is None: process.kill(); process.wait(timeout=20)
        if created: g.erase(g.REG)
        assert set_blink(original_interval)
        report['restored_interval_ms'] = get_blink()
        assert report['restored_interval_ms'] == original_interval
        save(folder/'report.json', report)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--original', type=Path, required=True)
    parser.add_argument('--runner', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--arch', required=True)
    parser.add_argument('--inside', action='store_true')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if not args.inside:
        command = [str(args.runner.resolve()), str((args.out/'desktop.jsonl').resolve()), '480', '--',
                   sys.executable, str(Path(__file__).resolve()), '--inside', '--original', str(args.original.resolve()),
                   '--runner', str(args.runner.resolve()), '--arch', args.arch, '--out', str(args.out.resolve())]
        result = subprocess.run(command, capture_output=True, timeout=510)
        (args.out/'desktop-observe.log').write_bytes(result.stdout + result.stderr)
        assert result.returncode == 0, result.returncode
        fields = {}
        for line in (args.out/'desktop.jsonl').read_text().splitlines(): fields.update(json.loads(line))
        assert fields['input_active'] == fields['created']
        assert fields['input_restored'] == fields['input_before']
        for key in ('cleanup_error', 'observer_exit', 'owned_processes_remaining'): assert fields[key] == '0'
        return
    summary = {'status': 'DIAGNOSTIC_ONLY_NOT_QUALIFICATION', 'arch': args.arch, 'cases': []}
    for protocol in ('default-after-focus', 'infinite-before-focus', 'infinite-after-focus',
                     'infinite-before-reactivation'):
        for control in ('empty-rich-edit', 'find-edit'):
            for redraw in (False, True):
                name = f'{control}-{protocol}-redraw-{int(redraw)}'
                pair = [observe(args.original, args.out/name/repeat, protocol, control, redraw) for repeat in ('a', 'b')]
                summary['cases'].append({'case': name, 'readbacks': [p['readbacks'] for p in pair],
                    'full_rgb_states': [p['full_rgb_states'] for p in pair],
                    'state_sets_equal': pair[0]['full_rgb_states'] == pair[1]['full_rgb_states']})
                save(args.out/'summary.json', summary)


if __name__ == '__main__': main()
