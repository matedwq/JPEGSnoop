"""One prospective ARM64 mixed-w4 diagnostic on an exact retained EXE pair.

No executable is built, no historical gate is changed, and no qualification
chain is emitted. Every complete result remains DIAGNOSTIC_ONLY / UNRESOLVED.
"""
from __future__ import annotations

import argparse
from collections import Counter
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import shutil
import stat
import struct
import subprocess
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from NativeApplicationTiming import analyze, plan, BLOCKS
from NativeApplicationValidation import counters, public_summary
from P12HistoricalBaseline import input_manifest
import WindowsNativeBatchRegression as batch

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = 'matedwq/JPEGSnoop'
BRANCH = 'P7_Mixed_W4_Diagnostic'
PRODUCER_RUN = 49807169918
PRODUCER_ATTEMPT = 1
PRODUCER_JOB = 153454237638
PRODUCER_HEAD = '94077311ba485d235407f681093cbe6f2c3679c4'
PRODUCER_TREE = 'eddefe7c833a24730cadf940bc1eb373d1c6f21b'
ARTIFACT_ID = 17009591225
ARTIFACT_BYTES = 68793366
ARTIFACT_SHA256 = 'beb77f06d1064a9f727d96fa5c53fd85f882f706706c7d9cc33ff2842dd6494e'
EXECUTABLES = {
    'reference': {'member': 'evidence/reference/LegacyForensic.exe', 'bytes': 5563904,
                  'sha256': '670b03fe16c117c70f7be302a00c9c2a51a6105bebf6e8e911a81c4b80f70497'},
    'candidate': {'member': 'build/NativeApplicationBatchCli.exe', 'bytes': 2213888,
                  'sha256': 'b0f35e41ae5a6d37b9794e95cfb87a79c28fc9861aa8c69f9ea1675dabc1650f'},
}
PROFILES = ('png', 'webp', 'tiff_graph_complete', 'bmp', 'gif', 'psd_complete',
            'psb_complete', 'psd_partial', 'tiff_graph_partial')
MIXED_IDENTITY = {'bytes': 247830, 'sha256': '4cdc62aec6ccb54f8bc47bf6423bcf354a44df6e1bede387fe596ff8f8418be0'}
PREFIX = b'MIXED-INPUT-BEGIN\0'
SEPARATOR = b'\0MIXED-INPUT-SEPARATOR\0'
COUNT = 96
REPEATS = 4
WORKERS = 4
MEMORY_LIMIT = 768 * 1024**2
PROCESS_LIMIT_SECONDS = 300
PHASE_LIMIT_SECONDS = 600
EXPECTED_INVOCATIONS = 144
NEW_FILES = {
    'tests/P7MixedW4Diagnostic.py',
    '.github/workflows/p7-mixed-w4-diagnostic.yml',
    'docs/P7_MIXED_W4_DIAGNOSTIC.md',
}


