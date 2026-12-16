#!/usr/bin/env python3
"""One fixed, non-qualifying observation of three retained ordinary GUI EXEs.

No product is built or modified. This controller uses ordinary menu/control
messages and an external creation-handle-bound sampler. All outcomes, including
completion, remain DIAGNOSTIC_ONLY / UNRESOLVED. Existing P6 gates are untouched.
"""
from __future__ import annotations
import argparse
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import stat
import struct
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PLAN_FILE = ROOT / 'tests/P6ProfilerDiagnosticPlan.json'
NEW_PATHS = (
    '.github/workflows/p6-retained-profiler-diagnostic.yml',
    'docs/P6_RETAINED_PROFILER_DIAGNOSTIC.md',
    'tests/P6ProfilerDiagnostic.py', 'tests/P6ProfilerDiagnosticPlan.json',
    'tests/P6ProfilerThreadSampler.cpp',
)
FIXED_NAMES = ('historical-instrumented', 'current-instrumented', 'current-off')


def identity(data):
    return {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def file_info(path):
    digest = hashlib.sha256(); size = 0
    with Path(path).open('rb') as stream:
        while chunk := stream.read(1024**2): size += len(chunk); digest.update(chunk)
    return {'bytes': size, 'sha256': digest.hexdigest()}


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False) + '\n', encoding='utf-8')


def manifest(folder):
    folder = Path(folder)
    return {p.relative_to(folder).as_posix(): file_info(p) for p in sorted(folder.rglob('*')) if p.is_file()}


def plan():
    result = load(PLAN_FILE)
    assert result['schema'] == 1 and result['status'] == 'DIAGNOSTIC_ONLY'
    assert result['acceptance'] == 'UNRESOLVED' and result['release_ready'] is False and result['profile_adoption'] is False
    assert result['base_commit'] == '94077311ba485d235407f681093cbe6f2c3679c4'
    assert (result['observation_seconds'], result['sample_period_ms'], result['sample_slots'], result['per_role_repetitions']) == (60, 1000, 60, 1)
    assert (result['workers'], result['formats'], result['repair'], result['recurse']) == (1, '*', False, True)
    assert (result['input_files'], result['active_inputs']) == (130, 129)
    assert tuple(row['name'] for row in result['roles']) == FIXED_NAMES
    assert result['original_runtime_available'] is False
    assert result['limits'] == {'desktop_seconds': 180, 'outer_seconds': 210, 'sampler_join_seconds': 10, 'process_join_seconds': 10}
    return result


def git(*arguments):
    return subprocess.check_output(['git', *arguments], cwd=ROOT, text=True).strip()


def source_binding(expected):
    head = git('rev-parse', 'HEAD')
    assert head == os.environ['GITHUB_SHA'] and re.fullmatch(r'[0-9a-f]{40}', head)
    assert os.environ['GITHUB_REPOSITORY'] == expected['repository']
    assert os.environ['GITHUB_REF'] == 'refs/heads/' + expected['branch']
    assert os.environ['GITHUB_EVENT_NAME'] in ('push', 'workflow_dispatch')
    assert os.environ['GITHUB_RUN_ATTEMPT'] == '1', 'this fixed diagnostic is not retried'
    assert not git('status', '--porcelain', '--untracked-files=no')
    changes = git('diff', '--name-status', expected['base_commit'], head).splitlines()
    assert sorted(changes) == sorted('A\t' + path for path in NEW_PATHS), changes
    tracked = git('ls-files').splitlines()
    assert set(NEW_PATHS).issubset(tracked)
    files = {name: file_info(ROOT / name) for name in tracked if (ROOT / name).is_file()}
    assert files['tests/P6NativeProductPgo.py'] == expected['ordinary_p6_source']
    assert files['tests/NativeUiDesktopRunner.cpp'] == expected['controller_source']
    assert files['source/VideoRecovery.cpp'] == expected['source_video']
    return {'repository': os.environ['GITHUB_REPOSITORY'], 'commit': head,
            'run_id': int(os.environ['GITHUB_RUN_ID']), 'attempt': 1,
            'workflow_ref': os.environ['GITHUB_WORKFLOW_REF'], 'tree': git('rev-parse', 'HEAD^{tree}'),
            'base_commit': expected['base_commit'], 'files': files}


def api(path, token, expected):
    request = urllib.request.Request('https://api.github.com/repos/' + expected['repository'] + path,
        headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
                 'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'JPEGSnoop-retained-profiler-diagnostic'})
    with urllib.request.urlopen(request, timeout=30) as response: return json.load(response)


def download(name, root, expected):
    pin = expected['artifacts'][name]; token = os.environ['GITHUB_TOKEN']
    run = api('/actions/runs/' + str(pin['run']), token, expected)
    assert run['id'] == pin['run'] and run['head_sha'] == pin['commit'] and run['status'] == 'completed'
    assert run['head_branch'] == 'P7_Final_Candidate' and run['run_attempt'] == 1 and run['event'] == 'push'
    assert run['repository']['full_name'] == expected['repository']
    artifact = api('/actions/artifacts/' + str(pin['id']), token, expected)
    assert artifact['id'] == pin['id'] and not artifact['expired'] and artifact['name'] == 'final-profile-x64'
    assert artifact['size_in_bytes'] == pin['bytes'] and artifact['digest'] == 'sha256:' + pin['sha256']
    assert artifact['workflow_run']['id'] == pin['run'] and artifact['workflow_run']['head_sha'] == pin['commit']
    assert artifact['workflow_run']['head_branch'] == 'P7_Final_Candidate'
    save(root / 'api-run.json', run); save(root / 'api-artifact.json', artifact)
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, request, response, code, message, headers, new_url): return None
    request = urllib.request.Request(f'https://api.github.com/repos/{expected["repository"]}/actions/artifacts/{pin["id"]}/zip',
        headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
                 'X-GitHub-Api-Version': '2022-11-28'})
    try:
        response = urllib.request.build_opener(NoRedirect).open(request, timeout=30)
    except urllib.error.HTTPError as error:
        assert error.code == 302, ('artifact redirect', error.code)
        location = error.headers['Location']; error.close()
    else:
        response.close(); raise AssertionError('expected documented storage redirect')
    address = urllib.parse.urlsplit(location)
    assert address.scheme == 'https' and not address.username and not address.password
    assert address.hostname and (address.hostname.endswith('.blob.core.windows.net') or address.hostname.endswith('.githubusercontent.com'))
    target = root / 'artifact.zip'; count = 0
    # Only the GitHub API request receives the token; never the signed storage request.
    with urllib.request.urlopen(location, timeout=30) as response, target.open('xb') as stream:
        while chunk := response.read(1024**2):
            count += len(chunk); assert count <= pin['bytes']; stream.write(chunk)
    assert file_info(target) == {key: pin[key] for key in ('bytes', 'sha256')}
    return target


def pe(raw):
    assert raw[:2] == b'MZ'
    at, = struct.unpack_from('<I', raw, 0x3c)
    assert raw[at:at + 4] == b'PE\0\0'
    machine, sections = struct.unpack_from('<HH', raw, at + 4)
    optional, = struct.unpack_from('<H', raw, at + 20)
    assert machine == 0x8664 and struct.unpack_from('<H', raw, at + 24)[0] == 0x20b
    base, = struct.unpack_from('<Q', raw, at + 48)
    image_size, = struct.unpack_from('<I', raw, at + 80)
    ranges = []
    for index in range(sections):
        row = at + 24 + optional + 40 * index
        virtual_size, rva, size, offset = struct.unpack_from('<IIII', raw, row + 8)
        assert offset + size <= len(raw)
        ranges.append((rva, virtual_size, offset, size))
    return base, image_size, ranges


def body(raw, role):
    _, image_size, ranges = pe(raw)
    start, size = role['carve_rva'], role['carve_body']['bytes']
    assert start + size <= image_size
    found = [raw[offset + start - rva:offset + start - rva + size] for rva, _, offset, count in ranges
             if rva <= start and start + size <= rva + count]
    assert len(found) == 1 and identity(found[0]) == role['carve_body']
    probes = [[at, struct.unpack_from('<i', found[0], at + 5)[0]] for at in range(size - 8)
              if found[0][at:at + 5] == b'\xf0\x49\xff\x84\x24'] if role['probe_count'] else []
    assert probes == role['probes_offset_displacement'] and len(probes) == role['probe_count']
    assert not role['profile_vector_slot_rva'] or role['profile_vector_slot_rva'] + 8 <= image_size
    return found[0]


