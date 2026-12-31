"""Exercise the real MFC Batch, including legacy decoder, WIC and worker pool.

Run only on Windows after Run_Windows_Native_Batch.ps1 builds both projects.
The frozen/native comparison has no missing-output allowances. The separately
authorized JP2/J2K duplicate policy is tested with explicit distinct byte sets.
"""
import argparse
from collections import Counter
import csv
from contextlib import ExitStack, nullcontext
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import re
import tempfile
import time
import traceback
import sys

from PIL import Image
from ExtraRecoveryRegression import j2k, jp2
from NoLossBaselineRegression import fixture_images, MIN_BYTES, MAX_BYTES


def digest(data):
    return hashlib.sha256(data).hexdigest()


def tsv_path(value):
    # Production journals escape backslashes, tabs and line endings.
    return Path(re.sub(r'\\([\\trn])',
                       lambda match: {'\\': '\\', 't': '\t', 'r': '\r', 'n': '\n'}[match[1]], value))


def invoke(executable, source, destination, *, formats='*', workers=0,
           auto_repair=False, repair_existing=False, timeout=180, memory_metrics=None,
           private_limit=None, final_sample=False):
    destination.mkdir(parents=True, exist_ok=True)
    output, logs = destination / 'EXTRACTED', destination / 'logs'
    output.mkdir(exist_ok=True)
    logs.mkdir(exist_ok=True)
    status = destination / 'native_status.txt'
    command = [str(executable), str(source), str(logs), str(output),
               formats, str(workers), str(int(auto_repair)),
               str(int(repair_existing)), str(status)]
    assert not final_sample or memory_metrics is not None
    result = (run_with_windows_memory(command, timeout, memory_metrics, private_limit, final_sample=final_sample)
              if memory_metrics is not None else
              subprocess.run(command, capture_output=True, timeout=timeout, check=False))
    text = status.read_text(encoding='utf-8') if status.exists() else '(no native status file)'
    assert result.returncode == 0, (result.returncode, text, result.stdout, result.stderr)
    configured = f'NATIVE_DEFAULTS min={MIN_BYTES} max={MAX_BYTES} configured_workers=1 requested_workers={workers or 1}'
    assert configured in text, text
    assert 'NATIVE_BATCH_SUCCESS' in text, text
    assert not (output / 'DIAGNOSTICS').exists(), output
    assert not list(output.rglob('*.jsonl')), output
    assert f'Batch workers: requested {workers or 1}, started ' in text, text
    return output, logs, text


def verify_memory(metrics, limit, seconds):
    """Reject missing, stale and non-live terminal samples on independent replay."""
    assert metrics['elapsed_seconds'] == seconds and metrics['private_limit_bytes'] == limit
    assert type(metrics['samples']) is int and metrics['samples'] > 0
    assert metrics['terminal_sample'] is True
    for name in ('peak_private_bytes', 'peak_pagefile_bytes', 'peak_working_set_bytes'):
        assert type(metrics[name]) is int and metrics[name] > 0
    assert max(metrics['peak_private_bytes'], metrics['peak_pagefile_bytes']) <= limit


def run_with_windows_memory(command, timeout, metrics, private_limit, *, final_sample=False):
    with ExitStack() as stack:
        options, events = {}, None
        if final_sample:
            import ctypes
            from ctypes import wintypes
            kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            kernel.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
            kernel.CreateEventW.restype = wintypes.HANDLE
            kernel.CloseHandle.argtypes = kernel.SetEvent.argtypes = [wintypes.HANDLE]
            kernel.CloseHandle.restype = kernel.SetEvent.restype = wintypes.BOOL
            # Only explicit test drivers opt in. No named objects or shared
            # application settings. Parent closes both handles on every path.
            handles = []
            for _ in range(2):
                handle = kernel.CreateEventW(None, True, False, None)
                if not handle:
                    raise ctypes.WinError(ctypes.get_last_error())
                stack.callback(kernel.CloseHandle, handle)
                os.set_handle_inheritable(handle, True)
                handles.append(handle)
            events = (*handles, kernel)
            options = {'startupinfo': subprocess.STARTUPINFO(lpAttributeList={'handle_list': handles}),
                       'close_fds': True,
                       'env': dict(os.environ, JPEGSNOOP_TEST_MEMORY_EVENTS=','.join(map(str, handles)))}
        return _monitor(command, timeout, metrics, private_limit, options, events)


