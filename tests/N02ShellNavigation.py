"""Own only the two Explorer navigation settings on disposable RC UI runners."""
import argparse
import json
import os
from pathlib import Path

import N02RetainedEvidence as evidence
import N02RetainedUi as ui
from P7ProductBatch import info, save

KEY = r'Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'
OPTIONS = ('NavPaneShowAllFolders', 'NavPaneExpandToCurrentFolder')
EXPANDED = {'NavPaneShowAllFolders': 0, 'NavPaneExpandToCurrentFolder': 1}
POLICY = 'N02-POPULATED-SHELL-NAVIGATION-TREE-2'


def checked(values):
    assert set(values) == set(OPTIONS)
    assert all(v is None or (type(v) is int and v in (0, 1)) for v in values.values())
    return dict(values)


class Explorer:
    """The runner's prior values can be absent. Never create or delete a key."""
    def __init__(self):
        assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
        assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
        import winreg
        self.reg = winreg

    def read(self):
        reg = self.reg
        result = {}
        with reg.OpenKey(reg.HKEY_CURRENT_USER, KEY, 0, reg.KEY_QUERY_VALUE | reg.KEY_WOW64_64KEY) as key:
            for name in OPTIONS:
                try:
                    value, kind = reg.QueryValueEx(key, name)
                except FileNotFoundError:
                    value = None
                else:
                    assert kind == reg.REG_DWORD, (name, kind)
                result[name] = value
        return checked(result)

    def apply(self, values):
        reg = self.reg
        before = self.read()
        with reg.OpenKey(reg.HKEY_CURRENT_USER, KEY, 0, reg.KEY_SET_VALUE | reg.KEY_WOW64_64KEY) as key:
            for name, value in checked(values).items():
                if value == before[name]:
                    continue
                if value is None:
                    reg.DeleteValue(key, name)
                else:
                    reg.SetValueEx(key, name, 0, reg.REG_DWORD, value)


def run_owned(settings, operation, receipt):
    """One fixed configuration before either product, with no dialog interaction."""
    receipt['before'] = checked(settings.read())
    try:
        settings.apply(EXPANDED)
        receipt['applied'] = checked(settings.read())
        assert receipt['applied'] == EXPANDED
        return operation()
    finally:
        try:
            receipt['after'] = checked(settings.read())
        finally:
            settings.apply(receipt['before'])
            receipt['restored'] = checked(settings.read())
            assert receipt['before'] == receipt['restored'], 'Shell navigation restore failed'
        assert receipt['after'] == EXPANDED, 'Shell environment drifted during UI capture'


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
    assert value == {
        'policy': POLICY, 'script': info(Path(__file__)), 'key': KEY,
        'run': replay['run'], 'arch': replay['arch'], 'product': replay['product'],
        'before': checked(value['before']), 'applied': EXPANDED, 'after': EXPANDED,
        'restored': checked(value['before']), 'report': replay['report'],
        'selection_indexes': value['selection_indexes'],
    }, 'invalid or unbound Shell navigation receipt'
    assert sum(value['selection_indexes'].values()) == 324
    for name in ('applied', 'after', 'restored'):
        checked(value[name])
    return value


def collect(out, arch, product):
    run = evidence.run_identity()
    assert run['commit'] == os.environ['GITHUB_SHA']
    assert os.environ['GITHUB_REF'] == 'refs/heads/RC_1_8_6_9_1_Final'
    assert os.environ['RUNNER_ARCH'].upper() == arch.upper()
    assert not out.exists()
    receipt = {'policy': POLICY, 'script': info(Path(__file__)), 'key': KEY,
               'run': run, 'arch': arch, 'product': product}
    try:
        def ordinary():
            return ui.collect(out, Path('_assets').resolve(), Path('_verifier-935').resolve(), arch, product)

        result = run_owned(Explorer(), ordinary, receipt)
        save(out / 'collection-replay.json', result)
        receipt['report'] = info(out / 'report.json')
        if result['status'] != ui.REPLAY_COMPLETE:
            raise AssertionError(result['preserved_failure'])
        receipt['selection_indexes'] = verify_trees(out / 'ui')
        verify(receipt, result)
        return result
    finally:
        save(out / 'navigation.json', receipt)


def preflight():
    # A hidden root, no selection or changing selection cannot qualify.
    def sample(t, choice):
        return {'time': t, 'value': {'tree': 123, 'index': 0, 'count': 3 if choice else 1,
                'visible': [10, 11] if choice else [], 'caret': choice, 'selected': [choice] if choice else []}}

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
    sequence = iter([0, 10, 11, 11])
    active = None

    def message(tree, code, w=0, l=0):
        nonlocal active
        assert tree == 123
        if code == 0x1105:
            active = next(sequence)
            return 3 if active else 1
        if code == 0x110A:
            return {9: active, 5: 10 if active else 0, 6: 11 if l == 10 else 0}[w]
        assert code == 0x1127 and l == 2
        return 2 if w == active else 0

    probe = SimpleNamespace(alive=lambda: None, own=lambda h: h, g=SimpleNamespace(message=message))
    row = {'status': 'READY', 'current': [123], 'checked_at': time.monotonic()}
    with patch('P44NativeProductGui.time.sleep'):
        Probe.wait_for_navigation(probe, 123, 0, row, row['checked_at'] + 15)
    assert len(row['navigation']) == 4 and row['navigation'][-1]['value']['caret'] == 11

    class Fake:
        def __init__(self, before):
            self.values = dict(before)

        def read(self):
            return dict(self.values)

        def apply(self, values):
            self.values = dict(values)

    for first in (None, 0, 1):
        for second in (None, 0, 1):
            before = dict(zip(OPTIONS, (first, second)))
            settings = Fake(before)
            receipt = {}
            assert run_owned(settings, settings.read, receipt) == EXPANDED
            assert settings.read() == before == receipt['restored']
            try:
                run_owned(settings, lambda: settings.apply(dict.fromkeys(OPTIONS, 0)), {})
            except AssertionError as error:
                assert 'drifted' in str(error)
            else:
                raise AssertionError('navigation drift accepted')
            assert settings.read() == before

            def interrupted():
                raise InterruptedError('expected failure')

            try:
                run_owned(settings, interrupted, {})
            except InterruptedError:
                pass
            else:
                raise AssertionError('capture failure suppressed')
            assert settings.read() == before
    if os.name == 'nt':
        actual = Explorer()
        before = actual.read()
        assert run_owned(actual, actual.read, {}) == EXPANDED and actual.read() == before
    return {'status': 'PASS_NAVIGATION_GUARDS', 'native_readback': os.name == 'nt'}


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
    print(json.dumps(result), flush=True)
