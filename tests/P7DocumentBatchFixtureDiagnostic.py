#!/usr/bin/env python3
"""Fixed two-phase x64 fixture-history diagnostic on retained ordinary PEs.

One fresh startup-shell and one document-batch phase retain the original
role order, fixture admission and real scenario bodies. A single fixed original
Open/Cancel prefix is added immediately before the first Batch Complete role.
This is diagnostic evidence, never an 18-scenario qualification.
"""
from __future__ import annotations
import argparse
import ast
import base64
import binascii
import hashlib
import itertools
import json
import math
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import stat
import struct
import subprocess
import sys
import time
import traceback
import types
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
REPO = 'matedwq/JPEGSnoop'
SOURCE = '70bb93326670fbe639f9b3d5cf75fdd2317e4775'
SOURCE_TREE = '531b4f7b56eaf4256d8e01c23d29be6a1c46df10'
PUBLICATION_PARENT = '6ae54114e00258231fa85ff1d4e22f345e92adbf'
PUBLICATION_PARENT_TREE = 'ddafb0b8e990dd9acbbc8d4ff73b4a5bbe0e068f'
BRANCH = 'P7_AMD64_Batch_Boundary_Prefix'
ADDED = ('tests/P7DocumentBatchFixtureDiagnostic.py',
         '.github/workflows/document-batch-fixture-diagnostic.yml',
         'docs/P7_DOCUMENT_BATCH_FIXTURE_DIAGNOSTIC.md')
MODIFIED = {
 'tests/P44ProductBatch.py': {'bytes': 22953, 'sha256': 'd21cb8e6323d2215e498b67885e23234ee1d646e390acd81d311a9c34b32fdb1'},
 'tests/P7ShellEnvironment.py': {'bytes': 181281, 'sha256': 'edac42c38cb5b51db1d400b594fa98ab676f48f7454085555f61e686f4be88ea'},
}
SCHEMA = 'p7-document-batch-fixture-diagnostic-v1'
KIND = 'DIAGNOSTIC_ONLY_BATCH_BOUNDARY_PREFIX_RETAINED_SEVENTH_PE'
PHASE_NAMES = ('startup-shell', 'document-batch')
DOCUMENT_MODES = ('document', 'batch-complete', 'batch-stop')
RUNNER_SECONDS, OUTER_SECONDS = 600, 630
PIN = {'run': 49989871078, 'job': 154099241113,
       'job_name': 'ordinary_ui (windows-2025-vs2026, x64, amd64, x64)',
       'artifact': 17090342958, 'name': 'final-ui-x64', 'bytes': 619436652,
       'sha256': '77d351ee2db1d943e20c1644cce2a7462c24203fed11a10e582aca3a73862241'}
PE = {
 'build/original/product/JPEGsnoop.exe': {'bytes': 4590592, 'sha256': 'd399a8f4f49de631645b73e8b4a7a46f8f3b2cdc24a5200d6747140109d2519d'},
 'build/native/JPEGsnoop.exe': {'bytes': 2448896, 'sha256': '006ead05bc369a2c6066c493e017595165dc6c8a2b4a03ab7271008705240e51'},
 'build/NativeUiDesktopRunner.exe': {'bytes': 314368, 'sha256': 'adbf81550054064a57715106cece30283ece032692663e38659ecb10e92b8367'},
 'build/P44FileDropSource.exe': {'bytes': 236032, 'sha256': 'f3e79c8e90a2e18140bd8b4bfa92a1b49034b7e18c0982103343b5e283839221'},
}
ZIP_LIMIT, EXPANDED_LIMIT, MEMBER_LIMIT, ENTRY_LIMIT = 768 * 1024**2, 24 * 1024**3, 128 * 1024**2, 12000
PRIVATE_ZIP = 'provenance/retained-producer.zip'
EXCLUDED_EVIDENCE = ('workspace/', PRIVATE_ZIP)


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
            'exact seventh producer identity')
    require(job['id'] == PIN['job'] and job['run_id'] == PIN['run'] and job['run_attempt'] == 1
            and job['head_sha'] == SOURCE and job['name'] == PIN['job_name']
            and job['status'] == 'completed' and job['conclusion'] == 'failure', 'retained failed x64 job')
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


def source_snapshot(hosted=False):
    """Bind the retained producer separately from the actual diagnostic head."""
    require(git('rev-parse', SOURCE + '^{tree}') == SOURCE_TREE, 'exact seventh producer tree')
    require(git('rev-parse', PUBLICATION_PARENT + '^{tree}') == PUBLICATION_PARENT_TREE,
            'exact preserved failed diagnostic parent tree')
    rows = subprocess.check_output(['git', '-C', str(ROOT), 'ls-tree', '-rz', SOURCE]).split(b'\0')
    producer, current = {}, {}
    for raw in rows:
        if not raw: continue
        header, name = raw.decode('utf-8').split('\t', 1)
        mode, kind, blob = header.split(); safe_name(name)
        require(kind == 'blob' and mode in ('100644', '100755'), 'regular producer source entry')
        path = ROOT / name
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT), 'actual source path')
        body = path.read_bytes()
        old = subprocess.check_output(['git', '-C', str(ROOT), 'show', SOURCE + ':' + name]) if name in MODIFIED else body
        require(hashlib.sha1(b'blob ' + str(len(old)).encode() + b'\0' + old).hexdigest() == blob, 'literal producer blob: ' + name)
        if name in MODIFIED: require(identity(body) == MODIFIED[name], 'reviewed fixture-only source: ' + name)
        producer[name] = identity(old); current[name] = identity(body)
    require(len(producer) == 889 and set(MODIFIED) <= set(producer), 'complete seventh source inventory')
    for name in ADDED:
        require(name not in producer, 'new support paths only')
        current[name] = info(ROOT / name)
    head = git('rev-parse', 'HEAD')
    if hosted:
        require(os.environ.get('GITHUB_REPOSITORY') == REPO and os.environ.get('GITHUB_SHA') == head
                and os.environ.get('GITHUB_RUN_ATTEMPT') == '1' and os.environ.get('GITHUB_EVENT_NAME') == 'push'
                and os.environ.get('GITHUB_REF_NAME') == BRANCH, 'real diagnostic controller identity')
        require(git('rev-list', '--parents', '-n', '1', head).split() == [head, PUBLICATION_PARENT],
                'direct changed-source child of the preserved failed diagnostic')
        changes = [line.split('\t') for line in git('diff', '--name-status', SOURCE, head).splitlines()]
        require(sorted(changes) == sorted([['A', name] for name in ADDED] + [['M', name] for name in MODIFIED]),
                'exact three additions and two fixture-only modifications')
        require(set(git('ls-files').splitlines()) == set(current), 'exact 892 tracked diagnostic files')
        require(git('diff', '--name-only', 'HEAD') == '', 'tracked source is clean')
    return {'retained_PE_source': SOURCE, 'retained_PE_source_tree': SOURCE_TREE,
            'publication_parent': PUBLICATION_PARENT, 'publication_parent_tree': PUBLICATION_PARENT_TREE,
            'controller_head': head, 'producer_files': producer, 'files': current,
            'producer_count': 889, 'unchanged_count': 887, 'modified_support_count': 2, 'added_support_count': 3,
            'qualification_status': 'NOT_EVALUATED', 'product_source_changes': 0}


def check_snapshot(snapshot):
    require(snapshot['retained_PE_source'] == SOURCE and snapshot['retained_PE_source_tree'] == SOURCE_TREE,
            'source snapshot producer binding')
    require(snapshot['controller_head'] == git('rev-parse', 'HEAD'), 'actual diagnostic HEAD unchanged')
    for name, expected in snapshot['files'].items():
        path = ROOT / safe_name(name)
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT)
                and info(path) == expected, 'source changed during observation: ' + name)


def verify_retained_inputs(out):
    out = Path(out)
    build = read_json(out / 'build.json'); selection = read_json(out / 'candidate-selection.json')
    require(build['candidate_commit'] == selection['commit'] == SOURCE and build['arch'] == selection['arch'] == 'x64'
            and build['version'] == selection['version'] == '1.8.6.9', 'retained PE source remains seventh')
    require(selection['mode'] == 'LTCG' and selection['profile_role'] == 'reference'
            and selection['profile_decision'] == 'RETAIN_LTCG_OR_REVIEW' and selection['release_ready'] is False,
            'exact seventh selected x64 executable')
    for name, expected in PE.items():
        raw = (out / name).read_bytes(); require(identity(raw) == expected, 'exact retained PE bytes')
        require(len(raw) >= 64 and raw[:2] == b'MZ', 'retained MZ header')
        offset = struct.unpack_from('<I', raw, 60)[0]
        require(64 <= offset <= len(raw) - 26 and raw[offset:offset + 4] == b'PE\0\0'
                and struct.unpack_from('<H', raw, offset + 4)[0] == 0x8664
                and struct.unpack_from('<H', raw, offset + 24)[0] == 0x20b, 'actual x64 PE32+ header')
    require(build['original']['exe'] == PE['build/original/product/JPEGsnoop.exe']
            and build['native']['exe'] == selection['exe'] == PE['build/native/JPEGsnoop.exe']
            and build['desktop_runner'] == PE['build/NativeUiDesktopRunner.exe']
            and build['file_drop_source'] == PE['build/P44FileDropSource.exe'], 'all four retained PE bindings')
    for role in ('original', 'native'):
        require(build[role]['ordinary_executable'] is True and build[role]['observer_additions'] is False,
                'ordinary products without instrumentation')
    for name, expected in build['support'].items():
        safe_name(name)
        producer = subprocess.check_output(['git', '-C', str(ROOT), 'show', SOURCE + ':' + name])
        require(identity(producer) == expected, 'retained producer helper identity')
        require(info(ROOT / name) == (MODIFIED[name] if name in MODIFIED else expected),
                'only the two declared fixture helpers differ in this controller')
    require(info(out / 'build/original/source-manifest.json') == build['original']['source_manifest']
            and info(out / 'build/original/version-only-source.tar') == build['original']['source_archive'],
            'literal retained original source archive and manifest')
    require(build['original_commit'] == 'a3b71686340c479512bf4e1a47ba5fc873fcc6d7', 'frozen original source revision')
    return build


class DiagnosticOwner:
    """Two real phases; reuse the actual held-runner/startup/restore methods.

    The full owner constructor is intentionally not invoked: its twelve-mode
    admission describes an eight-phase qualification. This declared subset
    has three later modes and never invents six missing completed phases.
    """
    def __init__(self, api_module, out):
        self.api, self.out = api_module, Path(out)
        shell = api_module.shell_environment
        self.phases = {name: tuple(api_module.FINAL_PHASES[name]) for name in PHASE_NAMES}
        require(tuple(self.phases) == PHASE_NAMES and self.phases['document-batch'] == DOCUMENT_MODES, 'fixed two-phase plan')
        shell.verify_startup_schedule(self.phases)
        require([mode for modes in self.phases.values() for mode in modes if mode in shell.MODES] == list(DOCUMENT_MODES),
                'only three actual later modes in this diagnostic')
        self.directory = self.out / 'shell-environment'; self.directory.mkdir(exist_ok=False)
        self.registry, self.safe = shell.Registry(), True
        self.report = {'schema': SCHEMA, 'kind': KIND, 'scope': 'TWO_PHASE_DIAGNOSTIC_SHELL_OWNER',
            'status': 'RUNNING', 'phases': list(self.phases), 'modes': list(DOCUMENT_MODES),
            'sid': self.registry.sid, 'owner_pid': os.getpid(), 'phase_results': [],
            'workspace': str(self.out / 'workspace'), 'current_phase': None, 'host_restored': False,
            'qualification_status': 'NOT_EVALUATED', 'complete_eight_phase_cohort_claim': False,
            'write_root': shell.COMMON, 'readonly_roots': [shell.VIEWS[0]],
            'readonly_bagmru_remainder': {'root': shell.VIEWS[1], 'except_root_value': shell.STARTUP_MRU_NAME},
            'startup_owned_value': shell.startup_mru_scope(), 'limits': shell.LIMITS,
            'values_types_presence_only': True}
        self.host = self.registry.packet(); shell.validate_packet(self.host)
        require(self.api.ui.registry_snapshot() is None, 'never overwrite an existing application profile')
        shell.save(self.directory / 'host-before.json', self.host)
        self.report['host_before'] = shell.file_identity(self.directory / 'host-before.json')
        shell.save(self.directory / 'owner.json', self.report)

    def __enter__(self): return self

    def run_phase(self, phase, command, log, desktop):
        require(phase in PHASE_NAMES, 'no additional diagnostic phase')
        return self.api.shell_environment.ShellEnvironmentOwner.run_phase(self, phase, command, log, desktop)

    def __exit__(self, kind, value, tb):
        # The inherited method compares against self.phases, which truthfully
        # contains these two observed phases, and performs the actual restore.
        return self.api.shell_environment.ShellEnvironmentOwner.__exit__(self, kind, value, tb)


