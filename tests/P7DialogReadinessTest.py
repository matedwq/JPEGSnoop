"""Exercise the real Shell readiness loop and verify its retained HWND traces."""
import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import P44NativeProductGui as ui


def verify_report(report):
    """Each trace must end at the first coherent tree, before the first RGB."""
    traces = report.get('common_dialog_topology', {})
    readiness = report.get('common_dialog_readiness', {})
    assert traces.keys() == readiness.keys()
    totals = {}
    for name, rows in traces.items():
        observations = readiness[name]
        assert len(observations) >= 3 and 1 <= len(rows) <= 60
        first = observations[0]
        seq = int(Path(first['file']).stem.rsplit('-', 1)[1])
        scene = report['desktop_capture_scenes'][str(seq)]['before']
        previous = None
        for i, row in enumerate(rows):
            assert row['pid'] == scene['process_pid'] and row['dialog'] == scene['target_hwnd']
            assert row['sequence'] == seq and (previous is None or row['previous'] == previous)
            if i:
                assert rows[i - 1]['checked_at'] < row['checked_at']
            for key in ('previous', 'current', 'after'):
                values = row.get(key, [])
                assert len(values) == len(set(values)) and all(h > 0 and h != row['dialog'] for h in values)
            current = row['current']
            status = row['status']
            assert (status == 'READY') == (i == len(rows) - 1)
            assert ('failure' in row) == (status == 'CHILD_DESTROYED')
            if status == 'CHANGING':
                assert not current or current != row['previous']
                assert 'after' not in row
            else:
                assert current and current == row['previous']
                if status == 'CHILD_DESTROYED':
                    err = row['failure']
                    assert 0 <= row['index'] < len(current)
                    assert err == dict(hwnd=current[row['index']], expected_pid=row['pid'], pid=0, thread=0, error=1400)
                    assert err['hwnd'] not in row['after'] and row['checked_at'] <= row['detected_at']
                elif status == 'CHANGING_DURING_READ':
                    assert current != row['after']
                else:
                    assert status == 'READY' and current == row['after']
                    assert len(current) == len(first['before']['children'])
            previous = row.get('after', current)
            totals[status] = totals.get(status, 0) + 1
    return totals


def verify_tree(root):
    totals = {}
    for path in root.rglob('report.json'):
        report = json.loads(path.read_bytes())
        for key, value in verify_report(report).items():
            totals[key] = totals.get(key, 0) + value
    for role in ('original', 'native'):
        for mode in ui.MODES:
            report = json.loads((root / role / mode / 'report.json').read_bytes())
            assert report['status'] == 'OBSERVED'
            if mode in ui.SHELL_MODES:
                assert 'control-load-initial' in report['common_dialog_topology']
    assert totals['READY'] > 0
    print('Verified pre-capture child censuses', totals, flush=True)


class Probe(ui.Probe):
    """Deterministic Win32 boundary. Keep Probe.own, state and the actual loop."""
    def __init__(self, folder):
        self.folder, self.report, self.sequence = folder, {}, 0
        self.process = SimpleNamespace(pid=90, poll=lambda: None)
        self.W = W
        self.C = SimpleNamespace(byref=C.byref, set_last_error=lambda code: None,
                                 get_last_error=lambda: self.error)
        self.g = SimpleNamespace(collect=lambda fn, w: list(self.children), enumchild=True,
                                 iswindow=lambda h: h in self.owners, pidof=self.pidof,
                                 klass=None, txt=lambda fn, h: 'test', menu=lambda w: None)
        self.owners = {1: 90, 2: 90, 3: 90}
        self.children = [2, 3]
        self.parent = lambda child: 1
        self.error = 1400
        self.visits = 0
        self.event = lambda p: None
        self.raw = [b'x'] * 3

    def pidof(self, handle, pid):
        pid._obj.value = self.owners.get(handle, 0)
        return 10 if pid._obj.value else 0

    def focus(self, window):
        return None

    def facts(self, window):
        if window == 1:
            self.visits += 1
            self.event(self)  # between enumeration and per-child inspection
        return {'id': self.own(window)}

    def destroy(self):
        self.children.remove(2)
        del self.owners[2]

    def capture_backend_ready(self, window):
        self.own(window)

    def prepare_capture(self, window):
        self.own(window)

    def read_raw_capture(self, window):
        self.report.setdefault('desktop_capture_scenes', {})[str(self.sequence)] = {
            'before': {'process_pid': 90, 'target_hwnd': window}}
        return self.folder / f'p7-desktop-{self.sequence:06d}.bin', self.raw[self.sequence]

    def decode_capture(self, raw):
        assert raw