def prepare(archives, root, expected):
    assert set(archives) == {'historical', 'current'}
    prepared = {'status': 'PREPARED_NOT_EXECUTED', 'plan': file_info(PLAN_FILE), 'artifacts': {}, 'roles': {}, 'fixture': {}}
    fixture = None; inputs = None
    for name in ('current', 'historical'):
        pin = expected['artifacts'][name]; archive = archives[name]
        assert file_info(archive) == {key: pin[key] for key in ('bytes', 'sha256')}
        destination = root / 'retained' / name; destination.mkdir(parents=True, exist_ok=False)
        with zipfile.ZipFile(archive) as bundle:
            rows = bundle.infolist()
            assert len(rows) == pin['members'] and len({row.filename for row in rows}) == len(rows)
            assert sum(row.file_size for row in rows) == pin['uncompressed_bytes']
            for row in rows:
                path = PurePosixPath(row.filename)
                assert not path.is_absolute() and '..' not in path.parts and '\\' not in row.filename and ':' not in row.filename
                assert not stat.S_ISLNK(row.external_attr >> 16)
            assert bundle.testzip() is None
            report = json.loads(bundle.read('report.json')); sources = json.loads(bundle.read('sources.json'))
            assert report['commit'] == pin['commit'] and report['arch'] == 'x64' and report['status'] == pin['report_status']
            assert sources['source/VideoRecovery.cpp'] == expected['source_video']
            if name == 'current':
                for path, value in sources.items():
                    assert file_info(ROOT / path) == value, ('current retained source differs', path)
            members = {'report.json', 'sources.json', 'INSTRUMENT-commands.txt', 'INSTRUMENT-responses.txt',
                       'INSTRUMENT-compiler.json', 'OFF-compiler.json', 'OFF-commands.txt', 'OFF-responses.txt',
                       'training/jpeg-1/observation.json', 'training/jpeg-1/training-progress.jsonl'}
            for role in expected['roles']:
                if role['artifact'] != name: continue
                raw = bundle.read(role['exe_member']); mapping = bundle.read(role['map_member'])
                assert identity(raw) == role['exe'] and identity(mapping) == role['map']
                code = body(raw, role)
                symbols = re.findall(rb'\b([0-9A-Fa-f]{16})\s+f\s+', mapping)
                assert f'{0x140000000 + role["carve_rva"]:016x}'.encode() in {symbol.lower() for symbol in symbols}
                folder = root / 'executables' / role['name']; folder.mkdir(parents=True, exist_ok=False)
                (folder / 'JPEGsnoop.exe').write_bytes(raw)
                (destination / role['map_member']).write_bytes(mapping)
                (folder / 'static-CarveFile.bin').write_bytes(code)
                prepared['roles'][role['name']] = {'exe': role['exe'], 'map': role['map'], 'carve_body': role['carve_body'],
                    'probes': role['probe_count'], 'source_artifact': pin['id']}
            for member in sorted(members):
                target = destination / member; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(bundle.read(member))
            commands = bundle.read('INSTRUMENT-commands.txt').decode('utf-8-sig')
            responses = bundle.read('INSTRUMENT-responses.txt').decode('utf-8-sig')
            assert len(re.findall('/GENPROFILE:', commands, re.I)) == 1
            assert '/GENPROFILE:EXACT,COUNTER32,PGD=' in commands.upper()
            assert not re.search('/(?:GENPROFILE|FASTGENPROFILE|POGO)', responses, re.I)
            raw_fixture = bundle.read(expected['fixture_member']); current_fixture = json.loads(raw_fixture)
            if name == 'current':
                assert identity(raw_fixture) == expected['fixture']; fixture = current_fixture['jpeg']
                assert len(fixture['inputs']) == 130 and fixture['input_count'] == 129 and fixture['positive_inputs'] == 128
                assert fixture['inputs']['empty.bin'] == identity(b'') and fixture['inputs']['no-signature.bin'] == identity(b'5' * 8192)
                assert len(fixture['streams']) == 128
                inputs = root / 'inputs'; inputs.mkdir(exist_ok=False)
            assert current_fixture['jpeg'] == fixture, 'historical and current retained JPEG corpora differ'
            for filename, value in fixture['inputs'].items():
                assert PurePosixPath(filename).name == filename
                raw = bundle.read('training-input/jpeg/' + filename); assert identity(raw) == value
                if name == 'current': (inputs / filename).write_bytes(raw)
                else: assert (inputs / filename).read_bytes() == raw
            (destination / 'fixtures.json').write_bytes(raw_fixture)
            prepared['artifacts'][name] = {'pin': pin, 'all_crc_checked': True, 'retained_files': manifest(destination)}
    assert inputs is not None and manifest(inputs) == fixture['inputs']
    prepared['fixture'] = fixture; save(root / 'preparation.json', prepared)
    return prepared


def command(arguments, log, timeout=180):
    save(log.with_suffix(log.suffix + '.command.json'), list(map(str, arguments)))
    with log.open('wb') as stream:
        result = subprocess.run(list(map(str, arguments)), cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, timeout=timeout)
    assert result.returncode == 0, (arguments, result.returncode, log)


def build_tools(root, expected):
    output = root / 'tools'; output.mkdir()
    tools = {}
    for name, source in (('NativeUiDesktopRunner', 'tests/NativeUiDesktopRunner.cpp'),
                         ('P6ProfilerThreadSampler', 'tests/P6ProfilerThreadSampler.cpp')):
        exe = output / (name + '.exe')
        command(['cl.exe', '/nologo', '/std:c++latest', '/EHsc', '/W4', '/WX', '/MT', '/utf-8',
                 '/permissive-', '/O2', ROOT / source, '/Fo' + str(output / (name + '.obj')),
                 '/Fe' + str(exe), '/link', '/INCREMENTAL:NO', '/MACHINE:X64', 'User32.lib', 'Advapi32.lib'],
                output / (name + '-build.log'))
        pe(exe.read_bytes()); tools[name] = {'source': file_info(ROOT / source), 'exe': file_info(exe)}
    assert tools['NativeUiDesktopRunner']['source'] == expected['controller_source']
    save(output / 'identities.json', tools)
    return tools


def version(path):
    dll = C.WinDLL('version', use_last_error=True)
    size_call = dll.GetFileVersionInfoSizeW; size_call.argtypes = [W.LPCWSTR, C.POINTER(W.DWORD)]; size_call.restype = W.DWORD
    read = dll.GetFileVersionInfoW; read.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, W.LPVOID]; read.restype = W.BOOL
    query = dll.VerQueryValueW; query.argtypes = [W.LPCVOID, W.LPCWSTR, C.POINTER(W.LPVOID), C.POINTER(W.UINT)]; query.restype = W.BOOL
    ignored = W.DWORD(); size = size_call(str(path), C.byref(ignored)); assert 0 < size < 1024**2
    data = C.create_string_buffer(size); assert read(str(path), 0, size, data)
    pointer = W.LPVOID(); length = W.UINT(); assert query(data, '\\', C.byref(pointer), C.byref(length)) and length.value >= 52
    words = (W.DWORD * 13).from_address(pointer.value); assert words[0] == 0xfeef04bd
    def split(high, low): return [high >> 16, high & 65535, low >> 16, low & 65535]
    return {'file_version': split(words[2], words[3]), 'product_version': split(words[4], words[5])}


def choose_runtime(root):
    install = Path(os.environ['VCToolsInstallDir']).resolve()
    candidates = []
    for path in sorted(install.rglob('pgort140.dll')):
        try: pe(path.read_bytes())
        except AssertionError: continue
        candidates.append({'path': str(path), **file_info(path), **version(path)})
    assert candidates, 'current MSVC has no x64 pgort140.dll'
    chosen = candidates[0]
    destination = root / 'runtime'; destination.mkdir()
    shutil.copyfile(chosen['path'], destination / 'pgort140.dll')
    assert file_info(destination / 'pgort140.dll') == {key: chosen[key] for key in ('bytes', 'sha256')}
    record = {'selection': 'first sorted x64 PE pgort140.dll inside actual VCToolsInstallDir', 'candidates': candidates,
              'chosen': chosen, 'historical_runtime_available': False, 'common_for_both_instrumented_roles': True,
              'toolchain': {key: os.environ.get(key) for key in ('VCToolsInstallDir', 'VCToolsVersion', 'VisualStudioVersion', 'WindowsSDKVersion')},
              'host': {'platform': platform.platform(), 'win32_ver': platform.win32_ver(), 'machine': platform.machine(),
                       'processor': platform.processor(), 'cpu_count': os.cpu_count(), 'python': sys.version},
              'tools': {name: {'path': str(Path(shutil.which(name)).resolve()),
                               **file_info(Path(shutil.which(name))), **version(Path(shutil.which(name)))}
                        for name in ('cl.exe', 'link.exe')}}
    save(root / 'runtime.json', record); return record


def native_api():
    kernel = C.WinDLL('kernel32', use_last_error=True)
    declarations = {
        'GetCurrentProcess': (W.HANDLE, []), 'GetProcessId': (W.DWORD, [W.HANDLE]),
        'GetTickCount64': (C.c_ulonglong, []),
        'GetProcessTimes': (W.BOOL, [W.HANDLE] + [C.POINTER(W.FILETIME)] * 4),
        'DuplicateHandle': (W.BOOL, [W.HANDLE, W.HANDLE, W.HANDLE, C.POINTER(W.HANDLE), W.DWORD, W.BOOL, W.DWORD]),
        'CreateEventW': (W.HANDLE, [W.LPVOID, W.BOOL, W.BOOL, W.LPCWSTR]),
        'SetEvent': (W.BOOL, [W.HANDLE]), 'CloseHandle': (W.BOOL, [W.HANDLE]),
    }
    for name, (restype, argtypes) in declarations.items():
        function = getattr(kernel, name); function.restype = restype; function.argtypes = argtypes
    return kernel