def _monitor(command, timeout, metrics, private_limit, options, events):
    """Monitor the actual MFC child; Windows peak counters use SIZE_T on x64."""
    import ctypes
    from ctypes import wintypes
    class ProcessMemory(ctypes.Structure):
        _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in ('PeakWorkingSetSize', 'WorkingSetSize',
                'QuotaPeakPagedPoolUsage', 'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
                'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage', 'PrivateUsage')]
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessMemory), wintypes.DWORD]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    metrics.update(peak_private_bytes=0, peak_working_set_bytes=0, peak_pagefile_bytes=0,
                   samples=0, private_limit_bytes=private_limit)
    if events:
        import _winapi
        metrics['terminal_sample'] = False
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options)
    started = time.perf_counter()
    terminal = False
    try:
        while process.poll() is None:
            counters = ProcessMemory()
            counters.cb = ctypes.sizeof(counters)
            if psapi.GetProcessMemoryInfo(int(process._handle), ctypes.byref(counters), counters.cb):
                metrics['samples'] += 1
                metrics['peak_private_bytes'] = max(metrics['peak_private_bytes'], int(counters.PrivateUsage))
                metrics['peak_working_set_bytes'] = max(metrics['peak_working_set_bytes'], int(counters.PeakWorkingSetSize))
                metrics['peak_pagefile_bytes'] = max(metrics['peak_pagefile_bytes'], int(counters.PeakPagefileUsage))
                if private_limit and max(metrics['peak_private_bytes'], metrics['peak_pagefile_bytes']) > private_limit:
                    raise AssertionError(('Actual native RAW exceeded memory budget', metrics))
                if terminal:
                    assert process.poll() is None and not metrics['terminal_sample']
                    assert counters.PrivateUsage and counters.PeakWorkingSetSize and counters.PeakPagefileUsage
                    if not events[2].SetEvent(events[1]):
                        raise ctypes.WinError(ctypes.get_last_error())
                    metrics['terminal_sample'] = True
                    terminal = False
            elif process.poll() is None:
                raise ctypes.WinError(ctypes.get_last_error())
            if time.perf_counter() - started > timeout:
                raise subprocess.TimeoutExpired(command, timeout)
            if events and not metrics['terminal_sample']:
                # Wait on the request and the actual process together. A fast
                # child cannot disappear between Popen and the first poll.
                outcome = _winapi.WaitForMultipleObjects([events[0], int(process._handle)], False, 10)
                assert outcome in (0, 1, 258), outcome  # request, exit, WAIT_TIMEOUT
                terminal = outcome == 0
                continue
            # Keep the memory-sample interval, but let process exit end the wait.
            try:
                process.wait(timeout=0.01)
            except subprocess.TimeoutExpired:
                pass
        stdout, stderr = process.communicate()
    except BaseException:
        if process.poll() is None:
            process.kill()
        process.communicate()
        raise
    metrics['elapsed_seconds'] = time.perf_counter() - started
    assert metrics['samples'] > 0, 'No live-process Windows memory sample was obtained'
    if events:
        verify_memory(metrics, private_limit, metrics['elapsed_seconds'])
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def originals(directory):
    return sorted(path for path in directory.rglob('*') if path.is_file()
                  and path.suffix.lower() not in ('.txt', '.tsv', '.csv'))


def bmp_source_name(name):
    # Batch.cpp prefixes the input basename with its index. Parse the entire
    # ExtraImageRecovery suffix so overlapping basenames remain distinct.
    match = re.fullmatch(r'[0-9]{8,}_(.+)\.export\.[0-9]{6,}(?:\.partial)?\.bmp', name)
    assert match, ('Unexpected BMP export name', name)
    return match[1]


def native_manifest(directory, sources):
    records = []
    for path in originals(directory):
        assert '.writing' not in path.name, path
        assert 'RECOVERED' not in str(path.relative_to(directory)) and '!repair' not in path.relative_to(directory).parts, path
        kind = path.relative_to(directory).parts[0]
        if kind == 'BMP':
            basename = bmp_source_name(path.name)
            candidates = [source for source in sources if source.name == basename]
        else:
            candidates = [source for source in sources if source.name in path.name]
        assert len(candidates) == 1, (path, candidates)
        source = candidates[0]
        payload, input_bytes = path.read_bytes(), source.read_bytes()
        assert MIN_BYTES <= len(payload) <= MAX_BYTES, path
        offsets, start = [], 0
        while True:
            offset = input_bytes.find(payload, start)
            if offset < 0:
                break
            offsets.append(offset)
            start = offset + 1
        assert offsets, ('Output changed source bytes', source, path)
        engine = ('modern-jpeg' if '.carver.' in path.name else 'legacy-jpeg') if kind == 'JPG' else kind
        records.append({'source_id': source.name, 'source_offset_candidates': offsets,
                        'engine': engine, 'bytes': len(payload), 'sha256': digest(payload),
                        'export_path': str(path.relative_to(directory))})
    return records


def manifest_key(record):
    return (record['source_id'], tuple(record['source_offset_candidates']),
            record['engine'], record['bytes'], record['sha256'])


def compare_native(reference, candidate, root):
    source_dir = root / 'inputs'
    source_dir.mkdir()
    expected = {}
    for family, payload in fixture_images().items():
        for label, prefix, copies in [('same_a', b'PREFIX', 2), ('same_b', b'PREFIX', 1),
                                     ('boundary', b'\x97' * ((1 << 20) - 2), 1)]:
            source = source_dir / f'{family}_{label}.bin'
            source.write_bytes(prefix + b'GAP'.join([payload] * copies) + b'TAIL')
            expected[source.name] = (digest(payload), copies)
    small = io.BytesIO()
    Image.new('RGB', (1, 1), (10, 20, 30)).save(small, 'PNG')
    tiny = source_dir / 'below_minimum.bin'
    tiny.write_bytes(small.getvalue())
    assert len(small.getvalue()) < MIN_BYTES
    sources = list(source_dir.iterdir())
    before_dir, _, _ = invoke(reference, source_dir, root / 'reference')
    after_dir, _, _ = invoke(candidate, source_dir, root / 'candidate')
    before = native_manifest(before_dir, sources)
    after = native_manifest(after_dir, sources)
    # The native baseline must really have recovered each family/duplicate.
    for source_id, (sha256, copies) in expected.items():
        assert sum(r['source_id'] == source_id and r['sha256'] == sha256 for r in before) >= copies, (source_id, before)
    assert not any(r['source_id'] == tiny.name for r in before + after)
    old, new = Counter(map(manifest_key, before)), Counter(map(manifest_key, after))
    assert not old - new, ('NATIVE BATCH LOST ORIGINALS', old - new)
    assert any(r['engine'] == 'legacy-jpeg' for r in before), 'Native legacy decoder was not exercised'
    assert any(r['engine'] == 'modern-jpeg' for r in before), 'Native modern JPEG was not exercised'
    # Same source, same options, real two-worker scheduling must preserve bytes.
    parallel_dir, _, _ = invoke(candidate, source_dir, root / 'candidate_parallel', workers=2)
    parallel = native_manifest(parallel_dir, sources)
    assert Counter(map(manifest_key, after)) == Counter(map(manifest_key, parallel)), 'Worker count changed recovery bytes/counts'
    return {'reference_outputs': len(before), 'candidate_outputs': len(after),
            'added': sum((new - old).values()), 'reference': before, 'candidate': after,
            'source_offset_scope': 'all matching exact source locations; per-family portable test also compares reported exact offsets',
            'parallel_workers': 2, 'default_workers': 1, 'status': 'PASS'}


