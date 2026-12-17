#!/usr/bin/env python3
"""Fixed, zero-product Windows path/fd metadata observations.

The published v3 snapshot is called once without changing its assertion.
Its inline fstat return is not reconstructed after an exception. Subsequent
519 records are new observations, not values retroactively assigned to that
failure. No product, GUI, registry, network, or qualification code is run.
"""
from __future__ import annotations

import argparse
import base64
import ctypes as C
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
import zlib

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
PARENT = '9ed3c5718bf1c09f59d930677cec911d42505389'
PARENT_TREE = '44e0f654407b75ac02039a3dd85694613ca1200c'
BRANCH = 'P7_Windows_Fixture_Metadata_Probe'
ADDITIONS = ('tests/P7WindowsFixtureMetadataProbe.py',
             '.github/workflows/windows-fixture-metadata-probe.yml')
SOURCE_PINS = {
    'tests/P7ShellEnvironment.py': (170909, '84d4cf0a1c570ad13656c1d6159ae11271bf0eab1130e2d75587720cd3dacd98'),
    'tests/P44ProductBatch.py': (22953, 'd21cb8e6323d2215e498b67885e23234ee1d646e390acd81d311a9c34b32fdb1'),
    '.github/workflows/windows-fixture-metadata-probe.yml': (1436, '86ab9d4122337ec5db89e01fedfb6e2346fe49bcf52becc538b91b952607c180'),
}
SCHEMA = 'jpegsnoop-windows-fixture-metadata-probe-v1'
SCOPE = 'READ_ONLY_METADATA_AFTER_OWNED_FIXTURE_CREATION_ZERO_PRODUCTS'
PROBE_SECONDS = 180.0
REAP_SECONDS = 5.0
FILE_COUNT = 519
EXPECTED_LOGICAL_BYTES = 1511004832
DIAGNOSTIC_READ_BUDGET = 2 * 1024**3
REPORT_BUDGET = 32 * 1024**2
WORKER_REPORT_BUDGET = 30 * 1024**2
RECORD_CAP = 65536
JSON_CAP = 2 * 1024**2
PREVIOUS_FAILURE = {
    'run_id': 50012708266, 'attempt': 1, 'head': PARENT,
    'native_job_id': 154166068369, 'conclusion': 'FAILURE',
    'predicate': '_document_batch_stat(os.fstat(stream.fileno())) == before',
    'old_failing_path_or_numeric_field_claim': False,
    'old_result_reclassified': False,
}


def encoded(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=True,
                       separators=(',', ':'), allow_nan=False) + '\n').encode('utf-8')


def identity(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def error_record(exc):
    return {'type': type(exc).__name__, 'message': str(exc),
            'traceback': ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))}


class Reports:
    """Bounded structured output; payload workspace is not a report."""
    def __init__(self, out, budget):
        self.out, self.budget = Path(out), budget

    def admit(self, path, new_size):
        existing = sum(p.stat().st_size for p in self.out.iterdir()
                       if p.is_file() and p != path and p.name != path.name + '.tmp')
        assert existing + new_size <= self.budget, 'fixed report byte budget'

    def save(self, name, value):
        assert '/' not in name and '\\' not in name and name.endswith('.json')
        raw = encoded(value)
        assert len(raw) <= JSON_CAP, ('single JSON cap', name, len(raw))
        path = self.out / name
        self.admit(path, len(raw) + (path.stat().st_size if path.exists() else 0))
        temporary = self.out / (name + '.tmp')
        with temporary.open('wb') as stream:
            stream.write(raw)
            stream.flush()
        temporary.replace(path)
        return identity(raw)

    def append_record(self, value):
        raw = encoded(value)
        assert len(raw) <= RECORD_CAP, ('record cap', len(raw))
        path = self.out / 'records.jsonl'
        current = path.stat().st_size if path.exists() else 0
        self.admit(path, current + len(raw))
        with path.open('ab') as stream:
            stream.write(raw)
            stream.flush()


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=30).stdout


