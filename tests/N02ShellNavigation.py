"""Own a fixed Shell environment on disposable RC UI runners."""
import argparse
from contextlib import ExitStack
from itertools import product
import tempfile
import json
import os
from pathlib import Path

import N62Evidence as evidence
import N62DesktopShell as desktop
import N02RetainedUi as ui
from P7ProductBatch import info, save

KEY = r'Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'
POLICY = 'N02-NATIVE-SHELL-ENVIRONMENT-10'
ROOT_ENUMERATION = Path(__file__).with_name('N62ShellRoot.ps1')
QUICK_ACCESS = 'shell:::{679f85cb-0220-4080-b29b-5540cc05aab6}'


def configuration(arch):
    # A fixed per-image configuration for both original and native processes.
    assert arch in ui.ARCHES
    config = {'NavPaneShowAllFolders': 0, 'NavPaneExpandToCurrentFolder': 0}
    if arch == 'ARM64':
        config['UseCompactMode'] = 1
        config['LaunchTo'] = 1  # Explorer starts at This PC. File dialogs keep their explicit path.
    return config


def previous_values(name):
    return (None, 0, 1, 2, 3) if name == 'LaunchTo' else (None, 0, 1)


def checked(values, config):
    assert set(values) == set(config)
    assert all(v is None or (type(v) is int and v in previous_values(k)) for k, v in values.items())
    return dict(values)


def check_root(arch, root):
    assert arch in ui.ARCHES
    if arch == 'x64':
        assert root is None
        return None
    assert isinstance(root, dict)
    assert set(root) == {'namespace', 'count', 'enumerated', 'script_sha256', 'roots'}
    assert root['namespace'] == QUICK_ACCESS
    assert root['script_sha256'] == info(ROOT_ENUMERATION)['sha256']
    assert type(root['count']) is type(root['enumerated']) is int
    assert 0 < root['count'] == root['enumerated']
    assert isinstance(root['roots'], dict) and set(root['roots']) == {'home', 'gallery'}
    for key in ('home', 'gallery'):
        item = root['roots'][key]
        assert isinstance(item, dict) and set(item) == {'namespace', 'count', 'enumerated'}
        assert item['namespace'] == 'shell:::{' + desktop.ROOTS[key] + '}'
        assert type(item['count']) is type(item['enumerated']) is int
        assert 0 <= item['count'] == item['enumerated']
    return root


class Explorer:
    """The runner's prior values can be absent. Never create or delete a key."""
    def __init__(self, arch):
        self.config = configuration(arch)
        assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
        assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
        import winreg
        self.reg = winreg

    def read(self):
        reg = self.reg
        result = {}
        with reg.OpenKey(reg.HKEY_CURRENT_USER, KEY, 0, reg.KEY_QUERY_VALUE | reg.KEY_WOW64_64KEY) as key:
            for name in self.config:
                try:
                    value, kind = reg.QueryValueEx(key, name)
                except FileNotFoundError:
                    value = None
                else:
                    assert kind == reg.REG_DWORD, (name, kind)
                result[name] = value
        return checked(result, self.config)

    def apply(self, values):
        reg = self.reg
        before = self.read()
        with reg.OpenKey(reg.HKEY_CURRENT_USER, KEY, 0, reg.KEY_SET_VALUE | reg.KEY_WOW64_64KEY) as key:
            for name, value in checked(values, self.config).items():
                if value == before[name]:
                    continue
                if value is None:
                    reg.DeleteValue(key, name)
                else:
                    reg.SetValueEx(key, name, 0, reg.REG_DWORD, value)