def jp2_repeat(candidate, root):
    root.mkdir()
    source_dir = root / 'inputs'
    source_dir.mkdir()
    stream_a, stream_b = j2k(b'A'), j2k(b'B')
    image_a, image_b = jp2(stream_a), jp2(stream_b)
    content = {'source_a.bin': image_a + image_b + image_a,
               'source_b.bin': image_a}
    for name, payload in content.items():
        (source_dir / name).write_bytes(payload)
    expected = Counter({digest(x): 1 for x in (image_a, image_b, stream_a, stream_b)})
    destination = root / 'pass0'
    output, _, _ = invoke(candidate, source_dir, destination, formats='JP2,J2K', workers=2)
    actual = Counter(digest(path.read_bytes()) for path in originals(output))
    assert actual == expected, actual
    first_paths = {str(p.relative_to(output)): digest(p.read_bytes()) for p in originals(output)}
    invoke(candidate, source_dir, destination, formats='JP2,J2K', workers=2)
    assert {str(p.relative_to(output)): digest(p.read_bytes()) for p in originals(output)} == first_paths
    journals = sorted(output.glob('jpeg2000_occurrences*.tsv'))
    assert len(journals) == 2, journals
    embedded = image_a.find(stream_a)
    expected_locations = Counter({
        ('source_a.bin', 0, len(image_a)): 1,
        ('source_a.bin', embedded, len(stream_a)): 1,
        ('source_a.bin', len(image_a), len(image_b)): 1,
        ('source_a.bin', len(image_a) + embedded, len(stream_b)): 1,
        ('source_a.bin', len(image_a) + len(image_b), len(image_a)): 1,
        ('source_a.bin', len(image_a) + len(image_b) + embedded, len(stream_a)): 1,
        ('source_b.bin', 0, len(image_a)): 1,
        ('source_b.bin', embedded, len(stream_a)): 1,
    })
    for journal in journals:
        with journal.open(encoding='utf-8-sig', newline='') as handle:
            rows = list(csv.DictReader(handle, delimiter='\t'))
        # Four parent boxes and four independently found codestreams.
        assert len(rows) == 8, rows
        observed = Counter()
        for row in rows:
            source = tsv_path(row['source_file'])
            offset, size = int(row['source_offset']), int(row['bytes'])
            output_path = tsv_path(row['output_path'])
            assert output_path.read_bytes() == source.read_bytes()[offset:offset + size]
            observed[(source.name, offset, size)] += 1
        assert observed == expected_locations, (observed, expected_locations)
        decisions = Counter(row['decision'] for row in rows)
        expected_decisions = Counter({'SAVED': 4, 'EXACT_DUPLICATE_REUSED': 4}) if journal.name == 'jpeg2000_occurrences.tsv' else Counter({'EXACT_DUPLICATE_REUSED': 8})
        assert decisions == expected_decisions, (journal, decisions)
    # Reprocess actual EXTRACTED directories three times through real Batch.
    for generation in range(1, 4):
        output, _, _ = invoke(candidate, output, root / f'pass{generation}',
                              formats='JP2,J2K', workers=2)
        assert Counter(digest(path.read_bytes()) for path in originals(output)) == expected
    return {'unique_outputs': 4, 'occurrences_per_input_pass': 8,
            'reprocessing_generations': 3, 'rerun_added_outputs': 0, 'status': 'PASS'}


def wic_batch(reference, candidate, root):
    root.mkdir()
    source_dir = root / 'inputs'
    source_dir.mkdir()
    for family, payload in fixture_images().items():
        if family in ('jpeg', 'png', 'webp', 'tiff', 'extra'):
            (source_dir / (family + '_pixels.bin')).write_bytes(b'PREFIX' + payload + b'GAP' + payload)
    before_dir, _, old_status = invoke(reference, source_dir, root / 'reference', auto_repair=True)
    after_dir, _, new_status = invoke(candidate, source_dir, root / 'candidate', auto_repair=True)
    for text in (old_status, new_status):
        verified = re.search(r'JPEG Integrity Analysis: checked (\d+), decoder OK (\d+), review (\d+)', text)
        assert verified and int(verified[1]) > 0 and verified[1] == verified[2] and int(verified[3]) == 0, text
        assert re.search(r'PNG/APNG: PNG 2, APNG 0, deep checked 2', text), text
    sources = list(source_dir.iterdir())
    before, after = native_manifest(before_dir, sources), native_manifest(after_dir, sources)
    assert not Counter(map(manifest_key, before)) - Counter(map(manifest_key, after))
    return {'reference_outputs': len(before), 'candidate_outputs': len(after),
            'auto_repair': True, 'native_jpeg_decode': 'DECODE_OK',
            'png_deep_checked': 2, 'status': 'PASS'}


def write_windows_sparse(source, spans):
    """Require real Windows sparse-file support before extending the file."""
    import ctypes
    from ctypes import wintypes
    import msvcrt

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                      wintypes.LPVOID, wintypes.DWORD,
                                      wintypes.LPVOID, wintypes.DWORD,
                                      ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
    kernel.DeviceIoControl.restype = wintypes.BOOL
    kernel.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
    kernel.GetFileAttributesW.restype = wintypes.DWORD
    kernel.GetCompressedFileSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.GetCompressedFileSizeW.restype = wintypes.DWORD
    with source.open('w+b') as handle:
        returned = wintypes.DWORD()
        native = msvcrt.get_osfhandle(handle.fileno())
        # FSCTL_SET_SPARSE: no large seek/write is attempted unless it succeeds.
        if not kernel.DeviceIoControl(native, 0x000900C4, None, 0,
                                      None, 0, ctypes.byref(returned), None):
            raise ctypes.WinError(ctypes.get_last_error())
        for offset, payload in spans:
            handle.seek(offset)
            assert handle.write(payload) == len(payload)
        handle.flush()
        os.fsync(handle.fileno())
    attributes = kernel.GetFileAttributesW(str(source))
    assert attributes != 0xFFFFFFFF and attributes & 0x200, 'Sparse file attribute was not set'
    high = wintypes.DWORD()
    ctypes.set_last_error(0)
    low = kernel.GetCompressedFileSizeW(str(source), ctypes.byref(high))
    error = ctypes.get_last_error()
    if low == 0xFFFFFFFF and error:
        raise ctypes.WinError(error)
    allocated = int(low) | (int(high.value) << 32)
    assert allocated < 16 * 1024 * 1024, ('Sparse fixture allocated unexpected disk space', allocated)
    return allocated