def process_times(kernel, process):
    times = [W.FILETIME() for _ in range(4)]
    assert kernel.GetProcessId(int(process._handle)) == process.pid
    assert kernel.GetProcessTimes(int(process._handle), *(C.byref(value) for value in times))
    return [(value.dwHighDateTime << 32) | value.dwLowDateTime for value in times]


def start_sampler(process, start_tick, index, exe, sampler_exe, out, kernel):
    out.mkdir(parents=True, exist_ok=False)
    times = process_times(kernel, process)
    event = kernel.CreateEventW(None, True, False, None); assert event
    handles = []; owner = kernel.GetCurrentProcess(); child = None
    try:
        for handle, access in ((int(process._handle), 0x100410), (event, 0x100000)):
            copied = W.HANDLE()
            assert kernel.DuplicateHandle(owner, handle, owner, C.byref(copied), access, True, 0)
            handles.append(copied.value)
        startup = subprocess.STARTUPINFO(); startup.lpAttributeList = {'handle_list': handles}
        args = [str(sampler_exe), str(index), str(handles[0]), str(process.pid), str(times[0]),
                str(start_tick), str(handles[1]), str(exe), str(out)]
        with (out.parent / 'sampler-stdout.log').open('wb') as stdout, (out.parent / 'sampler-stderr.log').open('wb') as stderr:
            child = subprocess.Popen(args, stdout=stdout, stderr=stderr, startupinfo=startup, close_fds=True)
        record = {'arguments': args, 'pid': child.pid, 'target_pid': process.pid, 'target_times_at_launch': times, 'target_exit_time_valid_at_launch': False,
                  'start_tick_ms': start_tick, 'handle_origin': 'DuplicateHandle of Popen creation handle',
                  'process_access': 0x100410, 'stop_access': 0x100000, 'sampler': file_info(sampler_exe)}
        save(out.parent / 'sampler-launch.json', record)
        return child, event, record
    except BaseException:
        if child is not None:
            # A launched sampler may own a suspension. Join target first.
            if process.poll() is None: process.kill()
            process.wait(timeout=10)
            if child.poll() is None: child.kill()
            child.wait(timeout=10)
        kernel.CloseHandle(event)
        raise
    finally:
        for handle in handles: assert kernel.CloseHandle(handle)


def diagnostic_log(g, window, allow_empty):
    """Observe an empty startup log without weakening the shared strict reader."""
    views = [handle for handle in g.collect(g.enumchild, window) if g.iswindow(handle) and g.visible(handle)
             and g.txt(g.klass, handle).upper() == 'RICHEDIT50W' and g.controlid(handle) == 59648]
    assert len(views) <= 1, ('diagnostic analysis view count', len(views))
    if not views:
        assert allow_empty, 'missing analysis view after worker start'
        return '', {'hwnd': None, 'length': None, 'startup_empty_allowed': True}
    handle = views[0]; length = g.message(handle, 0x000e)
    assert 0 <= length < 4 * 1024**2, ('diagnostic analysis text length', length)
    observed = {'hwnd': handle, 'length': length, 'startup_empty_allowed': allow_empty}
    if length == 0:
        assert allow_empty, 'empty analysis text after worker start'
        return '', observed
    return g.full_analysis_text(window), observed


def window_identity(g, handle):
    """Retain both liveness reads around the actual owner query."""
    before = bool(g.iswindow(handle)); owner = W.DWORD()
    C.set_last_error(0)
    thread = int(g.pidof(handle, C.byref(owner)))
    error = C.get_last_error() if not thread else 0
    return {'is_window': before, 'owner_pid': int(owner.value), 'owner_thread': thread,
            'owner_query_error': error, 'is_window_after_owner_query': bool(g.iswindow(handle))}


def checked_window_owner(identity, pid):
    assert all(type(identity[key]) is bool for key in ('is_window', 'is_window_after_owner_query'))
    assert all(type(identity[key]) is int for key in ('owner_pid', 'owner_thread', 'owner_query_error'))
    assert identity['owner_pid'] in (0, pid), ('window changed live owner', identity, pid)
    assert identity['owner_query_error'] in (0, 1400), ('window owner query failed', identity)
    assert identity['is_window'] or not identity['is_window_after_owner_query'], ('dead HWND became live', identity)
    if identity['is_window_after_owner_query']:
        assert identity['owner_pid'] == pid and identity['owner_thread'] > 0, ('unproved live window owner', identity)
        assert identity['owner_query_error'] == 0, identity


class WindowReadError(RuntimeError):
    def __init__(self, handle, operation, error):
        self.handle, self.operation, self.error = handle, operation, int(error)
        super().__init__(handle, operation, self.error)


def live_windows(g, pid, result):
    """One observation, with every enumerated row retained even if it dies.

    Only exact ERROR_INVALID_WINDOW_HANDLE with a following dead-HWND proof is
    a recorded lifecycle event. There is no retry, fake rectangle, or skipped
    row. All other API errors and any live owner change remain fatal.
    """
    result['enumerated_windows'] = g.owned(pid); result['windows'] = []

    def read_text(handle, function, operation, empty_allowed):
        buffer = C.create_unicode_buffer(1024); C.set_last_error(0)
        copied = function(handle, buffer, len(buffer)); error = C.get_last_error()
        if not copied and (error or not empty_allowed): raise WindowReadError(handle, operation, error)
        return buffer.value

    def read(handle, destination, child=False):
        row = {'hwnd': handle, 'children': []} if not child else {'hwnd': handle}
        row['lifecycle_state'] = 'incomplete'; destination.append(row)
        try:
            row['before'] = window_identity(g, handle)
            checked_window_owner(row['before'], pid)
            if not row['before']['is_window_after_owner_query']:
                row['lifecycle_state'] = 'destroyed_before_read'
                return row
            row.update(title=read_text(handle, g.title, 'GetWindowTextW', True),
                       **{'class': read_text(handle, g.klass, 'GetClassNameW', False)},
                       visible=bool(g.visible(handle)), enabled=bool(g.enabled(handle)))
            rectangle = W.RECT(); C.set_last_error(0)
            if not g.rect(handle, C.byref(rectangle)):
                raise WindowReadError(handle, 'GetWindowRect', C.get_last_error())
            row['rect'] = [rectangle.left, rectangle.top, rectangle.right, rectangle.bottom]
            if child:
                row['id'] = g.controlid(handle)
                text = C.create_unicode_buffer(2048); copied = g.P(); C.set_last_error(0)
                if not g.send(handle, 0x000d, len(text), C.addressof(text), 2, 1000, C.byref(copied)):
                    raise WindowReadError(handle, 'SendMessageTimeoutW(WM_GETTEXT)', C.get_last_error())
                row['text'] = text.value
            else:
                menu = g.menu(handle)
                if menu:
                    C.set_last_error(0)
                    if g.count(menu) < 0: raise WindowReadError(handle, 'GetMenuItemCount', C.get_last_error())
                row['menu'] = g.menurows(menu) if menu else []
                row['enumerated_children'] = g.collect(g.enumchild, handle)
                for nested in row['enumerated_children']:
                    read(nested, row['children'], True)
            row['lifecycle_state'] = 'stable'
            return row
        except WindowReadError as error:
            row['lifecycle_state'] = 'error'
            row['api_error'] = {'hwnd': error.handle, 'operation': error.operation, 'win32_error': error.error}
            if error.handle != handle: raise
            proof = window_identity(g, handle); row['error_readback'] = proof
            checked_window_owner(proof, pid)
            if error.error == 1400 and not proof['is_window'] and not proof['is_window_after_owner_query']:
                row['lifecycle_state'] = 'destroyed_during_read'
                return row
            raise
        except BaseException as error:
            row['lifecycle_state'] = 'error'; row['exception'] = repr(error)
            raise
        finally:
            row['after'] = window_identity(g, handle)
            # The row was appended before any API read, including child reads.
            # A fatal assertion cannot remove the offending partial record.
            try:
                checked_window_owner(row['after'], pid)
                if row.get('lifecycle_state') == 'stable':
                    if not row['after']['is_window_after_owner_query']:
                        row['lifecycle_state'] = 'destroyed_after_read'
                    else:
                        assert row['before']['owner_thread'] == row['after']['owner_thread'], 'live window thread changed'
                if row.get('lifecycle_state') in ('destroyed_before_read', 'destroyed_during_read'):
                    assert not row['after']['is_window_after_owner_query'], 'destroyed HWND became live during the read'
            except BaseException as error:
                row['lifecycle_state'] = 'error'; row['after_error'] = repr(error); raise

    for handle in result['enumerated_windows']: read(handle, result['windows'])


