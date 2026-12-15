"""Actual product Shell integration checks on disposable hosted Windows.

run(exe, out, root) uses root as a shared fixture directory for sequential
reference/candidate runs. No external links, global input, or unrelated profile
changes. Functional equality is separate from unmasked exact visual evidence.
"""
import ctypes as C
import json
import os
import subprocess
import time
import traceback
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
KEYS = ('src', 'dst', 'extract')
FIELDS = {'src': 1128, 'dst': 1129, 'extract': 1130}
BUTTONS = {'src': 1126, 'dst': 1127, 'extract': 1131}
PROMPTS = {'src': 'Select input image folder', 'dst': 'Select output log folder',
           'extract': 'Select extracted image destination'}
CASES = (tuple('batch-' + key + '-cancel' for key in KEYS)
         + tuple('batch-' + key + '-accept-initial' for key in ('dst', 'extract', 'src'))
         + tuple('batch-' + key + '-' + action
                 for action in ('accept-selected', 'cancel-selected') for key in KEYS)) + (
    'settings-db-cancel', 'settings-db-accept', 'settings-dialog-cancel',
    'settings-save-persist', 'settings-reopen', 'settings-restart')
SCOPE = '18 actual product folder/Settings cases, 8 bounded remote selections, 2 clean processes; no external link activation.'
DISPATCH = 'One owned, enabled button WM_COMMAND/BN_CLICKED notification per action; physical input routing is a separate gate.'


def verify(report):
    """Independent Linux-compatible replay of every normalized functional observation."""
    assert set(report) == {'status', 'cases', 'observations', 'process_exits',
                           'remote_selections', 'visual_evidence', 'fixture', 'scope', 'dispatch'}
    assert report['status'] == 'PASS' and report['scope'] == SCOPE
    assert report['dispatch'] == DISPATCH
    assert report['cases'] == dict.fromkeys(CASES, 'PASS')
    assert report['process_exits'] == [0, 0] and report['remote_selections'] == 8
    assert report['visual_evidence'] == 'visual.json'
    old = '<fixture>\\database old\\'
    new = '<fixture>\\database_Новая_数据'
    initial = dict(zip(KEYS, ('<fixture>\\input_Тест_数据', '<fixture>\\logs spaces', '<fixture>\\recovered_é')))
    alternate = dict(zip(KEYS, ('<fixture>\\other input_資料', '<fixture>\\other logs_тест', '<fixture>\\other recovered_ñ')))
    assert report['fixture'] == {
        'database': {'name': 'JPEGsnoop_db.dat', 'version': '03', 'entries': 0, 'bytes': 48,
                     'sha256': '473a63a798a476691dba4bb64f2c72b3b1f772c150c4e65b9cb5452c6d6c938c'},
        'initial': initial, 'alternate': alternate, 'old_database': old, 'new_database': new}
    expected = {}
    fields = initial.copy()
    for key in KEYS:
        expected['batch-' + key + '-cancel'] = fields.copy()
    for key in ('dst', 'extract', 'src'):
        if key == 'src':
            fields['dst'] = fields['src']
        expected['batch-' + key + '-accept-initial'] = fields.copy()
    for key in KEYS:
        fields[key] = alternate[key]
        if key == 'src':
            fields['dst'] = fields['src']
        expected['batch-' + key + '-accept-selected'] = fields.copy()
    for key in KEYS:
        expected['batch-' + key + '-cancel-selected'] = fields.copy()
    expected.update({
        'settings-db-cancel': {'edit': old, 'registry': old},
        'settings-db-accept': {'edit': new, 'registry': old},
        'settings-dialog-cancel': {'edit_after_reopen': old, 'registry': old},
        'settings-save-persist': {'registry': new, 'type': 'REG_SZ'},
        'settings-reopen': {'edit': new, 'registry': new},
        'settings-restart': {'edit': new, 'registry': new}})
    assert report['observations'] == expected
    return {'cases': len(CASES), 'remote_selections': 8, 'clean_processes': 2}


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True), encoding='utf-8')