def identity(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def file_identity(path):
    return identity(path.read_bytes())


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def git(*arguments):
    return subprocess.check_output(['git', *arguments], cwd=ROOT, text=True).strip()


def api(path, token):
    request = urllib.request.Request('https://api.github.com/repos/' + REPOSITORY + path,
        headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
                 'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'JPEGSnoop-mixed-w4-diagnostic'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def download(root):
    token = os.environ['GITHUB_TOKEN']
    run = api('/actions/runs/' + str(PRODUCER_RUN), token)
    assert run['id'] == PRODUCER_RUN and run['run_attempt'] == PRODUCER_ATTEMPT
    assert run['head_sha'] == PRODUCER_HEAD and run['head_branch'] == 'P7_Final_Candidate'
    assert run['event'] == 'push' and run['repository']['full_name'] == REPOSITORY
    assert run['head_commit']['id'] == PRODUCER_HEAD and run['head_commit']['tree_id'] == PRODUCER_TREE
    # Other final-workflow jobs may still be running. Only this artifact's
    # actual producer job must have completed; its original failure is retained.
    job = api('/actions/jobs/' + str(PRODUCER_JOB), token)
    assert job['id'] == PRODUCER_JOB and job['run_id'] == PRODUCER_RUN
    assert job['status'] == 'completed' and job['conclusion'] == 'failure'
    assert job['name'] == 'native_ownership / native (windows-11-arm, ARM64, arm64, arm64)'
    artifact = api('/actions/artifacts/' + str(ARTIFACT_ID), token)
    assert artifact['id'] == ARTIFACT_ID and artifact['expired'] is False
    assert artifact['name'] == 'native-application-ownership-ARM64'
    assert artifact['size_in_bytes'] == ARTIFACT_BYTES
    assert artifact['digest'] == 'sha256:' + ARTIFACT_SHA256
    assert artifact['workflow_run']['id'] == PRODUCER_RUN
    assert artifact['workflow_run']['head_sha'] == PRODUCER_HEAD
    assert artifact['workflow_run']['head_branch'] == 'P7_Final_Candidate'
    for name, value in (('retained-run.json', run), ('retained-job.json', job),
                        ('retained-artifact.json', artifact)):
        save(root / name, value)

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, request, response, code, message, headers, new_url):
            return None
    request = urllib.request.Request(
        f'https://api.github.com/repos/{REPOSITORY}/actions/artifacts/{ARTIFACT_ID}/zip',
        headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
                 'X-GitHub-Api-Version': '2022-11-28'})
    try:
        response = urllib.request.build_opener(NoRedirect).open(request, timeout=30)
    except urllib.error.HTTPError as error:
        assert error.code == 302, ('Expected artifact storage redirect', error.code)
        location = error.headers['Location']
        error.close()
    else:
        response.close()
        raise AssertionError('Expected artifact storage redirect')
    address = urllib.parse.urlsplit(location)
    assert address.scheme == 'https' and not address.username and not address.password
    assert address.hostname and (address.hostname.endswith('.blob.core.windows.net') or
                                 address.hostname.endswith('.githubusercontent.com'))
    archive = root / 'retained-ownership.zip'
    count = 0
    # The GitHub credential is never forwarded to signed artifact storage.
    with urllib.request.urlopen(location, timeout=30) as response, archive.open('xb') as target:
        while chunk := response.read(1024**2):
            count += len(chunk)
            assert count <= ARTIFACT_BYTES
            target.write(chunk)
    assert file_identity(archive) == {'bytes': ARTIFACT_BYTES, 'sha256': ARTIFACT_SHA256}
    return archive


def current_sources(expected):
    tracked = {name for name in git('ls-files', '-z').split('\0') if name}
    assert set(expected).issubset(tracked)
    assert tracked - set(expected) == NEW_FILES, 'Only three diagnostic files may be added'
    actual = {name: file_identity(ROOT / name) for name in expected}
    assert actual == expected, 'Retained source or original timing methods changed'
    return {'producer_sources': actual,
            'diagnostic_files': {name: file_identity(ROOT / name) for name in sorted(NEW_FILES)},
            'diagnostic_head': git('rev-parse', 'HEAD'),
            'diagnostic_tree': git('rev-parse', 'HEAD^{tree}')}