def verify_scene_lifecycle(report, attempts):
    """Bind the one-shot live records; a destroyed row is never a substitute."""
    assert attempts == report['scene_attempts']
    assert [scene['scene_index'] for scene in attempts] == list(range(len(attempts)))
    pid, creation = report['pid'], report['creation_times'][0]

    def process(proof):
        assert proof['pid'] == pid and proof['creation_filetime'] == creation
        assert len(proof['times']) == 4 and proof['times'][0] == creation
        assert type(proof['alive']) is bool and type(proof['exit_time_valid']) is bool
        assert proof['tick_ms'] >= report['start_tick_ms']
        if proof['exit_time_valid']:
            assert proof['alive'] is False and proof['times'][1] >= creation

    def windows(handles, rows, failed):
        assert len(handles) == len(set(handles)) and all(type(h) is int and h > 0 for h in handles)
        assert [row['hwnd'] for row in rows] == handles[:len(rows)]
        if not failed: assert len(rows) == len(handles)
        for row in rows:
            state = row['lifecycle_state']
            assert state in ('stable', 'destroyed_before_read', 'destroyed_during_read', 'destroyed_after_read', 'error', 'incomplete')
            if state in ('error', 'incomplete'):
                assert failed
            else:
                before, after = row['before'], row['after']
                checked_window_owner(before, pid); checked_window_owner(after, pid)
                if state == 'stable':
                    assert before['is_window_after_owner_query'] and after['is_window_after_owner_query']
                    assert before['owner_thread'] == after['owner_thread']
                else:
                    assert after['is_window_after_owner_query'] is False
                    if state == 'destroyed_before_read':
                        assert before['is_window_after_owner_query'] is False and 'rect' not in row
                    elif state == 'destroyed_during_read':
                        assert row['api_error']['hwnd'] == row['hwnd'] and row['api_error']['win32_error'] == 1400
                        checked_window_owner(row['error_readback'], pid)
                        assert row['error_readback']['is_window'] is False
                        assert row['error_readback']['is_window_after_owner_query'] is False
            if 'enumerated_children' in row:
                windows(row['enumerated_children'], row['children'], failed)

    for scene in attempts:
        process(scene['process_before'])
        failed = bool(scene.get('error') or scene.get('process_after_error'))
        if failed: assert report['status'] == 'DIAGNOSTIC_ERROR'
        if 'process_after' in scene:
            process(scene['process_after'])
            assert scene['tick_ms'] <= scene['process_before']['tick_ms'] <= scene['process_after']['tick_ms']
            assert scene['process_before']['alive'] or not scene['process_after']['alive']
        else: assert failed
        if scene['dynamic_window_reader']:
            windows(scene['enumerated_windows'], scene['windows'], failed)
    for scene in report.get('samples', []) + [report[key] for key in (
            'initial_scene', 'batch_start_scene', 'final_scene', 'failure_scene') if key in report]:
        assert {key: value for key, value in scene.items() if key != 'meter'} == attempts[scene['scene_index']]
    if 'setup_teardown' in report:
        setup = report['setup_teardown']; handles = setup['hwnds']
        assert len(handles) == len(set(handles)) == 3
        initial = {row['hwnd'] for row in report['initial_scene']['windows']}
        setup_windows = report['batch_start_scene']['windows']
        dialogs = [row['hwnd'] for row in setup_windows if row['class'] == '#32770' and row['title'] == 'Batch Processing']
        combos = [row['hwnd'] for row in setup_windows if row['class'] == 'ComboLBox' and row['hwnd'] not in initial]
        assert len(dialogs) == 1 and len(combos) == 2 and handles == dialogs + combos
        assert set(setup['before']) == {str(h) for h in handles}
        for proof in setup['before'].values():
            checked_window_owner(proof, pid)
            assert proof['is_window'] and proof['is_window_after_owner_query']
        previous = report['batch_start_seconds']
        for poll in setup['polls']:
            process(poll['process']); assert poll['process']['alive']
            assert poll['seconds'] >= previous; previous = poll['seconds']
            assert set(poll['windows']) == set(setup['before'])
            for handle, proof in poll['windows'].items():
                checked_window_owner(proof, pid)
                if proof['is_window_after_owner_query']:
                    assert proof['owner_thread'] == setup['before'][handle]['owner_thread']
        if 'setup_closed_seconds' in report:
            assert setup['polls'] and report['setup_closed_seconds'] >= previous
            assert all(not p['is_window'] and not p['is_window_after_owner_query'] for p in setup['polls'][-1]['windows'].values())
    stop = report['loop_stop']; assert stop['reason'] in ('completion', 'process_exit', 'observation_budget', 'controller_error')
    if 'process' in stop: process(stop['process'])
    else: assert report['status'] == 'DIAGNOSTIC_ERROR' and stop['process_error']
    if report['status'] == 'DIAGNOSTIC_ONLY':
        assert report['initial_scene']['dynamic_window_reader'] is False
        assert report['batch_start_scene']['dynamic_window_reader'] is False
        assert report['outcome'] == {'completion': 'EARLY_COMPLETION_OBSERVED', 'process_exit': 'PROCESS_EXIT_OBSERVED',
                                     'observation_budget': 'FIXED_BUDGET_OBSERVED'}[stop['reason']]
        if stop['reason'] == 'observation_budget': assert stop['seconds'] >= 60
        if stop['reason'] == 'process_exit': assert stop['process']['alive'] is False and stop['returncode'] is not None
        if stop['reason'] == 'completion': assert report['final_scene']['dynamic_window_reader'] is True
        else: assert 'final_scene' not in report


