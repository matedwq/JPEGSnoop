"""Runtime RAW traversal/no-loss tests, including disk-spilled graph state.

python RawBoundedTraversalRegression.py CANDIDATE [--tiny-cli TINY]
    [--baseline-cli FROZEN_59B] [--report RESULTS.json]

All originals use the production 2048 B..200 MiB range. Structural RAW data
prove byte/offset/metadata preservation, not reconstructed sensor pixels.
"""
import argparse
import array
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time

ALL_RAW = ('NEF', 'CR2', 'ARW', 'RAF', 'ORF', 'RW2', 'PEF', 'SRW', 'CR3')
MIN_BYTES = 2048
MAX_BYTES = 200 * 1024 * 1024


def sha(data):
    return hashlib.sha256(data).hexdigest()


def integer_bytes(values, big=False, little=True):
    result = array.array('Q' if big else 'I', values)
    if (sys.byteorder == 'little') != little:
        result.byteswap()
    return result.tobytes()


def node_tags(kind='ORF', *, make=None, width=64, height=128):
    names = {'NEF': 'NIKON', 'CR2': 'Canon', 'ARW': 'SONY', 'ORF': 'OLYMPUS',
             'RW2': 'Panasonic', 'PEF': 'PENTAX', 'SRW': 'SAMSUNG'}
    vendor = (make if make is not None else names.get(kind, 'Generic')).encode() + b'\0'
    compression = {'NEF': 34713, 'ARW': 32767, 'PEF': 65535, 'SRW': 32770}.get(kind, 1)
    return [(256, 4, 1, width), (257, 4, 1, height), (259, 3, 1, compression),
            (262, 3, 1, 32803), (271, 2, len(vendor), ('data', 'vendor', 0)),
            (273, 4, 1, ('data', 'pixels', 0)), (279, 4, 1, 8192)], vendor


def graph_raw(nodes, buffers=None, *, kind='ORF', big=False, little=True,
              raw_ifd=None):
    """Exact TIFF graph with shared/overlapping arrays and explicit node order.

    A tag is (tag,type,count,value). Values may reference ('node',index) or
    ('data',name,byte_delta). Buffer values are bytes or lists of node/offset
    references, encoded as the file's pointer size.
    """
    buffers = dict(buffers or {})
    buffers.setdefault('pixels', bytes((i * 19 + 7) % 251 for i in range(8192)))
    order = '<' if little else '>'
    pack = lambda fmt, *args: struct.pack(order + fmt, *args)
    header = 16 if big or kind == 'CR2' else 8
    count_size, entry_size, pointer_size = (8, 20, 8) if big else (2, 12, 4)
    offsets, at = [], header
    for node in nodes:
        offsets.append(at)
        at += count_size + len(node['tags']) * entry_size + pointer_size
    data_offsets = {}
    for name, values in buffers.items():
        data_offsets[name] = at
        at += len(values) if isinstance(values, bytes) else len(values) * pointer_size

    def resolve(value):
        if isinstance(value, tuple):
            if value[0] == 'node':
                return offsets[value[1]]
            if value[0] == 'data':
                return data_offsets[value[1]] + value[2]
            raise AssertionError(value)
        return value

    if big:
        result = bytearray((b'II' if little else b'MM') + pack('HHHQ', 43, 8, 0, offsets[0]))
    else:
        magic = {'ORF': b'IIRO', 'RW2': b'IIU\0'}.get(kind, b'II*\0')
        if not little:
            magic = b'MMOR' if kind == 'ORF' else b'MM\0*'
        result = bytearray(magic + pack('I', offsets[0]))
        if kind == 'CR2':
            result += b'CR\x02\0' + pack('I', offsets[raw_ifd] if raw_ifd is not None else offsets[0])
    for node in nodes:
        result += pack('Q' if big else 'H', len(node['tags']))
        for tag, typ, count, value in node['tags']:
            # BigTIFF uses LONG8 for absolute strip/subdirectory pointers.
            if big and typ == 4 and tag in (273, 279, 330, 34665, 34853):
                typ = 16 if tag in (273, 279) else 18
            result += pack('HH', tag, typ) + pack('Q' if big else 'I', count)
            if typ == 2 and count <= pointer_size and isinstance(value, tuple) and value[0] == 'data':
                inline = buffers[value[1]][value[2]:value[2] + count]
                result += inline + bytes(pointer_size - len(inline))
                continue
            numeric = resolve(value)
            result += pack('H', numeric) + bytes(pointer_size - 2) if typ == 3 else pack('Q' if big else 'I', numeric)
        result += pack('Q' if big else 'I', resolve(node.get('next', 0)))
    for values in buffers.values():
        result += values if isinstance(values, bytes) else integer_bytes((resolve(v) for v in values), big, little)
    assert len(result) == at
    return bytes(result)


