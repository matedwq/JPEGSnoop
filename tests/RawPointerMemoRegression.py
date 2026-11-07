"""Exact b9 RAW bytes/inspection/repair parity with repeated pointer arrays.

Only generated data are published; the user's 00357695.penc stays private.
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

from RawBoundedTraversalRegression import graph_raw, node_tags, integer_bytes, semantic_cases, sha
from RawRangeBudgetRegression import invoke


def repeated(nodes=64, count=32768, *, big=False, little=True):
    tags, vendor = node_tags('NEF')
    tags.append((330, 4, count, ('data', 'pointers', 0)))
    directories = [{'tags': tags}] + [
        {'tags': [(330, 4, count, ('data', 'pointers', 0))]} for _ in range(nodes - 1)]
    values = [('node', i) for i in range(1, nodes)] + [0] * (count - nodes + 1)
    return graph_raw(directories, {'vendor': vendor, 'pointers': values},
                     kind='NEF', big=big, little=little)


def retry_case():
    count = 2048
    tags, vendor = node_tags('NEF')
    tags.append((330, 4, count, ('data', 'pointers', 0)))
    values = [0] * count
    values[0], values[1024] = ('node', 1), ('node', 2)
    data = graph_raw([{'tags': tags}, {'tags': [(330, 4, count, ('data', 'pointers', 0))]},
                      {'tags': [(256, 4, 1, 71), (257, 4, 1, 73)]}],
                     {'vendor': vendor, 'padding': bytes(2 * 1024 * 1024), 'pointers': values}, kind='NEF')
    first = struct.unpack_from('<I', data, 4)[0]
    entries = struct.unpack_from('<H', data, first)[0]
    for i in range(entries):
        tag, typ, n, off = struct.unpack_from('<HHII', data, first + 2 + 12 * i)
        if tag == 330:
            return data, off + 4096
    raise AssertionError('Missing pointer array')


def cases():
    for big in (False, True):
        for little in (False, True):
            yield f'shared_{big}_{little}', repeated(big=big, little=little)
    # More descriptors than the memo's capacity must retain every unique IFD.
    tags, vendor = node_tags('NEF')
    n = 600
    tags.append((330, 4, n, ('data', 'roots', 0)))
    nodes = [{'tags': tags}]
    buffers = {'vendor': vendor, 'roots': [('node', i + 1) for i in range(n)]}
    for i in range(n):
        name = 'a' + str(i)
        buffers[name] = [0] * 3 + [('node', n + i + 1)]
        nodes.append({'tags': [(330, 4, 4, ('data', name, 0)), (256, 4, 1, i + 1)]})
    # These private leaves are reachable only through their own descriptor.
    # Treating a hash collision as a match would lose them.
    nodes += [{'tags': [(256, 4, 1, i + 700)]} for i in range(n)]
    yield 'memo_collisions_and_evictions', graph_raw(nodes, buffers, kind='NEF')
    # Same offset/count with a different element width denotes different
    # pointers. The BYTE view sees only 0/2; the SHORT view must reach IFD512.
    tags, vendor = node_tags('NEF')
    tags += [(330, 1, 16, ('data', 'mixed', 0)), (34665, 3, 16, ('data', 'mixed', 0))]
    nodes = [{'tags': tags}] + [{'tags': [(65000, 4, 1, 0)]} for _ in range(20)]
    nodes += [{'tags': [(65000, 4, 1, 0), (65001, 4, 1, 0)]},
              {'tags': [(256, 4, 1, 71)]}]
    mixed = struct.pack('<H', 512) + bytes(30)
    data = graph_raw(nodes, {'vendor': vendor, 'mixed': mixed}, kind='NEF')
    assert struct.unpack_from('<H', data, 512)[0] == 1
    yield 'same_descriptor_different_element_width', data
    # BYTE pointers share an exact array across multiple otherwise valid IFDs.
    # A LONG root array admits the directories before that BYTE array runs.
    tags, vendor = node_tags('NEF')
    tags.append((330, 4, 64, ('data', 'roots', 0)))
    nodes = [{'tags': tags}] + [{'tags': [(330, 1, 32768, ('data', 'bytes', 0))]}
                              for _ in range(64)]
    yield 'shared_byte_array', graph_raw(nodes, {'vendor': vendor,
        'roots': [('node', i + 1) for i in range(64)],
        'bytes': bytes(range(256)) * 128}, kind='NEF')
    # Existing LIFO classification, overlapping NextIFD repair and spill cases.
    for name, data, _ in semantic_cases():
        yield name, data
    data, _ = retry_case()
    yield 'shared_array_complete_reads', data


def normalized(result):
    records = []
    for value in result['records']:
        record = dict(value)
        record['path'] = Path(record['path']).name
        records.append(record)
    return {'records': records, 'repairs': result['repairs'], 'stats': result['stats']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', type=Path, required=True)
    parser.add_argument('--baseline-cli', type=Path, required=True)
    parser.add_argument('--fault-supported', action='store_true')
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    current, baseline = args.cli.resolve(), args.baseline_cli.resolve()
    results = []
    with tempfile.TemporaryDirectory(prefix='raw_pointer_memo_') as temporary:
        root = Path(temporary)
        for name, data in cases():
            source = root / (name + '.bin')
            source.write_bytes(data)
            expected = sha(data)
            for repair, indexed in ((False, False), (True, True)):
                suffix = f'_{int(repair)}_{int(indexed)}'
                before = invoke(baseline, source, root / (name + suffix + '_b9'), 209715200,
                                repair=repair, indexed=indexed, timeout=60)
                after = invoke(current, source, root / (name + suffix + '_new'), 209715200,
                               repair=repair, indexed=indexed, timeout=60)
                assert normalized(before) == normalized(after), (name, before, after)
                assert sha(source.read_bytes()) == expected
                results.append({'case': name, 'repair': repair, 'indexed': indexed,
                                'originals': len(after['records']), 'repairs': len(after['repairs']),
                                'missing': 0, 'changed': 0, 'status': 'PASS'})
        if args.fault_supported:
            data = repeated(nodes=80, count=100000)
            source = root / 'read_amplification.bin'
            source.write_bytes(data)
            counts = {}
            for tag, tool in [('b9', baseline), ('current', current)]:
                run = subprocess.run([str(tool), str(source), str(root / ('read_' + tag)),
                                      'NEF', '0', '0', '209715200', '2048'],
                                     capture_output=True, text=True, check=True, timeout=30)
                line = next(s for s in run.stdout.splitlines() if s.startswith('read_audit\t'))
                calls, read_bytes, faults = map(int, line.split('\t')[1:])
                counts[tag] = {'calls': calls, 'bytes': read_bytes, 'faults': faults}
            assert counts['current']['bytes'] * 4 < counts['b9']['bytes'], counts
            results.append({'case': 'repeated_array_read_amplification', 'status': 'PASS', 'reads': counts})
            data, fault = retry_case()
            source = root / 'read_retry.bin'
            source.write_bytes(data)
            os.environ['JPEGSNOOP_POINTER_READ_FAULT_AT'] = str(fault)
            try:
                before = invoke(baseline, source, root / 'retry_b9', 209715200)
                after = invoke(current, source, root / 'retry_new', 209715200)
            finally:
                os.environ.pop('JPEGSNOOP_POINTER_READ_FAULT_AT', None)
            assert normalized(before) == normalized(after), (before, after)
            assert before['records'] and before['records'][0]['ifds'] == 3, before
            assert after['records'][0]['damaged'], after
            results.append({'case': 'partial_array_read_retries_later_ifd', 'status': 'PASS'})
    report = {'status': 'PASS', 'checks': results, 'fault_tested': args.fault_supported,
              'scope': 'Actual b9/current RAW carvers, all inspection fields and original/repair byte hashes'}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2))
    print('PASS:', len(results), 'exact RAW pointer memo comparisons; transient read fault:', args.fault_supported)


if __name__ == '__main__':
    main()