def with_icons(operation, receipt, inputs=None):
    """Resolve the real small folder and JPEG icons once before any foreground phase.

    Keep the ordinary Shell references alive through the whole cohort. There
    are no cache resets, app hooks, extra Opens or reads of test screenshots.
    """
    import ctypes as c
    from ctypes import wintypes as w
    from P44NativeProductGui import fixtures

    class FileInfo(c.Structure):
        _fields_ = [('icon', w.HANDLE), ('index', c.c_int), ('attributes', w.DWORD),
                    ('display', w.WCHAR * 260), ('type_name', w.WCHAR * 80)]

    assert os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    ole = c.WinDLL('ole32')
    ole.CoInitializeEx.argtypes, ole.CoInitializeEx.restype = [w.LPVOID, w.DWORD], c.c_long
    ole.CoUninitialize.argtypes, ole.CoUninitialize.restype = [], None
    shell = c.WinDLL('shell32')
    lookup = shell.SHGetFileInfoW
    lookup.argtypes = [w.LPCWSTR, w.DWORD, c.POINTER(FileInfo), w.UINT, w.UINT]
    lookup.restype = c.c_size_t
    size = c.WinDLL('comctl32').ImageList_GetIconSize
    size.argtypes, size.restype = [w.HANDLE, c.POINTER(c.c_int), c.POINTER(c.c_int)], w.BOOL
    destroy = c.WinDLL('user32').DestroyIcon
    destroy.argtypes, destroy.restype = [w.HANDLE], w.BOOL

    def release(icon):
        if not destroy(icon):
            raise RuntimeError('Failed to release the retained Shell icon')

    with ExitStack() as stack:
        if inputs is None:
            inputs = Path(stack.enter_context(tempfile.TemporaryDirectory())) / 'inputs'
        receipt['icon_inputs'] = fixtures(inputs)
        result = ole.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
        assert result in (0, 1), result
        stack.callback(ole.CoUninitialize)
        rows = receipt['system_icons'] = {}
        for path in (inputs, inputs / 'p44-fixture.jpg', inputs / 'p44-concatenated.jpg'):
            value = FileInfo()
            # SHGFI_SYSICONINDEX | SHGFI_ICON | SHGFI_SMALLICON
            image_list = lookup(str(path), 0, c.byref(value), c.sizeof(value), 0x4101)
            if value.icon:
                stack.callback(release, value.icon)
            assert image_list and value.icon and value.index >= 0, path.name
            width, height = c.c_int(), c.c_int()
            assert size(image_list, c.byref(width), c.byref(height))
            assert width.value == height.value == 16
            rows[path.name] = {'index': value.index, 'size': [width.value, height.value]}
        return operation()


def verify_icons(receipt):
    from P44NativeProductGui import fixtures
    with tempfile.TemporaryDirectory() as directory:
        assert fixtures(Path(directory) / 'inputs') == receipt['icon_inputs']
    rows = receipt['system_icons']
    assert set(rows) == {'inputs', 'p44-fixture.jpg', 'p44-concatenated.jpg'}
    for row in rows.values():
        assert set(row) == {'index', 'size'} and type(row['index']) is int and row['index'] >= 0
        assert row['size'] == [16, 16]
    assert receipt['icons_released'] is True


def run_owned(settings, operation, receipt, config):
    """One fixed configuration before either product, with no dialog interaction."""
    receipt['before'] = checked(settings.read(), config)
    try:
        settings.apply(config)
        receipt['applied'] = checked(settings.read(), config)
        assert receipt['applied'] == config
        return operation()
    finally:
        try:
            receipt['after'] = checked(settings.read(), config)
        finally:
            settings.apply(receipt['before'])
            receipt['restored'] = checked(settings.read(), config)
            assert receipt['before'] == receipt['restored'], 'Shell navigation restore failed'
        assert receipt['after'] == config, 'Shell environment drifted during UI capture'