def diagnostic_caret_context(out, source, phases):
    return {'scope': KIND, 'arch': 'x64', 'controller_commit': source['controller_head'],
            'retained_PE_source': SOURCE, 'build': info(Path(out) / 'build.json'),
            'phases': {name: list(modes) for name, modes in phases.items()},
            'complete_eight_phase_cohort_claim': False}


def observe_phase(out, phase):
    require(os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted', 'hosted Windows diagnostic')
    require(phase in PHASE_NAMES and not os.environ.get('GH_TOKEN') and not os.environ.get('GITHUB_TOKEN'),
            'fixed child phase without API credentials')
    out = Path(out).resolve()
    source = read_json(out / 'provenance/source-before.json'); check_snapshot(source); verify_retained_inputs(out)
    import P7OrdinaryProductUi as ordinary
    ordinary.configure()
    result = {'schema': SCHEMA, 'kind': KIND, 'phase': phase, 'status': 'FAIL', 'errors': [],
              'retained_PE_source': SOURCE, 'controller_commit': source['controller_head'],
              'qualification_status': 'NOT_EVALUATED'}
    try:
        ordinary.ui.observe_pair(out / 'build/original/product/JPEGsnoop.exe', out / 'build/native/JPEGsnoop.exe',
                                 out, 'x64', 96, phase)
        result['status'] = 'OBSERVED_EXISTING_PHASE'
    except BaseException: result['errors'].append(error_entry('existing-observe-pair'))
    finally:
        try: check_snapshot(source); verify_retained_inputs(out)
        except BaseException: result['errors'].append(error_entry('child-source-and-PE-after'))
        if result['errors']: result['status'] = 'FAIL'
        save(out / ('diagnostic-phase-' + phase + '.json'), result)
        print(json.dumps(result, ensure_ascii=True), flush=True)
    require(not result['errors'], 'original phase failure retained; no replacement/retry')
    return result


def verify_document_roles(api, out, phases):
    """Explicit three-mode adapter; the inherited per-role predicates remain."""
    from P7ShellEnvironment import (COMMON, VIEWS, LIMITS, PREPARATION_SECONDS, STARTUP_MRU_NAME, startup_mru_scope,
        load, file_identity, validate_packet, verify_restore, desktop_cleanup, verify_startup,
        assert_input_folder, verify_mouse_caption, verify_captures)
    fixed_refresh = api.shell_environment.fixed_refresh
    MODES = DOCUMENT_MODES
    out = Path(out); directory = out / 'shell-environment'
    owner = load(directory / 'owner.json')
    assert owner['schema'] == SCHEMA and owner['status'] == 'PASS' and owner['host_restored']
    assert owner['scope'] == 'TWO_PHASE_DIAGNOSTIC_SHELL_OWNER'
    assert owner['phases'] == list(phases) and owner['modes'] == list(MODES)
    assert owner['write_root'] == COMMON and owner['readonly_roots'] == [VIEWS[0]] and owner['limits'] == LIMITS
    assert owner['readonly_bagmru_remainder'] == {'root': VIEWS[1], 'except_root_value': STARTUP_MRU_NAME}
    assert owner['startup_owned_value'] == startup_mru_scope()
    assert owner['values_types_presence_only'] is True and owner['current_phase'] is None
    assert type(owner['owner_pid']) is int and owner['owner_pid'] > 0
    for key, name in (('host_before', 'host-before.json'), ('host_after', 'host-after.json'), ('canonical', 'canonical.json')):
        assert file_identity(directory / name) == owner[key]
    host, canonical, after = [load(directory / name) for name in ('host-before.json', 'canonical.json', 'host-after.json')]
    cleanup_before = load(directory / 'host-cleanup-before.json')
    for packet in (host, canonical, after, cleanup_before):
        validate_packet(packet); assert packet['sid'] == owner['sid']
    assert after['trees'][COMMON] == host['trees'][COMMON]
    assert all(after['trees'][root] == cleanup_before['trees'][root] for root in VIEWS)
    verify_restore(directory / 'host-restore.json', host['trees'][COMMON], cleanup_before['trees'][COMMON])
    assert [row['phase'] for row in owner['phase_results']] == list(phases)
    for row in owner['phase_results']:
        assert row['status'] == 'PASS' and row['joined'] and row['launch_attempted'] and row['runner_return_code'] == 0
        assert not any(key in row for key in ('error', 'cleanup_proof_error', 'outer_forced_runner_exit',
                                             'unproved_launch', 'startup_mru_cleanup_error'))
        assert row['runner_dead'] == {'identity': row['runner_identity'], 'wait': 'WAIT_OBJECT_0', 'exit_code': 0}
        path = out / ('desktop-' + row['phase'] + '.jsonl')
        assert file_identity(path) == row['desktop']
        desktop_cleanup(path, row['runner_identity'], successful=True)
    inputs = str(PureWindowsPath(owner['workspace']) / 'inputs')
    assert PureWindowsPath(owner['workspace']).name == 'workspace'
    assert owner['startup_controls'] == verify_startup(api, out, inputs)
    counts = {'roles': 0, 'fixed_open_cancel_cycles': 0, 'second_open_exact_pairs': 0}
    assert {path.name for path in (directory / 'roles').iterdir()} == {'original', 'native'}
    for role in ('original', 'native'):
        assert {path.name for path in (directory / 'roles' / role).iterdir()} == set(MODES)
    processes = set()
    for mode in MODES:
        prepared = []
        for role in ('original', 'native'):
            folder = directory / 'roles' / role / mode
            record = load(folder / 'role.json')
            observed = load(out / role / mode / 'report.json')
            assert record['schema'] == api.shell_environment.SCHEMA and record['status'] == 'PASS'
            assert (record['mode'], record['role'], record['sid']) == (mode, role, owner['sid'])
            assert record['canonical'] == owner['canonical'] and record['exe'] == observed['exe']
            assert record['phase'] in phases and mode in phases[record['phase']]
            process = record['process']
            assert set(process) == {'pid', 'creation_filetime'} and all(type(value) is int and value > 0 for value in process.values())
            token = (process['pid'], process['creation_filetime'])
            assert token not in processes; processes.add(token)
            assert record['cleanup'] == {'identity': process, 'wait': 'WAIT_OBJECT_0', 'exit_code': 0}
            packets = {name: load(folder / (name + '.json')) for name in ('before', 'start', 'after-app', 'restored')}
            for packet in packets.values():
                validate_packet(packet); assert packet['sid'] == owner['sid']
            assert packets['start']['trees'][COMMON] == packets['restored']['trees'][COMMON] == canonical['trees'][COMMON]
            for a, b in (('before', 'start'), ('after-app', 'restored')):
                assert all(packets[a]['trees'][root] == packets[b]['trees'][root] for root in VIEWS)
            verify_restore(folder / 'restore-before.json', canonical['trees'][COMMON], packets['before']['trees'][COMMON])
            verify_restore(folder / 'restore-after.json', canonical['trees'][COMMON], packets['after-app']['trees'][COMMON])
            link = record['preparation']
            assert link == observed['shell_process_preparation'] and link['directory'] == 'shell-preparation' and link['process'] == process
            preparation_folder = out / role / mode / 'shell-preparation'
            assert file_identity(preparation_folder / 'report.json') == link['report']
            preparation = load(preparation_folder / 'report.json')
            assert preparation['kind'] == 'FIXED_PROCESS_SHELL_PREPARATION' and preparation['status'] == 'PREPARED'
            assert preparation['schema'] == api.SCHEMA and preparation['scope'] == api.SCOPE
            assert preparation['role'] == role and preparation['editing_mode'] == mode
            assert preparation['process'] == process and preparation['exe'] == record['exe']
            assert preparation['bound_seconds'] == PREPARATION_SECONDS and preparation['fixed_open_cancel_cycles'] == 2
            start, end = preparation['started_monotonic'], preparation['finished_monotonic']
            assert 0 < start < end <= start + PREPARATION_SECONDS
            assert preparation['expected_input_folder'] == inputs and preparation['before'] == preparation['after']
            assert preparation['before']['inputs'] == {key: observed['inputs'][key] for key in ('jpeg', 'concatenated')}
            assert preparation['before']['database'] == observed['database_before'] and not preparation['before']['outputs']
            assert set(preparation['states']) == {'frame-before', 'open-1-initial', 'open-2-initial', 'frame-after'}
            assert set(preparation['common_dialog_readiness']) == set(fixed_refresh.READINESS_NAMES)
            assert len(preparation['actions']) == 2
            prior = start
            for index, action in enumerate(preparation['actions'], 1):
                assert set(action) == {'index', 'command', 'cancel', 'hwnd', 'is_window_after',
                                       'started_monotonic', 'finished_monotonic'}
                assert prior < action['started_monotonic'] < action['finished_monotonic'] < end
                prior = action['finished_monotonic']
                assert action['index'] == index and action['command'] == 0xe101 and action['cancel'] == 2
                assert type(action['hwnd']) is int and action['hwnd'] > 0 and action['is_window_after'] is False
                state = preparation['states'][f'open-{index}-initial']
                assert_input_folder(state['state'], inputs)
                for sample in state['samples']:
                    sequence = str(int(Path(sample['file']).stem.rsplit('-', 1)[1]))
                    scene = preparation['desktop_capture_scenes'][sequence]
                    assert scene['before']['target_hwnd'] == scene['after']['target_hwnd'] == action['hwnd']
            for report in (preparation, observed):
                assert all(scene[side]['process_pid'] == process['pid'] for scene in report['desktop_capture_scenes'].values()
                           for side in ('before', 'after'))
            verify_mouse_caption(preparation)
            fixed_refresh.verify_preparation(preparation_folder, preparation, api.decode,
                {'phase': record['phase'], 'process': process, 'exe': record['exe']}, assert_input_folder)
            images = verify_captures(api, preparation_folder, preparation)
            assert preparation['states']['frame-before']['state'] == preparation['states']['frame-after']['state']
            assert images['frame-before'] == images['frame-after']
            prepared.append((preparation, images))
            counts['roles'] += 1; counts['fixed_open_cancel_cycles'] += 2
        first, second = prepared
        # Only these new setup observations live outside the unchanged
        # ordinary states. The second fixed Open and both surrounding frames
        # are additional strict A/B surfaces, never a convenient retry.
        for name in ('frame-before', 'open-2-initial', 'frame-after'):
            assert api.ui.contract(first[0]['states'][name]['state'], True) == api.ui.contract(second[0]['states'][name]['state'], False), (
                'fixed preparation A/B complete controls differ', mode, name)
            assert first[1][name] == second[1][name], ('fixed preparation A/B full RGB differs', mode, name)
        counts['second_open_exact_pairs'] += 1
    assert counts == {'roles': 6, 'fixed_open_cancel_cycles': 12, 'second_open_exact_pairs': 3}
    return counts


def verify_document_prefix(api, out, phases):
    """Explicit one-prefix adapter; every existing per-prefix/role predicate remains."""
    from P7ShellEnvironment import (COMMON, VIEWS, PREFIX_POLICY, PREFIX_STATES, prefix_schedule,
        load, file_identity, identity, raw_json, validate_packet, verify_original_prefix_record,
        verify_restore, verify_mouse_caption, verify_captures, assert_input_folder,
        verify_prefix_application_profile, verify_prefix_role_link, verify_open_repeatability,
        verify_document_batch_inputs)
    fixed_refresh = api.shell_environment.fixed_refresh
    out = Path(out); directory = out / 'shell-environment'
    owner = load(directory / 'owner.json'); build = load(out / 'build.json')
    require(tuple(phases) == PHASE_NAMES, 'two actual diagnostic phases')
    require(prefix_schedule(api.FINAL_PHASES)['document-batch'] == DOCUMENT_MODES, 'unchanged full-cohort source policy')
    schedule = {'document-batch': DOCUMENT_MODES}
    root = directory / 'prefixes'
    assert {path.name for path in root.iterdir()} == set(schedule) and all(path.is_dir() for path in root.iterdir())
    assert owner['status'] == 'PASS' and owner['host_restored'] is True
    canonical = load(directory / 'canonical.json'); validate_packet(canonical)
    assert file_identity(directory / 'canonical.json') == owner['canonical']
    assert build['original']['ordinary_executable'] is True and build['original']['observer_additions'] is False
    inputs = str(PureWindowsPath(owner['workspace']) / 'inputs')
    output = {'policy': PREFIX_POLICY, 'fixed_phases': list(schedule), 'prefixes': [],
              'role_links': [], 'within_process_Open_repeatability': [],
              'cold_to_qualified_descriptive_only': [], 'cold_prefix_is_not_AA_control': True}
    tokens = set()
    for phase, modes in schedule.items():
        folder = root / phase; record = load(folder / 'report.json')
        first = load(out / 'original' / modes[0] / 'report.json')
        expected = {'phase': phase, 'first_mode': modes[0], 'exe': build['original']['exe'],
            'canonical': owner['canonical'], 'sid': owner['sid'], 'input_folder': inputs,
            'inputs': {key: first['inputs'][key] for key in ('jpeg', 'concatenated')},
            'database': first['database_before'], 'profile_before': first['profile_before']}
        facts = verify_original_prefix_record(record, expected)
        assert record['schema'] == api.SCHEMA and record['scope'] == api.SCOPE
        assert record['actual_dpi_required'] == first['actual_dpi_required'] == 96
        assert record['profile_entry'] is None and record['profile_restored_snapshot'] is None
        assert record['default_directory_before'] == record['default_directory_after']
        assert type(record['caret_end']) is int and record['caret_end'] == api.caret_environment.INFINITE
        assert not (folder / 'stdout.log').read_bytes() and not (folder / 'stderr.log').read_bytes()
        process = record['process']; token = (process['pid'], process['creation_filetime'])
        assert token not in tokens; tokens.add(token)
        packets = {name: load(folder / (name + '.json')) for name in ('before', 'start', 'after-app', 'restored')}
        for packet in packets.values():
            validate_packet(packet); assert packet['sid'] == owner['sid']
        assert packets['start']['trees'][COMMON] == packets['restored']['trees'][COMMON] == canonical['trees'][COMMON]
        for one, two in (('before', 'start'), ('after-app', 'restored')):
            assert all(packets[one]['trees'][root_name] == packets[two]['trees'][root_name] for root_name in VIEWS)
        verify_restore(folder / 'restore-before.json', canonical['trees'][COMMON], packets['before']['trees'][COMMON])
        verify_restore(folder / 'restore-after.json', canonical['trees'][COMMON], packets['after-app']['trees'][COMMON])
        assert set(record['common_dialog_readiness']) == set(fixed_refresh.READINESS_NAMES)
        verify_mouse_caption(record)
        fixed_refresh.verify_preparation(folder, record, api.decode,
            {'phase': phase, 'process': process, 'exe': build['original']['exe']}, assert_input_folder)
        images = verify_captures(api, folder, record)
        assert set(images) == set(PREFIX_STATES)
        assert record['states']['frame-before']['state'] == record['states']['frame-after']['state']
        assert images['frame-before'] == images['frame-after']
        assert record['readiness_samples'] == sum(len(rows) for rows in record['common_dialog_readiness'].values())
        assert record['sequence_count'] == 12 + record['readiness_samples'] == len(record['desktop_capture_scenes'])
        desktop = api.ui.verify_desktop(out / ('desktop-' + phase + '.jsonl'))
        assert record['external_capture']['desktop'] == desktop['created']
        assert record['external_capture']['backend'] == api.SCOPE and record['external_capture']['no_product_observer'] is True
        assert record['external_capture']['no_PrintWindow'] is True and record['external_capture']['raw_flags'] == api.FLAGS
        for scene in record['desktop_capture_scenes'].values():
            for side in ('before', 'after'):
                assert scene[side]['process_pid'] == process['pid']
        for index, action in enumerate(record['actions'], 1):
            state = record['states'][f'open-{index}-initial']
            assert_input_folder(state['state'], inputs)
            for sample in state['samples']:
                number = str(int(Path(sample['file']).stem.rsplit('-', 1)[1]))
                scene = record['desktop_capture_scenes'][number]
                assert scene['before']['target_hwnd'] == scene['after']['target_hwnd'] == action['hwnd']
        output['prefixes'].append({**facts, 'report': file_identity(folder / 'report.json'),
                                   'process': process, 'readiness_samples': record['readiness_samples']})
        for mode in modes:
            mode_profile = None
            for role in ('original', 'native'):
                primary = load(directory / 'roles' / role / mode / 'role.json')
                observed = load(out / role / mode / 'report.json')
                assert primary['status'] == 'PASS' and primary['phase'] == phase
                assert primary['mode'] == mode and primary['role'] == role
                assert primary['exe'] == build[role]['exe'] == observed['exe']
                verify_prefix_application_profile(mode, record['profile_before'], observed,
                                                  out / role / mode, owner['workspace'])
                if role == 'original':
                    mode_profile = observed['profile_before']
                else:
                    assert raw_json(observed['profile_before']) == raw_json(mode_profile), (
                        'original/native complete declared profile inputs differ', mode)
                assert observed['database_before'] == record['database_before']
                assert {key: observed['inputs'][key] for key in ('jpeg', 'concatenated')} == record['inputs']
                link = primary['original_prefix']
                linked = verify_prefix_role_link(record, link, primary['process'],
                                                 file_identity(folder / 'report.json'), phase, mode, role)
                primary_token = (primary['process']['pid'], primary['process']['creation_filetime'])
                assert primary_token not in tokens; tokens.add(primary_token)
                assert observed['external_capture']['desktop'] == record['external_capture']['desktop']
                output['role_links'].append(linked)
                preparation_path = out / role / mode / 'shell-preparation'
                preparation = load(preparation_path / 'report.json')
                assert preparation['process'] == primary['process']
                assert preparation['exe'] == primary['exe'] and preparation['role'] == role
                assert preparation['editing_mode'] == mode and preparation['status'] == 'PREPARED'
                warm_images = verify_captures(api, preparation_path, preparation)
                first_controls = preparation['states']['open-1-initial']['state']
                second_controls = preparation['states']['open-2-initial']['state']
                repeat = verify_open_repeatability(first_controls, second_controls,
                    warm_images['open-1-initial'], warm_images['open-2-initial'])
                output['within_process_Open_repeatability'].append({'mode': mode, 'role': role, **repeat})
                comparisons = {}
                for name in PREFIX_STATES:
                    comparisons[name] = {
                        'complete_controls_equal': api.ui.contract(record['states'][name]['state'], True) ==
                            api.ui.contract(preparation['states'][name]['state'], role == 'original'),
                        'complete_RGB_equal': images[name] == warm_images[name],
                        'cold_full_RGB': identity(images[name]), 'qualified_full_RGB': identity(warm_images[name])}
                output['cold_to_qualified_descriptive_only'].append({
                    'phase': phase, 'mode': mode, 'role': role, 'states': comparisons,
                    'AA_control_claim': False, 'qualification_comparison': False})
    assert len(output['prefixes']) == 1 and len(output['role_links']) == 6
    assert len(output['within_process_Open_repeatability']) == 6
    output['counts'] = {'ordinary_original_prefix_processes': 1, 'ordinary_Open_Cancel': 2,
                        'states': 4, 'mandatory_complete_RGB_samples': 12,
                        'readiness_samples': sum(row['readiness_samples'] for row in output['prefixes']),
                        'primary_role_links': 6, 'strict_intra_process_Open_pairs': 6}
    output['document_batch_input_admissions'] = verify_document_batch_inputs(out)
    return output


def verify_batch_boundary_prefix(api, out):
    """Independently verify the one extra preparation and its actual ordering."""
    from P7ShellEnvironment import (COMMON, VIEWS, load, file_identity,
        validate_packet, verify_original_prefix_record, verify_restore,
        verify_mouse_caption, verify_captures, assert_input_folder)
    out = Path(out)
    root = out / 'shell-environment'
    folder = root / 'batch-complete-prefix'
    record = load(folder / 'report.json')
    owner = load(root / 'owner.json')
    initial = load(root / 'prefixes/document-batch/report.json')
    build = load(out / 'build.json')
    expected = {'phase': 'document-batch', 'first_mode': 'document',
        'exe': build['original']['exe'], 'canonical': owner['canonical'],
        'sid': owner['sid'], 'inputs': initial['inputs'],
        'input_folder': initial['expected_input_folder'],
        'database': initial['database_before'], 'profile_before': initial['profile_before']}
    facts = verify_original_prefix_record(record, expected)
    assert record['batch_boundary'] == 'after-document-pair-before-first-batch-complete'
    assert record['phase_fixture_inputs'] == initial['phase_fixture_inputs']
    assert record['schema'] == api.SCHEMA and record['scope'] == api.SCOPE
    assert record['actual_dpi_required'] == 96 and record['profile_entry'] is None
    assert record['profile_restored_snapshot'] is None
    assert record['default_directory_before'] == record['default_directory_after']
    assert record['caret_end'] == api.caret_environment.INFINITE
    assert not (folder / 'stdout.log').read_bytes() and not (folder / 'stderr.log').read_bytes()
    canonical = load(root / 'canonical.json')
    validate_packet(canonical)
    assert file_identity(root / 'canonical.json') == owner['canonical']
    packets = {name: load(folder / (name + '.json')) for name in
               ('before', 'start', 'after-app', 'restored')}
    for packet in packets.values():
        validate_packet(packet)
        assert packet['sid'] == owner['sid']
    assert packets['start']['trees'][COMMON] == packets['restored']['trees'][COMMON] == canonical['trees'][COMMON]
    for a, b in (('before', 'start'), ('after-app', 'restored')):
        assert all(packets[a]['trees'][key] == packets[b]['trees'][key] for key in VIEWS)
    verify_restore(folder / 'restore-before.json', canonical['trees'][COMMON], packets['before']['trees'][COMMON])
    verify_restore(folder / 'restore-after.json', canonical['trees'][COMMON], packets['after-app']['trees'][COMMON])
    fixed_refresh = api.shell_environment.fixed_refresh
    assert set(record['common_dialog_readiness']) == set(fixed_refresh.READINESS_NAMES)
    verify_mouse_caption(record)
    fixed_refresh.verify_preparation(folder, record, api.decode,
        {'phase': 'document-batch', 'process': record['process'], 'exe': expected['exe']}, assert_input_folder)
    images = verify_captures(api, folder, record)
    assert set(images) == set(PREPARATION_STATES)
    assert record['states']['frame-before']['state'] == record['states']['frame-after']['state']
    assert images['frame-before'] == images['frame-after']
    assert record['readiness_samples'] == sum(map(len, record['common_dialog_readiness'].values()))
    assert record['sequence_count'] == 12 + record['readiness_samples'] == len(record['desktop_capture_scenes'])
    desktop = api.ui.verify_desktop(out / 'desktop-document-batch.jsonl')
    assert record['external_capture']['desktop'] == desktop['created']
    assert record['external_capture']['backend'] == api.SCOPE
    assert record['external_capture']['no_product_observer'] is True
    assert record['external_capture']['no_PrintWindow'] is True
    assert record['external_capture']['raw_flags'] == api.FLAGS
    for scene in record['desktop_capture_scenes'].values():
        for side in ('before', 'after'):
            assert scene[side]['process_pid'] == record['process']['pid']
    for index, action in enumerate(record['actions'], 1):
        state = record['states'][f'open-{index}-initial']
        assert_input_folder(state['state'], expected['input_folder'])
        for sample in state['samples']:
            number = str(int(Path(sample['file']).stem.rsplit('-', 1)[1]))
            scene = record['desktop_capture_scenes'][number]
            assert scene['before']['target_hwnd'] == scene['after']['target_hwnd'] == action['hwnd']
    ledger = load(root / 'phase-inputs/document-batch/admissions.json')
    assert len(ledger['entries']) == 6
    assert [(row['mode'], row['role']) for row in ledger['entries'][:4]] == [
        ('document', 'original'), ('document', 'native'),
        ('batch-complete', 'original'), ('batch-complete', 'native')]
    preceding = load(out / 'native/document/shell-preparation/report.json')
    following = load(root / 'phase-inputs/document-batch/entry-3.json')
    assert preceding['finished_monotonic'] < record['started_monotonic']
    assert record['finished_monotonic'] < following['started_monotonic']
    tokens = {(initial['process']['pid'], initial['process']['creation_filetime'])}
    for mode in DOCUMENT_MODES:
        for role in ROLES:
            value = load(root / 'roles' / role / mode / 'role.json')
            process = value['process']
            token = (process['pid'], process['creation_filetime'])
            assert token not in tokens
            tokens.add(token)
            if mode == 'document':
                assert process['creation_filetime'] < record['process']['creation_filetime']
            else:
                assert process['creation_filetime'] > record['joined_process_times']['exit_filetime']
    assert (record['process']['pid'], record['process']['creation_filetime']) not in tokens
    return {**facts, 'report': file_identity(folder / 'report.json'),
            'boundary': record['batch_boundary'], 'before_batch_roles': True}


def verify_primary_subset(api, out, arch, result_path=None):
    from PIL import Image
    # Exact explicit subset, never a mutation of ui.MODES/ui.PHASES or fake reports.
    PHASES = {name: tuple(api.FINAL_PHASES[name]) for name in PHASE_NAMES}
    MODES = tuple(mode for modes in PHASES.values() for mode in modes)
    require(len(MODES) == 9, 'nine unchanged primary scenarios')
    SCHEMA, SCOPE, CARET_INTERVAL = api.SCHEMA, api.SCOPE, api.ui.CARET_INTERVAL
    SHELL_PREPARATIONS, BATCH_DROP_MODES, EDITING_MODES = api.ui.SHELL_PREPARATIONS, api.ui.BATCH_DROP_MODES, api.ui.EDITING_MODES
    JPEG_SHA, TIFF_SHA = api.ui.JPEG_SHA, api.ui.TIFF_SHA
    shell_controls, contract, is_shell_dialog = api.ui.shell_controls, api.ui.contract, api.ui.is_shell_dialog
    read_capture, digest, info = api.decode, api.ui.digest, api.ui.info
    dynamic_composite_pair = api.ui.dynamic_composite_pair
    build_evidence = verify_retained_inputs(out)
    differences, counts = [], {'scenarios': 0, 'states': 0, 'complete_pixel_pairs': 0,
                               'dynamic_composite_pairs': 0}
    dynamic_composites = []
    environments = [json.loads((out / ('environment-' + phase + '.json')).read_text()) for phase in PHASES]
    assert all(value['arch'] == arch and value['caret_restored'] and not value['failures'] for value in environments)
    assert all(value['caret_set_succeeded'] and value['caret_requested'] == value['caret_during'] == CARET_INTERVAL
               and value['cursor_restored'] for value in environments)
    assert [name for value in environments for name in value['modes']] == list(MODES)
    assert len({value['expected_dpi'] for value in environments}) == 1
    assert all(value['fixtures'] == environments[0]['fixtures'] for value in environments)
    shell_evidence = shell_controls(out)
    cold_differences = []
    for mode in MODES:
        reports = [json.loads((out / variant / mode / 'report.json').read_text()) for variant in ('original', 'native')]
        left, right = reports
        assert all(report['status'] == 'OBSERVED' and report['schema'] == SCHEMA and report['scope'] == SCOPE
                   and report['mode'] == mode and report['profile_restored'] and report['default_directory_restored'] for report in reports)
        for variant, report in zip(('original', 'native'), reports):
            assert report['exe'] == build_evidence[variant]['exe']
            assert report['exit_code'] == (2 if mode == 'first-run-decline' else 0)
            for name, attempts in report.get('common_dialog_readiness', {}).items():
                assert len(attempts) >= 3
                records = []
                for sample in attempts:
                    relative = PurePosixPath(sample['file'])
                    assert not relative.is_absolute() and '..' not in relative.parts
                    raw = (out / variant / mode / relative).read_bytes()
                    read_capture(raw)
                    assert digest(raw) == sample['raw']
                    records.append((sample['before'], raw, sample['after']))
                assert records[-3] == records[-2] == records[-1]
                assert records[-1][0] == records[-1][2]
        assert set(left['states']) == set(right['states'])
        for key in ('exit_code', 'inputs', 'actual_dpi_required', 'profile_before', 'profile_after', 'outputs',
                    'database_before', 'database_after', 'application_results'):
            if left[key] != right[key]: differences.append({'mode': mode, 'property': key, 'original': left[key], 'native': right[key]})
        for name, first in left['states'].items():
            second = right['states'][name]
            is_cold_shell = mode in SHELL_PREPARATIONS and is_shell_dialog(first['state']) and is_shell_dialog(second['state'])
            state_differences = cold_differences if is_cold_shell else differences
            if contract(first['state'], True) != contract(second['state'], False):
                state_differences.append({'mode': mode, 'state': name, 'property': 'complete-control-state'})
            captures = []
            for index, (variant, record) in enumerate(zip(('original', 'native'), (first, second))):
                folder = out / variant / mode
                assert len(record['samples']) == 3
                raw_images = []
                for sample in record['samples']:
                    relative = PurePosixPath(sample['file'])
                    assert not relative.is_absolute() and '..' not in relative.parts
                    raw = (folder / relative).read_bytes()
                    width, height, _ = read_capture(raw)
                    assert digest(raw) == sample['raw']
                    assert sample['before'] == sample['after'] == record['state']
                    raw_images.append(raw)
                assert raw_images[0] == raw_images[1] == raw_images[2]
                with Image.open(folder / (name + '.png')) as image:
                    assert image.mode == 'RGB' and image.size == (width, height) and image.tobytes() == raw_images[0][20:]
                captures.append(raw_images[0])
            composite = dynamic_composite_pair(out, mode, name, reports, captures)
            if composite is not None:
                assert not is_cold_shell
                dynamic_composites.append(composite)
            elif captures[0] != captures[1]:
                state_differences.append({'mode': mode, 'state': name, 'property': 'complete-RGB',
                                    'original': digest(captures[0]), 'native': digest(captures[1])})
            if not is_cold_shell:
                counts['states'] += 1
                counts['dynamic_composite_pairs' if composite is not None else 'complete_pixel_pairs'] += 1
        for name, expected in left['outputs'].items():
            a = out / 'original' / mode / 'outputs' / name
            b = out / 'native' / mode / 'outputs' / name
            assert info(a) == expected and info(b) == right['outputs'][name]
            if a.read_bytes() != b.read_bytes(): differences.append({'mode': mode, 'property': 'exact-output', 'file': name})
        if mode == 'document':
            from P44ProductRoutes import verify_document_routes
            for variant, report in zip(('original', 'native'), reports):
                directory = out / variant / mode / 'outputs'
                verify_document_routes(directory.parent, report)
                assert report['outputs']['exported.jpg']['sha256'] == JPEG_SHA
                assert report['outputs']['exported-rgb8.tif']['sha256'] == TIFF_SHA
                with Image.open(directory / 'exported-rgb8.tif') as image:
                    image.load()
                    assert image.size == (64, 48) and image.format == 'TIFF'
        elif mode in BATCH_DROP_MODES:
            from P44ProductBatchDrop import verify_batch_drop
            batches = [verify_batch_drop(out / variant / mode, report, build_evidence['file_drop_source'])
                       for variant, report in zip(('original', 'native'), reports)]
            for key in ('fixture', 'workers', 'stop_requested', 'input_directory', 'title_before', 'final_status',
                        'dropped_document', 'dropped_document_after', 'database_before', 'database_after'):
                if batches[0][key] != batches[1][key]:
                    differences.append({'mode': mode, 'property': 'active-drop-' + key})
            if mode == 'batch-drop-complete' and batches[0]['preserved_output_files'] != batches[1]['preserved_output_files']:
                differences.append({'mode': mode, 'property': 'active-drop-complete-exact-output-filenames-and-bytes'})
        elif mode in EDITING_MODES:
            from P44ProductEditing import verify_editing
            for variant, report in zip(('original', 'native'), reports):
                verify_editing(out / variant / mode, report, build_evidence['file_drop_source'])
        elif mode.startswith('batch-'):
            from P44ProductBatch import verify_batch
            batches = [verify_batch(out / variant / mode, report) for variant, report in zip(('original', 'native'), reports)]
            for key in ('fixture', 'workers', 'stop_requested', 'input_directory', 'title_before', 'final_status'):
                if batches[0][key] != batches[1][key]:
                    differences.append({'mode': mode, 'property': 'batch-' + key,
                                        'original': batches[0][key], 'native': batches[1][key]})
            if mode == 'batch-complete':
                if batches[0]['outputs'] != batches[1]['outputs']:
                    differences.append({'mode': mode, 'property': 'exact-completed-batch-output-manifest'})
                for kind in ('logs', 'recovered'):
                    original = out / 'original' / mode / 'batch' / kind
                    native = out / 'native' / mode / 'batch' / kind
                    for path in original.rglob('*'):
                        if path.is_file():
                            relative = path.relative_to(original)
                            if not (native / relative).is_file() or path.read_bytes() != (native / relative).read_bytes():
                                differences.append({'mode': mode, 'property': 'exact-completed-batch-file', 'file': str(relative)})
        counts['scenarios'] += 1
    report = {'schema': SCHEMA, 'scope': SCOPE, 'arch': arch, 'actual_dpi': environments[0]['expected_dpi'],
              'status': 'FAIL' if differences else 'PASS',
              'comparison': ('EXACT_STATIC_DESKTOP_RGB_AND_DYNAMIC_BATCH_COMPOSITES' if dynamic_composites
                             else 'EXACT_FULL_RGB_AND_APPLICATION_OBSERVATIONS'),
              'counts': counts, 'differences': differences, 'dynamic_composites': dynamic_composites,
              'shell_fixed_controls': shell_evidence, 'shell_preparatory_diagnostic_differences': cold_differences,
              'batch_dynamic_scope': (
                  'All whole-desktop samples and literal logs retained. Deterministic desktops compare exactly; '
                  'the three present members of the existing declared dynamic composites require stable triples, exact foreground/static owner '
                  'controls and complete batch/output validation. No cross-process foreground-pixel parity is '
                  'claimed for those three composites.' if dynamic_composites else
                  'Whole live frames and logs retained; actual scheduling, timings and Stop subset independently validated against real outputs. Static dialogs and completed deterministic output bytes compare exactly.')}
    require(counts == {'scenarios': 9, 'states': 108, 'complete_pixel_pairs': 105, 'dynamic_composite_pairs': 3},
            'declared two-phase comparison surface count')
    report['diagnostic_scope'] = KIND
    report['qualification_status'] = 'NOT_EVALUATED'
    report['release_ready'] = False
    if result_path is not None: save(result_path, report)
    assert not differences, ('actual application parity', len(differences), 'declared two-phase diagnostic subset')
    return report


ROLES = ('original', 'native')
PREPARATION_STATES = ('frame-before', 'open-1-initial', 'open-2-initial', 'frame-after')
EXPECTED_DYNAMIC = {('batch-complete', 'batch-completion-notice'),
                    ('batch-complete', 'batch-reopened-after-finish'),
                    ('batch-stop', 'batch-reopened-after-finish')}


def pixel_difference(a, b):
    """All RGB channels, no crop/mask/tolerance; only the printed tuple list is capped."""
    from P7OrdinaryProductUi import decode
    from PIL import Image, ImageChops
    wa, ha, _ = decode(a); wb, hb, _ = decode(b)
    if (wa, ha) != (wb, hb):
        return {'equal': False, 'shape_equal': False, 'left_size': [wa, ha], 'right_size': [wb, hb]}
    if a == b:
        return {'equal': True, 'shape_equal': True, 'changed_pixels': 0, 'changed_channels': 0,
                'max_channel_delta': 0, 'bbox_exclusive': None, 'small_pixel_tuples': []}
    left, right = a[20:], b[20:]
    diff = ImageChops.difference(Image.frombytes('RGB', (wa, ha), left), Image.frombytes('RGB', (wa, ha), right))
    changed_pixels = changed_channels = maximum = 0
    tuples = []
    for index, value in enumerate(diff.getdata()):
        if not any(value): continue
        changed_pixels += 1; changed_channels += sum(component != 0 for component in value)
        maximum = max(maximum, *value)
        if len(tuples) < 257:
            offset = index * 3
            tuples.append({'x': index % wa, 'y': index // wa,
                           'left': list(left[offset:offset+3]), 'right': list(right[offset:offset+3])})
    result = {'equal': False, 'shape_equal': True, 'changed_pixels': changed_pixels,
              'changed_channels': changed_channels, 'max_channel_delta': maximum,
              'bbox_exclusive': list(diff.getbbox()), 'all_pixels_examined': wa * ha}
    result['small_pixel_tuples'] = tuples if changed_pixels <= 256 else {
        'omitted': True, 'reason': 'more than fixed 256-pixel tuple bound', 'count': changed_pixels,
        'whole_original_PNGs_required_in_handoff': True}
    return result


def state_data(api, out, folder, name, observations):
    """Bind existing whole files. Semantic errors are retained beside the bytes."""
    from PIL import Image
    path = out / safe_name(folder)
    report = read_json(path / 'report.json'); record = report['states'][name]
    samples = record['samples']; require(len(samples) == 3, 'existing exact three-sample capture')
    raws, identities = [], []
    for sample in samples:
        relative = safe_name(sample['file'])
        require(relative.startswith('records/p7-desktop-') and relative.endswith('.bin'), 'ordinary desktop raw member')
        raw = (path / relative).read_bytes()
        size = api.decode(raw)[:2]
        require(identity(raw) == sample['raw'], 'literal raw sample identity')
        api.verify_surface(raw, record['state'])
        if sample['before'] != sample['after'] or sample['before'] != record['state']:
            observations.append({'kind': 'static_sample_controls', 'folder': folder, 'state': name, 'file': relative})
        raws.append(raw); identities.append({'file': relative, **identity(raw)})
    stable = raws[0] == raws[1] == raws[2]
    if not stable: observations.append({'kind': 'static_triple_RGB', 'folder': folder, 'state': name})
    png = path / (name + '.png')
    with Image.open(png) as image:
        require(image.mode == 'RGB' and image.size == size and image.tobytes() == raws[0][20:],
                'literal whole PNG matches recorded RGB')
    facts = {'folder': folder, 'state': name, 'report': info(path / 'report.json'),
             'raw': identity(raws[0]), 'samples': identities, 'triple_equal': stable,
             'png': {'path': (png.relative_to(out)).as_posix(), **info(png)},
             'full_controls': identity(json.dumps(record['state'], sort_keys=True, separators=(',', ':')).encode())}
    return facts, raws[0], record['state']


def collect_matrices(api, out):
    """Visit every declared pair even if an earlier inherited assert would fail.

    This is a factual inventory. The original pure validators run separately;
    their failures are never waived by these descriptive comparisons.
    """
    phases = {name: tuple(api.FINAL_PHASES[name]) for name in PHASE_NAMES}
    modes = tuple(mode for group in phases.values() for mode in group)
    rows, unavailable, observations, pngs, properties = [], [], [], set(), []
    reports, state_facts = {}, {}
    # Select existing whole frames before reading terminal report metadata.
    # A failed observe() may have saved valid early states but no exit/profile
    # fields yet. Their literal PNGs must still reach the compact handoff.
    fixed_folders = [role + '/' + mode for mode in modes for role in ROLES]
    fixed_folders.append('shell-environment/prefixes/document-batch')
    fixed_folders.append('shell-environment/batch-complete-prefix')
    for folder in fixed_folders:
        path = out / folder
        if path.is_dir():
            for image in path.rglob('*.png'):
                if image.is_file(): pngs.add(image.relative_to(out).as_posix())

    def report(folder):
        if folder not in reports:
            reports[folder] = read_json(out / safe_name(folder) / 'report.json')
        return reports[folder]

    def pair(left, right, category, label, literal_controls=False):
        specs = [left, right]
        # Predetermined PNG names are retained even when raw validation fails.
        for folder, name, legacy in specs:
            pngs.add(folder + '/' + name + '.png')
        try:
            values = [state_data(api, out, folder, name, observations) for folder, name, _ in specs]
            first, second = values
            controls = (first[2] == second[2]) if literal_controls else (
                api.ui.contract(first[2], left[2]) == api.ui.contract(second[2], right[2]))
            metric = pixel_difference(first[1], second[1])
            for fact, _, _ in values: state_facts[fact['folder'] + '/' + fact['state']] = fact
            value = {'category': category, 'label': label, 'left': first[0], 'right': second[0],
                     'controls_equal': controls, 'pixels': metric,
                     'control_rule': 'literal same-process full state' if literal_controls else 'inherited class_kind-only contract',
                     'diagnostic_only': True}
            rows.append(value)
            return value
        except BaseException:
            unavailable.append({'category': category, 'label': label, 'left': left, 'right': right,
                                **error_entry('retained-pair-unavailable')})
            return None

    # All primary states; even descriptive cold or dynamic whole-RGB differences
    # remain explicit, with the original complete frames, rather than hidden.
    primary_count = {'scenarios': 0, 'retained_pairs': 0, 'mandatory_pairs': 0,
                     'static_pairs': 0, 'dynamic_pairs': 0, 'cold_descriptive_pairs': 0}
    for mode in modes:
        try:
            a, b = report('original/' + mode), report('native/' + mode)
            if set(a['states']) != set(b['states']):
                unavailable.append({'mode': mode, 'step': 'primary-state-membership',
                    'error': 'original/native state inventories differ',
                    'original': sorted(a['states']), 'native': sorted(b['states'])})
            for key in ('exit_code', 'inputs', 'actual_dpi_required', 'profile_before', 'profile_after', 'outputs',
                        'database_before', 'database_after', 'application_results'):
                try: properties.append({'mode': mode, 'property': key, 'equal': a[key] == b[key]})
                except BaseException:
                    unavailable.append({'mode': mode, 'property': key, **error_entry('primary-property-unavailable')})
            for name, state in a['states'].items():
                if name not in b['states']: continue
                cold = mode in api.ui.SHELL_PREPARATIONS and api.ui.is_shell_dialog(state['state']) \
                    and api.ui.is_shell_dialog(b['states'][name]['state'])
                dynamic = (mode, name) in EXPECTED_DYNAMIC
                require(not cold or not dynamic, 'disjoint cold and dynamic declarations')
                category = 'PRIMARY_COLD_DESCRIPTIVE' if cold else (
                    'PRIMARY_DYNAMIC_DESCRIPTIVE_RGB' if dynamic else 'PRIMARY_STATIC_STRICT')
                pair(('original/' + mode, name, True), ('native/' + mode, name, False),
                     category, {'mode': mode, 'state': name})
                primary_count['retained_pairs'] += 1
                if cold: primary_count['cold_descriptive_pairs'] += 1
                else:
                    primary_count['mandatory_pairs'] += 1
                    primary_count['dynamic_pairs' if dynamic else 'static_pairs'] += 1
            primary_count['scenarios'] += 1
        except BaseException: unavailable.append({'mode': mode, **error_entry('primary-report-unavailable')})
    for role in ROLES:
        try:
            a = report(role + '/shell-control-a')
            for name, state in a['states'].items():
                # Literal old A/A membership uses only the first report.
                if api.ui.is_shell_dialog(state['state']):
                    pair((role + '/shell-control-a', name, role == 'original'),
                         (role + '/shell-control-b', name, role == 'original'),
                         'STARTUP_SAME_ROLE_STRICT', {'role': role, 'state': name})
        except BaseException: unavailable.append({'role': role, **error_entry('startup-same-role-unavailable')})

    contexts = [(role + '/' + mode + '/shell-preparation', role, mode, 'LATER_ROLE')
                for mode in DOCUMENT_MODES for role in ROLES]
    contexts += [(role + '/' + mode + '/shell-preparation', role, mode, 'STARTUP_HOT')
                 for mode in ('shell-control-a', 'shell-control-b') for role in ROLES]
    contexts += [('shell-environment/prefixes/document-batch', 'original', 'document-batch', 'ORIGINAL_PREFIX'),
                 ('shell-environment/batch-complete-prefix', 'original', 'batch-complete', 'ORIGINAL_PREFIX')]
    context_facts = []
    for folder, role, mode, kind in contexts:
        try:
            value = report(folder)
            for name in PREPARATION_STATES:
                pngs.add(folder + '/' + name + '.png')
                if name not in value.get('states', {}): continue
                try:
                    fact, _, _ = state_data(api, out, folder, name, observations)
                    state_facts[folder + '/' + name] = fact
                except BaseException:
                    unavailable.append({'folder': folder, 'state': name, **error_entry('preparation-state-unavailable')})
            require(set(value['states']) == set(PREPARATION_STATES), 'four preparation states')
            sidecars = []
            for link in value['fixed_refresh']['operations']:
                relative = safe_name(link['path']); raw = (out / folder / relative).read_bytes()
                require(identity(raw) == link['identity'], 'literal fixed F5 sidecar')
                sidecars.append({'path': folder + '/' + relative, 'identity': identity(raw), 'record': json.loads(raw)})
            context_facts.append({'folder': folder, 'role': role, 'mode_or_phase': mode, 'kind': kind,
                'process': value['process'], 'report': info(out / folder / 'report.json'),
                'strict_samples': sum(len(r['samples']) for r in value['states'].values()),
                'readiness_traces': len(value['common_dialog_readiness']),
                'readiness_samples': sum(map(len, value['common_dialog_readiness'].values())),
                'fixed_F5_operations': sidecars})
        except BaseException: unavailable.append({'folder': folder, **error_entry('preparation-report-unavailable')})
    for mode in DOCUMENT_MODES:
        for name in ('frame-before', 'open-2-initial', 'frame-after'):
            pair(('original/' + mode + '/shell-preparation', name, True),
                 ('native/' + mode + '/shell-preparation', name, False),
                 'LATER_PREPARATION_AB_STRICT', {'mode': mode, 'state': name})
    for folder, role, mode, kind in contexts:
        if kind != 'ORIGINAL_PREFIX':
            pair((folder, 'open-1-initial', role == 'original'), (folder, 'open-2-initial', role == 'original'),
                 'PREPARATION_INTRA_OPEN_STRICT', {'folder': folder}, literal_controls=True)
        pair((folder, 'frame-before', role == 'original'), (folder, 'frame-after', role == 'original'),
             'PREPARATION_FRAME_RETURN_STRICT', {'folder': folder}, literal_controls=True)
    hot = [(role + '/' + mode + '/shell-preparation', role)
           for mode in ('shell-control-a', 'shell-control-b') for role in ROLES]
    for (one, ar), (two, br) in itertools.combinations(hot, 2):
        pair((one, 'open-2-initial', ar == 'original'), (two, 'open-2-initial', br == 'original'),
             'STARTUP_SECOND_OPEN_STRICT', {'left': one, 'right': two})
    for mode in DOCUMENT_MODES:
        for role in ROLES:
            for name in PREPARATION_STATES:
                pair(('shell-environment/prefixes/document-batch', name, True),
                     (role + '/' + mode + '/shell-preparation', name, role == 'original'),
                     'PREFIX_TO_LATER_DESCRIPTIVE', {'mode': mode, 'role': role, 'state': name})
    for role in ROLES:
        for name in PREPARATION_STATES:
            pair(('shell-environment/batch-complete-prefix', name, True),
                 (role + '/batch-complete/shell-preparation', name, role == 'original'),
                 'BOUNDARY_PREFIX_TO_BATCH_DESCRIPTIVE', {'role': role, 'state': name})
    expected_pairs = {'PRIMARY_STATIC_STRICT': 105, 'PRIMARY_DYNAMIC_DESCRIPTIVE_RGB': 3,
        'PRIMARY_COLD_DESCRIPTIVE': 16, 'STARTUP_SAME_ROLE_STRICT': 16,
        'LATER_PREPARATION_AB_STRICT': 9, 'PREPARATION_INTRA_OPEN_STRICT': 10,
        'PREPARATION_FRAME_RETURN_STRICT': 12, 'STARTUP_SECOND_OPEN_STRICT': 6, 'PREFIX_TO_LATER_DESCRIPTIVE': 24,
        'BOUNDARY_PREFIX_TO_BATCH_DESCRIPTIVE': 8}
    counts = {name: sum(row['category'] == name for row in rows) for name in expected_pairs}
    primary_expected = {'scenarios': 9, 'retained_pairs': 124, 'mandatory_pairs': 108,
                        'static_pairs': 105, 'dynamic_pairs': 3, 'cold_descriptive_pairs': 16}
    primary_starts = []
    for mode in modes:
        for role in ROLES:
            try:
                value = report(role + '/' + mode)
                pids = sorted({row['pid'] for row in value['external_environment_preparation']})
                primary_starts.append({'role': role, 'mode': mode, 'initial_process_pids': pids})
            except BaseException: unavailable.append({'role': role, 'mode': mode, **error_entry('observed-process-count')})
    starts = sum(len(r['initial_process_pids']) for r in primary_starts) + sum(
        row['kind'] == 'ORIGINAL_PREFIX' for row in context_facts)
    operations = sum(len(row['fixed_F5_operations']) for row in context_facts)
    normal_input = [call for row in context_facts for operation in row['fixed_F5_operations']
                    for call in operation['record'].get('input_api_calls', [])
                    if call.get('called') is True and call.get('cleanup_only') is False]
    inserted = sum(call['inserted_events'] for call in normal_input
                   if type(call.get('inserted_events')) is int)
    strict_failures = [index for index, row in enumerate(rows)
                      if row['category'].endswith('_STRICT') and (not row['controls_equal'] or not row['pixels']['equal'])]
    return {'schema': SCHEMA, 'kind': KIND, 'pairs': rows, 'pair_counts': counts, 'expected_pair_counts': expected_pairs,
            'primary_counts': primary_count, 'expected_primary_counts': primary_expected,
            'report_property_pairs': properties, 'contexts': context_facts, 'primary_initial_processes': primary_starts,
            'observed_process_starts': starts, 'expected_process_starts': 22,
            'observed_preparation_contexts': len(context_facts), 'expected_preparation_contexts': 12,
            'observed_fixed_F5_receipts': operations, 'expected_fixed_F5_receipts': 24,
            'observed_normal_F5_calls': len(normal_input), 'observed_inserted_F5_events': inserted,
            'static_pair_failure_indexes': strict_failures, 'unavailable': unavailable, 'observation_errors': observations,
            'complete_declared_matrix': counts == expected_pairs and primary_count == primary_expected and not unavailable,
            'PNG_handoff_paths': sorted(pngs), 'state_file_bindings': state_facts,
            'cross_process_dynamic_foreground_pixel_claim': False, 'cold_prefix_is_not_AA_control': True,
            'qualification_status': 'NOT_EVALUATED'}


def verify_primary_scene_scope(api, out, phases):
    """The literal ordinary report/scene/backend checks for the two actual phases."""
    count = 0
    for phase, modes in phases.items():
        desktop = api.ui.verify_desktop(out / ('desktop-' + phase + '.jsonl'))
        for role in ROLES:
            for mode in modes:
                folder = out / role / mode; observed = read_json(folder / 'report.json')
                backend = observed['external_capture']
                assert backend['backend'] == api.SCOPE and backend['no_product_observer'] and backend['no_PrintWindow']
                assert backend['desktop'] == desktop['created'] and backend['raw_flags'] == api.FLAGS
                assert backend['static_postpaint_settle_seconds'] == api.STATIC_POSTPAINT_SETTLE_SECONDS
                preparations = observed['external_environment_preparation']
                assert preparations and all(row['phase'] == 'ordinary_initial_focus_only' and row['focus_preserved']
                                            for row in preparations)
                api.verify_scenes(folder, observed)
                api.batch_composite.verify_report(folder, observed, ui=api.ui)
                for record in observed['states'].values():
                    assert record['state']['desktop_surface'] == backend['surface']
                    for sample in record['samples']:
                        api.verify_surface((folder / sample['file']).read_bytes(), record['state'])
                count += 1
    require(count == 18, 'all eighteen reports from nine two-role diagnostic scenarios')
    return {'primary_reports': count, 'complete_eight_phase_cohort_claim': False}


def verify_diagnostic_caret(api, out, phases, source):
    shell = read_json(out / 'shell-environment/owner.json')
    require(shell['phases'] == list(phases) and shell['status'] == 'PASS'
            and shell['host_restored'] is True and shell['current_phase'] is None, 'complete two-phase host restore')
    proofs = api.caret_phase_proofs(out, shell['phase_results'], phases, complete=True)
    receipt = api.caret_environment.verify_receipt(out / 'caret-environment', 'persisted-and-runtime',
        diagnostic_caret_context(out, source, phases), proofs[-1]['proof'])
    require(receipt['owner_pid'] == shell['owner_pid'] and receipt['sid'] == shell['sid'], 'same caret/Shell actual owner')
    for phase, modes in phases.items():
        environment = read_json(out / ('environment-' + phase + '.json'))
        require(environment['arch'] == 'x64' and environment['expected_dpi'] == 96
                and environment['phase'] == phase and environment['modes'] == list(modes), 'actual two-phase environment')
        require(all(type(environment[name]) is int and environment[name] == api.caret_environment.INFINITE
                    for name in ('caret_before', 'caret_requested', 'caret_during', 'caret_end', 'caret_restored_value')),
                'actual whole-phase infinite caret getters')
        require(environment['caret_set_succeeded'] is True and environment['caret_restored'] is True
                and environment['cursor_restored'] is True and environment['failures'] == [], 'inner restoration')
    return {'owner_receipt': receipt, 'phase_proofs': proofs, 'complete_eight_phase_cohort_claim': False}


def read_only_shell_controls(ui, out):
    """Literal inherited predicates, then bind the already retained output.

    The runtime still uses the original writer. Only retained-data analysis
    gets this local adapter, avoiding a cross-platform rewrite of sealed JSON.
    """
    SHELL_PREPARATIONS, SHELL_CONTROLS = ui.SHELL_PREPARATIONS, ui.SHELL_CONTROLS
    is_shell_dialog, contract = ui.is_shell_dialog, ui.contract
    evidence = {'preparatory_pairs': list(SHELL_PREPARATIONS), 'hot_pairs': list(SHELL_CONTROLS),
                'original': {'same_input_pairs': 0, 'complete_hwnd_order_exact': True},
                'native': {'same_input_pairs': 0, 'complete_hwnd_order_exact': True}}
    for variant in ('original', 'native'):
        runs = [json.loads((out / variant / mode / 'report.json').read_text()) for mode in SHELL_CONTROLS]
        assert all(report['status'] == 'OBSERVED' for report in runs)
        assert set(runs[0]['states']) == set(runs[1]['states'])
        for name, first in runs[0]['states'].items():
            second = runs[1]['states'][name]
            if not is_shell_dialog(first['state']): continue
            a = (out / variant / 'shell-control-a' / first['samples'][0]['file']).read_bytes()
            b = (out / variant / 'shell-control-b' / second['samples'][0]['file']).read_bytes()
            assert a == b, ('fixed same-input Shell A/A pixels differ', variant, name)
            assert contract(first['state'], variant == 'original') == contract(second['state'], variant == 'original'), (
                'fixed same-input Shell A/A complete HWND or tab-order contract differs', variant, name)
            evidence[variant]['same_input_pairs'] += 1
    require(read_json(out / 'shell-control.json') == evidence, 'retained original Shell control result')
    return evidence


def analyze(out, source, *, native=False):
    import P7OrdinaryProductUi as ordinary
    ordinary.configure()
    # Explicit local read-only views; no producer module, scenario or global
    # verifier is replaced. Only shell_controls has a known save side effect.
    ordinary_ui = ordinary.ui
    ui_view = types.SimpleNamespace(**vars(ordinary_ui))
    ui_view.shell_controls = lambda folder: read_only_shell_controls(ordinary_ui, folder)
    ordinary = types.SimpleNamespace(**vars(ordinary))
    ordinary.ui = ui_view
    phases = {name: tuple(ordinary.FINAL_PHASES[name]) for name in PHASE_NAMES}
    # This factual matrix is evaluated before the strict routines can stop at
    # their first assert. A partial/failed run keeps every available pair.
    matrix = collect_matrices(ordinary, out)
    checks = []
    def check(name, callback):
        try:
            facts = callback()
            checks.append({'name': name, 'status': 'PASS_SCOPED_PREDICATES', 'facts': facts})
        except BaseException:
            checks.append({'name': name, 'status': 'FAIL', **error_entry(name)})
    check('retained-four-PE-inputs', lambda: verify_retained_inputs(out))
    check('two-phase-caret-and-drain', lambda: verify_diagnostic_caret(ordinary, out, phases, source))
    def startup():
        value = ordinary.shell_environment.verify_startup_fixture(ordinary, out, phases)
        require(value == read_json(out / 'shell-environment/owner.json')['startup_fixture'],
                'inherited owner/startup fixture result binding')
        return value
    check('actual-startup-seed-MRU-and-preparations', startup)
    check('three-later-mode-preparations', lambda: verify_document_roles(ordinary, out, phases))
    check('one-original-prefix-and-all-seven-fixture-admissions', lambda: verify_document_prefix(ordinary, out, phases))
    check('fixed-extra-batch-boundary-prefix', lambda: verify_batch_boundary_prefix(ordinary, out))
    check('all-primary-scenes-and-dynamic-backgrounds', lambda: verify_primary_scene_scope(ordinary, out, phases))
    check('existing-scenario-output-and-primary-comparison-predicates', lambda: verify_primary_subset(
        ordinary, out, 'x64', out / 'diagnostic-primary-verification.json' if native else None))
    check('all-declared-raw-pair-membership', lambda: require(matrix['complete_declared_matrix']
        and not matrix['observation_errors'] and not matrix['static_pair_failure_indexes']
        and matrix['observed_process_starts'] == 22 and matrix['observed_preparation_contexts'] == 12
        and matrix['observed_fixed_F5_receipts'] == matrix['observed_normal_F5_calls'] == 24
        and matrix['observed_inserted_F5_events'] == 48, 'complete fixed raw comparisons/counts'))
    check('source-after-analysis', lambda: check_snapshot(source))
    return {'schema': SCHEMA, 'kind': KIND, 'retained_PE_source': SOURCE,
            'controller_commit': source['controller_head'], 'checks': checks, 'matrix': matrix,
            'status': 'SCOPED_DIAGNOSTIC_PREDICATES_PASS' if all(c['status'] == 'PASS_SCOPED_PREDICATES' for c in checks) else 'FAIL',
            'qualification_status': 'NOT_EVALUATED', 'release_ready': False}


REPLAY_RESULT = 'diagnostic-replay-linux.json'
SEAL_FILE = 'sealed-files.json'
HANDOFF_LIMIT = 128 * 1024**2
HANDOFF_PNG_LIMIT = 4 * 1024**2


def excluded_evidence(name):
    return name == PRIVATE_ZIP or name.startswith('workspace/')


def evidence_inventory(out):
    """Stream every retained file; workspace and private transport ZIP are declared omissions."""
    rows, total = {}, 0
    for path in sorted(out.rglob('*')):
        name = path.relative_to(out).as_posix()
        if name == 'workspace' or excluded_evidence(name): continue
        require(not path.is_symlink(), 'retained evidence has no symlinks')
        if not path.is_file() or name in (SEAL_FILE, REPLAY_RESULT): continue
        safe_name(name)
        require(path.stat().st_size <= MEMBER_LIMIT, 'retained evidence per-file cap')
        digest, size = hashlib.sha256(), 0
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024**2), b''):
                size += len(chunk); require(size <= MEMBER_LIMIT, 'retained evidence read cap'); digest.update(chunk)
        total += size
        require(len(rows) < ENTRY_LIMIT and total <= EXPANDED_LIMIT, 'retained evidence entry/byte caps')
        rows[name] = {'bytes': size, 'sha256': digest.hexdigest()}
    return rows, total


