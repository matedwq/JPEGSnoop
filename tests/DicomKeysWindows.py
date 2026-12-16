"""Fixed, scoped target-platform evaluation of the proposed DICOM key table.

The production branch and historical gates are never modified. A/B timing
uses the byte-identical 940 caller, actual MSVC IPO archives, and fixed 200x36
observations. Query adapters are separate, untimed binaries. No result here
is final qualification or automatic adoption.
"""
import argparse
import ast
import base64
import hashlib
import importlib.util
import io
import json
import math
import ntpath
import os
from pathlib import Path
import platform
import re
import shutil
import statistics
import struct
import subprocess
import sys
import tarfile
import time
import traceback
from types import SimpleNamespace
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SUPPORT = ROOT / 'tests/dicom_keys'
BASE = '94077311ba485d235407f681093cbe6f2c3679c4'
TREE = 'eddefe7c833a24730cadf940bc1eb373d1c6f21b'
BRANCH = 'R5_Dicom_Keys_Target_Evaluation'
H_RUN = 49722133918
H_PIN = 'a3b71686340c479512bf4e1a47ba5fc873fcc6d7'
ROLES = ('A', 'B')
DRIVER = 'tests/DicomTableParity.py'
TIMING = 'tests/NativeApplicationTiming.py'
CALLER = 'tests/NativeR5TablesCli.cpp'
PRODUCTION = tuple('source/native_forensic/' + name for name in
                   ('DicomDecoder.cpp', 'DicomDecoder.h', 'DicomTags.cpp'))
QUERY_SOURCE = 'tests/DicomKeysQuery.cpp'
WIRE_SHA = '000e8ebace93d54a759c42aa82c5737f79d773129e22ed798c1825f44489934c'
CHECKSUM = 100 * 3730 * 3729 // 2
REPEATS = 200
BLOCKS = 8
PROCESS_TIMEOUT = 10
PHASE_TIMEOUT = 1800


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def identity(path):
    path = Path(path)
    value = path.read_bytes()
    return {'bytes': len(value), 'sha256': sha_bytes(value)}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def blob(data):
    return {'bytes': len(data), 'sha256': sha_bytes(data),
            'base64': base64.b64encode(data).decode('ascii')}


def unblob(row):
    data = base64.b64decode(row['base64'], validate=True)
    assert row == blob(data), 'Raw byte identity mismatch'
    return data


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args])


def tracked_snapshot():
    names = git('ls-files', '-z').decode('utf-8').split('\0')
    return {name: identity(ROOT / name) for name in names if name}


def freeze():
    manifest = read(SUPPORT / 'freeze.json')
    assert manifest['base_commit'] == BASE and manifest['base_tree'] == TREE
    assert git('rev-parse', BASE + '^{tree}').decode().strip() == TREE
    for relative, expected in manifest['files'].items():
        assert identity(ROOT / relative) == expected, ('Support drift', relative)
    allowed = set(manifest['added_files'])
    assert allowed == {name for name in manifest['files'] if name not in manifest['baseline_files']} | {'tests/dicom_keys/freeze.json'}
    for line in git('diff', '--name-status', BASE).decode('utf-8').splitlines():
        kind, path = line.split('\t')
        assert kind == 'A' and path in allowed, ('Unexpected evaluation-branch change', line)
    plan = read(SUPPORT / 'plan.json')
    assert plan['balanced']['complete_processes_per_observation'] == REPEATS == 200
    assert plan['balanced']['scored_blocks'] == BLOCKS == 8
    assert plan['balanced']['processes_per_architecture'] == 7200
    assert plan['balanced']['ratio_limit'] == plan['balanced']['control_spread_limit'] == 1.05
    assert plan['balanced']['whole_phase_timeout_seconds'] == PHASE_TIMEOUT
    assert set(plan['production_sources']) == set(PRODUCTION)
    for relative, roles in plan['production_sources'].items():
        original = git('show', BASE + ':' + relative)
        assert {'bytes': len(original), 'sha256': sha_bytes(original)} == roles['A']
    return manifest, plan


def ci_binding(architecture, require_windows=True):
    if require_windows:
        assert os.name == 'nt', 'Native Windows execution only'
    assert os.environ.get('GITHUB_ACTIONS') == 'true'
    assert os.environ.get('GITHUB_REPOSITORY') == 'matedwq/JPEGSnoop'
    assert os.environ.get('GITHUB_RUN_ATTEMPT') == '1', 'No retry belongs to this experiment'
    assert os.environ.get('GITHUB_REF_NAME') == BRANCH
    commit = git('rev-parse', 'HEAD').decode().strip()
    assert commit == os.environ['GITHUB_SHA']
    assert architecture in ('x64', 'ARM64')
    return {'repository': 'matedwq/JPEGSnoop', 'controller_commit': commit,
            'controller_tree': git('rev-parse', 'HEAD^{tree}').decode().strip(),
            'run_id': int(os.environ['GITHUB_RUN_ID']), 'run_attempt': 1,
            'branch': BRANCH, 'architecture': architecture}


def load_private(path, name):
    specification = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def extract_functions(relative, wanted, namespace):
    source = git('show', BASE + ':' + relative).decode('utf-8')
    nodes = [node for node in ast.parse(source).body
             if isinstance(node, ast.FunctionDef) and node.name in wanted]
    assert {node.name for node in nodes} == set(wanted)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), relative, 'exec'), namespace)
    return namespace


def timing_functions():
    return extract_functions(TIMING, ('plan', 'analyze'),
        {'ROLES': ('reference', 'candidate'), 'BLOCKS': 8, 'statistics': statistics, 'math': math})


def original_commands(reference, candidate, report):
    reference, candidate, report = Path(reference).resolve(), Path(candidate).resolve(), Path(report).resolve()
    folder = report.parent
    result = [([str(reference), '--dicom-tables', str(folder / 'dicom-reference.bin')], 'wire-H'),
              ([str(candidate), '--dicom-tables', str(folder / 'dicom-candidate.bin')], 'wire-B'),
              ([str(candidate), '--dicom-missing', 'unused'], 'missing-B')]
    roles = {'reference': reference, 'candidate': candidate}
    for block in range(7):
        for role in ('reference', 'candidate') if block % 2 == 0 else ('candidate', 'reference'):
            destination = folder / f'time-{role}-{block}.txt'
            result.append(([str(roles[role]), '--dicom-time', str(destination)], f'time-{role}-{block}'))
    assert len(result) == 17
    return result


def forwarder(real_run, expected, append):
    position = 0

    def run(*args, **kwargs):
        nonlocal position
        assert position < len(expected), 'Unexpected original invocation'
        command, label = expected[position]
        assert args == (command,) and kwargs == {'capture_output': True, 'timeout': 180}, (args, kwargs)
        started = time.perf_counter()
        row = {'index': position, 'label': label, 'command': command,
               'timeout_seconds': 180, 'status': 'RUNNING'}
        position += 1
        try:
            completed = real_run(*args, **kwargs)
            row.update(status='COMPLETED', returncode=completed.returncode,
                       stdout=blob(completed.stdout), stderr=blob(completed.stderr))
            destination = Path(command[2])
            row['output'] = blob(destination.read_bytes()) if destination.is_file() else None
            return completed
        except BaseException as error:
            row.update(status='ERROR', exception_type=type(error).__name__, error=repr(error),
                       stdout=blob(getattr(error, 'stdout', None) or b''),
                       stderr=blob(getattr(error, 'stderr', None) or b''))
            destination = Path(command[2])
            row['output'] = blob(destination.read_bytes()) if destination.is_file() else None
            raise
        finally:
            row['outer_seconds'] = time.perf_counter() - started
            append(row)

    return run


