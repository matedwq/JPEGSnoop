#!/usr/bin/env python3
"""One ARM64 diagnostic with a fixed shared caption-click input precondition.

Four retained ordinary EXEs remain at SOURCE. Both actual current checkouts
contain exactly two declared Shell support changes plus five diagnostic files.
The existing eight-phase route and passive schedule remain complete. A current
input fixture with retained PE images is never fresh product qualification.
"""
from __future__ import annotations

import argparse
import ast
import binascii
import hashlib
import importlib
import inspect
import io
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile

DIAG_ROOT = Path(__file__).resolve().parents[1]
DIAG_SCHEMA = 'jpegsnoop-arm-cue-mouse-precondition-diagnostic-v2'
DIAG_SCOPE = 'DIAGNOSTIC_ONLY_CURRENT_MOUSE_INPUT_RETAINED_ARM64_COMPLETE_HISTORY'
REPO = 'matedwq/JPEGSnoop'
SOURCE = '0f83ffd4680fe9a2d3a77abad282a4c228295698'
SOURCE_TREE = '24ecbe4562467533f2b4671c4c00a2a0949f6533'
SOURCE_COUNT = 877
PUBLICATION_PARENT = 'bb4cc8b23b7806ff03ea9bd2051a95e51d7afb78'
PUBLICATION_PARENT_TREE = '0ae59e80ff8f468edb278b351b7242964d78117b'
ORIGINAL = 'a3b71686340c479512bf4e1a47ba5fc873fcc6d7'
BRANCH = 'P7_ARM_Cue_Mouse_Precondition'
SOURCE_ENV = 'JPEGSNOOP_ARM_CUE_SUPPORT_ROOT'
NEW_FILES = (
    '.github/workflows/arm-cue-history-diagnostic.yml',
    'docs/P7_ARM_CUE_HISTORY_DIAGNOSTIC.md',
    'tests/P7ArmCueDiagnostic.py',
    'tests/P7ArmCuePreflight.py',
    'tests/arm_cue_history/plan.json',
)
SUPPORT_REVISIONS = {
    'tests/P7ShellEnvironment.py': {
        'before': {'bytes': 45533, 'sha256': '2ab55f86aa125e32b28c77675ff462973fdd3a54f87ec609e612cf7194e45e63'},
        'after': {'bytes': 54484, 'sha256': 'd7d9b5a9192798c594a333f471f6cc90f45925a4a9409c5a305b05b42155b123'}},
    'tests/P7ShellEnvironmentPreflight.py': {
        'before': {'bytes': 15070, 'sha256': '3028228c666c9e62ca9e20a2d2d6eb241c2b62e209afc030aa34fa64f3b3fd9b'},
        'after': {'bytes': 23723, 'sha256': '3ded480d5a04ae600c3ddde97d36c567cfc03ee23b7275b881ec46b543802323'}},
}
MOUSE_INPUT_POLICY = {
    'policy': 'one-already-foreground-caption-click-before-fixed-Shell-captures-v1',
    'helper': 'P122RuntimeBaseline.caption_click',
    'modes': ['edit-new', 'edit-open', 'edit-close', 'edit-save-as', 'batch-drop-complete', 'batch-drop-stop'],
    'roles': ['original', 'native'], 'caption_calls_per_role': 1,
    'completed_caption_calls': 12, 'mouse_SendInput_events': 24,
    'placement': 'before the existing frame-before capture and both fixed Opens',
    'no_new_waits_or_retries': True, 'no_other_added_inputs': True,
    'no_WM_CHANGEUISTATE_or_WM_UPDATEUISTATE': True,
}
PLAN = DIAG_ROOT / 'tests/arm_cue_history/plan.json'
TARGET_MODE = 'batch-drop-complete'
TARGET_STATES = ('frame-before', 'open-1-initial', 'open-2-initial', 'frame-after')
CUE_SCHEMA = 'arm-passive-ui-state-v1'
INFINITE = 0xffffffff
MAX_CHILDREN = 128
API_LIMIT = 4 * 1024**2
MEMBER_LIMIT = 64 * 1024**2
SELECTED_LIMIT = 256 * 1024**2
EVIDENCE_LIMITS = {'files': 12000, 'bytes': 12 * 1024**3, 'file_bytes': 128 * 1024**2}
EXCLUDED = {'provenance/retained-producer.zip', 'sealed.json', 'diagnostic-replay-native.json'}
PREPARED = False
ordinary = None

PIN = {
    "run": 49914406714,
    "attempt": 1,
    "job": 153847960431,
    "job_name": "ordinary_ui (windows-11-arm, ARM64, arm64, arm64)",
    "artifact": 17058283315,
    "artifact_name": "final-ui-ARM64",
    "zip": {
        "bytes": 665599684,
        "sha256": "28342aa736428cfeccc7cfd18b7a84808a63b0de0f0f05937ac5ec5e5c8f2b3e"
    },
    "entries": 4117,
    "expanded_bytes": 6718201561,
    "build": {
        "bytes": 4489,
        "sha256": "5719ec1a3441c61ce57624490780faf07ff2d90697968f646b033a2d80361bcd"
    }
}
EXECUTABLES = {
    "build/native/JPEGsnoop.exe": {
        "bytes": 2534912,
        "sha256": "0693363ae098b44f40fdac02e50d3e5c99ae3b46625e93249f757fb96953c170"
    },
    "build/original/product/JPEGsnoop.exe": {
        "bytes": 5402624,
        "sha256": "6d3494dc97fb68e76dc0ba616c8c98e2b01360ee94b7a1e993bbb233633d8c4a"
    },
    "build/NativeUiDesktopRunner.exe": {
        "bytes": 308224,
        "sha256": "f83e7ab6dee16363f0896234a92f21f4a91cc6a167667c563fd36472a33d0e21"
    },
    "build/P44FileDropSource.exe": {
        "bytes": 224768,
        "sha256": "65ce37bdf0caa7d703460f42de0e36dadf181b738e89ad2b5f9015212381cb58"
    }
}
EXPECTED_PHASES = {
    "startup-shell": [
        "first-run-decline",
        "first-run-accept",
        "shell-cold",
        "shell-preparation",
        "shell-control-a",
        "shell-control-b"
    ],
    "document-batch": [
        "document",
        "batch-complete",
        "batch-stop"
    ],
    "dirty-new-open": [
        "edit-new",
        "edit-open"
    ],
    "dirty-close-save": [
        "edit-close",
        "edit-save-as"
    ],
    "direct-drop-admission": [
        "file-drop",
        "failed-open"
    ],
    "dirty-modeless-owner": [
        "edit-modeless-owner"
    ],
    "active-drop-complete": [
        "batch-drop-complete"
    ],
    "active-drop-stop": [
        "batch-drop-stop"
    ]
}


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def digest(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def file_info(path):
    path = Path(path); size = 0; checksum = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024**2), b''):
            size += len(chunk); checksum.update(chunk)
    return {'bytes': size, 'sha256': checksum.hexdigest()}


def load(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')


def safe_name(name):
    require(isinstance(name, str) and name and '\0' not in name and '\\' not in name, 'unsafe name')
    posix, windows = PurePosixPath(name), PureWindowsPath(name)
    require(not posix.is_absolute() and not windows.drive and not windows.root, 'absolute member')
    require(str(posix) == name and all(part not in ('', '.', '..') for part in name.split('/')), 'relative member')
    require(':' not in name and len(name) <= 1024 and all(ord(c) >= 32 for c in name), 'bounded canonical member')
    return name


def git(root, *arguments):
    return subprocess.check_output(['git', '-C', str(root), *arguments])


def source_snapshot(root, count=None):
    root = Path(root).resolve()
    rows = git(root, 'ls-tree', '-rz', '--full-tree', 'HEAD').split(b'\0')
    result = {}
    for row in rows:
        if not row: continue
        fields, encoded = row.split(b'\t', 1)
        mode, kind, expected = fields.decode('ascii').split()
        name = safe_name(encoded.decode('utf-8'))
        require(mode in ('100644', '100755') and kind == 'blob' and name not in result, 'source tree kind')
        path = root / name
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root), 'source path')
        raw = path.read_bytes()
        actual = hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()
        require(actual == expected, 'tracked bytes differ from actual HEAD: ' + name)
        result[name] = digest(raw)
    if count is not None: require(len(result) == count, 'source count')
    return result


def check_plan(plan):
    require(plan['schema'] == DIAG_SCHEMA and plan['scope'] == DIAG_SCOPE, 'diagnostic plan schema')
    require(plan['source'] == SOURCE and plan['tree'] == SOURCE_TREE and plan['source_files'] == SOURCE_COUNT,
            'retained product source and baseline')
    require(plan['release_ready'] is False and plan['qualification_claim'] is False, 'never qualification')
    require(plan['new_files'] == list(NEW_FILES) and plan['phases'] == EXPECTED_PHASES, 'exact full route')
    require(plan['target_mode'] == TARGET_MODE and plan['states'] == list(TARGET_STATES), 'fixed target only')
    require(plan['roles'] == ['original', 'native'] and plan['reads_per_state'] == ['before', 'after'], 'read schedule')
    require(plan['counts'] == {'packets': 16, 'wm_queryuistate': 40, 'spi_getkeyboardcues': 16}, 'fixed API counts')
    require(plan['phase_seconds'] == 600 and plan['outer_phase_seconds'] == 630
            and plan['preparation_seconds'] == 60, 'unchanged original limits')
    require(plan['producer'] == PIN and plan['executables'] == EXECUTABLES, 'exact retained producer')
    require(plan['output_basename'] == '_final_ui' and plan['evidence_limits'] == EVIDENCE_LIMITS, 'evidence policy')
    require(plan['stdout_limits'] == {'bytes': 4 * 1024**2, 'packet_bytes': 2 * 1024**2, 'printed_pixel_tuples': 256},
            'bounded complete stdout and explicit large-pixel projection')
    require(plan['route_counts'] == {'phases': 8, 'modes': 18, 'mode_role_observations': 36, 'application_starts': 38},
            'two inherited accepted-profile relaunches retained')
    require(plan['support_revision'] == {'parent': SOURCE, 'parent_tree': SOURCE_TREE,
            'current_checkout': 'actual diagnostic HEAD in both separate checkouts',
            'baseline_files': SOURCE_COUNT, 'unchanged_baseline_files': SOURCE_COUNT - len(SUPPORT_REVISIONS),
            'modified_existing_files': SUPPORT_REVISIONS, 'current_files': SOURCE_COUNT + len(NEW_FILES)},
            'exact two support changes and actual current HEAD')
    require(plan['publication_parent'] == {'commit': PUBLICATION_PARENT, 'tree': PUBLICATION_PARENT_TREE},
            'one exact correction child; retained product baseline remains separate')
    require(plan['fixed_input_precondition'] == MOUSE_INPUT_POLICY, 'one fixed mouse gesture per Shell role')
    require(plan['no_added_inputs_waits_retries'] is False and plan['no_added_waits_retries'] is True
            and plan['no_product_changes'] is True, 'declared input change only')
    require(plan['comparison_scope'] == 'CURRENT_INPUT_RETAINED_PE_DIAGNOSTIC_ONLY',
            'current input fixture does not requalify retained products')
    return plan


