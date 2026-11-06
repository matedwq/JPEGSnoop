"""Exercise the real MFC Batch, including legacy decoder, WIC and worker pool.

Run only on Windows after Run_Windows_Native_Batch.ps1 builds both projects.
The frozen/native comparison has no missing-output allowances. The separately
authorized JP2/J2K duplicate policy is tested with explicit distinct byte sets.
"""
import argparse
from collections import Counter
import csv
from contextlib import nullcontext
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
           auto_repair=False, repair_existing=False, timeout=180):
    destination.mkdir(parents=True, exist_ok=True)
    output, logs = destination / 'EXTRACTED', destination / 'logs'
    output.mkdir(exist_ok=True)
    logs.mkdir(exist_ok=True)
    status = destination / 'native_status.txt'
    result = subprocess.run([str(executable), str(source), str(logs), str(output),
                             formats, str(workers), str(int(auto_repair)),
                             str(int(repair_existing)), str(status)],
                            capture_output=True, timeout=timeout, check=False)
    text = status.read_text(encoding='utf-8') if status.exists() else '(no native status file)'
    assert result.returncode == 0, (result.returncode, text, result.stdout, result.stderr)
    configured = f'NATIVE_DEFAULTS min={MIN_BYTES} max={MAX_BYTES} configured_workers=1 requested_workers={workers or 1}'
    assert configured in text, text
    assert 'NATIVE_BATCH_SUCCESS' in text, text
    assert f'Batch workers: requested {workers or 1}, started ' in text, text
    return output, logs, text


def originals(directory):
    return sorted(path for path in directory.rglob('*') if path.is_file()
                  and path.suffix.lower() not in ('.txt', '.tsv', '.csv'))


def native_manifest(directory, sources):
    records = []
    for path in originals(directory):
        assert '.writing' not in path.name, path
        assert 'RECOVERED' not in str(path.relative_to(directory)), path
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
        kind = path.relative_to(directory).parts[0]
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
