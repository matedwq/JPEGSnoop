#!/usr/bin/env python3
"""One prospective ARM64 modal-layout diagnostic, never release qualification.

Exact 0ea8 helpers and four retained ordinary PE files are reused. Ten original
startup-prefix product starts are followed by one original-only preparation.
The two existing Opens each receive one +1-height/restore pair and separate
single PRE/POST raw captures. No redraw/settle is inserted before those reads.
The original readiness/triples and strict Open/MRU predicates remain visible.
See docs/P7_ARM_SHELL_LAYOUT_ROUNDTRIP.md for the fixed protocol and API sources.
"""
from __future__ import annotations
import argparse
import ast
import base64
import binascii
import copy
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import types
import urllib.error
import urllib.parse
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REPO = 'matedwq/JPEGSnoop'
SOURCE = '0ea8d4f1aacf4ede9d0d76a0b44e71b88156ffda'
SOURCE_TREE = '6fea73e6283cb9074a65166f165d3b9d4ae674a7'
BRANCH = 'P7_ARM_Shell_Layout_Roundtrip'
ADDED = ('tests/P7ArmShellLayoutRoundtrip.py',
         '.github/workflows/arm-shell-layout-roundtrip.yml',
         'docs/P7_ARM_SHELL_LAYOUT_ROUNDTRIP.md')
SCHEMA = 'p7-arm-modal-height-roundtrip-diagnostic-v1'
KIND = 'DIAGNOSTIC_ONLY_RETAINED_ORDINARY_PE'
PHASE = 'startup-shell'
PREFIX_MODES = ('first-run-decline', 'first-run-accept', 'shell-cold', 'shell-preparation')
TARGET_MODE = 'shell-control-a'
FLAGS = 0x0014  # SWP_NOACTIVATE | SWP_NOZORDER, no other flags.
PREPARATION_SECONDS, RUNNER_SECONDS, OUTER_SECONDS = 60, 600, 630
PIN = {'run': 49965373458, 'job': 154018170727,
       'job_name': 'ordinary_ui (windows-11-arm, ARM64, arm64, arm64)',
       'artifact': 17075869777, 'name': 'final-ui-ARM64', 'bytes': 29789080,
       'sha256': 'f9f998a97eb90999f9c671b9965870542a321009c2f0e0331839ec802fdfb565'}
PE = {
    'build/original/product/JPEGsnoop.exe': {'bytes': 5402624, 'sha256': '30bbce68fd0a7598eed41b70b17473c38dd912a732ec8ad530be6b0ca9321401'},
    'build/native/JPEGsnoop.exe': {'bytes': 2358272, 'sha256': '465c3edc949b27efdd330ec17fb749ae69bd1a0a38afabf4af63757cb2bea92b'},
    'build/NativeUiDesktopRunner.exe': {'bytes': 308224, 'sha256': '2cb1fa681b698e47c8ea81d08b97dc33272ecdaa7dcac5fa5b71ac0ce8a6e1e4'},
    'build/P44FileDropSource.exe': {'bytes': 224768, 'sha256': '98bea0ee6bbd301364f2674bfcf50a8430b37b60473047d6fecab4f7a684238d'},
}
PRODUCER_HELPERS = {
    'tests/P44NativeProductGui.py': '01e86be4e637c3391ab116b8b26bc57aaaebe1c0eb2efbec8f4b5af0431fae9c',
    'tests/P7OrdinaryProductUi.py': 'a76c5a1abe5f5d23a093647b2ae92727c661ce79e5d5f3ccaaafa7e176937520',
    'tests/P7ShellEnvironment.py': 'f233997637fa3cfc040427900a84a611c9abebb46788f28657ddf940f6040039',
    'tests/P7CaretEnvironment.py': '49a6dc9567da06d00ebe9b14a8a2699bcb601d4776d8e6da66f28179bd09dc9f',
    'tests/P122RuntimeBaseline.py': '89e2b8bb88bb0cf8991810e9cad4fc64842ff50cb74ee8189b95d3dcdf8dfd69',
}
ZIP_LIMIT, EXPANDED_LIMIT, MEMBER_LIMIT, ENTRY_LIMIT = 64 * 1024**2, 12 * 1024**3, 128 * 1024**2, 12000


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def identity(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def info(path):
    return identity(Path(path).read_bytes())


def save(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2) + '\n', encoding='utf-8')


def read_json(path):
    return json.loads(Path(path).read_bytes())


def error_entry(step):
    return {'step': step, 'error': traceback.format_exc()}


def initial_focus_only(self, window):
    # Literal initial-focus prefix of the exact producer method; the final
    # automatic prepare_process/finish_startup_preparation branch is absent.
    before = self.get_blink()
    focus_before = self.focus(window)
    if self.g.menu(window):
        self.command(window, 0xe150)
        self.g.wait(lambda: self.focus(window) and self.g.controlid(self.focus(window)) == 0xe910,
                    'ordinary image-pane focus transition', 10)
        self.command(window, 0xe151)
        self.g.wait(lambda: self.focus(window) and self.g.controlid(self.focus(window)) == 0xe900,
                    'ordinary log-pane focus transition', 10)
        assert self.focus(window) == focus_before
    self.report.setdefault('external_environment_preparation', []).append({
        'pid': self.process.pid, 'window_class': self.g.txt(self.g.klass, window),
        'caret_before': before, 'caret_after': self.get_blink(),
        'phase': 'ordinary_initial_focus_only',
        'ordinary_pane_cycle': bool(self.g.menu(window)),
        'focus_preserved': self.focus(window) == focus_before})
    assert self.focus(window) == focus_before


def verify_initial_focus_source():
    path = ROOT / 'tests/P7OrdinaryProductUi.py'
    require(info(path)['sha256'] == PRODUCER_HELPERS[path.relative_to(ROOT).as_posix()], 'producer focus source identity')
    module = ast.parse(path.read_text(encoding='utf-8'))
    cls = next(node for node in module.body if isinstance(node, ast.ClassDef) and node.name == 'ExternalProbe')
    function = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == 'prepare_environment')
    local = ast.parse(Path(__file__).read_text(encoding='utf-8'))
    adapter = next(node for node in local.body if isinstance(node, ast.FunctionDef) and node.name == 'initial_focus_only')
    require(isinstance(function.body[-1], ast.If), 'expected final automatic preparation branch')
    require(ast.dump(ast.Module(body=function.body[:-1], type_ignores=[])) ==
            ast.dump(ast.Module(body=adapter.body, type_ignores=[])), 'literal initial-focus-only AST prefix')
    require({node.func.attr for node in ast.walk(function.body[-1]) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute)} == {'prepares_shell_mode', 'menu', 'prepare_process', 'finish_startup_preparation'},
            'exact removed automatic preparation hooks')
    return {'producer_method': 'ExternalProbe.prepare_environment', 'producer': info(path),
            'adapter': 'initial_focus_only', 'initial_body_AST_equal': True,
            'automatic_prepare_process_calls_in_adapter': 0, 'automatic_finish_calls_in_adapter': 0}


def planned_launches():
    rows = []
    for mode in PREFIX_MODES:
        for role in ('original', 'native'):
            for launch in range(2 if mode == 'first-run-accept' else 1):
                rows.append({'mode': mode, 'role': role, 'within_observation_launch': launch + 1})
    rows.append({'mode': TARGET_MODE, 'role': 'original', 'within_observation_launch': 1, 'diagnostic_target': True})
    require(len(rows) == 11, 'fixed ten-prefix plus one target starts')
    return rows


def verify_context(value, initial=None, grown=False):
    require(type(value) is dict and value['alive'] is True, 'live held product required')
    process = value['process']
    require(set(process) == {'pid', 'creation_filetime'} and all(type(v) is int and v > 0 for v in process.values()), 'held PID/creation identity')
    require(value['window_pid'] == process['pid'] and value['window_thread'] > 0,
            'actual owned modal HWND thread')
    require(value['window'] > 0 and value['class'] == '#32770' and value['title'] == 'Open Image / Video file',
            'exact ordinary Open modal window')
    require(value['owner'] == value['frame'] > 0 and value['frame_enabled'] is False and value['visible'] is True,
            'actual disabled modal owner')
    require(value['foreground'] == value['window'] and value['focus'] > 0
            and value['focus_root'] == value['window'] and value['focus_pid'] == process['pid'],
            'existing modal foreground/focus without forced activation')
    require(value['dpi'] == value['frame_dpi'] == 96 and value['caret_interval'] == 0xffffffff,
            'actual unchanged 96 DPI and caret environment')
    rect = value['rect']
    require(type(rect) is list and len(rect) == 4 and all(type(v) is int for v in rect), 'literal window rectangle')
    require(0 < rect[2] - rect[0] <= 8192 and 0 < rect[3] - rect[1] < 8192, 'bounded height increment')
    if initial is not None:
        expected = copy.deepcopy(initial)
        if grown: expected['rect'][3] += 1
        require(value == expected, 'roundtrip context/geometry/focus readback differs')
    return value


