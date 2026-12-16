"""One fixed per-profile diagnostic on retained ownership binaries.

This does not qualify performance. A complete run remains DIAGNOSTIC_ONLY with
acceptance UNRESOLVED and release_ready false. No product binary is rebuilt.
"""
from __future__ import annotations

import argparse
from collections import Counter
import ctypes
from ctypes import wintypes
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import stat
import statistics
import struct
import subprocess
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile

# Only the existing byte-manifest / semantic-counter readers are reused. No
# fixture generator, Pillow encoder, timing qualification, or product observer
# is invoked by this diagnostic.
from NativeApplicationValidation import counters, public_summary
from P12HistoricalBaseline import input_manifest
import WindowsNativeBatchRegression as batch

REPOSITORY = 'matedwq/JPEGSnoop'
OWNERSHIP_RUN = 49768009688
OWNERSHIP_HEAD = '8d91e40e5f1e3d0b25efbe19b2df0df256392dbd'
OWNERSHIP_BRANCH = 'P7_Ownership_Cli_Version'
BASE_TREE = 'd0ec1199db8a2e33e203a5e93d1b25d39fccb486'
REFERENCE_PIN = 'a3b71686340c479512bf4e1a47ba5fc873fcc6d7'
ARTIFACTS = {
    'x64': {
        'id': 16985895563, 'bytes': 68705122,
        'sha256': 'b3cf7ca1d83dd4e29c6fdfd353a4e13f8ec53024fee8153e839411df9f259cbb',
        'reference': {'bytes': 4769792, 'sha256': '4a1a1d89c8da615d52079633220add152064436e6966eda66c1f37ad80eb5770'},
        'candidate': {'bytes': 2156544, 'sha256': '8dd6e1b22a143b90e905507972fc961fb6459a1f38622b98ac2f1724451a69ea'},
    },
    'ARM64': {
        'id': 16985719917, 'bytes': 68687047,
        'sha256': '42d7ab47fb2859ca8610d8b73b04f596c2ee28f969a8ab365f998a671083322c',
        'reference': {'bytes': 5563904, 'sha256': '92beca1b07f70db5d9a69a360f7baa863f0cc4358373987e3cadcdb401a75ff5'},
        'candidate': {'bytes': 2212352, 'sha256': 'd0328929fe30467d81a26fe7dfbad20f5af4a25f2525ed7a744876dbe1df9e32'},
    },
}
PROFILES = (
    'png', 'webp', 'tiff_graph_complete', 'bmp', 'gif', 'psd_complete',
    'psb_complete', 'psd_partial', 'tiff_graph_partial',
)
PAYLOADS = {
    'png': (23188, '4e6547170eb0fd3e65082cafed1e0ec5d6855653bb2bba5346a8a04b1b20189e'),
    'webp': (23152, '0075987c4cc2eb6d1d7d8b97221067c74240c1bbb8c0482b32f271cf7600a2ff'),
    'tiff_graph_complete': (28076, '9ddf4fb2f1731c3838b3debd4e9949d7f74d3450275f8550311c9d9c5993a91c'),
    'bmp': (23094, 'ed2c11b3c81e1f8e3f70e497f61eafeb70faf64738fe7dab81da54682229ed89'),
    'gif': (11289, '9c52ff70eed4aa3fefbbb04d19c075b1938b2cc1fd72a1b165c10dc619199744'),
    'psd_complete': (36904, 'e45c6f259b5aad066347cdf56e0a21a7e190d805f7f91ddbb04ea748cae5d2eb'),
    'psb_complete': (36908, 'fd06c851ea84a12b09047a20223e98298801a77be61f568d0d299dbbd3a481a7'),
    'psd_partial': (36906, 'aa4dfd795ba3af67bf8d58c717324c968de9f1dd83782f9caee149c95c7f9293'),
    'tiff_graph_partial': (28088, '2c1d3404c6d9f46df8622dc2a75862513e76ebcacac2fafb37e242deb6d1ccaa'),
}
PREFIX = b'MIXED-INPUT-BEGIN\0'
SEPARATOR = b'\0MIXED-INPUT-SEPARATOR\0'
COUNT = 24
REPEATS = 4
BLOCKS = (
    ('warmup', ('candidate', 'reference', 'reference', 'candidate')),
    ('measured-0', ('reference', 'candidate', 'candidate', 'reference')),
    ('measured-1', ('candidate', 'reference', 'reference', 'candidate')),
)
INVOCATIONS = len(PROFILES) * len(BLOCKS) * 4 * REPEATS
MEMORY_LIMIT = 768 * 1024**2
TIMEOUT = 300
MIXED_IDENTITY = {'bytes': 247830, 'sha256': '4cdc62aec6ccb54f8bc47bf6423bcf354a44df6e1bede387fe596ff8f8418be0'}
ROOT = Path(__file__).resolve().parents[1]