def observe_original_main():
    # sys.argv already has exactly the unmodified historical command-line shape.
    # No sys.argv or global stdlib replacement is used.
    spec_path = Path(os.environ['JPEGSNOOP_DICOM_ORIGINAL_SPEC']).resolve()
    spec = read(spec_path)
    expected_args = ['--reference', spec['reference'], '--candidate', spec['candidate'], '--report', spec['report']]
    assert sys.argv[1:] == expected_args
    source = Path(spec['driver'])
    assert identity(source) == spec['driver_identity']
    for key in ('reference', 'candidate'):
        assert identity(Path(spec[key])) == spec[key + '_identity']
    module = load_private(source, 'jpegsnoop_dicom_original_private')
    real_run = subprocess.run
    assert module.subprocess is subprocess
    expected = original_commands(spec['reference'], spec['candidate'], spec['report'])
    output = Path(spec['report']).parent
    rows = []
    observer = {'status': 'RUNNING', 'spec_identity': identity(spec_path), 'calls': 0}
    with (output / 'original-processes.jsonl').open('x', encoding='utf-8') as stream:
        def append(row):
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
            stream.flush()
            rows.append(row)
        module.subprocess = SimpleNamespace(run=forwarder(real_run, expected, append))
        try:
            result = module.main()
            assert result is None
            observer['status'] = 'ORIGINAL_RETURNED_NORMALLY'
        except BaseException as error:
            observer.update(status='ORIGINAL_RAISED', exception_type=type(error).__name__,
                            error=repr(error))
            if isinstance(error, SystemExit):
                observer['system_exit_code'] = error.code
            raise
        finally:
            observer['calls'] = len(rows)
            observer['global_subprocess_run_unchanged'] = subprocess.run is real_run
            observer['driver_after'] = identity(source)
            observer['raw'] = identity(output / 'original-processes.jsonl')
            save(output / 'observer.json', observer)
            assert subprocess.run is real_run
            assert identity(source) == spec['driver_identity']


def invoke(command, directory, log, timeout, env=None, allow_failure=False):
    directory.mkdir(parents=True, exist_ok=True)
    log.mkdir(parents=True, exist_ok=False)
    args = list(map(str, command))
    row = {'command': args, 'cwd': str(directory), 'timeout_seconds': timeout, 'status': 'RUNNING'}
    start = time.perf_counter()
    try:
        with (log / 'stdout.bin').open('wb') as stdout, (log / 'stderr.bin').open('wb') as stderr:
            cp = subprocess.run(args, cwd=directory, stdout=stdout, stderr=stderr,
                                timeout=timeout, env=env, check=False)
        row.update(status='COMPLETED', returncode=cp.returncode)
    except BaseException as error:
        row.update(status='ERROR', error=repr(error))
        raise
    finally:
        row['outer_seconds'] = time.perf_counter() - start
        row['stdout'] = identity(log / 'stdout.bin')
        row['stderr'] = identity(log / 'stderr.bin')
        save(log / 'invocation.json', row)
    if not allow_failure:
        assert cp.returncode == 0, (args, cp.returncode, log)
    return cp.returncode


def pe(path):
    data = Path(path).read_bytes()
    assert data[:2] == b'MZ'
    offset, = struct.unpack_from('<I', data, 0x3c)
    assert data[offset:offset + 4] == b'PE\0\0'
    machine, count = struct.unpack_from('<HH', data, offset + 4)
    optional_size, = struct.unpack_from('<H', data, offset + 20)
    assert machine in (0x8664, 0xaa64) and count < 128
    start = offset + 24 + optional_size
    sections = []
    for index in range(count):
        pos = start + index * 40
        name = data[pos:pos + 8].rstrip(b'\0').decode('ascii')
        virtual_size, rva, size, raw = struct.unpack_from('<IIII', data, pos + 8)
        characteristics, = struct.unpack_from('<I', data, pos + 36)
        assert raw + size <= len(data)
        sections.append({'name': name, 'virtual_size': virtual_size, 'rva': rva,
                         'raw_bytes': size, 'raw_offset': raw, 'characteristics': characteristics})
    return {'architecture': 'x64' if machine == 0x8664 else 'ARM64', 'file': identity(path), 'sections': sections}


def readonly_keys(path, architecture, candidate):
    info = pe(path)
    assert info['architecture'] == architecture
    rows = read(SUPPORT / 'expected-queries.json')
    keys = sorted((row[0] << 16) | row[1] for row in rows if row[2])
    assert len(keys) == len(set(keys)) == 3730
    packed = b''.join(struct.pack('<I', key) for key in keys)
    assert len(packed) == 14920
    data = Path(path).read_bytes()
    found = []
    for section in info['sections']:
        start, size = section['raw_offset'], section['raw_bytes']
        value = data[start:start + size]
        cursor = value.find(packed)
        while cursor >= 0:
            assert section['characteristics'] & 0x40000000 and not section['characteristics'] & 0x80000000
            found.append({'section': section['name'], 'file_offset': start + cursor,
                          'rva': section['rva'] + cursor, 'bytes': len(packed), 'sha256': sha_bytes(packed)})
            cursor = value.find(packed, cursor + 1)
    assert len(found) == (1 if candidate else 0), ('Unexpected packed-key payload', path, found)
    info['readonly_packed_keys'] = found
    return info


def tree_inventory(directory):
    return {path.relative_to(directory).as_posix(): identity(path)
            for path in sorted(directory.rglob('*')) if path.is_file()}


def base_inventory():
    archived = git('archive', '--format=tar', BASE)
    with tarfile.open(fileobj=io.BytesIO(archived)) as tar:
        result = {}
        for member in tar.getmembers():
            assert not member.issym() and not member.islnk()
            assert not Path(member.name).is_absolute() and '..' not in Path(member.name).parts
            if member.isfile():
                data = tar.extractfile(member).read()
                result[member.name] = {'bytes': len(data), 'sha256': sha_bytes(data)}
    return archived, result


def artifact_projection(value):
    return {key: value[key] for key in ('id', 'name', 'size_in_bytes', 'digest', 'workflow_run')}


def fetch_reference(out, architecture, plan):
    folder = out / 'reference'
    folder.mkdir()
    pins = read(SUPPORT / 'reference-pins.json')
    frozen = pins['artifacts'][architecture]
    endpoint = f'repos/matedwq/JPEGSnoop/actions/artifacts/{frozen["id"]}'
    invoke(['gh', 'api', endpoint], folder, folder / 'metadata-command', 60)
    api_bytes = (folder / 'metadata-command/stdout.bin').read_bytes()
    actual = json.loads(api_bytes)
    (folder / 'artifact-api.json').write_bytes(api_bytes)
    assert not actual['expired']
    assert artifact_projection(actual) == artifact_projection(frozen)
    assert actual['workflow_run']['id'] == H_RUN
    invoke(['gh', 'api', f'repos/matedwq/JPEGSnoop/actions/runs/{H_RUN}'],
           folder, folder / 'run-metadata-command', 60)
    run_bytes = (folder / 'run-metadata-command/stdout.bin').read_bytes()
    run = json.loads(run_bytes)
    (folder / 'run-api.json').write_bytes(run_bytes)
    for key in ('id', 'head_sha', 'head_branch', 'run_attempt', 'path', 'status', 'conclusion'):
        assert run[key] == pins['run'][key]
    assert run['head_commit']['tree_id'] == pins['run']['tree_id']
    invoke(['gh', 'api', '--allow-escape-sequences', endpoint + '/zip'],
           folder, folder / 'archive-command', 300)
    archive = folder / 'archive-command/stdout.bin'
    wanted = {'bytes': actual['size_in_bytes'], 'sha256': actual['digest'].removeprefix('sha256:')}
    assert identity(archive) == wanted
    with zipfile.ZipFile(archive) as z:
        members = z.infolist()
        assert len(members) <= 100000 and sum(row.file_size for row in members) <= 2 * 1024**3
        assert max(row.file_size for row in members) <= 512 * 1024**2
        assert len({row.filename for row in members}) == len(members)
        assert z.testzip() is None
        executable = z.read('evidence/reference/LegacyForensic.exe')
        ownership = z.read('evidence/report.json')
    (folder / 'LegacyForensic.exe').write_bytes(executable)
    (folder / 'ownership.json').write_bytes(ownership)
    expected = plan['historical_reference'][architecture]
    assert identity(folder / 'LegacyForensic.exe') == expected
    admission = json.loads(ownership)['native_windows']['reference']
    assert admission['pin'] == H_PIN and admission['exe'] == expected
    assert pe(folder / 'LegacyForensic.exe')['architecture'] == architecture
    result = {'artifact': wanted, 'artifact_id': frozen['id'], 'members': len(members),
              'all_member_crcs_pass': True, 'reference_exe': expected,
              'ownership_report': identity(folder / 'ownership.json'),
              'historical_run_conclusion_preserved': run['conclusion']}
    save(folder / 'admission.json', result)
    return result


