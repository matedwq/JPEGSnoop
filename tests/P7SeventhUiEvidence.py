#!/usr/bin/env python3
"""Read only the two pinned seventh-run UI archives; never run their products.

Initial stage emits the fixed batch-complete/Open2 whole-frame pair first.
Complete stage streams every member and describes every retained preparation
and primary comparison, including checks not reached by the failed producer.
Data analysis is not a qualification replay or a new product PASS.
"""
import argparse
import ast
import base64
import binascii
import hashlib
import io
import itertools
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import signal
import stat
import struct
import sys
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO = 'matedwq/JPEGSnoop'
SOURCE = '70bb93326670fbe639f9b3d5cf75fdd2317e4775'
SOURCE_TREE = '531b4f7b56eaf4256d8e01c23d29be6a1c46df10'
SOURCE_FILES = 889
RUN = 49989871078
PRODUCER_BRANCH = 'P7_Final_Candidate'
BRANCH = 'P7_Seventh_Ui_Evidence'
READER_FILES = ('.github/workflows/seventh-ui-evidence.yml', 'tests/P7SeventhUiEvidence.py')
PINS = {
    'x64': {'job': 154099241113,
        'job_name': 'ordinary_ui (windows-2025-vs2026, x64, amd64, x64)',
        'conclusion': 'failure', 'artifact': 17090342958, 'artifact_name': 'final-ui-x64',
        'zip_bytes': 619436652,
        'zip_sha256': '77d351ee2db1d943e20c1644cce2a7462c24203fed11a10e582aca3a73862241',
        'members': 5215,
        'selected_exe': {'bytes': 2448896, 'sha256': '006ead05bc369a2c6066c493e017595165dc6c8a2b4a03ab7271008705240e51'}},
    'ARM64': {'job': 154099241053,
        'job_name': 'ordinary_ui (windows-11-arm, ARM64, arm64, arm64)',
        'conclusion': 'success', 'artifact': 17091385397, 'artifact_name': 'final-ui-ARM64',
        'zip_bytes': 708827128,
        'zip_sha256': 'c17cd5b703cf2d7c1e4b02ab0b8768aca96ae96b894256552223f25fd101a8f7',
        'selected_exe': {'bytes': 2358272, 'sha256': 'ca27eee5ba8607654cd84c41ca575e7c10de7cdddbb47db23a6c050c5915c084'}}}
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '_seventh_ui_evidence'
ARCH, STAGE, PIN = None, None, None
MAGIC, FLAGS = b'P7DSK001', 0x10000003
ZIP_LIMIT, ENTRY_LIMIT = 768 * 1024**2, 12000
EXPANDED_LIMIT, MEMBER_LIMIT = 24 * 1024**3, 128 * 1024**2
API_LIMIT, JSON_LIMIT = 4 * 1024**2, 16 * 1024**2
PRINT_LIMIT = 4 * 1024**2
SELECTED_LIMIT, PACKAGE_LIMIT = 512 * 1024**2, 96 * 1024**2
PILLOW_VERSION = '11.3.0'
EMITTED, RETAINED_BYTES = 0, 0
READ_MEMBERS, RETAINED_MEMBERS, VALIDATION_ERRORS, REPORT_CACHE = {}, {}, [], {}
FIRST_TARGET = ('batch-complete', 'open-2-initial')
PREPARATION_STATES = ('frame-before', 'open-1-initial', 'open-2-initial', 'frame-after')
ROLES = ('original', 'native')
SCHEMA = 'jpeg-snoop-p7-ordinary-desktop-ui-v2'
SCOPE = 'EXACT_ORDINARY_PRODUCT_WITH_EXTERNAL_FULL_DESKTOP_CAPTURE'
EXPECTED_DYNAMIC = (('batch-complete', 'batch-completion-notice'),
    ('batch-complete', 'batch-reopened-after-finish'), ('batch-stop', 'batch-reopened-after-finish'),
    ('batch-drop-complete', 'batch-drop-completion-notice'))

def require(condition, description):
    if not condition:
        raise AssertionError(description)


def digest(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def save(name, value):
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=True, indent=2)
        stream.write("\n")


def emit(kind, **value):
    global EMITTED
    raw = json.dumps({"kind": kind, **value}, ensure_ascii=True, separators=(",", ":"))
    EMITTED += len(raw.encode("ascii")) + 1
    require(EMITTED <= PRINT_LIMIT, "bounded readable log exceeded")
    print(raw, flush=True)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def parse(raw):
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)


def safe_name(name, directory=False):
    require(isinstance(name, str) and name and "\0" not in name and "\\" not in name, "unsafe member name")
    require(len(name) <= 1024 and not any(ord(c) < 32 for c in name), "unbounded/control member name")
    value = name[:-1] if directory and name.endswith("/") else name
    posix, windows = PurePosixPath(value), PureWindowsPath(value)
    require(not posix.is_absolute() and not windows.drive and not windows.root, "absolute/drive member")
    require(str(posix) == value and all(p not in ("", ".", "..") for p in value.split("/")), "noncanonical member")
    require(":" not in value, "member alternate stream")
    return value


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, url):
        return None


OPENER = urllib.request.build_opener(NoRedirect())

def request_api(route):
    require(route.startswith("/repos/" + REPO + "/"), "API route outside pinned repository")
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
               "Authorization": "Bearer " + os.environ["GH_TOKEN"]}
    return urllib.request.Request("https://api.github.com" + route, headers=headers)


def api(route):
    with OPENER.open(request_api(route), timeout=30) as response:
        require(response.status == 200, "unexpected JSON API status")
        raw = response.read(API_LIMIT + 1)
    require(len(raw) <= API_LIMIT, "API payload cap")
    return parse(raw)


def download(arch, pin):
    route = "/repos/" + REPO + "/actions/artifacts/" + str(pin["artifact"]) + "/zip"
    try:
        response = OPENER.open(request_api(route), timeout=30)
    except urllib.error.HTTPError as error:
        require(error.code == 302, "artifact API must return one authenticated redirect")
        location = error.headers.get("Location", "")
        error.close()
    else:
        response.close()
        raise AssertionError("artifact archive endpoint did not return its expected redirect")
    target = urllib.parse.urlsplit(location)
    require(target.scheme == "https" and target.hostname and not target.username and not target.password,
            "artifact redirect must be HTTPS without credentials")
    require(not target.fragment and target.port in (None, 443), "unexpected archive redirect authority")
    # The API token is sent only to api.github.com, never to its signed redirect.
    request = urllib.request.Request(location, headers={"Accept": "application/octet-stream"})
    count = 0
    checksum = hashlib.sha256()
    with OPENER.open(request, timeout=30) as response, (OUT / arch / "original-artifact.zip").open("xb") as output:
        require(response.status == 200, "archive download status")
        length = response.headers.get("Content-Length")
        if length is not None:
            require(int(length) == pin["zip_bytes"], "archive HTTP size differs")
        while True:
            chunk = response.read(1024**2)
            if not chunk:
                break
            count += len(chunk)
            require(count <= pin["zip_bytes"] <= ZIP_LIMIT, "archive download exceeds pinned size")
            output.write(chunk)
            checksum.update(chunk)
    require(count == pin["zip_bytes"] and checksum.hexdigest() == pin["zip_sha256"], "archive bytes/SHA256 differ")
    return {"bytes": count, "sha256": checksum.hexdigest()}