def seal(out, source):
    rows, total = evidence_inventory(out)
    record = {'schema': SCHEMA, 'kind': KIND, 'controller_commit': source['controller_head'],
              'retained_PE_source': SOURCE, 'files': rows, 'total_bytes': total,
              'excluded_evidence': list(EXCLUDED_EVIDENCE),
              'workspace_replay_required': False,
              'fixture_replay_basis': 'actual 519-path snapshots plus both roles retained payloads/input manifests; explicit source byte recipes',
              'qualification_status': 'NOT_EVALUATED'}
    save(out / SEAL_FILE, record)
    return {'files': len(rows), 'bytes': total, 'manifest': info(out / SEAL_FILE)}


def verify_seal(out, source):
    record = read_json(out / SEAL_FILE)
    require(record['schema'] == SCHEMA and record['kind'] == KIND
            and record['controller_commit'] == source['controller_head'] and record['retained_PE_source'] == SOURCE,
            'native seal source and declared diagnostic scope')
    require(record['excluded_evidence'] == list(EXCLUDED_EVIDENCE)
            and record['workspace_replay_required'] is False and record['qualification_status'] == 'NOT_EVALUATED',
            'explicit omitted transport/workspace, not missing desktop evidence')
    rows, total = evidence_inventory(out)
    require(record['files'] == rows and record['total_bytes'] == total, 'every native retained file identity and membership')
    return {'files': len(rows), 'bytes': total, 'manifest': info(out / SEAL_FILE)}


