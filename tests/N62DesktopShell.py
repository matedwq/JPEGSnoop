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
    'computer': '20d04fe0-3aea-1069-a2d8-08002b30309d',
}


# Ordinary Windows user folders below Home and Gallery. Resolve through
# Known Folders in the real desktop apartment without serializing any path.
KNOWN = {
    'desktop': 'b4bfcc3a-db2c-424c-b029-7fe99a87c641',
    'downloads': '374de290-123f-4565-9164-39c4925e467b',
    'documents': 'fdd39ad0-238f-46af-adb4-6c85480369c7',
    'pictures': '33e28130-4e1e-4676-835a-98395c3bc3bb',
    'music': '4bd8d571-6d19-48d3-be97-422220080e43',
    'videos': '18989b1d-99b5-455b-841c-ab7c74e4ddfc',
}


def namespaces(arch):
    assert arch in ('x64','ARM64')
    return ROOTS | KNOWN if arch=='ARM64' else ROOTS


def identity():
    return info(Path(__file__))


def prepare_thumbnails(inputs):
    """Ask the system thumbnail provider for the two real fixture images."""
    import ctypes as c
    from ctypes import wintypes as w
    ptr = c.c_void_p
    shell = c.WinDLL('shell32')
    item = shell.SHCreateItemFromParsingName
    item.argtypes, item.restype = [w.LPCWSTR, ptr, ptr, c.POINTER(ptr)], c.c_long
    iid = c.create_string_buffer(uuid.UUID('bcc18b79-ba16-442f-80c4-8a59c30c463b').bytes_le)
    delete = c.WinDLL('gdi32').DeleteObject
    delete.argtypes, delete.restype = [w.HANDLE], w.BOOL
    class Bitmap(c.Structure):
        _fields_ = [('kind',w.LONG),('width',w.LONG),('height',w.LONG),('stride',w.LONG),
                    ('planes',w.WORD),('bits',w.WORD),('data',ptr)]
    measure = c.WinDLL('gdi32').GetObjectW
    measure.argtypes, measure.restype = [w.HANDLE,c.c_int,ptr], c.c_int
    sizes = {}
    for filename in ('p44-fixture.jpg','p44-concatenated.jpg'):
        ref = ptr()
        hr = item(str(inputs/filename),None,iid,c.byref(ref))
        assert hr == 0 and ref, ('image factory',hr)
        table = c.cast(ref,c.POINTER(c.POINTER(ptr)))[0]
        image = w.HANDLE()
        try:
            extract = c.WINFUNCTYPE(c.c_long,ptr,w.SIZE,w.UINT,c.POINTER(w.HANDLE))(table[3])
            # SIIGBF_THUMBNAILONLY. No icon fallback and no modification of the cache.
            hr = extract(ref,w.SIZE(64,64),8,c.byref(image))
            assert hr == 0 and image, ('thumbnail',hr)
            descriptor = Bitmap()
            assert measure(image,c.sizeof(descriptor),c.byref(descriptor)) == c.sizeof(descriptor)
            sizes[filename] = [descriptor.width,descriptor.height]
        finally:
            try:
                if image: assert delete(image)
            finally:
                c.WINFUNCTYPE(w.ULONG,ptr)(table[2])(ref)
    return sizes


def populated(folder, release, free):
    """Read IShellFolder::EnumObjects for the ordinary entries in this STA."""
    import ctypes as c
    from ctypes import wintypes as w
    ptr = c.c_void_p
    table = c.cast(folder,c.POINTER(c.POINTER(ptr)))[0]
    enum = c.WINFUNCTYPE(c.c_long,ptr,w.HWND,w.DWORD,c.POINTER(ptr))(table[4])
    it = ptr()
    hr = enum(folder,None,0x60,c.byref(it)) # SHCONTF_FOLDERS | SHCONTF_NONFOLDERS
    if hr == 1 and not it:
        return 0
    assert hr == 0 and it, ('enumerator',hr)
    try:
        methods = c.cast(it,c.POINTER(c.POINTER(ptr)))[0]
        take = c.WINFUNCTYPE(c.c_long,ptr,w.ULONG,c.POINTER(ptr),c.POINTER(w.ULONG))(methods[3])
        for count in range(2049):
            child,got = ptr(),w.ULONG()
            hr = take(it,1,c.byref(child),c.byref(got))
            if hr == 1:
                assert not got.value and not child
                return count
            if child: free(child)
            assert hr == 0 and got.value == 1 and child, ('entry',hr)
        raise RuntimeError('Unbounded number of desktop children')
    finally:
        release(it)


