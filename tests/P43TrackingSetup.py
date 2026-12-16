"""Bounded original A/A tracking presentation diagnosis; never admission."""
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


def observe(exe, folder, protocol):
    import ctypes as C
    from ctypes import wintypes as W
    import winreg
    import P122RuntimeBaseline as g

    folder.mkdir(parents=True)
    records = folder/'records'; records.mkdir()
    db = folder/'db'; db.mkdir(); g.seed_database(ROOT, db)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, g.REG): pass
    except FileNotFoundError: pass
    else: raise AssertionError('refuse to alter an existing product profile')
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    get_blink = g.api(g.U, 'GetCaretBlinkTime', W.UINT)
    set_blink = g.api(g.U, 'SetCaretBlinkTime', W.BOOL, W.UINT)
    redraw = g.api(g.U, 'RedrawWindow', W.BOOL, W.HWND, C.c_void_p, W.HANDLE, W.UINT)
    get_parent = g.api(g.U, 'GetParent', W.HWND, W.HWND)
    get_cursor = g.api(g.U, 'GetCursorPos', W.BOOL, C.POINTER(W.POINT))
    class Gui(C.Structure):
        _fields_ = [('size', W.DWORD), ('flags', W.DWORD), ('active', W.HWND), ('focus', W.HWND),
                    ('capture', W.HWND), ('menu', W.HWND), ('move', W.HWND), ('caret', W.HWND),
                    ('caret_rect', W.RECT)]
    get_gui = g.api(g.U, 'GetGUIThreadInfo', W.BOOL, W.DWORD, C.POINTER(Gui))
    old_blink = get_blink()
    old_cursor = W.POINT(); assert get_cursor(C.byref(old_cursor))
    process = None; created = False; frame = None; toolbar = None; down = False; sequence = 0
    report = {'status': 'FAIL', 'protocol': protocol, 'exe': identity(exe),
              'gestures': [], 'preparations': [], 'initial_blink_ms': old_blink,
              'capture': 'COMPLETE_OWNER_GDI_DWM_GETDC_NULL_CAPTUREBLT_NO_REDRAW_WHILE_HELD'}

    def facts():
        gui = Gui(); gui.size = C.sizeof(gui)
        assert get_gui(g.pidof(frame, None), C.byref(gui))
        cursor = W.POINT(); assert get_cursor(C.byref(cursor))
        top = g.owned(process.pid)
        assert g.foreground() in top
        return {'time_ns': time.perf_counter_ns(), 'flags': gui.flags,
                'focus_class': g.txt(g.klass, gui.focus), 'focus_control': g.controlid(gui.focus),
                'capture_control': g.controlid(gui.capture) if gui.capture else None,
                'caret_class': g.txt(g.klass, gui.caret),
                'caret_rect': [gui.caret_rect.left, gui.caret_rect.top, gui.caret_rect.right, gui.caret_rect.bottom],
                'controller_blink_ms': get_blink(), 'owner_blink_ms': g.message(frame, 0x8547) & 0xffffffff,
                'cursor': [cursor.x, cursor.y], 'foreground_owned': True,
                'visible_windows': [{'class': g.txt(g.klass, h), 'rect': g.coords(g.rect, h),
                                     'text': g.txt(g.title, h)} for h in top if g.visible(h)]}

    def presentation(stage, gesture):
        before = time.perf_counter_ns()
        assert g.message(frame, 0x8548) == 1
        gesture['barriers'].append({'stage': stage, 'started_ns': before,
                                    'completed_ns': time.perf_counter_ns(), 'facts': facts()})

    def capture(stage):
        nonlocal sequence
        before = facts()
        assert g.message(frame, 0x8546, 5, sequence) == 1
        after = facts()
        path = records/f'p43-screen-{sequence:06d}.bin'; sequence += 1
        raw = path.read_bytes()
        width, height, flags = struct.unpack_from('<III', raw, 8)
        assert raw[:8] == b'P43DSK01' and flags == (7 | (5 << 8)) and len(raw) == 20+width*height*3
        return {'stage': stage, 'record': path.relative_to(folder).as_posix(), 'file': identity(path),
                'rgb_sha256': hashlib.sha256(raw[20:]).hexdigest(), 'dimensions': [width, height],
                'before': before, 'after': after}

    def stable(stage):
        assert g.post(frame, 0, 0, 0)
        time.sleep(.35)
        for top in g.owned(process.pid):
            if g.visible(top): assert redraw(top, None, None, 0x585)
        assert g.message(frame, 0x8548) == 1
        time.sleep(.35)
        before = facts()
        assert set_blink(0xffffffff)
        after = facts()
        report['preparations'].append({'stage': stage, 'before': before, 'after': after})
        assert after['controller_blink_ms'] == after['owner_blink_ms'] == 0xffffffff

    def button(flag):
        event = g.INPUT(); event.type = 0
        event.payload.mouse = g.MOUSEINPUT(0, 0, 0, flag, 0, 0)
        assert g.sendinput(1, C.byref(event), C.sizeof(event)) == 1

    def captured():
        gui = Gui(); gui.size = C.sizeof(gui)
        assert get_gui(g.pidof(toolbar, None), C.byref(gui))
        return gui.capture == toolbar

    def drag(name, window, start, target):
        nonlocal down
        stable('before-' + name)
        gesture = {'name': name, 'start': start, 'target': target, 'barriers': [], 'samples': []}
        report['gestures'].append(gesture)
        assert g.setcursor(*start)
        assert g.window_at(W.POINT(*start)) == window
        button(2); down = True
        g.wait(captured, 'real original toolbar capture', 5)
        presentation('capture-acquired-before-first-move', gesture)
        gesture['samples'].append(capture('initial-held'))
        fractions = (.25, .5, .75, 1) if protocol == 'four-steps-initial-barrier' else (1,)
        for fraction in fractions:
            point = [round(start[i]+(target[i]-start[i])*fraction) for i in range(2)]
            moved = time.perf_counter_ns()
            assert g.setcursor(*point)
            time.sleep(.09)
            presentation('after-move-' + str(fraction), gesture)
            sample = capture('step-' + str(fraction))
            sample['physical_move_ns'] = moved
            gesture['samples'].append(sample)
        time.sleep(.35)
        before = facts()
        assert set_blink(0xffffffff)
        after = facts()
        gesture['held_environment'] = {'before': before, 'after': after}
        assert after['controller_blink_ms'] == after['owner_blink_ms'] == 0xffffffff
        for index in range(3):
            gesture['samples'].append(capture('final-held-' + str(index)))
            time.sleep(.15)
        button(4); down = False
        g.wait(lambda: not captured(), 'real original capture released', 5)
        time.sleep(.35)
        gesture['capture_released'] = True
        assert g.setcursor(0, 0)
        save(folder/'report.json', report)

    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG): created = True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG+r'\General') as key:
            for name, value in [('EulaAccepted', 1), ('UpdateAuto', 0), ('DbSubmitNet', 0)]:
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            winreg.SetValueEx(key, 'UserDbPath', 0, winreg.REG_SZ, str(db)+os.sep)
        assert set_blink(0xffffffff)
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
        children = g.collect(g.enumchild, frame)
        toolbar = next(h for h in children if g.controlid(h) == 0xe800)
        log = next(h for h in children if g.txt(g.klass, h) == 'RICHEDIT50W')
        image = next(h for h in children if g.controlid(h) == 0xe910)
        g.message(frame, 0x111, 0xe150); assert g.message(frame, 0x8544) == image
        g.message(frame, 0x111, 0xe151); assert g.message(frame, 0x8544) == log
        assert g.message(frame, 0x8543, 2) == 1
        log_rect = g.coords(g.rect, log)
        y = log_rect[3]-log_rect[1]+5
        splitter = get_parent(log)
        g.message(splitter, 0x201, 1, (y << 16) | 250)
        g.message(splitter, 0x200, 1, ((y-80) << 16) | 250)
        g.message(splitter, 0x202, 0, ((y-80) << 16) | 250)
        bounds = g.coords(g.rect, toolbar)
        drag('floating-drag', toolbar, [bounds[0]+5, (bounds[1]+bounds[3])//2], [370, 300])
        g.wait(lambda: g.getancestor(toolbar, 2) != frame, 'toolbar floats')
        floating = g.getancestor(toolbar, 2)
        floating_bounds = g.coords(g.rect, floating)
        point = [floating_bounds[0]+(floating_bounds[2]-floating_bounds[0])//3, floating_bounds[1]+12]
        assert g.message(floating, 0x84, 0, (point[0]&0xffff)|((point[1]&0xffff)<<16)) == 2
        drag('left-dock-drag', floating, point, [50, 300])
        g.wait(lambda: g.controlid(get_parent(toolbar)) == 0xe81c, 'toolbar docks left')
        stable('before-mru-float')
        bounds = g.coords(g.rect, toolbar)
        point = [(bounds[0]+bounds[2])//2, bounds[1]+5]
        assert g.setcursor(*point)
        assert g.window_at(W.POINT(*point)) == toolbar
        button(2); button(4); time.sleep(.06); button(2); button(4)
        g.wait(lambda: g.getancestor(toolbar, 2) != frame, 'physical MRU float')
        assert g.setcursor(0, 0)
        floating = g.getancestor(toolbar, 2)
        bounds = g.coords(g.rect, floating)
        assert bounds == floating_bounds, ('MRU resize starts at original floating rectangle', bounds, floating_bounds)
        point = [bounds[2]-2, (bounds[1]+bounds[3])//2]
        assert g.message(floating, 0x84, 0, (point[0]&0xffff)|((point[1]&0xffff)<<16)) == 11
        drag('floating-resize', floating, point, [point[0]-80, point[1]])
        assert g.coords(g.rect, floating) != bounds
        g.message(frame, 0x10)
        assert process.wait(timeout=20) == 0
        assert identity(exe) == report['exe']
        report['status'] = 'DIAGNOSTIC_OBSERVED_NOT_QUALIFICATION'
    except Exception as error:
        report['error'] = repr(error)
        raise
    finally:
        if down: button(4)
        if process is not None and process.poll() is None: process.kill(); process.wait(timeout=20)
        if created: g.erase(g.REG)
        assert set_blink(old_blink)
        assert g.setcursor(old_cursor.x, old_cursor.y)
        report['restored_interval_ms'] = get_blink()
        assert report['restored_interval_ms'] == old_blink
        save(folder/'report.json', report)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--prior', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--arch', required=True)
    parser.add_argument('--inside', action='store_true')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    args.prior = args.prior.resolve()
    original = args.prior/'original/product/P43OriginalFrame.exe'
    runner = args.prior/'NativeUiDesktopRunner.exe'
    admitted = json.loads((args.prior/'original-ui/report.json').read_text())
    assert admitted['arch'] == args.arch
    assert identity(original) == admitted['exe']
    if not args.inside:
        command = [str(runner), str((args.out/'desktop.jsonl').resolve()), '240', '--',
                   sys.executable, str(Path(__file__).resolve()), '--inside', '--prior', str(args.prior),
                   '--arch', args.arch, '--out', str(args.out.resolve())]
        result = subprocess.run(command, capture_output=True, timeout=270)
        (args.out/'desktop-observe.log').write_bytes(result.stdout + result.stderr)
        assert result.returncode == 0, result.returncode
        fields = {}
        for line in (args.out/'desktop.jsonl').read_text().splitlines(): fields.update(json.loads(line))
        assert fields['input_active'] == fields['created']
        assert fields['input_restored'] == fields['input_before']
        for key in ('cleanup_error', 'observer_exit', 'owned_processes_remaining'): assert fields[key] == '0'
        return
    summary = {'status': 'DIAGNOSTIC_ONLY_NOT_QUALIFICATION', 'arch': args.arch,
               'prior_run': 49742249903, 'original': identity(original), 'runner': identity(runner),
               'source': identity(Path(__file__)), 'cases': []}
    for protocol in ('four-steps-initial-barrier', 'single-target-initial-barrier'):
        pair = [observe(original, args.out/protocol/repeat, protocol) for repeat in ('a', 'b')]
        case = {'protocol': protocol, 'gestures': []}
        for a, b in zip(pair[0]['gestures'], pair[1]['gestures'], strict=True):
            assert a['name'] == b['name'] and a['start'] == b['start'] and a['target'] == b['target']
            final_a = [s['rgb_sha256'] for s in a['samples'] if s['stage'].startswith('final-held-')]
            final_b = [s['rgb_sha256'] for s in b['samples'] if s['stage'].startswith('final-held-')]
            case['gestures'].append({'name': a['name'], 'final_rgb_a': final_a, 'final_rgb_b': final_b,
                'final_a_repeatable': len(set(final_a)) == 1, 'final_b_repeatable': len(set(final_b)) == 1,
                'final_full_rgb_equal': final_a == final_b,
                'all_steps': [{'stage': x['stage'], 'a': x['rgb_sha256'], 'b': y['rgb_sha256'],
                               'equal': x['rgb_sha256'] == y['rgb_sha256']}
                              for x, y in zip(a['samples'], b['samples'], strict=True)]})
        summary['cases'].append(case)
        save(args.out/'summary.json', summary)


if __name__ == '__main__': main()