def observe(jobfile):
    import threading
    import winreg
    import P122RuntimeBaseline as g
    from P44NativeProductGui import registry_snapshot
    from P6NativeProductPgo import process_meter
    expected = plan(); job = load(jobfile)
    assert 'GITHUB_TOKEN' not in os.environ, 'artifact credential must not reach the observer or product'
    index = job['role_index']; assert type(index) is int and 0 <= index < 3
    role = expected['roles'][index]
    assert job['plan'] == file_info(PLAN_FILE) and job['role'] == role['name']
    exe, source, work, out, sampler_exe = (Path(job[key]).resolve() for key in ('exe', 'source', 'work', 'out', 'sampler'))
    assert file_info(exe) == role['exe'] and file_info(sampler_exe) == job['sampler_identity']
    assert manifest(source) == job['fixture']['inputs'] and job['fixture']['input_count'] == 129
    assert registry_snapshot() is None, 'refuse to replace an existing application profile'
    out.mkdir(parents=True, exist_ok=False); work.mkdir(parents=True, exist_ok=False)
    for name in ('logs', 'exports', 'profile-data', 'database'): (work / name).mkdir()
    db = work / 'database'; g.seed_database(ROOT, db); db_before = manifest(db)
    default = Path(os.environ['APPDATA']) / 'JPEGsnoop'
    default_existed = default.exists(); default_before = manifest(default) if default_existed else None
    record = {'status': 'DIAGNOSTIC_ERROR', 'acceptance': 'UNRESOLVED', 'release_ready': False, 'profile_adoption': False,
              'role': role['name'], 'controller_pid': os.getpid(), 'exe': role['exe'], 'plan': job['plan'], 'sampler': job['sampler_identity'],
              'ordinary_gui_route': True, 'workers': 1, 'repair': False, 'formats': '*', 'recurse': True,
              'source': job['fixture']['inputs'], 'profile_before': None, 'observation_seconds': 60,
              'samples': [], 'errors': []}
    process = sampler = None; stop_event = None; created = launch_attempted = False
    window = None; kernel = native_api(); sampler_launch = None
    watchdog = None; watchdog_stop = threading.Event(); watchdog_result = {}
    start_perf = start_tick = deadline = None
    dynamic_snapshot = False

    def remaining(seconds):
        value = min(seconds, deadline - time.perf_counter())
        assert value > 0, 'fixed process observation budget ended'
        return value

    def alive():
        assert process.poll() is None, ('owned process exited', process.returncode, watchdog_result)
        assert not (out / 'sampler/resume-unproved.json').exists(), 'sampler could not prove ResumeThread'
        if sampler.poll() is not None: assert sampler.returncode == 0, ('sampler failed', sampler.returncode)
        return True

    def wait(predicate, caption, seconds):
        return g.wait(lambda: (alive() and predicate()), caption, remaining(seconds))

    def modal(caption):
        return next((h for h in g.owned(process.pid) if g.visible(h) and g.txt(g.klass, h) == '#32770'
                     and g.txt(g.title, h) == caption), None)

    def owner_proof():
        exit_valid = process.poll() is not None
        values = process_times(kernel, process)
        assert values[0] == record['creation_times'][0], 'Popen creation identity changed'
        return {'pid': process.pid, 'creation_filetime': values[0], 'alive': process.poll() is None,
                'tick_ms': int(kernel.GetTickCount64()), 'times': values, 'exit_time_valid': exit_valid}

    def snapshot():
        result = {'seconds': time.perf_counter() - start_perf, 'tick_ms': int(kernel.GetTickCount64()),
                  'foreground': g.foreground_info(), 'dynamic_window_reader': dynamic_snapshot,
                  'process_before': owner_proof(), 'scene_index': len(record.setdefault('scene_attempts', []))}
        try:
            if dynamic_snapshot: live_windows(g, process.pid, result)
            else: result['windows'] = g.startup_windows(process.pid)
            if window and g.iswindow(window):
                result['log'], result['log_read'] = diagnostic_log(g, window, 'start_observed_seconds' not in record)
            result['exit_time_valid'] = process.poll() is not None
            result['times'] = process_times(kernel, process)
            return result
        except BaseException:
            result['error'] = traceback.format_exc(); raise
        finally:
            try: result['process_after'] = owner_proof()
            except BaseException:
                result['process_after_error'] = traceback.format_exc(); raise
            finally:
                raw = json.dumps(result, ensure_ascii=True)
                record['scene_attempts'].append(json.loads(raw))
                with (out / 'scene-attempts.jsonl').open('a', encoding='utf-8') as stream:
                    stream.write(raw + '\n'); stream.flush()

    def budget_owner():
        delay = max(0., deadline - time.perf_counter())
        if watchdog_stop.wait(delay):
            watchdog_result.update(action='joined_before_budget', tick_ms=int(kernel.GetTickCount64()))
            return
        # This thread uses the original Popen creation handle, never a PID
        # lookup. Terminating the target also releases any unproved suspension.
        watchdog_result.update(action='budget_expired', tick_ms=int(kernel.GetTickCount64()),
                               elapsed_seconds=time.perf_counter() - start_perf)
        try:
            watchdog_result['times_before_exit_valid'] = process.poll() is not None
            watchdog_result['times_before'] = process_times(kernel, process)
            if process.poll() is None:
                process.kill(); watchdog_result['termination_requested'] = True
            else: watchdog_result['termination_requested'] = False
        except BaseException: watchdog_result['error'] = traceback.format_exc()

    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG): created = True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\General') as key:
            for name, value in (('EulaAccepted', 1), ('UpdateAuto', 0), ('DbSubmitNet', 0)):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            winreg.SetValueEx(key, 'UserDbPath', 0, winreg.REG_SZ, str(db) + os.sep)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\Coach') as key:
            for name in ('DecodeIdct', 'ReprocessAuto'): winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0)
        assert not {key for key in os.environ if key.startswith('VCPROFILE_') and key != 'VCPROFILE_PATH'}, 'unplanned profiler environment'
        environment = dict(os.environ); environment['VCPROFILE_PATH'] = str(work / 'profile-data')
        record['profiler_environment'] = {'VCPROFILE_PATH': environment['VCPROFILE_PATH']}
        with (out / 'stdout.log').open('wb') as stdout, (out / 'stderr.log').open('wb') as stderr:
            start_tick = int(kernel.GetTickCount64()); start_perf = time.perf_counter(); deadline = start_perf + 60
            launch_attempted = True
            process = subprocess.Popen([str(exe)], cwd=work, env=environment, stdout=stdout, stderr=stderr)
            record.update(pid=process.pid, start_tick_ms=start_tick, creation_times=process_times(kernel, process), creation_exit_time_valid=False)
            watchdog = threading.Thread(target=budget_owner, name='owned-process-60s-budget', daemon=False); watchdog.start()
            sampler, stop_event, sampler_launch = start_sampler(process, start_tick, index, exe, sampler_exe, out / 'sampler', kernel)
            record['sampler_launch'] = sampler_launch
            window = wait(lambda: next((h for h in g.owned(process.pid) if g.visible(h) and g.menu(h)
                and [row['text'] for row in g.menurows(g.menu(h))] == g.ROOTS), None), 'ordinary main frame', 30)
            record['initial_frame_minimized'] = bool(g.isiconic(window))
            if g.isiconic(window):
                g.show(window, 9); wait(lambda: not g.isiconic(window), 'ordinary frame restored', 5)
            g.activate(window, record)
            record['dpi'] = g.dpi(window); assert record['dpi'] == 96
            record['initial_scene'] = snapshot()
            header = (ROOT / 'source/resource.h').read_text(encoding='utf-8-sig')
            ids = {name: int(value) for name, value in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$', header, re.M)}
            assert g.post(window, 0x111, g.lookup(g.menurows(g.menu(window)), 'Batch Process...'), 0)
            dialog = wait(lambda: modal('Batch Processing'), 'actual Batch setup', 30)
            assert not g.enabled(window)
            def control(identifier):
                value = ids[identifier] if isinstance(identifier, str) else identifier
                matches = [h for h in g.collect(g.enumchild, dialog) if g.controlid(h) == value and g.visible(h)]
                assert len(matches) == 1, identifier
                return matches[0]
            for identifier, value in (('IDC_EDIT_DIR_SRC', source), ('IDC_EDIT_DIR_DST', work / 'logs'),
                                     ('IDC_EDIT_DIR_EXTRACT', work / 'exports'), ('IDC_EDIT_WORKERS', 1), ('IDC_EDIT_FORMATS', '*')):
                text = C.create_unicode_buffer(str(value)); field = control(identifier)
                assert g.message(field, 0xc, 0, C.addressof(text)) and g.child_text(field) == str(value)
            for identifier, wanted in (('IDC_CHECK_SUBDIRS', 1), ('IDC_CHECK_JPEG_AUTO_REPAIR', 0), ('IDC_CHECK_REPAIR_EXISTING', 0)):
                field = control(identifier)
                if g.message(field, 0xf0) != wanted: g.message(field, 0xf5)
                assert g.message(field, 0xf0) == wanted
            g.activate(dialog, record)
            record['batch_start_scene'] = snapshot()
            initial_handles = {row['hwnd'] for row in record['initial_scene']['windows']}
            combo_handles = [row['hwnd'] for row in record['batch_start_scene']['windows']
                             if row['class'] == 'ComboLBox' and row['hwnd'] not in initial_handles]
            assert len(combo_handles) == 2 and len(set(combo_handles)) == 2
            setup_handles = [dialog] + combo_handles
            assert len(set(setup_handles)) == 3
            before_teardown = {str(handle): window_identity(g, handle) for handle in setup_handles}
            for proof in before_teardown.values():
                checked_window_owner(proof, process.pid)
                assert proof['is_window'] and proof['is_window_after_owner_query']
            record['setup_teardown'] = {'hwnds': setup_handles, 'before': before_teardown, 'polls': []}
            record['batch_start_seconds'] = time.perf_counter() - start_perf
            assert g.post(control(1), 0xf5, 0, 0)
            dynamic_snapshot = True
            def setup_destroyed():
                row = {'seconds': time.perf_counter() - start_perf, 'process': owner_proof(),
                       'windows': {str(handle): window_identity(g, handle) for handle in setup_handles}}
                record['setup_teardown']['polls'].append(row)
                assert row['process']['alive']
                for handle, proof in row['windows'].items():
                    checked_window_owner(proof, process.pid)
                    if proof['is_window_after_owner_query']:
                        assert proof['owner_thread'] == before_teardown[handle]['owner_thread'], 'setup HWND changed live thread'
                return all(not proof['is_window'] and not proof['is_window_after_owner_query'] for proof in row['windows'].values())
            wait(setup_destroyed, 'the observed Batch setup windows were destroyed',
                 max(0., 30 - (time.perf_counter() - start_perf - record['batch_start_seconds'])))
            record['setup_closed_seconds'] = time.perf_counter() - start_perf
            meter = process_meter(process); completion = None; next_sample = 0.
            loop_reason = 'observation_budget'
            expected_workers = 'Batch workers: requested 1, started 1, input files 129'
            while time.perf_counter() < deadline:
                if process.poll() is not None:
                    loop_reason = 'process_exit'; break
                alive()
                elapsed = time.perf_counter() - start_perf
                if 'setup_closed_seconds' in record and 'start_observed_seconds' not in record:
                    text, observed = diagnostic_log(g, window, True)
                    if 'Batch processing started...' in text and expected_workers in text:
                        record['start_observed_seconds'] = elapsed
                        record['start_observed_log'] = text; record['start_log_read'] = observed
                if elapsed - record['batch_start_seconds'] >= 30:
                    assert 'setup_closed_seconds' in record and 'start_observed_seconds' in record, 'actual worker start was not observed'
                if elapsed >= next_sample:
                    row = snapshot(); row['meter'] = meter()
                    record['samples'].append(row)
                    with (out / 'progress.jsonl').open('a', encoding='utf-8') as stream:
                        stream.write(json.dumps(row, ensure_ascii=True) + '\n'); stream.flush()
                    next_sample = elapsed + 1.
                for candidate in g.owned(process.pid):
                    if not g.visible(candidate) or g.txt(g.klass, candidate) != '#32770': continue
                    texts = [g.child_text(h) for h in g.collect(g.enumchild, candidate) if g.visible(h) and g.txt(g.klass, h) == 'Static']
                    assert 'Batch processing failed. Check the log.' not in texts, texts
                    if 'Batch Processing Complete!' in texts: completion = candidate; break
                if completion:
                    loop_reason = 'completion'; break
                time.sleep(.01)
            record['loop_stop'] = {'reason': loop_reason, 'seconds': time.perf_counter() - start_perf,
                                   'process': owner_proof(), 'returncode': process.poll()}
            if completion:
                record['outcome'] = 'EARLY_COMPLETION_OBSERVED'
                record['completion_seconds'] = time.perf_counter() - start_perf
                assert 'setup_closed_seconds' in record and 'start_observed_seconds' in record
                record['final_scene'] = snapshot()
                (out / 'complete-log.txt').write_text(record['final_scene'].get('log', ''), encoding='utf-8')
                # Stop sampling before normal shutdown. The watchdog remains
                # active until the actual product has joined; completion does
                # not grant an extension to the 60-second product budget.
                assert kernel.SetEvent(stop_event)
                sampler.wait(timeout=10)
                assert sampler.returncode == 0, ('sampler error', sampler.returncode)
                buttons = [h for h in g.collect(g.enumchild, completion) if g.visible(h) and g.controlid(h) == 2]
                assert len(buttons) == 1 and g.child_text(buttons[0]) == 'OK'
                assert g.post(buttons[0], 0xf5, 0, 0)
                wait(lambda: not modal('JPEGsnoop') and g.enabled(window), 'Batch completion acknowledged', 10)
                assert g.post(window, 0x10, 0, 0)
                process.wait(timeout=10)
                record['ordinary_exit_code'] = process.returncode
                assert process.returncode == 0, ('ordinary close exit', process.returncode)
            else:
                # After the deadline the watchdog may already be destroying
                # windows. Retain the process-only stop proof and last live
                # samples, without a new window read racing that termination.
                record['outcome'] = 'FIXED_BUDGET_OBSERVED' if loop_reason == 'observation_budget' else 'PROCESS_EXIT_OBSERVED'
            record['status'] = 'DIAGNOSTIC_ONLY'
    except BaseException:
        error = traceback.format_exc()
        record['errors'].append(error)
        if process is not None and 'loop_stop' not in record:
            record['loop_stop'] = {'reason': 'controller_error', 'seconds': time.perf_counter() - start_perf,
                                   'returncode': process.poll()}
            try: record['loop_stop']['process'] = owner_proof()
            except BaseException: record['loop_stop']['process_error'] = traceback.format_exc()
        record['controller_error_seconds'] = time.perf_counter() - start_perf if start_perf is not None else None
        record['outcome'] = 'CONTROLLER_ERROR'
        if process is not None and process.poll() is None and not (out / 'sampler/resume-unproved.json').exists():
            try: record['failure_scene'] = snapshot()
            except BaseException: record['failure_scene_error'] = traceback.format_exc()
    finally:
        # No sampler is killed while its target is alive. In particular, an
        # unproved ResumeThread marker forces target termination and join first.
        cleanup = {'target_joined': False, 'sampler_joined': sampler is None, 'watchdog_joined': watchdog is None}
        try:
            if process is not None:
                if process.poll() is None:
                    critical = (out / 'sampler/resume-unproved.json').exists()
                    cleanup['resume_unproved'] = critical
                    if not critical:
                        if stop_event: kernel.SetEvent(stop_event)
                        if sampler is not None:
                            try: sampler.wait(timeout=10)
                            except subprocess.TimeoutExpired: cleanup['sampler_prejoin_timeout'] = True
                    # Critical-resume branch never waits for the sampler until
                    # the actual target has been terminated and joined.
                    process.kill(); cleanup['target_termination_requested'] = True
                process.wait(timeout=10); cleanup['target_joined'] = True; cleanup['target_exit_code'] = process.returncode
                cleanup['target_final_times'] = process_times(kernel, process); cleanup['target_final_exit_time_valid'] = True
                if sampler is not None:
                    if stop_event: assert kernel.SetEvent(stop_event)
                    try: sampler.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        sampler.kill(); sampler.wait(timeout=10); cleanup['sampler_forced_after_target_join'] = True
                    cleanup.update(sampler_joined=True, sampler_exit_code=sampler.returncode)
            else: cleanup['target_joined'] = not launch_attempted
        except BaseException:
            cleanup['error'] = traceback.format_exc(); record['errors'].append(cleanup['error'])
        finally:
            if cleanup['target_joined']: watchdog_stop.set()
            if watchdog is not None:
                # If early cleanup could not prove target death, leave its
                # independent budget armed. The existing desktop job is the
                # final bounded owner for all descendants.
                wait_seconds = 10 if cleanup['target_joined'] else max(0., deadline - time.perf_counter()) + 2
                watchdog.join(timeout=wait_seconds); cleanup['watchdog_joined'] = not watchdog.is_alive()
            if stop_event and not kernel.CloseHandle(stop_event):
                cleanup['stop_close_error'] = C.get_last_error()
                record['errors'].append('stop event CloseHandle failed')
        record['watchdog'] = watchdog_result; record['cleanup'] = cleanup
        safe = cleanup['target_joined'] and cleanup['sampler_joined'] and cleanup['watchdog_joined']
        try:
            if safe:
                try:
                    record['source_unchanged'] = manifest(source) == job['fixture']['inputs']
                    record['database_unchanged'] = manifest(db) == db_before
                    record['exe_unchanged'] = file_info(exe) == role['exe']
                    record['profile_after'] = registry_snapshot()
                    record['exports'] = manifest(work / 'exports'); record['logs'] = manifest(work / 'logs')
                    record['profile_data'] = manifest(work / 'profile-data')
                    # Keep all complete and partial output bytes, never adopt
                    # them as fixtures, profile inputs, or qualification.
                    shutil.copytree(work / 'logs', out / 'reports')
                    shutil.copytree(work / 'exports', out / 'exports')
                    shutil.copytree(work / 'profile-data', out / 'profile-data')
                except BaseException: record['errors'].append(traceback.format_exc())
                try:
                    if created: g.erase(g.REG)
                    record['profile_restored'] = registry_snapshot() is None
                except BaseException: record['errors'].append(traceback.format_exc())
                try:
                    if not default_existed and default.exists():
                        assert not any(default.iterdir()), 'unexpected default-directory files'
                        default.rmdir()
                    record['default_directory_restored'] = default.exists() == default_existed and (not default_existed or manifest(default) == default_before)
                except BaseException: record['errors'].append(traceback.format_exc())
            else:
                record['profile_restored'] = False; record['default_directory_restored'] = False
            if not safe or record['errors'] or not all(record.get(key) for key in (
                    'source_unchanged', 'database_unchanged', 'exe_unchanged', 'profile_restored', 'default_directory_restored')):
                record['status'] = 'DIAGNOSTIC_ERROR'
            if cleanup.get('sampler_exit_code', 0) != 0 or cleanup.get('sampler_forced_after_target_join'):
                record['status'] = 'DIAGNOSTIC_ERROR'
        finally:
            save(out / 'observation.json', record)
    return record


def desktop_proof(path, runner_pid, observer_pid):
    facts = {}
    for line in path.read_text().splitlines():
        row = json.loads(line); assert len(row) == 1
        key, value = next(iter(row.items())); assert key not in facts; facts[key] = value
    assert re.fullmatch(r'JPEGsnoopNativeUi_' + str(runner_pid) + r'_[0-9]+', facts['created'])
    assert facts['station'] == 'WinSta0' and int(facts['station_flags']) & 1
    assert facts['input_active'] == facts['created'] and facts['input_restored'] == facts['input_before']
    assert int(facts['observer_process']) == observer_pid and facts['kill_owned_descendants_on_close'] == '1'
    assert int(facts['timeout_ms']) == 180000
    assert facts['cleanup_error'] == facts['owned_cleanup_error'] == facts['owned_cleanup_processes_remaining'] == '0'
    assert facts.get('owned_processes_remaining', '0') == '0'
    return facts


def invoke(index, root, prepared, runtime, tools, expected):
    import P122RuntimeBaseline as g
    from P44NativeProductGui import registry_snapshot
    role = expected['roles'][index]; name = role['name']
    folder = root / 'roles' / name; folder.mkdir(parents=True)
    exe = root / 'executables' / name / 'JPEGsnoop.exe'
    if role['mode'] == 'INSTRUMENT':
        shutil.copyfile(root / 'runtime/pgort140.dll', exe.parent / 'pgort140.dll')
        assert file_info(exe.parent / 'pgort140.dll') == {key: runtime['chosen'][key] for key in ('bytes', 'sha256')}
    job = {'role_index': index, 'role': name, 'plan': file_info(PLAN_FILE),
           'exe': str(exe.resolve()), 'source': str((root / 'inputs').resolve()),
           'work': str((folder / 'work').resolve()), 'out': str((folder / 'observation').resolve()),
           'sampler': str((root / 'tools/P6ProfilerThreadSampler.exe').resolve()),
           'sampler_identity': tools['P6ProfilerThreadSampler']['exe'], 'fixture': prepared['fixture']}
    jobfile = folder / 'job.json'; save(jobfile, job)
    args = [str(root / 'tools/NativeUiDesktopRunner.exe'), str(folder / 'desktop.jsonl'), '180', '--',
            sys.executable, str(Path(__file__).resolve()), '--observe', str(jobfile)]
    kernel = native_api(); launch = {'arguments': args, 'runner': tools['NativeUiDesktopRunner']['exe']}
    assert registry_snapshot() is None, 'outer owner refuses an existing profile'
    default = Path(os.environ['APPDATA']) / 'JPEGsnoop'
    default_existed = default.exists(); default_before = manifest(default) if default_existed else None
    outer = {'profile_before': None, 'default_existed': default_existed, 'default_before': default_before,
             'zero_descendants_proved': False, 'profile_restored': False, 'default_directory_restored': False}
    observation = None
    try:
        with (folder / 'controller.log').open('wb') as log:
            process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT)
            launch.update(pid=process.pid, creation_times=process_times(kernel, process), creation_exit_time_valid=False)
            save(folder / 'desktop-launch.json', launch)
            try: code = process.wait(timeout=210)
            except subprocess.TimeoutExpired:
                # No parent-only kill followed by a false restoration claim.
                # Existing 180s runner/job cleanup must supply actual proof.
                save(folder / 'outer-timeout.json', {'status': 'UNPROVED_DESKTOP_CLEANUP', 'pid': process.pid, 'seconds': 210})
                raise
        facts = dict(next(iter(json.loads(line).items())) for line in (folder / 'desktop.jsonl').read_text().splitlines())
        proof = desktop_proof(folder / 'desktop.jsonl', process.pid, int(facts['observer_process']))
        outer['zero_descendants_proved'] = True
        launch.update(exit_code=code, final_times=process_times(kernel, process), final_exit_time_valid=True, desktop=proof)
        save(folder / 'desktop-launch.json', launch)
        assert code == int(proof['observer_exit'])
        observation = load(folder / 'observation/observation.json')
        assert observation['controller_pid'] == int(proof['observer_process'])
    finally:
        # The outer owner may restore the original None profile only AFTER
        # the unchanged desktop runner proves all descendants dead. This does
        # not turn the child's failed restoration or observation into success.
        if outer['zero_descendants_proved']:
            try:
                outer['profile_after_join'] = registry_snapshot()
                if outer['profile_after_join'] is not None: g.erase(g.REG)
                outer['profile_restored'] = registry_snapshot() is None
                if not default_existed and default.exists():
                    assert not any(default.iterdir()), 'unexpected default-directory files'
                    default.rmdir()
                outer['default_directory_restored'] = default.exists() == default_existed and (not default_existed or manifest(default) == default_before)
                outer['inputs_unchanged'] = manifest(root / 'inputs') == prepared['fixture']['inputs']
                outer['exe_unchanged'] = file_info(exe) == role['exe']
                # Retain partial output if inner cleanup failed before copy.
                for original, copied in (('logs', 'reports'), ('exports', 'exports'), ('profile-data', 'profile-data')):
                    source_path = folder / 'work' / original
                    destination = folder / 'observation' / copied
                    if source_path.exists():
                        destination.mkdir(parents=True, exist_ok=True)
                        for path in source_path.rglob('*'):
                            if path.is_file():
                                target = destination / path.relative_to(source_path); target.parent.mkdir(parents=True, exist_ok=True)
                                if target.exists(): assert file_info(target) == file_info(path)
                                else: shutil.copyfile(path, target)
                outer['retained_outputs'] = {name: manifest(folder / 'observation' / name) for name in ('reports', 'exports', 'profile-data')}
            except BaseException: outer['error'] = traceback.format_exc()
        save(folder / 'outer-cleanup.json', outer)
    assert outer['zero_descendants_proved'] and outer['profile_restored'] and outer['default_directory_restored']
    assert outer['inputs_unchanged'] and outer['exe_unchanged'] and 'error' not in outer
    return observation


