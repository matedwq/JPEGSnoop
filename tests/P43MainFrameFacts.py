#!/usr/bin/env python3
"""Read the real adopted frame/control contracts before native frame migration.

This is reference observation only. It cannot qualify a native frontend.
All remote buffers belong to the launched test process and are freed after
read-only control messages. Production source and executable bytes stay intact.
"""
from __future__ import annotations
import argparse
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import time
import winreg

import P122RuntimeBaseline as g

EXPECTED = {
    'x64': (4528640, 'c42132faf4254a6677b0463b01514bc5d8268a05d6735ab44c0234502df80f25'),
    'ARM64': (5159424, 'ec338fe3eb4b6df133cb4fec18ae211daf63abaddc155861049d2bbc6bc0a44c'),
}


def info(path):
    raw = Path(path).read_bytes()
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def save(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')


def observe(exe, out, arch):
    assert os.environ.get('GITHUB_ACTIONS') == 'true' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    assert os.environ['RUNNER_ARCH'].upper() == arch.upper()
    fingerprint = info(exe)
    assert (fingerprint['bytes'], fingerprint['sha256']) == EXPECTED[arch]
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, g.REG): pass
    except FileNotFoundError: pass
    else: raise AssertionError('refuse to alter an existing product profile')
    out.mkdir(parents=True, exist_ok=False)
    work = out/'owned'; work.mkdir(); db = work/'db'; db.mkdir()
    root = Path(__file__).resolve().parents[1]
    report = {'status': 'FAIL', 'scope': 'ACTUAL_REFERENCE_ONLY_NO_NATIVE_PASS', 'arch': arch,
              'product': fingerprint, 'script': info(__file__), 'states': {}}
    process = None; created = False; process_handle = None
    kernel = C.WinDLL('kernel32', use_last_error=True)
    open_process = g.api(kernel, 'OpenProcess', W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
    close_handle = g.api(kernel, 'CloseHandle', W.BOOL, W.HANDLE)
    allocate = g.api(kernel, 'VirtualAllocEx', C.c_void_p, W.HANDLE, C.c_void_p, C.c_size_t, W.DWORD, W.DWORD)
    release = g.api(kernel, 'VirtualFreeEx', W.BOOL, W.HANDLE, C.c_void_p, C.c_size_t, W.DWORD)
    write = g.api(kernel, 'WriteProcessMemory', W.BOOL, W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t))
    read = g.api(kernel, 'ReadProcessMemory', W.BOOL, W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t))
    get_long = g.api(g.U, 'GetWindowLongPtrW', C.c_ssize_t, W.HWND, C.c_int)
    parent = g.api(g.U, 'GetParent', W.HWND, W.HWND)
    get_object = g.api(g.G, 'GetObjectW', C.c_int, W.HANDLE, C.c_int, C.c_void_p)
    client_to_screen = g.api(g.U, 'ClientToScreen', W.BOOL, W.HWND, C.POINTER(W.POINT))
    system_color = g.api(g.U, 'GetSysColor', W.DWORD, C.c_int)
    system_metric = g.api(g.U, 'GetSystemMetrics', C.c_int, C.c_int)

    def remote(hwnd, message, wparam, size, initial=b''):
        assert message >= 0x400 and 0 < size <= 16384 and len(initial) <= size
        memory = allocate(process_handle, None, size, 0x3000, 4)
        assert memory, C.get_last_error()
        try:
            source = C.create_string_buffer(initial.ljust(size, b'\0'), size)
            transferred = C.c_size_t()
            assert write(process_handle, memory, source, size, C.byref(transferred)) and transferred.value == size
            returned = g.message(hwnd, message, wparam, memory)
            result = C.create_string_buffer(size)
            assert read(process_handle, memory, result, size, C.byref(transferred)) and transferred.value == size
            return returned, result.raw
        finally: assert release(process_handle, memory, 0, 0x8000)

    def details(hwnd):
        row = {'id': g.controlid(hwnd), 'class': g.txt(g.klass, hwnd), 'text': g.txt(g.title, hwnd),
               'rect': g.coords(g.rect, hwnd), 'client': g.coords(g.client, hwnd), 'dpi': g.dpi(hwnd),
               'style': get_long(hwnd, -16) & 0xffffffff, 'exstyle': get_long(hwnd, -20) & 0xffffffff,
               'visible': bool(g.visible(hwnd)), 'enabled': bool(g.enabled(hwnd)),
               'parent_id': g.controlid(parent(hwnd)) if parent(hwnd) else None,
               'dialog_code': g.message(hwnd, 0x87)}
        origin = W.POINT()
        assert client_to_screen(hwnd, C.byref(origin))
        row['client_origin'] = [origin.x, origin.y]
        font = g.message(hwnd, 0x31)
        if font:
            logfont = C.create_string_buffer(92)
            length = get_object(font, len(logfont), logfont)
            row['font_query_bytes'] = length
            if length == 92:
                raw = logfont.raw
                row['font'] = {'height': struct.unpack_from('<i', raw)[0], 'width': struct.unpack_from('<i', raw, 4)[0],
                               'weight': struct.unpack_from('<i', raw, 16)[0], 'properties': list(raw[20:28]),
                               'face': raw[28:92].decode('utf-16-le').split('\0', 1)[0]}
        if row['class'] == 'ToolbarWindow32':
            count = g.message(hwnd, 0x400 + 24)
            assert 0 < count < 64
            row['toolbar'] = {'button_size': g.message(hwnd, 0x400 + 58), 'padding': g.message(hwnd, 0x400 + 86),
                              'style': g.message(hwnd, 0x400 + 57), 'rows': g.message(hwnd, 0x400 + 40),
                              'extended_style': g.message(hwnd, 0x400 + 85), 'version': g.message(hwnd, 0x2000 + 8), 'buttons': []}
            for index in range(count):
                ok, raw = remote(hwnd, 0x400 + 23, index, 32); assert ok
                image, command, state, style, data, string = struct.unpack('<iiBB6xQQ', raw)
                ok, raw_rect = remote(hwnd, 0x400 + 29, index, 16); assert ok
                row['toolbar']['buttons'].append({'image': image, 'command': command, 'state': state,
                    'style': style, 'data': data, 'string_index_or_pointer': string,
                    'rect': list(struct.unpack('<iiii', raw_rect))})
            _, raw = remote(hwnd, 0x400 + 83, 0, 8)
            row['toolbar']['max_size'] = list(struct.unpack('<ii', raw))
            _, raw = remote(hwnd, 0x400 + 101, 0, 32, struct.pack('<II', 32, 7))
            row['toolbar']['metrics'] = list(struct.unpack('<8I', raw))
        elif row['class'] == 'msctls_statusbar32':
            count = g.message(hwnd, 0x400 + 6)
            assert 0 < count < 16
            _, raw = remote(hwnd, 0x400 + 6, count, count * 4)
            row['status'] = {'parts': list(struct.unpack('<' + 'i'*count, raw)), 'panes': []}
            _, raw = remote(hwnd, 0x400 + 7, 0, 12)
            row['status']['borders'] = list(struct.unpack('<iii', raw))
            for index in range(count):
                length = g.message(hwnd, 0x400 + 12, index)
                assert length & 0xffff < 4096
                _, raw = remote(hwnd, 0x400 + 13, index, ((length & 0xffff) + 1) * 2)
                ok, raw_rect = remote(hwnd, 0x400 + 10, index, 16); assert ok
                row['status']['panes'].append({'text': raw.decode('utf-16-le').split('\0', 1)[0],
                    'flags': length >> 16, 'rect': list(struct.unpack('<iiii', raw_rect))})
        elif row['class'] == 'RICHEDIT50W':
            mask, raw = remote(hwnd, 0x400 + 58, 0, 92, struct.pack('<I', 92))
            _, selection = remote(hwnd, 0x400 + 52, 0, 8)
            rectangle = W.RECT(); g.message(hwnd, 0xb2, 0, C.addressof(rectangle))
            row['rich_edit'] = {'mask': mask, 'default_format_hex': raw.hex(),
                'height_twips': struct.unpack_from('<i', raw, 12)[0], 'color': struct.unpack_from('<I', raw, 20)[0],
                'face': raw[26:90].decode('utf-16-le').split('\0', 1)[0],
                'event_mask': g.message(hwnd, 0x400 + 59), 'selection': list(struct.unpack('<ii', selection)),
                'text_rect': [rectangle.left, rectangle.top, rectangle.right, rectangle.bottom]}
        return row

    def snapshot(frame, name):
        time.sleep(.35)
        state = {'frame': details(frame), 'children': [details(h) for h in g.collect(g.enumchild, frame)],
                 'menu': g.menurows(g.menu(frame)), 'capture': g.capture(frame, out, name)}
        report['states'][name] = state; save(out/'report.json', report)

    try:
        report['system_colors'] = {str(i): system_color(i) for i in range(31)}
        report['system_metrics'] = {str(i): system_metric(i) for i in (0, 1, 2, 3, 4, 5, 6, 15, 28, 29, 32, 33, 49, 50, 83, 84, 92)}
        report['database_fixture'] = g.seed_database(root, db)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG): created = True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\General') as key:
            for name, value in [('EulaAccepted', 1), ('UpdateAuto', 0), ('DbSubmitNet', 0)]:
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            winreg.SetValueEx(key, 'UserDbPath', 0, winreg.REG_SZ, str(db) + '\\')
        process = subprocess.Popen([str(exe)], cwd=work)
        def find_frame():
            assert process.poll() is None
            return next((h for h in g.owned(process.pid) if g.visible(h) and g.menu(h) and
                         [row['text'] for row in g.menurows(g.menu(h))] == g.ROOTS), None)
        frame = g.wait(find_frame, 'actual main frame', 45)
        process_handle = open_process(0x0438, False, process.pid); assert process_handle
        snapshot(frame, 'startup')
        assert g.move(frame, None, 40, 40, 900, 700, 0x14)
        snapshot(frame, 'normalized')
        for index in range(g.count(g.menu(frame))):
            submenu = g.submenu(g.menu(frame), index)
            if submenu: g.message(frame, 0x117, submenu, index)
        snapshot(frame, 'menu-updated')
        for name, command in (('toolbar', 0xe800), ('status', 0xe801)):
            g.message(frame, 0x111, command); snapshot(frame, name + '-hidden')
            g.message(frame, 0x111, command); snapshot(frame, name + '-restored')
        assert g.move(frame, None, 40, 40, 700, 540, 0x14)
        snapshot(frame, 'resized-small')
        assert g.move(frame, None, 40, 40, 900, 700, 0x14)
        snapshot(frame, 'resized-restored')
        g.message(frame, 0x10)
        assert process.wait(timeout=20) == 0
        assert info(exe) == fingerprint
        report['status'] = 'REFERENCE_OBSERVED_NATIVE_QUALIFICATION_PENDING'
    except Exception as error:
        report['error'] = repr(error); raise
    finally:
        if process_handle: assert close_handle(process_handle)
        if process is not None and process.poll() is None:
            process.kill(); process.wait(timeout=20)
        if created:
            g.erase(g.REG)
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, g.REG): pass
            except FileNotFoundError: report['owned_profile_removed'] = True
            else: raise AssertionError('owned profile cleanup failed')
        save(out/'report.json', report)
    print(json.dumps({'status': report['status'], 'states': len(report['states'])}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--arch', choices=EXPECTED, required=True)
    args = parser.parse_args(); observe(args.exe.resolve(), args.out.resolve(), args.arch)


if __name__ == '__main__': main()