def verify_trace(row, children):
    assert row['status'] == 'READY'
    readings = row['navigation']
    assert 2 <= len(readings) <= 151
    previous = None
    last = row['checked_at']
    for i, reading in enumerate(readings):
        stamp, value = reading['time'], reading['value']
        assert last <= stamp < row['checked_at'] + 15
        assert i == 0 or last < stamp
        last = stamp
        idx = value['index']
        assert 0 <= idx < len(children) and row['current'][idx] == value['tree']
        assert children[idx]['class'] == 'SysTreeView32' and children[idx]['visible']
        items, active = value['visible'], value['caret']
        assert len(items) == len(set(items)) <= 1024 and all(type(x) is int and x > 0 for x in items)
        assert type(value['top']) is int
        assert value['top'] in items if items else value['top'] == 0
        assert type(value['count']) is int and value['count'] >= 0
        assert all(x in items for x in value['selected'])
        ready = (value['count'] >= len(items) >= 2 and active in items
                 and value['selected'] == [active] and previous == value)
        assert ready == (i == len(readings) - 1), 'not the first complete navigation pair'
        previous = value
    return items.index(active)


def verify_trees(folder):
    count = 0
    indexes = {}
    for path in sorted(folder.rglob('report.json')):
        if ui.excluded(path.relative_to(folder).parts):
            continue
        report = evidence.load(path)
        for name, trace in report.get('common_dialog_topology', {}).items():
            children = report['common_dialog_readiness'][name][0]['before']['children']
            index = str(verify_trace(trace[-1], children))
            indexes[index] = indexes.get(index, 0) + 1
            count += 1
    assert count == 324, ('missing or extra navigation traces', count)
    return indexes


def verify(value, replay):
    assert replay['status'] == ui.REPLAY_COMPLETE and replay['ui_qualified'] is True
    config = configuration(replay['arch'])
    verify_icons(value)
    desktop.verify(value['desktops'], replay['arch'], ui.ordinary.FINAL_PHASES)
    assert value == {
        'icon_inputs': value['icon_inputs'], 'system_icons': value['system_icons'], 'icons_released': True,
        'namespace': check_root(replay['arch'], value['namespace']),
        'desktops': value['desktops'],
        'policy': POLICY, 'script': info(Path(__file__)), 'key': KEY,
        'run': replay['run'], 'arch': replay['arch'], 'product': replay['product'],
        'before': checked(value['before'], config), 'applied': config, 'after': config,
        'restored': checked(value['before'], config), 'report': replay['report'],
        'selection_indexes': value['selection_indexes'],
    }, 'invalid or unbound Shell navigation receipt'
    assert sum(value['selection_indexes'].values()) == 324
    for name in ('applied', 'after', 'restored'):
        checked(value[name], config)
    return value


def collect(out, arch, product):
    run = evidence.run_identity()
    assert run['commit'] == os.environ['GITHUB_SHA']
    assert os.environ['GITHUB_REF'] == 'refs/heads/RC_1_8_7_RC5'
    assert os.environ['RUNNER_ARCH'].upper() == arch.upper()
    assert not out.exists()
    receipt = {'policy': POLICY, 'script': info(Path(__file__)), 'key': KEY,
               'run': run, 'arch': arch, 'product': product}
    try:
        receipt['namespace'] = check_root(arch, json.loads(os.environ.get('JPS_ROOT_ENUMERATION', 'null')))
        def ordinary():
            assert 'JPS_PHASE_SHELL' not in os.environ
            os.environ['JPS_PHASE_SHELL'] = desktop.identity()['sha256']
            try:
                return ui.collect(out, Path('_assets').resolve(), Path('tests').resolve(), arch, product)
            finally:
                del os.environ['JPS_PHASE_SHELL']

        def prepared():
            result = with_icons(ordinary, receipt)
            receipt['icons_released'] = True
            return result

        result = run_owned(Explorer(arch), prepared, receipt, configuration(arch))
        save(out / 'collection-replay.json', result)
        receipt['report'] = info(out / 'report.json')
        if result['status'] != ui.REPLAY_COMPLETE:
            raise AssertionError(result['preserved_failure'])
        receipt['selection_indexes'] = verify_trees(out / 'ui')
        receipt['desktops'] = desktop.read(out / 'ui', arch, ui.ordinary.FINAL_PHASES)
        verify(receipt, result)
        return result
    finally:
        save(out / 'navigation.json', receipt)


