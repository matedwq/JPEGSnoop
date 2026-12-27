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
EXPANDED = dict.fromkeys(OPTIONS, 1)
POLICY = 'N02-FULL-SHELL-NAVIGATION-TREE-1'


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


def verify(value, replay):
    assert replay['status'] == ui.REPLAY_COMPLETE and replay['ui_qualified'] is True
    assert value == {
        'policy': POLICY, 'script': info(Path(__file__)), 'key': KEY,
        'run': replay['run'], 'arch': replay['arch'], 'product': replay['product'],
        'before': checked(value['before']), 'applied': EXPANDED, 'after': EXPANDED,
        'restored': checked(value['before']), 'report': replay['report'],
    }, 'invalid or unbound Shell navigation receipt'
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
        verify(receipt, result)
        return result
    finally:
        save(out / 'navigation.json', receipt)


def preflight():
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
    print(json.dumps(result), flush=True)