def modal_roundtrip(backend, index, deadline, persist):
    """Actual operation controller; the portable guards supply a synthetic backend."""
    require(index in (1, 2) and type(index) is int, 'two fixed target Open ordinals')
    require(type(deadline) in (int, float) and math.isfinite(deadline), 'finite existing preparation deadline')
    record = {'schema': SCHEMA, 'kind': KIND, 'index': index, 'status': 'FAIL',
              'deadline': deadline, 'flags': FLAGS, 'height_delta': 1,
              'calls': [], 'readbacks': {}, 'captures': {}, 'errors': [],
              'restore_attempted': False, 'restore_succeeded': False,
              'started_monotonic': backend.now()}
    initial, grew = None, False
    def keep():
        try:
            persist(copy.deepcopy(record))
            return True
        except BaseException:
            record['status'] = 'FAIL'
            record['errors'].append(error_entry('persist'))
            return False
    def call(stage, rect):
        nonlocal grew
        row = {'stage': stage, 'rect': list(rect), 'flags': FLAGS, 'called': False,
               'started_monotonic': backend.now()}
        record['calls'].append(row)
        retained = keep()
        if stage == 'height-plus-one':
            require(retained, 'retain growth intent before mutation')
        row['called'] = True
        result = backend.move(rect, FLAGS)
        # Remember the actual setter result before any later read/write can
        # fail; cleanup must not depend on successfully saving its journal.
        if stage == 'height-plus-one' and result.get('success') is True:
            grew = True
        require(set(result) == {'success', 'last_error_on_failure'} and type(result['success']) is bool,
                'actual SetWindowPos result shape')
        row.update(result, finished_monotonic=backend.now()); keep()
        return result['success']
    try:
        require(backend.now() < deadline, 'preparation deadline before PRE')
        initial = record['readbacks']['initial'] = backend.read()
        verify_context(initial); require(keep(), 'retain initial geometry before mutation')
        record['captures']['PRE'] = backend.capture('PRE'); keep()
        after_pre = record['readbacks']['after_PRE'] = backend.read()
        verify_context(after_pre, initial)
        require(backend.now() < deadline, 'preparation deadline before growth')
        expanded = list(initial['rect']); expanded[3] += 1
        grew = call('height-plus-one', expanded)
        require(grew, 'SetWindowPos height increment failed')
        grown = record['readbacks']['grown'] = backend.read(); keep()
        verify_context(grown, initial, grown=True)
        require(backend.now() < deadline, 'preparation deadline after growth')
    except BaseException:
        record['errors'].append(error_entry('operation'))
    finally:
        if grew:
            try:
                # Cleanup admission uses ownership, not the possibly changed
                # geometry/focus that caused the operation to fail.
                proof = backend.restore_owner()
                record['restore_owner'] = proof; keep()
                require(proof is True, 'restoration window ownership unproved')
                record['restore_attempted'] = True
                record['restore_succeeded'] = call('restore-original-height', initial['rect'])
                require(record['restore_succeeded'], 'SetWindowPos original height restoration failed')
            except BaseException:
                record['errors'].append(error_entry('restore'))
            if record['restore_attempted']:
                try:
                    restored = record['readbacks']['restored'] = backend.read(); keep()
                    verify_context(restored, initial)
                except BaseException:
                    record['errors'].append(error_entry('restored-readback'))
                try:
                    require(backend.now() < deadline, 'preparation deadline before POST')
                    require(backend.restore_owner() is True, 'POST window ownership unproved')
                    record['captures']['POST'] = backend.capture('POST'); keep()
                    final = record['readbacks']['after_POST'] = backend.read(); keep()
                    verify_context(final, initial)
                except BaseException:
                    record['errors'].append(error_entry('POST'))
        record['finished_monotonic'] = backend.now()
        if not record['errors']:
            try:
                require(grew and record['restore_attempted'] and record['restore_succeeded'], 'completed geometry pair')
                require(list(record['captures']) == ['PRE', 'POST'] and len(record['calls']) == 2,
                        'exact two calls and two single captures')
                require(record['finished_monotonic'] < deadline, 'existing preparation deadline')
                record['status'] = 'OBSERVED_DIAGNOSTIC_ROUNDTRIP'
            except BaseException:
                record['errors'].append(error_entry('completion'))
        keep()
    require(not record['errors'], 'diagnostic roundtrip retained operation/restore failure')
    return record


def safe_name(name):
    require(type(name) is str and name and '\\' not in name and '\0' not in name, 'safe retained path')
    p, w = PurePosixPath(name), PureWindowsPath(name)
    require(not p.is_absolute() and not w.drive and not w.root and ':' not in name
            and str(p) == name and all(x not in ('', '.', '..') for x in name.split('/')),
            'relative canonical retained path')
    require(len(name) <= 1024 and all(ord(c) >= 32 for c in name), 'bounded retained path')
    return name


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args]).decode('utf-8').strip()


def source_snapshot(hosted=False):
    require(git('rev-parse', SOURCE + '^{tree}') == SOURCE_TREE, 'exact retained source tree')
    rows = subprocess.check_output(['git', '-C', str(ROOT), 'ls-tree', '-rz', SOURCE]).split(b'\0')
    files = {}
    for raw in rows:
        if not raw: continue
        header, name = raw.decode().split('\t', 1)
        mode, kind, sha = header.split()
        require(kind == 'blob' and mode == '100644', 'regular exact producer files')
        safe_name(name); path = ROOT / name
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT), 'unchanged producer path')
        body = path.read_bytes()
        require(hashlib.sha1(b'blob ' + str(len(body)).encode() + b'\0' + body).hexdigest() == sha,
                'producer bytes changed: ' + name)
        files[name] = identity(body)
    require(len(files) == 880, 'all 880 producer files')
    for name in ADDED:
        require(name not in files, 'diagnostic support addition collides with producer')
        files[name] = info(ROOT / name)
    head = git('rev-parse', 'HEAD')
    if hosted:
        require(os.environ.get('GITHUB_REPOSITORY') == REPO and os.environ.get('GITHUB_SHA') == head
                and os.environ.get('GITHUB_RUN_ATTEMPT') == '1' and os.environ.get('GITHUB_EVENT_NAME') == 'push'
                and os.environ.get('GITHUB_REF_NAME') == BRANCH, 'actual diagnostic run identity')
        require(git('rev-list', '--parents', '-n', '1', head).split() == [head, SOURCE], 'direct diagnostic child')
        changes = [line.split('\t') for line in git('diff', '--name-status', SOURCE, head).splitlines()]
        require(sorted(changes) == sorted([['A', name] for name in ADDED]), 'only three diagnostic support additions')
        require(set(git('ls-files').splitlines()) == set(files), 'exact 883 tracked files')
    return {'source': SOURCE, 'source_tree': SOURCE_TREE, 'controller_head': head,
            'producer_count': 880, 'support_count': 3, 'files': files,
            'initial_focus_adapter': verify_initial_focus_source()}


def check_snapshot(snapshot):
    for name, expected in snapshot['files'].items():
        path = ROOT / safe_name(name)
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT)
                and info(path) == expected, 'source changed during diagnostic: ' + name)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def api(route):
    require(route.startswith('/repos/' + REPO + '/'), 'repository-only API route')
    token = os.environ.get('GH_TOKEN'); require(token, 'read-only artifact token required')
    request = urllib.request.Request('https://api.github.com' + route,
        headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
                 'X-GitHub-Api-Version': '2022-11-28'})
    return urllib.request.build_opener(NoRedirect()).open(request, timeout=30)


def api_json(route):
    with api(route) as response:
        require(response.status == 200, 'API response status')
        raw = response.read(4 * 1024**2 + 1)
        require(len(raw) <= 4 * 1024**2, 'API JSON bound')
    return json.loads(raw)