def compact_handoff(out, result, analysis, sealed):
    """Predetermined whole frames and exact text, including all differences on FAIL.

    Every observed primary/preparation PNG is selected, which also includes
    every available mismatch. Raw desktop files remain in the complete sealed
    artifact; each selected PNG binds its three literal raw identities.
    """
    folder = out.with_name(out.name + '_handoff'); folder.mkdir(exist_ok=False)
    selected, missing, errors = {}, [], []
    matrix = analysis.get('matrix', {}) if analysis else {}
    names = set(matrix.get('PNG_handoff_paths', []))
    # Exact source, PE, fixture, lifecycle, full reports and sidecars, not printed
    # control-tree projections. This selection is independent of PASS/FAIL.
    for path in out.rglob('*'):
        name = path.relative_to(out).as_posix()
        if excluded_evidence(name) or not path.is_file(): continue
        if path.suffix in ('.json', '.jsonl', '.log', '.utf8') and name != REPLAY_RESULT:
            names.add(name)
    total = 0
    for name in sorted(names):
        try:
            path = out / safe_name(name)
            if not path.is_file(): missing.append(name); continue
            require(not path.is_symlink(), 'compact evidence file is literal and regular')
            size = path.stat().st_size
            require(size <= (HANDOFF_PNG_LIMIT if name.endswith('.png') else MEMBER_LIMIT), 'compact member cap')
            require(total + size <= HANDOFF_LIMIT, 'complete compact handoff byte cap, no silent truncation')
            destination = folder / 'retained' / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, destination)
            require(info(destination) == info(path), 'unchanged compact original bytes')
            selected[name] = info(destination); total += size
        except BaseException: errors.append({'member': name, **error_entry('compact-retention')})
    manifest = {'schema': SCHEMA, 'kind': KIND, 'native_result': result, 'native_seal': sealed,
        'files': selected, 'total_bytes': total, 'missing_expected_files': missing, 'errors': errors,
        'matrix_path': 'retained/diagnostic-analysis-native.json',
        'whole_PNG_policy': 'every available declared primary and preparation state; all mismatches included, no crop/reencode',
        'whole_raw_location': 'separately uploaded complete sealed diagnostic artifact',
        'input_ZIP_excluded': PRIVATE_ZIP, 'workspace_excluded': 'workspace/',
        'status': 'COMPLETE_SELECTED_HANDOFF' if not errors and not missing else 'INCOMPLETE_SELECTED_HANDOFF',
        'qualification_status': 'NOT_EVALUATED', 'release_ready': False}
    save(folder / 'handoff-manifest.json', manifest)
    return {'path': folder.name, 'manifest': info(folder / 'handoff-manifest.json'),
            'files': len(selected), 'bytes': total, 'status': manifest['status'], 'errors': errors, 'missing': missing}