def replay_role(root, index, expected, runtime, tools):
    role = expected['roles'][index]; folder = root / 'roles' / role['name']
    job = load(folder / 'job.json'); report = load(folder / 'observation/observation.json')
    launch = load(folder / 'desktop-launch.json'); sampler_launch = load(folder / 'observation/sampler-launch.json')
    assert job['role_index'] == index and job['role'] == role['name'] and job['plan'] == file_info(PLAN_FILE)
    assert report['role'] == role['name'] and report['exe'] == role['exe'] and report['plan'] == job['plan']
    assert report['acceptance'] == 'UNRESOLVED' and report['release_ready'] is False and report['profile_adoption'] is False
    assert report['controller_pid'] == int(launch['desktop']['observer_process'])
    assert report['observation_seconds'] == 60 and report['workers'] == 1 and report['repair'] is False
    assert report['formats'] == '*' and report['recurse'] is True and report['ordinary_gui_route'] is True
    assert file_info(root / 'executables' / role['name'] / 'JPEGsnoop.exe') == role['exe']
    assert tools['NativeUiDesktopRunner']['exe'] == file_info(root / 'tools/NativeUiDesktopRunner.exe') == launch['runner']
    assert tools['P6ProfilerThreadSampler']['exe'] == file_info(root / 'tools/P6ProfilerThreadSampler.exe') == report['sampler'] == sampler_launch['sampler']
    assert sampler_launch == report['sampler_launch']
    assert sampler_launch['target_pid'] == report['pid'] and sampler_launch['target_times_at_launch'][0] == report['creation_times'][0]
    assert sampler_launch['process_access'] == 0x100410 and sampler_launch['stop_access'] == 0x100000
    assert sampler_launch['handle_origin'] == 'DuplicateHandle of Popen creation handle'
    assert report['creation_exit_time_valid'] is False and sampler_launch['target_exit_time_valid_at_launch'] is False
    assert report['cleanup']['target_final_exit_time_valid'] is True
    assert launch['creation_exit_time_valid'] is False and launch['final_exit_time_valid'] is True
    assert report['cleanup']['target_final_times'][0] == report['creation_times'][0]
    assert report['cleanup']['target_final_times'][1] >= report['creation_times'][0]
    assert desktop_proof(folder / 'desktop.jsonl', launch['pid'], report['controller_pid']) == launch['desktop']
    assert int(launch['desktop']['observer_exit']) == launch['exit_code']
    outer = load(folder / 'outer-cleanup.json')
    assert outer['profile_before'] is None and all(outer[key] is True for key in (
        'zero_descendants_proved', 'profile_restored', 'default_directory_restored', 'inputs_unchanged', 'exe_unchanged'))
    assert 'error' not in outer
    for key in ('source_unchanged', 'database_unchanged', 'exe_unchanged', 'profile_restored', 'default_directory_restored'):
        assert report[key] is True, key
    attempts = [json.loads(line) for line in (folder / 'observation/scene-attempts.jsonl').read_text().splitlines()]
    verify_scene_lifecycle(report, attempts)
    assert all(report['cleanup'][key] is True for key in ('target_joined', 'sampler_joined', 'watchdog_joined'))
    assert manifest(folder / 'observation/reports') == report['logs']
    assert manifest(folder / 'observation/exports') == report['exports']
    assert manifest(folder / 'observation/profile-data') == report['profile_data']
    rows = [json.loads(line) for line in (folder / 'observation/sampler/samples.jsonl').read_text().splitlines()]
    identity_rows = [row for row in rows if row['event'] == 'identity']; assert len(identity_rows) == 1
    owned = identity_rows[0]
    assert owned['role'] == role['name'] and owned['pid'] == report['pid']
    assert owned['creation_filetime'] == report['creation_times'][0] and owned['start_tick_ms'] == report['start_tick_ms']
    assert owned['context_size'] == 1232 and owned['context_alignment'] == 16
    assert owned['carve_rva'] == role['carve_rva'] and owned['carve_bytes'] == role['carve_body']['bytes'] and owned['probe_count'] == role['probe_count']
    assert {key: owned['image'][key] for key in ('bytes', 'sha256')} == role['exe']
    runtimes = [row for row in rows if row['event'] == 'loaded_runtime']
    assert len(runtimes) == (1 if role['mode'] == 'INSTRUMENT' else 0)
    if runtimes:
        actual = runtimes[0]['file']
        assert {key: actual[key] for key in ('bytes', 'sha256', 'file_version', 'product_version')} == {
            key: runtime['chosen'][key] for key in ('bytes', 'sha256', 'file_version', 'product_version')}
        assert actual['path'].lower() == str(PurePosixPath(job['exe'].replace('\\', '/')).parent / 'pgort140.dll').replace('/', '\\').lower()
    slots = [row for row in rows if row['event'] in ('slot', 'missed_slot')]
    numbers = [row['slot'] for row in slots]; assert numbers == sorted(set(numbers))
    assert numbers and numbers == list(range(numbers[-1] + 1)) and numbers[-1] < 60
    for row in slots:
        assert row['due_tick_ms'] == report['start_tick_ms'] + row['slot'] * 1000
        assert row['tick_ms'] >= row['due_tick_ms']
        if row['event'] == 'slot': assert row['tick_ms'] < row['due_tick_ms'] + 1000
    live = [row for row in rows if row['event'] == 'live_code']
    raw_paths = []
    static = (root / 'executables' / role['name'] / 'static-CarveFile.bin').read_bytes()
    assert identity(static) == role['carve_body']
    for row in live:
        assert row['path'] == 'live-carve-' + str(row['slot']) + '.bin'
        assert row['rva'] == role['carve_rva'] and row['bytes'] == len(static)
        path = folder / 'observation/sampler' / row['path']; raw = path.read_bytes()
        assert identity(raw) == {key: row[key] for key in ('bytes', 'sha256')}
        assert row['matches_static'] is (raw == static); raw_paths.append(row['path'])
    assert len(raw_paths) == len(set(raw_paths))
    known = {offset for offset, _ in role['probes_offset_displacement']}
    known_threads = 0
    for row in (row for row in rows if row['event'] == 'thread'):
        assert row['owner_pid'] == report['pid'] and row['creation_filetime'] >= report['creation_times'][0]
        assert row['exit_time_valid'] is False
        assert row['times'][0] == row['creation_filetime'] and row['pause_end_tick'] >= row['pause_begin_tick']
        assert row['suspend_previous'] == 0xffffffff or row['resume_previous'] == row['suspend_previous'] + 1
        matches = [m['module'] for m in rows if m['event'] == 'module' and m['slot'] == row['slot']
                   and m['module']['path'].lower() == job['exe'].lower()]
        assert len(matches) == 1; image_base = int(matches[0]['base'], 16)
        is_probe = row['context_okay'] and int(row['rip'], 16) - image_base - role['carve_rva'] in known
        assert row['probe_present'] is is_probe
        data = bytes.fromhex(row['probe_bytes']); assert len(data) == 9
        aligned = None
        if is_probe and row['probe_error'] == 0 and data[:1] == b'\xf0' and data[1] in (0x49, 0x41) and data[2:5] == b'\xff\x84\x24':
            offset, = struct.unpack_from('<i', data, 5); address = int(row['r12'], 16) + offset
            if 0 <= address < 2**64:
                width = 8 if data[1] == 0x49 else 4
                aligned = {'width': width, 'displacement': offset, 'address': hex(address), 'mod8': address % 8,
                           'mod64': address % 64, 'crosses_64_byte_line': address % 64 + width > 64, 'counter_memory_read': False}
                known_threads += 1
        assert row['alignment_at_known_live_instruction'] == aligned
    finished = [row for row in rows if row['event'] == 'finished']; assert len(finished) == 1
    final = finished[0]
    assert final['status'] == 'DIAGNOSTIC_ONLY' and final['release_ready'] is False and final['acceptance'] == 'UNRESOLVED'
    assert final['process_times'][0] == report['creation_times'][0]
    if report['status'] == 'DIAGNOSTIC_ONLY':
        assert report['errors'] == [] and report['cleanup']['sampler_exit_code'] == 0 and final['errors'] == 0
    else: assert report['status'] == 'DIAGNOSTIC_ERROR'
    return {'role': role['name'], 'status': report['status'], 'outcome': report.get('outcome'),
            'observation': file_info(folder / 'observation/observation.json'),
            'sample_log': file_info(folder / 'observation/sampler/samples.jsonl'), 'live_code_records': len(live),
            'known_instruction_contexts': known_threads, 'sampler_errors': final['errors'],
            'sampled_slots': final['sampled_slots'], 'missed_slots': final['missed_slots'],
            'exe': role['exe'], 'cleanup_proved': True}