class DialogReadiness(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Probe(Path(tmp.name))
        self.clock = 0
        def wait(seconds):
            self.clock += seconds
        self.enterContext(patch.object(ui, 'time', SimpleNamespace(
            sleep=wait, monotonic=lambda: self.clock)))

    def settle(self):
        self.p.settle_common_dialog(1, 'open')
        return verify_report(self.p.report)

    def change(self, effect, visit=1):
        self.p.event = lambda p: effect(p) if p.visits == visit else None

    def test_replacement_discards_whole_provisional_state_before_rgb(self):
        self.change(Probe.destroy)
        self.assertEqual(self.settle(), {'CHILD_DESTROYED': 1, 'READY': 1})
        self.assertEqual(self.p.sequence, 3)
        for row in self.p.report['common_dialog_readiness']['open']:
            self.assertEqual(row['before']['children'], [{'id': 3, 'parent_index': -1}])
            self.assertEqual(row['before'], row['after'])
        self.p.report['common_dialog_topology']['open'][0]['failure']['pid'] = 123
        with self.assertRaises(AssertionError):
            verify_report(self.p.report)

    def test_reordered_tree_starts_no_rgb(self):
        self.change(lambda p: p.children.reverse())
        self.assertEqual(self.settle(), {'CHANGING_DURING_READ': 1, 'READY': 1})
        self.assertEqual(self.p.sequence, 3)

    def test_foreign_child_is_fatal(self):
        self.change(lambda p: p.owners.update({2: 91}))
        with self.assertRaises(ui.WindowOwnershipError) as failure:
            self.settle()
        self.assertEqual(failure.exception.details['pid'], 91)
        self.assertEqual(self.p.sequence, 0)

    def test_missing_dialog_is_fatal(self):
        self.change(lambda p: p.owners.pop(1))
        with self.assertRaises(ui.WindowOwnershipError):
            self.settle()

    def test_still_live_handle_is_fatal(self):
        self.p.g.iswindow = lambda hwnd: True
        self.change(Probe.destroy)
        with self.assertRaises(ui.WindowOwnershipError):
            self.settle()

    def test_unrelated_api_failure_is_fatal(self):
        self.p.error = 5
        self.change(Probe.destroy)
        with self.assertRaises(ui.WindowOwnershipError):
            self.settle()

    def test_null_or_duplicate_handle_is_fatal(self):
        for invalid in (0, 2):
            self.p.children = [2, invalid]
            with self.assertRaises(AssertionError):
                self.p.settle_common_dialog(1, str(invalid))
        self.assertEqual(self.p.visits, 0)

    def test_unchanged_deadline_with_continuous_churn(self):
        self.p.event = lambda p: p.children.reverse()
        with self.assertRaisesRegex(AssertionError, 'timeout'):
            self.settle()
        self.assertEqual(self.clock, 15)
        self.assertEqual(self.p.sequence, 0)

    def test_post_rgb_failure_is_fatal(self):
        self.change(Probe.destroy, 2)
        with self.assertRaises(ui.WindowOwnershipError):
            self.settle()
        self.assertEqual(self.p.visits, 2)

    def test_second_readiness_failure_is_fatal(self):
        self.change(Probe.destroy, 3)
        with self.assertRaises(ui.WindowOwnershipError):
            self.settle()
        self.assertEqual(self.p.sequence, 1)

    def test_normal_state_is_never_retried(self):
        self.change(Probe.destroy)
        with self.assertRaises(ui.WindowOwnershipError):
            self.p.state(1)

    def test_first_stable_triple_and_all_prior_rgb_retained(self):
        self.p.raw = [b'a', b'a', b'b', b'b', b'b', b'c']
        self.assertEqual(self.settle(), {'READY': 1})
        self.assertEqual(self.p.sequence, 5)
        self.assertEqual([row['raw'] for row in self.p.report['common_dialog_readiness']['open']],
                         [ui.digest(b) for b in self.p.raw[:5]])


class AbsoluteShellPolicy(unittest.TestCase):
    def test_translated_document_icons_still_fail(self):
        from P7ShellIconException import VARIANTS, match
        from P7ShellIconExceptionTest import frames
        for size in (18, 32):
            translated = [(x + 110, y + 44, a, b) for x, y, a, b in VARIANTS[:size]]
            original, native = frames(translated)
            for scope, state in [('primary', 'open-jpeg-initial'), ('preparation', 'open-2-initial')]:
                self.assertIsNone(match('x64', 96, scope, 'document', state, original, native, True, True))


if os.name == 'nt':
    class NativeChildLifetime(unittest.TestCase):
        def test_real_window_destroyed_between_enumeration_and_facts(self):
            import P122RuntimeBaseline as g
            create = g.api(g.U, 'CreateWindowExW', W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD,
                           C.c_int, C.c_int, C.c_int, C.c_int, W.HWND, W.HMENU, W.HINSTANCE, C.c_void_p)
            destroy = g.api(g.U, 'DestroyWindow', W.BOOL, W.HWND)
            root = create(0, 'STATIC', 'test', 0x80000000, 0, 0, 80, 80, None, None, None, None)
            self.assertTrue(root)
            self.addCleanup(destroy, root)
            keep, gone = [create(0, 'STATIC', text, 0x40000000, 0, 0, 40, 10, root, None, None, None)
                          for text in ('keep', 'gone')]
            self.assertTrue(keep and gone)
            class NativeProbe(ui.Probe):
                def facts(self, window):
                    if window == root and g.iswindow(gone):
                        assert destroy(gone)
                    return super().facts(window)
            probe = NativeProbe(SimpleNamespace(pid=os.getpid(), poll=lambda: None), None, {}, g.dpi(root))
            result = probe.first_dialog_state(root, 'real', time.monotonic() + 15)
            self.assertEqual([row['text'] for row in result['children']], ['keep'])
            rows = probe.report['common_dialog_topology']['real']
            self.assertEqual([r['status'] for r in rows], ['CHILD_DESTROYED', 'READY'])
            self.assertEqual(rows[0]['failure']['hwnd'], gone)
            print('Real Win32 child destruction', rows[0], flush=True)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--verify':
        verify_tree(Path(sys.argv[2]))
    else:
        unittest.main(verbosity=2)