SCALAR_SCHEMA = 'p7-document-batch-scalar-handoff-v1'
SCALAR_FILE_LIMIT = 16 * 1024**2
SCALAR_FILES_LIMIT = 32 * 1024**2
SCALAR_ENVELOPE_LIMIT = 64 * 1024**2
SCALAR_COMPRESSED_LIMIT = 2 * 1024**2
SCALAR_CHUNK_CHARACTERS = 16384
SCALAR_FIXED_FILES = (
    'build.json', 'candidate-selection.json',
    'build/original/source-manifest.json', 'build/original/version-only-patch.json',
    'provenance/api.json', 'provenance/zip-inventory.json',
    'provenance/source-before.json', 'provenance/source-after.json',
    'diagnostic-result.json', 'diagnostic-analysis-native.json',
    'diagnostic-primary-verification.json', SEAL_FILE, 'shell-control.json',
    'diagnostic-phase-startup-shell.json', 'diagnostic-phase-document-batch.json',
    'environment-startup-shell.json', 'environment-document-batch.json',
    'observe-startup-shell.log', 'observe-document-batch.log',
    'desktop-startup-shell.jsonl', 'desktop-document-batch.jsonl',
)
SCALAR_PREFIXES = ('provenance/', 'caret-environment/', 'shell-environment/')
SCALAR_TEXT_SUFFIXES = ('.json', '.jsonl', '.log', '.json.tmp', '.jsonl.tmp', '.log.tmp')