def role_source(out, role):
    return out / 'work' / role / 'source'


def timed_exe(out, role):
    return out / 'work' / role / 'build/bin/NativeR5TablesCli.exe'


def query_exe(out, role):
    return out / 'work' / role / 'query-build/bin/DicomKeysQuery.exe'


def prepare(out, architecture):
    manifest, plan = freeze()
    binding = ci_binding(architecture)
    assert out.is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve())
    assert not out.is_relative_to(ROOT), 'Private sources must be outside the controller Git tree'
    out.mkdir(parents=True, exist_ok=False)
    report = {'status': 'RUNNING', 'binding': binding, 'freeze': identity(SUPPORT / 'freeze.json'),
              'controller_before': tracked_snapshot(), 'controller_root': str(ROOT),
              'output_root': str(out), 'roles': {}, 'release_ready': False}
    save(out / 'prepare.json', report)
    try:
        archived, original = base_inventory()
        report['base_archive'] = {'bytes': len(archived), 'sha256': sha_bytes(archived)}
        report['base_source_inventory'] = original
        report['reference'] = fetch_reference(out, architecture, plan)
        for role in ROLES:
            source = role_source(out, role)
            source.mkdir(parents=True, exist_ok=False)
            with tarfile.open(fileobj=io.BytesIO(archived)) as tar:
                tar.extractall(source, filter='data')
            assert tree_inventory(source) == original
            if role == 'B':
                invoke(['git', 'apply', '--check', SUPPORT / 'production.patch'], source,
                       out / 'work/B/patch-check', 30)
                invoke(['git', 'apply', SUPPORT / 'production.patch'], source,
                       out / 'work/B/patch-apply', 30)
            current = tree_inventory(source)
            assert current.keys() == original.keys()
            assert {name for name in current if current[name] != original[name]} == (set(PRODUCTION) if role == 'B' else set())
            for relative, identities in plan['production_sources'].items():
                assert current[relative] == identities[role]
            assert current[CALLER] == original[CALLER], 'Timed caller must be entirely byte-identical'
            # The extra source is not part of the original timed caller target.
            shutil.copyfile(SUPPORT / 'NativeR5TablesCli.overlay.cpp', source / QUERY_SOURCE)
            if role == 'A':
                invoke(['pwsh', '-NoProfile', '-File', source / 'Restore_WebP.ps1', '-Platform', architecture],
                       source, out / 'work' / role / 'restore-command', 600)
                intermediate = source / '_webp_arm64'
                if intermediate.exists():
                    assert architecture == 'ARM64'
                    # Preserve the owned restoration build separately from the
                    # role source. Both roles use the exact same restored libs.
                    dependencies = out / 'dependencies'
                    dependencies.mkdir()
                    shutil.move(str(intermediate), dependencies / 'webp-arm64-build')
            else:
                for relative in report['roles']['A']['restored_dependencies']:
                    target = source / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(role_source(out, 'A') / relative, target)
            restored = tree_inventory(source)
            assert all(restored[name] == value for name, value in current.items())
            additions = {name: value for name, value in restored.items() if name not in current}
            assert additions.pop(QUERY_SOURCE) == identity(SUPPORT / 'NativeR5TablesCli.overlay.cpp')
            assert additions and all(name.startswith('third_party/libwebp/lib/') and name.endswith('.lib') for name in additions)
            save(out / 'work' / role / 'source-before.json', restored)
            report['roles'][role] = {'source_inventory': restored, 'restored_dependencies': additions,
                                     'source_before_file': identity(out / 'work' / role / 'source-before.json')}
            save(out / 'prepare.json', report)
        assert report['roles']['A']['restored_dependencies'] == report['roles']['B']['restored_dependencies']
        assert tracked_snapshot() == report['controller_before']
        freeze()
        report['status'] = 'PASS_SCOPED_PREPARATION'
    except BaseException as error:
        report.update(status='FAIL_PREPARATION', error=repr(error), traceback=traceback.format_exc())
        raise
    finally:
        save(out / 'prepare.json', report)


def table_evidence(executable, architecture):
    namespace = extract_functions('tests/NativeR5ModuleQualification.py', ('table_build_evidence',),
                                  {'read': read, 'sha': lambda p: identity(p)['sha256'], 're': re})
    return namespace['table_build_evidence'](executable, architecture)


def normalized_timed_commands(proof, commands, work):
    """Validate owned compiler inputs/objects; canonicalize only role paths.

    CMake embeds an absolute caller source path in /Fo, encoding D: as D_.
    That output-only prefix is not the literal absolute work prefix. Both
    declared and actually executed commands must name the exact expected
    source and target-owned object before its proven role prefix is replaced.
    Flags, compiler paths, /Fo itself and raw command receipts are preserved.
    """
    work = ntpath.normpath(str(work))
    drive, tail = ntpath.splitdrive(work)
    assert re.fullmatch(r'[A-Za-z]:', drive) and ntpath.isabs(work)
    assert ntpath.basename(work) in ROLES
    build = ntpath.join(work, 'build')
    norm = lambda value: ntpath.normcase(ntpath.normpath(value))
    # These are the only forms emitted by the retained CMake/MSVC commands or
    # their ordinary quoted-path equivalents. Unsupported syntax fails closed.
    fo_pattern = r'(?<!\S)(?:/Fo"([^"\r\n]+)"|"/Fo([^"\r\n]+)"|/Fo([^\s"]+))(?=\s|$)'
    input_pattern = r'(?<!\S)-c\s+(?:"([^"\r\n]+)"|([^\s"]+))(?=\s|$)'
    expected_files = {CALLER, 'source/native_forensic/DicomDecoder.cpp',
                      'source/native_forensic/SignatureDatabase.cpp'}
    assert set(proof['compiled']) == expected_files
    normalized = {}
    for relative, receipt in proof['compiled'].items():
        normalized[relative] = {}
        source = ntpath.join(work, 'source', *relative.split('/'))
        row, = [entry for entry in commands if norm(entry['file']) == norm(source)]
        assert norm(row['directory']) == norm(build)
        assert row['command'] == receipt['command']
        if relative == CALLER:
            prefix = ntpath.join('CMakeFiles', 'NativeR5TablesCli.dir', drive[0] + '_', tail.lstrip('\\'))
            suffix = ntpath.join('source', 'tests', 'NativeR5TablesCli.cpp.obj')
            expected_object = ntpath.join(prefix, suffix)
        else:
            prefix = None
            expected_object = ntpath.join('runtime', 'forensic', 'CMakeFiles',
                                          'JpegsnoopNativeForensic.dir', ntpath.basename(source) + '.obj')
        assert norm(row['output']) == norm(ntpath.join(build, expected_object))
        for kind in ('command', 'executed_command'):
            command = receipt[kind]
            operands = list(re.finditer(fo_pattern, command))
            assert len(operands) == len(re.findall(r'(?<!\S)"?/Fo', command)) == 1
            match = operands[0]
            group, = [index for index in (1, 2, 3) if match.group(index) is not None]
            operand = match.group(group)
            assert not ntpath.isabs(operand)
            assert norm(operand) == norm(expected_object), ('Unowned compiler object', relative, operand)
            assert norm(ntpath.join(build, operand)) == norm(row['output'])
            inputs = list(re.finditer(input_pattern, command))
            assert len(inputs) == len(re.findall(r'(?<!\S)-c(?=\s|$)', command)) == 1
            input_group = 1 if inputs[0].group(1) is not None else 2
            actual_input = inputs[0].group(input_group)
            assert norm(actual_input) == norm(source), ('Wrong compiler input', relative, actual_input)
            allowed_work_spans = [inputs[0].span(input_group)]
            if relative == CALLER:
                includes = list(re.finditer(r'(?<!\S)(?:-I"([^"]+)"|"-I([^"]+)"|-I([^\s"]+))(?=\s|$)', command))
                assert len(includes) == 1
                include_group, = [index for index in (1, 2, 3) if includes[0].group(index) is not None]
                assert norm(includes[0].group(include_group)) == norm(ntpath.join(work, 'source', 'source'))
                allowed_work_spans.append(includes[0].span(include_group))
            # The pre-existing absolute-prefix substitution is permitted only
            # within these two proven source/include operands. It cannot hide
            # a changed compiler path or a different option value.
            for occurrence in re.finditer(re.escape(work) + '|' + re.escape(work.replace('\\', '/')), command):
                assert any(start <= occurrence.start() and occurrence.end() <= end for start, end in allowed_work_spans)
            if prefix is not None:
                # Only the proven CMake encoded per-role prefix is replaced;
                # the target, source suffix, option and quoting are retained.
                canonical = ntpath.join('CMakeFiles', 'NativeR5TablesCli.dir', '<ROLE_OBJECT>', suffix)
                start, end = match.span(group)
                command = command[:start] + canonical + command[end:]
            command = command.replace(work, '<ROLE>').replace(work.replace('\\', '/'), '<ROLE>')
            if kind == 'executed_command':
                progress = re.match(r'^\[([1-9][0-9]*)/([1-9][0-9]*)\][ \t]+', command)
                assert progress and int(progress.group(1)) <= int(progress.group(2)), 'Invalid Ninja progress prefix'
                command = command[progress.end():]
            # Compare actual A/B policy independently of declared A/B policy.
            # /showIncludes and every other actual flag/compiler byte remain.
            normalized[relative][kind] = command
    return normalized