def retained_inputs(out):
    base = '/repos/' + REPO
    run = api_json(base + '/actions/runs/' + str(PIN['run']))
    job = api_json(base + '/actions/jobs/' + str(PIN['job']))
    artifact = api_json(base + '/actions/artifacts/' + str(PIN['artifact']))
    require(run['id'] == PIN['run'] and run['run_attempt'] == 1 and run['head_sha'] == SOURCE
            and run['head_commit']['tree_id'] == SOURCE_TREE and run['event'] == 'push'
            and run['head_branch'] == 'P7_Final_Candidate' and run['workflow_id'] == 456216375,
            'exact sixth producer identity')
    require(job['id'] == PIN['job'] and job['run_id'] == PIN['run'] and job['run_attempt'] == 1
            and job['head_sha'] == SOURCE and job['name'] == PIN['job_name']
            and job['status'] == 'completed' and job['conclusion'] == 'failure', 'retained failed ARM job')
    require(artifact['id'] == PIN['artifact'] and artifact['name'] == PIN['name']
            and artifact['size_in_bytes'] == PIN['bytes'] and artifact['digest'] == 'sha256:' + PIN['sha256']
            and artifact['expired'] is False and artifact['workflow_run'] == {
                'id': PIN['run'], 'repository_id': 1445577784, 'head_repository_id': 1445577784,
                'head_branch': 'P7_Final_Candidate', 'head_sha': SOURCE}, 'retained archive API binding')
    require(job['started_at'] <= artifact['created_at'] <= artifact['updated_at'] <= job['completed_at'],
            'retained artifact within exact completed job')
    route = base + '/actions/artifacts/' + str(PIN['artifact']) + '/zip'
    require(artifact['archive_download_url'] == 'https://api.github.com' + route, 'retained download route')
    save(out / 'provenance/api.json', {'run': run, 'job': job, 'artifact': artifact})
    try:
        response = api(route)
    except urllib.error.HTTPError as error:
        require(error.code == 302, 'single authenticated artifact redirect')
        location = error.headers.get('Location', ''); error.close()
    else:
        response.close(); raise AssertionError('expected signed artifact redirect')
    target = urllib.parse.urlsplit(location)
    require(target.scheme == 'https' and target.hostname and not target.username and not target.password
            and not target.fragment and target.port in (None, 443), 'HTTPS artifact redirect without credentials')
    # No authentication header on the signed host, and no second redirect.
    request = urllib.request.Request(location, headers={'Accept': 'application/octet-stream'})
    archive_path = out / 'provenance/retained-producer.zip'
    size, checksum = 0, hashlib.sha256()
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response, archive_path.open('xb') as output:
        require(response.status == 200, 'retained ZIP download status')
        if response.headers.get('Content-Length') is not None:
            require(int(response.headers['Content-Length']) == PIN['bytes'], 'retained ZIP HTTP size')
        for chunk in iter(lambda: response.read(1024**2), b''):
            size += len(chunk); require(size <= PIN['bytes'] <= ZIP_LIMIT, 'retained ZIP size bound')
            checksum.update(chunk); output.write(chunk)
    require(size == PIN['bytes'] and checksum.hexdigest() == PIN['sha256'], 'whole retained ZIP SHA')
    inventory, folded, expanded = {}, set(), 0
    selected = set(PE) | {'build.json', 'candidate-selection.json', 'build/original/source-manifest.json',
                         'build/original/version-only-patch.json', 'build/original/version-only-source.tar'}
    with zipfile.ZipFile(archive_path) as archive:
        rows = archive.infolist(); require(0 < len(rows) <= ENTRY_LIMIT, 'complete retained ZIP entry bound')
        for row in rows:
            name = row.filename[:-1] if row.is_dir() else row.filename
            safe_name(name)
            require(row.orig_filename == row.filename and name not in inventory and name.casefold() not in folded,
                    'unique complete retained ZIP paths')
            folded.add(name.casefold())
            require(stat.S_IFMT(row.external_attr >> 16) in (0, stat.S_IFREG, stat.S_IFDIR)
                    and not (row.flag_bits & 1) and row.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                    'regular unencrypted retained ZIP entries')
            require(0 <= row.file_size <= MEMBER_LIMIT and (not row.is_dir() or row.file_size == 0), 'retained ZIP member bound')
            expanded += row.file_size; require(expanded <= EXPANDED_LIMIT, 'retained ZIP expanded bound')
            count, crc, sha = 0, 0, hashlib.sha256()
            with archive.open(row) as stream:
                for chunk in iter(lambda: stream.read(1024**2), b''):
                    count += len(chunk); require(count <= row.file_size, 'retained streaming member bound')
                    crc = binascii.crc32(chunk, crc); sha.update(chunk)
            require(count == row.file_size and crc & 0xffffffff == row.CRC, 'retained member full CRC/size')
            inventory[name] = {'bytes': count, 'sha256': sha.hexdigest(), 'crc32': f'{row.CRC:08x}', 'directory': row.is_dir()}
        require(selected <= set(inventory), 'complete retained PE/build provenance members')
        for name in sorted(selected):
            row = inventory[name]; require(not row['directory'], 'selected retained regular file')
            raw = archive.read(name)
            require(identity(raw) == {k: row[k] for k in ('bytes', 'sha256')}, 'selected retained bytes')
            path = out / name; path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as stream: stream.write(raw)
    save(out / 'provenance/zip-inventory.json', {'whole_zip': {'bytes': size, 'sha256': checksum.hexdigest()},
         'members': inventory, 'expanded_bytes': expanded, 'all_member_crc_and_SHA_verified': True})
    verify_retained_inputs(out)


def verify_retained_inputs(out):
    build = read_json(out / 'build.json'); selection = read_json(out / 'candidate-selection.json')
    require(build['candidate_commit'] == selection['commit'] == SOURCE and build['arch'] == selection['arch'] == 'ARM64'
            and build['version'] == selection['version'] == '1.8.6.9', 'old PE source is separate from current controller')
    require(selection['mode'] == 'FRESH_PGO' and selection['profile_role'] == 'optimized'
            and selection['profile_decision'] == 'PGO_ELIGIBLE' and selection['release_ready'] is False,
            'literal sixth selected ARM executable')
    for name, expected in PE.items():
        raw = (out / name).read_bytes(); require(identity(raw) == expected, 'retained PE exact bytes')
        offset = struct.unpack_from('<I', raw, 60)[0]
        require(raw[:2] == b'MZ' and 64 <= offset <= len(raw) - 26 and raw[offset:offset+4] == b'PE\0\0'
                and struct.unpack_from('<H', raw, offset + 4)[0] == 0xaa64
                and struct.unpack_from('<H', raw, offset + 24)[0] == 0x20b, 'actual ARM64 PE32+ header')
    require(build['original']['exe'] == PE['build/original/product/JPEGsnoop.exe']
            and build['native']['exe'] == selection['exe'] == PE['build/native/JPEGsnoop.exe']
            and build['desktop_runner'] == PE['build/NativeUiDesktopRunner.exe']
            and build['file_drop_source'] == PE['build/P44FileDropSource.exe'], 'all four PE receipts')
    for role in ('original', 'native'):
        require(build[role]['ordinary_executable'] is True and build[role]['observer_additions'] is False,
                'unmodified ordinary product binaries')
    for name, expected in build['support'].items():
        require(info(ROOT / safe_name(name)) == expected, 'retained ordinary helper bytes')
    require(info(out / 'build/original/source-manifest.json') == build['original']['source_manifest']
            and info(out / 'build/original/version-only-source.tar') == build['original']['source_archive'],
            'retained original source manifest/archive')
    return build


class LaunchRecorder:
    """Forward exact P44 Popen calls and keep their real handles until joined."""
    def __init__(self, api_module, out, registry):
        self.api, self.out, self.registry = api_module, out, registry
        self.real = subprocess.Popen
        self.expected, self.rows, self.handles = planned_launches(), [], []
        self.active = None

    def popen(self, *args, **kwargs):
        require(self.active is not None and len(self.rows) < len(self.expected), 'fixed product launch admission')
        expected = self.expected[len(self.rows)]
        require((expected['mode'], expected['role']) == self.active, 'exact prefix/target launch order')
        executable = self.out / ('build/original/product/JPEGsnoop.exe' if expected['role'] == 'original'
                                 else 'build/native/JPEGsnoop.exe')
        require(args == ([str(executable)],) and Path(kwargs['cwd']) == self.out / 'workspace/inputs',
                'unchanged one-argument ordinary executable and cwd')
        require(not kwargs['env'].get('GH_TOKEN') and not kwargs['env'].get('GITHUB_TOKEN'), 'no artifact token in products')
        row = {**expected, 'ordinal': len(self.rows) + 1, 'status': 'LAUNCH_ATTEMPTED',
               'exe': info(executable), 'argv': list(args[0]), 'cwd': str(kwargs['cwd'])}
        self.rows.append(row); save(self.out / 'launches.json', self.rows)
        process = self.real(*args, **kwargs)
        self.handles.append(process)
        row['process'] = self.registry.process(process)
        row['status'] = 'RUNNING'; save(self.out / 'launches.json', self.rows)
        return process

    def join_completed(self):
        from P7ShellEnvironment import _prefix_joined_times
        require(len(self.handles) == len(self.rows), 'no unproved Popen construction')
        for process, row in zip(self.handles, self.rows):
            if 'dead' not in row:
                row['dead'] = self.registry.dead(process)
                row['joined_process_times'] = _prefix_joined_times(self.registry, process)
                require(row['dead']['identity'] == row['process'], 'held prefix launch identity')
                expected = 2 if row['mode'] == 'first-run-decline' else 0
                require(row['dead']['exit_code'] == expected, 'unchanged normal product exit code')
                row['status'] = 'JOINED_NORMAL'
        save(self.out / 'launches.json', self.rows)


class SubprocessNamespace:
    def __init__(self, recorder): self.recorder = recorder
    def __getattr__(self, name):
        return self.recorder.popen if name == 'Popen' else getattr(subprocess, name)


class ModalBackend:
    def __init__(self, context, probe, window, frame):
        self.context, self.probe, self.window, self.frame = context, probe, window, frame
        self.anchor = None

    def now(self): return time.monotonic()

    def read(self):
        p, g = self.probe, self.probe.g
        p.alive(); p.own(self.window); p.own(self.frame)
        require(g.iswindow(self.window) and g.iswindow(self.frame), 'existing modal and frame')
        process = self.context.registry.process(p.process)
        require(p.process is self.context.process_handle and process == self.context.report['process'], 'actual held target identity')
        pid, focus_pid = p.W.DWORD(), p.W.DWORD()
        thread = g.pidof(self.window, p.C.byref(pid))
        focus = p.focus(self.window)
        require(focus and g.pidof(focus, p.C.byref(focus_pid)), 'actual focus readback')
        cursor = p.W.POINT(); require(g.getcursor(p.C.byref(cursor)), 'actual cursor readback')
        value = {'process': process, 'alive': p.process.poll() is None,
            'window': self.window, 'window_pid': pid.value, 'window_thread': thread,
            'class': g.txt(g.klass, self.window), 'title': g.txt(g.title, self.window),
            'owner': p.get_window(self.window, 4), 'frame': self.frame,
            'frame_enabled': bool(g.enabled(self.frame)), 'visible': bool(g.visible(self.window)),
            'rect': g.coords(g.rect, self.window), 'frame_rect': g.coords(g.rect, self.frame),
            'dpi': g.dpi(self.window), 'frame_dpi': g.dpi(self.frame),
            'foreground': g.foreground(), 'focus': focus, 'focus_pid': focus_pid.value,
            'focus_root': g.getancestor(focus, 2), 'focus_id': g.controlid(focus),
            'focus_class': g.txt(g.klass, focus), 'cursor': [cursor.x, cursor.y],
            'caret_interval': p.get_blink()}
        if self.anchor is None:
            verify_context(value); self.anchor = copy.deepcopy(value)
        return value

    def restore_owner(self):
        p, g, a = self.probe, self.probe.g, self.anchor
        if a is None or p.process is not self.context.process_handle or p.process.poll() is not None:
            return False
        if self.context.registry.process(p.process) != a['process']:
            return False
        if not g.iswindow(self.window) or not g.iswindow(self.frame):
            return False
        pid = p.W.DWORD(); thread = g.pidof(self.window, p.C.byref(pid))
        frame_pid = p.W.DWORD(); g.pidof(self.frame, p.C.byref(frame_pid))
        return (pid.value == frame_pid.value == a['process']['pid'] and thread == a['window_thread']
                and p.get_window(self.window, 4) == self.frame
                and g.txt(g.klass, self.window) == a['class']
                and g.txt(g.title, self.window) == a['title'])

    def move(self, rect, flags):
        require(flags == FLAGS, 'only NOACTIVATE|NOZORDER')
        x, y, right, bottom = rect
        self.probe.C.set_last_error(0)
        success = bool(self.probe.g.move(self.window, None, x, y, right-x, bottom-y, flags))
        return {'success': success, 'last_error_on_failure': None if success else self.probe.C.get_last_error()}

    def capture(self, name):
        return self.context.single_capture(self.window, name)