def emit_scalar_handoff(out, result, analysis, *, stage):
    """Lossless scalar delivery; full raw images remain in the original artifacts.

    No report body is parsed or reserialized here. Large numeric identities
    remain literal UTF-8 strings inside the bounded transport envelope.
    Selection never depends on PASS, pixel differences, or comparison results.
    """
    require(stage in ('native', 'linux'), 'fixed scalar delivery stage')
    out = Path(out)
    selected = set(SCALAR_FIXED_FILES)
    if stage == 'linux':
        selected.add(REPLAY_RESULT)
    for path in out.rglob('*'):
        name = path.relative_to(out).as_posix()
        if excluded_evidence(name) or not path.is_file():
            continue
        if name.endswith(SCALAR_TEXT_SUFFIXES) and (
                '/' not in name or name.startswith(SCALAR_PREFIXES)):
            selected.add(safe_name(name))
    # All fixed F5 sidecars are already source-bound by collect_matrices. They
    # are included literally in addition to the complete 200-pair analysis.
    if analysis is not None:
        for context in analysis['matrix']['contexts']:
            for operation in context['fixed_F5_operations']:
                selected.add(safe_name(operation['path']))
    files, missing, total = {}, [], 0

    def retain(label, path):
        nonlocal total
        safe_name(label)
        if not path.is_file():
            missing.append(label)
            return
        require(not path.is_symlink() and path.resolve().is_relative_to(ROOT),
                'owned scalar handoff path: ' + label)
        size = path.stat().st_size
        require(size <= SCALAR_FILE_LIMIT and total + size <= SCALAR_FILES_LIMIT,
                'complete scalar file byte caps, no truncation: ' + label)
        raw = path.read_bytes()
        require(len(raw) == size and len(raw) <= SCALAR_FILE_LIMIT,
                'scalar file size unchanged: ' + label)
        require(label not in files, 'unique scalar handoff member')
        files[label] = {**identity(raw), 'utf8': raw.decode('utf-8', errors='strict')}
        total += len(raw)

    for name in sorted(selected):
        retain('retained/' + safe_name(name), out / name)
    compact = out.with_name(out.name + '_handoff')
    for name in ('handoff-manifest.json', 'delivery-failure.json'):
        path = compact / name
        if path.is_file():
            retain('compact/' + name, path)
    preflight = out.with_name(out.name + '_preflight') / 'preflight.json'
    retain('preflight/preflight.json', preflight)
    envelope = {
        'schema': SCALAR_SCHEMA, 'kind': KIND, 'stage': stage,
        'controller_commit': result.get('controller_commit'), 'retained_PE_source': SOURCE,
        'publication_parent': PUBLICATION_PARENT, 'invocation_status': result.get('status'),
        'qualification_status': 'NOT_EVALUATED', 'release_ready': False,
        'selection': {
            'fixed_files': list(SCALAR_FIXED_FILES), 'metadata_prefixes': list(SCALAR_PREFIXES),
            'all_output_root_JSON_JSONL_logs': True, 'all_referenced_fixed_F5_sidecars': True,
            'native_and_available_Linux_full_analysis': True,
            'missing_declared_files': missing, 'selected_raw_file_bytes': total,
            'image_and_full_capture_tree_bytes_in_stdout': False,
            'full_images_and_bulk_primary_reports': 'unchanged compact/full diagnostic artifacts',
            'raw_file_contents': 'literal UTF-8 strings; numeric fields are never parsed or reserialized',
        },
        'files': files,
    }
    raw = (json.dumps(envelope, sort_keys=True, ensure_ascii=True,
                      separators=(',', ':'), allow_nan=False) + '\n').encode('utf-8')
    require(len(raw) <= SCALAR_ENVELOPE_LIMIT, 'complete scalar UTF-8 envelope cap, no truncation')
    compressed = zlib.compress(raw, level=9)
    require(len(compressed) <= SCALAR_COMPRESSED_LIMIT, 'complete scalar compressed cap, no truncation')
    payload = base64.b64encode(compressed).decode('ascii')
    chunks = [payload[i:i + SCALAR_CHUNK_CHARACTERS] for i in range(0, len(payload), SCALAR_CHUNK_CHARACTERS)]
    metadata = {
        'schema': SCALAR_SCHEMA, 'stage': stage,
        'controller_commit': result.get('controller_commit'), 'retained_PE_source': SOURCE,
        'encoding': 'utf8-json-containing-literal-report-strings/zlib/base64',
        'raw': identity(raw), 'compressed': identity(compressed),
        'file_count': len(files), 'selected_raw_file_bytes': total, 'missing_files': len(missing),
        'chunks': len(chunks), 'chunk_index_base': 0, 'base64_characters': len(payload),
        'file_cap_bytes': SCALAR_FILE_LIMIT, 'files_cap_bytes': SCALAR_FILES_LIMIT,
        'raw_cap_bytes': SCALAR_ENVELOPE_LIMIT, 'compressed_cap_bytes': SCALAR_COMPRESSED_LIMIT,
        'chunk_characters': SCALAR_CHUNK_CHARACTERS,
    }
    # Both caps and all raw-file identities are established before begin.
    print(json.dumps({'type': 'document_batch_scalar_bundle', 'event': 'begin', **metadata},
                     sort_keys=True, ensure_ascii=True), flush=True)
    for index, chunk in enumerate(chunks):
        print(json.dumps({'type': 'document_batch_scalar_bundle_chunk', 'index': index,
                          'chunks': len(chunks), 'base64': chunk},
                         sort_keys=True, ensure_ascii=True), flush=True)
    print(json.dumps({'type': 'document_batch_scalar_bundle', 'event': 'complete', **metadata},
                     sort_keys=True, ensure_ascii=True), flush=True)
    return {'status': 'COMPLETE_SCALAR_LOG_HANDOFF', **metadata}



