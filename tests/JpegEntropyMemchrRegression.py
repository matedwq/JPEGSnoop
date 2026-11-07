"""Byte/name/report-exact b8 parity across entropy cache boundaries.

The long synthetic entropy cases test parser equivalence, not pixel validity.
Real image decoding and Repair parity are exercised by native Batch tests.
"""
import argparse
from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path
import random
import subprocess
import tempfile

from PIL import Image
from JpegRecoveryRegressionSmoke import padded_jpeg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', type=Path, required=True)
    parser.add_argument('--indexed-cli', type=Path, required=True)
    parser.add_argument('--baseline-cli', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    tools = {'reference': args.baseline_cli.resolve(), 'candidate': args.cli.resolve(),
             'indexed': args.indexed_cli.resolve()}
    full = padded_jpeg(8192)
    short = full[:-2]
    patterns = {
        'eoi': b'\xff\xd9',
        'stuffed': b'\xff\x00payload\xff\xd9',
        'restart': b'\xff\xd0payload\xff\xd9',
        'tem': b'\xff\x01payload\xff\xd9',
        'ff_fill': b'\xff\xff\xff\xd9',
        'new_soi': full,
        'damaged_eoi': b'\xff\xdb\0\x02X' + b'T' * 65537 + b'\xff\xd9',
        'damaged_soi': b'\xff\xdb\0\x02X' + b'T' * 65537 + full,
        'invalid_length': b'\xff\xe2\0\x01tail',
        'lone_ff': b'\xff',
        'ff_fill_eof': b'\xff\xff\xff',
        'short_length': b'\xff\xc4\xff\xfftail',
    }
    fixtures = []
    for prefix_size in (0, 37, 65530):
        prefix = b'P' * prefix_size
        for boundary in (65535, 65536, 65537, 131071, 131072, 131073):
            for kind, tail in patterns.items():
                fixtures.append((f'p{prefix_size}_b{boundary}_{kind}',
                                 prefix + short + b'A' * (boundary - len(short)) + tail))
    # Repeated SOIs force reuse of a Reader cache left at arbitrary offsets.
    fixtures.append(('reused_cache', b'GAP'.join(data for _, data in fixtures[:12])))
    rng = random.Random(859)
    for progressive in (False, True):
        image = Image.frombytes('RGB', (256, 192), rng.randbytes(256 * 192 * 3))
        encoded = io.BytesIO()
        image.save(encoded, 'JPEG', quality=91, progressive=progressive)
        data = encoded.getvalue()
        fixtures.append(('real_' + str(progressive), data + b'TAIL'))
        fixtures.append(('real_partial_' + str(progressive), data[:-2] + b'\xff\xe2\0\x01TAIL'))

    records = []
    with tempfile.TemporaryDirectory(prefix='jpeg_memchr_') as temporary:
        root = Path(temporary)
        env = os.environ.copy()
        env['JPEGSNOOP_TEST_EXPORT_MIN_BYTES'] = '2048'
        for label, payload in fixtures:
            source = root / 'input.bin'
            source.write_bytes(payload)
            before = hashlib.sha256(payload).hexdigest()
            manifests, reports, statuses = {}, {}, {}
            for tag, cli in tools.items():
                out = root / tag
                out.mkdir(exist_ok=True)
                result = subprocess.run([str(cli), str(source), str(out / 'image'),
                                         str(out / 'report.txt'), '209715200'],
                                        env=env, capture_output=True, text=True, timeout=20)
                assert result.returncode in (0, 1) and 'I/O failure' not in result.stderr, (label, tag, result.stderr)
                manifests[tag] = Counter((f.name, f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest())
                                         for f in out.glob('*.jpg'))
                reports[tag] = (out / 'report.txt').read_bytes()
                statuses[tag] = result.stdout
                assert not list(out.glob('.jpegsnoop.writing.*'))
                for f in out.iterdir():
                    f.unlink()
            assert manifests['reference'] == manifests['candidate'] == manifests['indexed'], (label, manifests)
            assert reports['reference'] == reports['candidate'] == reports['indexed'], (label, 'marker reports differ')
            assert statuses['reference'] == statuses['candidate'] == statuses['indexed'], (label, statuses)
            assert hashlib.sha256(source.read_bytes()).hexdigest() == before
            records.append({'case': label, 'exports': sum(manifests['candidate'].values()),
                            'bounded': sum(count for (name, _, _), count in manifests['candidate'].items()
                                           if '.partial.bounded.' in name), 'status': 'PASS'})
    report = {'status': 'PASS', 'cases': len(records), 'exports': sum(r['exports'] for r in records),
              'missing': 0, 'added': 0, 'changed_names_or_bytes': 0,
              'reports_identical': True, 'direct_indexed_identical': True, 'checks': records}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2))
    print('PASS:', report['cases'], 'entropy boundary cases;', report['exports'], 'exact b8 exports')


if __name__ == '__main__':
    main()