def simple_raw(kind, *, big=False):
    tags, vendor = node_tags(kind)
    return graph_raw([{'tags': tags}], {'vendor': vendor}, kind=kind, big=big)


def raf_raw():
    header = bytearray(108)
    header[:16] = b'FUJIFILMCCD-RAW '
    header[16:20] = b'0201'
    jpeg, metadata = b'\xff\xd8\xff\xd9', b'META'
    raw = bytes((i * 7 + 13) % 251 for i in range(8192))
    for field, value in zip((84, 88, 92, 96, 100, 104),
                            (108, len(jpeg), 112, len(metadata), 116, len(raw))):
        struct.pack_into('>I', header, field, value)
    return bytes(header) + jpeg + metadata + raw


def cr3_raw():
    def box(name, value):
        return struct.pack('>I', len(value) + 8) + name + value
    return (box(b'ftyp', b'crx \0\0\0\1crx isom') + box(b'moov', box(b'free', b'contents')) +
            box(b'mdat', bytes((i * 23 + 3) % 251 for i in range(8192))))


def fanout_raw(count, *, mode='valid', big=False, overlapping=False):
    tags, vendor = node_tags('ORF' if not big else 'NEF')
    tags.append((330, 4, count, ('data', 'subifds', 0)))
    if overlapping:
        tags.append((34665, 4, count - 1, ('data', 'subifds', 8 if big else 4)))
        tags.append((34853, 4, count, ('data', 'subifds', 0)))
    if mode == 'valid':
        nodes = [{'tags': tags}] + [{'tags': [(65000, 4, 1, i)]} for i in range(count)]
        values = [('node', i + 1) for i in range(count)]
    else:
        nodes = [{'tags': tags}]
        # Distinct valid integer values: no aliases can disguise growth.
        first = 0x170000000 if big else 0x70000000
        values = range(first, first + count) if mode == 'outside' else range(8, 8 + count)
    return graph_raw(nodes, {'vendor': vendor, 'subifds': values}, big=big,
                     kind='NEF' if big else 'ORF')


def steady_half_full_raw(pending=2048, chain=2048):
    """A real RAW graph keeps queued at half its first spilled hash capacity.

    Pop one pending job and follow a fresh NextIFD: this replaces one key at
    every step while the other pending jobs remain untouched. The old 59b2
    disk policy rebuilt the complete same-sized table on every replacement.
    """
    assert pending >= 2 and pending & (pending - 1) == 0 and chain >= 1
    tags, vendor = node_tags('ORF')
    tags.append((330, 4, pending, ('data', 'subifds', 0)))
    nodes = [{'tags': tags}] + [{'tags': [(65000, 4, 1, i)]}
                               for i in range(pending + chain)]
    nodes[pending]['next'] = ('node', pending + 1)
    for index in range(pending + 1, pending + chain):
        nodes[index]['next'] = ('node', index + 1)
    return graph_raw(nodes, {'vendor': vendor,
                            'subifds': [('node', i) for i in range(1, pending + 1)]})