def retained_source_snapshot(source_root):
    """Actual immutable old Git bytes, separate from the two current checkouts."""
    require(git(source_root, 'rev-parse', SOURCE + '^{tree}').decode().strip() == SOURCE_TREE,
            'actual retained source tree')
    files = tar_files(git(source_root, 'archive', SOURCE))
    require(len(files) == SOURCE_COUNT, 'all retained baseline source files')
    return {name: digest(raw) for name, raw in files.items()}


def check_support_sources(retained, current, current_support):
    """Fail closed on anything except the two reviewed support revisions."""
    require(len(retained) == SOURCE_COUNT and not (set(retained) & set(NEW_FILES)), 'retained source inventory')
    require(set(current) == set(retained) | set(NEW_FILES)
            and len(current) == SOURCE_COUNT + len(NEW_FILES), 'five diagnostic additions only')
    require(current_support == current, 'both actual current checkouts contain identical bytes')
    changed = {name for name in retained if current[name] != retained[name]}
    require(changed == set(SUPPORT_REVISIONS), 'exactly the two declared support revisions')
    for name, revision in SUPPORT_REVISIONS.items():
        require(retained[name] == revision['before'] and current[name] == revision['after'],
                'exact historical-to-current support bytes: ' + name)
    return {'retained_files': SOURCE_COUNT, 'unchanged_baseline_files': SOURCE_COUNT - len(SUPPORT_REVISIONS),
            'current_files': len(current), 'new_diagnostic_files': list(NEW_FILES),
            'modified_existing_files': SUPPORT_REVISIONS}


def binding(source_root):
    source_root = Path(source_root).resolve()
    require(source_root != DIAG_ROOT and (source_root / 'tests').is_dir(), 'separate actual support checkout')
    commit = git(DIAG_ROOT, 'rev-parse', 'HEAD').decode().strip()
    current_tree = git(DIAG_ROOT, 'rev-parse', 'HEAD^{tree}').decode().strip()
    require(git(source_root, 'rev-parse', 'HEAD').decode().strip() == commit
            and git(source_root, 'rev-parse', 'HEAD^{tree}').decode().strip() == current_tree,
            'both checkouts at the actual current diagnostic HEAD and tree')
    header = git(DIAG_ROOT, 'cat-file', '-p', 'HEAD').split(b'\n\n', 1)[0].splitlines()
    parents = [line[7:].decode('ascii') for line in header if line.startswith(b'parent ')]
    require(parents == [PUBLICATION_PARENT], 'one exact correction child; raw commit handles shallow checkout')
    require(git(source_root, 'rev-parse', PUBLICATION_PARENT + '^{tree}').decode().strip() == PUBLICATION_PARENT_TREE,
            'exact already-published diagnostic parent tree')
    require(os.environ.get('GITHUB_REPOSITORY') == REPO and os.environ.get('GITHUB_REF_NAME') == BRANCH
            and os.environ.get('GITHUB_EVENT_NAME') == 'push' and os.environ.get('GITHUB_RUN_ATTEMPT') == '1'
            and os.environ.get('GITHUB_SHA') == commit, 'diagnostic invocation binding')
    retained = retained_source_snapshot(source_root)
    current = source_snapshot(DIAG_ROOT, SOURCE_COUNT + len(NEW_FILES))
    current_support = source_snapshot(source_root, SOURCE_COUNT + len(NEW_FILES))
    revision = check_support_sources(retained, current, current_support)
    check_plan(load(PLAN))
    return {'repository': REPO, 'controller_commit': commit, 'controller_tree': current_tree,
            'publication_parent': {'commit': PUBLICATION_PARENT, 'tree': PUBLICATION_PARENT_TREE},
            'support_commit': commit, 'support_tree': current_tree, 'support_revision': revision,
            'run_id': int(os.environ['GITHUB_RUN_ID']), 'run_attempt': 1, 'arch': 'ARM64',
            'retained_product_source': SOURCE, 'retained_source_tree': SOURCE_TREE,
            'retained_support_source': retained, 'support_source': current_support, 'controller_source': current}


def support(source_root, install_probe=False):
    global ordinary, PREPARED
    source_root = Path(source_root).resolve()
    binding(source_root)  # Verify both current checkouts and the two exact changes before importing.
    if ordinary is None:
        sys.path.insert(0, str(source_root / 'tests'))
        ordinary = importlib.import_module('P7OrdinaryProductUi')
    require(ordinary.ROOT.resolve() == source_root and Path(ordinary.__file__).resolve().parent == source_root / 'tests',
            'actual module comes from current support checkout')
    require({key: list(value) for key, value in ordinary.FINAL_PHASES.items()} == EXPECTED_PHASES, 'full eight phases')
    require(ordinary.shell_environment.PREPARATION_SECONDS == 60, 'source-owned preparation budget')
    require(ordinary.shell_environment.MOUSE_CAPTION_POLICY == MOUSE_INPUT_POLICY['policy']
            and list(ordinary.shell_environment.MODES) == MOUSE_INPUT_POLICY['modes'], 'actual fixed mouse fixture')
    for name in ('ui', 'SCHEMA', 'SCOPE', 'FINAL_PHASES', 'verify_scenes', 'verify_surface', 'decode',
                 'shell_environment', 'caret_environment', 'CaretCohortGate', 'caret_context'):
        globals()[name] = getattr(ordinary, name)
    globals()['ExternalProbe'] = ordinary.ExternalProbe
    if not PREPARED:
        ordinary.configure()
        if install_probe:
            original_probe = ordinary.ExternalProbe
            passive_probe = make_passive_probe(original_probe)
            ordinary.ExternalProbe = passive_probe
            ordinary.ui.Probe = passive_probe
            globals()['ExternalProbe'] = passive_probe
        PREPARED = True
    os.environ[SOURCE_ENV] = str(source_root)
    return ordinary


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, url):
        return None


OPENER = urllib.request.build_opener(NoRedirect())


def api_request(route):
    require(route.startswith('/repos/' + REPO + '/'), 'repository API only')
    return urllib.request.Request('https://api.github.com' + route, headers={
        'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28',
        'Authorization': 'Bearer ' + os.environ['GH_TOKEN']})


def api(route):
    with OPENER.open(api_request(route), timeout=30) as response:
        require(response.status == 200, 'API status')
        raw = response.read(API_LIMIT + 1)
    require(len(raw) <= API_LIMIT, 'API response bound')
    return json.loads(raw)


def download_producer(out):
    prefix = '/repos/' + REPO
    run = api(prefix + '/actions/runs/' + str(PIN['run']))
    job = api(prefix + '/actions/jobs/' + str(PIN['job']))
    artifact = api(prefix + '/actions/artifacts/' + str(PIN['artifact']))
    require(run['id'] == PIN['run'] and run['run_attempt'] == 1 and run['head_sha'] == SOURCE
            and run['head_commit']['tree_id'] == SOURCE_TREE and run['head_branch'] == 'P7_Final_Candidate'
            and run['path'] == '.github/workflows/final-native-candidate.yml', 'original full-run identity')
    require(job['id'] == PIN['job'] and job['run_id'] == PIN['run'] and job['run_attempt'] == 1
            and job['head_sha'] == SOURCE and job['name'] == PIN['job_name']
            and job['status'] == 'completed' and job['conclusion'] == 'failure', 'original failed job preserved')
    require(artifact['id'] == PIN['artifact'] and artifact['name'] == PIN['artifact_name']
            and artifact['size_in_bytes'] == PIN['zip']['bytes']
            and artifact['digest'] == 'sha256:' + PIN['zip']['sha256'] and artifact['expired'] is False,
            'retained artifact identity')
    require(artifact['workflow_run'] == {'id': PIN['run'], 'repository_id': 1445577784,
        'head_repository_id': 1445577784, 'head_branch': 'P7_Final_Candidate', 'head_sha': SOURCE},
        'artifact producer')
    require(job['started_at'] <= artifact['created_at'] <= job['completed_at'], 'artifact producer lifetime')
    save(out / 'provenance/producer-api.json', {'run': run, 'job': job, 'artifact': artifact})
    route = prefix + '/actions/artifacts/' + str(PIN['artifact']) + '/zip'
    try:
        response = OPENER.open(api_request(route), timeout=30)
    except urllib.error.HTTPError as error:
        require(error.code == 302, 'one archive redirect')
        location = error.headers.get('Location', ''); error.close()
    else:
        response.close(); raise AssertionError('expected archive redirect')
    parsed = urllib.parse.urlsplit(location)
    require(parsed.scheme == 'https' and parsed.hostname and not parsed.username and not parsed.password
            and not parsed.fragment and parsed.port in (None, 443), 'HTTPS archive authority')
    path = out / 'provenance/retained-producer.zip'
    checksum = hashlib.sha256(); size = 0
    with OPENER.open(urllib.request.Request(location), timeout=30) as response, path.open('xb') as stream:
        require(response.status == 200, 'archive HTTP status')
        if response.headers.get('Content-Length'):
            require(int(response.headers['Content-Length']) == PIN['zip']['bytes'], 'archive HTTP size')
        for chunk in iter(lambda: response.read(1024**2), b''):
            size += len(chunk); require(size <= PIN['zip']['bytes'], 'archive exceeds pinned size')
            checksum.update(chunk); stream.write(chunk)
    require({'bytes': size, 'sha256': checksum.hexdigest()} == PIN['zip'], 'whole retained ZIP identity')
    return path