def verify_runtime_sources(out, prepared):
    assert prepared['status'] == 'PASS_SCOPED_PREPARATION'
    assert tracked_snapshot() == prepared['controller_before']
    for role in ROLES:
        assert tree_inventory(role_source(out, role)) == prepared['roles'][role]['source_inventory']
    assert identity(out / 'reference/LegacyForensic.exe') == prepared['reference']['reference_exe']
    freeze()


def build(out, architecture):
    prepared = read(out / 'prepare.json')
    assert prepared['binding'] == ci_binding(architecture)
    verify_runtime_sources(out, prepared)
    report = {'status': 'RUNNING', 'binding': prepared['binding'], 'roles': {}, 'release_ready': False}
    path = out / 'build.json'
    with path.open('x') as stream:
        stream.write('{}\n')
    try:
        normalized = {}
        for role in ROLES:
            work = out / 'work' / role
            source = role_source(out, role)
            directory = work / 'build'
            invoke(['cmake', '-G', 'Ninja', '-S', source / 'tests/native_r5', '-B', directory,
                    '-DCMAKE_BUILD_TYPE=Release'], work, work / 'configure-command', 180)
            invoke(['cmake', '--build', directory, '--target', 'JpegsnoopNativeForensic',
                    '--parallel', '3', '--verbose'], work, work / 'archive-build-command', 900)
            archive, = directory.rglob('JpegsnoopNativeForensic.lib')
            archive_before = identity(archive)
            invoke(['cmake', '--build', directory, '--target', 'NativeR5TablesCli',
                    '--parallel', '3', '--verbose'], work, work / 'timed-build-command', 600)
            archive_after_timed = identity(archive)
            assert archive_after_timed == archive_before
            log = b''
            for phase in ('archive-build-command', 'timed-build-command'):
                log += (work / phase / 'stdout.bin').read_bytes() + (work / phase / 'stderr.bin').read_bytes()
            (work / 'build.log').write_bytes(log)
            timed = timed_exe(out, role)
            proof = table_evidence(timed, architecture)
            assert identity(source / CALLER) == prepared['base_source_inventory'][CALLER]
            timed_before_query = identity(timed)
            query_build = work / 'query-build'
            invoke(['cmake', '-G', 'Ninja', '-S', SUPPORT / 'query', '-B', query_build,
                    '-DCMAKE_BUILD_TYPE=Release', f'-DDICOM_FORENSIC_ARCHIVE={archive}',
                    f'-DDICOM_QUERY_SOURCE={source / QUERY_SOURCE}', f'-DDICOM_SOURCE_ROOT={source}',
                    f'-DDICOM_ARCH={architecture}'], work, work / 'query-configure-command', 180)
            invoke(['cmake', '--build', query_build, '--target', 'DicomKeysQuery',
                    '--parallel', '3', '--verbose'], work, work / 'query-build-command', 600)
            assert identity(archive) == archive_before
            assert identity(timed) == timed_before_query
            queried = query_exe(out, role)
            assert pe(queried)['architecture'] == architecture
            query_commands = read(query_build / 'compile_commands.json')
            assert len(query_commands) == 1 and Path(query_commands[0]['file']).resolve() == (source / QUERY_SOURCE).resolve()
            query_command = query_commands[0]['command']
            for flag in ('/GL', '/O2', '/UNDEBUG', '/Gy', '/Gw'):
                assert re.search(r'(?<!\S)' + re.escape(flag) + r'(?=\s|$)', query_command, re.I)
            query_log = (work / 'query-build-command/stdout.bin').read_text(encoding='utf-8-sig')
            query_links = [line for line in query_log.splitlines() if re.search(r'link\.exe', line, re.I)
                           and re.search(r'/out:[^\r\n]*DicomKeysQuery\.exe', line, re.I)]
            query_link, = query_links
            assert re.search(r'(?<!\S)/LTCG(?=\s|$)', query_link, re.I)
            library_args = re.findall(r'"([^"]*JpegsnoopNativeForensic\.lib)"|([^\s"]*JpegsnoopNativeForensic\.lib)', query_link, re.I)
            library_arg, = [quoted or bare for quoted, bare in library_args]
            linked_archive = Path(library_arg)
            if not linked_archive.is_absolute():
                linked_archive = query_build / linked_archive
            assert linked_archive.resolve() == archive.resolve()
            report['roles'][role] = {'timed_exe': identity(timed), 'query_exe': identity(queried),
                'archive_relative_path': archive.relative_to(out).as_posix(),
                'archive_before_timed_link': archive_before, 'archive_after_timed_link': archive_after_timed,
                'archive_before_query_link': archive_after_timed, 'archive_after_query_link': identity(archive),
                'timed_before_query_link': timed_before_query, 'timed_after_query_link': identity(timed),
                'table_build_evidence': proof, 'timed_pe': readonly_keys(timed, architecture, role == 'B'),
                'query_pe': pe(queried), 'query_command': query_commands[0], 'query_link_command': query_link,
                'query_build_log': identity(work / 'query-build-command/stdout.bin')}
            normalized[role] = normalized_timed_commands(proof, read(directory / 'compile_commands.json'), work)
            report['roles'][role]['normalized_timed_commands'] = normalized[role]
            save(path, report)
        assert normalized['A'] == normalized['B'], 'Different timed compiler policy'
        verify_runtime_sources(out, prepared)
        report['size_delta_bytes'] = report['roles']['B']['timed_exe']['bytes'] - report['roles']['A']['timed_exe']['bytes']
        report['host'] = {'platform': platform.platform(), 'machine': platform.machine(),
                          'processor': platform.processor(), 'python': sys.version,
                          'msvc_tools_version': os.environ.get('VCToolsVersion'),
                          'sdk_version': os.environ.get('WindowsSDKVersion')}
        report['status'] = 'PASS_ACTUAL_R5_BUILD_BINDING'
    except BaseException as error:
        report.update(status='FAIL_BUILD_BINDING', error=repr(error), traceback=traceback.format_exc())
        raise
    finally:
        save(path, report)


def jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines()]


def append_raw(stream, row):
    stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    stream.flush()


def call_raw(command, cwd, timeout, stream, facts, output=None, phase_clock=None):
    """Retain each true child result before validation or output removal."""
    command = list(map(str, command))
    row = dict(facts, command=command, cwd=str(cwd), timeout_seconds=timeout, status='RUNNING')
    started = time.perf_counter()
    try:
        cp = subprocess.run(command, cwd=cwd, capture_output=True, timeout=timeout, check=False)
        row.update(status='COMPLETED', returncode=cp.returncode,
                   stdout=blob(cp.stdout), stderr=blob(cp.stderr))
    except BaseException as error:
        row.update(status='ERROR', error=repr(error), exception_type=type(error).__name__,
                   stdout=blob(getattr(error, 'stdout', None) or b''),
                   stderr=blob(getattr(error, 'stderr', None) or b''))
        raise
    finally:
        row['outer_seconds'] = time.perf_counter() - started
        row['output'] = blob(output.read_bytes()) if output is not None and output.is_file() else None
        if phase_clock is not None:
            row['phase_offset_after'] = time.perf_counter() - phase_clock
        append_raw(stream, row)
    assert cp.returncode == 0, ('Actual child failed', row)
    return row