def prepare(archive, root):
    assert file_identity(archive) == {'bytes': ARTIFACT_BYTES, 'sha256': ARTIFACT_SHA256}
    retained = root / 'retained'
    retained.mkdir()
    proof = {'producer_run': PRODUCER_RUN, 'producer_attempt': PRODUCER_ATTEMPT,
             'producer_job': PRODUCER_JOB, 'producer_head': PRODUCER_HEAD,
             'producer_tree': PRODUCER_TREE, 'artifact_id': ARTIFACT_ID,
             'archive': file_identity(archive), 'executables': {}, 'payloads': {}}
    context = {'repository': REPOSITORY, 'run_id': str(PRODUCER_RUN),
               'run_attempt': str(PRODUCER_ATTEMPT), 'source_sha': PRODUCER_HEAD}
    with zipfile.ZipFile(archive) as bundle:
        members = bundle.infolist()
        assert len(members) == len({row.filename for row in members})
        assert sum(row.file_size for row in members) < 1024**3
        for row in members:
            path = PurePosixPath(row.filename)
            assert not path.is_absolute() and '..' not in path.parts
            assert '\\' not in row.filename and ':' not in row.filename
            assert not stat.S_ISLNK(row.external_attr >> 16)
        assert bundle.testzip() is None
        proof['zip_members'] = len(members)
        proof['all_member_crcs_verified'] = True
        records = {}
        for name in ('qualification/before.json', 'qualification/after.json',
                     'evidence/report.json', 'mixed-codec-timing.json'):
            raw = bundle.read(name)
            records[name] = json.loads(raw)
            target = retained / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        before, after = records['qualification/before.json'], records['qualification/after.json']
        assert before['schema'] == after['schema'] == 1
        assert before['context'] == after['context'] == context
        assert before['lane'] == after['lane'] == 'ARM64'
        assert before['status'] == 'BOUND_BEFORE_BUILD' and after['status'] == 'BLOCKED'
        assert after['previous_job_status'] == 'failure'
        assert before['time_ns'] < after['time_ns']
        assert after['before'] == identity(bundle.read('qualification/before.json'))
        assert before['sources'] == after['sources'] and len(before['sources']) == 860
        proof['source_binding'] = current_sources(before['sources'])
        owner, mixed = records['evidence/report.json'], records['mixed-codec-timing.json']
        native = owner['native_windows']
        assert owner['status'] == native['product_native_validation']['status'] == 'PASS'
        assert owner['release_ready'] is False and native['binary']['architecture'] == 'ARM64'
        assert native['reference']['pin'] == 'a3b71686340c479512bf4e1a47ba5fc873fcc6d7'
        assert mixed['architecture'] == 'ARM64' and mixed['status'] == 'REVIEW'
        assert mixed['ownership_report_sha256'] == identity(bundle.read('evidence/report.json'))['sha256']
        assert mixed['harnesses'] == {role: row['sha256'] for role, row in EXECUTABLES.items()}
        assert mixed['plan'] == {'blocks': 8, 'complete_processes_per_observation': 4,
            'workers': [1, 4], 'auto_repair': True, 'slowdown_limit': 1.05,
            'same_binary_spread_limit': 1.05}
        assert mixed['cases']['mixed-repair1-w1']['status'] == 'PASS'
        old = mixed['cases']['mixed-repair1-w4']
        assert old['status'] == 'REVIEW_CONTROL_BIAS'
        assert old['slowdown_gate_pass'] is True and old['control_gate_pass'] is False
        actual = analyze(old['blocks'])
        assert all(old[key] == value for key, value in actual.items())
        proof['retained_mixed_w4_analysis'] = actual
        proof['retained_ownership_status'] = owner['status']
        proof['retained_qualification_status'] = after['status']
        proof['retained_qualification_errors'] = after['errors']
        tools = {}
        for role, row in EXECUTABLES.items():
            raw = bundle.read(row['member'])
            expected = {key: row[key] for key in ('bytes', 'sha256')}
            assert identity(raw) == expected and raw[:2] == b'MZ'
            pe, = struct.unpack_from('<I', raw, 60)
            assert raw[pe:pe + 4] == b'PE\0\0'
            assert struct.unpack_from('<H', raw, pe + 4)[0] == 0xaa64
            assert struct.unpack_from('<H', raw, pe + 24)[0] == 0x20b
            recorded = native['reference']['exe'] if role == 'reference' else native['binary']
            assert all(recorded[key] == value for key, value in expected.items())
            name = 'LegacyForensic' if role == 'reference' else 'NativeApplicationBatchCli'
            assert after['binaries'][name]['identity'] == expected
            assert after['binaries'][name]['retained_path'] == row['member']
            target = retained / PurePosixPath(row['member']).name
            target.write_bytes(raw)
            tools[role] = target.resolve()
            proof['executables'][role] = {'member': row['member'], **expected}

        fixture = mixed['fixture']
        assert fixture['profiles'] == list(PROFILES) and fixture['count'] == 24
        expected_inputs = {f'mixed{index:04}.bin': MIXED_IDENTITY for index in range(24)}
        assert fixture['inputs'] == expected_inputs
        streams = fixture['streams']['mixed0000.bin']
        assert [row['profile'] for row in streams] == list(PROFILES)
        assert fixture['streams'] == {name: streams for name in expected_inputs}
        rebuilt = bytearray(PREFIX)
        for label, stream in zip(PROFILES, streams):
            member = f'evidence/product-validation/{label}/inputs/{label}.bin'
            wrapped = bundle.read(member)
            source = native['product_native_validation']['cases'][label]
            assert source['status'] == 'PASS'
            assert source['inputs'] == {label + '.bin': identity(wrapped)}
            payload = wrapped[6:6 + stream['bytes']]
            assert wrapped == b'PREFIX' + payload + b'GAP' + payload
            assert identity(payload) == {key: stream[key] for key in ('bytes', 'sha256')}
            assert stream['offset'] == len(rebuilt) and stream['format'] == label.split('_')[0].upper()
            rebuilt.extend(payload)
            rebuilt.extend(SEPARATOR)
            (retained / (label + '-source.bin')).write_bytes(wrapped)
            proof['payloads'][label] = {'member': member, 'wrapper': identity(wrapped),
                                       'payload': identity(payload), 'offset': stream['offset']}
        assert identity(rebuilt) == MIXED_IDENTITY
        assert fixture['input_bytes'] == 24 * len(rebuilt)
        assert fixture['expected_files'] == 24 * len(PROFILES)
        proof['all_24_retained_inputs_reconstructed_exactly'] = True
    source = root / 'inputs'
    source.mkdir()
    for index in range(COUNT):
        (source / f'mixed{index:04}.bin').write_bytes(rebuilt)
    inputs = input_manifest(source)
    assert inputs == {f'mixed{index:04}.bin': MIXED_IDENTITY for index in range(COUNT)}
    current_fixture = {'inputs': inputs, 'streams': {name: streams for name in inputs},
                       'profiles': list(PROFILES), 'count': COUNT,
                       'expected_files': COUNT * len(PROFILES), 'input_bytes': COUNT * len(rebuilt)}
    proof['fixture'] = current_fixture
    save(root / 'retained-binding.json', proof)
    return tools, source, proof