class DiagnosticTarget:
    """Only binding/cleanup for one target, never StartupAdmission completion."""
    def __init__(self, api_module, out, work, fixture, sequence, recorder):
        self.api, self.out, self.work, self.fixture = api_module, out, work, fixture
        self.sequence, self.registry, self.recorder = sequence, sequence.registry, recorder
        self.mode, self.role = TARGET_MODE, 'original'
        self.executable = out / 'build/original/product/JPEGsnoop.exe'
        self.folder = out / 'diagnostic-target'
        self.directory = out / 'shell-environment/diagnostic-target'
        self.directory.mkdir(parents=True); self.folder.mkdir(); (self.folder / 'records').mkdir()
        self.seed = sequence.seed()
        self.process_handle, self.frame, self.snapshot_probe = None, None, None
        self.opened_windows, self.roundtrips, self.errors = [], [], []
        self.report = {'schema': SCHEMA, 'kind': KIND, 'status': 'RUNNING', 'mode': self.mode, 'role': self.role,
            'process': None, 'exe': info(self.executable), 'expected_input_folder': str(work / 'inputs'),
            'seed': info(sequence.directory / 'seed.json'), 'old_StartupAdmission_target_admitted': False,
            'errors': self.errors, 'roundtrips': self.roundtrips}

    def flush(self): save(self.directory / 'target.json', self.report)

    def bind(self, process):
        actual = self.registry.process(process)
        require(process.args == [str(self.executable)], 'target ordinary original argv')
        if self.process_handle is not None:
            require(process is self.process_handle and actual == self.report['process'], 'idempotent same held Popen bind')
            return
        require(actual['creation_filetime'] > self.recorder.rows[9]['joined_process_times']['exit_filetime'],
                'target created after all ten prefix product joins')
        self.process_handle, self.report['process'] = process, actual
        self.flush()

    def __enter__(self):
        shell = self.api.shell_environment
        self.old_slots = (shell._active_startup, shell._active_role)
        require(self.old_slots == (None, None) and not shell._unsafe_role, 'quiescent producer binding slots')
        require(self.api.ui.registry_snapshot() is None, 'absent product profile before target')
        before = self.registry.packet(); shell.validate_packet(before)
        save(self.directory / 'before.json', before)
        shell.verify_startup_packet(self.seed, before, 'before')
        self.registry.restore(self.seed['packet']['trees'][shell.COMMON], self.directory / 'restore-before.json',
                              before['trees'][shell.COMMON])
        start = self.registry.packet(); save(self.directory / 'start.json', start)
        shell.verify_startup_packet(self.seed, start, 'start')
        self.report['binding_slots_before'] = {'active_startup': None, 'active_role': None}
        shell._active_startup = shell._active_role = self
        self.report['binding_slots_during'] = 'BOTH_THIS_DIAGNOSTIC_CONTEXT'
        try:
            self.flush()
        except BaseException:
            # __exit__ is not called when __enter__ raises.
            shell._active_startup, shell._active_role = self.old_slots
            raise
        return self

    def post_preparation(self):
        """Save raw packet first, then independently retain both old predicates."""
        shell = self.api.shell_environment
        packet = self.registry.packet(); shell.validate_packet(packet)
        path = self.directory / 'post-preparation.json'
        save(path, packet)
        results = {'raw_packet_saved_before_comparators': info(path)}
        try:
            shell.verify_startup_packet(self.seed, packet, 'post-preparation')
            results['MRU_readonly'] = {'status': 'PASS'}
        except BaseException:
            results['MRU_readonly'] = {'status': 'FAIL', 'error': traceback.format_exc()}
        try:
            folder = self.folder / 'shell-preparation'
            report = read_json(folder / 'report.json')
            first, second = (report['states'][name] for name in ('open-1-initial', 'open-2-initial'))
            strict = shell.verify_open_repeatability(first['state'], second['state'],
                (folder / first['samples'][0]['file']).read_bytes(), (folder / second['samples'][0]['file']).read_bytes())
            results['strict_Open1_Open2'] = {'status': 'PASS', 'result': strict}
        except BaseException:
            results['strict_Open1_Open2'] = {'status': 'FAIL', 'error': traceback.format_exc()}
        self.report['post_preparation'] = results
        self.flush()

    def single_capture(self, window, label):
        from PIL import Image
        require(label in ('PRE', 'POST') and len(self.opened_windows) in (1, 2), 'fixed PRE/POST target capture')
        ordinal = len(self.opened_windows)
        if self.snapshot_probe is None:
            folder = self.folder / 'roundtrip-single-frames'
            folder.mkdir(); (folder / 'records').mkdir()
            report = {'schema': SCHEMA, 'kind': KIND, 'mode': 'single-live-roundtrip-frames',
                      'states': {}, 'single_frames': [], 'no_repaint_or_stability_wait': True}
            self.snapshot_probe = self.base_probe(self.process_handle, folder, report, 96)
        p = self.snapshot_probe
        require(len(p.report['single_frames']) < 4 and (ordinal, label) not in
                [(row['open'], row['label']) for row in p.report['single_frames']], 'at most four distinct single frames')
        row = {'open': ordinal, 'label': label, 'sequence': p.sequence, 'status': 'FAIL', 'errors': []}
        p.report['single_frames'].append(row)
        try:
            try: row['controls_before'] = p.state(window)
            except BaseException: row['errors'].append(error_entry('controls-before'))
            p.prepare_caret(window, 'live_without_redraw')
            path, raw = p.read_raw_capture(window)
            width, height, flags = p.decode_capture(raw)
            row.update(file=path.relative_to(p.folder).as_posix(), raw=identity(raw), width=width, height=height, flags=flags)
            png = p.folder / f'open-{ordinal}-{label}.png'
            Image.frombytes('RGB', (width, height), raw[20:]).save(png)
            row['png'] = {'file': png.name, **info(png)}
            try: row['controls_after'] = p.state(window)
            except BaseException: row['errors'].append(error_entry('controls-after'))
            row['status'] = 'SINGLE_FRAME_RETAINED' if not row['errors'] else 'SINGLE_FRAME_WITH_METADATA_ERROR'
        except BaseException:
            row['errors'].append(error_entry('single-frame'))
            raise
        finally:
            candidate = p.folder / 'records' / f'p7-desktop-{p.sequence:06d}.bin'
            if candidate.exists(): row['retained_raw_on_exit'] = info(candidate)
            p.sequence += 1
            save(p.folder / 'report.json', p.report)
        require(not row['errors'], 'single-frame metadata failure retained without retry')
        return copy.deepcopy(row)

    def __exit__(self, kind, value, tb):
        shell = self.api.shell_environment
        try:
            require(self.process_handle is not None, 'target launch creation is unproved')
            self.report['dead'] = self.registry.dead(self.process_handle)
            require(self.report['dead']['identity'] == self.report['process'], 'target held-dead identity')
            self.report['joined_process_times'] = shell._prefix_joined_times(self.registry, self.process_handle)
            after = self.registry.packet(); shell.validate_packet(after)
            save(self.directory / 'after-app.json', after)
            self.registry.restore(self.seed['packet']['trees'][shell.COMMON], self.directory / 'restore-after.json',
                                  after['trees'][shell.COMMON])
            restored = self.registry.packet(); save(self.directory / 'restored.json', restored)
            self.report['common_restored'] = restored['trees'][shell.COMMON] == self.seed['packet']['trees'][shell.COMMON]
            for stage, packet in (('after-app', after), ('restored', restored)):
                try: shell.verify_startup_packet(self.seed, packet, stage)
                except BaseException: self.errors.append(error_entry('old-MRU-readonly-' + stage))
            require(self.report['common_restored'], 'target COMMON exact restoration')
        except BaseException:
            self.errors.append(error_entry('target-cleanup'))
        finally:
            shell._active_startup, shell._active_role = self.old_slots
            self.report['binding_slots_restored'] = (shell._active_startup, shell._active_role) == self.old_slots
            if kind is not None:
                self.errors.append({'step': 'target-body', 'error': ''.join(traceback.format_exception(kind, value, tb))})
            self.report['status'] = 'DIAGNOSTIC_TARGET_FINISHED'
            self.report['qualification_status'] = 'NOT_EVALUATED'
            self.flush()
        return False