def tree_rows(ref):
    result = {}
    for item in git('ls-tree', '-r', '-z', ref).split(b'\0'):
        if not item:
            continue
        metadata, raw_path = item.split(b'\t', 1)
        mode, kind, blob = metadata.decode('ascii').split()
        name = raw_path.decode('utf-8')
        assert kind == 'blob' and mode in ('100644', '100755')
        assert name not in result
        result[name] = {'mode': mode, 'blob': blob}
    return result


def source_receipt():
    header = git('show', '-s', '--format=%H%n%P%n%T', 'HEAD').decode('ascii').splitlines()
    assert len(header) == 3 and header[1].split() == [PARENT]
    assert git('rev-parse', PARENT + '^{tree}').decode('ascii').strip() == PARENT_TREE
    assert os.environ.get('GITHUB_REPOSITORY') == 'matedwq/JPEGSnoop'
    assert os.environ.get('GITHUB_REF') == 'refs/heads/' + BRANCH
    assert os.environ.get('GITHUB_SHA') == header[0]
    assert os.environ.get('GITHUB_RUN_ATTEMPT') == '1'
    before, current = tree_rows(PARENT), tree_rows('HEAD')
    assert len(before) == 892 and len(current) == 894
    assert set(current) - set(before) == set(ADDITIONS)
    assert all(current[name] == row for name, row in before.items())
    files = {}
    for name, row in sorted(current.items()):
        path = ROOT / name
        assert path.is_file() and not path.is_symlink()
        raw = path.read_bytes()
        blob = hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()
        assert blob == row['blob'], ('actual checkout bytes', name)
        files[name] = {**row, **identity(raw)}
    for name, (size, digest) in SOURCE_PINS.items():
        assert (files[name]['bytes'], files[name]['sha256']) == (size, digest), name
    return {'schema': SCHEMA, 'head': header[0], 'tree': header[2],
            'parent': PARENT, 'parent_tree': PARENT_TREE,
            'base_files': 892, 'unchanged_base_files': 892, 'added_files': list(ADDITIONS),
            'files': files,
            'workflow_context': {name: os.environ.get(name) for name in (
                'GITHUB_REPOSITORY', 'GITHUB_REF', 'GITHUB_SHA', 'GITHUB_RUN_ID',
                'GITHUB_RUN_ATTEMPT', 'GITHUB_JOB', 'RUNNER_OS', 'RUNNER_ARCH')}}


def remaining(deadline):
    assert type(deadline) is float and math.isfinite(deadline)
    value = deadline - time.monotonic()
    if value <= 0:
        raise TimeoutError('fixed 180-second probe budget exhausted')
    return value


def install_worker_audit(forbidden):
    def audit(event, args):
        if event == 'subprocess.Popen' or event == 'os.system' or event.startswith((
                'os.exec', 'os.spawn', 'socket.', 'winreg.')):
            forbidden.append({'event': event})
            raise RuntimeError('metadata worker forbids ' + event)
    sys.addaudithook(audit)


def stat_record(value, projection):
    scalars, types, floats, non_scalars = {}, {}, {}, {}
    for name in sorted(name for name in dir(value) if name.startswith('st_')):
        item = getattr(value, name)
        if item is None or type(item) in (int, float, str, bool):
            scalars[name] = item
            types[name] = type(item).__name__
            if type(item) is float:
                floats[name] = {'repr': repr(item), 'hex': item.hex()}
        else:
            non_scalars[name] = type(item).__name__
    assert 'st_birthtime_ns' in scalars, 'exact Windows 3.13 runtime must expose birthtime'
    return {'scalars': scalars, 'scalar_types': types, 'float_representations': floats,
            'non_scalar_st_attributes': non_scalars,
            'original_v3_projection': projection(value),
            'stat_result_n_fields': value.n_fields,
            'stat_result_n_sequence_fields': value.n_sequence_fields,
            'stat_result_n_unnamed_fields': value.n_unnamed_fields}