def fixed_plan(proof):
    assert BLOCKS == 8 and REPEATS == 4 and COUNT == 96
    schedule = [{'block': block, 'position': position, 'role': role, 'repetition': repetition}
                for block in range(-1, BLOCKS)
                for position, role in enumerate(plan(block))
                for repetition in range(REPEATS)]
    assert len(schedule) == EXPECTED_INVOCATIONS
    return {'status': 'PROSPECTIVE_FIXED_DIAGNOSTIC_PLAN', 'acceptance': 'UNRESOLVED',
        'release_ready': False, 'architecture': 'ARM64', 'workers': WORKERS,
        'formats': '*', 'auto_repair': True, 'repair_existing': False,
        'input_files': COUNT, 'input_bytes': proof['fixture']['input_bytes'],
        'exports_per_process': COUNT * len(PROFILES),
        'measured_blocks': BLOCKS, 'complete_processes_per_observation': REPEATS,
        'warmup_processes': 16, 'measured_processes': 128, 'total_processes': len(schedule),
        'phase_limit_seconds': PHASE_LIMIT_SECONDS, 'process_limit_seconds': PROCESS_LIMIT_SECONDS,
        'memory_limit_bytes': MEMORY_LIMIT,
        'analysis': {'function': 'NativeApplicationTiming.analyze', 'slowdown_limit': 1.05,
                     'same_binary_spread_limit': 1.05,
                     'source': proof['source_binding']['producer_sources']['tests/NativeApplicationTiming.py']},
        'cpu_scope': 'Descriptive only; queried after exit and after both old wall intervals stop, on the original Popen handle',
        'phase_scope': 'All 144 processes plus their exact output/input/log verification and per-process evidence retention; download and preparation excluded',
        'schedule': schedule, 'diagnostic_helper': file_identity(ROOT / 'tests/P7MixedW4Diagnostic.py')}