def semantic_cases():
    cases = []
    for kind in ALL_RAW:
        data = raf_raw() if kind == 'RAF' else cr3_raw() if kind == 'CR3' else simple_raw(kind)
        cases.append((kind.lower(), data, False))
    cases += [('valid_fanout', fanout_raw(2049, overlapping=True), True),
              ('big_valid_fanout', fanout_raw(2049, big=True, overlapping=True), True),
              ('outside_fanout', fanout_raw(4097, mode='outside'), False),
              ('big_outside_highkeys', fanout_raw(4097, mode='outside', big=True), False),
              ('inside_invalid_fanout', fanout_raw(257, mode='inside'), False)]
    same = simple_raw('ORF')
    cases.append(('duplicate_offsets', same + b'GAP' + same + b'END' + raf_raw(), True))
    cases.append(('steady_half_full_queue', steady_half_full_raw(), True))
    tags, vendor = node_tags('ORF')
    tags += [(330, 4, 2, ('data', 'subifds', i * 4)) for i in range(256)]
    nodes = [{'tags': tags}] + [{'tags': [(65000, 4, 1, i)]} for i in range(257)]
    cases.append(('descriptor_spill_overlapping_views', graph_raw(nodes,
        {'vendor': vendor, 'subifds': [('node', i) for i in range(1, 258)]}), True))
    # Same queued target is first a SubIFD and then a NextIFD. Its role must
    # be promoted in place, including when the pending record is on disk.
    tags, vendor = node_tags('ORF')
    tags.append((330, 4, 1025, ('data', 'subifds', 0)))
    nodes = [{'tags': tags, 'next': ('node', 1)}]
    nodes += [{'tags': [(65000, 4, 1, i)]} for i in range(1024)]
    # Invalid IFD at index1: zero-entry count, explicitly repairable link.
    nodes[1] = {'tags': []}
    cases.append(('disk_pending_promotion', graph_raw(nodes, {'vendor': vendor,
        'subifds': [('node', i) for i in range(1, 1025)] + [('node', 1)]}), True))
    # LIFO role/order and first nonzero dimensions must match the old parser.
    tags, vendor = node_tags('CR2', width=0, height=0)
    tags.append((330, 4, 2, ('data', 'subifds', 0)))
    nodes = [{'tags': tags}, {'tags': [(256, 4, 1, 31), (257, 4, 1, 29)], 'next': ('node', 0)},
             {'tags': [(256, 4, 1, 47), (257, 4, 1, 43)]}]
    cases.append(('cr2_lifo_cycle', graph_raw(nodes, {'vendor': vendor,
        'subifds': [('node', 1), ('node', 2)]}, kind='CR2', raw_ifd=2), True))
    tags, vendor = node_tags('ORF')
    tags.append((330, 4, 1, ('node', 2)))
    nodes = [{'tags': tags, 'next': ('node', 1)}, {'tags': []},
             {'tags': [(65000, 4, 1, 1)], 'next': ('node', 3)}, {'tags': []}]
    cases.append(('two_invalid_next_links', graph_raw(nodes, {'vendor': vendor}), True))
    tags, vendor = node_tags('ORF')
    tags.append((330, 4, 1, 0x70000001))
    cases.append(('bad_sub_next_same_outside', graph_raw([{'tags': tags, 'next': 0x70000001}],
                                                       {'vendor': vendor}), False))
    # The SubIFD array overlaps the trailing NextIFD field. Zeroing that one
    # proven bad link also removes the bad SubIFD value: the historical repair
    # is useful and MUST survive eager rejection of impossible queue targets.
    tags, vendor = node_tags('NEF')
    tags = [(tag, typ, count, ('data', 'vendor', 4) if tag == 271 else value)
            for tag, typ, count, value in tags]
    next_at = 8 + 2 + (len(tags) + 1) * 12
    tags.append((330, 4, 2, next_at))
    cases.append(('overlap_subarray_next_repair', graph_raw(
        [{'tags': tags, 'next': 0xfffffff0}], {'vendor': bytes(4) + vendor}, kind='NEF'), False))
    # Last visited vendor wins, but the first nonzero dimensions are retained.
    tags, vendor = node_tags('ORF', make='Generic', width=0, height=0)
    tags = [(tag, typ, count, value) for tag, typ, count, value in tags if tag != 259]
    tags.append((259, 3, 1, 1))
    tags.append((330, 4, 2, ('data', 'subifds', 0)))
    nodes = [{'tags': tags}, {'tags': [(271, 2, 6, ('data', 'nikon', 0))]},
             {'tags': [(256, 4, 1, 47), (257, 4, 1, 43),
                       (271, 2, 5, ('data', 'sony', 0))]}]
    cases.append(('vendor_lifo_dimensions', graph_raw(nodes, {'vendor': vendor,
        'nikon': b'NIKON\0', 'sony': b'SONY\0', 'subifds': [('node', 1), ('node', 2)]},
        kind='NEF'), True))
    # A large legal BigTIFF table is streamed, independent of queue spilling.
    tags, vendor = node_tags('NEF')
    tags.extend((10000 + i, 4, 1, i) for i in range(13000))
    cases.append(('big_high_entries', graph_raw([{'tags': tags}], {'vendor': vendor},
                                              kind='NEF', big=True), True))
    return cases