def replay(root):
    expected = plan(); report = load(root / 'report.json')
    assert report['plan'] == file_info(PLAN_FILE)
    assert report['status'] in ('DIAGNOSTIC_ONLY', 'DIAGNOSTIC_ERROR')
    assert report['acceptance'] == 'UNRESOLVED' and report['release_ready'] is False and report['profile_adoption'] is False
    before, after = load(root / 'source-before.json'), load(root / 'source-after.json')
    assert before == after and before == report['source_binding']
    assert before['base_commit'] == expected['base_commit'] and before['repository'] == expected['repository']
    assert before['attempt'] == 1 and before['commit'] == git('rev-parse', 'HEAD')
    for path, value in before['files'].items(): assert file_info(ROOT / path) == value, ('replay source', path)
    prepared = load(root / 'preparation.json'); assert prepared['plan'] == file_info(PLAN_FILE)
    assert manifest(root / 'inputs') == prepared['fixture']['inputs']
    for name, pin in expected['artifacts'].items():
        assert file_info(root / 'archives' / name / 'artifact.zip') == {key: pin[key] for key in ('bytes', 'sha256')}
        assert prepared['artifacts'][name]['pin'] == pin and prepared['artifacts'][name]['all_crc_checked'] is True
        assert manifest(root / 'retained' / name) == prepared['artifacts'][name]['retained_files']
    tools = load(root / 'tools/identities.json'); runtime = load(root / 'runtime.json')
    assert file_info(root / 'runtime/pgort140.dll') == {key: runtime['chosen'][key] for key in ('bytes', 'sha256')}
    assert runtime['historical_runtime_available'] is False and runtime['common_for_both_instrumented_roles'] is True
    rows = [replay_role(root, index, expected, runtime, tools) for index in range(3)]
    result = {'status': 'DIAGNOSTIC_ONLY', 'acceptance': 'UNRESOLVED', 'release_ready': False, 'profile_adoption': False,
              'scope': 'Retained identities and raw observations; never a product or PGO qualification',
              'raw_binding_status': 'VERIFIED', 'observed_experiment_status': report['status'],
              'source_binding': before, 'plan': file_info(PLAN_FILE), 'roles': rows}
    save(root / 'independent-replay.json', result)
    return result