class NativeMetadata:
    def __init__(self):
        import msvcrt
        from ctypes import wintypes as W

        class Basic(C.Structure):
            _fields_ = [('CreationTime', C.c_int64), ('LastAccessTime', C.c_int64),
                        ('LastWriteTime', C.c_int64), ('ChangeTime', C.c_int64),
                        ('FileAttributes', C.c_uint32)]

        class FileId(C.Structure):
            _fields_ = [('VolumeSerialNumber', C.c_uint64),
                        ('FileId', C.c_ubyte * 16)]

        assert C.sizeof(Basic) == 40 and C.sizeof(FileId) == 24
        self.Basic, self.FileId, self.msvcrt = Basic, FileId, msvcrt
        self.function = C.WinDLL('kernel32', use_last_error=True).GetFileInformationByHandleEx
        self.function.argtypes = (W.HANDLE, C.c_int, C.c_void_p, W.DWORD)
        self.function.restype = W.BOOL

    def snapshot(self, fd):
        handle = self.msvcrt.get_osfhandle(fd)
        assert handle not in (-1, 0), 'invalid owned CRT file handle'
        result = {'crt_fd': fd, 'os_handle': handle, 'same_open_fd': True}
        for name, number, cls in (('FileBasicInfo', 0, self.Basic), ('FileIdInfo', 18, self.FileId)):
            buffer = cls()
            C.set_last_error(0)
            returned = int(self.function(C.c_void_p(handle), number, C.byref(buffer), C.sizeof(buffer)))
            last_error = C.get_last_error()
            row = {'information_class': number, 'buffer_bytes': C.sizeof(buffer),
                   'api_return': returned, 'success': returned != 0, 'last_error': last_error,
                   'values': None}
            if returned:
                if number == 0:
                    row['values'] = {field: int(getattr(buffer, field)) for field, _ in cls._fields_}
                    row['time_unit'] = '100-nanosecond ticks since 1601-01-01 UTC'
                else:
                    raw = bytes(buffer.FileId)
                    row['values'] = {'VolumeSerialNumber': int(buffer.VolumeSerialNumber),
                                     'FileId_hex': raw.hex(),
                                     'FileId_little_endian_integer': int.from_bytes(raw, 'little')}
                    row['identifier_interpretation'] = 'literal 16 bytes; numeric value explicitly little-endian'
            result[name] = row
        return result


def snapshot_attempt(shell, work, reports, deadline):
    remaining(deadline)
    started = time.monotonic()
    record = {'schema': SCHEMA, 'scope': 'ONE_UNCHANGED_PUBLISHED_V3_SNAPSHOT_ATTEMPT',
              'started_monotonic': started, 'source': SOURCE_PINS['tests/P7ShellEnvironment.py'],
              'function': 'snapshot_document_batch_inputs', 'stage': 'before-prefix',
              'inline_fstat_return': {'status': 'UNAVAILABLE_NOT_RETAINED_BY_ORIGINAL_ASSERT'},
              'later_records_are_new_observations': True}
    try:
        value = shell.snapshot_document_batch_inputs(work, 'before-prefix')
        record.update(status='PASS', result=value)
    except BaseException as exc:
        record.update(status='FAIL', error=error_record(exc))
        frames = []
        frame = exc.__traceback__
        while frame is not None:
            code = frame.tb_frame.f_code
            if code.co_name == 'snapshot_document_batch_inputs' and Path(code.co_filename).resolve() == Path(shell.__file__).resolve():
                locals_now = frame.tb_frame.f_locals
                selected = {}
                for key in ('name', 'before', 'wanted', 'token', 'stage'):
                    if key in locals_now:
                        value = locals_now[key]
                        if isinstance(value, (str, int, float, dict, tuple, list)) or value is None:
                            selected[key] = value
                if 'path' in locals_now:
                    selected['path'] = str(locals_now['path'])
                for key in ('files', 'objects'):
                    if isinstance(locals_now.get(key), dict):
                        selected[key + '_completed_count'] = len(locals_now[key])
                stream = locals_now.get('stream')
                if stream is not None:
                    selected['stream_closed_after_unwind'] = bool(stream.closed)
                frames.append({'function': code.co_name, 'file': code.co_filename, 'line': frame.tb_lineno,
                               'selected_locals_after_unwind': selected})
            frame = frame.tb_next
        record['original_assertion_frames'] = frames
    record['finished_monotonic'] = time.monotonic()
    reports.save('original-snapshot-attempt.json', record)
    return {'status': record['status'], 'receipt': identity(encoded(record)),
            'inline_fstat_return_retained': False}