def packet(kind, arch, value):
    raw = json.dumps(value, ensure_ascii=True, separators=(",", ":"))
    count = max(1, (len(raw) + 5999) // 6000)
    emit("json_packet", packet_kind=kind, architecture=arch, identity=digest(raw.encode("ascii")),
         chunks=count, reconstruction="concatenate json_utf8 in chunk order, ASCII encode, check SHA, parse JSON")
    for index in range(count):
        emit("json_packet_chunk", packet_kind=kind, architecture=arch, chunk=index,
             json_utf8=raw[index * 6000:(index + 1) * 6000])


def no_execution(event, arguments):
    if event.startswith(("subprocess.", "os.system", "os.exec", "os.posix_spawn", "os.spawn",
                         "ctypes.dlopen", "winreg.")):
        raise AssertionError("process/Windows execution is outside this read-only inspector: " + event)


def verify_png(raw, rgb, size):
    from PIL import Image
    with Image.open(io.BytesIO(raw)) as image:
        require(image.format == "PNG" and image.mode == "RGB"
                and image.size == size and image.n_frames == 1, "literal complete PNG format/size")
        image.verify()
    with Image.open(io.BytesIO(raw)) as image:
        image.load()
        require(image.mode == "RGB" and image.size == size and image.tobytes() == rgb,
                "whole PNG RGB equals the complete retained raw frame")


def class_kind(row, legacy):
    name, identifier = row['class'], row['id']
    replacements = {0: 'JPEGsnoop.Native.MainFrame', 0xe900: 'JPEGsnoop.Native.Splitter',
                    0xe910: 'JPEGsnoop.NativeImageView', 0xe81b: 'JPEGsnoop.Native.DockBar',
                    0xe81c: 'JPEGsnoop.Native.DockBar', 0xe81d: 'JPEGsnoop.Native.DockBar',
                    0xe81e: 'JPEGsnoop.Native.DockBar'}
    if legacy and name.startswith('Afx'):
        assert identifier in replacements, ('unmapped replaced framework window', identifier, name)
        return replacements[identifier]
    if not legacy and name.startswith('JPEGsnoop.'):
        assert name == replacements.get(identifier), ('unexpected native owner class', identifier, name)
    return name


def contract(state, legacy):
    # Framework owner class names change by design. Every other observed
    # property, child order, text, position, font, selection and flag remains.
    value = json.loads(json.dumps(state))
    for row in [value['window'], *value['children']]: row['class'] = class_kind(row, legacy)
    return value


def is_shell_dialog(state):
    return state['window']['class'] == '#32770' and any(row['class'] == 'SHELLDLL_DefView' for row in state['children'])


def decode(raw):
    assert len(raw) >= 20 and raw[:8] == MAGIC
    width, height, flags = struct.unpack_from('<III', raw, 8)
    assert 0 < width <= 8192 and 0 < height <= 8192 and flags == FLAGS
    assert len(raw) == 20 + width * height * 3
    return width, height, flags


def verify_surface(raw, state):
    width, height, flags = decode(raw)
    surface = state['desktop_surface']
    assert surface['method'] == 'BitBlt whole active owned desktop'
    assert [width, height] == surface['extent'] and flags == FLAGS
    assert len(surface['origin']) == 2
    x, y = surface['origin']
    left, top, right, bottom = state['window']['rect']
    # A minimized frame is retained in the live Batch records. Its icon rect
    # may lie outside the visible surface; no image crop is substituted.
    if not state['window']['style'] & 0x20000000:
        assert x <= left < right <= x + width and y <= top < bottom <= y + height


def source_node(path, name, kind='assignment'):
    text = (ROOT / path).read_text(encoding='utf-8')
    tree = ast.parse(text)
    if kind == 'function':
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
        return ''.join(text.splitlines(keepends=True)[node.lineno-1:node.end_lineno])
    nodes = [n for n in tree.body if isinstance(n, ast.Assign)
             and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)]
    require(len(nodes) == 1, 'one source assignment: ' + name)
    return ast.literal_eval(nodes[0].value)


def verify_source():
    require(os.environ.get('GITHUB_REPOSITORY') == REPO
            and os.environ.get('GITHUB_RUN_ATTEMPT') == '1'
            and os.environ.get('GITHUB_REF_NAME') == BRANCH
            and os.environ.get('GITHUB_EVENT_NAME') == 'push', 'reader actual environment')
    base = '/repos/' + REPO
    commit = api(base + '/git/commits/' + os.environ['GITHUB_SHA'])
    require([r['sha'] for r in commit['parents']] == [SOURCE], 'reader direct producer parent')
    parent = api(base + '/git/commits/' + SOURCE)
    require(parent['sha'] == SOURCE and parent['tree']['sha'] == SOURCE_TREE, 'exact producer commit/tree')
    comparison = api(base + '/compare/' + SOURCE + '...' + os.environ['GITHUB_SHA'])
    require(comparison['total_commits'] == 1 and comparison['status'] == 'ahead'
            and {r['filename']: r['status'] for r in comparison['files']} == {n: 'added' for n in READER_FILES},
            'only two diagnostic support additions')
    tree = api(base + '/git/trees/' + SOURCE_TREE + '?recursive=1')
    require(tree['sha'] == SOURCE_TREE and tree['truncated'] is False, 'complete producer tree')
    rows = [r for r in tree['tree'] if r['type'] == 'blob']
    require(len(rows) == SOURCE_FILES and len({r['path'] for r in rows}) == SOURCE_FILES,
            'exact 889-file producer source')
    require(all(r['type'] == 'tree' and r['mode'] == '040000' or
                r['type'] == 'blob' and r['mode'] in ('100644', '100755') for r in tree['tree']), 'regular source tree')
    sources = {}
    for row in rows:
        name = safe_name(row['path']); path = ROOT / name
        require(name not in READER_FILES and path.is_file() and not path.is_symlink()
                and path.resolve().is_relative_to(ROOT), 'source path containment')
        raw = path.read_bytes()
        require(hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == row['sha'],
                'literal current producer source: ' + name)
        sources[name] = digest(raw)
    own = Path(__file__).read_text()
    own_tree = ast.parse(own)
    for filename, names in (('tests/P44NativeProductGui.py', ('class_kind', 'contract', 'is_shell_dialog')),
                            ('tests/P7OrdinaryProductUi.py', ('decode', 'verify_surface'))):
        for name in names:
            node = next(n for n in own_tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
            copied = ''.join(own.splitlines(keepends=True)[node.lineno-1:node.end_lineno])
            require(copied == source_node(filename, name, 'function'), 'copied pure function literal binding: ' + name)
    require(source_node('tests/P7OrdinaryProductUi.py', 'SCHEMA') == SCHEMA
            and source_node('tests/P7OrdinaryProductUi.py', 'SCOPE') == SCOPE,
            'actual ordinary schema')
    save(STAGE + '/producer-source-before.json', sources)
    return sources


def source_after(sources):
    after = {}
    for name, expected in sources.items():
        path = ROOT / name
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT), 'source containment after')
        after[name] = digest(path.read_bytes())
        require(after[name] == expected, 'producer source changed: ' + name)
    save(STAGE + '/producer-source-after.json', after)