def preflight():
    desktop.preflight(ui.ordinary.FINAL_PHASES)
    # A hidden root, no selection or changing selection cannot qualify.
    def sample(t, choice):
        return {'time': t, 'value': {'tree': 123, 'index': 0, 'count': 3 if choice else 1,
                'top': 10 if choice else 0, 'visible': [10, 11] if choice else [],
                'caret': choice, 'selected': [choice] if choice else []}}

    def replay(choices):
        trace = [sample(i + 1, choice) for i, choice in enumerate(choices)]
        row = {'status': 'READY', 'current': [123], 'checked_at': 1, 'navigation': trace}
        return verify_trace(row, [{'class': 'SysTreeView32', 'visible': True}])

    assert replay([0, 0, 10, 11, 11]) == 1 and replay([10, 10]) == 0
    for choices in ([0, 0], [11, 10], [11, 11, 10, 10], [10, 10, 10]):
        try:
            replay(choices)
        except AssertionError:
            pass
        else:
            raise AssertionError('incomplete or later navigation pair accepted')

    # Exercise the exact read-only controller on a hidden root followed
    # by a changing selection. It must stop at the first coherent pair.
    import time
    from types import SimpleNamespace
    from unittest.mock import patch
    from P44NativeProductGui import Probe
    sequence = iter([(0, 0), (10, 10), (10, 11), (10, 11)])
    active = None
    top = None

    def message(tree, code, w=0, l=0):
        nonlocal active, top
        assert tree == 123
        if code == 0x1105:
            top, active = next(sequence)
            return 3 if active else 1
        if code == 0x110A:
            return {9: active, 5: top, 6: 11 if l == 10 else 0, 7: 10 if l == 11 else 0}[w]
        assert code == 0x1127 and l == 2
        return 2 if w == active else 0

    probe = SimpleNamespace(alive=lambda: None, own=lambda h: h, g=SimpleNamespace(message=message))
    row = {'status': 'READY', 'current': [123], 'checked_at': time.monotonic()}
    with patch('P44NativeProductGui.time.sleep'):
        Probe.wait_for_navigation(probe, 123, 0, row, row['checked_at'] + 15)
    assert len(row['navigation']) == 4 and row['navigation'][-1]['value']['caret'] == 11
    children = [{'class': 'SysTreeView32', 'visible': True}]
    assert verify_trace(row, children) == 1

    # A stable caret above the viewport must be enumerated and checked.
    # Moving the viewport prevents an otherwise identical pair qualifying.
    sequence = iter([(10, 10), (11, 10), (11, 10)])
    with patch('P44NativeProductGui.time.sleep'):
        Probe.wait_for_navigation(probe, 123, 0, row, row['checked_at'] + 15)
    assert len(row['navigation']) == 3 and verify_trace(row, children) == 0
    final = row['navigation'][-1]['value']
    assert final['visible'] == [10, 11] and final['top'] == 11 and final['selected'] == [10]
    for change in ({'top': 999}, {'visible': [11]}, {'selected': [10, 11]}, {'selected': []}):
        row['navigation'][-1]['value'] = dict(final, **change)
        try:
            verify_trace(row, children)
        except AssertionError:
            pass
        else:
            raise AssertionError(('invalid scrolled selection accepted', change))

    class Fake:
        def __init__(self, before):
            self.values = dict(before)

        def read(self):
            return dict(self.values)

        def apply(self, values):
            self.values = dict(values)

    for arch in ui.ARCHES:
        check_restore(Fake, configuration(arch))
    roots = {k: dict(namespace='shell:::{' + desktop.ROOTS[k] + '}', count=n, enumerated=n)
             for k,n in [('home',6),('gallery',0)]}
    root = dict(namespace=QUICK_ACCESS, count=6, enumerated=6, roots=roots,
                script_sha256=info(ROOT_ENUMERATION)['sha256'])
    assert check_root('ARM64', root) == root and check_root('x64', None) is None
    for wrong in (None, {}, dict(root, count=0, enumerated=0), dict(root, count=7),
                  dict(root, count=True, enumerated=True), dict(root, enumerated=6.0),
                  dict(root, namespace=''), dict(root, path='unknown'), dict(root, script_sha256='0'*64)):
        try:
            check_root('ARM64', wrong)
        except AssertionError:
            pass
        else:
            raise AssertionError('unbound or incomplete Shell namespace accepted')
    for k in roots:
        for change in (dict(count=9), dict(namespace=QUICK_ACCESS), dict(count=False, enumerated=False),
                       dict(count=-1, enumerated=-1), dict(path='unexpected')):
            try:
                check_root('ARM64', dict(root, roots={**roots, k: {**roots[k], **change}}))
            except AssertionError:
                pass
            else:
                raise AssertionError(('unbound navigation root accepted', k))
    arm = configuration('ARM64')
    for name, value in (('UseCompactMode', 2), ('NavPaneShowAllFolders', 3), ('LaunchTo', True), ('LaunchTo', 4)):
        try:
            checked({**arm, name: value}, arm)
        except AssertionError:
            pass
        else:
            raise AssertionError('invalid Explorer setting accepted')
    if os.name == 'nt':
        arch = {'X64': 'x64', 'ARM64': 'ARM64'}[os.environ['RUNNER_ARCH'].upper()]
        if arch == 'ARM64' and 'JPS_ROOT_ENUMERATION' in os.environ:
            check_root(arch, json.loads(os.environ['JPS_ROOT_ENUMERATION']))
        actual = Explorer(arch)
        before = actual.read()
        receipt = {}
        config = configuration(arch)
        assert run_owned(actual, lambda: with_icons(actual.read, receipt), receipt, config) == config
        assert actual.read() == before
        receipt['icons_released'] = True
        verify_icons(receipt)
    return {'status': 'PASS_NAVIGATION_GUARDS', 'native_readback': os.name == 'nt'}


