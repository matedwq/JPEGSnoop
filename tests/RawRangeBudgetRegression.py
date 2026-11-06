"""Exercise RAW export-range proofs without losing eligible original bytes.

Build RawRangeBudgetCli.cpp with CameraRawRecovery.cpp and the signature
scanner (C++17). Define RAW_RANGE_BUDGET_CURRENT only for the candidate;
compile the same probe without that macro against frozen 59b3 for comparison.
The large case uses a sparse 4.5 GiB source; Python never reads it whole.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import time

from RawBoundedTraversalRegression import (ALL_RAW, MIN_BYTES, MAX_BYTES, sha,
    node_tags, graph_raw, simple_raw, raf_raw, cr3_raw, semantic_cases,
    require_preserved, child_memory_limit)


def invoke(executable, source, output, maximum, *, minimum=MIN_BYTES,
           repair=False, indexed=False, timeout=45):
    started = time.perf_counter()
    command = [str(executable), str(source), str(output), ','.join(ALL_RAW),
               str(int(repair)), str(int(indexed)), str(maximum), str(minimum)]
    result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8',
                            timeout=timeout, check=False,
                            preexec_fn=child_memory_limit if os.name != 'nt' else None)
    assert result.returncode == 0, (command, result.returncode, result.stdout[-6000:], result.stderr)
    records, repairs, cuts, stats, observed = [], [], [], None, None
    for line in result.stdout.splitlines():
        fields = line.split('\t')
        if fields[0] == 'original':
            path, numbers = Path(fields[1]), list(map(int, fields[4:]))
            data = path.read_bytes()
            assert len(data) >= minimum and (not maximum or len(data) <= maximum), line
            assert len(data) == numbers[1], line
            with source.open('rb') as handle:
                handle.seek(numbers[0])
                assert handle.read(len(data)) == data, ('Original changed source bytes', line)
            keys = ('offset', 'bytes', 'width', 'height', 'ifds', 'segments', 'complete',
                    'broken_link', 'link_bytes', 'invalid_next', 'damaged', 'range_fallback',
                    'has_raw_data', 'ordinal')
            records.append(dict(zip(keys, numbers), format=fields[2], verdict=fields[3],
                                sha256=sha(data), path=str(path)))
        elif fields[0] == 'repair':
            path = Path(fields[1])
            repairs.append({'sha256': sha(path.read_bytes()), 'bytes': path.stat().st_size,
                            'method': fields[3], 'original_ordinal': int(fields[4])})
        elif fields[0] == 'stats':
            stats = list(map(int, fields[1:]))
        elif fields[0] == 'observe':
            observed = dict(zip(('calls', 'cuts', 'enters', 'leaves', 'array_index', 'array_count'),
                                map(int, fields[1:])))
        elif fields[0] == 'cut':
            keys = ('candidate', 'ifd', 'entry_index', 'entry_count', 'array_index', 'array_count',
                    'legacy', 'size_flag', 'maximum', 'lower_bound')
            cuts.append(dict(zip(keys, map(int, fields[1:]))))
    assert stats is not None and observed is not None, result.stdout
    assert observed['enters'] == observed['leaves'], observed
    assert observed['cuts'] == len(cuts), (observed, cuts)
    for cut in cuts:
        assert cut.get('size_flag') == 1 and cut.get('maximum') == maximum, cut
        assert maximum and cut.get('lower_bound', 0) > maximum, cut
    return {'records': records, 'repairs': repairs, 'stats': stats, 'cuts': cuts,
            'observed': observed, 'elapsed_seconds': time.perf_counter() - started}


def zero_array(*, count=8192, late=False):
    """Offset zero is ignored by Reference, even for an out-of-line array."""
    tags, vendor = node_tags('ORF')
    tags.append((330, 4, count, 0))
    data = bytearray(graph_raw([{'tags': tags}], {'vendor': vendor}))
    prefix_bytes = len(data)
    if late:
        late_at = 32768
        # The array sees this pointer inside uninterpreted pixel bytes. The
        # old <=500000 compatibility traversal deliberately ignores the array.
        pixel_at = len(data) - 8192
        data[pixel_at:] = bytes(8192)
        struct.pack_into('<I', data, pixel_at + (-pixel_at % 4), late_at)
        data.extend(bytes(max(0, late_at + 18 - len(data))))
        struct.pack_into('<HHHIII', data, late_at, 1, 65000, 4, 1, 7, 0)
    data.extend(bytes(max(0, count * 4 + 32 - len(data))))
    return bytes(data), prefix_bytes


def fallback_chain():
    result = bytearray(b'IIRO' + struct.pack('<I', 8))
    for index in range(1025):
        start = len(result)
        tags = [(256, 4, 1, 1), (257, 4, 1, 1), (258, 3, 1, 8),
                (259, 3, 1, 1), (262, 3, 1, 32803), (273, 4, 1, start + 114),
                (277, 3, 1, 1), (278, 4, 1, 1), (279, 4, 1, 1)]
        result += struct.pack('<H', len(tags))
        for tag, typ, count, value in tags:
            result += struct.pack('<HHI', tag, typ, count)
            result += struct.pack('<H', value) + b'\0\0' if typ == 3 else struct.pack('<I', value)
        result += struct.pack('<I', start + 116 if index < 1024 else 0)
        result += bytes([index % 256, 0])
    return bytes(result), 8 + 1024 * 116 - 1


def late_dng_after_cap():
    data, old_end = fallback_chain()
    data = bytearray(data)
    final_ifd = 8 + 1024 * 116
    struct.pack_into('<H', data, final_ifd, 10)
    insertion = final_ifd + 2 + 9 * 12
    data[insertion:insertion] = struct.pack('<HHII', 50706, 1, 4, 0x00000401)
    struct.pack_into('<I', data, final_ifd + 2 + 5 * 12 + 8, final_ifd + 126)
    return bytes(data), old_end


def lookahead_prefix(count, relative=32768, dummy_base=65536):
    tags, _ = node_tags('ORF')
    tags = [tag for tag in tags if tag[0] != 271]
    tags.append((330, 4, count, 0))
    data = bytearray(graph_raw([{'tags': tags}], {'pixels': bytes(8192)}))
    # More than 16 distinct, physically valid far addresses contain invalid
    # zero-entry IFDs. The valid target at array element1024 must therefore be
    # discovered by the periodic lookahead, not its first-few-target shortcut.
    for index in range(32):
        struct.pack_into('<I', data, 512 + index * 4, dummy_base + index * 64)
    struct.pack_into('<I', data, 1024 * 4, relative)
    return bytes(data)


def lookahead_mirror(valid=True):
    count, relative = 500001, 32768
    prefix = lookahead_prefix(count, relative)
    data = bytearray(prefix)
    data.extend(bytes(count * 4 + 32 - len(data)))
    if valid:
        struct.pack_into('<HHHIII', data, relative, 1, 65000, 4, 1, 7, 0)
    return bytes(data), prefix


def late_classification(dng=False):
    tags, vendor = node_tags('NEF', make='Generic')
    tags = [(tag, typ, count, 1 if tag == 259 else value) for tag, typ, count, value in tags]
    tags.append((330, 4, 1, ('node', 1)))
    late = [(271, 2, 6, ('data', 'nikon', 0))]
    if dng:
        late.append((50706, 1, 4, 0x00000401))
    return graph_raw([{'tags': tags}, {'tags': late}],
                     {'vendor': vendor, 'nikon': b'NIKON\0'}, kind='NEF')


def mirror_sparse():
    # Small old/new mirror of the user's late valid IFD + huge zero-offset
    # SubIFD array. Its old full traversal remains cheap enough to compare.
    relative_ifd, count = 24576, 16384
    tags, vendor = node_tags('ORF')
    tags.append((330, 4, count, 0))
    # Build the directory at the desired offset while retaining real pixels.
    near = graph_raw([{'tags': tags}], {'vendor': vendor})
    shift = relative_ifd - 8
    result = bytearray(b'IIRO' + struct.pack('<I', relative_ifd))
    result.extend(bytes(shift))
    result += near[8:]
    for index, (tag, _, count, value) in enumerate(tags):
        if isinstance(value, tuple):
            field = relative_ifd + 2 + index * 12 + 8
            struct.pack_into('<I', result, field, struct.unpack_from('<I', near, 8 + 2 + index * 12 + 8)[0] + shift)
    result.extend(bytes(max(0, 16384 * 4 + 64 - len(result))))
    return bytes(result)


def small_cases():
    # name, source bytes, maximum, expected original count, expected cuts,
    # optional exact retained payload. None means use frozen byte comparison.
    cases = []
    for kind in ALL_RAW:
        payload = raf_raw() if kind == 'RAF' else cr3_raw() if kind == 'CR3' else simple_raw(kind)
        cases.append((kind.lower() + '_inclusive_max', payload, len(payload), 1, False, payload))
        cases.append((kind.lower() + '_one_byte_over', payload, len(payload) - 1, 0, None, None))
    zero, zero_prefix = zero_array()
    cases.append(('zero_offset_not_array_extent', zero, zero_prefix, 1, False, zero[:zero_prefix]))
    tags, vendor = node_tags('ORF')
    outside = graph_raw([{'tags': tags + [(65001, 4, 0x100000, 0x70000000)]}], {'vendor': vendor})
    cases.append(('metadata_outside_eof_not_extent', outside, len(outside), 1, False, outside))
    clipped = graph_raw([{'tags': tags + [(330, 4, 16384, 1)]}], {'vendor': vendor})
    cases.append(('metadata_clipped_to_eligible_eof', clipped, len(clipped), 1, False, clipped))
    for tag, label in ((330, 'subifd_array'), (65001, 'uninterpreted_metadata')):
        oversized = graph_raw([{'tags': tags + [(tag, 4, 8192, ('data', 'array', 0))]}],
                              {'vendor': vendor, 'array': bytes(8192 * 4)})
        cases.append((label + '_proves_oversize', oversized, 16384, 0, True, None))
    bad_next = graph_raw([{'tags': tags, 'next': 32768}], {'vendor': vendor})
    cases.append(('invalid_late_next_has_no_span', bad_next + bytes(65536 - len(bad_next)),
                  len(bad_next), 1, False, bad_next))
    nef_tags, nef_vendor = node_tags('NEF')
    overflow = graph_raw([{'tags': nef_tags + [(65001, 16, 1 << 63, 128)]}],
                         {'vendor': nef_vendor}, kind='NEF', big=True)
    cases.append(('count_unit_overflow_not_extent', overflow, len(overflow), 1, False, overflow))
    for dng in (False, True):
        payload = late_classification(dng)
        cases.append(('late_dng' if dng else 'late_nef_vendor', payload, len(payload),
                      0 if dng else 1, False, None if dng else payload))
    chain, old_end = fallback_chain()
    cases.append(('historical_1024_ifd_fallback', chain, old_end, 1, True, chain[:old_end]))
    late_dng, old_end = late_dng_after_cap()
    # The old complete traversal identifies DNG and yields no RAW output.
    # The max-aware traversal has not classified that late IFD; its explicitly
    # incomplete, nonrepairable legacy prefix is an allowed additional output.
    cases.append(('late_dng_beyond_cap_extra_partial', late_dng, old_end, 1, True, late_dng[:old_end]))
    zero_late, prefix = zero_array(count=500001, late=True)
    cases.append(('zero_offset_historical_array_fallback', zero_late, prefix, 1, True, zero_late[:prefix]))
    cases.append(('late_ifd_zero_array_small_mirror', mirror_sparse(), 16384, 0, True, None))
    # The optional maximum 0 must preserve the previous complete traversal.
    for label in ('steady_half_full_queue', 'overlap_subarray_next_repair', 'vendor_lifo_dimensions'):
        payload = next(data for name, data, _ in semantic_cases() if name == label)
        cases.append((label + '_unlimited', payload, 0, 1, False, payload))
    cases.append(('zero_array_unlimited', zero, 0, 1, False, zero[:zero_prefix]))
    for valid in (False, True):
        data, prefix = lookahead_mirror(valid)
        cases.append(('periodic_' + ('valid' if valid else 'invalid') + '_far_ifd',
                      data, len(prefix), 1, valid, prefix))
    data, _ = lookahead_mirror()
    cases.append(('periodic_valid_far_ifd_unlimited', data, 0, 1, False, data[:32768 + 18]))
    return cases


def run_small(candidate, root, baseline=None):
    results = []
    for name, payload, maximum, count, cuts, exact in small_cases():
        source = root / (name + '.bin')
        source.write_bytes(payload)
        for repair in (False, True):
            label = name + ('_repair' if repair else '_raw')
            old = invoke(baseline, source, root / (label + '_old'), maximum, repair=repair) if baseline else None
            new = invoke(candidate, source, root / (label + '_new'), maximum, repair=repair)
            assert len(new['records']) == count, (label, new)
            if exact is not None:
                assert Counter(r['sha256'] for r in new['records']) == Counter([sha(exact)]), (label, new)
            if cuts is not None:
                assert bool(new['cuts']) == cuts, (label, new['cuts'])
            if name == 'periodic_valid_far_ifd':
                assert len(new['cuts']) == 1, (label, new['cuts'])
                proof = new['cuts'][0]
                assert not proof['legacy'] and proof['ifd'] == 32768, proof
                assert proof['array_index'] == 1024 and proof['array_count'] == 500001, proof
            if old:
                if name == 'late_dng_beyond_cap_extra_partial':
                    assert not old['records'] and not old['repairs'], old
                    require_preserved(old, new)
                    assert new['records'][0]['range_fallback'] and not new['records'][0]['complete'], new
                    assert not new['repairs'], new
                else:
                    require_preserved(old, new, strict_metadata=True)
            indexed = invoke(candidate, source, root / (label + '_index'), maximum, repair=repair, indexed=True)
            require_preserved(new, indexed, strict_metadata=True)
            assert new['stats'] == indexed['stats'], (label, new['stats'], indexed['stats'])
            results.append({'case': label, 'status': 'PASS', 'maximum': maximum,
                            'originals': len(new['records']), 'repairs': len(new['repairs']),
                            'primary_cuts': sum(not c['legacy'] for c in new['cuts']),
                            'legacy_cuts': sum(c['legacy'] for c in new['cuts'])})
            if name == 'late_dng_beyond_cap_extra_partial':
                results[-1]['allowed_addition'] = 'incomplete nonrepairable legacy prefix; late full DNG classification not reached'
            print(label + ': PASS')
    return results


def write_sparse(path, spans):
    with path.open('w+b') as handle:
        if os.name == 'nt':
            import ctypes
            from ctypes import wintypes
            import msvcrt
            kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            ioctl = kernel.DeviceIoControl
            ioctl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                              wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
            ioctl.restype = wintypes.BOOL
            returned = wintypes.DWORD()
            assert ioctl(msvcrt.get_osfhandle(handle.fileno()), 0x900C4, None, 0,
                         None, 0, ctypes.byref(returned), None), ctypes.WinError(ctypes.get_last_error())
        for at, payload in spans:
            handle.seek(at)
            assert handle.write(payload) == len(payload)
        handle.flush()
        os.fsync(handle.fileno())
    if os.name != 'nt':
        allocated = path.stat().st_blocks * 512
        assert allocated < 1024 * 1024, allocated
        return allocated
    return None


def run_large(candidate, root):
    candidate_at, ifd_at, array_count = 454807548, 685903943, 939524312
    relative = ifd_at - candidate_at
    logical = (1 << 32) + (1 << 29)
    assert relative > MAX_BYTES and array_count * 4 <= logical - candidate_at
    # A valid directory table, not its pointer alone, proves the oversized
    # source span. At this point its 939M-element array must remain untouched.
    directory = struct.pack('<H', 1) + struct.pack('<HHII', 330, 4, array_count, 0) + bytes(4)
    sentinels = [(ifd_at + 65536, 'ORF', simple_raw('ORF')),
                 (ifd_at + 131072, 'NEF', simple_raw('NEF')),
                 ((1 << 32) + 65536, 'RAF', raf_raw()),
                 ((1 << 32) + 131072, 'CR3', cr3_raw())]
    source = root / 'range_proof_4_5g.bin'
    # Also exercise a near IFD whose actual, nonzero metadata reference proves
    # a span >200 MiB before the enormous array is expanded.
    array_candidate = 128 * 1024 * 1024
    array_directory = struct.pack('<H', 1) + struct.pack('<HHII', 330, 4, array_count, 256) + bytes(4)
    lookahead_candidate = 64 * 1024 * 1024
    lookahead_data = lookahead_prefix(array_count, relative, 512 * 1024 * 1024)
    lookahead_ifd = lookahead_candidate + relative
    lookahead_directory = struct.pack('<HHHIII', 1, 65000, 4, 1, 7, 0)
    spans = [(lookahead_candidate, lookahead_data), (lookahead_ifd, lookahead_directory),
             (array_candidate, b'IIRO' + struct.pack('<I', 8) + array_directory),
             (candidate_at, b'IIRO' + struct.pack('<I', relative)), (ifd_at, directory)]
    spans += [(at, data) for at, _, data in sentinels] + [(logical - 1, b'\0')]
    allocated = write_sparse(source, spans)
    assert source.stat().st_size == logical
    new = invoke(candidate, source, root / 'large_outputs', MAX_BYTES, timeout=180)
    expected = Counter((kind, at, len(data), sha(data)) for at, kind, data in sentinels)
    expected[('ORF', lookahead_candidate, len(lookahead_data), sha(lookahead_data))] += 1
    actual = Counter((r['format'], r['offset'], r['bytes'], r['sha256']) for r in new['records'])
    assert actual == expected, (actual, expected, new)
    cuts = [c for c in new['cuts'] if c['candidate'] == candidate_at]
    assert len(cuts) == 2 and {c['legacy'] for c in cuts} == {0, 1}, cuts
    for cut in cuts:
        assert cut['ifd'] == ifd_at and cut['entry_index'] == 0, cut
        assert cut['array_index'] == 0 and cut['array_count'] == 0, cut
    reference_cuts = [c for c in new['cuts'] if c['candidate'] == array_candidate]
    assert len(reference_cuts) == 2 and {c['legacy'] for c in reference_cuts} == {0, 1}, reference_cuts
    for cut in reference_cuts:
        assert cut['ifd'] == array_candidate + 8 and cut['array_index'] == 0 and cut['array_count'] == 0, cut
    lookahead_cuts = [c for c in new['cuts'] if c['candidate'] == lookahead_candidate]
    assert len(lookahead_cuts) == 1 and not lookahead_cuts[0]['legacy'], lookahead_cuts
    proof = lookahead_cuts[0]
    assert proof['ifd'] == lookahead_ifd and proof['array_index'] == 1024, proof
    assert proof['array_count'] == array_count and proof['lower_bound'] == relative + 18, proof
    prefix = next(r for r in new['records'] if r['offset'] == lookahead_candidate)
    assert prefix['range_fallback'] and not prefix['complete'], prefix
    assert new['observed']['array_index'] == 1024 and new['observed']['array_count'] == array_count, new['observed']
    assert new['stats'][4] >= 1, new['stats']
    result = {'case': '4_5g_late_valid_ifd_939m_zero_array', 'status': 'PASS',
              'logical_bytes': logical, 'allocated_bytes': allocated,
              'candidate_offset': candidate_at, 'ifd_offset': ifd_at,
              'relative_ifd': relative, 'declared_array_count': array_count,
              'maximum': MAX_BYTES, 'minimum': MIN_BYTES,
              'cuts': cuts, 'nonzero_metadata_cuts': reference_cuts,
              'zero_offset_periodic_lookahead_cut': lookahead_cuts,
              'observed': new['observed'], 'retained_eligible_fallbacks': 1,
              'later_exact_originals': len(sentinels), 'total_originals': len(new['records']),
              'elapsed_seconds': new['elapsed_seconds'],
              'scope': 'synthetic sparse source matching supplied offsets/count; actual user source was unavailable; no huge historical traversal'}
    print(result['case'] + ': PASS %.3fs' % new['elapsed_seconds'])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--baseline-cli', type=Path)
    parser.add_argument('--small-only', action='store_true', help='Development check; omits the 4.5 GiB sparse regression explicitly')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='raw_range_b4_') as temporary:
        root = Path(temporary)
        results = run_small(args.candidate.resolve(), root,
                            args.baseline_cli.resolve() if args.baseline_cli else None)
        if not args.small_only:
            results.append(run_large(args.candidate.resolve(), root))
    report = {'status': 'PASS', 'baseline': str(args.baseline_cli) if args.baseline_cli else None,
              'large_case_run': not args.small_only, 'cases': results,
              'scope': 'actual RAW parser byte/offset/multiplicity/metadata and retained repairs; bounded range proof without traversal quotas'}
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('RAW range budget:', len(results), 'runtime cases PASS')


if __name__ == '__main__':
    main()