def verify_api():
    base = '/repos/' + REPO
    run = api(base + '/actions/runs/' + str(RUN))
    job = api(base + '/actions/jobs/' + str(PIN['job']))
    artifact = api(base + '/actions/artifacts/' + str(PIN['artifact']))
    require(run['id'] == RUN and run['run_attempt'] == 1 and run['head_sha'] == SOURCE
            and run['head_branch'] == PRODUCER_BRANCH and run['event'] == 'push'
            and run['path'] == '.github/workflows/final-native-candidate.yml'
            and run['workflow_id'] == 456216375 and run['head_commit']['tree_id'] == SOURCE_TREE
            and run['repository']['id'] == 1445577784, 'exact original producer run')
    require(job['id'] == PIN['job'] and job['run_id'] == RUN and job['run_attempt'] == 1
            and job['head_sha'] == SOURCE and job['name'] == PIN['job_name']
            and job['status'] == 'completed' and job['conclusion'] == PIN['conclusion'], 'completed producer job')
    require(artifact['id'] == PIN['artifact'] and artifact['name'] == PIN['artifact_name']
            and artifact['size_in_bytes'] == PIN['zip_bytes']
            and artifact['digest'] == 'sha256:' + PIN['zip_sha256'] and artifact['expired'] is False,
            'pinned original artifact')
    require(artifact['workflow_run'] == {'id': RUN, 'repository_id': 1445577784,
            'head_repository_id': 1445577784, 'head_branch': PRODUCER_BRANCH, 'head_sha': SOURCE},
            'artifact producer binding')
    require(artifact['archive_download_url'] == 'https://api.github.com' + base
            + '/actions/artifacts/' + str(PIN['artifact']) + '/zip', 'archive route')
    require(job['started_at'] <= artifact['created_at'] <= artifact['updated_at'] <= job['completed_at'],
            'archive lifetime inside completed producer')
    save(STAGE + '/api-binding.json', {'run': run, 'job': job, 'artifact': artifact})
    return job


def hash_file(path):
    checksum, count = hashlib.sha256(), 0
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024**2), b''):
            checksum.update(chunk); count += len(chunk)
    return {'bytes': count, 'sha256': checksum.hexdigest()}


def central_inventory(archive):
    entries = archive.infolist()
    require(0 < len(entries) <= ENTRY_LIMIT, 'archive entry cap')
    if 'members' in PIN: require(len(entries) == PIN['members'], 'actual producer upload entry count')
    inventory, folded, total = {}, set(), 0
    for row in entries:
        require(row.orig_filename == row.filename, 'ZIP name was normalized/truncated')
        name = safe_name(row.filename, row.is_dir())
        require(name not in inventory and name.casefold() not in folded, 'duplicate/case-ambiguous ZIP member')
        folded.add(name.casefold())
        require(stat.S_IFMT(row.external_attr >> 16) in (0, stat.S_IFREG, stat.S_IFDIR), 'ZIP special file')
        require(not row.flag_bits & 1 and row.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), 'ZIP encoding')
        require(not row.is_dir() or row.file_size == 0, 'directory data')
        require(0 <= row.header_offset < PIN['zip_bytes'] and 0 <= row.compress_size <= PIN['zip_bytes']
                and 0 <= row.file_size <= MEMBER_LIMIT, 'ZIP entry size/offset')
        total += row.file_size
        require(total <= EXPANDED_LIMIT, 'full expanded archive cap')
        inventory[row.filename] = {'bytes': row.file_size, 'compressed_bytes': row.compress_size,
            'crc32': f'{row.CRC:08x}', 'directory': row.is_dir(), 'compression': row.compress_type,
            'header_offset': row.header_offset, 'crc_checked': False}
    # Disallow a file that is another member's parent.
    names = set(inventory)
    for name in names:
        for parent in PurePosixPath(name).parents:
            if str(parent) == '.': continue
            require(str(parent) not in names or inventory[str(parent)]['directory'], 'file/directory collision')
    save(STAGE + '/central-inventory.json', inventory)
    emit('central_inventory', architecture=ARCH, entries=len(entries), expanded_bytes=total,
         all_member_crc_checked=False, complete_source_archive_sha_checked=True)
    return inventory


def retain(name, raw):
    global RETAINED_BYTES
    safe_name(name)
    target = OUT / 'retained' / name
    require(target.resolve().is_relative_to(OUT / 'retained'), 'retained path containment')
    if name not in RETAINED_MEMBERS:
        RETAINED_BYTES += len(raw)
        require(RETAINED_BYTES <= SELECTED_LIMIT, 'bounded retained complete files')
        RETAINED_MEMBERS[name] = digest(raw)
    require(RETAINED_MEMBERS[name] == digest(raw), 'retained member changed')
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists(): require(target.read_bytes() == raw, 'earlier retained literal member changed')
    else: target.write_bytes(raw)


def read_member(archive, inventory, name, cap=JSON_LIMIT, retain_file=False):
    safe_name(name)
    require(name in inventory and not inventory[name]['directory'], 'required member missing: ' + name)
    row = inventory[name]
    require(row['bytes'] <= cap, 'selected member cap: ' + name)
    raw = archive.read(name)  # zipfile checks this selected member's complete CRC.
    actual = digest(raw)
    require(actual['bytes'] == row['bytes'], 'selected member size')
    if 'sha256' in row: require(actual['sha256'] == row['sha256'], 'selected/full-stream identity')
    require(f'{binascii.crc32(raw) & 0xffffffff:08x}' == row['crc32'], 'selected complete CRC')
    row.update(sha256=actual['sha256'], crc_checked=True)
    READ_MEMBERS[name] = actual
    if retain_file: retain(name, raw)
    return raw


def stream_all(archive, inventory):
    total = 0
    for number, (name, row) in enumerate(inventory.items(), 1):
        sha, crc, count, prefix = hashlib.sha256(), 0, 0, b''
        with archive.open(name) as stream:
            for chunk in iter(lambda: stream.read(1024**2), b''):
                count += len(chunk); require(count <= row['bytes'], 'streamed member bound')
                sha.update(chunk); crc = binascii.crc32(chunk, crc)
                if len(prefix) < 20: prefix += chunk[:20-len(prefix)]
        require(count == row['bytes'] and f'{crc & 0xffffffff:08x}' == row['crc32'], 'all-member CRC/size: ' + name)
        if 'sha256' in row: require(sha.hexdigest() == row['sha256'], 'early selected/whole-stream SHA binding')
        row.update(sha256=sha.hexdigest(), crc_checked=True)
        if re.search(r'/records/p7-desktop-[0-9]{6}\.bin$', name):
            require(len(prefix) == 20 and prefix[:8] == MAGIC, 'actual ordinary raw header')
            width, height, flags = struct.unpack_from('<III', prefix, 8)
            require(0 < width <= 8192 and 0 < height <= 8192 and flags == FLAGS
                    and count == 20 + width * height * 3, 'ordinary full raw format')
            row['p7_surface'] = {'width': width, 'height': height, 'flags': flags}
        total += count
        if number % 1000 == 0: emit('crc_progress', members=number, expanded_bytes=total)
    save('complete/full-stream-inventory.json', inventory)
    emit('all_member_integrity', architecture=ARCH, members=len(inventory), expanded_bytes=total,
         all_member_CRC_and_SHA256_checked=True, full_extraction=False)


def note(condition, predicate, **context):
    if not condition: VALIDATION_ERRORS.append({'predicate': predicate, **context})
    return bool(condition)


def load_json(archive, inventory, name):
    if name not in REPORT_CACHE:
        REPORT_CACHE[name] = parse(read_member(archive, inventory, name, retain_file=True))
    return REPORT_CACHE[name]