def differences(left, right):
    return [{'field': key, 'left': left.get(key), 'right': right.get(key)}
            for key in sorted(set(left) | set(right)) if left.get(key) != right.get(key)]


def observe_file(index, name, wanted, work, shell, native, reports, deadline, byte_counter):
    row = {'schema': SCHEMA, 'index': index, 'path': name, 'wanted_content': wanted,
           'started_monotonic': time.monotonic(), 'observations': {}, 'errors': [],
           'read_scope': 'one complete bounded read of this path; aliases are read separately'}
    path = work / name

    def progress(stage):
        reports.save('progress.json', {'status': 'OBSERVING', 'index': index, 'path': name,
                                      'stage': stage, 'partial_record': row})

    def observation(label, action):
        remaining(deadline)
        progress('before-' + label)
        try:
            value = action()
            row['observations'][label] = {'available': True, 'value': value,
                                          'observed_monotonic': time.monotonic()}
            progress('after-' + label)
            return value
        except BaseException as exc:
            row['observations'][label] = {'available': False, 'error': error_record(exc)}
            row['errors'].append(label)
            progress('error-' + label)
            if isinstance(exc, TimeoutError):
                raise
            return None

    try:
        assert not path.is_symlink() and path.resolve().is_relative_to(work.resolve())
        observation('path_stat_before_open', lambda: stat_record(path.stat(), shell._document_batch_stat))
        remaining(deadline)
        progress('before-open')
        with path.open('rb') as stream:
            row['opened_crt_fd'] = stream.fileno()
            progress('opened')
            observation('fd_fstat_before_read', lambda: stat_record(os.fstat(stream.fileno()), shell._document_batch_stat))
            observation('path_stat_while_open', lambda: stat_record(path.stat(), shell._document_batch_stat))
            observation('native_before_read', lambda: native.snapshot(stream.fileno()))

            def read_contents():
                digest, count = hashlib.sha256(), 0
                while True:
                    remaining(deadline)
                    raw = stream.read(min(1024 * 1024, wanted['bytes'] - count + 1))
                    if not raw:
                        break
                    count += len(raw)
                    byte_counter[0] += len(raw)
                    assert count <= wanted['bytes'], 'owned file exceeds its fixed declared size'
                    assert byte_counter[0] <= DIAGNOSTIC_READ_BUDGET, 'fixed diagnostic read-byte budget'
                    digest.update(raw)
                result = {'bytes': count, 'sha256': digest.hexdigest()}
                row['content_matches_expected'] = result == wanted
                return result

            observation('full_content_read', read_contents)
            observation('fd_fstat_after_read', lambda: stat_record(os.fstat(stream.fileno()), shell._document_batch_stat))
            observation('native_after_read', lambda: native.snapshot(stream.fileno()))
        row['stream_closed'] = True
        observation('path_stat_after_close', lambda: stat_record(path.stat(), shell._document_batch_stat))
    except BaseException as exc:
        row['errors'].append('file_boundary')
        row['file_boundary_error'] = error_record(exc)
    pairs = (
        ('path_stat_before_open', 'fd_fstat_before_read'),
        ('path_stat_before_open', 'path_stat_while_open'),
        ('fd_fstat_before_read', 'fd_fstat_after_read'),
        ('path_stat_before_open', 'path_stat_after_close'),
        ('fd_fstat_after_read', 'path_stat_after_close'),
    )
    row['comparisons'] = []
    for left, right in pairs:
        a, b = row['observations'].get(left, {}), row['observations'].get(right, {})
        entry = {'left': left, 'right': right, 'available': a.get('available') is True and b.get('available') is True}
        if entry['available']:
            entry['v3_projection_differences'] = differences(
                a['value']['original_v3_projection'], b['value']['original_v3_projection'])
            entry['all_scalar_differences'] = differences(a['value']['scalars'], b['value']['scalars'])
        row['comparisons'].append(entry)
    row['native_queries_successful'] = all(
        row['observations'].get(stage, {}).get('available') is True and
        all(row['observations'][stage]['value'][kind]['success'] for kind in ('FileBasicInfo', 'FileIdInfo'))
        for stage in ('native_before_read', 'native_after_read'))
    row['finished_monotonic'] = time.monotonic()
    reports.append_record(row)
    reports.save('progress.json', {'status': 'RECORD_RETAINED', 'index': index, 'path': name,
                                  'complete_records': index + 1, 'logical_bytes_read': byte_counter[0]})
    remaining(deadline)
    return row