def large_sparse_batch(candidate, root):
    """Actual MFC Core bounded views, without allocating/reading 4 GiB in Python."""
    root.mkdir()
    source_dir = root / 'inputs'
    source_dir.mkdir()
    first = fixture_images()['jpeg']
    with Image.open(io.BytesIO(first)) as image:
        reflected = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    encoded = io.BytesIO()
    reflected.save(encoded, 'JPEG', quality=91)
    second = encoded.getvalue()
    assert digest(first) != digest(second)
    assert all(MIN_BYTES <= len(data) <= MAX_BYTES for data in (first, second))
    boundary = 1 << 32
    # One complete JPEG crosses 4 GiB. The next SOI also crosses a 1 MiB
    # scanner block boundary above 4 GiB; its EOI is exactly the source EOF.
    spans = [(boundary - len(first) // 2, first),
             (boundary + (1 << 20) - 2, second)]
    source = source_dir / 'sparse64.bin'
    allocated = write_windows_sparse(source, spans)
    logical = spans[-1][0] + len(spans[-1][1])
    assert source.stat().st_size == logical > boundary
    # Check only the known spans, preserving the bounded memory requirement.
    with source.open('rb') as handle:
        for offset, payload in spans:
            handle.seek(offset)
            assert handle.read(len(payload)) == payload
    started = time.perf_counter()
    output, logs, status = invoke(candidate, source_dir, root / 'candidate',
                                  formats='JPG', timeout=300)
    elapsed = time.perf_counter() - started
    files = originals(output)
    modern = sorted(path for path in files if '.carver.export.' in path.name)
    legacy = sorted(path for path in files if '.legacy.export.' in path.name)
    assert len(files) == 4 and len(modern) == len(legacy) == 2, files
    expected = {offset: payload for offset, payload in spans}
    expected_hashes = Counter(digest(payload) for _, payload in spans)
    assert Counter(digest(path.read_bytes()) for path in modern) == expected_hashes
    assert Counter(digest(path.read_bytes()) for path in legacy) == expected_hashes
    reports = list(logs.rglob('*_report.txt'))
    assert len(reports) == 1, reports
    rows = [(int(start), int(end), int(size)) for start, end, size in re.findall(
        r'^EOI_FOUND_NOT_PIXEL_VERIFIED start=(\d+) end=(\d+) bytes=(\d+)',
        reports[0].read_text(encoding='utf-8-sig'), re.M)]
    assert Counter(rows) == Counter((offset, offset + len(data), len(data)) for offset, data in spans), rows
    # Modern file numbering follows these production report rows.
    for path, (offset, _, size) in zip(modern, rows):
        assert path.read_bytes() == expected[offset] and path.stat().st_size == size
    legacy_offsets = []
    for path in legacy:
        evidence = re.search(r'\.at([0-9A-Fa-f]{16})\.legacy\.export\.', path.name)
        assert evidence, ('Legacy output omitted its absolute 64-bit source offset', path)
        offset = int(evidence[1], 16)
        assert offset in expected and path.read_bytes() == expected[offset], path
        legacy_offsets.append(offset)
    assert Counter(legacy_offsets) == Counter(expected.keys()), legacy_offsets
    assert re.search(r'files 1, modern JPEG 2, legacy JPEG 2, repaired 0', status), status
    assert 'Adaptive signature engine: indexed 0, direct-scan bypass 1, full-scan error fallback 0' in status, status
    return {'status': 'PASS', 'logical_bytes': logical, 'allocated_bytes': allocated,
            'modern_outputs': 2, 'legacy_outputs': 2, 'workers': 1,
            'source_offsets': [offset for offset, _ in spans],
            'modern_report_ranges': rows, 'legacy_filename_offsets': sorted(legacy_offsets),
            'sha256': [digest(payload) for _, payload in spans],
            'elapsed_seconds': elapsed, 'process_timeout_seconds': 300,
            'scope': 'one actual production JPG-only Batch invocation; crossing 4 GiB, above 4 GiB, scan-block overlap and exact EOF'}


def raw_bounded_batch(candidate, root):
    """RAW traversal under actual All Formats Batch, with real memory counters.

    Custom ORF magic deliberately isolates the repaired RAW traversal from the
    independent TIFF/DNG parser. This is not a claim that every TIFF graph is
    globally bounded; standard TIFF/NEF semantics have separate CLI coverage.
    """
    from RawBoundedTraversalRegression import fanout_raw, simple_raw, raf_raw, cr3_raw
    root.mkdir()
    source_dir = root / 'inputs'
    source_dir.mkdir()
    # Impossible distinct links reproduce the user's queue-growth trigger.
    # 50,001 valid IFDs then force the production 64 KiB maps/stack to spill;
    # this is not a tiny-budget test build or a sparse/zero-filled source.
    fixtures = [('ORF', fanout_raw(1_200_000, mode='outside')),
                ('ORF', fanout_raw(50_000)), ('NEF', simple_raw('NEF')),
                ('RAF', raf_raw()), ('CR3', cr3_raw())]
    source = source_dir / 'raw_stress.bin'
    data, locations = bytearray(b'PREFIX'), []
    for kind, payload in fixtures:
        locations.append((kind, len(data), len(payload), digest(payload)))
        data += payload + b'GAP'
    source.write_bytes(data)
    expected = Counter((kind, size, sha256) for kind, _, size, sha256 in locations)
    memory, signatures = {}, []
    for repair in (False, True):
        name = 'repair_on' if repair else 'repair_off'
        metrics = {}
        output, _, status = invoke(candidate, source_dir, root / name,
                                    auto_repair=repair, memory_metrics=metrics,
                                    private_limit=384 * 1024 * 1024, timeout=180)
        raw_files = [path for path in originals(output)
                     if path.relative_to(output).parts[0] in
                     ('NEF', 'CR2', 'ARW', 'RAF', 'ORF', 'RW2', 'PEF', 'SRW', 'CR3')]
        actual = Counter()
        for path in raw_files:
            payload = path.read_bytes()
            kind = path.relative_to(output).parts[0]
            key = (kind, len(payload), digest(payload))
            actual[key] += 1
            matches = [(at, size) for fmt, at, size, sha256 in locations
                       if (fmt, size, sha256) == key]
            assert matches and any(bytes(data[at:at + size]) == payload for at, size in matches), path
            assert MIN_BYTES <= len(payload) <= MAX_BYTES
        assert actual == expected, (name, actual, expected)
        assert re.search(r'Camera RAW: extracted 5, deep checked ' + ('5' if repair else '0'), status), status
        if repair:
            assert 'JPEG Automatic Repair:' in status
        memory[name] = metrics
        signatures.append(actual)
    assert signatures[0] == signatures[1], 'Repair altered original RAW bytes/counts'
    return {'status': 'PASS', 'memory': memory, 'raw_originals_each_mode': 5,
            'valid_ifds_in_graph': 50001, 'impossible_distinct_subifds': 1200000,
            'source_bytes': len(data), 'source_locations': locations, 'workers': 1,
            'formats': '*', 'repair_modes': ['OFF', 'ON'],
            'scope': 'actual production ORF/RAW bounded traversal in All Formats; independent TIFF traversal is outside this stress claim'}


def delivered_notices(status):
    match = re.search(r'^NATIVE_NOTICES stages=(\d+) raw_progress=(\d+) invalid_stage=(\d+) finished=(\d+)$', status, re.M)
    assert match, status
    return tuple(map(int, match.groups()))


def native_tiff_initial_ifd_sparse(candidate, root):
    from TiffInitialIfdProofRegression import witness_spans
    root.mkdir()
    inputs = root / 'inputs'
    inputs.mkdir()
    source = inputs / 'initial_ifd_sparse_12_9g.bin'
    logical, _, spans, expected_images = witness_spans()
    allocated = write_windows_sparse(source, spans)
    metrics = {}
    output, logs, status = invoke(candidate, inputs, root / 'batch', formats='TIFF,DNG',
        auto_repair=True, memory_metrics=metrics, private_limit=384 * 1024 * 1024, timeout=300)
    images = originals(output)
    assert Counter(digest(p.read_bytes()) for p in images) == Counter(digest(x) for x in expected_images)
    assert len(images) == 2 and 'NATIVE_LAST_FINISHED ' + str(source) in status
    assert 'Stage: TIFF/DNG | ' in status and not list(logs.rglob('*_report.txt'))
    return {'status': 'PASS', 'logical_bytes': logical, 'allocated_bytes': allocated,
            'originals': 2, 'memory': metrics, 'scope': 'full TIFF/DNG MFC scan of synthetic sparse dump geometry; nested and later images retained; original user input not supplied'}


def native_remaining_stage(candidate, root):
    root.mkdir()
    inputs = root / 'inputs'
    inputs.mkdir()
    slow = inputs / '000_slow.bin'
    # The large source keeps one worker scanning while a second finishes.
    # This checks the actual window payload, not just the registry helper.
    with slow.open('wb') as stream:
        stream.truncate(256 * 1024 * 1024)
    quick = inputs / '001_fast.bin'
    quick.write_bytes(fixture_images()['jpeg'])
    _, _, status = invoke(candidate, inputs, root / 'batch', formats='JPG', workers=2)
    matches = [line for line in status.splitlines() if line.startswith('NATIVE_REMAINING ') and
               '001_fast.bin -> Stage: ' in line and '000_slow.bin' in line]
    assert matches, status
    assert 'NATIVE_LAST_FINISHED Stage:' not in status
    return {'status': 'PASS', 'scope': 'actual worker completion retains the remaining input/stage in its UI payload'}


def native_stage_progress(candidate, root):
    root.mkdir()
    inputs = root / 'inputs'
    inputs.mkdir()
    source = inputs / 'all_stages.bin'
    # Major stages must be visible even when the immediately preceding stage
    # took less than the status throttle interval. Only large inputs force this.
    with source.open('wb') as handle:
        handle.write(b'\xa7' * (64 * 1024 * 1024))
        for payload in fixture_images().values():
            handle.write(b'\xa7' * 17)
            handle.write(payload)
    output, logs, status = invoke(candidate, inputs, root / 'candidate', auto_repair=True)
    required = ['Signature index', 'JPEG modern', 'JPEG modern repair', 'JPEG legacy',
                'JPEG legacy repair', 'PNG/APNG', 'WebP', 'TIFF/DNG', 'Camera RAW',
                'HEIC/HEIF/AVIF', 'Extra images']
    positions = []
    for stage in required:
        marker = 'Stage: ' + stage + ' | '
        assert marker in status, (stage, status)
        positions.append(status.index(marker))
    assert positions == sorted(positions), status
    stages, raw, invalid, finished = delivered_notices(status)
    assert stages >= len(required) and raw >= 1 and invalid == 0 and finished == 1
    assert 'NATIVE_LAST_FINISHED ' + str(source) in status, 'Actual completion filename was changed by diagnostics'
    # No new product-side status reports are created: only the existing modern
    # JPEG report for this one input belongs to the chosen log directory.
    assert [p.name for p in logs.rglob('*') if p.is_file()] == ['all_stages.bin_report.txt']
    assert not list(output.rglob('*.csv'))
    # Many fast files must not receive 10+ forced stage messages per input.
    small_inputs = root / 'small_inputs'
    small_inputs.mkdir()
    sample = fixture_images()['jpeg']
    for index in range(48):
        (small_inputs / ('small_%03d.bin' % index)).write_bytes(sample)
    started = time.perf_counter()
    _, _, small_status = invoke(candidate, small_inputs, root / 'small', formats='JPG', workers=2)
    elapsed = time.perf_counter() - started
    small_stages, _, small_invalid, small_finished = delivered_notices(small_status)
    assert small_invalid == 0 and small_finished >= 1
    assert small_stages <= int(elapsed / 0.15) + 3, (small_stages, elapsed, small_status)
    assert 'NATIVE_LAST_FINISHED Stage:' not in small_status
    return {'status': 'PASS', 'delivered_major_stages': required, 'raw_progress_notices': raw,
            'small_inputs': 48, 'small_status_notices': small_stages, 'small_elapsed_seconds': elapsed,
            'scope': 'real window-queue delivery; stage-first/nonfinished/nondiagnostic, original completion path, bounded small-file status rate'}


def native_raw_inbounds_sparse(candidate, root):
    from RawBoundedTraversalRegression import fanout_raw, steady_half_full_raw, raf_raw, cr3_raw
    root.mkdir()
    inputs = root / 'inputs'
    inputs.mkdir()
    source = inputs / 'raw_inbounds_4_5g.bin'
    # The exact same 0x70000000 values rejected as outside-EOF in the small
    # stress file are valid addresses here. They resolve to zero-entry IFDs.
    noise = fanout_raw(4096, mode='outside')
    steady = steady_half_full_raw()
    raf, cr3 = raf_raw(), cr3_raw()
    logical = (1 << 32) + (1 << 29)
    spans = [(0, noise), (2 * 1024 * 1024, steady),
             ((1 << 32) + 65536, raf), ((1 << 32) + 131072, cr3),
             (logical - 1, b'\0')]
    allocated = write_windows_sparse(source, spans)
    assert source.stat().st_size == logical
    for value in (0x70000000, 0x70000000 + 4095):
        assert value + 18 < logical
    metrics = {}
    output, _, status = invoke(candidate, inputs, root / 'candidate', formats='ORF,RAF,CR3',
                                memory_metrics=metrics, private_limit=384 * 1024 * 1024, timeout=300)
    expected = Counter((kind, digest(data)) for kind, data in
                       [('ORF', noise), ('ORF', steady), ('RAF', raf), ('CR3', cr3)])
    files = originals(output)
    assert len(files) == 4, files
    assert Counter((p.relative_to(output).parts[0], digest(p.read_bytes())) for p in files) == expected
    for offset, payload in spans[:-1]:
        with source.open('rb') as handle:
            handle.seek(offset)
            assert handle.read(len(payload)) == payload
    stages, raw, invalid, finished = delivered_notices(status)
    assert stages > 0 and raw >= 1 and invalid == 0 and finished == 1, status
    assert re.search(r'Stage: RAW .*candidate@\d+', status), status
    assert 'NATIVE_LAST_FINISHED ' + str(source) in status
    return {'status': 'PASS', 'logical_bytes': logical, 'allocated_bytes': allocated,
            'originals': 4, 'in_bounds_noise_targets': 4096, 'steady_queue': 2048,
            'replacement_chain': 2048, 'raw_progress_notices': raw, 'memory': metrics,
            'scope': 'real RAW-only MFC Batch with >4GiB IN-BOUNDS links, steady queued replacements and valid RAWs beyond 4GiB; no baseline huge run'}


def native_raw_export_range_sparse(candidate, root):
    """Synthetic witness geometry through actual All Formats MFC Batch.

    The actual user source was unavailable. Only its reported offsets/count
    are reproduced; no huge historical traversal is launched for comparison.
    """
    import struct
    from RawBoundedTraversalRegression import ALL_RAW, simple_raw, raf_raw, cr3_raw

    root.mkdir()
    inputs = root / 'inputs'
    inputs.mkdir()
    source = inputs / 'raw_export_range_4_5g.bin'
    candidate_at, ifd_at, array_count = 454807548, 685903943, 939524312
    logical = (1 << 32) + (1 << 29)
    relative_ifd = ifd_at - candidate_at
    assert relative_ifd > MAX_BYTES and array_count * 4 <= logical - candidate_at
    # Custom ORF magic isolates the huge graph from independent TIFF/DNG code.
    # The far *valid directory*, rather than its pointer alone, proves oversize.
    directory = struct.pack('<H', 1) + struct.pack('<HHII', 330, 4, array_count, 0) + bytes(4)
    nonzero_candidate = 128 * 1024 * 1024
    nonzero_directory = (struct.pack('<H', 1) +
                         struct.pack('<HHII', 330, 4, array_count, 256) + bytes(4))
    spans = [(nonzero_candidate, b'IIRO' + struct.pack('<I', 8) + nonzero_directory),
             (candidate_at, b'IIRO' + struct.pack('<I', relative_ifd)), (ifd_at, directory)]
    raw_locations = [(ifd_at + 65536, 'ORF', simple_raw('ORF')),
                     (ifd_at + 131072, 'NEF', simple_raw('NEF')),
                     ((1 << 32) + 65536, 'RAF', raf_raw()),
                     ((1 << 32) + 131072, 'CR3', cr3_raw())]
    images = fixture_images()
    later = (1 << 32) + (1 << 20)
    sentinel_locations = [(candidate_at + 65536, 'JPG', images['jpeg']),
                          (later, 'JPG', images['jpeg']),
                          (later + 65536, 'PNG', images['png']),
                          (later + 131072, 'HEIC', images['heif']),
                          (later + 196608, 'GIF', images['extra'])]
    spans += [(at, data) for at, _, data in raw_locations + sentinel_locations]
    spans.append((logical - 1, b'\0'))
    allocated = write_windows_sparse(source, spans)
    assert source.stat().st_size == logical
    # Bounded reads only: never source.read_bytes(), even for the manifest.
    with source.open('rb') as handle:
        for at, payload in spans:
            handle.seek(at)
            assert handle.read(len(payload)) == payload

    metrics = {}
    started = time.perf_counter()
    try:
        output, logs, status = invoke(candidate, inputs, root / 'candidate', formats='*',
                                      memory_metrics=metrics, private_limit=384 * 1024 * 1024,
                                      timeout=600)
    except Exception as error:
        metrics['elapsed_seconds_before_failure'] = time.perf_counter() - started
        raise AssertionError(('Native RAW export-range Batch failed', metrics, str(error))) from error
    files = originals(output)
    raw_files = [p for p in files if p.relative_to(output).parts[0] in ALL_RAW]
    expected_raw = Counter((kind, len(data), digest(data)) for _, kind, data in raw_locations)
    actual_raw = Counter((p.relative_to(output).parts[0], p.stat().st_size,
                          digest(p.read_bytes())) for p in raw_files)
    assert actual_raw == expected_raw and len(raw_files) == 4, (actual_raw, expected_raw)
    assert re.search(r'Camera RAW: extracted 4, deep checked 0', status), status

    jpg_files = [p for p in files if p.relative_to(output).parts[0] == 'JPG']
    modern = [p for p in jpg_files if '.carver.export.' in p.name]
    legacy = [p for p in jpg_files if '.legacy.export.' in p.name]
    jpeg_offsets = [at for at, kind, _ in sentinel_locations if kind == 'JPG']
    expected_jpeg = Counter({digest(images['jpeg']): 2})
    assert len(jpg_files) == 4 and len(modern) == len(legacy) == 2, jpg_files
    assert Counter(digest(p.read_bytes()) for p in modern) == expected_jpeg
    assert Counter(digest(p.read_bytes()) for p in legacy) == expected_jpeg
    actual_legacy_offsets = []
    for path in legacy:
        evidence = re.search(r'\.at([0-9A-Fa-f]{16})\.legacy\.export\.', path.name)
        assert evidence, path
        actual_legacy_offsets.append(int(evidence[1], 16))
    assert Counter(actual_legacy_offsets) == Counter(jpeg_offsets), actual_legacy_offsets
    reports = list(logs.rglob('*_report.txt'))
    assert len(reports) == 1, reports
    modern_ranges = [(int(start), int(end), int(size)) for start, end, size in re.findall(
        r'^EOI_FOUND_NOT_PIXEL_VERIFIED start=(\d+) end=(\d+) bytes=(\d+)',
        reports[0].read_text(encoding='utf-8-sig'), re.M)]
    assert Counter(modern_ranges) == Counter((at, at + len(images['jpeg']), len(images['jpeg']))
                                            for at in jpeg_offsets), modern_ranges
    for kind in ('PNG', 'HEIC', 'GIF'):
        found = [p for p in files if p.relative_to(output).parts[0] == kind]
        expected = Counter((len(data), digest(data)) for _, family, data in sentinel_locations
                           if family == kind)
        assert Counter((p.stat().st_size, digest(p.read_bytes())) for p in found) == expected, (kind, found)
    stages, raw, invalid, finished = delivered_notices(status)
    assert stages > 0 and raw >= 1 and invalid == 0 and finished == 1, status
    stage_order = ['Camera RAW', 'HEIC/HEIF/AVIF', 'Extra images']
    positions = [status.index('Stage: ' + stage + ' | ') for stage in stage_order]
    assert positions == sorted(positions), status
    assert 'NATIVE_LAST_FINISHED ' + str(source) in status
    assert not list(output.rglob('*.csv'))
    return {'status': 'PASS', 'logical_bytes': logical, 'allocated_bytes': allocated,
            'candidate_offset': candidate_at, 'ifd_offset': ifd_at,
            'relative_ifd': relative_ifd, 'declared_array_count': array_count,
            'nonzero_metadata_candidate': nonzero_candidate,
            'raw_originals': 4, 'modern_jpeg': 2, 'legacy_jpeg': 2,
            'later_sentinel_families': ['PNG', 'HEIC', 'GIF'], 'formats': '*',
            'raw_locations': [(at, kind, len(data), digest(data)) for at, kind, data in raw_locations],
            'sentinel_locations': [(at, kind, len(data), digest(data)) for at, kind, data in sentinel_locations],
            'modern_report_ranges': modern_ranges, 'legacy_source_offsets': actual_legacy_offsets,
            'raw_progress_notices': raw, 'memory': metrics, 'process_timeout_seconds': 600,
            'scope': 'synthetic sparse witness geometry through actual All Formats MFC Batch; nested/later originals and post-RAW HEIF/Extra stages retained; no actual user-file or huge historical run'}



def native_heif_budget_sparse(candidate, root):
    from HeifBudgetRegression import container, zero_extents, ftyp
    import struct
    root.mkdir()
    inputs = root / 'inputs'; inputs.mkdir()
    source = inputs / 'heif_budget_4_5g.bin'
    logical = (1 << 32) + (1 << 29)
    giant, huge_meta, zero_at = 64 * 1024 * 1024, 128 * 1024 * 1024, 512 * 1024 * 1024
    nested, zero, avif = container(), zero_extents(65538, 65535), container(b'avif', b'avifmif1')
    large_ftyp = struct.pack('>I4s4sI', 2 * 1024 * 1024 * 1024 + 16, b'ftyp', b'heic', 0)
    large_meta = ftyp() + struct.pack('>I4s', 300 * 1024 * 1024, b'meta')
    heif_sources = [(giant + 65536, 'HEIC', nested), (zero_at, 'HEIC', zero),
                    ((1 << 32) + 65536, 'AVIF', avif)]
    images = fixture_images()
    others = [(giant + 131072, 'JPG', images['jpeg']),
              ((1 << 32) + 131072, 'PNG', images['png']),
              ((1 << 32) + 196608, 'GIF', images['extra'])]
    spans = [(giant, large_ftyp), (huge_meta, large_meta)] + [(at, data) for at, _, data in heif_sources + others]
    spans.append((logical - 1, b'\0'))
    allocated = write_windows_sparse(source, spans)
    metrics = {}
    output, _, status = invoke(candidate, inputs, root / 'candidate', formats='*',
        memory_metrics=metrics, private_limit=384 * 1024 * 1024, timeout=600)
    files = originals(output)
    actual_heif = Counter((p.relative_to(output).parts[0], p.stat().st_size, digest(p.read_bytes()))
        for p in files if p.relative_to(output).parts[0] in ('HEIC', 'HEIF', 'AVIF'))
    expected_heif = Counter((kind, len(data), digest(data)) for _, kind, data in heif_sources)
    assert actual_heif == expected_heif, (actual_heif, expected_heif)
    for kind in ('PNG', 'GIF'):
        actual = Counter((p.stat().st_size, digest(p.read_bytes())) for p in files if p.relative_to(output).parts[0] == kind)
        expected = Counter((len(data), digest(data)) for _, family, data in others if family == kind)
        assert actual == expected, (kind, actual, expected)
    jpeg = [p for p in files if p.relative_to(output).parts[0] == 'JPG']
    assert len(jpeg) == 2 and all(digest(p.read_bytes()) == digest(images['jpeg']) for p in jpeg), jpeg
    assert any('.carver.export.' in p.name for p in jpeg) and any('.legacy.export.' in p.name for p in jpeg)
    assert re.search(r'HEIC/HEIF/AVIF: extracted 3, deep checked 0', status), status
    assert 'NATIVE_LAST_FINISHED ' + str(source) in status
    assert not list(output.rglob('*.csv'))
    return {'status': 'PASS', 'logical_bytes': logical, 'allocated_bytes': allocated,
        'heif_originals': 3, 'jpeg_originals': 2, 'later_families': ['PNG', 'GIF'],
        'zero_width_extents': 65538 * 65535, 'memory': metrics,
        'journals_created': False, 'scope': 'synthetic sparse all-format MFC Batch; actual user source unavailable'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference-exe', type=Path, required=True)
    parser.add_argument('--candidate-exe', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--work-dir', type=Path,
                        help='Retain native input/output/status files for CI diagnostics')
    args = parser.parse_args()
    assert os.name == 'nt', 'This regression requires actual Windows MFC/WIC execution'
    for executable in (args.reference_exe, args.candidate_exe):
        assert executable.is_file(), executable
    if args.work_dir:
        args.work_dir.mkdir(parents=True, exist_ok=False)
    context = nullcontext(str(args.work_dir)) if args.work_dir else tempfile.TemporaryDirectory(prefix='native_batch_9b_')
    with context as temporary:
        root = Path(temporary)
        result = {'min_bytes': MIN_BYTES, 'max_bytes': MAX_BYTES,
                  'scope': 'actual production MFC Core + Doc RunBatchWorker + Windows file APIs/codecs; test-only startup/window receiver',
                  'diagnostics_directory': str(root) if args.work_dir else None,
                  'status': 'PENDING'}
        failed = []
        groups = [
            ('native_no_loss', lambda: compare_native(args.reference_exe, args.candidate_exe, root)),
            ('native_jp2_stability', lambda: jp2_repeat(args.candidate_exe, root / 'jp2')),
            ('native_wic_batch', lambda: wic_batch(args.reference_exe, args.candidate_exe, root / 'wic')),
            ('native_large_sparse', lambda: large_sparse_batch(args.candidate_exe, root / 'large_sparse')),
            ('native_raw_bounded', lambda: raw_bounded_batch(args.candidate_exe, root / 'raw_bounded')),
            ('native_stage_progress', lambda: native_stage_progress(args.candidate_exe, root / 'stage_progress')),
            ('native_remaining_stage', lambda: native_remaining_stage(args.candidate_exe, root / 'remaining_stage')),
            ('native_tiff_initial_ifd_sparse', lambda: native_tiff_initial_ifd_sparse(args.candidate_exe, root / 'tiff_initial_ifd')),
            ('native_raw_inbounds_sparse', lambda: native_raw_inbounds_sparse(args.candidate_exe, root / 'raw_inbounds')),
            ('native_raw_export_range_sparse', lambda: native_raw_export_range_sparse(args.candidate_exe, root / 'raw_export_range')),
            ('native_heif_budget_sparse', lambda: native_heif_budget_sparse(args.candidate_exe, root / 'heif_budget')),
        ]
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=2), encoding='utf-8')
        for name, action in groups:
            try:
                result[name] = action()
                print(name + ': PASS')
            except Exception as error:
                detail = traceback.format_exc()
                result[name] = {'status': 'FAIL', 'error': str(error), 'traceback': detail}
                failed.append(name)
                print(name + ': FAIL\n' + detail, file=sys.stderr)
            # A later failure/crash cannot turn earlier failures into a PASS.
            result['status'] = 'FAIL' if failed else 'PENDING'
            args.report.write_text(json.dumps(result, indent=2), encoding='utf-8')
        result['status'] = 'FAIL' if failed else 'PASS'
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2), encoding='utf-8')
    if failed:
        raise SystemExit('Real MFC Batch regression failed: ' + ', '.join(failed))
    print('Real MFC Batch: frozen/native no-loss, default min/max/workers, two-worker parity, WIC, JP2 stability and sparse >4GiB modern/legacy PASS')


if __name__ == '__main__':
    main()