def check_restore(Fake, config):
    for previous in product(*(previous_values(name) for name in config)):
        before = dict(zip(config, previous, strict=True))
        settings = Fake(before)
        receipt = {}
        assert run_owned(settings, settings.read, receipt, config) == config
        assert settings.read() == before == receipt['restored']
        for name in config:
            drift = {**config, name: 1 - config[name]}
            try:
                run_owned(settings, lambda: settings.apply(drift), {}, config)
            except AssertionError as error:
                assert 'drifted' in str(error)
            else:
                raise AssertionError(('navigation drift accepted', name))
            assert settings.read() == before

        def interrupted():
            raise InterruptedError('expected failure')

        try:
            run_owned(settings, interrupted, {}, config)
        except InterruptedError:
            pass
        else:
            raise AssertionError('capture failure suppressed')
        assert settings.read() == before


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Python assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preflight', 'collect', 'verify'))
    parser.add_argument('--arch', choices=ui.ARCHES)
    parser.add_argument('--product', choices=ui.PRODUCTS)
    args = parser.parse_args()
    folder = Path('_ui_evidence').resolve()
    if args.action == 'preflight':
        result = preflight()
    elif args.action == 'collect':
        result = collect(folder, args.arch, args.product)
    else:
        result = verify(evidence.load(folder / 'navigation.json'), evidence.load('_ui-replay.json'))
        assert result['selection_indexes'] == verify_trees(folder / 'ui')
        assert result['desktops'] == desktop.read(folder / 'ui', result['arch'], ui.ordinary.FINAL_PHASES)
    print(json.dumps(result), flush=True)