def identity(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def api(path, token):
    request = urllib.request.Request('https://api.github.com/repos/' + REPOSITORY + path,
        headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
                 'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'JPEGSnoop-profile-diagnostic'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def download(arch, root):
    expected = ARTIFACTS[arch]
    assert expected is not None, 'Completed ownership artifact identity has not been approved'
    token = os.environ['GITHUB_TOKEN']
    run = api('/actions/runs/' + str(OWNERSHIP_RUN), token)
    assert run['id'] == OWNERSHIP_RUN and run['head_sha'] == OWNERSHIP_HEAD
    assert run['head_branch'] == OWNERSHIP_BRANCH and run['status'] == 'completed'
    assert run['run_attempt'] == 1 and run['event'] == 'push'
    assert run['repository']['full_name'] == REPOSITORY
    artifact = api('/actions/artifacts/' + str(expected['id']), token)
    assert artifact['id'] == expected['id'] and not artifact['expired']
    assert artifact['name'] == 'native-application-ownership-' + arch
    assert artifact['size_in_bytes'] == expected['bytes']
    assert artifact['digest'] == 'sha256:' + expected['sha256']
    assert artifact['workflow_run']['id'] == OWNERSHIP_RUN
    assert artifact['workflow_run']['head_sha'] == OWNERSHIP_HEAD
    assert artifact['workflow_run']['head_branch'] == OWNERSHIP_BRANCH
    save(root / 'retained-run.json', run)
    save(root / 'retained-artifact.json', artifact)

    # Do not forward the GitHub credential to the signed storage redirect.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, request, response, code, message, headers, new_url):
            return None
    request = urllib.request.Request(
        f'https://api.github.com/repos/{REPOSITORY}/actions/artifacts/{expected["id"]}/zip',
        headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
                 'X-GitHub-Api-Version': '2022-11-28'})
    try:
        response = urllib.request.build_opener(NoRedirect).open(request, timeout=30)
    except urllib.error.HTTPError as error:
        assert error.code == 302, ('Artifact redirect failed', error.code)
        location = error.headers['Location']
        error.close()
    else:
        response.close()
        raise AssertionError('Expected the documented artifact storage redirect')
    address = urllib.parse.urlsplit(location)
    assert address.scheme == 'https' and not address.username and not address.password
    assert address.hostname and (address.hostname.endswith('.blob.core.windows.net') or
                                 address.hostname.endswith('.githubusercontent.com'))
    target = root / 'retained-ownership.zip'
    count = 0
    with urllib.request.urlopen(location, timeout=30) as response, target.open('xb') as stream:
        while chunk := response.read(1024**2):
            count += len(chunk)
            assert count <= expected['bytes'], 'Artifact exceeds its fixed size'
            stream.write(chunk)
    assert identity(target.read_bytes()) == {'bytes': expected['bytes'], 'sha256': expected['sha256']}
    return target


def pe_machine(raw):
    assert raw[:2] == b'MZ'
    position, = struct.unpack_from('<I', raw, 0x3c)
    assert raw[position:position + 4] == b'PE\0\0'
    assert struct.unpack_from('<H', raw, position + 24)[0] == 0x20b
    return struct.unpack_from('<H', raw, position + 4)[0]


def prepare(archive, arch, root):
    expected = ARTIFACTS[arch]
    assert expected is not None
    assert identity(archive.read_bytes()) == {'bytes': expected['bytes'], 'sha256': expected['sha256']}
    proof = {'ownership_run': OWNERSHIP_RUN, 'ownership_head': OWNERSHIP_HEAD,
             'base_tree': BASE_TREE, 'artifact': expected, 'payloads': {}, 'executables': {}}
    tools, payloads = {}, {}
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
        proof['zip_crc_verified'] = True
        ownership_raw = bundle.read('evidence/report.json')
        ownership = json.loads(ownership_raw)
        native = ownership['native_windows']
        assert ownership['status'] == native['product_native_validation']['status'] == 'PASS'
        assert native['reference']['pin'] == REFERENCE_PIN and native['binary']['architecture'] == arch
        assert native['reference']['exe'] == expected['reference']
        assert all(native['binary'][key] == value for key, value in expected['candidate'].items())
        mixed_raw = bundle.read('mixed-codec-timing.json')
        mixed = json.loads(mixed_raw)
        timing_raw = bundle.read('timing-control.json')
        timing = json.loads(timing_raw)
        assert mixed['status'] == 'REVIEW' and mixed['architecture'] == arch
        assert mixed['ownership_report_sha256'] == identity(ownership_raw)['sha256']
        assert mixed['harnesses'] == {role: expected[role]['sha256'] for role in ('reference', 'candidate')}
        assert timing['architecture'] == arch and timing['ownership_report_sha256'] == mixed['ownership_report_sha256']
        assert timing['harnesses'] == mixed['harnesses']
        retained = root / 'retained'
        retained.mkdir()
        for name, raw in (('ownership.json', ownership_raw), ('mixed-codec-timing.json', mixed_raw),
                          ('timing-control.json', timing_raw)):
            (retained / name).write_bytes(raw)
        proof['original_timing_verdicts'] = {
            'mixed': {key: {field: row[field] for field in ('status', 'slowdown_gate_pass',
                'control_gate_pass', 'candidate_over_reference', 'median_block_ratio',
                'same_binary_median_spread')} for key, row in mixed['cases'].items()},
            'jpeg': timing['qualification'],
        }
        exe_members = {'reference': 'evidence/reference/LegacyForensic.exe',
                       'candidate': 'build/NativeApplicationBatchCli.exe'}
        for role, member in exe_members.items():
            raw = bundle.read(member)
            assert identity(raw) == expected[role]
            assert pe_machine(raw) == {'x64': 0x8664, 'ARM64': 0xaa64}[arch]
            target = retained / PurePosixPath(member).name
            target.write_bytes(raw)
            tools[role] = target.resolve()
            proof['executables'][role] = {'member': member, **identity(raw)}
        rebuilt, streams = bytearray(PREFIX), []
        for label in PROFILES:
            member = f'evidence/product-validation/{label}/inputs/{label}.bin'
            wrapped = bundle.read(member)
            before = native['product_native_validation']['cases'][label]
            assert before['status'] == 'PASS' and before['inputs'] == {label + '.bin': identity(wrapped)}
            size, digest = PAYLOADS[label]
            payload = wrapped[6:6 + size]
            assert wrapped == b'PREFIX' + payload + b'GAP' + payload
            assert identity(payload) == {'bytes': size, 'sha256': digest}
            (retained / (label + '-source.bin')).write_bytes(wrapped)
            (retained / (label + '-payload.bin')).write_bytes(payload)
            payloads[label] = payload
            streams.append({'profile': label, 'format': label.split('_')[0].upper(),
                'offset': len(rebuilt), 'bytes': size, 'sha256': digest})
            rebuilt.extend(payload)
            rebuilt.extend(SEPARATOR)
            proof['payloads'][label] = {'member': member, 'wrapper': identity(wrapped), **identity(payload)}
        assert identity(rebuilt) == MIXED_IDENTITY
        fixture = mixed['fixture']
        expected_inputs = {f'mixed{index:04}.bin': MIXED_IDENTITY for index in range(COUNT)}
        assert fixture['inputs'] == expected_inputs
        assert fixture['streams'] == {name: streams for name in expected_inputs}
        assert fixture['profiles'] == list(PROFILES) and fixture['count'] == COUNT
        assert fixture['input_bytes'] == COUNT * len(rebuilt) and fixture['expected_files'] == COUNT * len(PROFILES)
        (retained / 'reconstructed-mixed.bin').write_bytes(rebuilt)
        proof['mixed_reconstruction'] = {'all_24_retained_inputs_match': True, **identity(rebuilt)}
    save(root / 'retained-binding.json', proof)
    return tools, payloads, proof


def measure_process(command, evidence, metrics):
    """Read real process times after exit while Popen still owns its HANDLE."""
    class Memory(ctypes.Structure):
        _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in ('PeakWorkingSetSize', 'WorkingSetSize',
                'QuotaPeakPagedPoolUsage', 'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
                'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage', 'PrivateUsage')]
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel.GetProcessTimes.restype = wintypes.BOOL
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.GetExitCodeProcess.restype = wintypes.BOOL
    kernel.GetProcessId.argtypes = [wintypes.HANDLE]
    kernel.GetProcessId.restype = wintypes.DWORD
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Memory), wintypes.DWORD]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    env = dict(os.environ)
    assert 'JPEGSNOOP_TEST_VALIDATION_EVIDENCE' not in env, 'Timed validation serialization is forbidden'
    env.pop('GITHUB_TOKEN', None)
    metrics.update(memory_samples=0, peak_private_bytes=0, peak_working_set_bytes=0,
        peak_pagefile_bytes=0, private_limit_bytes=MEMORY_LIMIT, timeout_seconds=TIMEOUT,
        normal_exit=False, command=[str(value) for value in command])
    started = time.perf_counter()
    with (evidence / 'stdout.bin').open('xb') as stdout, (evidence / 'stderr.bin').open('xb') as stderr:
        with subprocess.Popen(command, stdout=stdout, stderr=stderr, env=env) as process:
            metrics['pid'] = process.pid
            try:
                while process.poll() is None:
                    memory = Memory()
                    memory.cb = ctypes.sizeof(memory)
                    if not psapi.GetProcessMemoryInfo(int(process._handle), ctypes.byref(memory), memory.cb):
                        error = ctypes.get_last_error()
                        observed_exit = process.poll()
                        if observed_exit is None:
                            raise ctypes.WinError(error)
                        # The child may exit after the loop's live-process
                        # check. Retain that terminal sampling race; the exit
                        # and FILETIME APIs below remain mandatory and fatal
                        # on failure. Do not invent a final memory/CPU sample.
                        metrics['memory_sampling_exit_race'] = {
                            'win32_error': error, 'observed_returncode': observed_exit,
                            'elapsed_seconds': time.perf_counter() - started,
                            'samples_retained': metrics['memory_samples']}
                        break
                    metrics['memory_samples'] += 1
                    for key, value in (('peak_private_bytes', memory.PrivateUsage),
                                       ('peak_working_set_bytes', memory.PeakWorkingSetSize),
                                       ('peak_pagefile_bytes', memory.PeakPagefileUsage)):
                        metrics[key] = max(metrics[key], int(value))
                    assert max(metrics['peak_private_bytes'], metrics['peak_pagefile_bytes']) <= MEMORY_LIMIT
                    if time.perf_counter() - started > TIMEOUT:
                        raise subprocess.TimeoutExpired(command, TIMEOUT)
                    time.sleep(0.01)
                process.wait()
                metrics['elapsed_seconds'] = time.perf_counter() - started
                handle = int(process._handle)
                pid = kernel.GetProcessId(handle)
                if not pid:
                    raise ctypes.WinError(ctypes.get_last_error())
                assert pid == process.pid
                exit_code = wintypes.DWORD()
                if not kernel.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    raise ctypes.WinError(ctypes.get_last_error())
                metrics['exit_code'] = int(exit_code.value)
                metrics['popen_returncode'] = process.returncode
                values = [wintypes.FILETIME() for _ in range(4)]
                if not kernel.GetProcessTimes(handle, *(ctypes.byref(value) for value in values)):
                    raise ctypes.WinError(ctypes.get_last_error())
                raw = {name: {'low': int(value.dwLowDateTime), 'high': int(value.dwHighDateTime),
                    'ticks_100ns': (int(value.dwHighDateTime) << 32) | int(value.dwLowDateTime)}
                    for name, value in zip(('creation', 'exit', 'kernel', 'user'), values)}
                metrics['filetimes'] = raw
                assert raw['creation']['ticks_100ns'] > 0 and raw['exit']['ticks_100ns'] >= raw['creation']['ticks_100ns']
                metrics['kernel_cpu_seconds'] = raw['kernel']['ticks_100ns'] / 10_000_000
                metrics['user_cpu_seconds'] = raw['user']['ticks_100ns'] / 10_000_000
                metrics['cpu_seconds'] = metrics['kernel_cpu_seconds'] + metrics['user_cpu_seconds']
                metrics['creation_to_exit_seconds'] = (raw['exit']['ticks_100ns'] - raw['creation']['ticks_100ns']) / 10_000_000
                metrics['get_process_times_before_handle_close'] = True
                assert exit_code.value == process.returncode == 0 and metrics['memory_samples'] > 0
                metrics['normal_exit'] = True
            except BaseException:
                metrics['error'] = traceback.format_exc()
                if process.poll() is None:
                    process.kill()
                process.wait()
                metrics['cleanup_returncode'] = process.returncode
                raise
            finally:
                save(evidence / 'process.json', metrics)