def successful(row, stdout=b''):
    assert row['status'] == 'COMPLETED' and row['returncode'] == 0
    assert unblob(row['stderr']) == b''
    if stdout is not None:
        assert unblob(row['stdout']) == stdout
    assert math.isfinite(row['outer_seconds']) and row['outer_seconds'] > 0


def elapsed(row):
    successful(row)
    output = unblob(row['output'])
    assert re.fullmatch(rb'[0-9]+\.[0-9]{12} 695458500\r?\n', output), output
    value, checksum = output.decode('ascii').split()
    assert int(checksum) == CHECKSUM
    value = float(value)
    assert value > 0 and math.isfinite(value)
    return value


def expected_answers():
    expected = read(SUPPORT / 'expected-queries.json')
    inputs = (SUPPORT / 'queries.txt').read_text(encoding='ascii').splitlines()
    assert len(expected) == int(inputs[0]) == 7988 and len(inputs) == 7989
    assert [list(map(int, line.split())) for line in inputs[1:]] == [row[:2] for row in expected]
    assert sum(row[2] for row in expected) == 3730
    assert sum(row[0] > 65535 or row[1] > 65535 for row in expected) == 20
    parser = extract_functions(DRIVER, ('parse',), {'struct': struct})['parse']
    tags, uids = parser((SUPPORT / 'oracle-dicom.bin').read_bytes())
    first = {}
    for index, row in enumerate(tags):
        assert row[4] == index
        first.setdefault((row[0], row[1]), index)
    for group, element, found, index in expected:
        key = (group, element)
        wanted = first.get(key) if group <= 65535 and element <= 65535 else None
        assert [found, index] == ([1, wanted] if wanted is not None else [0, 0xdeadbeef])
    return expected


def verify_binaries(out, built):
    assert built['status'] == 'PASS_ACTUAL_R5_BUILD_BINDING'
    for role in ROLES:
        actual = built['roles'][role]
        assert identity(timed_exe(out, role)) == actual['timed_exe']
        assert identity(query_exe(out, role)) == actual['query_exe']
        assert identity(out / actual['archive_relative_path']) == actual['archive_before_timed_link'] \
            == actual['archive_after_timed_link'] == actual['archive_before_query_link'] == actual['archive_after_query_link']
        assert actual['timed_before_query_link'] == actual['timed_after_query_link'] == actual['timed_exe']


def untimed(out, architecture):
    prepared, built = read(out / 'prepare.json'), read(out / 'build.json')
    verify_runtime_sources(out, prepared)
    verify_binaries(out, built)
    folder = out / 'untimed'
    folder.mkdir()
    inputs = out / 'inputs'
    inputs.mkdir()
    shutil.copyfile(SUPPORT / 'queries.txt', inputs / 'queries.txt')
    expected = expected_answers()
    rows = []
    with (folder / 'processes.jsonl').open('x', encoding='utf-8') as stream:
        for role in ROLES:
            wire = folder / (role + '-dicom.bin')
            row = call_raw([timed_exe(out, role), '--dicom-tables', wire], folder, 180, stream,
                           {'index': len(rows), 'role': role, 'kind': 'wire', 'executable_kind': 'timed'}, wire)
            rows.append(row)
            successful(row)
            assert unblob(row['output']) == (SUPPORT / 'oracle-dicom.bin').read_bytes()
            row = call_raw([timed_exe(out, role), '--dicom-missing', 'unused'], folder, 180, stream,
                           {'index': len(rows), 'role': role, 'kind': 'missing', 'executable_kind': 'timed'})
            rows.append(row)
            successful(row)
            row = call_raw([query_exe(out, role), '--dicom-neighbors', inputs / 'queries.txt'], folder, 180, stream,
                           {'index': len(rows), 'role': role, 'kind': 'neighbors', 'executable_kind': 'query'})
            rows.append(row)
            successful(row, None)
            assert [list(map(int, line.split())) for line in unblob(row['stdout']).splitlines()] == expected
    assert rows[2]['stdout'] == rows[5]['stdout']
    assert identity(inputs / 'queries.txt') == identity(SUPPORT / 'queries.txt')
    verify_binaries(out, built)
    verify_runtime_sources(out, prepared)
    save(folder / 'report.json', {'status': 'PASS_UNTIMED_PARITY', 'invocations': 6,
        'binding': prepared['binding'], 'raw': identity(folder / 'processes.jsonl'),
        'tags': 3730, 'uid_rows': 38, 'queries': 7988, 'hits': 3730, 'misses': 4258,
        'out_of_range': 20, 'wire': identity(SUPPORT / 'oracle-dicom.bin'),
        'query_input': identity(inputs / 'queries.txt'), 'query_answers': rows[2]['stdout'],
        'release_ready': False})


def original_result(rows):
    assert len(rows) == 17
    for row in rows:
        successful(row)
    parser = extract_functions(DRIVER, ('parse',), {'struct': struct})['parse']
    old_bytes, new_bytes = unblob(rows[0]['output']), unblob(rows[1]['output'])
    old, oldu = parser(old_bytes)
    new, newu = parser(new_bytes)
    assert oldu == newu and sha_bytes(new_bytes) == WIRE_SHA
    special = {(0x0018, 0x1153): 'Exposure in \u00b5As', (0x0018, 0x8150): 'Exposure Time in \u00b5S',
               (0x0018, 0x8151): 'X-Ray Tube Current in \u00b5A'}
    changes = []
    for x, y in zip(old, new):
        assert x[:3] == y[:3] and x[4] == y[4]
        if (y[0], y[1]) in special:
            expected = special[(y[0], y[1])]
            assert y[3] == expected
            assert x[3] in (expected, expected.replace('\u00b5', '\u00c2\u00b5'), expected.replace('\u00b5', '\u0412\u00b5'))
            if x != y:
                changes.append({'group': y[0], 'element': y[1], 'old': x[3], 'new': y[3]})
        else:
            assert x == y
    assert rows[2]['output'] is None
    samples = {'reference': [], 'candidate': []}
    for block in range(7):
        order = ('reference', 'candidate') if block % 2 == 0 else ('candidate', 'reference')
        for position, role in enumerate(order):
            row = rows[3 + block * 2 + position]
            assert row['label'] == f'time-{role}-{block}'
            value = elapsed(row)
            if block:
                samples[role].append(value)
    medians = {key: statistics.median(value) for key, value in samples.items()}
    ratio = medians['candidate'] / medians['reference']
    return {'status': 'PASS' if ratio <= 1.05 else 'REVIEW', 'tags': 3730,
            'uid_rows_including_sentinel': 38, 'old_sha256': sha_bytes(old_bytes),
            'candidate_sha256': sha_bytes(new_bytes), 'explicit_unicode_corrections': changes,
            'bounded_missing': True, 'lookups_per_sample': 373000, 'native_seconds': samples,
            'medians': medians, 'candidate_over_reference': ratio}


def original_gate(out, architecture):
    prepared, built = read(out / 'prepare.json'), read(out / 'build.json')
    verify_runtime_sources(out, prepared)
    verify_binaries(out, built)
    folder = out / 'original'
    folder.mkdir()
    spec = {'driver': str(ROOT / DRIVER), 'driver_identity': identity(ROOT / DRIVER),
            'reference': str(out / 'reference/LegacyForensic.exe'), 'reference_identity': prepared['reference']['reference_exe'],
            'candidate': str(timed_exe(out, 'B')), 'candidate_identity': built['roles']['B']['timed_exe'],
            'report': str(folder / 'comparison.json'), 'binding': prepared['binding']}
    save(folder / 'spec.json', spec)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', JPEGSNOOP_DICOM_ORIGINAL_SPEC=str(folder / 'spec.json'))
    code = invoke([sys.executable, '-B', SUPPORT / 'ObserveOriginal.py', '--reference', spec['reference'],
                   '--candidate', spec['candidate'], '--report', spec['report']], folder,
                  folder / 'controller', 17 * 180 + 60, env, allow_failure=True)
    actual = original_result(jsonl(folder / 'original-processes.jsonl'))
    assert actual == read(folder / 'comparison.json')
    assert code == (0 if actual['status'] == 'PASS' else 1)
    verify_original(out, prepared, built)
    verify_runtime_sources(out, prepared)
    verify_binaries(out, built)
    return actual