def worker(out, deadline, parent_pid):
    reports = Reports(out, WORKER_REPORT_BUDGET)
    forbidden = []
    result = {'schema': SCHEMA, 'scope': SCOPE, 'status': 'FAIL',
              'started_monotonic': time.monotonic(), 'deadline_monotonic': deadline,
              'product_starts': 0, 'own_numeric_worker': True,
              'previous_failure': PREVIOUS_FAILURE, 'records': 0, 'errors': []}
    try:
        assert os.getppid() == parent_pid
        source = json.loads((out / 'source-before.json').read_bytes())
        self_bytes = Path(__file__).read_bytes()
        assert identity(self_bytes) == {key: source['files'][ADDITIONS[0]][key] for key in ('bytes', 'sha256')}
        assert os.name == 'nt' and sys.version_info[:3] == (3, 13, 17) and C.sizeof(C.c_void_p) == 8
        import PIL
        assert PIL.__version__ == '11.3.0'
        runtime = {'python': sys.version, 'version_info': list(sys.version_info),
                   'executable': sys.executable, 'pointer_bytes': C.sizeof(C.c_void_p),
                   'windows_version': list(sys.getwindowsversion()), 'pillow': PIL.__version__,
                   'clock': {'implementation': time.get_clock_info('monotonic').implementation,
                             'monotonic': time.get_clock_info('monotonic').monotonic},
                   'pid': os.getpid(), 'parent_pid': parent_pid, 'deadline_monotonic': deadline,
                   'fixture_snapshot_module_imported_without_registry_instantiation': True,
                   'reads_after_unchanged_snapshot_are_separate_observations': True}
        reports.save('runtime.json', runtime)
        install_worker_audit(forbidden)
        import P44ProductBatch as batch
        import P7ShellEnvironment as shell

        work = out / 'workspace'
        work.mkdir()
        remaining(deadline)
        fixture = {'complete': batch.create_fixture(work / 'batch-complete', False),
                   'stop': batch.create_fixture(work / 'batch-stop', True)}
        for name in shell.DOCUMENT_BATCH_OUTPUT_DIRECTORIES:
            (work / name).mkdir()
        reports.save('fixture.json', fixture)
        remaining(deadline)
        result['original_snapshot'] = snapshot_attempt(shell, work, reports, deadline)
        remaining(deadline)
        expected = shell._document_batch_expected_files(work)
        assert len(expected) == FILE_COUNT and sum(row['bytes'] for row in expected.values()) == EXPECTED_LOGICAL_BYTES
        reports.save('expected-members.json', {'files': expected, 'file_count': FILE_COUNT,
                     'logical_bytes': EXPECTED_LOGICAL_BYTES,
                     'derivation_scope': 'unchanged source function; separate from diagnostic per-path read counter'})
        native = NativeMetadata()
        byte_counter = [0]
        histogram, examples, bad_records = {}, {}, []
        for index, (name, wanted) in enumerate(expected.items()):
            remaining(deadline)
            row = observe_file(index, name, wanted, work, shell, native, reports, deadline, byte_counter)
            result['records'] += 1
            if row['errors'] or not row.get('content_matches_expected', False) or not row['native_queries_successful']:
                bad_records.append(name)
            for pair in row['comparisons']:
                if not pair['available']:
                    continue
                for item in pair['v3_projection_differences']:
                    key = pair['left'] + ' -> ' + pair['right'] + ' : ' + item['field']
                    histogram[key] = histogram.get(key, 0) + 1
                    examples.setdefault(key, {'path': name, **item})
        result.update(logical_bytes_read=byte_counter[0], v3_projection_difference_counts=histogram,
                      first_examples_only_full_rows_in_records_jsonl=examples, incomplete_or_bad_records=bad_records)
        assert result['records'] == FILE_COUNT and byte_counter[0] == EXPECTED_LOGICAL_BYTES
        assert not bad_records, ('incomplete metadata/content observations', bad_records)
        assert not forbidden
        result['status'] = 'METADATA_OBSERVED'
    except BaseException as exc:
        result['errors'].append(error_record(exc))
    result['forbidden_attempts'] = forbidden
    result['finished_monotonic'] = time.monotonic()
    result['limits'] = {'seconds': PROBE_SECONDS, 'records': FILE_COUNT,
                        'diagnostic_read_bytes': DIAGNOSTIC_READ_BUDGET, 'worker_report_bytes': WORKER_REPORT_BUDGET,
                        'single_record_bytes': RECORD_CAP,
                        'read_counter_scope': 'subsequent per-path content reads only; unchanged fixture creation, snapshot and derivation perform separate bounded reads'}
    result['interpretation'] = 'Metadata observations only; differences do not change prior FAIL or qualify any product.'
    reports.save('worker-result.json', result)
    return 0 if result['status'] == 'METADATA_OBSERVED' else 1