class Deadline:
    def __init__(self):
        self.started = time.perf_counter()
        self.end = self.started + PHASE_LIMIT_SECONDS

    def check(self):
        if time.perf_counter() > self.end:
            raise TimeoutError('The single fixed 600-second diagnostic phase is exhausted')


class CpuTimes:
    """Initialized outside all scored intervals; called only after process exit."""
    def __init__(self):
        self.api = ctypes.WinDLL('kernel32', use_last_error=True)
        self.api.GetProcessId.argtypes = [wintypes.HANDLE]
        self.api.GetProcessId.restype = wintypes.DWORD
        self.api.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        self.api.GetExitCodeProcess.restype = wintypes.BOOL
        self.api.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        self.api.GetProcessTimes.restype = wintypes.BOOL

    def read(self, process):
        assert process.returncode is not None, 'No live-process exit FILETIME may be read'
        handle = int(process._handle)
        pid = self.api.GetProcessId(handle)
        if not pid:
            raise ctypes.WinError(ctypes.get_last_error())
        assert pid == process.pid
        code = wintypes.DWORD()
        if not self.api.GetExitCodeProcess(handle, ctypes.byref(code)):
            raise ctypes.WinError(ctypes.get_last_error())
        assert code.value == process.returncode == 0
        values = [wintypes.FILETIME() for _ in range(4)]
        if not self.api.GetProcessTimes(handle, *(ctypes.byref(value) for value in values)):
            raise ctypes.WinError(ctypes.get_last_error())
        raw = {name: {'low': int(value.dwLowDateTime), 'high': int(value.dwHighDateTime),
                     'ticks_100ns': (int(value.dwHighDateTime) << 32) | int(value.dwLowDateTime)}
               for name, value in zip(('creation', 'exit', 'kernel', 'user'), values)}
        assert raw['creation']['ticks_100ns'] > 0
        assert raw['exit']['ticks_100ns'] >= raw['creation']['ticks_100ns']
        kernel = raw['kernel']['ticks_100ns'] / 10_000_000
        user = raw['user']['ticks_100ns'] / 10_000_000
        return {'pid': pid, 'original_popen_handle': handle, 'exit_code': int(code.value), 'normal_exit': True,
                'filetimes': raw, 'kernel_cpu_seconds': kernel, 'user_cpu_seconds': user,
                'cpu_seconds': kernel + user,
                'creation_to_exit_seconds': (raw['exit']['ticks_100ns'] - raw['creation']['ticks_100ns']) / 10_000_000,
                'after_old_wall_intervals': True, 'before_original_handle_close': True}