def balanced_plan():
    function = timing_functions()['plan']
    roles = {'reference': 'A', 'candidate': 'B'}
    return [(block, position, roles[role]) for block in range(-1, 8)
            for position, role in enumerate(function(block))]


def balanced_rows(rows):
    assert len(rows) == 7200
    observations = []
    last_end = 0
    for observation, (block, position, role) in enumerate(balanced_plan()):
        values = []
        outer = []
        for repeat in range(REPEATS):
            index = observation * REPEATS + repeat
            row = rows[index]
            assert (row['index'], row['observation'], row['block'], row['position'], row['role'], row['repeat']) \
                == (index, observation, block, position, role, repeat)
            assert math.isfinite(row['phase_offset_before']) and row['phase_offset_before'] >= last_end
            assert row['timeout_seconds'] == min(PROCESS_TIMEOUT, PHASE_TIMEOUT - row['phase_offset_before']) > 0
            assert row['phase_offset_after'] >= row['phase_offset_before']
            assert row['phase_offset_after'] <= PHASE_TIMEOUT
            last_end = row['phase_offset_after']
            values.append(elapsed(row))
            outer.append(row['outer_seconds'])
        observations.append({'block': block, 'position': position, 'role': role,
                             'seconds': sum(values), 'outer_seconds': sum(outer),
                             'first_raw_index': observation * REPEATS, 'processes': REPEATS})
    scored = [[{'role': 'reference' if row['role'] == 'A' else 'candidate', 'seconds': row['seconds']}
               for row in observations[4 + i * 4:8 + i * 4]] for i in range(BLOCKS)]
    return {'observations': observations, 'analysis': timing_functions()['analyze'](scored),
            'timed_processes': 7200, 'warmup_processes': 800, 'scored_processes': 6400,
            'lookups': 2685600000}


def balanced(out, architecture):
    prepared, built = read(out / 'prepare.json'), read(out / 'build.json')
    verify_runtime_sources(out, prepared)
    verify_binaries(out, built)
    folder = out / 'balanced'
    folder.mkdir()
    output = folder / 'output.txt'
    rows = []
    report = {'status': 'RUNNING', 'binding': prepared['binding'], 'release_ready': False}
    save(folder / 'report.json', report)
    started = time.perf_counter()
    try:
        with (folder / 'processes.jsonl').open('x', encoding='utf-8') as stream:
            for observation, (block, position, role) in enumerate(balanced_plan()):
                for repeat in range(REPEATS):
                    offset = time.perf_counter() - started
                    remaining = PHASE_TIMEOUT - offset
                    assert remaining > 0, 'Fixed 1800-second balanced deadline reached'
                    assert not output.exists()
                    facts = {'index': len(rows), 'observation': observation, 'block': block,
                             'position': position, 'role': role, 'repeat': repeat,
                             'phase_offset_before': offset}
                    row = call_raw([timed_exe(out, role), '--dicom-time', output], folder,
                                   min(PROCESS_TIMEOUT, remaining), stream, facts, output, started)
                    elapsed(row)
                    rows.append(row)
                    output.unlink()
                print('DICOM fixed observation', observation, block, position, role, REPEATS, flush=True)
        complete = jsonl(folder / 'processes.jsonl')
        replayed = balanced_rows(complete)
        report.update(replayed, status='COMPLETE_FIXED_COHORT', phase_seconds=time.perf_counter() - started,
                      raw=identity(folder / 'processes.jsonl'))
        assert report['phase_seconds'] <= PHASE_TIMEOUT
        verify_runtime_sources(out, prepared)
        verify_binaries(out, built)
    except BaseException as error:
        report.update(status='FAIL_BALANCED_EXECUTION', error=repr(error), traceback=traceback.format_exc(),
                      completed_processes=len(rows), phase_seconds=time.perf_counter() - started)
        raise
    finally:
        if (folder / 'processes.jsonl').exists():
            report['raw'] = identity(folder / 'processes.jsonl')
        save(folder / 'report.json', report)


def outcome(original, analysis, size_delta):
    blockers = []
    if original['status'] != 'PASS':
        blockers.append('ORIGINAL_H_B_REVIEW')
    if not analysis['control_gate_pass']:
        blockers.append('INCONCLUSIVE_TARGET_CONTROL_SPREAD')
    if not analysis['slowdown_gate_pass']:
        blockers.append('REVIEW_TARGET_SLOWDOWN')
    benefit = (analysis['candidate_over_reference'] < 1 and analysis['median_block_ratio'] < 1
               and analysis['control_gate_pass'])
    return {'status': 'PASS_SCOPED_WINDOWS_DICOM_NONREGRESSION' if not blockers else 'BLOCKED_SCOPED_EVALUATION',
            'blockers': blockers, 'release_ready': False, 'size_delta_bytes': size_delta,
            'measured_benefit_on_growing_architecture': benefit if size_delta > 0 else None,
            'eligible_for_adoption_review': not blockers and (size_delta <= 0 or benefit),
            'production_adoption': False}


def winpath(prepared, relative):
    return ntpath.join(prepared['output_root'], *relative.split('/'))


def verify_original(out, prepared, built):
    folder = out / 'original'
    rows = jsonl(folder / 'original-processes.jsonl')
    spec = read(folder / 'spec.json')
    expected = {'driver': ntpath.join(prepared['controller_root'], *DRIVER.split('/')),
                'driver_identity': identity(ROOT / DRIVER),
                'reference': winpath(prepared, 'reference/LegacyForensic.exe'),
                'reference_identity': prepared['reference']['reference_exe'],
                'candidate': winpath(prepared, 'work/B/build/bin/NativeR5TablesCli.exe'),
                'candidate_identity': built['roles']['B']['timed_exe'],
                'report': winpath(prepared, 'original/comparison.json'), 'binding': prepared['binding']}
    assert spec == expected
    commands = [([spec['reference'], '--dicom-tables', winpath(prepared, 'original/dicom-reference.bin')], 'wire-H'),
                ([spec['candidate'], '--dicom-tables', winpath(prepared, 'original/dicom-candidate.bin')], 'wire-B'),
                ([spec['candidate'], '--dicom-missing', 'unused'], 'missing-B')]
    for block in range(7):
        for role in ('reference', 'candidate') if block % 2 == 0 else ('candidate', 'reference'):
            label = f'time-{role}-{block}'
            commands.append(([spec[role], '--dicom-time', winpath(prepared, f'original/{label}.txt')], label))
    assert len(rows) == len(commands) == 17
    for index, (row, (command, label)) in enumerate(zip(rows, commands)):
        assert row['index'] == index and row['label'] == label
        assert row['command'] == command and row['timeout_seconds'] == 180
    computed = original_result(rows)
    assert computed == read(folder / 'comparison.json')
    for index, name in enumerate(('dicom-reference.bin', 'dicom-candidate.bin')):
        assert (folder / name).read_bytes() == unblob(rows[index]['output'])
    assert not list(folder.glob('time-*.txt')), 'Original driver no longer removed its own timing files'
    observer = read(folder / 'observer.json')
    assert observer['spec_identity'] == identity(folder / 'spec.json')
    assert observer['calls'] == 17 and observer['global_subprocess_run_unchanged'] is True
    assert observer['raw'] == identity(folder / 'original-processes.jsonl')
    assert observer['driver_after'] == identity(ROOT / DRIVER)
    invocation = read(folder / 'controller/invocation.json')
    assert invocation['status'] == 'COMPLETED'
    assert invocation['command'][1:] == ['-B', ntpath.join(prepared['controller_root'], 'tests', 'dicom_keys', 'ObserveOriginal.py'),
        '--reference', spec['reference'], '--candidate', spec['candidate'], '--report', spec['report']]
    assert ntpath.basename(invocation['command'][0]).lower() == 'python.exe'
    assert invocation['cwd'] == winpath(prepared, 'original') and invocation['timeout_seconds'] == 3120
    for name in ('stdout', 'stderr'):
        assert invocation[name] == identity(folder / 'controller' / (name + '.bin'))
    assert json.loads((folder / 'controller/stdout.bin').read_bytes()) == computed
    error = (folder / 'controller/stderr.bin').read_bytes()
    if computed['status'] == 'PASS':
        assert invocation['returncode'] == 0 and error == b''
        assert observer['status'] == 'ORIGINAL_RETURNED_NORMALLY'
    else:
        assert invocation['returncode'] == 1
        assert error in (b'DICOM timing requires review\n', b'DICOM timing requires review\r\n')
        assert observer['status'] == 'ORIGINAL_RAISED' and observer['exception_type'] == 'SystemExit'
        assert observer['system_exit_code'] == 'DICOM timing requires review'
    return computed