def report_inventory(out):
    return {path.name: identity(path.read_bytes()) for path in sorted(out.iterdir())
            if path.is_file() and path.name not in ('result.json', 'result.json.tmp')}



def emit_lossless_reports(out):
    """Lossless offline transport; raw artifact files remain authoritative."""
    files = {}
    for path in sorted(out.iterdir()):
        if path.is_file():
            raw = path.read_bytes()
            files[path.name] = {**identity(raw), 'utf8': raw.decode('utf-8', errors='strict')}
    bundle = encoded({'schema': SCHEMA, 'scope': 'ALL_TOP_LEVEL_RAW_REPORT_FILES_EXCLUDING_WORKSPACE',
                      'integer_precision': 'report bodies are literal UTF-8 strings, not parsed or reserialized',
                      'files': files})
    assert len(bundle) <= 64 * 1024**2, ('lossless raw bundle cap', len(bundle))
    compressed = zlib.compress(bundle, level=9)
    assert len(compressed) <= 1024**2, ('lossless compressed bundle cap', len(compressed))
    payload = base64.b64encode(compressed).decode('ascii')
    chunks = [payload[offset:offset + 16384] for offset in range(0, len(payload), 16384)]
    metadata = {'encoding': 'utf8-json-containing-literal-report-strings/zlib/base64',
                'raw': identity(bundle), 'compressed': identity(compressed),
                'file_count': len(files), 'chunks': len(chunks),
                'base64_characters': len(payload), 'chunk_index_base': 0,
                'raw_cap_bytes': 64 * 1024**2, 'compressed_cap_bytes': 1024**2}
    print(json.dumps({'type': 'metadata_probe_report_bundle', 'event': 'begin', **metadata},
                     sort_keys=True, ensure_ascii=True), flush=True)
    for index, text in enumerate(chunks):
        print(json.dumps({'type': 'metadata_probe_report_bundle_chunk', 'index': index,
                          'chunks': len(chunks), 'base64': text},
                         sort_keys=True, ensure_ascii=True), flush=True)
    print(json.dumps({'type': 'metadata_probe_report_bundle', 'event': 'complete', **metadata},
                     sort_keys=True, ensure_ascii=True), flush=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--worker', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--deadline', type=float, help=argparse.SUPPRESS)
    parser.add_argument('--parent-pid', type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    out = args.out.resolve()
    assert out != ROOT and out.is_relative_to(ROOT), 'output must be owned checkout subdirectory'
    if args.worker:
        assert args.deadline is not None and args.parent_pid is not None and out.is_dir()
        return worker(out, args.deadline, args.parent_pid)
    assert args.deadline is None and args.parent_pid is None
    out.mkdir(parents=True, exist_ok=False)
    reports = Reports(out, REPORT_BUDGET)
    result = {'schema': SCHEMA, 'scope': SCOPE, 'status': 'FAIL', 'previous_failure': PREVIOUS_FAILURE,
              'product_starts': 0, 'worker_launches': 0, 'worker_launch_attempted': False,
              'worker_joined': False, 'errors': [], 'started_monotonic': time.monotonic(),
              'limits': {'probe_seconds': PROBE_SECONDS, 'timeout_reap_seconds': REAP_SECONDS,
                         'report_bytes': REPORT_BUDGET, 'workspace_excluded_from_artifact': True}}
    child = None
    before = None

    def reap_once():
        # Exactly one bounded reap, also on an earlier journal/launch failure.
        result['worker_reap_attempted'] = True
        reap_deadline = time.monotonic() + REAP_SECONDS
        if child.poll() is None:
            try:
                child.kill()
                result['worker_kill_sent'] = True
            except BaseException as exc:
                result['errors'].append({'worker_kill': error_record(exc)})
        result['worker_exit_code'] = child.wait(timeout=max(0.0, reap_deadline - time.monotonic()))
        result['worker_joined'] = True
    try:
        before = source_receipt()
        reports.save('source-before.json', before)
        assert os.name == 'nt' and sys.version_info[:3] == (3, 13, 17) and C.sizeof(C.c_void_p) == 8
        started = time.monotonic()
        deadline = started + PROBE_SECONDS
        result.update(probe_started_monotonic=started, probe_deadline_monotonic=deadline)
        reports.save('result.json', result)
        command = [sys.executable, '-B', str(Path(__file__).resolve()), '--worker', '--out', str(out),
                   '--deadline', repr(deadline), '--parent-pid', str(os.getpid())]
        result['worker_launch_attempted'] = True
        child = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        result.update(worker_launches=1, worker_pid=child.pid)
        try:
            result['worker_exit_code'] = child.wait(timeout=max(0.0, deadline - time.monotonic()))
            result['worker_joined'] = True
        except subprocess.TimeoutExpired:
            result['hard_timeout'] = True
            result['timeout_observed_monotonic'] = time.monotonic()
            reap_once()
            reports.save('result.json', result)
        worker_file = out / 'worker-result.json'
        if worker_file.is_file():
            result['worker_result'] = json.loads(worker_file.read_bytes())
        else:
            result['worker_result_unavailable'] = True
        result['probe_finished_monotonic'] = time.monotonic()
        assert not result.get('hard_timeout') and result['worker_joined']
        assert result['worker_exit_code'] == 0 and result['worker_result']['status'] == 'METADATA_OBSERVED'
        result['status'] = 'METADATA_OBSERVED'
    except BaseException as exc:
        result['errors'].append(error_record(exc))
    finally:
        if child is not None and not result['worker_joined'] and not result.get('worker_reap_attempted'):
            try:
                reap_once()
            except BaseException as exc:
                result['errors'].append({'worker_reap': error_record(exc)})
                result['status'] = 'FAIL'
        if before is not None:
            try:
                after = source_receipt()
                reports.save('source-after.json', after)
                assert after == before, 'source changed during fixed metadata probe'
                result['source_before_after_equal'] = True
            except BaseException as exc:
                result['errors'].append({'source_after': error_record(exc)})
                result['status'] = 'FAIL'
        result['finished_monotonic'] = time.monotonic()
        result['retained_report_files'] = report_inventory(out)
        result['scope_limits'] = (
            'One unchanged v3 attempt and one subsequent 519-path sweep. '
            'No reconstructed original inline fstat value, product, registry, GUI, network, '
            'retry, setter, pixel claim, or retrospective qualification.')
        reports.save('result.json', result)
        try:
            emit_lossless_reports(out)
        except BaseException as exc:
            result['status'] = 'FAIL'
            result['log_handoff_error'] = error_record(exc)
            reports.save('result.json', result)
        summary = {key: result[key] for key in ('schema', 'scope', 'status',
                   'worker_launches', 'worker_joined', 'product_starts', 'errors')}
        if 'log_handoff_error' in result:
            summary['log_handoff_error'] = result['log_handoff_error']
            summary['actual_worker_result'] = result.get('worker_result')
        print(json.dumps(summary, sort_keys=True, ensure_ascii=True, allow_nan=False), flush=True)
    return 0 if result['status'] == 'METADATA_OBSERVED' else 1


if __name__ == '__main__':
    raise SystemExit(main())