def summary_result(result, analysis=None, handoff=None):
    value = {key: result.get(key) for key in ('schema', 'kind', 'status', 'controller_commit',
             'retained_PE_source', 'qualification_status', 'release_ready', 'errors')}
    if analysis:
        matrix = analysis['matrix']
        value['scoped_checks'] = [{key: row[key] for key in ('name', 'status')} for row in analysis['checks']]
        value['observed_counts'] = {key: matrix[key] for key in ('primary_counts', 'pair_counts',
            'observed_process_starts', 'observed_preparation_contexts', 'observed_fixed_F5_receipts',
            'observed_normal_F5_calls', 'observed_inserted_F5_events')}
        value['all_pair_metrics'] = [{'category': row['category'], 'label': row['label'],
            'controls_equal': row['controls_equal'], 'pixels': row['pixels'],
            'left_raw': row['left']['raw'], 'right_raw': row['right']['raw'],
            'left_PNG': row['left']['png'], 'right_PNG': row['right']['png']} for row in matrix['pairs']]
        value['unavailable'] = matrix['unavailable']
        value['observation_errors'] = matrix['observation_errors']
    if handoff: value['compact_handoff'] = handoff
    return value


def native(out):
    require(os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted', 'hosted Windows collection only')
    source = source_snapshot(hosted=True)
    out = Path(out).resolve(); out.mkdir(parents=True, exist_ok=False)
    save(out / 'provenance/source-before.json', source)
    result = {'schema': SCHEMA, 'kind': KIND, 'status': 'FAIL',
        'controller_commit': source['controller_head'], 'retained_PE_source': SOURCE,
        'qualification_status': 'NOT_EVALUATED', 'release_ready': False, 'product_builds': 0,
        'fixed_actual_phases': list(PHASE_NAMES), 'full_eight_phase_cohort_claim': False,
        'errors': [], 'collection_status': 'NOT_STARTED'}
    analysis, sealed, handoff = None, None, None
    try:
        retained_inputs(out)
        # The unchanged held-runner method inherits its parent environment.
        # Remove API credentials before any product/desktop child is launched.
        os.environ.pop('GH_TOKEN', None); os.environ.pop('GITHUB_TOKEN', None)
        import P7OrdinaryProductUi as ordinary
        ordinary.configure()
        with DiagnosticOwner(ordinary, out) as owner:
            gate = ordinary.CaretCohortGate(owner, out, owner.phases)
            context = diagnostic_caret_context(out, source, owner.phases)
            with ordinary.caret_environment.CaretEnvironmentOwner(out / 'caret-environment',
                    'persisted-and-runtime', gate, context) as caret:
                caret.apply(); caret.boundary('before-phase')
                result['collection_status'] = 'RUNNING'
                try:
                    for phase in PHASE_NAMES:
                        desktop = out / ('desktop-' + phase + '.jsonl')
                        owner.run_phase(phase, [out / 'build/NativeUiDesktopRunner.exe', desktop, str(RUNNER_SECONDS),
                            '--', sys.executable, Path(__file__).resolve(), '--observe-phase', phase, '--out', out],
                            out / ('observe-' + phase + '.log'), desktop)
                finally:
                    if gate.safe: caret.boundary('after-phase')
        result['collection_status'] = 'TWO_EXISTING_PHASES_OBSERVED'
    except BaseException:
        result['errors'].append(error_entry('native-collection'))
    finally:
        # Failed/partial collection still has its real records; never substitute
        # another process, another prefix, or a fresh diagnostic observation.
        try:
            check_snapshot(source)
            save(out / 'provenance/source-after.json', source_snapshot(hosted=True))
        except BaseException: result['errors'].append(error_entry('source-after'))
        try:
            analysis = analyze(out, source, native=True)
            save(out / 'diagnostic-analysis-native.json', analysis)
            if analysis['status'] != 'SCOPED_DIAGNOSTIC_PREDICATES_PASS':
                result['errors'].append({'step': 'scoped-native-analysis', 'error': 'one or more retained scoped predicates failed'})
        except BaseException: result['errors'].append(error_entry('native-analysis'))
        if not result['errors'] and result['collection_status'] == 'TWO_EXISTING_PHASES_OBSERVED':
            result['status'] = 'DIAGNOSTIC_OBSERVED_ALL_DECLARED_PREDICATES_PASS'
        else: result['status'] = 'FAIL_DIAGNOSTIC_ONLY'
        result['analysis'] = info(out / 'diagnostic-analysis-native.json') if analysis else None
        save(out / 'diagnostic-result.json', result)
        try: sealed = seal(out, source)
        except BaseException:
            result['errors'].append(error_entry('native-seal'))
            result['status'] = 'FAIL_DIAGNOSTIC_ONLY'
            save(out / 'diagnostic-result.json', result)
        try: handoff = compact_handoff(out, result, analysis, sealed)
        except BaseException:
            # Delivery is outside the sealed observation. Keep its separate
            # failure durable without rewriting the already sealed native data.
            delivery = {'schema': SCHEMA, 'kind': KIND, 'status': 'FAIL_DELIVERY',
                        'native_result': info(out / 'diagnostic-result.json'),
                        **error_entry('compact-handoff')}
            directory = out.with_name(out.name + '_handoff'); directory.mkdir(exist_ok=True)
            save(directory / 'delivery-failure.json', delivery)
            result = dict(result, errors=result['errors'] + [delivery], status='FAIL_DELIVERY')
        scalar_path = out.with_name(out.name + '_scalar_delivery_native.json')
        try:
            scalar = emit_scalar_handoff(out, result, analysis, stage='native')
            save(scalar_path, scalar)
        except BaseException:
            scalar = {'schema': SCALAR_SCHEMA, 'kind': KIND, 'stage': 'native',
                      'status': 'FAIL_DELIVERY',
                      'native_result': info(out / 'diagnostic-result.json'),
                      **error_entry('scalar-log-handoff')}
            save(scalar_path, scalar)
            # The sealed native observation remains byte-for-byte unchanged.
            result = dict(result, errors=result['errors'] + [scalar], status='FAIL_DELIVERY')
        summary = summary_result(result, analysis, handoff)
        summary['scalar_log_handoff'] = {'path': scalar_path.name, **info(scalar_path),
                                        'status': scalar['status']}
        print(json.dumps(summary, ensure_ascii=True), flush=True)
    require(not result['errors'] and handoff is not None and handoff['status'] == 'COMPLETE_SELECTED_HANDOFF',
            'diagnostic FAIL retained; no qualification or seventh verdict is promoted')
    return result


def replay(out):
    """Independent Linux retained-data checks; no product process or Windows API."""
    require(os.name != 'nt', 'independent portable retained-data replay')
    out = Path(out).resolve()
    result = {'schema': SCHEMA, 'kind': KIND, 'status': 'FAIL', 'retained_PE_source': SOURCE,
              'qualification_status': 'NOT_EVALUATED', 'release_ready': False, 'product_executions': 0,
              'full_qualification_replays': 0, 'errors': []}
    analysis = None
    try:
        source = source_snapshot(hosted=True)
        result['controller_commit'] = source['controller_head']
        require(read_json(out / 'provenance/source-before.json') == source
                and read_json(out / 'provenance/source-after.json') == source, 'literal source before/after/full source inventory')
        result['sealed_evidence'] = verify_seal(out, source)
        native_result = read_json(out / 'diagnostic-result.json')
        native_analysis = read_json(out / 'diagnostic-analysis-native.json')
        require(native_result['analysis'] == info(out / 'diagnostic-analysis-native.json'), 'native analysis raw identity')
        result['original_native_result'] = native_result
        result['original_native_result_identity'] = info(out / 'diagnostic-result.json')
        analysis = analyze(out, source, native=False)
        result['analysis'] = analysis
        # Traceback paths legitimately differ by host. Raw observations and all
        # completed predicate outcomes must agree; both error records survive.
        def matrix_facts(value):
            # Missing/invalid observations keep each host's literal traceback;
            # only that diagnostic string is excluded from the facts join.
            value = json.loads(json.dumps(value))  # Preserve Python integers; normalize JSON arrays.
            return {**value, 'unavailable': [{k: v for k, v in row.items() if k != 'error'}
                                            for row in value['unavailable']]}
        require(matrix_facts(analysis['matrix']) == matrix_facts(native_analysis['matrix']),
                'native/Linux exact retained raw matrix facts, with traceback paths separate')
        require([(r['name'], r['status']) for r in analysis['checks']] ==
                [(r['name'], r['status']) for r in native_analysis['checks']], 'native/Linux scoped check outcomes')
        result['native_linux_retained_matrix_equal'] = True
        result['native_linux_predicate_outcomes_equal'] = True
        verify_seal(out, source)
        require(native_result['status'] == 'DIAGNOSTIC_OBSERVED_ALL_DECLARED_PREDICATES_PASS'
                and native_result['errors'] == [] and analysis['status'] == 'SCOPED_DIAGNOSTIC_PREDICATES_PASS',
                'original diagnostic failure is retained, never promoted by replay')
        result['status'] = 'RETAINED_DIAGNOSTIC_REPLAY_PASS_NOT_QUALIFICATION'
    except BaseException: result['errors'].append(error_entry('retained-diagnostic-replay'))
    finally:
        save(out / REPLAY_RESULT, result)
        scalar_path = out.with_name(out.name + '_scalar_delivery_linux.json')
        try:
            scalar = emit_scalar_handoff(out, result, analysis, stage='linux')
            save(scalar_path, scalar)
        except BaseException:
            scalar = {'schema': SCALAR_SCHEMA, 'kind': KIND, 'stage': 'linux',
                      'status': 'FAIL_DELIVERY',
                      'independent_result': info(out / REPLAY_RESULT),
                      **error_entry('scalar-log-handoff')}
            save(scalar_path, scalar)
            # Preserve the independent result already written above. Delivery
            # has a separate durable receipt and still makes this job fail.
            result = dict(result, errors=result['errors'] + [scalar], status='FAIL_DELIVERY')
        summary = summary_result(result, analysis)
        summary['scalar_log_handoff'] = {'path': scalar_path.name, **info(scalar_path),
                                        'status': scalar['status']}
        print(json.dumps(summary, ensure_ascii=True), flush=True)
    require(not result['errors'], 'scoped retained replay failed; native FAIL remains unchanged')
    return result


def metadata_preflight(out):
    """Three pure-validator controls using literal later-probe metadata."""
    out = Path(out).resolve()
    require(out != ROOT and out.is_relative_to(ROOT), 'owned preflight output')
    out.mkdir(parents=True, exist_ok=False)
    report = {'schema': 'p7-document-batch-metadata-preflight-v1',
              'status': 'FAIL', 'started_monotonic': time.monotonic(),
              'scope': 'PURE_METADATA_VALIDATOR_ONLY_NO_WIN32_METADATA_CALLS_OR_PRODUCTS',
              'planned_cases': 3, 'cases': [], 'errors': [],
              'product_starts': 0, 'win32_metadata_calls': 0,
              'input_kind': 'literal observed metadata plus two declared synthetic counterexamples',
              'provenance': {
                  'probe_run': 50048524918,
                  'probe_head': '90983fbce05931aeed12122f585f52faee27934e',
                  'path': 'batch-complete/input/root.jpg',
                  'root_audit_blob': '4c7224c7dbb54ea18d2028117b5199db9033b7da',
                  'records_jsonl_bytes': 5635441,
                  'records_jsonl_sha256': 'e6c99a93fec750c7325b5807e15679c604bb84ab690fe64739c034b190b6176e',
                  'subsequent_observations_not_original_inline_fstat': True}}
    source_before = None
    try:
        source_before = source_snapshot(hosted=True)
        save(out / 'source-before.json', source_before)
        report['source_before'] = info(out / 'source-before.json')
        report['controller_head'] = source_before['controller_head']
        import P7ShellEnvironment as shell
        report['validator_source'] = info(Path(shell.__file__))
        require(report['validator_source'] == source_before['files']['tests/P7ShellEnvironment.py'],
                'actual metadata validator source binding')
        common = {'bytes': 23552, 'mtime_ns': 1797509087794027900,
                  'device': 16584740395684287841, 'file_id': 281474976712609,
                  'hard_links': 1, 'birthtime_ns': 1797509087791999100}
        path_before = {**common, 'ctime_ns': 1797509087791999100}
        fd_before = {**common, 'fd_ctime_ns': 1797509087794027900}
        require(path_before['ctime_ns'] != fd_before['fd_ctime_ns'],
                'recorded creation and metadata-change times really differ')
        changed_time = {**fd_before, 'fd_ctime_ns': fd_before['fd_ctime_ns'] + 100}
        changed_identity = {**fd_before, 'file_id': fd_before['file_id'] ^ (1 << 96)}
        require(changed_identity['file_id'] != fd_before['file_id']
                and (changed_identity['file_id'] & ((1 << 64) - 1)) == fd_before['file_id'],
                'identity counterexample changes only an upper file-ID bit')
        cases = (
            ('recorded_distinct_creation_and_change', 'ACCEPT',
             fd_before.copy(), fd_before.copy(), None),
            ('held_fd_change_time_drift', 'REJECT',
             fd_before.copy(), changed_time,
             'same fd-stat metadata changed, including raw fd ctime'),
            ('full_width_file_identity_mismatch', 'REJECT',
             changed_identity.copy(), changed_identity.copy(),
             'path/fd common metadata differs'),
        )
        for name, expected, fd_first, fd_last, expected_error in cases:
            row = {'name': name, 'expected': expected, 'status': 'FAIL',
                   'platform_name': 'nt', 'path_before': path_before.copy(),
                   'fd_before': fd_first, 'fd_after': fd_last,
                   'path_after': path_before.copy(),
                   'synthetic_counterexample': expected == 'REJECT'}
            report['cases'].append(row)
            try:
                value = shell.verify_document_batch_metadata_pair(
                    row['path_before'], row['fd_before'], row['fd_after'],
                    row['path_after'], row['platform_name'])
            except AssertionError as exc:
                row['observed'] = 'REJECT'
                row['assertion_args'] = list(exc.args)
                require(expected == 'REJECT' and exc.args == (expected_error,),
                        'exact intended metadata rejection')
            else:
                row['observed'] = 'ACCEPT'
                row['returned_common_fields'] = value
                require(expected == 'ACCEPT' and value == common,
                        'actual metadata bridge accepts and returns all six exact fields')
            row['status'] = 'PASS'
        require(len(report['cases']) == 3 and all(row['status'] == 'PASS' for row in report['cases']),
                'all three fixed metadata controls completed')
        report['status'] = 'PASS_PORTABLE_DOCUMENT_BATCH_METADATA_ONLY'
    except BaseException:
        report['errors'].append(error_entry('metadata_preflight'))
    finally:
        if source_before is not None:
            try:
                source_after = source_snapshot(hosted=True)
                save(out / 'source-after.json', source_after)
                report['source_after'] = info(out / 'source-after.json')
                require(source_after == source_before, 'preflight source changed')
                report['source_before_after_equal'] = True
            except BaseException:
                report['errors'].append(error_entry('metadata_preflight_source_after'))
                report['status'] = 'FAIL'
        report['finished_monotonic'] = time.monotonic()
        report['counts'] = {
            'planned': 3, 'attempted': len(report['cases']),
            'completed': sum('observed' in row for row in report['cases']),
            'passed': sum(row['status'] == 'PASS' for row in report['cases']),
            'accepts': sum(row['status'] == 'PASS' and row['expected'] == 'ACCEPT' for row in report['cases']),
            'rejects': sum(row['status'] == 'PASS' and row['expected'] == 'REJECT' for row in report['cases'])}
        save(out / 'preflight.json', report)
        print(json.dumps({'report': report, 'report_identity': info(out / 'preflight.json')},
                         sort_keys=True, ensure_ascii=True, allow_nan=False), flush=True)
    return 0 if report['status'] == 'PASS_PORTABLE_DOCUMENT_BATCH_METADATA_ONLY' else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--preflight', action='store_true')
    mode.add_argument('--native', action='store_true')
    mode.add_argument('--observe-phase', choices=PHASE_NAMES)
    mode.add_argument('--verify', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.preflight:
        require(args.out is not None, 'explicit preflight output directory')
        raise SystemExit(metadata_preflight(args.out))
    if args.verify:
        require(args.out is None, 'replay consumes the supplied retained directory')
        replay(args.verify)
    else:
        require(args.out is not None, 'explicit diagnostic output directory')
        if args.native: native(args.out)
        else: observe_phase(args.out, args.observe_phase)


if __name__ == '__main__':
    main()