def dedicated(operation):
    import ctypes as c
    from ctypes import wintypes as w
    lib=c.WinDLL('kernel32')
    mask=c.c_size_t
    get=lib.GetProcessAffinityMask
    get.argtypes,get.restype=[w.HANDLE,c.POINTER(mask),c.POINTER(mask)],w.BOOL
    setmask=lib.SetProcessAffinityMask
    setmask.argtypes,setmask.restype=[w.HANDLE,mask],w.BOOL
    def read():
        a,b=mask(),mask()
        assert get(-1,c.byref(a),c.byref(b))
        return a.value,b.value
    a,b=read()
    print('Diagnostic scheduling',a,b,flush=True)
    try:
        assert setmask(-1,a&-a) and read()==(a&-a,b)
        return operation()
    finally:
        assert setmask(-1,a) and read()==(a,b)


def hold(roots, icons, arch, operation):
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

    class FileInfo(c.Structure):
        _fields_ = [('icon', w.HANDLE), ('index', c.c_int), ('attributes', w.DWORD),
                    ('display', w.WCHAR * 260), ('type_name', w.WCHAR * 80)]

    lookup = api('shell32', 'SHGetFileInfoW', c.c_size_t, ptr, w.DWORD, c.POINTER(FileInfo), w.UINT, w.UINT)
    measure = api('comctl32', 'ImageList_GetIconSize', w.BOOL, w.HANDLE, c.POINTER(c.c_int), c.POINTER(c.c_int))
    destroy = api('user32', 'DestroyIcon', w.BOOL, w.HANDLE)

    def release_icon(icon):
        if not destroy(icon):
            raise RuntimeError('Failed to release a Shell root icon')

    def release(folder):
        # IShellFolder inherits the first three methods from IUnknown.
        table = c.cast(folder, c.POINTER(c.POINTER(ptr)))[0]
        c.WINFUNCTYPE(w.ULONG, ptr)(table[2])(folder)

    with ExitStack() as stack:
        known = api('shell32', 'SHGetKnownFolderPath', c.c_long, ptr, w.DWORD, w.HANDLE, c.POINTER(ptr))
        for key, clsid in namespaces(arch).items():
            pidl, folder = ptr(), ptr()
            path = '::{' + clsid + '}'
            if key == 'quick_access':
                # Quick Access is a virtual namespace reached through shell:.
                path = 'shell:' + path
            if key in KNOWN:
                location = ptr()
                identifier = c.create_string_buffer(uuid.UUID(clsid).bytes_le)
                result = known(identifier, 0, None, c.byref(location))
                assert result == 0 and location, (key, 'known folder', result)
                stack.callback(free, location)
                path = c.wstring_at(location)
            result = parse(path, None, c.byref(pidl), 0, None)
            assert result == 0 and pidl, (key, 'parse', result)
            stack.callback(free, pidl)
            result = bind(None, pidl, None, folder_iid, c.byref(folder))
            assert result == 0 and folder, (key, 'bind', result)
            stack.callback(release, folder)
            if key in ('quick_access','home','gallery') and os.environ['SHELL_SETTING'].startswith('enum'):
                print('Enumerated',key,populated(folder,release,free),flush=True)
            roots[key] = clsid
            # SHGFI_PIDL | SHGFI_SYSICONINDEX | SHGFI_ICON | SHGFI_SMALLICON.
            entry = FileInfo()
            image_list = lookup(pidl, 0, c.byref(entry), c.sizeof(entry), 0x4109)
            if entry.icon:
                stack.callback(release_icon, entry.icon)
            assert image_list and entry.icon and entry.index >= 0, key
            width, height = c.c_int(), c.c_int()
            assert measure(image_list, c.byref(width), c.byref(height))
            assert width.value == height.value == 16
            icons[key] = dict(index=entry.index, size=[width.value, height.value])
        return name.value, operation()