def compare_visual(reference, candidate):
    """Compare saved evidence exactly. This does not override functional gates."""
    left = json.loads(Path(reference).read_text(encoding='utf-8'))
    right = json.loads(Path(candidate).read_text(encoding='utf-8'))
    names = set(left['snapshots']) | set(right['snapshots'])
    rows = {}
    for name in sorted(names):
        a = left['snapshots'].get(name)
        b = right['snapshots'].get(name)
        if not a or not b or a['status'] != 'STABLE' or b['status'] != 'STABLE':
            rows[name] = 'UNSETTLED'
        elif a['metadata'] == b['metadata'] and a['capture'] == b['capture']:
            rows[name] = 'EXACT'
        else:
            rows[name] = 'DIFFERENT'
    status = ('DIFFERENT' if any(v == 'DIFFERENT' for v in rows.values())
              else 'UNSETTLED' if not rows or any(v == 'UNSETTLED' for v in rows.values()) else 'EXACT')
    return {'status': status, 'snapshots': rows,
            'policy': 'Exact complete metadata and raw pixel hashes; no masks or tolerance.'}


def run(exe, out, root):
    assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    import winreg
    from ctypes import wintypes as W
    import P122RuntimeBaseline as g

    exe, out, root = (Path(p).resolve() for p in (exe, out, root))
    assert exe.is_file() and not out.exists(), ('invalid executable or reused report directory', exe, out)
    assert out != root and root not in out.parents and out not in root.parents, 'separate fixture/report directories required'
    out.mkdir(parents=True)
    visual_dir = out / 'visual'
    visual_dir.mkdir()
    report = {'status': 'RUNNING', 'cases': {}, 'observations': {}, 'process_exits': [],
              'remote_selections': 0, 'visual_evidence': 'visual.json'}
    visuals = {'functional_gate': False,
               'policy': 'Complete PrintWindow pixels and control metadata, without masking or tolerance.',
               'snapshots': {}}
    proc = None
    created = False
    current = None

    kernel = C.WinDLL('kernel32', use_last_error=True)
    advapi = C.WinDLL('advapi32', use_last_error=True)
    open_process = g.api(kernel, 'OpenProcess', W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
    process_id = g.api(kernel, 'GetProcessId', W.DWORD, W.HANDLE)
    close_handle = g.api(kernel, 'CloseHandle', W.BOOL, W.HANDLE)
    alloc = g.api(kernel, 'VirtualAllocEx', C.c_void_p, W.HANDLE, C.c_void_p,
                  C.c_size_t, W.DWORD, W.DWORD)
    write = g.api(kernel, 'WriteProcessMemory', W.BOOL, W.HANDLE, C.c_void_p,
                  C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t))
    free = g.api(kernel, 'VirtualFreeEx', W.BOOL, W.HANDLE, C.c_void_p, C.c_size_t, W.DWORD)
    owner_of = g.api(g.U, 'GetWindow', W.HWND, W.HWND, W.UINT)
    create_key = g.api(advapi, 'RegCreateKeyExW', W.LONG, W.HKEY, W.LPCWSTR,
                       W.DWORD, W.LPWSTR, W.DWORD, W.DWORD, C.c_void_p,
                       C.POINTER(W.HKEY), C.POINTER(W.DWORD))
    close_key = g.api(advapi, 'RegCloseKey', W.LONG, W.HKEY)

    def normalize(value):
        if isinstance(value, str):
            return value.replace(str(root), '<fixture>')
        if isinstance(value, dict):
            return {k: normalize(v) for k, v in value.items()}
        if isinstance(value, list):
            return [normalize(v) for v in value]
        return value

    def owned(hwnd):
        assert proc is not None and proc.poll() is None, ('product exited', None if proc is None else proc.returncode)
        pid = W.DWORD()
        assert g.pidof(hwnd, C.byref(pid)) and pid.value == proc.pid, ('foreign or destroyed window', hwnd, pid.value)
        return hwnd

    def top():
        assert proc is not None and proc.poll() is None, ('product exited', None if proc is None else proc.returncode)
        return [w for w in g.owned(proc.pid) if g.visible(w)]

    def controls(hwnd):
        owned(hwnd)
        result = []
        for child in g.collect(g.enumchild, hwnd):
            pid = W.DWORD()
            if g.pidof(child, C.byref(pid)) and pid.value == proc.pid and g.visible(child):
                result.append(child)
        return result

    def control(hwnd, cid, kind):
        matches = [c for c in controls(hwnd) if g.controlid(c) == cid
                   and g.txt(g.klass, c).lower() == kind.lower()]
        assert len(matches) == 1, ('control mismatch', cid, kind, matches)
        return owned(matches[0])

    def click(hwnd, cid):
        owned(hwnd)
        button = control(hwnd, cid, 'Button')
        assert g.enabled(hwnd) and g.enabled(button), ('disabled button or dialog', cid)
        # Functional command-handler qualification, not physical input routing.
        # BM_CLICK is documented to fail on inactive dialogs. An ownerless
        # picker can close without reactivating its launching Batch dialog.
        # Post exactly one normal BN_CLICKED notification with the actual
        # owned control HWND. Never retry an action or bypass outcome checks.
        assert g.post(hwnd, 0x0111, cid, button), 'BN_CLICKED notification failed'

    def text(hwnd, cid):
        return g.child_text(control(hwnd, cid, 'Edit'))

    def set_text(hwnd, cid, value):
        edit = control(hwnd, cid, 'Edit')
        buffer = C.create_unicode_buffer(str(value))
        # WM_SETTEXT is a system-marshalled message below WM_USER.
        assert g.message(edit, 0x000C, 0, C.addressof(buffer))
        assert g.child_text(edit) == str(value)

    def batch_fields(hwnd):
        return {key: text(hwnd, cid) for key, cid in FIELDS.items()}

    def dialog(caption):
        return next((w for w in top() if g.txt(g.klass, w) == '#32770'
                     and g.txt(g.title, w) == caption), None)

    def start():
        nonlocal proc
        proc = subprocess.Popen([str(exe)], cwd=root / 'work')
        return g.wait(lambda: next((w for w in top() if g.menu(w)
                                   and [r['text'] for r in g.menurows(g.menu(w))] == g.ROOTS), None),
                      'product main frame', 60)

    def close(main):
        owned(main)
        assert g.post(main, 0x0010, 0, 0), 'WM_CLOSE failed'
        proc.wait(timeout=30)
        assert proc.returncode == 0, ('product exit', proc.returncode)
        report['process_exits'].append(proc.returncode)

    def modal(main, label, caption):
        owned(main)
        assert g.enabled(main)
        command = g.lookup(g.menurows(g.menu(main)), label)
        assert g.post(main, 0x0111, command, 0)
        result = g.wait(lambda: dialog(caption), caption, 45)
        g.message(owned(result), 0)
        return result

    def dismiss(hwnd, cid, parent):
        click(hwnd, cid)
        g.wait(lambda: hwnd not in top(), 'dialog closed', 45)
        g.wait(lambda: g.enabled(owned(parent)), 'dialog owner restored', 30)
        g.message(owned(parent), 0)

    def picker(parent, button, prompt, batch):
        before = set(top())
        click(parent, button)

        def locate():
            for hwnd in top():
                if hwnd in before or g.txt(g.klass, hwnd) != '#32770':
                    continue
                children = controls(hwnd)
                if (any(g.txt(g.klass, c).lower() == 'systreeview32' for c in children)
                        and any(prompt in g.child_text(c) for c in children)):
                    return hwnd
            return None

        hwnd = g.wait(locate, prompt, 45)
        g.message(owned(hwnd), 0)
        owner = owner_of(hwnd, 4)  # GW_OWNER
        assert owner == (None if batch else parent), ('unexpected picker owner', batch, owner, parent)
        if not batch:
            assert not g.enabled(parent), 'Settings owner not disabled'
        return hwnd

    def select_folder(hwnd, path):
        """Send one owned remote UTF-16 string, never a local custom-message pointer."""
        owned(hwnd)
        value = str(path)
        payload = (value + '\0').encode('utf-16le')
        assert '\0' not in value and 2 < len(payload) <= 260 * 2
        assert path.is_dir() and root in path.parents, 'selection must be an existing local fixture'
        # Only this Popen child is eligible, with minimum memory-write/query rights.
        handle = open_process(0x1000 | 0x0008 | 0x0020, False, proc.pid)
        assert handle, ('OpenProcess', C.get_last_error())
        address = None
        in_flight = False
        try:
            assert process_id(handle) == proc.pid
            owned(hwnd)
            address = alloc(handle, None, len(payload), 0x3000, 0x04)
            assert address, ('VirtualAllocEx', C.get_last_error())
            buffer = C.create_string_buffer(payload)
            written = C.c_size_t()
            assert write(handle, address, C.addressof(buffer), len(payload), C.byref(written)), ('WriteProcessMemory', C.get_last_error())
            assert written.value == len(payload)
            owned(hwnd)
            result = C.c_size_t()
            in_flight = True
            # BFFM_SETSELECTIONW = WM_USER + 103. This value is a pointer in the
            # receiving process. SMTO_BLOCK | ABORTIFHUNG | ERRORONEXIT, 10 s.
            ok = g.send(hwnd, 0x0400 + 103, 1, address, 0x23, 10000, C.byref(result))
            if not ok:
                raise AssertionError(('BFFM_SETSELECTIONW failed', C.get_last_error()))
            in_flight = False
            report['remote_selections'] += 1
        finally:
            try:
                if in_flight:
                    # A timed-out receiver may still use the string. End only
                    # our child; process teardown releases it. Never free early.
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=10)
                elif address and proc.poll() is None:
                    assert free(handle, address, 0, 0x8000), ('VirtualFreeEx', C.get_last_error())
            finally:
                assert close_handle(handle), ('CloseHandle', C.get_last_error())
        g.message(owned(hwnd), 0)

    def accept(hwnd, parent):
        g.wait(lambda: g.enabled(control(hwnd, 1, 'Button')), 'folder OK enabled', 30)
        dismiss(hwnd, 1, parent)

    def metadata(hwnd):
        # Geometry is used only for optional evidence, never picker discovery.
        owned(hwnd)
        return {'title': g.txt(g.title, hwnd), 'class': g.txt(g.klass, hwnd),
                'rect': g.coords(g.rect, hwnd), 'client': g.coords(g.client, hwnd),
                'dpi': g.dpi(hwnd), 'enabled': bool(g.enabled(hwnd)),
                'children': [{'id': g.controlid(c), 'class': g.txt(g.klass, c),
                              'text': g.child_text(c), 'rect': g.coords(g.rect, c),
                              'visible': bool(g.visible(c)), 'enabled': bool(g.enabled(c))}
                             for c in controls(hwnd)]}

    def visual(name, hwnd):
        row = {'status': 'UNSETTLED', 'attempts': []}
        visuals['snapshots'][name] = row
        previous = None
        for attempt in range(1, 5):
            try:
                g.message(owned(hwnd), 0)
                before = metadata(hwnd)
                capture = g.capture(hwnd, visual_dir, name + '-' + str(attempt))
                after = metadata(hwnd)
                observation = {'metadata': before, 'capture': capture}
                row['attempts'].append({'attempt': attempt, 'metadata_unchanged': before == after,
                                        'capture': capture})
                row.update(observation)
                if before == after and previous == observation:
                    row['status'] = 'STABLE'
                    break
                previous = observation if before == after else None
            except Exception:
                row['attempts'].append({'attempt': attempt, 'error': traceback.format_exc()})
                previous = None
            time.sleep(0.12)

    def passed(name, observation):
        assert name in CASES and name not in report['cases'], name
        report['cases'][name] = 'PASS'
        report['observations'][name] = normalize(observation)

    def registry_path():
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, g.REG + r'\General') as key:
            value, kind = winreg.QueryValueEx(key, 'UserDbPath')
        assert kind == winreg.REG_SZ
        return value

    try:
        # Refuse an existing profile, then use the atomic disposition to avoid
        # claiming ownership if a key was created between the check and create.
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, g.REG):
                pass
        except FileNotFoundError:
            pass
        else:
            raise AssertionError('existing JPEGsnoop profile: refuse to touch')
        key = W.HKEY()
        disposition = W.DWORD()
        status = create_key(W.HKEY(-2147483647), g.REG, 0, None, 0,
                            winreg.KEY_READ | winreg.KEY_WRITE, None,
                            C.byref(key), C.byref(disposition))
        assert status == 0, ('RegCreateKeyExW', status)
        try:
            assert disposition.value == 1, 'JPEGsnoop profile appeared concurrently: refuse to touch'
            created = True
        finally:
            assert close_key(key) == 0

        root.mkdir(parents=True, exist_ok=True)
        seed_dir = out / 'seed'
        seed_dir.mkdir()
        seed = g.seed_database(SOURCE, seed_dir)
        payload = (seed_dir / seed['name']).read_bytes()
        old_db, new_db = root / 'database old', root / 'database_Новая_数据'
        initial = dict(zip(KEYS, (root / 'input_Тест_数据', root / 'logs spaces', root / 'recovered_é')))
        alternate = dict(zip(KEYS, (root / 'other input_資料', root / 'other logs_тест', root / 'other recovered_ñ')))
        for path in (old_db, new_db, root / 'work', *initial.values(), *alternate.values()):
            path.mkdir(exist_ok=True)
            assert path.is_dir() and not path.is_symlink()
        for path in (old_db, new_db):
            target = path / seed['name']
            if target.exists():
                assert target.read_bytes() == payload, 'unexpected pre-existing database bytes'
            else:
                target.write_bytes(payload)
            assert set(p.name for p in path.iterdir()) == {seed['name']}
        assert all(not any(p.iterdir()) for p in (*initial.values(), *alternate.values()))
        old_value, new_value = str(old_db) + '\\', str(new_db)
        report['fixture'] = {'database': seed, 'initial': normalize({k: str(v) for k, v in initial.items()}),
                             'alternate': normalize({k: str(v) for k, v in alternate.items()}),
                             'old_database': normalize(old_value), 'new_database': normalize(new_value)}
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\General') as key:
            for name, value in (('EulaAccepted', 1), ('UpdateAuto', 0), ('DbSubmitNet', 0)):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            winreg.SetValueEx(key, 'UserDbPath', 0, winreg.REG_SZ, old_value)

        main = start()
        batch = modal(main, 'Batch Process...', 'Batch Processing')
        for name, path in initial.items():
            set_text(batch, FIELDS[name], path)
        expected = {k: str(v) for k, v in initial.items()}
        assert batch_fields(batch) == expected
        visual('batch', batch)
        for name in KEYS:
            current = 'batch-' + name + '-cancel'
            chooser = picker(batch, BUTTONS[name], PROMPTS[name], True)
            if name == 'src':
                visual('batch-picker', chooser)
            dismiss(chooser, 2, batch)
            assert batch_fields(batch) == expected
            passed(current, batch_fields(batch))
        # Preserve the original baseline order: source acceptance also changes logs.
        for name in ('dst', 'extract', 'src'):
            current = 'batch-' + name + '-accept-initial'
            chooser = picker(batch, BUTTONS[name], PROMPTS[name], True)
            accept(chooser, batch)
            if name == 'src':
                expected['dst'] = expected['src']
            assert batch_fields(batch) == expected
            passed(current, batch_fields(batch))
        for name in KEYS:
            current = 'batch-' + name + '-accept-selected'
            chooser = picker(batch, BUTTONS[name], PROMPTS[name], True)
            select_folder(chooser, alternate[name])
            accept(chooser, batch)
            expected[name] = str(alternate[name])
            if name == 'src':
                expected['dst'] = expected['src']
            assert batch_fields(batch) == expected
            passed(current, batch_fields(batch))
        for name in KEYS:
            current = 'batch-' + name + '-cancel-selected'
            chooser = picker(batch, BUTTONS[name], PROMPTS[name], True)
            select_folder(chooser, initial[name])
            dismiss(chooser, 2, batch)
            assert batch_fields(batch) == expected
            passed(current, batch_fields(batch))
        dismiss(batch, 2, main)
        g.wait(lambda: g.enabled(main), 'Batch returned control', 30)

        settings = modal(main, 'Configuration...', 'JPEGsnoop Configuration')
        assert text(settings, 1000) == old_value == registry_path()
        visual('settings', settings)
        current = 'settings-db-cancel'
        chooser = picker(settings, 1001, 'Please select folder for User Database', False)
        visual('settings-picker', chooser)
        dismiss(chooser, 2, settings)
        assert text(settings, 1000) == old_value == registry_path()
        passed(current, {'edit': text(settings, 1000), 'registry': registry_path()})

        current = 'settings-db-accept'
        chooser = picker(settings, 1001, 'Please select folder for User Database', False)
        select_folder(chooser, new_db)
        accept(chooser, settings)
        assert text(settings, 1000) == new_value and registry_path() == old_value
        visual('settings-selected', settings)
        passed(current, {'edit': text(settings, 1000), 'registry': registry_path()})
        current = 'settings-dialog-cancel'
        dismiss(settings, 2, main)
        assert registry_path() == old_value
        settings = modal(main, 'Configuration...', 'JPEGsnoop Configuration')
        assert text(settings, 1000) == old_value
        passed(current, {'edit_after_reopen': text(settings, 1000), 'registry': registry_path()})

        current = 'settings-save-persist'
        chooser = picker(settings, 1001, 'Please select folder for User Database', False)
        select_folder(chooser, new_db)
        accept(chooser, settings)
        assert text(settings, 1000) == new_value and registry_path() == old_value
        dismiss(settings, 1, main)  # Actual Configuration Save.
        g.wait(lambda: g.enabled(main) and registry_path() == new_value, 'saved UserDbPath', 30)
        passed(current, {'registry': registry_path(), 'type': 'REG_SZ'})
        current = 'settings-reopen'
        settings = modal(main, 'Configuration...', 'JPEGsnoop Configuration')
        assert text(settings, 1000) == new_value == registry_path()
        visual('settings-reopen', settings)
        passed(current, {'edit': text(settings, 1000), 'registry': registry_path()})
        dismiss(settings, 2, main)
        close(main)

        current = 'settings-restart'
        assert registry_path() == new_value
        main = start()
        settings = modal(main, 'Configuration...', 'JPEGsnoop Configuration')
        assert text(settings, 1000) == new_value == registry_path()
        visual('settings-restart', settings)
        passed(current, {'edit': text(settings, 1000), 'registry': registry_path()})
        dismiss(settings, 2, main)
        close(main)
        assert report['process_exits'] == [0, 0]
        assert report['remote_selections'] == 8
        assert all((p / seed['name']).read_bytes() == payload for p in (old_db, new_db))
        assert all(set(f.name for f in p.iterdir()) == {seed['name']} for p in (old_db, new_db))
        assert all(not any(p.iterdir()) for p in (*initial.values(), *alternate.values()))
        assert set(report['cases']) == set(CASES) and all(v == 'PASS' for v in report['cases'].values())
        report['status'] = 'PASS'
        report['scope'] = SCOPE
        report['dispatch'] = DISPATCH
        verify(report)
        return report
    except BaseException:
        report['status'] = 'FAIL'
        report['failed_case'] = current
        report['error'] = traceback.format_exc()
        raise
    finally:
        try:
            if proc is not None and proc.poll() is None:
                try:
                    report['windows_on_failure'] = [
                        {'class': g.txt(g.klass, w), 'title': g.txt(g.title, w),
                         'children': [{'id': g.controlid(c), 'class': g.txt(g.klass, c),
                                       'text': g.child_text(c)} for c in controls(w)]}
                        for w in top()]
                except Exception:
                    report['diagnostic_error'] = traceback.format_exc()
                finally:
                    proc.kill()
                    proc.wait(timeout=10)
            if created:
                g.erase(g.REG)
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, g.REG):
                        pass
                except FileNotFoundError:
                    pass
                else:
                    raise AssertionError('temporary JPEGsnoop profile was not removed')
        except BaseException:
            report['status'] = 'FAIL'
            report['cleanup_error'] = traceback.format_exc()
            raise
        finally:
            save(out / 'visual.json', visuals)
            save(out / 'gui.json', report)
            save(out / 'functional.json', report)