def target_observation(api_module, out, fixture, recorder):
    import winreg
    import P122RuntimeBaseline as g
    shell, work = api_module.shell_environment, out / 'workspace'
    sequence = shell._startup_admission
    require(sequence is not None and len(sequence.admission.state['completed']) == 4,
            'four original cold traces before the first target hot role')
    require(len(recorder.rows) == 10 and all(row['status'] == 'JOINED_NORMAL' for row in recorder.rows),
            'all ten unchanged prefix product starts normally joined')
    base_probe = api_module.ExternalProbe
    with DiagnosticTarget(api_module, out, work, fixture, sequence, recorder) as context:
        context.base_probe = base_probe
        class LayoutProbe(base_probe):
            def opened(self, caption):
                window = super().opened(caption)
                if self.report['mode'] == 'process-shell-preparation':
                    require(caption == 'Open Image / Video file' and len(context.opened_windows) < 2, 'exact two target Opens')
                    context.opened_windows.append({'hwnd': window, 'cancel_attempted': False})
                return window

            def settle_common_dialog(self, window, name):
                require(self.report['mode'] == 'process-shell-preparation'
                        and name == f'open-{len(context.opened_windows)}-initial', 'roundtrip only in fixed preparation Opens')
                index = len(context.opened_windows)
                backend = ModalBackend(context, self, window, context.frame)
                path = context.folder / 'roundtrips' / f'open-{index}.json'
                record = modal_roundtrip(backend, index, self.report['started_monotonic'] + PREPARATION_SECONDS,
                                         lambda value: save(path, value))
                context.roundtrips.append({'path': path.relative_to(out).as_posix(), 'identity': info(path), 'status': record['status']})
                context.flush()
                return super().settle_common_dialog(window, name)

            def press(self, window, identifier):
                if identifier == 2 and self.report['mode'] == 'process-shell-preparation':
                    rows = [row for row in context.opened_windows if row['hwnd'] == window]
                    require(len(rows) == 1 and rows[0]['cancel_attempted'] is False, 'one Cancel attempt per target Open')
                    rows[0]['cancel_attempted'] = True
                return super().press(window, identifier)

        db = work / 'database'; db.mkdir(exist_ok=True)
        database = db / 'JPEGsnoop_db.dat'
        if not database.exists(): g.seed_database(api_module.ui.ROOT, db)
        database_before = info(database)
        default = Path(os.environ['APPDATA']) / 'JPEGsnoop'
        default_existed = default.exists()
        default_before = {p.relative_to(default).as_posix(): info(p) for p in default.rglob('*') if p.is_file()} if default_existed else None
        report = {'schema': SCHEMA, 'kind': KIND, 'scope': 'ORIGINAL_FIRST_HOT_PREPARATION_ONLY',
                  'mode': TARGET_MODE, 'status': 'RUNNING_DIAGNOSTIC', 'states': {}, 'application_results': {},
                  'exe': info(context.executable), 'actual_dpi_required': 96, 'inputs': fixture,
                  'database_before': database_before, 'preparation_invocations': 0,
                  'initial_focus_adapter': verify_initial_focus_source(), 'errors': []}
        process, p, created = None, None, False
        api_module.ExternalProbe = LayoutProbe
        try:
            # Literal accepted-profile setup used by the ordinary observer.
            require(api_module.ui.registry_snapshot() is None, 'target profile must be absent')
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG): created = True
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\General') as key:
                for name, value in [('EulaAccepted', 1), ('UpdateAuto', 0), ('DbSubmitNet', 0)]:
                    winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
                winreg.SetValueEx(key, 'UserDbPath', 0, winreg.REG_SZ, str(db) + os.sep)
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\Coach') as key:
                for name in ('DecodeIdct', 'ReprocessAuto'): winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0)
            report['profile_before'] = api_module.ui.registry_snapshot()
            environment = dict(os.environ, P44_CAPTURE_DIRECTORY=str(context.folder / 'records'))
            recorder.active = (TARGET_MODE, 'original')
            with (context.folder / 'stdout.log').open('wb') as stdout, (context.folder / 'stderr.log').open('wb') as stderr:
                process = recorder.popen([str(context.executable)], cwd=work / 'inputs', env=environment, stdout=stdout, stderr=stderr)
                p = LayoutProbe(process, context.folder, report, 96)
                frame = context.frame = g.wait(p.frame, 'actual complete application frame', 40)
                report['observed_startup'] = p.state(frame)
                g.activate(frame, report)
                require(g.move(frame, None, 40, 40, 900, 700, FLAGS), 'unchanged ordinary frame viewport')
                try:
                    initial_focus_only(p, frame)
                    report['preparation_invocations'] = 1
                    shell.prepare_process(api_module, p, frame)
                except BaseException:
                    report['errors'].append(error_entry('target-preparation'))
                finally:
                    # This happens even when old strict frame/triple checks
                    # fail, and before the independent Open/MRU comparisons.
                    try: context.post_preparation()
                    except BaseException: report['errors'].append(error_entry('raw-post-preparation-packet'))
                # A comparison failure never skips ordinary Cancel/close.
                for opened in context.opened_windows:
                    window = opened['hwnd']
                    if g.iswindow(window) and not opened['cancel_attempted']:
                        p.own(window); require(p.get_window(window, 4) == frame, 'owned failed preparation modal')
                        opened['cancel_attempted'] = True
                        p.press(window, 2)
                        p.closed('Open Image / Video file', frame)
                require(g.post(frame, 0x10, 0, 0), 'normal target WM_CLOSE')
                report['exit_code'] = process.wait(timeout=30)
                require(report['exit_code'] == 0, 'normal target exit')
                report['profile_after'] = api_module.ui.registry_snapshot()
        except BaseException:
            report['errors'].append(error_entry('target-operation'))
        finally:
            # Restore controller callbacks even if cleanup itself fails.
            api_module.ExternalProbe = base_probe
            try:
                if process is not None:
                    if process.poll() is None:
                        process.kill(); process.wait(timeout=15)
                        report['forced_target_termination'] = True
                    report['dead'] = context.registry.dead(process)
                    if created: g.erase(g.REG)
                    report['profile_restored'] = api_module.ui.registry_snapshot() is None
                    require(report['profile_restored'], 'target product profile restoration')
                else:
                    report['unproved_launch'] = True
                    # Parent restores any remaining profile only after the
                    # entire owned runner job is actually drained.
                if process is not None and 'dead' in report and not default_existed and default.exists():
                    require(default.is_dir() and not any(default.iterdir()), 'unexpected default directory contents')
                    default.rmdir()
                elif process is not None and 'dead' in report and default_existed:
                    require({q.relative_to(default).as_posix(): info(q) for q in default.rglob('*') if q.is_file()} == default_before,
                            'default directory changed')
                report['database_after'] = info(database)
                require(report['database_after'] == database_before, 'target database unchanged')
                require(not any((work / 'outputs').iterdir()), 'no target product output')
                for key, name in (('jpeg', 'p44-fixture.jpg'), ('concatenated', 'p44-concatenated.jpg')):
                    require(info(work / 'inputs' / name) == fixture[key], 'target immutable physical input')
                require(info(context.executable) == report['exe'], 'target executable unchanged')
                report['stdout'] = info(context.folder / 'stdout.log')
                report['stderr'] = info(context.folder / 'stderr.log')
                require(report['stdout']['bytes'] == report['stderr']['bytes'] == 0, 'unchanged quiet ordinary target')
            except BaseException:
                report['errors'].append(error_entry('target-finally'))
            report['status'] = 'DIAGNOSTIC_TARGET_CLOSED' if process is not None and process.poll() is not None else 'DIAGNOSTIC_TARGET_INCOMPLETE'
            report['qualification_status'] = 'NOT_EVALUATED'
            context.report['primary_diagnostic_report'] = str((context.folder / 'report.json').relative_to(out))
            context.report['opened_windows'] = context.opened_windows
            save(context.folder / 'report.json', report)
            context.errors.extend(report['errors'])
            context.flush()
    return context.report