def child_memory_limit():
    if os.name != 'nt':
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (192 * 1024 * 1024, 192 * 1024 * 1024))


def invoke(executable, source, output, *, formats=ALL_RAW, repair=False,
           indexed=False, bounded=False, timeout=90, expected_success=True, extra_env=None):
    command = [str(executable), str(source), str(output), ','.join(formats),
               str(int(repair)), str(int(indexed))]
    started = time.perf_counter()
    environment = os.environ.copy()
    environment.update(extra_env or {})
    result = subprocess.run(command, text=True, encoding='utf-8', capture_output=True, env=environment,
                            timeout=timeout, check=False,
                            preexec_fn=child_memory_limit if bounded and os.name != 'nt' else None)
    records, repairs, stats = [], [], None
    for line in result.stdout.splitlines():
        fields = line.split('\t')
        if fields[0] == 'original':
            path = Path(fields[1])
            numbers = list(map(int, fields[4:]))
            data = path.read_bytes()
            assert MIN_BYTES <= len(data) <= MAX_BYTES
            with source.open('rb') as handle:
                handle.seek(numbers[0])
                assert handle.read(len(data)) == data, ('Original changed source bytes', line)
            records.append({'format': fields[2], 'verdict': fields[3], 'offset': numbers[0],
                'bytes': numbers[1], 'width': numbers[2], 'height': numbers[3],
                'ifds': numbers[4], 'segments': numbers[5], 'complete': numbers[6],
                'broken_link': numbers[7], 'link_bytes': numbers[8], 'invalid_next': numbers[9],
                'damaged': numbers[10], 'range_fallback': numbers[11], 'has_raw_data': numbers[12],
                'ordinal': numbers[13], 'sha256': sha(data), 'path': str(path)})
        elif fields[0] == 'repair':
            path = Path(fields[1])
            repairs.append({'sha256': sha(path.read_bytes()), 'bytes': path.stat().st_size,
                            'method': fields[3], 'original_ordinal': int(fields[4])})
        elif fields[0] == 'stats':
            stats = list(map(int, fields[1:]))
    assert (result.returncode == 0) == expected_success, (result.returncode, command, result.stdout[-4000:], result.stderr)
    assert stats is not None
    return {'records': records, 'repairs': repairs, 'stats': stats, 'returncode': result.returncode,
            'elapsed_seconds': time.perf_counter() - started}


def original_key(record):
    return tuple(record[key] for key in ('format', 'offset', 'bytes', 'sha256', 'ordinal'))


def require_preserved(reference, candidate, *, strict_metadata=False):
    old, new = Counter(map(original_key, reference['records'])), Counter(map(original_key, candidate['records']))
    assert not old - new, ('LOST ORIGINALS or changed ordinal', old - new)
    assert not Counter(tuple(sorted(r.items())) for r in reference['repairs']) - Counter(
        tuple(sorted(r.items())) for r in candidate['repairs']), 'Lost a previously retained repaired copy'
    if strict_metadata:
        keys = ('format', 'offset', 'bytes', 'sha256', 'ordinal', 'width', 'height', 'ifds',
                'segments', 'complete', 'broken_link', 'link_bytes', 'invalid_next', 'verdict',
                'damaged', 'range_fallback', 'has_raw_data')
        assert Counter(tuple(r[k] for k in keys) for r in reference['records']) == Counter(
            tuple(r[k] for k in keys) for r in candidate['records']), 'Traversal order/metadata/NextIFD promotion changed'