def execute(out):
    expected = plan()
    assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    assert os.environ.get('RUNNER_ARCH', '').upper() == 'X64' and C.sizeof(C.c_void_p) == 8
    out = out.resolve(); out.mkdir(parents=True, exist_ok=False)
    record = {'status': 'DIAGNOSTIC_ERROR', 'acceptance': 'UNRESOLVED', 'release_ready': False, 'profile_adoption': False,
              'plan': file_info(PLAN_FILE), 'roles': [], 'errors': [], 'fixed_order': FIXED_NAMES}
    try:
        before = source_binding(expected); record['source_binding'] = before; save(out / 'source-before.json', before)
        archives = {}
        for name in ('historical', 'current'):
            folder = out / 'archives' / name; folder.mkdir(parents=True)
            archives[name] = download(name, folder, expected)
        # Artifact retrieval is complete. No compiled tool, desktop observer,
        # sampler or product receives the GitHub download credential.
        os.environ.pop('GITHUB_TOKEN', None)
        prepared = prepare(archives, out, expected)
        tools = build_tools(out, expected); runtime = choose_runtime(out)
        for index in range(3):
            # Continue the predefined order after a descriptive diagnostic
            # error only if identity/restoration/zero-descendant proofs hold.
            row = invoke(index, out, prepared, runtime, tools, expected)
            record['roles'].append({'role': FIXED_NAMES[index], 'status': row['status'], 'outcome': row.get('outcome')})
        record['status'] = 'DIAGNOSTIC_ONLY' if all(row['status'] == 'DIAGNOSTIC_ONLY' for row in record['roles']) else 'DIAGNOSTIC_ERROR'
    except BaseException:
        record['errors'].append(traceback.format_exc())
        record['status'] = 'DIAGNOSTIC_ERROR'
    finally:
        try:
            after = source_binding(expected); save(out / 'source-after.json', after)
            assert record.get('source_binding') == after, 'tracked sources changed during diagnostic'
        except BaseException:
            record['errors'].append(traceback.format_exc()); record['status'] = 'DIAGNOSTIC_ERROR'
        save(out / 'report.json', record)
    if len(record['roles']) == 3:
        try: replay(out)
        except BaseException:
            record['errors'].append(traceback.format_exc()); record['status'] = 'DIAGNOSTIC_ERROR'; save(out / 'report.json', record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_mutually_exclusive_group(required=True)
    commands.add_argument('--run', type=Path); commands.add_argument('--observe', type=Path)
    commands.add_argument('--replay', type=Path)
    arguments = parser.parse_args()
    if arguments.observe:
        result = observe(arguments.observe)
    elif arguments.replay:
        result = replay(arguments.replay.resolve())
    else:
        result = execute(arguments.run)
    print(json.dumps({'status': result['status'], 'acceptance': 'UNRESOLVED', 'release_ready': False, 'profile_adoption': False}))
    return 0 if result['status'] == 'DIAGNOSTIC_ONLY' else 2


if __name__ == '__main__':
    raise SystemExit(main())
