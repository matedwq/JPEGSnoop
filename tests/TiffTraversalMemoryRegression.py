"""Linux-only bounded-memory stress on the real TIFF parser; generated data."""
import argparse
import array
import json
import os
from pathlib import Path
import resource
import struct
import subprocess
import sys
import tempfile
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--cli', type=Path, required=True)
parser.add_argument('--baseline-cli', type=Path, required=True)
parser.add_argument('--report', type=Path, required=True)
args = parser.parse_args()
assert sys.platform.startswith('linux')


def invoke(binary, source, cap=None):
    def limit():
        resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
    start = time.perf_counter()
    p = subprocess.Popen([str(binary), '--inspect', str(source), '0'], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, preexec_fn=limit if cap else None)
    peak = 0
    while p.poll() is None:
        try:
            values = Path('/proc/' + str(p.pid) + '/status').read_text()
            for line in values.splitlines():
                if line.startswith(('VmRSS:', 'VmHWM:')):
                    peak = max(peak, int(line.split()[1]))
        except FileNotFoundError:
            pass
        if time.perf_counter() - start > 90:
            p.kill()
            raise AssertionError('TIFF memory stress exceeded 90 seconds')
        time.sleep(0.02)
    stdout, stderr = p.communicate()
    return dict(returncode=p.returncode, stdout=stdout, stderr=stderr,
                peak_rss_kib=peak, seconds=round(time.perf_counter() - start, 3))


with tempfile.TemporaryDirectory(prefix='tiff_memory_') as temporary:
    source = Path(temporary) / 'invalid-1000000.tif'
    count = 1000000
    values = array.array('I', range(0x80000000, 0x80000000 + count))
    if sys.byteorder != 'little':
        values.byteswap()
    source.write_bytes(struct.pack('<2sHIHHHIII', b'II', 42, 8, 1, 330, 4, count, 26, 0) + values.tobytes())
    baseline = invoke(args.baseline_cli, source)
    fixed = invoke(args.cli, source, 64 * 1024 * 1024)
    assert baseline['returncode'] == fixed['returncode'] == 0, (baseline, fixed)
    assert baseline['stdout'] == fixed['stdout'], (baseline, fixed)
    assert baseline['peak_rss_kib'] > 64 * 1024, baseline
    assert fixed['peak_rss_kib'] < 32 * 1024, fixed
    # The same source still parses correctly with a sparse 66-GiB tail.
    # This exercises 64-bit input bounds, not a full scan of 66 GiB.
    with source.open('r+b') as stream:
        stream.truncate(66 * 1024**3)
    sparse_before = invoke(args.baseline_cli, source)
    sparse_after = invoke(args.cli, source, 64 * 1024 * 1024)
    assert sparse_before['returncode'] == sparse_after['returncode'] == 0
    assert sparse_before['stdout'] == sparse_after['stdout'], (sparse_before, sparse_after)
    assert sparse_after['peak_rss_kib'] < 32 * 1024
    report = {'status': 'PASS', 'scope': 'Linux real Parse; 1M unique references; 64MiB address-space cap; sparse 66GiB input bounds, not full 66GiB scan',
              'baseline': baseline, 'fixed': fixed, 'sparse_baseline': sparse_before, 'sparse_fixed': sparse_after}
    args.report.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))