class DiagnosticHostOwner:
    """Same held-runner cleanup boundary, with no full-cohort admission claim."""
    def __init__(self, api_module, out):
        import P122RuntimeBaseline as g
        self.api, self.out = api_module, out
        self.registry, self.safe = api_module.shell_environment.Registry(), True
        self.cursor_g = g
        cursor = g.W.POINT()
        require(g.getcursor(g.C.byref(cursor)), 'host cursor baseline')
        self.cursor_before = [cursor.x, cursor.y]
        self.directory = out / 'shell-environment'; self.directory.mkdir()
        self.phases = {PHASE: [*PREFIX_MODES, 'DIAGNOSTIC_ORIGINAL_HOT_PREPARATION_ONLY']}
        self.host = self.registry.packet(); api_module.shell_environment.validate_packet(self.host)
        require(api_module.ui.registry_snapshot() is None, 'never overwrite an existing product profile')
        self.report = {'schema': SCHEMA, 'kind': KIND, 'status': 'RUNNING', 'sid': self.registry.sid,
            'owner_pid': os.getpid(), 'phases': list(self.phases), 'phase_results': [],
            'current_phase': PHASE, 'workspace': str(out / 'workspace'), 'host_restored': False,
            'qualification_status': 'NOT_EVALUATED', 'profile_before': None}
        self.report['cursor_before'] = self.cursor_before
        save(self.directory / 'host-before.json', self.host)
        self.flush()

    def flush(self): save(self.directory / 'owner.json', self.report)
    def __enter__(self): return self

    def run(self):
        shell, out = self.api.shell_environment, self.out
        desktop = out / ('desktop-' + PHASE + '.jsonl')
        command = [out / 'build/NativeUiDesktopRunner.exe', desktop, str(RUNNER_SECONDS), '--',
                   sys.executable, Path(__file__).resolve(), '--observe', '--out', out]
        row = {'phase': PHASE, 'status': 'FAIL', 'launch_attempted': False, 'joined': False,
               'command': [str(x) for x in command]}
        self.report['phase_results'].append(row); self.flush()
        process = None
        try:
            env = dict(os.environ)
            for name in ('GH_TOKEN', 'GITHUB_TOKEN'): env.pop(name, None)
            with (out / 'observe-startup-prefix-and-target.log').open('xb') as log:
                # A failed prelaunch journal is known not to have launched a
                # runner. Publish the unsafe/attempted state only adjacent to
                # the actual Popen call; a Popen exception remains unproved.
                self.flush()
                self.safe = False; row['launch_attempted'] = True
                process = subprocess.Popen([str(x) for x in command], env=env, stdout=log, stderr=subprocess.STDOUT)
                row['runner_identity'] = self.registry.process(process); self.flush()
                row['runner_return_code'] = process.wait(timeout=OUTER_SECONDS)
            require(row['runner_return_code'] == 0, 'diagnostic child retained a failure')
            shell.desktop_cleanup(desktop, row['runner_identity'], successful=True)
            self.api.ui.verify_desktop(desktop)
            row['status'] = 'PASS'
        except BaseException:
            row['error'] = traceback.format_exc()
            raise
        finally:
            if process is not None:
                if process.poll() is None:
                    process.kill(); process.wait(timeout=15); row['outer_forced_runner_exit'] = True
                row['runner_dead'] = self.registry.dead(process)
            else:
                row['unproved_launch'] = row['launch_attempted']
            if desktop.exists():
                try:
                    shell.desktop_cleanup(desktop, row['runner_identity'])
                    require(process is not None and row['runner_dead']['identity'] == row['runner_identity'],
                            'actual current held runner death')
                    row['joined'] = self.safe = True; row['desktop'] = info(desktop)
                except BaseException: row['cleanup_proof_error'] = traceback.format_exc()
            self.flush()

    def __exit__(self, kind, value, tb):
        shell = self.api.shell_environment
        try:
            require(self.safe is True, 'outer cleanup blocked by unproved owned drain')
            current = self.registry.packet(); shell.validate_packet(current)
            save(self.directory / 'host-cleanup-before.json', current)
            self.registry.restore(self.host['trees'][shell.COMMON], self.directory / 'host-restore.json',
                                  current['trees'][shell.COMMON])
            after = self.registry.packet(); save(self.directory / 'host-after.json', after)
            require(after['trees'][shell.COMMON] == self.host['trees'][shell.COMMON], 'host COMMON exact restoration')
            require(all(after['trees'][root] == current['trees'][root] for root in shell.VIEWS),
                    'cleanup must not write read-only view/MRU branches')
            self.report['profile_before_cleanup'] = self.api.ui.registry_snapshot()
            if self.report['profile_before_cleanup'] is not None:
                import P122RuntimeBaseline as g
                g.erase(g.REG)
                self.report['profile_cleanup_after_owned_drain'] = True
            self.report['profile_after_cleanup'] = self.api.ui.registry_snapshot()
            require(self.report['profile_after_cleanup'] is None, 'literal absent host product profile')
            self.report['cursor_restore_succeeded'] = bool(self.cursor_g.setcursor(*self.cursor_before))
            point = self.cursor_g.W.POINT()
            require(self.cursor_g.getcursor(self.cursor_g.C.byref(point)), 'host cursor restoration readback')
            self.report['cursor_after'] = [point.x, point.y]
            require(self.report['cursor_restore_succeeded'] and self.report['cursor_after'] == self.cursor_before,
                    'host cursor restored after actual owned drain')
            self.report['host_restored'] = True
            self.report['status'] = 'DIAGNOSTIC_HOST_RESTORED'
        except BaseException:
            self.report['cleanup_error'] = traceback.format_exc()
            self.report['status'] = 'DIAGNOSTIC_CLEANUP_FAILED'
            raise
        finally:
            if kind is not None:
                self.report['operation_error'] = ''.join(traceback.format_exception(kind, value, tb))
            self.report['current_phase'] = None; self.flush()
        return False


def child_phase(out):
    require(os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted', 'declared Windows diagnostic only')
    require(not os.environ.get('GH_TOKEN') and not os.environ.get('GITHUB_TOKEN'), 'no API token in observer/products')
    check_snapshot(read_json(out / 'provenance/source-before.json'))
    verify_retained_inputs(out)
    import ctypes as C
    from ctypes import wintypes as W
    import P7OrdinaryProductUi as ordinary
    import P122RuntimeBaseline as g
    ordinary.configure()
    require(tuple(ordinary.ui.PHASES[PHASE][:4]) == PREFIX_MODES, 'literal startup mode prefix')
    shell = ordinary.shell_environment
    work = out / 'workspace'
    fixture = ordinary.ui.fixtures(work / 'inputs')
    (work / 'outputs').mkdir(); require(not any((work / 'outputs').iterdir()), 'fresh shared outputs')
    registry = shell.Registry()
    recorder = LaunchRecorder(ordinary, out, registry)
    original_subprocess = ordinary.ui.subprocess
    get_blink = g.api(g.U, 'GetCaretBlinkTime', W.UINT)
    set_blink = g.api(g.U, 'SetCaretBlinkTime', W.BOOL, W.UINT)
    before_blink = get_blink(); cursor = W.POINT()
    require(g.getcursor(C.byref(cursor)), 'initial cursor')
    result = {'schema': SCHEMA, 'kind': KIND, 'status': 'FAIL', 'prefix_modes': list(PREFIX_MODES),
              'planned_starts': planned_launches(), 'errors': [], 'qualification_status': 'NOT_EVALUATED',
              'fixtures': fixture, 'caret_before': before_blink}
    ordinary.ui.subprocess = SubprocessNamespace(recorder)
    try:
        result['caret_set_succeeded'] = bool(set_blink(0xffffffff))
        result['caret_during'] = get_blink()
        require(result['caret_set_succeeded'] and result['caret_during'] == 0xffffffff, 'same startup caret readback')
        require(g.setcursor(0, 0), 'same startup cursor position')
        for mode in PREFIX_MODES:
            for role in ('original', 'native'):
                recorder.active = (mode, role)
                exe = out / ('build/original/product/JPEGsnoop.exe' if role == 'original' else 'build/native/JPEGsnoop.exe')
                observed = ordinary.ui.observe(exe, mode, out / role / mode, work, fixture, 96)
                require(observed['status'] == 'OBSERVED', 'unchanged prefix observation completed')
                recorder.join_completed()
        result['prefix_observations'] = 8
        result['prefix_actual_starts'] = len(recorder.rows)
        target_observation(ordinary, out, fixture, recorder)
        recorder.join_completed()
        result['target'] = read_json(out / 'shell-environment/diagnostic-target/target.json')
        result['target_primary'] = read_json(out / 'diagnostic-target/report.json')
        target = result['target']
        require(len(recorder.rows) == 11 and result['target_primary']['preparation_invocations'] == 1, 'ten prefix plus one target')
        require(len(target['opened_windows']) == 2 and all(row['cancel_attempted'] for row in target['opened_windows']),
                'exact two target Open/Cancel attempts')
        require(len(target['roundtrips']) == 2 and not target['errors'], 'both completed roundtrips and honest cleanup')
        require(not result['target_primary']['errors'] and not result['target_primary'].get('forced_target_termination', False),
                'normal close despite independently retained comparisons')
        require(all(target['post_preparation'][key]['status'] == 'PASS' for key in ('MRU_readonly', 'strict_Open1_Open2')),
                'old strict RGB/MRU failure retained')
        result['status'] = 'DIAGNOSTIC_COMPLETE_NOT_QUALIFICATION'
    except BaseException:
        result['errors'].append(error_entry('child'))
    finally:
        ordinary.ui.subprocess = original_subprocess
        result['prefix_subprocess_namespace_restored'] = ordinary.ui.subprocess is original_subprocess
        try:
            require(len(recorder.handles) == len(recorder.rows), 'inner environment restore blocked by unproved launch')
            result['inner_dead_proofs'] = [registry.dead(process) for process in recorder.handles]
            result['caret_end'] = get_blink()
            result['caret_restore_succeeded'] = bool(set_blink(before_blink))
            result['caret_restored'] = get_blink()
            result['cursor_restored'] = bool(g.setcursor(cursor.x, cursor.y))
            require(result['caret_restore_succeeded'] and result['caret_restored'] == before_blink
                    and result['cursor_restored'], 'unchanged inner caret/cursor restoration')
            require(result['caret_end'] == 0xffffffff, 'actual final caret before inner restoration')
        except BaseException:
            result['errors'].append(error_entry('child-environment-restore'))
        result['actual_product_start_attempts'] = len(recorder.rows)
        result['actual_held_product_handles'] = len(recorder.handles)
        for name in ('shell-environment/diagnostic-target/target.json', 'diagnostic-target/report.json'):
            if (out / name).exists(): result.setdefault('retained_target_reports', {})[name] = info(out / name)
        save(out / 'diagnostic-child.json', result)
        print(json.dumps({'status': result['status'], 'kind': KIND, 'errors': result['errors'],
                          'actual_product_start_attempts': len(recorder.rows)}, ensure_ascii=True), flush=True)
    require(not result['errors'], 'bounded diagnostic child failed; all available raw retained')
    return result


def seal(out):
    rows, total = {}, 0
    for path in sorted(out.rglob('*')):
        require(not path.is_symlink(), 'diagnostic evidence symlink')
        if not path.is_file() or path == out / 'sealed-files.json': continue
        name = path.relative_to(out).as_posix(); safe_name(name)
        require(path.stat().st_size <= MEMBER_LIMIT, 'bounded diagnostic evidence member')
        sha = hashlib.sha256(); size = 0
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024**2), b''):
                size += len(chunk); sha.update(chunk)
        total += size
        require(len(rows) < ENTRY_LIMIT and total <= EXPANDED_LIMIT, 'bounded complete diagnostic evidence')
        rows[name] = {'bytes': size, 'sha256': sha.hexdigest()}
    save(out / 'sealed-files.json', {'schema': SCHEMA, 'kind': KIND, 'files': rows, 'total_bytes': total,
                                   'qualification_status': 'NOT_EVALUATED'})
    return {'files': len(rows), 'bytes': total, 'manifest': info(out / 'sealed-files.json')}