def bind_build(archive, inventory, sources):
    build = load_json(archive, inventory, 'build.json')
    selection = load_json(archive, inventory, 'candidate-selection.json')
    required_support = set(source_node('tests/P44NativeProductGui.py', 'SUPPORT')) | {
        'tests/P7OrdinaryProductUi.py', 'tests/P7ShellEnvironment.py', 'tests/P7CaretEnvironment.py',
        'tests/P7BatchComposite.py', 'tests/P7ShellFixedRefresh.py'}
    require(build['schema'] == SCHEMA and build['arch'] == ARCH and build['candidate_commit'] == SOURCE
            and build['original_commit'] == source_node('tests/P44NativeProductGui.py', 'PIN')
            and build['version'] == '1.8.6.9', 'retained build source/version')
    require(build['support'] == {n: sources[n] for n in required_support}, 'exact support source closure')
    require(selection['arch'] == ARCH and selection['commit'] == SOURCE
            and selection['exe'] == build['native']['exe'] == PIN['selected_exe'], 'actual selected executable')
    paths = {'original': 'build/original/product/JPEGsnoop.exe', 'native': 'build/native/JPEGsnoop.exe'}
    for role, name in paths.items():
        raw = read_member(archive, inventory, name, cap=MEMBER_LIMIT)
        require(digest(raw) == build[role]['exe'] and build[role]['ordinary_executable'] is True
                and build[role]['observer_additions'] is False, 'ordinary role exact EXE: ' + role)
        require(raw[:2] == b'MZ' and len(raw) >= 64, 'retained PE header')
        offset = struct.unpack_from('<I', raw, 60)[0]
        require(0 <= offset <= len(raw)-6 and raw[offset:offset+4] == b'PE\0\0'
                and struct.unpack_from('<H', raw, offset+4)[0] == {'x64': 0x8664, 'ARM64': 0xaa64}[ARCH], 'retained PE machine')
    for name, key in (('build/NativeUiDesktopRunner.exe', 'desktop_runner'), ('build/P44FileDropSource.exe', 'file_drop_source')):
        require(digest(read_member(archive, inventory, name, cap=MEMBER_LIMIT)) == build[key], 'helper EXE literal build identity')
    save(STAGE + '/build-binding.json', {'build': build, 'selection': selection,
        'boundary': 'Actual PE bytes/machine and support identity only; no PE execution, no full resource or source-archive replay.'})
    return build


def collect_references(value, result):
    if isinstance(value, dict):
        name = value.get('file')
        if isinstance(name, str) and name.startswith('records/p7-desktop-'):
            require(re.fullmatch(r'records/p7-desktop-[0-9]{6}\.bin', name) and 'raw' in value, 'actual raw reference syntax')
            require(name not in result or result[name] == value, 'duplicate raw references disagree')
            result[name] = value
        for child in value.values(): collect_references(child, result)
    elif isinstance(value, list):
        for child in value: collect_references(child, result)


def state_data(archive, inventory, folder, report, name, retain_raw=False, retain_png=False):
    record = report['states'][name]
    samples = record['samples']
    require(type(samples) is list and len(samples) == 3, 'three full samples: ' + folder + '/' + name)
    raws, rows = [], []
    for sample in samples:
        relative = safe_name(sample['file'])
        require(re.fullmatch(r'records/p7-desktop-[0-9]{6}\.bin', relative), 'state raw filename')
        member = folder + '/' + relative
        raw = read_member(archive, inventory, member, cap=MEMBER_LIMIT, retain_file=retain_raw)
        size = decode(raw)[:2]
        require(digest(raw) == sample['raw'], 'report/raw literal identity: ' + member)
        verify_surface(raw, record['state'])
        note(sample['before'] == sample['after'] == record['state'], 'complete state stable within sample', member=member)
        sequence = str(int(Path(relative).stem.rsplit('-', 1)[1]))
        scene = report['desktop_capture_scenes'][sequence]
        note(scene['before'] == scene['after'], 'static full scene stable within sample', member=member)
        raws.append(raw); rows.append({'member': member, **digest(raw), 'sequence': sequence})
    stable = note(raws[0] == raws[1] == raws[2], 'complete literal triple stability', folder=folder, state=name)
    png_name = folder + '/' + name + '.png'
    png = read_member(archive, inventory, png_name, cap=MEMBER_LIMIT, retain_file=retain_png)
    verify_png(png, raws[0][20:], size)
    facts = {'folder': folder, 'state': name, 'report': {'member': folder+'/report.json', **READ_MEMBERS[folder+'/report.json']},
             'state_pointer': ['states', name], 'size': list(size), 'raw': digest(raws[0]), 'samples': rows,
             'png': {'member': png_name, **digest(png)}, 'triple_equal': stable,
             'full_control_state': digest(json.dumps(record['state'], sort_keys=True, separators=(',', ':')).encode())}
    return facts, raws[0], record['state'], png