def invoke_retained(exe, source, destination, evidence, deadline, cpu, child_env):
    """Keep both old clock boundaries and PIPEs; retain Popen for final CPU read.

    The command, memory loop, completion, status read and checks below follow
    WindowsNativeBatchRegression.invoke/run_with_windows_memory. No existing
    collector is patched. Only the global phase bound is added inside polling.
    """
    metrics = {}
    process = None
    raw = {'normal_exit': False}
    stdout = stderr = b''
    communicated = False
    started = time.perf_counter()  # Same outer start as mixed.run_invocation.
    try:
        destination.mkdir(parents=True, exist_ok=True)
        output, logs = destination / 'EXTRACTED', destination / 'logs'
        output.mkdir(exist_ok=True)
        logs.mkdir(exist_ok=True)
        status_path = destination / 'native_status.txt'
        command = [str(exe), str(source), str(logs), str(output), '*', str(WORKERS),
                   '1', '0', str(status_path)]

        class ProcessMemory(ctypes.Structure):
            _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in ('PeakWorkingSetSize', 'WorkingSetSize',
                    'QuotaPeakPagedPoolUsage', 'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
                    'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage', 'PrivateUsage')]
        psapi = ctypes.WinDLL('psapi', use_last_error=True)
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessMemory), wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        metrics.update(peak_private_bytes=0, peak_working_set_bytes=0, peak_pagefile_bytes=0,
                       samples=0, private_limit_bytes=MEMORY_LIMIT)
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=child_env)
        process_started = time.perf_counter()  # Same post-Popen start as old memory runner.
        raw.update(pid=process.pid, original_popen_handle=int(process._handle))
        while process.poll() is None:
            memory = ProcessMemory()
            memory.cb = ctypes.sizeof(memory)
            if psapi.GetProcessMemoryInfo(int(process._handle), ctypes.byref(memory), memory.cb):
                metrics['samples'] += 1
                metrics['peak_private_bytes'] = max(metrics['peak_private_bytes'], int(memory.PrivateUsage))
                metrics['peak_working_set_bytes'] = max(metrics['peak_working_set_bytes'], int(memory.PeakWorkingSetSize))
                metrics['peak_pagefile_bytes'] = max(metrics['peak_pagefile_bytes'], int(memory.PeakPagefileUsage))
                assert max(metrics['peak_private_bytes'], metrics['peak_pagefile_bytes']) <= MEMORY_LIMIT
            else:
                error = ctypes.get_last_error()
                if process.poll() is None:
                    raise ctypes.WinError(error)
                raw['memory_sampling_exit_race'] = {'win32_error': error, 'returncode': process.returncode}
            now = time.perf_counter()
            if now - process_started > PROCESS_LIMIT_SECONDS:
                raise subprocess.TimeoutExpired(command, PROCESS_LIMIT_SECONDS)
            if now > deadline.end:
                raise TimeoutError('The single fixed 600-second diagnostic phase is exhausted')
            time.sleep(0.01)
        stdout, stderr = process.communicate()
        communicated = True
        metrics['elapsed_seconds'] = time.perf_counter() - process_started
        assert metrics['samples'] > 0
        completed = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
        status = status_path.read_text(encoding='utf-8') if status_path.exists() else '(no native status file)'
        assert completed.returncode == 0, (completed.returncode, status, stdout, stderr)
        configured = f'NATIVE_DEFAULTS min={batch.MIN_BYTES} max={batch.MAX_BYTES} configured_workers=1 requested_workers={WORKERS}'
        assert configured in status
        assert 'NATIVE_BATCH_SUCCESS' in status
        assert not (output / 'DIAGNOSTICS').exists()
        assert not list(output.rglob('*.jsonl'))
        assert f'Batch workers: requested {WORKERS}, started ' in status
        seconds = time.perf_counter() - started  # Same outer stop, before any CPU API.
        raw.update(seconds=seconds, process_seconds=metrics['elapsed_seconds'],
                   memory=metrics, command=command, popen_returncode=process.returncode)
        raw['cpu'] = cpu.read(process)
        assert raw['cpu']['original_popen_handle'] == raw['original_popen_handle']
        raw['normal_exit'] = True
        return output, logs, status, raw
    except BaseException:
        raw['error'] = traceback.format_exc()
        if process is not None:
            if process.poll() is None:
                process.kill()
            if not communicated:
                stdout, stderr = process.communicate()
            raw['cleanup_returncode'] = process.returncode
        raise
    finally:
        raw['memory'] = metrics
        raw['stdout'] = identity(stdout)
        raw['stderr'] = identity(stderr)
        (evidence / 'stdout.bin').write_bytes(stdout)
        (evidence / 'stderr.bin').write_bytes(stderr)
        save(evidence / 'process.json', raw)
        # Popen remains in this function until after the exited-process CPU
        # query. No OpenProcess lookup, duplicate handle or product observer.


