"""Frozen b10 TIFF graph, original-byte and repair parity; no private inputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import struct
import subprocess
import tempfile
import time

from RawPointerMemoRegression import cases as pointer_cases
from RawTiffRecallRegression import tiff_like, range_fallback_chain, encoded_multipage
from TiffDngRecoveryRealSmoke import make_tiff
from RawBoundedTraversalRegression import graph_raw, node_tags


def cases():
    yield from pointer_cases()
    yield 'multipage_1100', encoded_multipage(1100)
    yield 'large_strip_array', tiff_like(large_array=True)
    yield 'repeated_subifds', tiff_like(repeated_subifds=True)
    yield 'legacy_range_fallback', range_fallback_chain()[0]
    for little in (False, True):
        for big in (False, True):
            for dng in (False, True):
                for broken in (False, True):
                    yield f'image_{little}_{big}_{dng}_{broken}', make_tiff(
                        little=little, big=big, dng=dng, bad_next=broken)
    rng = random.Random(6610)
    # Pointer order, invalid/repeated locations, graph cycles, and NextIFD
    # promotion must retain the exact old inspection and repair decisions.
    for seed in range(100):
        nodes = []
        buffers = {}
        count = rng.randrange(2, 12)
        for n in range(count):
            tags, vendor = node_tags('NEF') if n == 0 else ([(256, 4, 1, rng.randrange(1, 100))], b'')
            name = 'ptr_' + str(n)
            values = [rng.choice([0, 1, 7, 0xfffffff0, ('node', rng.randrange(count))]) for _ in range(rng.randrange(3, 20))]
            buffers[name] = values
            tags = list(tags) + [(330, 4, len(values), ('data', name, 0))]
            entry = {'tags': tags}
            if rng.randrange(2):
                entry['next'] = rng.choice([0, 1, 0xfffffff0, ('node', rng.randrange(count))])
            nodes.append(entry)
        _, vendor = node_tags('NEF')
        buffers['vendor'] = vendor
        data = graph_raw(nodes, buffers, kind='NEF', big=bool(seed % 2), little=bool(seed % 3))
        yield 'graph_' + str(seed), data


def invoke(cli, source, output, *, repair, indexed, maximum, minimum, select=(1, 1)):
    output.mkdir()
    command = [str(cli), str(source), str(output), str(maximum), str(minimum),
               str(int(repair)), str(int(indexed)), str(select[0]), str(select[1])]
    result = subprocess.run(command, capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, (command, result.stdout, result.stderr)
    images = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in output.iterdir() if p.is_file()}
    return {'stdout': result.stdout, 'images': images}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', type=Path, required=True)
    parser.add_argument('--baseline-cli', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    results = []
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix='tiff_traversal_') as tmp:
        root = Path(tmp)
        for name, data in cases():
            source = root / (name + '.bin')
            source.write_bytes(data)
            for repair, indexed, maximum, minimum in [(False, False, 209715200, 2048),
                                                       (True, True, 0, 0)]:
                suffix = str(len(results))
                before = invoke(args.baseline_cli, source, root / (suffix + '_b10'), repair=repair,
                                indexed=indexed, maximum=maximum, minimum=minimum)
                after = invoke(args.cli, source, root / (suffix + '_new'), repair=repair,
                               indexed=indexed, maximum=maximum, minimum=minimum)
                assert before == after, (name, repair, indexed, before, after)
                results.append({'case': name, 'repair': repair, 'indexed': indexed,
                                'files': len(after['images']), 'status': 'PASS'})
            if name in ('legacy_range_fallback', 'image_True_False_True_True'):
                for select in ((1, 0), (0, 1)):
                    suffix = str(len(results))
                    before = invoke(args.baseline_cli, source, root / (suffix + '_b10'), repair=True,
                                    indexed=False, maximum=118791, minimum=2048, select=select)
                    after = invoke(args.cli, source, root / (suffix + '_new'), repair=True,
                                   indexed=False, maximum=118791, minimum=2048, select=select)
                    assert before == after, (name, select, before, after)
                    results.append({'case': name + '_selection_' + str(select), 'files': len(after['images']), 'status': 'PASS'})
        # A repeated BYTE descriptor reaches impossible <header targets too.
        # Compare legacy-limited internal Parse results in addition to exports.
        for name, data in list(cases())[:12]:
            source = root / ('inspect_' + name + '.bin')
            source.write_bytes(data)
            for legacy in ('0', '1'):
                before = subprocess.run([str(args.baseline_cli), '--inspect', str(source), legacy],
                                        check=True, capture_output=True, text=True, timeout=90).stdout
                after = subprocess.run([str(args.cli), '--inspect', str(source), legacy],
                                       check=True, capture_output=True, text=True, timeout=90).stdout
                assert before == after, (name, legacy, before, after)
                results.append({'case': name + '_inspect_' + legacy, 'status': 'PASS'})
    report = {'status': 'PASS', 'checks': len(results), 'seconds': round(time.perf_counter() - started, 3),
              'scope': 'frozen b10 names, SHA-256, all inspection fields, repair and counters; full scan/index; production limits/unlimited',
              'results': results}
    args.report.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k != 'results'}))


if __name__ == '__main__':
    main()