def verify_prepared(out, architecture):
    prepared = read(out / 'prepare.json')
    assert prepared['binding'] == ci_binding(architecture, require_windows=False)
    assert prepared['status'] == 'PASS_SCOPED_PREPARATION' and prepared['release_ready'] is False
    assert prepared['freeze'] == identity(SUPPORT / 'freeze.json')
    assert prepared['controller_before'] == tracked_snapshot()
    _, plan = freeze()
    _, original = base_inventory()
    assert original == prepared['base_source_inventory']
    for role in ROLES:
        row = prepared['roles'][role]
        source = role_source(out, role)
        actual = tree_inventory(source)
        assert actual == row['source_inventory'] == read(out / 'work' / role / 'source-before.json')
        assert row['source_before_file'] == identity(out / 'work' / role / 'source-before.json')
        assert set(actual) == set(original) | set(row['restored_dependencies']) | {QUERY_SOURCE}
        assert actual[QUERY_SOURCE] == identity(SUPPORT / 'NativeR5TablesCli.overlay.cpp')
        assert row['restored_dependencies'] and all(name.startswith('third_party/libwebp/lib/') and name.endswith('.lib')
                                                   for name in row['restored_dependencies'])
        assert {name: actual[name] for name in row['restored_dependencies']} == row['restored_dependencies']
        expected = dict(original)
        if role == 'B':
            expected.update({name: plan['production_sources'][name]['B'] for name in PRODUCTION})
        assert {name: actual[name] for name in original} == expected
    assert prepared['roles']['A']['restored_dependencies'] == prepared['roles']['B']['restored_dependencies']
    pins = read(SUPPORT / 'reference-pins.json')
    frozen = pins['artifacts'][architecture]
    api = read(out / 'reference/artifact-api.json')
    assert api['expired'] is False and artifact_projection(api) == artifact_projection(frozen)
    run = read(out / 'reference/run-api.json')
    for key in ('id', 'head_sha', 'head_branch', 'run_attempt', 'path', 'status', 'conclusion'):
        assert run[key] == pins['run'][key]
    assert run['head_commit']['tree_id'] == pins['run']['tree_id']
    archive = out / 'reference/archive-command/stdout.bin'
    reference = prepared['reference']
    assert identity(archive) == reference['artifact'] == {'bytes': frozen['size_in_bytes'],
                                                          'sha256': frozen['digest'].removeprefix('sha256:')}
    assert reference['artifact_id'] == frozen['id'] and reference['all_member_crcs_pass'] is True
    with zipfile.ZipFile(archive) as z:
        assert len(z.infolist()) == reference['members'] and z.testzip() is None
        assert z.read('evidence/reference/LegacyForensic.exe') == (out / 'reference/LegacyForensic.exe').read_bytes()
        assert z.read('evidence/report.json') == (out / 'reference/ownership.json').read_bytes()
    assert identity(out / 'reference/LegacyForensic.exe') == reference['reference_exe'] == plan['historical_reference'][architecture]
    assert identity(out / 'reference/ownership.json') == reference['ownership_report']
    admission = read(out / 'reference/ownership.json')['native_windows']['reference']
    assert admission['pin'] == H_PIN and admission['exe'] == reference['reference_exe']
    assert reference['historical_run_conclusion_preserved'] == run['conclusion'] == 'failure'
    return prepared


def verify_build(out, architecture, prepared):
    built = read(out / 'build.json')
    assert built['binding'] == prepared['binding'] and built['release_ready'] is False
    verify_binaries(out, built)
    normalized = {}
    for role in ROLES:
        row = built['roles'][role]
        work = out / 'work' / role
        proof = table_evidence(timed_exe(out, role), architecture)
        assert proof == row['table_build_evidence']
        assert readonly_keys(timed_exe(out, role), architecture, role == 'B') == row['timed_pe']
        assert pe(query_exe(out, role)) == row['query_pe'] and row['query_pe']['architecture'] == architecture
        commands = read(work / 'query-build/compile_commands.json')
        assert commands == [row['query_command']]
        assert ntpath.normcase(ntpath.normpath(commands[0]['file'])) == ntpath.normcase(winpath(prepared, f'work/{role}/source/{QUERY_SOURCE}'))
        command = commands[0]['command']
        query_log = work / 'query-build-command/stdout.bin'
        assert identity(query_log) == row['query_build_log']
        lines = query_log.read_text(encoding='utf-8-sig').splitlines()
        links = [line for line in lines if re.search(r'link\.exe', line, re.I)
                 and re.search(r'/out:[^\r\n]*DicomKeysQuery\.exe', line, re.I)]
        assert links == [row['query_link_command']]
        link = links[0]
        for flag in ('/GL', '/O2', '/UNDEBUG', '/Gy', '/Gw'):
            assert re.search(r'(?<!\S)' + re.escape(flag) + r'(?=\s|$)', command, re.I)
        assert re.search(r'(?<!\S)/LTCG(?=\s|$)', link, re.I)
        args = re.findall(r'"([^"]*JpegsnoopNativeForensic\.lib)"|([^\s"]*JpegsnoopNativeForensic\.lib)', link, re.I)
        argument, = [quoted or bare for quoted, bare in args]
        linked = argument if ntpath.isabs(argument) else ntpath.join(winpath(prepared, f'work/{role}/query-build'), argument)
        assert ntpath.normcase(ntpath.normpath(linked)) == ntpath.normcase(winpath(prepared, row['archive_relative_path']))
        expected_log = b''
        for phase in ('archive-build-command', 'timed-build-command'):
            expected_log += (work / phase / 'stdout.bin').read_bytes() + (work / phase / 'stderr.bin').read_bytes()
        assert (work / 'build.log').read_bytes() == expected_log
        old_work = winpath(prepared, f'work/{role}')
        normalized[role] = normalized_timed_commands(proof, read(work / 'build/compile_commands.json'), old_work)
        assert normalized[role] == row['normalized_timed_commands']
    assert normalized['A'] == normalized['B']
    assert built['size_delta_bytes'] == built['roles']['B']['timed_exe']['bytes'] - built['roles']['A']['timed_exe']['bytes']
    return built