def native(out):
    require(os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted', 'declared hosted Windows native collection')
    source = source_snapshot(hosted=True)
    out.mkdir(parents=True, exist_ok=False)
    save(out / 'provenance/source-before.json', source)
    result = {'schema': SCHEMA, 'kind': KIND, 'status': 'FAIL', 'release_ready': False,
              'controller_commit': source['controller_head'], 'retained_PE_source': SOURCE,
              'qualification_status': 'NOT_EVALUATED', 'product_builds': 0, 'errors': []}
    try:
        retained_inputs(out)
        import P7OrdinaryProductUi as ordinary
        ordinary.configure()
        with DiagnosticHostOwner(ordinary, out) as owner:
            gate = ordinary.CaretCohortGate(owner, out, owner.phases)
            context = {'scope': KIND, 'arch': 'ARM64', 'controller_commit': source['controller_head'],
                       'retained_PE_source': SOURCE, 'build': info(out / 'build.json'), 'phases': owner.phases}
            with ordinary.caret_environment.CaretEnvironmentOwner(out / 'caret-environment',
                    'persisted-and-runtime', gate, context) as caret:
                caret.apply(); caret.boundary('before-phase')
                try: owner.run()
                finally:
                    if gate.safe: caret.boundary('after-phase')
        result['status'] = 'DIAGNOSTIC_COMPLETE_NOT_QUALIFICATION'
    except BaseException:
        result['errors'].append(error_entry('native'))
    finally:
        try:
            check_snapshot(source)
            result['source_unchanged'] = True
            if (out / 'build.json').exists(): verify_retained_inputs(out)
        except BaseException: result['errors'].append(error_entry('final-source-PE-binding'))
        for name in ('diagnostic-child.json', 'shell-environment/diagnostic-target/target.json'):
            if (out / name).exists(): result.setdefault('receipts', {})[name] = read_json(out / name)
        if result['errors']: result['status'] = 'FAIL_DIAGNOSTIC_ONLY'
        save(out / 'diagnostic-result.json', result)
        result['sealed_evidence'] = seal(out)
        summary = {key: value for key, value in result.items() if key != 'receipts'}
        target = result.get('receipts', {}).get('shell-environment/diagnostic-target/target.json')
        if target:
            summary['target_predicates'] = target.get('post_preparation')
            summary['target_errors'] = target.get('errors')
            summary['roundtrips'] = target.get('roundtrips')
        print(json.dumps(summary, ensure_ascii=True), flush=True)
    require(not result['errors'], 'diagnostic failure is retained; no qualification result is promoted')
    return result


def preflight(out):
    """Explicit synthetic failure-path checks; no Windows/product/API activity."""
    from unittest import mock
    import ctypes
    require(not os.environ.get('GH_TOKEN') and not os.environ.get('GITHUB_TOKEN'), 'pure checks receive no token')
    out.mkdir(parents=True, exist_ok=False)
    before = {name: info(ROOT / name) for name in (*ADDED, *PRODUCER_HELPERS)}
    result = {'schema': SCHEMA, 'status': 'FAIL', 'fixture_scope': 'EXPLICITLY_SYNTHETIC',
        'cases': [], 'source_inputs': before, 'product_executions': 0, 'compiler_executions': 0,
        'Win32_calls': 0, 'network_calls': 0, 'qualification_replays': 0}
    cases = result['cases']
    def accept(name, callback):
        callback(); cases.append({'name': name, 'expected': 'ACCEPT', 'status': 'PASS'})
    def reject(name, callback, verify=lambda: None):
        caught = None
        try: callback()
        except AssertionError as error: caught = str(error)
        require(caught is not None, 'expected synthetic rejection: ' + name)
        verify(); cases.append({'name': name, 'expected': 'REJECT', 'status': 'PASS', 'error': caught})

    class Backend:
        def __init__(self, fault=None):
            self.fault, self.clock, self.reads = fault, 1.0, 0
            self.events, self.moves, self.captures, self.saved = [], [], [], []
            self.rect = [48, 91, 673, 571]
            self.persist_failed = False
        def now(self): return self.clock
        def read(self):
            self.reads += 1; self.events.append('read')
            value = {'process': {'pid': 12, 'creation_filetime': 40}, 'alive': True,
                'window': 100, 'window_pid': 12, 'window_thread': 13,
                'class': '#32770', 'title': 'Open Image / Video file',
                'owner': 90, 'frame': 90, 'frame_enabled': False, 'visible': True,
                'rect': list(self.rect), 'frame_rect': [40, 40, 940, 740],
                'dpi': 96, 'frame_dpi': 96, 'foreground': 100, 'focus': 101,
                'focus_pid': 12, 'focus_root': 100, 'focus_id': 1148,
                'focus_class': 'Edit', 'cursor': [0, 0], 'caret_interval': 0xffffffff}
            if self.fault == 'wrong-pid': value['window_pid'] = 99
            if self.fault == 'wrong-foreground': value['foreground'] = 90
            if self.fault == 'wrong-dpi': value['dpi'] = 144
            if self.fault == 'wrong-focus': value['focus_root'] = 90
            if self.fault == 'grown-read' and self.reads == 3: raise AssertionError('synthetic grown read failure')
            if self.fault == 'grown-rect' and self.reads == 3: value['rect'][3] += 2
            if self.fault == 'grown-focus' and self.reads == 3: value['focus'] += 1
            if self.fault == 'restored-rect' and self.reads == 4: value['rect'][3] += 1
            return value
        def restore_owner(self):
            self.events.append('restore-owner')
            return self.fault != 'unsafe-restore'
        def capture(self, label):
            self.events.append(label); self.captures.append(label)
            if self.fault == label + '-fail': raise AssertionError('synthetic ' + label + ' failure')
            return {'label': label, 'raw': identity(('SYNTHETIC-' + label).encode())}
        def move(self, rect, flags):
            require(flags == 0x14, 'literal two SetWindowPos flags')
            self.events.append('move'); self.moves.append(list(rect))
            failure = ((self.fault == 'grow-fail' and len(self.moves) == 1)
                       or (self.fault == 'restore-fail' and len(self.moves) == 2))
            if not failure: self.rect = list(rect)
            if self.fault == 'expire-after-grow' and len(self.moves) == 1: self.clock = 61.0
            return {'success': not failure, 'last_error_on_failure': 5 if failure else None}
        def persist(self, row):
            if self.fault == 'persist-before-grow' and row['calls'] and not self.persist_failed:
                self.persist_failed = True; raise OSError('synthetic growth-intent write failure')
            if self.fault == 'persist-after-grow' and row['calls'] and row['calls'][0].get('success') and not self.persist_failed:
                self.persist_failed = True; raise OSError('synthetic post-growth write failure')
            self.saved.append(copy.deepcopy(row))

    try:
        with mock.patch.object(urllib.request.OpenerDirector, 'open', side_effect=AssertionError('network forbidden')) as net, \
             mock.patch.object(subprocess, 'Popen', side_effect=AssertionError('process forbidden')) as processes, \
             mock.patch.object(ctypes, 'WinDLL', create=True, side_effect=AssertionError('Win32 forbidden')) as win32, \
             tempfile.TemporaryDirectory(prefix='synthetic-', dir=out) as tmp:
            temp = Path(tmp)
            accept('literal-initial-focus-prefix-excludes-both-automatic-hooks', verify_initial_focus_source)
            def schedule_check():
                rows = planned_launches()
                require(len(rows) == 11 and sum(row['mode'] == 'first-run-accept' for row in rows) == 4
                        and [(row['mode'], row['role']) for row in rows[6:10]] ==
                        [('shell-cold', 'original'), ('shell-cold', 'native'), ('shell-preparation', 'original'), ('shell-preparation', 'native')]
                        and rows[-1]['diagnostic_target'] is True, 'exact ten-plus-one source schedule')
            accept('fixed-ten-prefix-plus-one-target-schedule', schedule_check)
            for ordinal in (1, 2):
                def positive(ordinal=ordinal):
                    b = Backend(); row = modal_roundtrip(b, ordinal, 60.0, b.persist)
                    require(row['status'] == 'OBSERVED_DIAGNOSTIC_ROUNDTRIP'
                            and b.moves == [[48, 91, 673, 572], [48, 91, 673, 571]]
                            and b.captures == ['PRE', 'POST'] and row['errors'] == [], 'one exact geometry/capture pair')
                    require(b.events.index('PRE') < b.events.index('move')
                            and b.events.index('POST') > max(i for i, value in enumerate(b.events) if value == 'move'),
                            'PRE/POST straddle both actual setter calls')
                accept('normal-roundtrip-open-' + str(ordinal), positive)
            failures = [
                ('wrong-pid', 0), ('wrong-foreground', 0), ('wrong-dpi', 0), ('wrong-focus', 0),
                ('expired-before', 0), ('PRE-fail', 0), ('persist-before-grow', 0), ('grow-fail', 1),
                ('grown-read', 2), ('grown-rect', 2), ('grown-focus', 2), ('expire-after-grow', 2),
                ('unsafe-restore', 1), ('restore-fail', 2), ('restored-rect', 2), ('POST-fail', 2),
                ('persist-after-grow', 2)]
            for fault, count in failures:
                backend = Backend(fault)
                if fault == 'expired-before': backend.clock = 61.0
                def failed_check(backend=backend, count=count, fault=fault):
                    require(len(backend.moves) == count and backend.saved[-1]['status'] == 'FAIL', 'bounded failed geometry calls')
                    require(len(backend.captures) <= 2 and len(backend.moves) <= 2, 'no capture or setter retries')
                    if count == 2: require(backend.moves[-1] == [48, 91, 673, 571], 'original restoration even after intermediate failure')
                    if fault == 'persist-before-grow': require(backend.saved[-1]['calls'][0]['called'] is False,
                                                              'journal-only intent is not an actual setter call')
                    if fault == 'expire-after-grow': require(backend.captures == ['PRE'], 'no POST beyond original deadline')
                reject(fault, lambda backend=backend: modal_roundtrip(backend, 1, 60.0, backend.persist), failed_check)
            b = Backend()
            reject('third-open-rejected-before-any-action', lambda: modal_roundtrip(b, 3, 60.0, b.persist),
                   lambda: require(not b.events and not b.moves and not b.captures, 'no third Open actions'))

            bound = object.__new__(DiagnosticTarget)
            bound.registry = types.SimpleNamespace(process=lambda process: {'pid': 12, 'creation_filetime': 200})
            bound.executable = Path('SYNTHETIC.exe'); bound.process_handle = None; bound.report = {}
            bound.recorder = types.SimpleNamespace(rows=[{}] * 9 + [{'joined_process_times': {'exit_filetime': 100}}])
            bound.flush = lambda: None
            process = types.SimpleNamespace(args=['SYNTHETIC.exe'])
            accept('idempotent-binding-retains-identical-Popen-object', lambda: (bound.bind(process), bound.bind(process)))
            reject('same-PID-creation-with-different-Popen-object-rejected',
                   lambda: bound.bind(types.SimpleNamespace(args=['SYNTHETIC.exe'])))

            # Exercise the actual new receipt method with a real old RGB
            # predicate and an explicitly synthetic failing MRU readback.
            import P7ShellEnvironment as old_shell
            target = object.__new__(DiagnosticTarget)
            target.directory = temp / 'ordering'; target.folder = temp / 'primary'
            target.report = {}; target.seed = {'synthetic': True}; target.flush = lambda: None
            target.registry = types.SimpleNamespace(packet=lambda: {'synthetic_raw_packet': True})
            def mru_failure(seed, packet, stage):
                require(read_json(target.directory / 'post-preparation.json') == packet, 'raw packet precedes MRU predicate')
                raise AssertionError('synthetic unchanged MRU failure')
            target.api = types.SimpleNamespace(shell_environment=types.SimpleNamespace(
                validate_packet=lambda packet: None, verify_startup_packet=mru_failure,
                verify_open_repeatability=old_shell.verify_open_repeatability))
            prep = target.folder / 'shell-preparation'; prep.mkdir(parents=True)
            (prep / 'one.raw').write_bytes(b'SYNTHETIC_RGB_A'); (prep / 'two.raw').write_bytes(b'SYNTHETIC_RGB_B')
            save(prep / 'report.json', {'states': {
                'open-1-initial': {'state': {'synthetic': 1}, 'samples': [{'file': 'one.raw'}]},
                'open-2-initial': {'state': {'synthetic': 1}, 'samples': [{'file': 'two.raw'}]}}})
            def retained_both():
                target.post_preparation()
                require(all(target.report['post_preparation'][name]['status'] == 'FAIL'
                            for name in ('MRU_readonly', 'strict_Open1_Open2')), 'independent old RGB and MRU failures')
            accept('raw-registry-before-independent-RGB-and-MRU-failures', retained_both)

            entering = object.__new__(DiagnosticTarget)
            fake_shell = types.SimpleNamespace(_active_startup=None, _active_role=None, _unsafe_role=False,
                COMMON='SYNTHETIC', validate_packet=lambda value: None, verify_startup_packet=lambda *args: None)
            entering.api = types.SimpleNamespace(shell_environment=fake_shell,
                                                 ui=types.SimpleNamespace(registry_snapshot=lambda: None))
            entering.directory = temp / 'entering'; entering.report = {}
            entering.seed = {'packet': {'trees': {'SYNTHETIC': {}}}}
            entering.registry = types.SimpleNamespace(packet=lambda: {'trees': {'SYNTHETIC': {}}}, restore=lambda *args: None)
            entering.flush = mock.Mock(side_effect=AssertionError('synthetic post-slot journal failure'))
            reject('entry-journal-failure-restores-both-binding-slots', entering.__enter__,
                   lambda: require(fake_shell._active_startup is None and fake_shell._active_role is None,
                                   'both slots roll back when __enter__ fails'))

            # Exercise the real owner launch method and the unchanged caret
            # gate. A failed second journal precedes Popen and must preserve
            # the known-no-launch cleanup admission.
            import P7OrdinaryProductUi as ordinary
            pending = object.__new__(DiagnosticHostOwner)
            pending.api = ordinary; pending.out = temp / 'no-launch'; pending.out.mkdir()
            pending.safe = True; pending.phases = {PHASE: list(PREFIX_MODES)}
            pending.registry = types.SimpleNamespace(sid='S-1-SYNTHETIC')
            pending.report = {'sid': pending.registry.sid, 'phases': [PHASE], 'phase_results': []}
            pending.flush = mock.Mock(side_effect=[None, AssertionError('synthetic prelaunch journal failure'), None])
            def no_launch_cleanup_admitted():
                row = pending.report['phase_results'][0]
                require(pending.safe is True and row['launch_attempted'] is False and row['joined'] is False
                        and row['status'] == 'FAIL' and row['unproved_launch'] is False,
                        'failed journal retains actual no-launch state')
                gate = ordinary.CaretCohortGate(pending, pending.out, pending.phases)
                require(gate.safe is True and gate.proof() == {'state': 'NO_LAUNCH_ATTEMPTED'},
                        'actual caret gate admits known-no-launch restoration')
                require(processes.call_count == 0, 'no Popen before failed journal')
            reject('prelaunch-journal-failure-preserves-known-no-launch-cleanup', pending.run, no_launch_cleanup_admitted)

            owner = object.__new__(DiagnosticHostOwner)
            owner.api = types.SimpleNamespace(shell_environment=types.SimpleNamespace())
            owner.registry = types.SimpleNamespace(packet=mock.Mock(side_effect=AssertionError('must not read registry')))
            owner.safe = False; owner.report = {}; owner.directory = temp / 'owner'
            reject('unproved-owned-drain-blocks-all-host-cleanup-APIs', lambda: owner.__exit__(None, None, None),
                   lambda: require(owner.registry.packet.call_count == 0, 'zero cleanup reads/writes before drain proof'))
            require(net.call_count == processes.call_count == win32.call_count == 0, 'pure checks crossed runtime boundary')
        require(len(cases) == 28 and len({row['name'] for row in cases}) == 28, 'fixed 28 portable cases')
        require({name: info(ROOT / name) for name in before} == before, 'source unchanged after portable controls')
        result.update(status='PASS_PURE_ARM_LAYOUT_GUARDS_ONLY', source_unchanged=True,
                      counts={'total': len(cases), 'accept': sum(row['expected'] == 'ACCEPT' for row in cases),
                              'reject': sum(row['expected'] == 'REJECT' for row in cases)})
    except BaseException:
        result['error'] = traceback.format_exc()
        raise
    finally:
        save(out / 'preflight.json', result)
        print(json.dumps({key: result[key] for key in ('status', 'counts', 'error') if key in result}, ensure_ascii=True), flush=True)
    return result


def main():
    require(__debug__, 'optimized Python is not admitted')
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--preflight', action='store_true')
    modes.add_argument('--native', action='store_true')
    modes.add_argument('--observe', action='store_true')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve()
    if args.preflight:
        require(not out.exists() and out != ROOT, 'fresh portable-output directory')
        return preflight(out)
    require(out.parent == ROOT and out.name == '_arm_layout_roundtrip' and not out.is_symlink(), 'fixed bounded diagnostic output')
    if args.observe:
        require(out.is_dir(), 'parent-owned diagnostic output')
        return child_phase(out)
    require(not out.exists(), 'fresh diagnostic native output')
    return native(out)


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    try:
        main()
    except BaseException:
        print(json.dumps({'status': 'FAIL_DIAGNOSTIC_ONLY', 'release_ready': False,
                          'error': traceback.format_exc()}, ensure_ascii=True), flush=True)
        raise