def observe(exe, source, destination, evidence, fixture, role, deadline, cpu, child_env):
    evidence.mkdir(parents=True, exist_ok=False)
    deadline.check()
    out, logs, status, raw = invoke_retained(exe, source, destination, evidence, deadline, cpu, child_env)
    files = batch.native_manifest(out, list(source.glob('*.bin')))
    wanted = Counter((name, (stream['offset'],), stream['format'], stream['bytes'], stream['sha256'])
                     for name, streams in fixture['streams'].items() for stream in streams)
    assert Counter(batch.manifest_key(row) for row in files) == wanted
    assert len(files) == fixture['expected_files'] == 864
    all_outputs = input_manifest(out)
    assert input_manifest(source) == fixture['inputs']
    assert f'Batch workers: requested {WORKERS}, started {WORKERS}, input files {COUNT}' in status
    log_manifest = input_manifest(logs)
    assert len(log_manifest) == COUNT
    summary = public_summary(status)
    shutil.copyfile(destination / 'native_status.txt', evidence / 'native_status.txt')
    shutil.copytree(logs, evidence / 'logs')
    save(evidence / 'outputs.json', files)
    save(evidence / 'all-outputs.json', all_outputs)
    save(evidence / 'public-logs.json', log_manifest)
    save(evidence / 'semantic-summary.json', summary)
    one = {'seconds': raw['seconds'], 'process_seconds': raw['process_seconds'],
           'memory': raw['memory'], 'cpu': raw['cpu'], 'normal_exit': raw['normal_exit'],
           'exact_outputs_checked': True, 'outputs': len(files),
           'output_manifest': file_identity(evidence / 'outputs.json'),
           'all_output_manifest': file_identity(evidence / 'all-outputs.json'),
           'log_manifest': file_identity(evidence / 'public-logs.json'),
           'semantic_summary': file_identity(evidence / 'semantic-summary.json'),
           'raw_process': file_identity(evidence / 'process.json'),
           'native_status': file_identity(evidence / 'native_status.txt')}
    if role == 'candidate':
        stats = counters(status)
        assert stats['requests'] == 864 and stats['complete'] > 0 and stats['fallbacks'] > 0
        assert stats['failed'] == 0 and 1 <= stats['maximum_native'] <= WORKERS
        assert stats['admitted'] == stats['complete'] + stats['partial'] + stats['failed']
        assert stats['requests'] == stats['admitted'] + stats['unavailable']
        assert stats['fallbacks'] == stats['partial'] + stats['unavailable'] + stats['failed']
        one['statistics'] = stats  # Keep every actual count; no normalization.
    save(evidence / 'observation.json', one)
    shutil.rmtree(destination)
    deadline.check()
    return one, files, all_outputs, log_manifest, summary