def verify_untimed(out, prepared):
    folder = out / 'untimed'
    rows = jsonl(folder / 'processes.jsonl')
    assert len(rows) == 6
    expected = expected_answers()
    for index, row in enumerate(rows):
        role = ROLES[index // 3]
        kind = ('wire', 'missing', 'neighbors')[index % 3]
        assert (row['index'], row['role'], row['kind']) == (index, role, kind)
        assert row['timeout_seconds'] == 180 and row['cwd'] == winpath(prepared, 'untimed')
        if kind == 'neighbors':
            assert row['executable_kind'] == 'query'
            assert row['command'] == [winpath(prepared, f'work/{role}/query-build/bin/DicomKeysQuery.exe'),
                                     '--dicom-neighbors', winpath(prepared, 'inputs/queries.txt')]
            successful(row, None)
            assert [list(map(int, line.split())) for line in unblob(row['stdout']).splitlines()] == expected
            assert row['output'] is None
        else:
            assert row['executable_kind'] == 'timed'
            mode, destination = ('--dicom-tables', winpath(prepared, f'untimed/{role}-dicom.bin')) if kind == 'wire' else ('--dicom-missing', 'unused')
            assert row['command'] == [winpath(prepared, f'work/{role}/build/bin/NativeR5TablesCli.exe'), mode, destination]
            successful(row)
            if kind == 'wire':
                assert unblob(row['output']) == (folder / (role + '-dicom.bin')).read_bytes() == (SUPPORT / 'oracle-dicom.bin').read_bytes()
            else:
                assert row['output'] is None
    assert rows[2]['stdout'] == rows[5]['stdout']
    report = read(folder / 'report.json')
    assert report == {'status': 'PASS_UNTIMED_PARITY', 'invocations': 6,
        'binding': prepared['binding'], 'raw': identity(folder / 'processes.jsonl'),
        'tags': 3730, 'uid_rows': 38, 'queries': 7988, 'hits': 3730, 'misses': 4258,
        'out_of_range': 20, 'wire': identity(SUPPORT / 'oracle-dicom.bin'),
        'query_input': identity(out / 'inputs/queries.txt'), 'query_answers': rows[2]['stdout'], 'release_ready': False}
    assert report['query_input'] == identity(SUPPORT / 'queries.txt')
    return report


def verify_balanced(out, prepared):
    folder = out / 'balanced'
    rows = jsonl(folder / 'processes.jsonl')
    result = balanced_rows(rows)
    for row in rows:
        assert row['command'] == [winpath(prepared, f'work/{row["role"]}/build/bin/NativeR5TablesCli.exe'),
                                  '--dicom-time', winpath(prepared, 'balanced/output.txt')]
        assert row['cwd'] == winpath(prepared, 'balanced')
    assert not (folder / 'output.txt').exists()
    reported = read(folder / 'report.json')
    assert reported['status'] == 'COMPLETE_FIXED_COHORT' and reported['release_ready'] is False
    assert reported['binding'] == prepared['binding']
    assert reported['raw'] == identity(folder / 'processes.jsonl')
    assert rows[-1]['phase_offset_after'] <= reported['phase_seconds'] <= PHASE_TIMEOUT
    for key, value in result.items():
        assert reported[key] == value, ('Balanced replay mismatch', key)
    return result


def retained_inventory(out):
    # Only ARM dependency-restoration intermediates are omitted. Exact restored
    # libraries remain in both complete private source snapshots. No raw result,
    # build receipt, actual archive, binary or timing process is excluded.
    result = {}
    for path in sorted(out.rglob('*')):
        name = path.relative_to(out).as_posix()
        if path.is_file() and name not in ('inventory.json', 'seal.json') and not name.startswith('dependencies/'):
            result[name] = identity(path)
    return result


def seal(out, architecture):
    save(out / 'inventory.json', retained_inventory(out))
    save(out / 'seal.json', {'status': 'SEALED_RETAINED_EVIDENCE', 'binding': ci_binding(architecture),
        'freeze': identity(SUPPORT / 'freeze.json'), 'inventory': identity(out / 'inventory.json'),
        'native': identity(out / 'native.json'), 'excluded_prefixes': ['dependencies/'], 'release_ready': False})


def native(out, architecture):
    assert not out.exists(), 'Never replace a previous experiment directory'
    result = {'status': 'RUNNING', 'release_ready': False, 'binding': ci_binding(architecture)}
    try:
        prepare(out, architecture)
        save(out / 'native.json', result)
        build(out, architecture)
        untimed(out, architecture)
        original = original_gate(out, architecture)
        balanced(out, architecture)
        prepared, built = read(out / 'prepare.json'), read(out / 'build.json')
        replayed = verify_balanced(out, prepared)
        verify_untimed(out, prepared)
        verify_runtime_sources(out, prepared)
        verify_binaries(out, built)
        result.update(outcome(original, replayed['analysis'], built['size_delta_bytes']))
        result.update(original_gate=original, balanced_analysis=replayed['analysis'],
                      invocations={'untimed': 6, 'original': 17, 'balanced': 7200, 'total': 7223},
                      timed_processes=7214, timed_lookups=2690822000,
                      controller_after=tracked_snapshot())
    except BaseException as error:
        result.update(status='FAIL_SCOPED_EXECUTION', error=repr(error), traceback=traceback.format_exc())
    finally:
        if out.exists():
            save(out / 'native.json', result)
            seal(out, architecture)
    print(json.dumps({key: value for key, value in result.items() if key != 'controller_after'}, ensure_ascii=True), flush=True)
    return result['status'] == 'PASS_SCOPED_WINDOWS_DICOM_NONREGRESSION'


def replay_one(out, architecture):
    sealed = read(out / 'seal.json')
    binding = ci_binding(architecture, require_windows=False)
    assert sealed == {'status': 'SEALED_RETAINED_EVIDENCE', 'binding': binding,
        'freeze': identity(SUPPORT / 'freeze.json'), 'inventory': identity(out / 'inventory.json'),
        'native': identity(out / 'native.json'), 'excluded_prefixes': ['dependencies/'], 'release_ready': False}
    assert retained_inventory(out) == read(out / 'inventory.json')
    prepared = verify_prepared(out, architecture)
    built = verify_build(out, architecture, prepared)
    untimed_report = verify_untimed(out, prepared)
    original = verify_original(out, prepared, built)
    timing = verify_balanced(out, prepared)
    verdict = outcome(original, timing['analysis'], built['size_delta_bytes'])
    reported = read(out / 'native.json')
    assert reported['binding'] == binding and reported['controller_after'] == tracked_snapshot()
    assert reported['original_gate'] == original and reported['balanced_analysis'] == timing['analysis']
    assert reported['invocations'] == {'untimed': 6, 'original': 17, 'balanced': 7200, 'total': 7223}
    assert reported['timed_processes'] == 7214 and reported['timed_lookups'] == 2690822000
    for key, value in verdict.items():
        assert reported[key] == value
    return {'verification': 'PASS_COMPLETE_REPLAY', **verdict, 'binding': binding,
            'original_gate': original, 'balanced_analysis': timing['analysis'],
            'wire': untimed_report['wire'], 'query_answers': untimed_report['query_answers'],
            'binaries': {role: built['roles'][role]['timed_exe'] for role in ROLES},
            'raws': {name: identity(out / name) for name in ('untimed/processes.jsonl', 'original/original-processes.jsonl',
                                                           'balanced/processes.jsonl')},
            'inventory': identity(out / 'inventory.json'), 'native': identity(out / 'native.json')}


def compare(folder, report):
    assert not report.is_relative_to(folder), 'Replay must not change retained input evidence'
    result = {'status': 'RUNNING', 'release_ready': False, 'architectures': {}}
    try:
        for architecture in ('x64', 'ARM64'):
            try:
                result['architectures'][architecture] = replay_one(folder / architecture, architecture)
            except BaseException as error:
                result['architectures'][architecture] = {'verification': 'FAIL_REPLAY', 'error': repr(error),
                                                         'traceback': traceback.format_exc(), 'release_ready': False}
            save(report, result)
        rows = list(result['architectures'].values())
        verified = all(row['verification'] == 'PASS_COMPLETE_REPLAY' for row in rows)
        if verified:
            assert rows[0]['wire'] == rows[1]['wire'] and rows[0]['query_answers'] == rows[1]['query_answers']
            assert {row['binding']['controller_commit'] for row in rows} == {git('rev-parse', 'HEAD').decode().strip()}
        passed = verified and all(row['status'] == 'PASS_SCOPED_WINDOWS_DICOM_NONREGRESSION' for row in rows)
        result.update(status='PASS_SCOPED_WINDOWS_DICOM_NONREGRESSION' if passed else 'BLOCKED_SCOPED_EVALUATION',
                      complete_raw_replay_pass=verified,
                      eligible_for_adoption_review=passed and all(row['eligible_for_adoption_review'] for row in rows),
                      production_adoption=False)
    except BaseException as error:
        result.update(status='FAIL_REPLAY', error=repr(error), traceback=traceback.format_exc())
    finally:
        save(report, result)
    return result['status'] == 'PASS_SCOPED_WINDOWS_DICOM_NONREGRESSION'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='phase', required=True)
    running = sub.add_parser('native')
    running.add_argument('--out', type=Path, required=True)
    running.add_argument('--arch', choices=('x64', 'ARM64'), required=True)
    replay = sub.add_parser('compare')
    replay.add_argument('--folder', type=Path, required=True)
    replay.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    if args.phase == 'native':
        passed = native(args.out.resolve(), args.arch)
    else:
        passed = compare(args.folder.resolve(), args.report.resolve())
    if not passed:
        raise SystemExit('Scoped DICOM evaluation is blocked; retained failures and reviews are unchanged')


if __name__ == '__main__':
    main()