def prepare_retained(out):
    archive_path = download_producer(out)
    selected = set(EXECUTABLES) | {'build.json', 'candidate-selection.json',
        'build/original/source-manifest.json', 'build/original/version-only-patch.json',
        'build/original/version-only-source.tar'}
    identities = {}; inventory = {}
    with zipfile.ZipFile(archive_path) as archive:
        entries = archive.infolist()
        require(len(entries) == PIN['entries'], 'exact retained central member count')
        folded = set()
        for item in entries:
            require(item.orig_filename == item.filename, 'unaltered ZIP name')
            name = safe_name(item.filename[:-1] if item.is_dir() else item.filename)
            require(name.casefold() not in folded, 'unique ZIP member')
            folded.add(name.casefold())
            require(stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG, stat.S_IFDIR)
                    and not (item.flag_bits & 1)
                    and item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), 'ordinary ZIP member')
            require(0 <= item.header_offset < PIN['zip']['bytes']
                    and 0 <= item.compress_size <= PIN['zip']['bytes'] and item.file_size >= 0, 'ZIP central bounds')
            inventory[item.filename] = {'bytes': item.file_size, 'crc32': f'{item.CRC:08x}',
                'compressed_bytes': item.compress_size, 'directory': item.is_dir(),
                'selected': item.filename in selected, 'crc_checked': False}
        require(sum(x['bytes'] for x in inventory.values()) == PIN['expanded_bytes'], 'exact central expanded sizes')
        require(selected <= inventory.keys() and sum(inventory[n]['bytes'] for n in selected) <= SELECTED_LIMIT,
                'complete bounded selected payload')
        for name in sorted(selected):
            row = inventory[name]
            require(not row['directory'] and row['bytes'] <= MEMBER_LIMIT, 'selected member bound')
            target = out / name; target.parent.mkdir(parents=True, exist_ok=True)
            checksum = hashlib.sha256(); crc = 0; count = 0
            with archive.open(name) as source, target.open('xb') as destination:
                for chunk in iter(lambda: source.read(1024**2), b''):
                    count += len(chunk); require(count <= row['bytes'], 'selected stream bound')
                    checksum.update(chunk); crc = binascii.crc32(chunk, crc); destination.write(chunk)
            require(count == row['bytes'] and f'{crc & 0xffffffff:08x}' == row['crc32'], 'selected full CRC/size')
            identities[name] = {'bytes': count, 'sha256': checksum.hexdigest()}
            row['crc_checked'] = True
    require(identities['build.json'] == PIN['build'], 'exact retained build receipt')
    for name, expected in EXECUTABLES.items():
        require(identities[name] == expected, 'actual retained PE: ' + name)
    save(out / 'provenance/producer-inventory.json', inventory)
    save(out / 'provenance/retained-members.json', {'zip': PIN['zip'], 'selected': identities,
        'all_member_crc_checked': False, 'selected_member_crc_and_sha_checked': True,
        'old_qualification': 'FAIL_PRESERVED', 'reuse_scope': DIAG_SCOPE})
    return identities

def verify_passive_packet(record,targets,process,clock,deadline):
    """Validate API transport and attribution; no state value selects a frame."""
    assert record['schema']==CUE_SCHEMA and record['clock']==clock
    assert record['status']=='COMPLETE_PASSIVE_READ' and 'error' not in record
    assert record['process']==process and record['no_setters'] is True
    assert record['zero_ui_state_is_valid'] is True and record['deadline']==deadline
    assert type(record['started']) in (int,float) and type(record['finished']) in (int,float)
    assert record['started']<=record['finished']<deadline
    assert [row['name'] for row in record['queries']]==[row['name'] for row in targets]
    prior=record['started']
    scale=1000 if clock=='monotonic_seconds' else 1
    for row,target in zip(record['queries'],targets):
        assert 'error' not in row
        assert row['hwnd']==target['hwnd'] and row['class']==target['class'] and row['id']==target['id']
        for side in ('before','after'):
            identity=row[side]
            assert identity['hwnd']==target['hwnd']
            assert identity['is_window_before'] is True and identity['is_window_after'] is True
            assert type(identity['thread']) is int and identity['thread']>0 and identity['pid']==process['pid']
        assert row['before']['thread']==row['after']['thread']
        assert prior<=row['started']<=row['call_started']<=row['call_finished']<=row['finished']<=record['finished']
        assert type(row['timeout_ms']) is int and 0<row['timeout_ms']<=(deadline-row['call_started'])*scale
        assert row['message']==0x129 and row['wparam']==row['lparam']==0 and row['send_flags']==2
        assert type(row['transport_result']) is int and row['transport_result']!=0 and row['transport_succeeded'] is True
        result=row['result'];assert type(result) is int and 0<=result<2**64
        assert row['hide_focus'] is bool(result&1) and row['hide_accelerators'] is bool(result&2)
        assert row['active'] is bool(result&4) and row['unknown_bits']==result&~7
        assert type(row['last_error']) is int
        prior=row['finished']
    spi=record['keyboard_cues']
    assert spi['action']==0x100a and spi['ui_param']==spi['flags']==0
    assert prior<=spi['started']<=spi['finished']<=record['finished']
    assert type(spi['api_result']) is int and spi['api_result']!=0 and spi['success'] is True
    assert type(spi['value']) is int and -(2**31)<=spi['value']<2**31
    assert spi['value_valid'] is True and spi['value_is_true'] is bool(spi['value'])
    assert type(spi['last_error']) is int
    return record




def cue_target(report):
    return report.get('mode') == 'process-shell-preparation' and report.get('editing_mode') == TARGET_MODE


