"""Read the real Shell roots on the active isolated desktop before launching either UI."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import uuid

from P7ProductBatch import info, save

ROOTS = {
    'home': 'f874310e-b6b7-47dc-bc84-b9e6b38f5903',
    'gallery': 'e88865ea-0e1c-4e20-9aa6-edcd0212c87c',
    'quick_access': '679f85cb-0220-4080-b29b-5540cc05aab6',
}


def identity():
    return info(Path(__file__))


def hold(roots, operation):
    """Resolve shell items and bind their IShellFolder objects in this STA."""
    import ctypes as c
    from ctypes import wintypes as w

    def api(lib, name, ret, *args):
        fn = getattr(c.WinDLL(lib), name)
        fn.argtypes, fn.restype = args, ret
        return fn

    ptr = c.c_void_p
    tid = api('kernel32', 'GetCurrentThreadId', w.DWORD)
    desktop = api('user32', 'GetThreadDesktop', w.HANDLE, w.DWORD)
    query = api('user32', 'GetUserObjectInformationW', w.BOOL, w.HANDLE, c.c_int, ptr, w.DWORD, c.POINTER(w.DWORD))
    name = c.create_unicode_buffer(256)
    size = w.DWORD()
    assert query(desktop(tid()), 2, name, c.sizeof(name), c.byref(size))
    assert re.fullmatch(r'JPEGsnoopNativeUi_[0-9]+_[0-9]+', name.value)

    parse = api('shell32', 'SHParseDisplayName', c.c_long, w.LPCWSTR, ptr, c.POINTER(ptr), w.DWORD, ptr)
    bind = api('shell32', 'SHBindToObject', c.c_long, ptr, ptr, ptr, ptr, c.POINTER(ptr))
    free = api('ole32', 'CoTaskMemFree', None, ptr)
    folder_iid = c.create_string_buffer(uuid.UUID('000214e6-0000-0000-c000-000000000046').bytes_le)

    def release(folder):
        # IShellFolder inherits the first three methods from IUnknown.
        table = c.cast(folder, c.POINTER(c.POINTER(ptr)))[0]
        c.WINFUNCTYPE(w.ULONG, ptr)(table[2])(folder)

    with ExitStack() as stack:
        for key, clsid in ROOTS.items():
            pidl, folder = ptr(), ptr()
            path = '::{' + clsid + '}'
            if key == 'quick_access':
                # Quick Access is a virtual namespace reached through shell:.
                path = 'shell:' + path
            result = parse(path, None, c.byref(pidl), 0, None)
            assert result == 0 and pidl, (key, 'parse', result)
            stack.callback(free, pidl)
            result = bind(None, pidl, None, folder_iid, c.byref(folder))
            assert result == 0 and folder, (key, 'bind', result)
            stack.callback(release, folder)
            roots[key] = clsid
        return name.value, operation()


def prepared(out, arch, phase, operation):
    import N02ShellNavigation as nav
    assert os.name == 'nt' and os.environ['RUNNER_ENVIRONMENT'] == 'github-hosted'
    assert os.environ['RUNNER_ARCH'].lower() == arch.lower()
    receipt = dict(arch=arch, phase=phase, script=identity(), roots={})
    dest = out / ('desktop-shell-' + phase + '.json')
    assert not dest.exists()
    def run():
        return hold(receipt['roots'], operation)
    name, value = nav.with_icons(run, receipt, out / 'workspace/inputs')
    receipt.update(desktop=name, icons_released=True, folders_released=True)
    save(dest, receipt)
    return value


def check(receipt, arch, phase, name):
    from N02ShellNavigation import verify_icons
    assert re.fullmatch(r'JPEGsnoopNativeUi_[0-9]+_[0-9]+', name)
    verify_icons(receipt)
    assert receipt['folders_released'] is True
    assert receipt == dict(arch=arch, phase=phase, script=identity(), roots=ROOTS,
                           desktop=name, icons_released=True, folders_released=True,
                           icon_inputs=receipt['icon_inputs'], system_icons=receipt['system_icons'])


def read(out, arch, phases):
    result = {}
    names = set()
    for phase in phases:
        desktop = (out / ('desktop-' + phase + '.jsonl')).read_bytes().splitlines()
        created, = [d['created'] for d in map(json.loads, desktop) if 'created' in d]
        active, = [d['input_active'] for d in map(json.loads, desktop) if 'input_active' in d]
        assert created == active and created not in names
        names.add(created)
        receipt = json.loads((out / ('desktop-shell-' + phase + '.json')).read_bytes())
        check(receipt, arch, phase, created)
        result[phase] = receipt
    assert len(list(out.glob('desktop-shell-*.json'))) == len(result)
    return result