def run(root):
    assert os.name == 'nt' and platform.machine().lower() == 'arm64'
    assert os.environ['GITHUB_REPOSITORY'] == REPOSITORY
    assert os.environ['GITHUB_REF'] == 'refs/heads/' + BRANCH
    assert os.environ['GITHUB_RUN_ATTEMPT'] == '1'
    assert os.environ['GITHUB_SHA'] == git('rev-parse', 'HEAD')
    assert not git('diff', '--name-only', 'HEAD'), 'Fresh diagnostic source must be unchanged'
    child_env = dict(os.environ)
    assert 'JPEGSNOOP_TEST_VALIDATION_EVIDENCE' not in child_env
    child_env.pop('GITHUB_TOKEN', None)
    result = {'status': 'INCOMPLETE_DIAGNOSTIC', 'acceptance': 'UNRESOLVED',
              'release_ready': False, 'architecture': 'ARM64', 'blocks': [], 'warmup': [],
              'consumer_context': {name: os.environ[name] for name in
                  ('GITHUB_REPOSITORY', 'GITHUB_SHA', 'GITHUB_RUN_ID', 'GITHUB_RUN_ATTEMPT')},
              'host': platform.platform(), 'completed_processes': 0}
    report = root / 'report.json'
    deadline = None
    try:
        archive = download(root)
        tools, source, proof = prepare(archive, root)
        save(root / 'plan.json', fixed_plan(proof))
        result['plan'] = file_identity(root / 'plan.json')
        result['retained_binding'] = file_identity(root / 'retained-binding.json')
        result['original_mixed_w4_analysis'] = proof['retained_mixed_w4_analysis']
        save(report, result)
        cpu = CpuTimes()
        expected = None
        deadline = Deadline()
        result['phase_started_perf_counter'] = deadline.started
        result['phase_deadline_perf_counter'] = deadline.end
        save(report, result)
        for block in range(-1, BLOCKS):
            rows = []
            if block < 0:
                result['warmup'] = rows
            else:
                result['blocks'].append(rows)
            for position, role in enumerate(plan(block)):
                row = {'role': role, 'position': position, 'seconds': 0.0, 'invocations': []}
                rows.append(row)
                for repetition in range(REPEATS):
                    deadline.check()
                    evidence = root / 'observations' / f'block{block}' / f'{position}-{role}-{repetition}'
                    one, files, all_outputs, logs, summary = observe(tools[role], source, root / 'replayed-path',
                        evidence, proof['fixture'], role, deadline, cpu, child_env)
                    current = (files, all_outputs, logs, summary)
                    if expected is None:
                        expected = current
                    assert current == expected, 'Exact exports/public log bytes/semantic counts changed'
                    one['evidence'] = evidence.relative_to(root).as_posix()
                    row['invocations'].append(one)
                    row['seconds'] = sum(value['seconds'] for value in row['invocations'])
                    result['completed_processes'] += 1
                    result['phase_seconds'] = time.perf_counter() - deadline.started
                    save(report, result)
                    deadline.check()
                print('Mixed w4 diagnostic', block, position, role, row['seconds'], flush=True)
        assert result['completed_processes'] == EXPECTED_INVOCATIONS
        result['analysis_descriptive_only'] = analyze(result['blocks'])
        result['source_after'] = current_sources(proof['source_binding']['producer_sources'])
        assert result['source_after'] == proof['source_binding']
        assert not git('diff', '--name-only', 'HEAD')
        result['executables_after'] = {role: file_identity(exe) for role, exe in tools.items()}
        assert result['executables_after'] == {
            role: {key: value[key] for key in ('bytes', 'sha256')}
            for role, value in EXECUTABLES.items()}
        deadline.check()
        result['phase_seconds'] = time.perf_counter() - deadline.started
        result['status'] = 'DIAGNOSTIC_ONLY'
    except BaseException:
        result['error'] = traceback.format_exc()
        if deadline is not None:
            result['phase_seconds_at_failure'] = time.perf_counter() - deadline.started
        raise
    finally:
        save(report, result)
    print(json.dumps({key: result[key] for key in ('status', 'acceptance', 'release_ready',
        'completed_processes', 'phase_seconds', 'analysis_descriptive_only')}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('run', 'preflight'))
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--archive', type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    if args.action == 'run':
        assert args.archive is None, 'Live run downloads only the fixed approved artifact'
        run(root)
    else:
        assert args.archive is not None
        _, _, proof = prepare(args.archive.resolve(), root)
        value = fixed_plan(proof)
        save(root / 'plan.json', value)
        save(root / 'preflight.json', {'status': 'LOCAL_SYNTAX_AND_FIXTURE_BINDING_ONLY',
            'windows_processes_executed': 0, 'api_metadata_queried': False,
            'plan': file_identity(root / 'plan.json'),
            'retained_binding': file_identity(root / 'retained-binding.json'),
            'total_processes_planned': value['total_processes']})
        print('Local fixture binding verified; no Windows process or timing was executed')


if __name__ == '__main__':
    main()