def exercise(candidate, root, *, tiny=None, baseline=None, fault=None):
    results = []
    for name, payload, strict in semantic_cases():
        assert MIN_BYTES <= len(payload) <= MAX_BYTES
        source = root / (name + '.bin')
        source.write_bytes(b'PREFIX' + payload + b'TAIL')
        for repair in (False, True):
            label = name + ('_repair' if repair else '_raw')
            expected = invoke(baseline, source, root / (label + '_baseline'), repair=repair) if baseline else None
            ordinary = invoke(candidate, source, root / (label + '_candidate'), repair=repair)
            assert ordinary['records'], (label, ordinary)
            if expected:
                require_preserved(expected, ordinary, strict_metadata=strict)
            for indexed in (False, True):
                executable = tiny if tiny else candidate
                checked = invoke(executable, source, root / (label + ('_tiny_index' if indexed else '_tiny_full')),
                                 repair=repair, indexed=indexed, bounded=True)
                require_preserved(ordinary, checked, strict_metadata=True)
            results.append({'case': label, 'outputs': len(ordinary['records']), 'status': 'PASS'})
            print(label, 'PASS', len(ordinary['records']))
    selected_fixtures = [(name.upper(), data) for name, data, _ in semantic_cases()[:9]]
    source = root / 'all_nine_formats.bin'
    source.write_bytes(b'PREFIX' + b'GAP'.join(data for _, data in selected_fixtures))
    for selected in (ALL_RAW,) + tuple((kind,) for kind in ALL_RAW):
        label = 'selected_' + '_'.join(selected)
        checked = invoke(tiny if tiny else candidate, source, root / label,
                         formats=selected, indexed=True, bounded=True)
        expected_bytes = Counter((kind, sha(data)) for kind, data in selected_fixtures if kind in selected)
        assert Counter((r['format'], r['sha256']) for r in checked['records']) == expected_bytes
        if baseline:
            old = invoke(baseline, source, root / (label + '_baseline'), formats=selected)
            require_preserved(old, checked, strict_metadata=True)
        results.append({'case': label, 'status': 'PASS', 'outputs': len(checked['records'])})
    # A dense impossible fanout must not block valid later formats. It is
    # intentionally not sent to the unbounded historical parser at this size.
    bad = fanout_raw(1_200_000, mode='outside')
    sentinels = [('ORF', simple_raw('ORF')), ('NEF', simple_raw('NEF')),
                 ('RAF', raf_raw()), ('CR3', cr3_raw())]
    source = root / 'dense_bad_then_valid.bin'
    source.write_bytes(bad + b'PAD' + b'GAP'.join(data for _, data in sentinels))
    for selected in (ALL_RAW, ('RAF',), ('CR3',)):
        checked = invoke(tiny if tiny else candidate, source,
                         root / ('dense_' + '_'.join(selected)), formats=selected,
                         bounded=True, timeout=90)
        actual = Counter((r['format'], r['sha256']) for r in checked['records'])
        required = Counter((kind, sha(data)) for kind, data in sentinels if kind in selected)
        assert not required - actual, (selected, required - actual)
        if selected in (('RAF',), ('CR3',)):
            assert len(checked['records']) == 1, (selected, checked)
        results.append({'case': 'dense_' + '_'.join(selected), 'status': 'PASS',
                        'outputs': len(checked['records']), 'elapsed_seconds': checked['elapsed_seconds']})
    if fault:
        source = root / 'scratch_failure_then_valid.bin'
        sentinel = raf_raw()
        source.write_bytes(fanout_raw(2049) + b'GAP' + sentinel)
        checked = invoke(fault, source, root / 'scratch_failure', bounded=True,
                         expected_success=False,
                         extra_env={'JPEGSNOOP_TEST_TRAVERSAL_FAIL_ONCE': '1'})
        assert any(r['format'] == 'RAF' and r['sha256'] == sha(sentinel) for r in checked['records']), checked
        results.append({'case': 'scratch_failure_continues_later_candidate', 'status': 'PASS',
                        'reported_error_exitcode': checked['returncode']})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--tiny-cli', type=Path)
    parser.add_argument('--baseline-cli', type=Path)
    parser.add_argument('--fault-cli', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='raw_bounded_b2_') as directory:
        results = exercise(args.candidate.resolve(), Path(directory),
                           tiny=args.tiny_cli.resolve() if args.tiny_cli else None,
                           baseline=args.baseline_cli.resolve() if args.baseline_cli else None,
                           fault=args.fault_cli.resolve() if args.fault_cli else None)
    report = {'status': 'PASS', 'min_bytes': MIN_BYTES, 'max_bytes': MAX_BYTES,
              'baseline': str(args.baseline_cli) if args.baseline_cli else None,
              'cases': results, 'scope': 'actual production RAW parser, byte/offset/multiplicity/order and metadata; no source-only assertions'}
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('RAW bounded traversal:', len(results), 'runtime cases PASS')


if __name__ == '__main__':
    main()