def prepared(out, arch, phase, operation):
    import N02ShellNavigation as nav
    assert os.name == 'nt' and os.environ['RUNNER_ENVIRONMENT'] == 'github-hosted'
    assert os.environ['RUNNER_ARCH'].lower() == arch.lower()
    receipt = dict(arch=arch, phase=phase, script=identity(), roots={}, root_icons={})
    dest = out / ('desktop-shell-' + phase + '.json')
    assert not dest.exists()
    def run():
        trial = os.environ['SHELL_SETTING']
        if trial.startswith('thumb'):
            print('Images',prepare_thumbnails(out/'workspace/inputs'),flush=True)
        return hold(receipt['roots'], receipt['root_icons'], arch,
                    (lambda: dedicated(operation)) if trial.startswith('cpu') else operation)
    name, value = nav.with_icons(run, receipt, out / 'workspace/inputs')
    receipt.update(desktop=name, icons_released=True, folders_released=True)
    save(dest, receipt)
    return value


def check(receipt, arch, phase, name):
    from N02ShellNavigation import verify_icons
    assert re.fullmatch(r'JPEGsnoopNativeUi_[0-9]+_[0-9]+', name)
    verify_icons(receipt)
    assert receipt['folders_released'] is True
    assert set(receipt['root_icons']) == set(namespaces(arch))
    for item in receipt['root_icons'].values():
        assert set(item) == {'index', 'size'} and type(item['index']) is int and item['index'] >= 0
        assert item['size'] == [16, 16]
    assert receipt == dict(arch=arch, phase=phase, script=identity(), roots=namespaces(arch),
                           root_icons=receipt['root_icons'],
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


def verify(receipts, arch, phases):
    assert set(receipts) == set(phases)
    assert len({receipt['desktop'] for receipt in receipts.values()}) == len(phases)
    for phase in phases:
        receipt = receipts[phase]
        check(receipt, arch, phase, receipt['desktop'])


def preflight(phases):
    import tempfile
    from copy import deepcopy
    from P44NativeProductGui import fixtures
    with tempfile.TemporaryDirectory() as directory:
        icon_inputs = fixtures(Path(directory) / 'inputs')
    icons = {name: dict(index=i, size=[16, 16]) for i, name in enumerate(
        ['inputs', 'p44-fixture.jpg', 'p44-concatenated.jpg'])}
    assert len(phases) == 8
    rows = {phase: dict(arch='x64', phase=phase, script=identity(), roots=dict(ROOTS),
                        root_icons={k: dict(index=i, size=[16, 16]) for i, k in enumerate(ROOTS)},
                        desktop='JPEGsnoopNativeUi_17_' + str(i), icons_released=True, folders_released=True,
                        icon_inputs=icon_inputs, system_icons=icons) for i, phase in enumerate(phases)}
    verify(rows, 'x64', phases)
    arm = deepcopy(rows)
    for row in arm.values():
        row.update(arch='ARM64', roots=namespaces('ARM64'))
        row['root_icons'].update({k: dict(index=i+10, size=[16, 16]) for i,k in enumerate(KNOWN)})
    verify(arm, 'ARM64', phases)
    first, second = list(phases)[:2]
    for missing in namespaces('ARM64'):
        for section in ('roots','root_icons'):
            bad = deepcopy(arm)
            del bad[first][section][missing]
            try:
                verify(bad, 'ARM64', phases)
            except AssertionError:
                continue
            raise AssertionError(('accepted missing desktop namespace', missing))

    for field, value in [('desktop', 'Default'), ('desktop', rows[second]['desktop']),
                         ('phase', second), ('arch', 'ARM64'), ('script', {}),
                         ('folders_released', 1), ('icons_released', False),
                         ('icon_inputs', {}), ('system_icons', {}), ('root_icons', {}),
                         ('root_icons', {k: dict(index=-1, size=[16, 16]) for k in ROOTS}),
                         ('root_icons', {k: dict(index=0, size=[32, 32]) for k in ROOTS}),
                         *(('roots', {k:v for k,v in ROOTS.items() if k != omitted}) for omitted in ROOTS),
                         (None, None)]:
        broken = deepcopy(rows)
        if field:
            broken[first][field] = value
        else:
            del broken[first]
        try:
            verify(broken, 'x64', phases)
        except AssertionError:
            continue
        raise AssertionError(('accepted incomplete desktop initialization', field))