def pixel_difference(a, b):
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
            tuples.append({'x': index % wa, 'y': index // wa, 'left': list(left[offset:offset+3]), 'right': list(right[offset:offset+3])})
    result = {'equal': False, 'shape_equal': True, 'changed_pixels': changed_pixels,
              'changed_channels': changed_channels, 'max_channel_delta': maximum,
              'bbox_exclusive': list(diff.getbbox()), 'all_pixels_examined': wa * ha}
    if changed_pixels <= 256: result['small_pixel_tuples'] = tuples
    else: result['small_pixel_tuples'] = {'omitted': True, 'reason': 'more than fixed 256-pixel log bound',
                                         'count': changed_pixels, 'whole_original_PNGs_retained': True}
    return result


def pair(archive, inventory, left_spec, right_spec, classification, label, *, raw_controls=False, force_retain=False):
    records = []
    for folder, name, legacy in (left_spec, right_spec):
        report = load_json(archive, inventory, folder + '/report.json')
        records.append(state_data(archive, inventory, folder, report, name, force_retain, force_retain))
    left, right = records
    controls_equal = (left[2] == right[2]) if raw_controls else (contract(left[2], left_spec[2]) == contract(right[2], right_spec[2]))
    metric = pixel_difference(left[1], right[1])
    if force_retain or not metric['equal'] or not controls_equal:
        for fact, _, _, png in records: retain(fact['png']['member'], png)
    return {'label': label, 'classification': classification, 'left': left[0], 'right': right[0],
            'controls_equal': controls_equal, 'control_rule': 'literal same-process full state' if raw_controls else 'literal inherited class_kind-only contract',
            'pixels': metric, 'qualification_result': None, 'original_outcome_unchanged': True}


def first_pair(archive, inventory):
    mode, name = FIRST_TARGET
    target = pair(archive, inventory,
        ('original/'+mode+'/shell-preparation', name, True),
        ('native/'+mode+'/shell-preparation', name, False),
        'EXISTING_STRICT_PREPARATION_AB', {'mode': mode, 'state': name}, force_retain=True)
    records = {}
    for role in ROLES:
        primary = role + '/' + mode
        report = load_json(archive, inventory, primary + '/report.json')
        folder = primary + '/shell-preparation'
        preparation = load_json(archive, inventory, folder+'/report.json')
        link = report['shell_process_preparation']
        require(link['directory'] == 'shell-preparation'
                and link['report'] == READ_MEMBERS[folder+'/report.json']
                and link['process'] == preparation['process'], 'primary/preparation complete report binding')
        sidecars = []
        for operation in preparation['fixed_refresh']['operations']:
            rel = safe_name(operation['path'])
            require(rel in ('fixed-refresh/open-1.json', 'fixed-refresh/open-2.json'), 'two sidecar names')
            raw = read_member(archive, inventory, folder+'/'+rel, retain_file=True)
            require(digest(raw) == operation['identity'], 'literal operation sidecar identity')
            sidecars.append({'link': operation, 'value': parse(raw)})
        state = preparation['states'][name]
        sequences = [str(int(Path(s['file']).stem.rsplit('-', 1)[1])) for s in state['samples']]
        records[role] = {'full_controls': state['state'], 'full_scenes': {n: preparation['desktop_capture_scenes'][n] for n in sequences},
            'caret_rows': [r for r in preparation['external_capture_environment'] if str(r['sequence']) in sequences],
            'preparation_process': preparation['process'], 'primary_report': READ_MEMBERS[primary+'/report.json'],
            'full_operation_sidecars': sidecars,
            'retained_locations': {'report': folder+'/report.json', 'primary_report': primary+'/report.json'}}
    # All first-pair bytes are saved even if an observed semantic predicate differs.
    facts = {'schema': 1, 'architecture': ARCH, 'source': SOURCE, 'producer_run': RUN,
        'producer_job': PIN['job'], 'producer_job_conclusion': PIN['conclusion'], 'pair': target,
        'complete_pair_metadata': records, 'validation_errors_so_far': list(VALIDATION_ERRORS),
        'integrity_scope': 'whole ZIP size/SHA and complete safe central inventory; selected members CRC/SHA only',
        'all_member_crc_claimed': False, 'product_executions': 0, 'qualification_replays': 0,
        'original_failure_reclassified': False}
    save('initial/first-pair.json', facts)
    packet('seventh_ui_first_pair', ARCH, facts)
    return facts
def report_capture_facts(archive, inventory, folder, report):
    references = {}
    collect_references(report, references)
    sequences = {str(int(Path(n).stem.rsplit('-', 1)[1])): row for n, row in references.items()}
    scenes = report['desktop_capture_scenes']
    caret = report['external_capture_environment']
    environment = {str(row['sequence']): row for row in caret}
    actual_raw_names = {n[len(folder)+1:] for n in inventory if n.startswith(folder+'/records/') and not inventory[n]['directory']}
    note(len(environment) == len(caret) and set(sequences) == set(scenes) == set(environment),
         'complete capture/scene/caret sequence inventory', folder=folder)
    note(set(references) == actual_raw_names, 'every raw member has a report reference', folder=folder)
    stable = {sample['file'] for state in report['states'].values() for sample in state['samples']}
    repainted = set(stable)
    readiness = report.get('common_dialog_readiness', {})
    for rows in readiness.values():
        require(isinstance(rows, list) and len(rows) >= 3, 'readiness terminal triple exists')
        stable.update(r['file'] for r in rows[-3:]); repainted.update(r['file'] for r in rows)
        terminal = [(r['before'], r['raw'], r['after']) for r in rows[-3:]]
        note(terminal[0] == terminal[1] == terminal[2] and terminal[0][0] == terminal[0][2],
             'readiness terminal complete state/raw triple', folder=folder)
    for name, reference in references.items():
        member = folder+'/'+name
        require(member in inventory and inventory[member]['crc_checked']
                and reference['raw'] == {k: inventory[member][k] for k in ('bytes', 'sha256')}, 'all raw references bound to whole streamed bytes')
        seq = str(int(Path(name).stem.rsplit('-', 1)[1]))
        if seq not in scenes or seq not in environment: continue
        scene, row = scenes[seq], environment[seq]
        note(type(row['caret_before']) is int and type(row['caret_after']) is int
             and row['caret_before'] == row['caret_after'] == 0xffffffff
             and row['set_succeeded'] is True and row['focus_preserved'] is True,
             'strict before/after caret getters', member=member)
        note(row['pid'] == scene['before']['process_pid'] and row['target_hwnd'] == scene['before']['target_hwnd'],
             'capture target/PID binding', member=member)
        note(row['phase'] == ('static_after_redraw' if name in repainted else 'live_without_redraw'),
             'actual static/live capture phase', member=member)
        if name in stable: note(scene['before'] == scene['after'], 'stable terminal complete scene', member=member)
        for side in ('before', 'after'):
            value = scene[side]
            note(type(value['caret_interval']) is int and value['caret_interval'] == 0xffffffff,
                 'scene caret getter', member=member, side=side)
            note(value['process_pid'] == scene['before']['process_pid'] and value['target_hwnd'] == scene['before']['target_hwnd'],
                 'scene same owned PID/target', member=member, side=side)
            windows = value['visible_windows']
            targets = [w for w in windows if w['hwnd'] == value['target_hwnd']]
            note(len(targets) == 1 and all(w['pid'] == value['process_pid'] and w['thread'] > 0 for w in windows)
                 and len({w['hwnd'] for w in windows}) == len(windows), 'scene visible owned target inventory', member=member, side=side)
            if reference.get(side) is not None and len(targets) == 1:
                note(targets[0]['rect'] == reference[side]['window']['rect']
                     and targets[0]['class'] == reference[side]['window']['class'], 'scene/control target binding', member=member, side=side)
    pids = sorted({s[side]['process_pid'] for s in scenes.values() for side in ('before', 'after')})
    return {'report': {'member': folder+'/report.json', **READ_MEMBERS[folder+'/report.json']},
        'states': len(report['states']), 'strict_samples': sum(len(r['samples']) for r in report['states'].values()),
        'readiness_traces': len(readiness), 'readiness_samples': sum(len(r) for r in readiness.values()),
        'actual_raw_files': len(actual_raw_names), 'referenced_raw_files': len(references), 'observed_process_pids': pids,
        'status': report.get('status'), 'exit_code': report.get('exit_code'),
        'profile_restored': report.get('profile_restored'), 'default_directory_restored': report.get('default_directory_restored'),
        'error': report.get('error'), 'fixed_refresh_verification': report.get('fixed_refresh_verification'),
        'boundary': 'Data-only raw/capture joins; no product semantic/output qualification replay.'}


def fixed_operation_facts(archive, inventory, folder, report):
    links = report['fixed_refresh']['operations']
    require(len(links) == 2, 'two retained fixed F5 operations')
    operations = []
    for index, link in enumerate(links, 1):
        relative = f'fixed-refresh/open-{index}.json'
        require(set(link) == {'index', 'path', 'identity'} and link['index'] == index and link['path'] == relative,
                'fixed operation exact report link')
        raw = read_member(archive, inventory, folder+'/'+relative, cap=4*1024**2, retain_file=True)
        require(digest(raw) == link['identity'], 'literal fixed F5 sidecar SHA')
        record = parse(raw)
        calls = record.get('input_api_calls', [])
        note(record['index'] == index and record['context']['process'] == report['process']
             and record['context']['exe'] == report['exe'], 'fixed F5 process/exe join', folder=folder, index=index)
        operations.append({'index': index, 'member': folder+'/'+relative, **digest(raw),
            'status': record.get('status'), 'errors': record.get('errors'),
            'normal_calls': sum(c.get('called') is True and c.get('cleanup_only') is False for c in calls),
            'inserted_events': record.get('input', {}).get('inserted_events'),
            'input_api_calls': calls, 'cleanup_keyup': record.get('cleanup_keyup'),
            'readiness': record.get('readiness'), 'context': record.get('context'),
            'completed_action_monotonic': record.get('completed_action_monotonic')})
    return operations


def retain_all_text(archive, inventory):
    retained = []
    for name, row in inventory.items():
        if row['directory'] or not name.endswith(('.json', '.jsonl', '.log', '.utf8')): continue
        require(row['bytes'] <= MEMBER_LIMIT, 'bounded retained text file')
        read_member(archive, inventory, name, cap=MEMBER_LIMIT, retain_file=True)
        retained.append({'member': name, 'bytes': row['bytes'], 'sha256': row['sha256']})
    save('complete/retained-text-inventory.json', retained)
    return retained


def primary_matrix(archive, inventory, phases, build):
    modes = [m for values in phases.values() for m in values]
    require(len(modes) == 18 and len(set(modes)) == 18, 'exact current eighteen primary modes')
    rows, reports, declared_dynamic = [], [], []
    counts = {'scenarios': 0, 'retained_state_pairs': 0, 'mandatory_state_pairs': 0,
              'static_RGB_pairs': 0, 'dynamic_composite_pairs': 0, 'cold_descriptive_pairs': 0}
    property_rows = []
    for mode in modes:
        left = load_json(archive, inventory, 'original/'+mode+'/report.json')
        right = load_json(archive, inventory, 'native/'+mode+'/report.json')
        require(set(left['states']) == set(right['states']), 'same recorded state names: '+mode)
        for role, report in zip(ROLES, (left, right)):
            require(report['schema'] == SCHEMA and report['scope'] == SCOPE and report['mode'] == mode
                    and report['exe'] == build[role]['exe'], 'actual primary report source/EXE')
            reports.append(report_capture_facts(archive, inventory, role+'/'+mode, report))
        for key in ('exit_code', 'inputs', 'actual_dpi_required', 'profile_before', 'profile_after', 'outputs',
                    'database_before', 'database_after', 'application_results'):
            property_rows.append({'mode': mode, 'property': key, 'equal': left[key] == right[key],
                'left_report': 'original/'+mode+'/report.json', 'right_report': 'native/'+mode+'/report.json'})
        for name, first in left['states'].items():
            second = right['states'][name]
            cold = mode in ('shell-cold', 'shell-preparation') and is_shell_dialog(first['state']) and is_shell_dialog(second['state'])
            dynamic = (mode, name) in EXPECTED_DYNAMIC
            require(not cold or not dynamic, 'cold/dynamic disjoint')
            category = 'COLD_SHELL_DESCRIPTIVE' if cold else ('DECLARED_DYNAMIC_COMPOSITE_DESCRIPTIVE_RGB' if dynamic else 'EXISTING_STATIC_PRIMARY_RGB')
            value = pair(archive, inventory, ('original/'+mode, name, True), ('native/'+mode, name, False),
                         category, {'mode': mode, 'state': name})
            rows.append(value)
            counts['retained_state_pairs'] += 1
            if cold: counts['cold_descriptive_pairs'] += 1
            else:
                counts['mandatory_state_pairs'] += 1
                counts['dynamic_composite_pairs' if dynamic else 'static_RGB_pairs'] += 1
            if dynamic:
                declared_dynamic.append((mode, name))
                background = {}
                for role, report in zip(ROLES, (left, right)):
                    record = report['batch_composite_backgrounds'][name]
                    directory = 'batch-drop' if mode == 'batch-drop-complete' else 'batch'
                    raw = read_member(archive, inventory, role+'/'+mode+'/'+directory+'/final.utf8', retain_file=True)
                    value_key = 'batch_drop' if directory == 'batch-drop' else 'batch'
                    require(digest(raw) == report[value_key]['final_log'], 'actual dynamic final UTF8 identity')
                    background[role] = {'complete_owner_snapshots': record, 'final_log': {
                        'member': role+'/'+mode+'/'+directory+'/final.utf8', **digest(raw)}}
                save('complete/dynamic-'+mode+'-'+name+'.json', {'pair': value, 'retained_backgrounds': background,
                    'cross_process_foreground_pixel_parity_claimed': False,
                    'cross_process_whole_RGB_parity_claimed': False,
                    'semantic_output_validation_not_reexecuted': True})
        counts['scenarios'] += 1
    require(counts == {'scenarios': 18, 'retained_state_pairs': 288, 'mandatory_state_pairs': 272,
        'static_RGB_pairs': 268, 'dynamic_composite_pairs': 4, 'cold_descriptive_pairs': 16}, 'exact retained source classification counts')
    require(set(declared_dynamic) == set(EXPECTED_DYNAMIC), 'exact four declared dynamic composites')
    same_input = []
    for role in ROLES:
        left = load_json(archive, inventory, role+'/shell-control-a/report.json')
        right = load_json(archive, inventory, role+'/shell-control-b/report.json')
        for name, record in left['states'].items():
            if not is_shell_dialog(record['state']): continue
            same_input.append(pair(archive, inventory, (role+'/shell-control-a', name, role=='original'),
                (role+'/shell-control-b', name, role=='original'), 'EXISTING_STARTUP_SAME_ROLE_AA_OR_BB', {'role': role, 'state': name}))
    require(len(same_input) == 16, 'eight original A/A and eight native B/B startup pairs')
    value = {'counts': counts, 'pairs': rows, 'startup_same_input_pairs': same_input,
             'literal_report_property_pairs': property_rows, 'primary_reports': reports,
             'classification_source': 'literal current P44.compare cold rule and P7BatchComposite.EXPECTED_PAIRS',
             'qualification_replay': False, 'producer_outcome_unchanged': True}
    save('complete/primary-matrix.json', value)
    return value


def preparation_matrix(archive, inventory, phases, build):
    modes = source_node('tests/P7ShellEnvironment.py', 'MODES')
    require(len(modes) == 12, 'twelve prepared later modes')
    contexts = []
    for mode in modes:
        for role in ROLES: contexts.append((role+'/'+mode+'/shell-preparation', role, mode, 'LATER_ROLE'))
    for mode in ('shell-control-a', 'shell-control-b'):
        for role in ROLES: contexts.append((role+'/'+mode+'/shell-preparation', role, mode, 'STARTUP_HOT'))
    schedule = {phase: tuple(m for m in values if m in modes) for phase, values in phases.items() if any(m in modes for m in values)}
    require(len(schedule) == 7, 'seven fixed prefix phases')
    for phase in schedule: contexts.append(('shell-environment/prefixes/'+phase, 'original', phase, 'ORIGINAL_PREFIX'))
    facts, operations = [], []
    for folder, role, mode, kind in contexts:
        report = load_json(archive, inventory, folder+'/report.json')
        require(report['schema'] == SCHEMA and report['scope'] == SCOPE and report['exe'] == build[role]['exe'], 'preparation source/ordinary PE')
        require(set(report['states']) == set(PREPARATION_STATES), 'four original preparation states')
        require(set(report['common_dialog_readiness']) == {'open-1-initial-before-fixed-F5', 'open-1-initial',
                'open-2-initial-before-fixed-F5', 'open-2-initial'}, 'four actual fixed preparation readiness traces')
        data = report_capture_facts(archive, inventory, folder, report)
        data.update(folder=folder, role=role, mode_or_phase=mode, kind=kind,
                    process=report.get('process'), actions=report.get('actions'))
        for name in PREPARATION_STATES: state_data(archive, inventory, folder, report, name)
        actual = fixed_operation_facts(archive, inventory, folder, report)
        operations.extend({'folder': folder, **row} for row in actual)
        facts.append(data)
    require(len(contexts) == 35 and len(operations) == 70, 'fixed actual context/operation count')
    pairs = []
    for mode in modes:
        for name in ('frame-before', 'open-2-initial', 'frame-after'):
            pairs.append(pair(archive, inventory, ('original/'+mode+'/shell-preparation', name, True),
                ('native/'+mode+'/shell-preparation', name, False), 'EXISTING_STRICT_PREPARATION_AB', {'mode': mode, 'state': name}))
    for folder, role, mode, kind in contexts:
        if kind != 'ORIGINAL_PREFIX':
            pairs.append(pair(archive, inventory, (folder, 'open-1-initial', role=='original'),
                (folder, 'open-2-initial', role=='original'), 'EXISTING_STRICT_INTRA_PROCESS_OPEN', {'folder': folder}, raw_controls=True))
        pairs.append(pair(archive, inventory, (folder, 'frame-before', role=='original'),
            (folder, 'frame-after', role=='original'), 'EXISTING_STRICT_PREPARATION_FRAME_RETURN', {'folder': folder}, raw_controls=True))
    hot = [(role+'/'+mode+'/shell-preparation', role) for mode in ('shell-control-a', 'shell-control-b') for role in ROLES]
    for (a, ar), (b, br) in itertools.combinations(hot, 2):
        pairs.append(pair(archive, inventory, (a, 'open-2-initial', ar=='original'), (b, 'open-2-initial', br=='original'),
                          'EXISTING_STRICT_STARTUP_SECOND_OPEN', {'left': a, 'right': b}))
    for phase, phase_modes in schedule.items():
        prefix = 'shell-environment/prefixes/'+phase
        for mode in phase_modes:
            for role in ROLES:
                for name in PREPARATION_STATES:
                    pairs.append(pair(archive, inventory, (prefix, name, True), (role+'/'+mode+'/shell-preparation', name, role=='original'),
                        'COLD_PREFIX_TO_QUALIFIED_DESCRIPTIVE_ONLY', {'phase': phase, 'mode': mode, 'role': role, 'state': name}))
    counts = {name: sum(r['classification'] == name for r in pairs) for name in sorted({r['classification'] for r in pairs})}
    require(counts == {'EXISTING_STRICT_PREPARATION_AB': 36, 'EXISTING_STRICT_INTRA_PROCESS_OPEN': 28,
        'EXISTING_STRICT_PREPARATION_FRAME_RETURN': 35, 'EXISTING_STRICT_STARTUP_SECOND_OPEN': 6,
        'COLD_PREFIX_TO_QUALIFIED_DESCRIPTIVE_ONLY': 96}, 'complete fixed preparation comparison membership')
    value = {'contexts': facts, 'operations': operations, 'pairs': pairs, 'pair_counts': counts,
        'actual_counts': {'contexts': len(contexts), 'fixed_F5_receipts': len(operations),
            'actual_normal_SendInput_calls': sum(r['normal_calls'] for r in operations),
            'actual_inserted_events': sum(r['inserted_events'] or 0 for r in operations),
            'readiness_traces': sum(r['readiness_traces'] for r in facts),
            'strict_preparation_samples': sum(r['strict_samples'] for r in facts),
            'readiness_samples': sum(r['readiness_samples'] for r in facts)},
        'cold_prefixes_are_not_AA_controls': True, 'qualification_replay': False}
    save('complete/preparation-matrix.json', value)
    return value


def cleanup_and_registry_facts(archive, inventory, phases, primary, preparation):
    owner = load_json(archive, inventory, 'shell-environment/owner.json')
    seed = load_json(archive, inventory, 'shell-environment/startup/seed.json')
    admission = load_json(archive, inventory, 'shell-environment/startup/admission.json')
    views = source_node('tests/P7ShellEnvironment.py', 'VIEWS')
    common = source_node('tests/P7ShellEnvironment.py', 'COMMON')
    rows = []
    for mode in ('shell-control-a', 'shell-control-b'):
        for role in ROLES:
            folder = 'shell-environment/startup/roles/'+role+'/'+mode
            record = load_json(archive, inventory, folder+'/role.json')
            packets = {stage: load_json(archive, inventory, folder+'/'+stage+'.json')
                       for stage in ('before', 'start', 'post-preparation', 'after-app', 'restored')}
            rows.append({'mode': mode, 'role': role, 'folder': folder, 'record': record,
                'start_trees_equal_seed': packets['start']['trees'] == seed['packet']['trees'],
                'start_COMMON_equal_seed': packets['start']['trees'][common] == seed['packet']['trees'][common],
                'packets': packets})
    matrices = {}
    for stage in ('post-preparation', 'after-app'):
        matrix = []
        for a, b in itertools.combinations(rows, 2):
            left = {n: a['packets'][stage]['trees'][n] for n in views}
            right = {n: b['packets'][stage]['trees'][n] for n in views}
            matrix.append({'left': [a['mode'], a['role']], 'right': [b['mode'], b['role']],
                'full_views_equal': left == right, 'MRU_bytes_not_sorted_or_ignored': True,
                'left_packet': a['folder']+'/'+stage+'.json', 'right_packet': b['folder']+'/'+stage+'.json'})
        require(len(matrix) == 6, 'all six startup view-output pairs')
        matrices[stage] = matrix
    environments = {phase: load_json(archive, inventory, 'environment-'+phase+'.json') for phase in phases}
    desktops = {}
    for phase in phases:
        name = 'desktop-'+phase+'.jsonl'
        raw = read_member(archive, inventory, name, retain_file=True)
        parsed = [parse(line) for line in raw.splitlines()]
        desktops[phase] = {'identity': digest(raw), 'records': parsed}
    caret_names = [n for n in inventory if n.startswith('caret-environment/') and n.endswith('.json')]
    caret = {n: load_json(archive, inventory, n) for n in caret_names}
    primary_starts = sum(len(row['observed_process_pids']) for row in primary['primary_reports'])
    prefix_starts = sum(row['kind'] == 'ORIGINAL_PREFIX' and bool(row['process']) for row in preparation['contexts'])
    value = {'shell_owner': owner, 'startup_admission': admission,
        'startup_seed': {'member': 'shell-environment/startup/seed.json', **READ_MEMBERS['shell-environment/startup/seed.json']},
        'startup_hot_rows': [{'mode': r['mode'], 'role': r['role'], 'record': r['record'],
                             'start_trees_equal_seed': r['start_trees_equal_seed'],
                             'start_COMMON_equal_seed': r['start_COMMON_equal_seed']} for r in rows],
        'startup_full_views_matrices': matrices, 'environment': environments, 'desktop_receipts': desktops,
        'caret_owner_records': caret,
        'observed_process_count': {'primary_per_report_PID_sets': primary_starts, 'separate_original_prefix_records': prefix_starts,
            'sum': primary_starts + prefix_starts,
            'boundary': 'Sum of distinct actual scene PIDs within each original report plus separately held prefix records; not an independent global process-lifetime replay.'},
        'qualification_replay': False, 'all_full_raw_registry_packets_retained': True}
    save('complete/cleanup-and-registry.json', value)
    return value


def compact_pair(row):
    return {'label': row['label'], 'classification': row['classification'], 'controls_equal': row['controls_equal'],
            'pixels': row['pixels'], 'left': {'report': row['left']['report'], 'state': row['left']['state'],
                'raw': row['left']['raw'], 'png': row['left']['png']},
            'right': {'report': row['right']['report'], 'state': row['right']['state'],
                'raw': row['right']['raw'], 'png': row['right']['png']}}


def analyse_complete(archive, inventory, sources):
    build = bind_build(archive, inventory, sources)
    text_files = retain_all_text(archive, inventory)
    phases = source_node('tests/P7OrdinaryProductUi.py', 'FINAL_PHASES')
    primary = primary_matrix(archive, inventory, phases, build)
    preparation = preparation_matrix(archive, inventory, phases, build)
    cleanup = cleanup_and_registry_facts(archive, inventory, phases, primary, preparation)
    comparison = None
    if 'comparison.json' in inventory:
        comparison = load_json(archive, inventory, 'comparison.json')
    result = {'schema': 1, 'status': 'SCOPED_RETAINED_UI_DATA_ANALYSIS', 'architecture': ARCH,
        'producer_source': SOURCE, 'producer_run': RUN, 'producer_job': PIN['job'],
        'producer_job_conclusion': PIN['conclusion'], 'producer_comparison_present': comparison is not None,
        'producer_comparison_status': None if comparison is None else comparison.get('status'),
        'producer_comparison_identity': READ_MEMBERS.get('comparison.json'),
        'whole_zip': {'bytes': PIN['zip_bytes'], 'sha256': PIN['zip_sha256']},
        'all_member_crc_and_sha256_checked': True, 'member_count': len(inventory),
        'expanded_bytes': sum(r['bytes'] for r in inventory.values()), 'retained_text_files': len(text_files),
        'primary_counts': primary['counts'], 'preparation_counts': preparation['actual_counts'],
        'preparation_pair_counts': preparation['pair_counts'], 'process_counts': cleanup['observed_process_count'],
        'startup_full_views_matrices': cleanup['startup_full_views_matrices'],
        'validation_errors': VALIDATION_ERRORS, 'product_executions': 0, 'qualification_replays': 0,
        'release_ready': False, 'original_failure_reclassified': False,
        'boundary': 'Literal raw/control comparisons and retained lifecycle facts. No product semantics, output validators, full resource replay, or independent qualification PASS is claimed.'}
    save('complete/analysis.json', result)
    packet('seventh_ui_analysis_summary', ARCH, result)
    packet('seventh_ui_primary_matrix', ARCH, [compact_pair(r) for r in primary['pairs']])
    packet('seventh_ui_preparation_matrix', ARCH, [compact_pair(r) for r in preparation['pairs']])
    packet('seventh_ui_startup_same_input', ARCH, [compact_pair(r) for r in primary['startup_same_input_pairs']])
    # Semantic observation errors do not hide matrix/PNG evidence, but reader exits nonzero.
    require(not VALIDATION_ERRORS, 'retained observation validation errors; full data already retained')
    return result
def package_output():
    files, total = {}, 0
    for prefix in ('initial', 'complete', 'retained'):
        folder = OUT / prefix
        if not folder.exists(): continue
        for path in sorted(folder.rglob('*')):
            require(not path.is_symlink(), 'package symlink forbidden')
            if not path.is_file(): continue
            name = safe_name(path.relative_to(OUT).as_posix())
            require(path.resolve().is_relative_to(OUT), 'package containment')
            value = hash_file(path); total += value['bytes']
            require(total <= SELECTED_LIMIT and len(files) < ENTRY_LIMIT, 'small handoff expanded/count bound')
            files[name] = value
    handoff = OUT / ('handoff-' + STAGE); handoff.mkdir(exist_ok=False)
    name = 'seventh-ui-' + ARCH + '-' + STAGE + '.zip'
    package = handoff / name
    with zipfile.ZipFile(package, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=9, allowZip64=False) as archive:
        for member in files: archive.write(OUT/member, arcname=member)
    require(package.stat().st_size <= PACKAGE_LIMIT, 'bounded compressed handoff')
    with zipfile.ZipFile(package) as archive:
        require(archive.namelist() == list(files), 'exact package complete member list')
        for member, expected in files.items():
            sha, size = hashlib.sha256(), 0
            with archive.open(member) as stream:
                for chunk in iter(lambda: stream.read(1024**2), b''):
                    sha.update(chunk); size += len(chunk)
            require({'bytes': size, 'sha256': sha.hexdigest()} == expected, 'packaged literal CRC/SHA readback')
    value = {'schema': 1, 'stage': STAGE, 'architecture': ARCH, 'package': {'file': name, **hash_file(package)},
        'members': files, 'member_count': len(files), 'expanded_bytes': total,
        'original_large_ZIP_excluded': True,
        'original_large_ZIP_retained_by_producer_artifact': PIN['artifact'],
        'image_cropping': False, 'image_reencoding': False, 'pixel_masks': False,
        'product_executions': 0, 'qualification_replays': 0, 'release_ready': False,
        'producer_job_conclusion_unchanged': PIN['conclusion'],
        'stage_succeeded': not (OUT/STAGE/'failure.json').exists()}
    save('handoff-' + STAGE + '/package-manifest.json', value)
    emit('small_evidence_package', architecture=ARCH, stage=STAGE, package=value['package'],
         expanded_bytes=total, member_count=len(files), original_large_ZIP_excluded=True,
         stage_succeeded=value['stage_succeeded'], release_ready=False)


def inspect():
    import PIL
    require(PIL.__version__ == PILLOW_VERSION, 'fixed read-only PNG decoder')
    sources = verify_source()
    try:
        verify_api()
        archive_path = OUT/ARCH/'original-artifact.zip'
        expected = {'bytes': PIN['zip_bytes'], 'sha256': PIN['zip_sha256']}
        if STAGE == 'initial':
            (OUT/ARCH).mkdir()
            actual = download(ARCH, PIN)
        else:
            require((OUT/'initial/result.json').is_file() and not (OUT/'initial/failure.json').exists(), 'initial integrity stage completed')
            old = parse((OUT/'initial/result.json').read_bytes())
            require(old['source'] == SOURCE and old['architecture'] == ARCH and old['archive'] == expected,
                    'same pinned archive across separate read-only stages')
            actual = hash_file(archive_path)
        require(actual == expected, 'whole ZIP exact bytes before selected reads')
        with zipfile.ZipFile(archive_path) as archive:
            inventory = central_inventory(archive)
            if STAGE == 'initial':
                bind_build(archive, inventory, sources)
                first_pair(archive, inventory)
                save('initial/result.json', {'source': SOURCE, 'architecture': ARCH, 'archive': actual,
                    'safe_central_entries': len(inventory), 'selected_CRC_checked': dict(READ_MEMBERS),
                    'all_member_CRC_checked': False, 'producer_status_unchanged': PIN['conclusion']})
            else:
                stream_all(archive, inventory)
                analyse_complete(archive, inventory, sources)
    finally:
        source_after(sources)


def timeout(signum, frame):
    raise TimeoutError('fixed 900-second read-only stage deadline')


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    parser = argparse.ArgumentParser()
    parser.add_argument('--arch', choices=tuple(PINS), required=True)
    parser.add_argument('--stage', choices=('initial', 'complete'), required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    ARCH, STAGE, PIN, OUT = args.arch, args.stage, PINS[args.arch], args.out.resolve()
    require(sys.platform.startswith('linux') and OUT != ROOT and not OUT.is_symlink(), 'Linux read-only evidence output')
    if STAGE == 'initial': require(not OUT.exists(), 'fresh initial output'); OUT.mkdir(parents=True)
    else: require(OUT.is_dir() and not (OUT/'complete').exists(), 'single completion stage')
    sys.addaudithook(no_execution)
    signal.signal(signal.SIGALRM, timeout); signal.alarm(900)
    result_code = 0
    try:
        inspect()
    except BaseException:
        result_code = 1
        failure = {'status': 'FAIL_READ_ONLY_EVIDENCE_STAGE', 'architecture': ARCH, 'stage': STAGE,
            'producer_outcome_unchanged': PIN['conclusion'], 'release_ready': False,
            'error': traceback.format_exc(), 'retained_validation_errors': VALIDATION_ERRORS}
        save(STAGE+'/failure.json', failure)
        emit('inspection_failure', **failure)
    finally:
        save(STAGE+'/selected-members-read.json', READ_MEMBERS)
        try:
            package_output()
        except BaseException:
            result_code = 1
            failure = {'status': 'FAIL_SMALL_EVIDENCE_PACKAGE', 'architecture': ARCH, 'stage': STAGE,
                       'error': traceback.format_exc(), 'producer_outcome_unchanged': PIN['conclusion'], 'release_ready': False}
            save(STAGE+'/package-failure.json', failure)
            print(json.dumps(failure, ensure_ascii=True), flush=True)
        signal.alarm(0)
    raise SystemExit(result_code)