def stage_times(status):
    patterns = {
        'batch': (r'^Batch summary: wall ([\d.]+) s, thread CPU ([\d.]+) s, catalog ([\d.]+) s; '
                  r'worker stages: carver ([\d.]+) s, legacy ([\d.]+) s, integrity ([\d.]+) s, repair ([\d.]+) s;',
                  ('wall', 'thread_cpu', 'catalog', 'carver', 'legacy', 'integrity', 'repair')),
        'legacy': (r'^Legacy stages \(sum of workers\): initial ([\d.]+) s, signature search ([\d.]+) s, '
                   r'JPEG parsing ([\d.]+) s, export ([\d.]+) s, log ([\d.]+) s;',
                   ('initial', 'signature_search', 'jpeg_parsing', 'export', 'log')),
    }
    result = {}
    for group, (pattern, names) in patterns.items():
        matches = re.findall(pattern, status, re.M)
        assert len(matches) == 1, (group, matches)
        result[group] = dict(zip(names, map(float, matches[0])))
        assert all(math.isfinite(value) and value >= 0 for value in result[group].values())
    return result


def observe(executable, source, destination, evidence, label, role, payload, inputs):
    evidence.mkdir(parents=True, exist_ok=False)
    destination.mkdir(parents=True, exist_ok=False)
    output, logs = destination / 'EXTRACTED', destination / 'logs'
    output.mkdir()
    logs.mkdir()
    status_path = destination / 'native_status.txt'
    command = [str(executable), str(source), str(logs), str(output), '*', '1', '1', '0', str(status_path)]
    metrics, row = {}, {'profile': label, 'role': role, 'process': {}}
    try:
        measure_process(command, evidence, metrics)
        row['process'] = metrics
        status = status_path.read_text(encoding='utf-8')
        assert f'NATIVE_DEFAULTS min={batch.MIN_BYTES} max={batch.MAX_BYTES} configured_workers=1 requested_workers=1' in status
        assert 'NATIVE_BATCH_SUCCESS' in status and 'Batch workers: requested 1, started 1' in status
        assert not (output / 'DIAGNOSTICS').exists() and not list(output.rglob('*.jsonl'))
        files = batch.native_manifest(output, sorted(source.glob('*.bin')))
        wanted = Counter((name, (len(PREFIX),), label.split('_')[0].upper(), len(payload), identity(payload)['sha256'])
                         for name in inputs)
        assert Counter(batch.manifest_key(item) for item in files) == wanted and len(files) == COUNT
        exports = input_manifest(output)
        assert exports == {Path(item['export_path']).as_posix():
            {'bytes': item['bytes'], 'sha256': item['sha256']} for item in files}
        assert input_manifest(source) == inputs
        row.update(files=files, output_manifest=exports, logs=input_manifest(logs), semantic_summary=public_summary(status),
                   stages=stage_times(status), input_identity_checked=True, exact_outputs_checked=True)
        if role == 'candidate':
            stats = counters(status)
            partial = label.endswith('_partial')
            assert stats['requests'] == stats['admitted'] == COUNT and stats['maximum_native'] == 1
            assert stats['complete'] == (0 if partial else COUNT)
            assert stats['partial'] == stats['fallbacks'] == (COUNT if partial else 0)
            assert stats['unavailable'] == stats['failed'] == 0
            row['statistics'] = stats
        row['invariants_verified'] = True
        return row
    except BaseException:
        row.update(error=traceback.format_exc(), process=metrics, invariants_verified=False)
        raise
    finally:
        # Keep actual exports as well as every raw log, status, and manifest.
        if destination.exists():
            shutil.move(str(destination), evidence / 'output')
        save(evidence / 'observation.json', row)