def make_passive_probe(base):
    class PassiveProbe(base):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.cue_enabled = cue_target(self.report)
            if not self.cue_enabled:
                return
            require(self.report['role'] in ('original', 'native') and self.report['bound_seconds'] == 60,
                    'fixed actual target preparation')
            C, W, g = self.C, self.W, self.g
            library = C.WinDLL('user32', use_last_error=True)
            self.cue_library = library
            self.cue_iswindow = g.api(library, 'IsWindow', W.BOOL, W.HWND)
            self.cue_pidof = g.api(library, 'GetWindowThreadProcessId', W.DWORD, W.HWND, C.POINTER(W.DWORD))
            self.cue_class = g.api(library, 'GetClassNameW', C.c_int, W.HWND, W.LPWSTR, C.c_int)
            self.cue_id = g.api(library, 'GetDlgCtrlID', C.c_int, W.HWND)
            self.cue_visible = g.api(library, 'IsWindowVisible', W.BOOL, W.HWND)
            self.cue_parent = g.api(library, 'GetParent', W.HWND, W.HWND)
            self.cue_ischild = g.api(library, 'IsChild', W.BOOL, W.HWND, W.HWND)
            self.cue_callback = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
            self.cue_enum = g.api(library, 'EnumChildWindows', W.BOOL, W.HWND, self.cue_callback, W.LPARAM)
            self.cue_send = g.api(library, 'SendMessageTimeoutW', C.c_ssize_t, W.HWND, W.UINT,
                                 W.WPARAM, W.LPARAM, W.UINT, W.UINT, C.POINTER(C.c_size_t))
            self.cue_spi = g.api(library, 'SystemParametersInfoW', W.BOOL, W.UINT, W.UINT, W.LPVOID, W.UINT)
            self.cue_deadline = self.report['started_monotonic'] + self.report['bound_seconds']
            self.cue_frame = None
            self.cue_path = self.folder / 'passive-ui-state.json'
            require(not self.cue_path.exists(), 'one fixed cue sidecar')
            self.cue_record = {'schema': CUE_SCHEMA, 'scope': DIAG_SCOPE, 'status': 'COLLECTING',
                'arch': 'ARM64', 'mode': TARGET_MODE, 'role': self.report['role'],
                'process': self.report['process'], 'exe': self.report['exe'],
                'controller_commit': os.environ['GITHUB_SHA'], 'product_source': SOURCE,
                'preparation_started_monotonic': self.report['started_monotonic'],
                'preparation_deadline_monotonic': self.cue_deadline,
                'states': list(TARGET_STATES), 'reads_per_state': ['before', 'after'],
                'packets': [], 'no_added_inputs_waits_retries': False, 'no_added_waits_retries': True,
                'fixed_input_precondition': MOUSE_INPUT_POLICY, 'support_commit': os.environ['GITHUB_SHA'],
                'release_ready': False}
            save(self.cue_path, self.cue_record)

        def cue_alive(self):
            self.alive()
            require(time.monotonic() < self.cue_deadline, 'unchanged Shell preparation deadline')

        def cue_identity(self, window):
            C, W = self.C, self.W
            first = bool(self.cue_iswindow(window)); pid = W.DWORD()
            C.set_last_error(0)
            thread = int(self.cue_pidof(window, C.byref(pid))); error = C.get_last_error()
            return {'hwnd': int(window), 'is_window_before': first,
                'thread': thread, 'pid': int(pid.value), 'pid_error': error,
                'is_window_after': bool(self.cue_iswindow(window))}

        def cue_metadata(self, window):
            self.cue_alive(); C = self.C
            before = self.cue_identity(window)
            require(before['is_window_before'] and before['is_window_after']
                    and before['pid'] == self.process.pid and before['thread'] > 0, 'owned live metadata')
            buffer = C.create_unicode_buffer(256); C.set_last_error(0)
            count = int(self.cue_class(window, buffer, len(buffer))); error = C.get_last_error()
            require(0 < count < len(buffer), 'bounded exact window class')
            result = {'hwnd': int(window), 'class': buffer.value, 'id': int(self.cue_id(window)),
                'visible': bool(self.cue_visible(window)), 'parent': int(self.cue_parent(window) or 0),
                'class_read': {'result': count, 'last_error': error}, 'before': before}
            result['after'] = self.cue_identity(window)
            require(result['after']['is_window_before'] and result['after']['is_window_after']
                    and result['after']['pid'] == before['pid']
                    and result['after']['thread'] == before['thread'], 'stable owned metadata identity')
            return result

        def cue_targets(self, window, name, packet):
            if self.cue_frame is None:
                require(name == 'frame-before', 'first target is actual existing frame capture')
                self.cue_frame = int(window)
            frame = self.cue_metadata(self.cue_frame)
            packet['frame_metadata'] = frame
            targets = [{'name': 'frame', 'hwnd': self.cue_frame, 'class': frame['class'], 'id': frame['id']}]
            if name in ('frame-before', 'frame-after'):
                require(int(window) == self.cue_frame, 'same existing frame')
                return targets
            dialog = self.cue_metadata(window)
            dialog['owner_hwnd'] = int(self.get_window(window, 4) or 0)
            require(dialog['class'] == '#32770' and dialog['owner_hwnd'] == self.cue_frame,
                    'actual owned existing Open')
            packet['dialog_metadata'] = dialog
            children = []
            overflow = False
            @self.cue_callback
            def callback(child, parameter):
                nonlocal overflow
                if len(children) >= MAX_CHILDREN:
                    overflow = True
                    return False
                children.append(int(child))
                return True
            self.C.set_last_error(0)
            returned = int(self.cue_enum(window, callback, 0))
            packet['enumeration'] = {'result': returned, 'last_error': self.C.get_last_error(),
                'hwnds': children, 'overflow': overflow, 'limit': MAX_CHILDREN}
            require(not overflow and len(children) == len(set(children)), 'bounded unique child metadata')
            targets.append({'name': 'dialog', 'hwnd': int(window), 'class': '#32770', 'id': dialog['id']})
            metadata = [self.cue_metadata(child) for child in children]
            packet['children_metadata'] = metadata
            for target_name, klass, identifier in (('filename-label', 'Static', 1090), ('open-button', 'Button', 1)):
                matches = [row for row in metadata if row['class'] == klass
                           and row['id'] == identifier and row['visible']]
                require(len(matches) == 1, 'unique visible fixed passive target: ' + target_name)
                child = matches[0]
                require(self.cue_ischild(window, child['hwnd']), 'target belongs to actual Open')
                targets.append({'name': target_name, 'hwnd': child['hwnd'], 'class': klass, 'id': identifier})
            return targets

        def cue_read(self, window, name, boundary):
            self.cue_alive()
            C, W = self.C, self.W
            packet = {'schema': CUE_SCHEMA, 'clock': 'monotonic_seconds', 'status': 'FAIL_PASSIVE_READ',
                'process': self.report['process'], 'state': name, 'boundary': boundary,
                'sequence': self.sequence, 'target_hwnd': int(window), 'no_setters': True,
                'zero_ui_state_is_valid': True, 'started': time.monotonic(),
                'deadline': self.cue_deadline, 'queries': [], 'keyboard_cues': None}
            self.cue_record['packets'].append(packet)
            try:
                targets = self.cue_targets(window, name, packet)
                packet['frame_hwnd'] = self.cue_frame
                frame_thread = packet['frame_metadata']['before']['thread']
                for target in targets:
                    self.cue_alive()
                    row = {**target, 'started': time.monotonic(),
                           'before': self.cue_identity(target['hwnd'])}
                    packet['queries'].append(row)
                    require(row['before']['pid'] == self.process.pid and row['before']['thread'] == frame_thread
                            and row['before']['is_window_before'] and row['before']['is_window_after'], 'target UI thread')
                    row['call_started'] = time.monotonic()
                    timeout = int((self.cue_deadline - row['call_started']) * 1000)
                    require(timeout > 0, 'remaining source-owned query budget')
                    value = C.c_size_t(); C.set_last_error(0)
                    returned = int(self.cue_send(target['hwnd'], 0x129, 0, 0, 2, timeout, C.byref(value)))
                    error = C.get_last_error(); result = int(value.value)
                    row.update(call_finished=time.monotonic(), timeout_ms=timeout,
                        message=0x129, wparam=0, lparam=0, send_flags=2,
                        transport_result=returned, transport_succeeded=bool(returned), last_error=error,
                        result=result, hide_focus=bool(result & 1), hide_accelerators=bool(result & 2),
                        active=bool(result & 4), unknown_bits=result & ~7)
                    row['after'] = self.cue_identity(target['hwnd'])
                    row['finished'] = time.monotonic()
                    require(returned != 0, 'WM_QUERYUISTATE transport failure; zero message result remains valid')
                    require(row['after']['pid'] == self.process.pid and row['after']['thread'] == frame_thread
                            and row['after']['is_window_before'] and row['after']['is_window_after'],
                            'target remains owned and live')
                    if target['name'] in ('filename-label', 'open-button'):
                        row['still_child_of_dialog'] = bool(self.cue_ischild(window, target['hwnd']))
                        require(row['still_child_of_dialog'], 'target still belongs to existing Open')
                    self.cue_alive()
                setting = {'action': 0x100a, 'ui_param': 0, 'flags': 0, 'started': time.monotonic()}
                packet['keyboard_cues'] = setting
                value = W.BOOL(); C.set_last_error(0)
                returned = int(self.cue_spi(0x100a, 0, C.byref(value), 0))
                error = C.get_last_error()
                setting.update(finished=time.monotonic(), api_result=returned, success=bool(returned),
                    last_error=error, value=int(value.value), value_valid=bool(returned),
                    value_is_true=bool(value.value) if returned else None)
                require(returned != 0, 'SPI_GETKEYBOARDCUES API failure; FALSE output remains valid')
                self.cue_alive()
                packet['status'] = 'COMPLETE_PASSIVE_READ'
            except BaseException:
                packet['error'] = traceback.format_exc()
                self.cue_record['status'] = 'FAIL'
                raise
            finally:
                packet['finished'] = time.monotonic()
                save(self.cue_path, self.cue_record)

        def capture(self, window, name):
            if not self.cue_enabled:
                return super().capture(window, name)
            require(name in TARGET_STATES, 'no added capture state')
            ordinal = len(self.cue_record['packets'])
            require(ordinal % 2 == 0 and ordinal // 2 < len(TARGET_STATES)
                    and name == TARGET_STATES[ordinal // 2], 'fixed original capture order')
            self.cue_read(window, name, 'before')
            try:
                returned = super().capture(window, name)
            except BaseException:
                self.cue_record['status'] = 'FAIL'
                self.cue_record['capture_error'] = traceback.format_exc()
                save(self.cue_path, self.cue_record)
                raise
            self.cue_read(window, name, 'after')
            if name == 'frame-after':
                require(len(self.cue_record['packets']) == 8, 'one complete four-state sidecar')
                self.cue_record['status'] = 'COMPLETE_FIXED_PASSIVE_READS'
                save(self.cue_path, self.cue_record)
            return returned
    return PassiveProbe

def run_phases(out, arch, original, native, runner):
    """Own one caret treatment inside the existing complete Shell cohort."""
    assert ui.PHASES == FINAL_PHASES
    with shell_environment.ShellEnvironmentOwner(sys.modules[__name__], out, ui.PHASES) as owner:
        gate = CaretCohortGate(owner, out, ui.PHASES)
        with caret_environment.CaretEnvironmentOwner(out / 'caret-environment', 'persisted-and-runtime',
                gate, caret_context(out, arch, ui.PHASES)) as caret_owner:
            caret_owner.apply()
            caret_owner.boundary('before-phase')
            try:
                for phase in ui.PHASES:
                    desktop = out / ('desktop-' + phase + '.jsonl')
                    owner.run_phase(phase, [runner, desktop, '600', '--', sys.executable, Path(__file__).resolve(),
                        '--observe-pair', original, native, '--out', out, '--arch', arch, '--phase', phase],
                        out / ('observe-' + phase + '.log'), desktop)
            finally:
                if gate.safe:
                    caret_owner.boundary('after-phase')


def tar_files(raw):
    require(len(raw) <= MEMBER_LIMIT, 'bounded frozen source archive')
    result = {}; total = 0
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:*') as archive:
        members = archive.getmembers()
        require(len(members) <= 12000, 'bounded frozen source entries')
        for member in members:
            if member.isdir(): continue
            require(member.isfile(), 'no link or special frozen source member')
            name = safe_name(member.name)
            require(name not in result and 0 <= member.size <= MEMBER_LIMIT, 'unique bounded frozen source')
            total += member.size; require(total <= MEMBER_LIMIT, 'frozen source expansion bound')
            stream = archive.extractfile(member); require(stream is not None, 'frozen source bytes')
            value = stream.read(member.size + 1)
            require(len(value) == member.size, 'exact frozen source size')
            result[name] = value
    return result


def verify_reused_inputs(out):
    from P121UiResourceBaseline import pe_resources
    out = Path(out)
    require(file_info(out / 'build.json') == PIN['build'], 'unaltered old build receipt')
    evidence = load(out / 'build.json')
    require(evidence['candidate_commit'] == SOURCE and evidence['original_commit'] == ORIGINAL
            and evidence['arch'] == 'ARM64' and evidence['version'] == ordinary.version_of_source() == '1.8.6.9',
            'retained ordinary source/version')
    retained_support = retained_source_snapshot(ordinary.ROOT)
    require(evidence['support'] == {name: retained_support[name] for name in ordinary.SUPPORT},
            'exact retained original support bytes; current input support is bound separately')
    expected = tar_files(git(ordinary.ROOT, 'archive', ORIGINAL))
    frozen = out / 'build/original'
    manifest = load(frozen / 'source-manifest.json')
    require(manifest == {name: digest(raw) for name, raw in expected.items()}, 'actual frozen historical source')
    require(file_info(frozen / 'source-manifest.json') == evidence['original']['source_manifest']
            and file_info(frozen / 'version-only-source.tar') == evidence['original']['source_archive'],
            'retained original source/archive identities')
    patches = load(frozen / 'version-only-patch.json')
    require(patches == evidence['original']['patches'] and set(patches) == {'source/snoop.h', 'source/JPEGsnoop.rc'},
            'exact two-file original version adjustment')
    actual = tar_files((frozen / 'version-only-source.tar').read_bytes())
    require(actual.keys() == expected.keys(), 'full frozen original source inventory')
    for name, raw in expected.items():
        changed = raw
        if name == 'source/snoop.h':
            require(changed.count(b'#define VERSION_STR _T("1.8.6.8")') == 1, 'old version declaration')
            changed = changed.replace(b'#define VERSION_STR _T("1.8.6.8")', b'#define VERSION_STR _T("1.8.6.9")')
        elif name == 'source/JPEGsnoop.rc':
            require(changed.count(b'1,8,6,8') == 2 and changed.count(b'1.8.6.8') == 6, 'old resource version declarations')
            changed = changed.replace(b'1,8,6,8', b'1,8,6,9').replace(b'1.8.6.8', b'1.8.6.9')
        require(actual[name] == changed, 'no original code/observer changes: ' + name)
        if name in patches:
            require(patches[name] == {'before': digest(raw), 'after': digest(changed),
                    'from': '1.8.6.8', 'to': '1.8.6.9'}, 'literal version provenance')
    selected = load(out / 'candidate-selection.json')
    require(selected['commit'] == SOURCE and selected['arch'] == 'ARM64'
            and selected['release_ready'] is False and selected['mode'] == 'LTCG'
            and selected['exe'] == EXECUTABLES['build/native/JPEGsnoop.exe'], 'unaltered fifth selected PE')
    declared = {'build/original/product/JPEGsnoop.exe': evidence['original']['exe'],
                'build/native/JPEGsnoop.exe': evidence['native']['exe'],
                'build/NativeUiDesktopRunner.exe': evidence['desktop_runner'],
                'build/P44FileDropSource.exe': evidence['file_drop_source']}
    require(declared == EXECUTABLES, 'all four actual declared executable identities')
    for name, identity in EXECUTABLES.items():
        path = out / name
        require(file_info(path) == identity, 'unchanged retained executable: ' + name)
        raw = path.read_bytes()
        require(raw[:2] == b'MZ' and len(raw) >= 64, 'actual PE header')
        pe = struct.unpack_from('<I', raw, 60)[0]
        require(pe + 24 <= len(raw) and raw[pe:pe + 4] == b'PE\0\0'
                and struct.unpack_from('<H', raw, pe + 4)[0] == 0xaa64, 'actual ARM64 PE')
    for role, name in (('original', 'build/original/product/JPEGsnoop.exe'), ('native', 'build/native/JPEGsnoop.exe')):
        require(evidence[role]['ordinary_executable'] is True and evidence[role]['observer_additions'] is False,
                'retained ordinary application without product observer')
        ordinary.verify_version(out / name, evidence['version'])
    origins = load(ordinary.ROOT / 'source/native_ui/ResourceOrigins.json')
    expected_resources = {(row['type'], row['id'], row['language']):
        {'bytes': row['bytes'], 'sha256': row['sha256']} for row in origins['resources']}
    resources = {tuple(keys): digest(raw) for keys, raw, offset in
                 pe_resources((out / 'build/native/JPEGsnoop.exe').read_bytes()) if keys[0] not in (16, 24)}
    require(resources == expected_resources, 'same native non-version resource contract')
    return evidence


def packet_targets(packet):
    frame = packet['frame_metadata']
    result = [{'name': 'frame', 'hwnd': frame['hwnd'], 'class': frame['class'], 'id': frame['id']}]
    if packet['state'] in ('frame-before', 'frame-after'):
        require('dialog_metadata' not in packet and 'children_metadata' not in packet, 'frame query target only')
        return result
    dialog = packet['dialog_metadata']
    require(dialog['class'] == '#32770' and dialog['hwnd'] == packet['target_hwnd']
            and dialog['owner_hwnd'] == frame['hwnd'], 'actual owned Open metadata')
    result.append({'name': 'dialog', 'hwnd': dialog['hwnd'], 'class': '#32770', 'id': dialog['id']})
    rows = packet['children_metadata']; enumeration = packet['enumeration']
    require(enumeration['limit'] == MAX_CHILDREN and enumeration['overflow'] is False
            and len(rows) <= MAX_CHILDREN and [row['hwnd'] for row in rows] == enumeration['hwnds']
            and len(enumeration['hwnds']) == len(set(enumeration['hwnds'])), 'bounded child snapshot')
    for name, klass, identifier in (('filename-label', 'Static', 1090), ('open-button', 'Button', 1)):
        matches = [row for row in rows if row['class'] == klass and row['id'] == identifier and row['visible']]
        require(len(matches) == 1, 'one metadata-selected fixed cue target')
        result.append({'name': name, 'hwnd': matches[0]['hwnd'], 'class': klass, 'id': identifier})
    return result


def verify_sidecar(folder, preparation, expected_process):
    sidecar = load(folder / 'passive-ui-state.json')
    require(sidecar['schema'] == CUE_SCHEMA and sidecar['scope'] == DIAG_SCOPE
            and sidecar['status'] == 'COMPLETE_FIXED_PASSIVE_READS', 'complete diagnostic cue sidecar')
    require(sidecar['mode'] == TARGET_MODE and sidecar['role'] == preparation['role']
            and sidecar['arch'] == 'ARM64' and sidecar['process'] == expected_process
            and sidecar['exe'] == preparation['exe'], 'actual target role/process')
    require(sidecar['controller_commit'] == os.environ['GITHUB_SHA'] and sidecar['product_source'] == SOURCE
            and sidecar['support_commit'] == os.environ['GITHUB_SHA']
            and sidecar['release_ready'] is False and sidecar['no_added_inputs_waits_retries'] is False
            and sidecar['no_added_waits_retries'] is True and sidecar['fixed_input_precondition'] == MOUSE_INPUT_POLICY,
            'current mouse fixture and unchanged retained product provenance')
    require(sidecar['states'] == list(TARGET_STATES) and sidecar['reads_per_state'] == ['before', 'after'],
            'fixed passive sidecar schedule')
    rows = sidecar['packets']; deadline = preparation['started_monotonic'] + 60
    require(sidecar['preparation_started_monotonic'] == preparation['started_monotonic']
            and sidecar['preparation_deadline_monotonic'] == deadline, 'source-owned sixty-second budget')
    require([(row['state'], row['boundary']) for row in rows] ==
            [(name, boundary) for name in TARGET_STATES for boundary in ('before', 'after')], 'eight target positions in this process')
    caption = ordinary.shell_environment.verify_mouse_caption(preparation)
    require(caption['finished_monotonic'] < rows[0]['started'], 'one completed caption click before first passive read')
    frame = None; thread = None; previous = caption['finished_monotonic']
    facts = []
    for index, name in enumerate(TARGET_STATES):
        before, after = rows[index * 2:index * 2 + 2]
        record = preparation['states'][name]
        samples = record['samples']
        require(len(samples) == 3, 'original three full samples')
        sequence = [int(Path(sample['file']).stem.rsplit('-', 1)[1]) for sample in samples]
        require(sequence == list(range(sequence[0], sequence[0] + 3))
                and before['sequence'] == sequence[0] and after['sequence'] == sequence[-1] + 1,
                'passive reads bracket the original existing capture, not readiness substitutes')
        for packet in (before, after):
            targets = packet_targets(packet)
            require(previous <= packet['started'] <= packet['finished'] <= preparation['finished_monotonic'],
                    'ordered actual preparation readbacks')
            previous = packet['finished']
            require(packet['process'] == expected_process and packet['frame_hwnd'] == targets[0]['hwnd'],
                    'fixed actual process/frame')
            if frame is None:
                frame = targets[0]['hwnd']; thread = packet['frame_metadata']['before']['thread']
            require(targets[0]['hwnd'] == frame and thread > 0, 'one actual frame/UI thread')
            expected_window = frame if name.startswith('frame-') else preparation['actions'][index - 1]['hwnd']
            require(packet['target_hwnd'] == expected_window, 'actual existing Open action target')
            verify_passive_packet(packet, targets, expected_process, 'monotonic_seconds', deadline)
            for meta in [packet['frame_metadata'], *([packet['dialog_metadata']] if 'dialog_metadata' in packet else []),
                         *packet.get('children_metadata', [])]:
                require(type(meta['hwnd']) is int and meta['hwnd'] > 0
                        and 0 < meta['class_read']['result'] < 256, 'actual bounded metadata read')
                for side in ('before', 'after'):
                    identity = meta[side]
                    require(identity['hwnd'] == meta['hwnd'] and identity['is_window_before'] is True
                            and identity['is_window_after'] is True and identity['pid'] == expected_process['pid']
                            and identity['thread'] == thread, 'metadata actual owned UI thread')
            for query in packet['queries']:
                require(query['before']['thread'] == query['after']['thread'] == thread, 'query UI thread')
                if query['name'] in ('filename-label', 'open-button'):
                    require(query['still_child_of_dialog'] is True, 'same actual dialog descendant')
                    matches = [child for child in record['state']['children']
                        if child['class'] == query['class'] and child['id'] == query['id'] and child['visible']]
                    require(len(matches) == 1, 'read target has one matching existing captured control')
            require(record['state']['window']['class'] == (
                packet['frame_metadata']['class'] if name.startswith('frame-') else '#32770'), 'captured target class')
        for sample in samples:
            sequence_id = str(int(Path(sample['file']).stem.rsplit('-', 1)[1]))
            scene = preparation['desktop_capture_scenes'][sequence_id]
            require(all(scene[side]['target_hwnd'] == before['target_hwnd']
                        and scene[side]['process_pid'] == expected_process['pid'] for side in ('before', 'after')),
                    'full capture scene/process binding')
        # The unchanged collector has no per-capture monotonic fields. Sequence,
        # call placement, existing action times and owned HWNDs bind the bracket.
        facts.append({'state': name, 'before': before, 'after': after,
            'existing_capture_sequences': sequence, 'capture_state': record['state'],
            'foreground_scenes': {str(value): preparation['desktop_capture_scenes'][str(value)] for value in sequence}})
    return {'identity': file_info(folder / 'passive-ui-state.json'), 'packets': rows, 'states': facts}


def describe_rgb(first, second):
    require(len(first) == len(second) and len(first) >= 20, 'full RGB buffers')
    one = ordinary.decode(first); two = ordinary.decode(second)
    require(one == two, 'same whole surface dimensions and flags')
    width, height, flags = one
    count = 0; box = None; changed = []; maximum = 0; identity = hashlib.sha256()
    for y in range(height):
        for x in range(width):
            at = 20 + (y * width + x) * 3
            a, b = first[at:at + 3], second[at:at + 3]
            if a == b: continue
            count += 1
            box = [x, y, x + 1, y + 1] if box is None else [min(box[0], x), min(box[1], y),
                max(box[2], x + 1), max(box[3], y + 1)]
            maximum = max(maximum, max(abs(c - d) for c, d in zip(a, b)))
            identity.update(struct.pack('<II', x, y) + a + b)
            if len(changed) < 4096:
                changed.append({'point': [x, y], 'before': list(a), 'after': list(b)})
    return {'pixels': count, 'bbox': box, 'maximum_channel_difference': maximum,
            'changed_pixels': changed, 'changed_pixels_list_complete': count <= 4096,
            'all_changed_coordinates_and_RGB_sha256': identity.hexdigest(),
            'first_full': digest(first), 'second_full': digest(second), 'no_mask_or_tolerance': True}


def verify_shell_restoration(out):
    """Check raw owner/role restoration without rerunning the RGB comparator writer."""
    shell = ordinary.shell_environment
    directory = out / 'shell-environment'
    owner = load(directory / 'owner.json')
    require(owner['schema'] == shell.SCHEMA and owner['status'] == 'PASS'
            and owner['scope'] == 'SHELL_FIXTURE_ORCHESTRATION' and owner['host_restored'] is True,
            'completed original Shell owner')
    require(owner['phases'] == list(EXPECTED_PHASES) and owner['modes'] == list(shell.MODES)
            and owner['current_phase'] is None and owner['write_root'] == shell.COMMON
            and owner['readonly_roots'] == list(shell.VIEWS) and owner['limits'] == shell.LIMITS
            and owner['values_types_presence_only'] is True, 'bounded current Shell policy with explicit mouse precondition')
    for key, name in (('host_before', 'host-before.json'), ('host_after', 'host-after.json'),
                      ('canonical', 'canonical.json')):
        require(file_info(directory / name) == owner[key], 'actual original Shell raw state identity')
    host, canonical, after, cleanup = [load(directory / name) for name in
        ('host-before.json', 'canonical.json', 'host-after.json', 'host-cleanup-before.json')]
    for packet in (host, canonical, after, cleanup):
        shell.validate_packet(packet)
        require(packet['sid'] == owner['sid'], 'actual same user Shell state')
    require(after['trees'][shell.COMMON] == host['trees'][shell.COMMON], 'raw original host state restored')
    require(all(after['trees'][name] == cleanup['trees'][name] for name in shell.VIEWS),
            'read-only Shell branches untouched by restoration')
    shell.verify_restore(directory / 'host-restore.json', host['trees'][shell.COMMON],
                         cleanup['trees'][shell.COMMON])
    # The actual existing held-handle and desktop-drain checks are reused, not inferred from status flags.
    ordinary.caret_phase_proofs(out, owner['phase_results'], ordinary.FINAL_PHASES, complete=True)
    require({path.name for path in (directory / 'roles').iterdir()} == {'original', 'native'}, 'both actual Shell roles')
    processes = set(); checked = []
    for role in ('original', 'native'):
        require({path.name for path in (directory / 'roles' / role).iterdir()} == set(shell.MODES),
                'all twelve original Shell role restorations retained')
        for mode in shell.MODES:
            folder = directory / 'roles' / role / mode
            record = load(folder / 'role.json')
            observed = load(out / role / mode / 'report.json')
            require(record['schema'] == shell.SCHEMA and record['status'] == 'PASS'
                    and (record['mode'], record['role'], record['sid']) == (mode, role, owner['sid'])
                    and record['canonical'] == owner['canonical'] and record['exe'] == observed['exe'],
                    'actual role and canonical baseline')
            require(record['phase'] in EXPECTED_PHASES and mode in EXPECTED_PHASES[record['phase']],
                    'original role phase')
            process = record['process']
            require(set(process) == {'pid', 'creation_filetime'}
                    and all(type(value) is int and value > 0 for value in process.values()), 'actual original process identity')
            token = (process['pid'], process['creation_filetime'])
            require(token not in processes, 'distinct original process tokens')
            processes.add(token)
            require(record['cleanup'] == {'identity': process, 'wait': 'WAIT_OBJECT_0', 'exit_code': 0},
                    'actual held process handle exited')
            packets = {name: load(folder / (name + '.json')) for name in ('before', 'start', 'after-app', 'restored')}
            for packet in packets.values():
                shell.validate_packet(packet)
                require(packet['sid'] == owner['sid'], 'role raw user identity')
            require(packets['start']['trees'][shell.COMMON] == packets['restored']['trees'][shell.COMMON]
                    == canonical['trees'][shell.COMMON], 'raw role canonical state')
            for a, b in (('before', 'start'), ('after-app', 'restored')):
                require(all(packets[a]['trees'][name] == packets[b]['trees'][name] for name in shell.VIEWS),
                        'role restoration preserved read-only branches')
            shell.verify_restore(folder / 'restore-before.json', canonical['trees'][shell.COMMON],
                                 packets['before']['trees'][shell.COMMON])
            shell.verify_restore(folder / 'restore-after.json', canonical['trees'][shell.COMMON],
                                 packets['after-app']['trees'][shell.COMMON])
            link = record['preparation']
            preparation_path = out / role / mode / 'shell-preparation/report.json'
            require(link == observed['shell_process_preparation'] and link['directory'] == 'shell-preparation'
                    and link['process'] == process and link['report'] == file_info(preparation_path),
                    'unchanged actual per-process preparation receipt')
            preparation = load(preparation_path)
            require(preparation['status'] == 'PREPARED' and preparation['kind'] == 'FIXED_PROCESS_SHELL_PREPARATION'
                    and preparation['role'] == role and preparation['editing_mode'] == mode
                    and preparation['process'] == process and preparation['exe'] == observed['exe'],
                    'actual per-role current input preparation')
            caption = shell.verify_mouse_caption(preparation)
            checked.append({'role': role, 'mode': mode, 'process': process,
                            'role_record': file_info(folder / 'role.json'),
                            'preparation_report': file_info(preparation_path), 'mouse_caption_precondition': caption})
    require(len(checked) == 12, 'six original Shell modes by two roles')
    require(sum(row['mouse_caption_precondition']['caption_calls'] for row in checked) == 12, 'exact twelve completed gestures')
    return {'owner': file_info(directory / 'owner.json'), 'host_restored': True, 'checked_roles': checked,
            'fixed_input_precondition': MOUSE_INPUT_POLICY, 'completed_caption_calls': 12,
            'mouse_SendInput_events_from_checked_helper': 24,
            'full_Shell_cross_RGB_qualification_not_claimed': True}


def target_evidence(out, evidence):
    receipt = ordinary.verify_caret_cohort(out, 'ARM64')
    shell_restoration = verify_shell_restoration(out)
    owner = load(out / 'shell-environment/owner.json')
    require(owner['phases'] == list(EXPECTED_PHASES) and len(owner['phase_results']) == 8, 'no shortened history')
    for role in ('original', 'native'):
        require({path.name for path in (out / role).iterdir()} == set(ordinary.ui.MODES), 'complete eighteen role reports')
        for mode in ordinary.ui.MODES:
            report = load(out / role / mode / 'report.json')
            require(report['mode'] == mode and report['status'] == 'OBSERVED'
                    and report['exe'] == evidence[role]['exe'] and report['profile_restored']
                    and report['default_directory_restored'], 'all actual mode observations')
            ordinary.verify_caret_observations(report)
    targets = {}; raw = {}
    for role in ('original', 'native'):
        folder = out / role / TARGET_MODE
        report = load(folder / 'report.json')
        role_receipt = load(out / 'shell-environment/roles' / role / TARGET_MODE / 'role.json')
        preparation = load(folder / 'shell-preparation/report.json')
        link = report['shell_process_preparation']
        require(role_receipt['status'] == 'PASS' and link == role_receipt['preparation']
                and link['report'] == file_info(folder / 'shell-preparation/report.json')
                and link['process'] == role_receipt['process'] == preparation['process'], 'actual process preparation link')
        require(role_receipt['cleanup'] == {'identity': role_receipt['process'],
                'wait': 'WAIT_OBJECT_0', 'exit_code': 0}, 'actual target process exit')
        require(preparation['status'] == 'PREPARED' and preparation['editing_mode'] == TARGET_MODE
                and preparation['before'] == preparation['after'] and preparation['fixed_open_cancel_cycles'] == 2
                and preparation['bound_seconds'] == 60, 'unchanged complete Shell preparation')
        require([action['index'] for action in preparation['actions']] == [1, 2]
                and all(action['command'] == 0xe101 and action['cancel'] == 2
                        and action['is_window_after'] is False for action in preparation['actions']),
                'exact two previous Open/Cancel actions')
        ordinary.verify_scenes(folder, report)
        images = ordinary.shell_environment.verify_captures(ordinary, folder / 'shell-preparation', preparation)
        ordinary.batch_drop.verify_batch_drop(folder, report, evidence['file_drop_source'],
                                              check_capture=ordinary.verify_surface)
        checked = verify_sidecar(folder / 'shell-preparation', preparation, role_receipt['process'])
        targets[role] = {'main_report': file_info(folder / 'report.json'),
            'preparation_report': file_info(folder / 'shell-preparation/report.json'),
            'process': role_receipt['process'], 'role_exit': role_receipt['cleanup'],
            'activation_attempts': report.get('activation_attempts', []),
            'initial_environment': report['external_environment_preparation'],
            'existing_actions': preparation['actions'],
            'mouse_caption_precondition': preparation['mouse_caption_precondition'], 'cue': checked}
        raw[role] = images
    all_packets = [packet for target in targets.values() for packet in target['cue']['packets']]
    counts = {'packets': len(all_packets), 'wm_queryuistate': sum(len(row['queries']) for row in all_packets),
              'spi_getkeyboardcues': sum(row['keyboard_cues'] is not None for row in all_packets)}
    require(counts == {'packets': 16, 'wm_queryuistate': 40, 'spi_getkeyboardcues': 16}, 'fixed total passive count')
    pairs = {}
    for name in TARGET_STATES:
        first = targets['original']['cue']['states'][list(TARGET_STATES).index(name)]['capture_state']
        second = targets['native']['cue']['states'][list(TARGET_STATES).index(name)]['capture_state']
        pairs[name] = {'controls_equal': ordinary.ui.contract(first, True) == ordinary.ui.contract(second, False),
                       'full_RGB': describe_rgb(raw['original'][name], raw['native'][name])}
    return {'caret_owner': file_info(out / 'caret-environment/owner.json'), 'caret_status': receipt['status'],
            'shell_restoration': shell_restoration,
            'phase_results': owner['phase_results'], 'counts': counts, 'roles': targets, 'pairs': pairs,
            'prior_original_drag_precedes_native_preparation': True,
            'native_own_drag_occurs_after_its_preparation': True,
            'fixed_input_precondition': MOUSE_INPUT_POLICY,
            'input_history_is_observed_not_causal_proof': True}


def existing_history(out):
    """Project existing receipts only; no additional UI observation or input."""
    result = {'activation_logs': {}, 'modeless_owner': {}, 'target_drops': {},
              'projection': True, 'full_original_reports_and_logs_retained': True}
    total = 0
    for phase in EXPECTED_PHASES:
        path = out / ('observe-' + phase + '.log')
        if not path.exists():
            result['activation_logs'][phase] = {'available': False}
            continue
        require(path.stat().st_size <= 32 * 1024**2, 'bounded existing phase log')
        events = []
        for line_number, line in enumerate(path.read_text(encoding='utf-8-sig', errors='strict').splitlines(), 1):
            prefix = 'Foreground activation '
            if not line.startswith(prefix): continue
            raw = line[len(prefix):]
            value = json.loads(raw)
            require(isinstance(value, dict) and 'target' in value and 'before' in value and 'after' in value,
                    'literal existing activation record')
            events.append({'line': line_number, 'literal_record': value, 'record_text_identity': digest(raw.encode('utf-8'))})
            total += 1; require(total <= 256, 'fixed existing activation stdout bound')
        result['activation_logs'][phase] = {'identity': file_info(path), 'events': events,
            'no_new_activation': True, 'absolute_call_timestamps_unavailable': True}
    for role in ('original', 'native'):
        modeless = out / role / 'edit-modeless-owner/report.json'
        if modeless.exists():
            report = load(modeless)
            observations = report.get('application_results', {}).get('modeless_owner', {})
            result['modeless_owner'][role] = {'identity': file_info(modeless), 'status': report.get('status'),
                'activation_attempts': report.get('activation_attempts', []),
                'physical_chords': {name: {key: value for key, value in row.items()
                    if key not in ('before_find', 'during_find', 'after_find')} for name, row in observations.items()},
                'omitted_fields': ['before_find', 'during_find', 'after_find'],
                'omitted_full_control_states_remain_in_original_report': True}
        target = out / role / TARGET_MODE / 'report.json'
        if target.exists():
            report = load(target)
            result['target_drops'][role] = {'identity': file_info(target), 'status': report.get('status'),
                'activation_attempts': report.get('activation_attempts', []),
                'physical_file_drops': report.get('physical_file_drops', {}),
                'source_order': 'Shell preparation precedes this role Batch/physical drop; all original role work precedes native launch'}
    return result


def evidence_paths(out):
    names = []
    for path in Path(out).rglob('*'):
        if not path.is_file(): continue
        name = path.relative_to(out).as_posix()
        if name in EXCLUDED or name.startswith(('workspace/', 'build/original/source/', 'build/original/objects/')):
            continue
        safe_name(name)
        require(not path.is_symlink() and path.resolve().is_relative_to(out), 'owned evidence regular file')
        require(path.stat().st_size <= EVIDENCE_LIMITS['file_bytes'], 'per-evidence file cap')
        names.append(name)
    require(len(names) <= EVIDENCE_LIMITS['files'] and len({name.casefold() for name in names}) == len(names),
            'bounded unambiguous evidence inventory')
    require(sum((out / name).stat().st_size for name in names) <= EVIDENCE_LIMITS['bytes'], 'complete evidence byte cap')
    return sorted(names)


def seal(out, context):
    files = {name: file_info(out / name) for name in evidence_paths(out)}
    save(out / 'sealed.json', {'schema': DIAG_SCHEMA, 'scope': DIAG_SCOPE, 'binding': context,
        'release_ready': False, 'limits': EVIDENCE_LIMITS, 'files': files,
        'excluded_original_archive': {'path': 'provenance/retained-producer.zip', 'identity': PIN['zip']},
        'workspace_not_uploaded': True, 'physical_inputs_regenerated_by_unchanged_original_generators': True})


def verify_seal(out, context):
    sealed = load(out / 'sealed.json')
    require(sealed['schema'] == DIAG_SCHEMA and sealed['scope'] == DIAG_SCOPE
            and sealed['binding'] == context and sealed['release_ready'] is False
            and sealed['limits'] == EVIDENCE_LIMITS, 'diagnostic evidence identity')
    names = evidence_paths(out)
    require(set(sealed['files']) == set(names), 'complete uploaded evidence inventory')
    require(all(file_info(out / name) == sealed['files'][name] for name in names), 'all retained evidence file hashes')
    return sealed


def diagnostic_verify_build(out, arch):
    """Retained-PE prefix plus the complete current ordinary validation suffix."""
    require(arch == 'ARM64', 'retained diagnostic architecture')
    evidence = verify_reused_inputs(out)
    ui = ordinary.ui
    SCOPE = ordinary.SCOPE
    FLAGS = ordinary.FLAGS
    STATIC_POSTPAINT_SETTLE_SECONDS = ordinary.STATIC_POSTPAINT_SETTLE_SECONDS
    verify_scenes, verify_surface = ordinary.verify_scenes, ordinary.verify_surface
    shell_environment, verify_caret_cohort = ordinary.shell_environment, ordinary.verify_caret_cohort
    for phase in ui.PHASES:
        desktop = ui.verify_desktop(out / ('desktop-' + phase + '.jsonl'))
        for role in ('original', 'native'):
            for mode in ui.PHASES[phase]:
                observed = json.loads((out / role / mode / 'report.json').read_text())
                backend = observed['external_capture']
                assert backend['backend'] == SCOPE and backend['no_product_observer'] and backend['no_PrintWindow']
                assert backend['desktop'] == desktop['created']
                assert backend['raw_flags'] == FLAGS
                assert backend['static_postpaint_settle_seconds'] == STATIC_POSTPAINT_SETTLE_SECONDS
                preparations = observed['external_environment_preparation']
                assert preparations and all(row['phase'] == 'ordinary_initial_focus_only' and row['focus_preserved']
                                            for row in preparations)
                verify_scenes(out / role / mode, observed)
                for record in observed['states'].values():
                    assert record['state']['desktop_surface'] == backend['surface']
                    for sample in record['samples']:
                        verify_surface((out / role / mode / sample['file']).read_bytes(), record['state'])
    shell_environment.verify(ordinary, out, ui.PHASES)
    verify_caret_cohort(out, arch)
    return evidence


def ordinary_comparison(out, context):
    """One unchanged comparator body with an explicit diagnostic build adapter."""
    result = {'scope': 'CURRENT_INPUT_RETAINED_PE_DIAGNOSTIC_ONLY',
        'qualification_claim': False, 'source': SOURCE, 'status': 'FAIL',
        'support_commit': context['support_commit'], 'support_tree': context['support_tree'],
        'support_revision': context['support_revision'], 'fixed_input_precondition': MOUSE_INPUT_POLICY,
        'ordinary_comparator_body_unchanged': True,
        'verify_build_adapter': 'diagnostic_verify_build_retained_PE_prefix_and_complete_current_suffix'}
    before = ordinary.ui.verify_build
    try:
        require(before is ordinary.verify_build, 'ordinary verifier must be intact before diagnostic adapter')
        ordinary.ui.verify_build = diagnostic_verify_build
        value = ordinary.ui.compare(out, 'ARM64')
        result.update(status='PASS', result=value)
    except Exception as error:
        result.update(exception_type=type(error).__name__, exception_args_repr=repr(error.args),
                      error=traceback.format_exc())
    finally:
        ordinary.ui.verify_build = before
        result['verify_build_restored'] = ordinary.ui.verify_build is before
    for name in ('comparison.json', 'shell-environment/verification.json'):
        if (out / name).exists():
            result.setdefault('written_receipts', {})[name] = file_info(out / name)
    save(out / 'ordinary-comparison.json', result)
    return result


def native_run(out, source_root):
    require(os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted', 'disposable hosted Windows')
    require(os.environ.get('PROCESSOR_ARCHITECTURE', '').upper() == 'ARM64', 'native ARM64 process')
    out = Path(out).resolve()
    require(out.name == '_final_ui' and not out.exists() and not Path(source_root).resolve().is_relative_to(out),
            'same declared producer basename; fresh owned output')
    context = binding(source_root)
    out.mkdir(parents=True)
    save(out / 'provenance/source-binding.json', context)
    result = {'schema': DIAG_SCHEMA, 'scope': DIAG_SCOPE, 'status': 'FAIL_DIAGNOSTIC_ROUTE',
        'binding': context, 'release_ready': False, 'qualification_claim': False,
        'producer': PIN, 'out_path': str(out), 'source_root': str(Path(source_root).resolve()),
        'planned_mode_role_observations': 36, 'planned_application_starts_including_two_accept_relaunches': 38,
        'source_path_basename_preserved': True, 'absolute_old_vs_new_path_equality_not_assumed': True,
        'compiler_invocations': 0, 'product_source_changes': 0,
        'fixed_input_precondition': MOUSE_INPUT_POLICY, 'current_support_changes': SUPPORT_REVISIONS}
    save(out / 'diagnostic-native.json', result)
    try:
        support(source_root, install_probe=False)
        identities = prepare_retained(out)
        result['retained_selected_members'] = identities
        verify_reused_inputs(out)
        save(out / 'diagnostic-native.json', result)
        run_phases(out, 'ARM64', out / 'build/original/product/JPEGsnoop.exe',
                   out / 'build/native/JPEGsnoop.exe', out / 'build/NativeUiDesktopRunner.exe')
        result['route_completed'] = True
        result['ordinary_comparison'] = ordinary_comparison(out, context)
        result['status'] = 'COMPLETE_DIAGNOSTIC_ROUTE_ORDINARY_COMPARISON_RETAINED_SEPARATELY'
    except Exception:
        result['error'] = traceback.format_exc()
    finally:
        try:
            result['executables_after'] = {name: file_info(out / name) for name in EXECUTABLES if (out / name).exists()}
            if result.get('route_completed'):
                require(result['executables_after'] == EXECUTABLES, 'retained executables unchanged after full route')
            result['source_after'] = binding(source_root)
            require(result['source_after'] == context, 'no source modifications during observation')
        except Exception:
            result['status'] = 'FAIL_DIAGNOSTIC_ROUTE'
            result['final_identity_error'] = traceback.format_exc()
        save(out / 'diagnostic-native.json', result)
        seal(out, context)
    return result


def replay(out, source_root):
    out = Path(out).resolve()
    result = {'schema': DIAG_SCHEMA, 'scope': DIAG_SCOPE, 'status': 'FAIL_DIAGNOSTIC_REPLAY',
        'release_ready': False, 'qualification_claim': False,
        'ordinary_full_comparator_reexecuted_in_replay': False}
    try:
        context = binding(source_root)
        sealed = verify_seal(out, context)
        result['binding'] = context
        result['sealed'] = file_info(out / 'sealed.json')
        native = load(out / 'diagnostic-native.json')
        require(native['binding'] == context and native['source_after'] == context, 'native source closure')
        if native['status'] != 'COMPLETE_DIAGNOSTIC_ROUTE_ORDINARY_COMPARISON_RETAINED_SEPARATELY':
            result.update(status='FAIL_DIAGNOSTIC_ROUTE_RETAINED', native_status=native['status'],
                          native_error=native.get('error'), final_identity_error=native.get('final_identity_error'))
            return result
        evidence = verify_reused_inputs(out)
        require(native['executables_after'] == EXECUTABLES, 'post-route exact PE identities')
        comparison = load(out / 'ordinary-comparison.json')
        require(comparison == native['ordinary_comparison'] and comparison['source'] == SOURCE
                and comparison['qualification_claim'] is False and comparison['status'] in ('PASS', 'FAIL')
                and comparison['scope'] == 'CURRENT_INPUT_RETAINED_PE_DIAGNOSTIC_ONLY'
                and comparison['support_commit'] == context['support_commit']
                and comparison['support_tree'] == context['support_tree']
                and comparison['support_revision'] == context['support_revision']
                and comparison['fixed_input_precondition'] == MOUSE_INPUT_POLICY
                and comparison['ordinary_comparator_body_unchanged'] is True
                and comparison['verify_build_restored'] is True
                and comparison['verify_build_adapter'] == 'diagnostic_verify_build_retained_PE_prefix_and_complete_current_suffix',
                'retained comparator outcome with explicit current-input diagnostic provenance')
        for name, identity in comparison.get('written_receipts', {}).items():
            require(name in ('comparison.json', 'shell-environment/verification.json')
                    and file_info(out / name) == identity, 'original comparator output retained unchanged')
        target = target_evidence(out, evidence)
        target['observed_prior_history'] = existing_history(out)
        result.update(status='OBSERVED_FIXED_MOUSE_INPUT_CUES_ORDINARY_OUTCOME_RETAINED_CAUSE_UNRESOLVED',
            source=SOURCE, executable_identities=EXECUTABLES, target=target, ordinary_comparison=comparison,
            all_eight_phases_completed=True, query_values_are_not_selection_criteria=True,
            fixed_input_precondition=MOUSE_INPUT_POLICY, no_other_new_inputs=True,
            historical_failures_preserved=True)
        require(binding(source_root) == context, 'source unchanged during independent diagnostic replay')
        require(evidence_paths(out) == sorted(sealed['files']), 'replay created no retained evidence file')
        for name in ('build.json', 'candidate-selection.json', 'ordinary-comparison.json',
                     'shell-environment/verification.json', 'comparison.json'):
            if name in sealed['files']:
                require(file_info(out / name) == sealed['files'][name], 'original receipt not mutated during replay')
    except Exception:
        result['error'] = traceback.format_exc()
    return result


def print_evidence(out, report):
    """Bounded complete passive packets; never silently truncate original data."""
    limit = 4 * 1024**2
    emitted = 0
    def packet(kind, value):
        nonlocal emitted
        raw = json.dumps(value, ensure_ascii=True, separators=(',', ':'))
        chunks = [raw[index:index + 6000] for index in range(0, len(raw), 6000)] or ['']
        events = [{'kind': 'json_packet', 'packet_kind': kind, 'identity': digest(raw.encode('ascii')),
                   'chunks': len(chunks), 'serialization': 'complete provided values; compact ASCII transport'}]
        events += [{'kind': 'json_packet_chunk', 'packet_kind': kind, 'chunk': index, 'json_utf8': part}
                   for index, part in enumerate(chunks)]
        encoded = [json.dumps(event, ensure_ascii=True, separators=(',', ':')) for event in events]
        require(len(raw) <= 2 * 1024**2 and emitted + sum(len(line) + 1 for line in encoded) <= limit,
                'predeclared complete stdout cap; no silent truncation')
        for line in encoded: print(line, flush=True); emitted += len(line) + 1
    packet('diagnostic_summary', {key: value for key, value in report.items()
           if key not in ('binding', 'target', 'ordinary_comparison')})
    if 'binding' in report:
        packet('source_binding', {key: value for key, value in report['binding'].items()
               if key not in ('retained_support_source', 'support_source', 'controller_source')})
    for role in ('original', 'native'):
        path = out / role / TARGET_MODE / 'shell-preparation/passive-ui-state.json'
        packet('passive_' + role, {'available': path.exists(),
               'original_member': path.relative_to(out).as_posix(),
               'original_identity': file_info(path) if path.exists() else None,
               'value': load(path) if path.exists() else None})
    target = report.get('target')
    if target:
        context = {}
        for role, row in target['roles'].items():
            context[role] = {key: value for key, value in row.items() if key != 'cue'}
            context[role]['foreground_scenes'] = {
                state['state']: state['foreground_scenes'] for state in row['cue']['states']}
            context[role]['sidecar_identity'] = row['cue']['identity']
        packet('target_activation_and_foreground', context)
        packet('prior_input_history', target['observed_prior_history'])
        pair = json.loads(json.dumps(target['pairs']['open-2-initial']))
        values = pair['full_RGB']['changed_pixels']
        if len(values) > 256:
            pair['full_RGB']['changed_pixels'] = {'not_printed': True, 'retained_items': len(values),
                'retained_list_identity': digest(json.dumps(values, ensure_ascii=True, separators=(',', ':')).encode('ascii')),
                'complete_raw_inputs_retained': True}
            pair['stdout_projection'] = True
        else:
            pair['stdout_projection'] = False
        packet('target_second_open_complete_RGB_difference', pair)
    else:
        packet('partial_existing_history', existing_history(out))
    captions = []
    for role in MOUSE_INPUT_POLICY['roles']:
        for mode in MOUSE_INPUT_POLICY['modes']:
            path = out / role / mode / 'shell-preparation/report.json'
            value = load(path) if path.is_file() else None
            captions.append({'role': role, 'mode': mode, 'available': value is not None,
                'original_member': path.relative_to(out).as_posix(),
                'original_identity': file_info(path) if value is not None else None,
                'preparation_status': value.get('status') if value is not None else None,
                'preparation_error': value.get('error') if value is not None else None,
                'mouse_caption_precondition': value.get('mouse_caption_precondition') if value is not None else None})
    packet('fixed_mouse_caption_preconditions', {'policy': MOUSE_INPUT_POLICY, 'roles': captions,
        'full_original_preparation_reports_retained': True, 'qualification_claim': False})
    shell_path = out / 'shell-environment/owner.json'
    shell_owner = load(shell_path) if shell_path.exists() else None
    packet('phase_outcomes', {'available': shell_owner is not None,
        'original_identity': file_info(shell_path) if shell_owner is not None else None,
        'phases': shell_owner.get('phase_results', []) if shell_owner is not None else [],
        'owner_status': shell_owner.get('status') if shell_owner is not None else None,
        'host_restored': shell_owner.get('host_restored') if shell_owner is not None else None})
    caret_path = out / 'caret-environment/owner.json'
    packet('caret_owner', {'available': caret_path.exists(),
        'original_identity': file_info(caret_path) if caret_path.exists() else None,
        'value': load(caret_path) if caret_path.exists() else None})
    comparison_path = out / 'ordinary-comparison.json'
    packet('ordinary_comparison', {'available': comparison_path.exists(),
        'original_identity': file_info(comparison_path) if comparison_path.exists() else None,
        'value': load(comparison_path) if comparison_path.exists() else None,
        'full_ordinary_qualification_claim': False})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--native', action='store_true')
    group.add_argument('--observe-pair', type=Path, nargs=2)
    group.add_argument('--verify', type=Path)
    parser.add_argument('--source-root', type=Path, default=os.environ.get(SOURCE_ENV))
    parser.add_argument('--out', type=Path)
    parser.add_argument('--arch', choices=('ARM64',), default='ARM64')
    parser.add_argument('--phase', choices=tuple(EXPECTED_PHASES))
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    require(args.source_root is not None, 'separate actual current support checkout required')
    source_root = args.source_root.resolve()
    if args.observe_pair:
        require(os.name == 'nt' and args.out and args.phase, 'owned existing phase invocation')
        out = args.out.resolve()
        saved = load(out / 'provenance/source-binding.json')
        require(binding(source_root) == saved, 'same complete source binding in actual phase child')
        support(source_root, install_probe=True)
        ordinary.ui.observe_pair(*[path.resolve() for path in args.observe_pair],
                                 out, 'ARM64', 96, args.phase)
        return 0
    support(source_root, install_probe=False)
    if args.native:
        require(args.out is not None, 'fresh diagnostic output required')
        out = args.out.resolve()
        native_run(out, source_root)
        report = replay(out, source_root)
        save(out / 'diagnostic-replay-native.json', report)
    else:
        out = args.verify.resolve()
        require(args.report is not None and not args.report.resolve().is_relative_to(out),
                'independent replay result outside original sealed evidence')
        report = replay(out, source_root)
        save(args.report.resolve(), report)
    print_evidence(out, report)
    if args.verify:
        native_report = out / 'diagnostic-replay-native.json'
        if native_report.exists():
            require(report == load(native_report), 'independent diagnostic facts differ from saved native replay')
    return 1 if report['status'].startswith('FAIL') else 0


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    raise SystemExit(main())