def summarize(rows):
    result = {'status': 'DIAGNOSTIC_ONLY', 'acceptance': 'UNRESOLVED', 'metrics': {}}
    names = ('elapsed_seconds', 'cpu_seconds', 'kernel_cpu_seconds', 'user_cpu_seconds')
    for name in names:
        values = {role: [sum(item['process'][name] for item in row['invocations'])
            for row in rows if row['role'] == role] for role in ('reference', 'candidate')}
        assert all(len(group) == 4 for group in values.values())
        medians = {role: statistics.median(group) for role, group in values.items()}
        result['metrics'][name] = {'four_process_observations': values, 'medians': medians,
            'candidate_over_reference': medians['candidate'] / medians['reference'] if medians['reference'] else None,
            'ratio_unavailable_reason': None if medians['reference'] else 'Observed reference median is zero'}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--arch', choices=tuple(ARTIFACTS), required=True)
    parser.add_argument('--root', type=Path, required=True)
    args = parser.parse_args()
    assert os.name == 'nt'
    assert platform.machine().upper() in ({'AMD64', 'X86_64'} if args.arch == 'x64' else {'ARM64', 'AARCH64'})
    assert INVOCATIONS == 432
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    report = {'status': 'UNRESOLVED', 'acceptance': 'UNRESOLVED', 'release_ready': False,
        'architecture': args.arch, 'host': platform.platform(), 'phase': 'download',
        'diagnostic_head': os.environ.get('GITHUB_SHA'),
        'plan': {'profiles': PROFILES, 'files_per_profile': COUNT, 'workers': 1, 'formats': '*',
            'auto_repair': True, 'repair_existing': False, 'complete_processes_per_position': REPEATS,
            'blocks': BLOCKS, 'total_processes': INVOCATIONS, 'timeout_seconds_per_process': TIMEOUT,
            'private_limit_bytes': MEMORY_LIMIT, 'retries': 0, 'adaptive_extensions': False},
        'limitations': ['Diagnostic evidence cannot replace either original timing REVIEW.',
            'Nine single-profile process deltas cannot be summed into the mixed delta: startup and caches repeat.',
            'Product stage numbers retain their original decimal precision; external CPU uses raw FILETIMEs.',
            'This runs retained Batch adapters, not the final published GUI product.'],
        'helper_sources': {str(path.relative_to(ROOT)): identity(path.read_bytes()) for path in (
            Path(__file__), ROOT / 'tests/NativeApplicationValidation.py',
            ROOT / 'tests/WindowsNativeBatchRegression.py', ROOT / 'tests/P12HistoricalBaseline.py',
            ROOT / 'docs/P7_MIXED_PROFILE_DIAGNOSTIC.md',
            ROOT / '.github/workflows/native-mixed-profile-diagnostic.yml')},
        'profiles': {}, 'attempted_processes': 0, 'completed_processes': 0}
    save(root / 'report.json', report)
    try:
        archive = download(args.arch, root)
        tools, payloads, proof = prepare(archive, args.arch, root)
        report.update(phase='observe', retained_binding=proof)
        save(root / 'report.json', report)
        for label in PROFILES:
            payload = payloads[label]
            source = root / 'work' / label / 'inputs'
            source.mkdir(parents=True)
            for index in range(COUNT):
                (source / f'mixed{index:04}.bin').write_bytes(PREFIX + payload + SEPARATOR)
            inputs = input_manifest(source)
            profile = {'inputs': inputs, 'blocks': []}
            report['profiles'][label] = profile
            expected = None
            measured = []
            for block, roles in BLOCKS:
                rows = []
                profile['blocks'].append({'name': block, 'roles': roles, 'observations': rows})
                for position, role in enumerate(roles):
                    row = {'role': role, 'position': position, 'invocations': []}
                    rows.append(row)
                    for repeat in range(REPEATS):
                        evidence = root / 'evidence' / label / block / f'{position}-{role}-{repeat}'
                        report['attempted_processes'] += 1
                        observation = observe(tools[role], source, source.parent / 'replayed-path',
                                              evidence, label, role, payload, inputs)
                        current = {key: observation[key] for key in ('files', 'output_manifest', 'logs', 'semantic_summary')}
                        if expected is None:
                            expected = current
                        assert current == expected, ('Exact cross-role/repetition output mismatch', label, block, position, repeat)
                        # Full manifests remain in each observation.json. The
                        # report links them without rewriting all export hashes
                        # between every timed invocation.
                        row['invocations'].append({**{key: value for key, value in observation.items()
                            if key not in ('files', 'output_manifest', 'logs', 'semantic_summary')},
                            'evidence': evidence.relative_to(root).as_posix(),
                            'observation': identity((evidence / 'observation.json').read_bytes())})
                        report['completed_processes'] += 1
                        save(root / 'progress.json', {'profile': label, 'block': block, 'position': position,
                            'repeat': repeat, 'completed_processes': report['completed_processes']})
                    if block != 'warmup':
                        measured.append(row)
                    save(root / 'report.json', report)
                    print('Diagnostic', label, block, position, role, report['completed_processes'], flush=True)
            profile['summary'] = summarize(measured)
            save(root / 'report.json', report)
        assert report['attempted_processes'] == report['completed_processes'] == INVOCATIONS
        for role, executable in tools.items():
            assert identity(executable.read_bytes()) == ARTIFACTS[args.arch][role]
        report.update(status='DIAGNOSTIC_ONLY', phase='complete', binary_identities_unchanged=True)
        save(root / 'report.json', report)
        print('DIAGNOSTIC_ONLY: 432 processes recorded; performance acceptance remains UNRESOLVED')
    except BaseException:
        report.update(status='UNRESOLVED', error=traceback.format_exc())
        save(root / 'report.json', report)
        raise


if __name__ == '__main__':
    main()
