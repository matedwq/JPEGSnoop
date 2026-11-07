"""Additional JPEG prefixes: exact b7 originals, independent limits and pixels.

Uses actual production CLIs. No synthetic EOI is added to recovered files.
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

from PIL import Image, ImageFile
from JpegRecoveryRegressionSmoke import padded_jpeg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', type=Path, required=True)
    parser.add_argument('--indexed-cli', type=Path, required=True)
    parser.add_argument('--baseline-cli', type=Path)
    parser.add_argument('--fault-cli', type=Path)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    tools = {name: path.resolve() for name, path in
             [('direct', args.cli), ('indexed', args.indexed_cli),
              ('baseline', args.baseline_cli), ('fault', args.fault_cli)] if path}
    ImageFile.LOAD_TRUNCATED_IMAGES = True
    checks = []

    with tempfile.TemporaryDirectory(prefix='jpeg_bounded_') as temporary:
        root = Path(temporary)

        def run(tool, source, label, minimum=2048, maximum=200 * 1024 * 1024, fault=False):
            out = root / label
            out.mkdir()
            env = os.environ.copy()
            env['JPEGSNOOP_TEST_EXPORT_MIN_BYTES'] = str(minimum)
            if fault:
                env['JPEGSNOOP_TEST_BOUNDED_WRITE_FAULT'] = '1'
            result = subprocess.run([str(tools[tool]), str(source), str(out / 'image'),
                                     str(out / 'report.txt'), str(maximum)],
                                    capture_output=True, text=True, env=env, timeout=60)
            assert result.returncode in (0, 1), result.stderr
            if fault:
                assert result.returncode == 1 and 'I/O failure' in result.stderr
            else:
                assert 'I/O failure' not in result.stderr, result.stderr
            files = {p.name: p.read_bytes() for p in sorted(out.glob('*.jpg'))}
            assert all(len(data) >= minimum and (not maximum or len(data) <= maximum)
                       for data in files.values())
            assert not list(out.glob('.jpegsnoop.writing.*')), 'Leaked unfinished export'
            return files, (out / 'report.txt').read_text(), out

        def check(name, payload, expected_bounds=(), minimum=2048, maximum=200 * 1024 * 1024):
            source = root / (name + '.bin')
            source.write_bytes(payload)
            before = hashlib.sha256(payload).hexdigest()
            files, report, out = run('direct', source, name + '_direct', minimum, maximum)
            indexed, _, _ = run('indexed', source, name + '_indexed', minimum, maximum)
            assert files == indexed, ('Index changed results', name)
            bounded = {n: b for n, b in files.items() if '.partial.bounded.' in n}
            assert Counter(bounded.values()) == Counter(expected_bounds), (name, list(files), report)
            if 'baseline' in tools:
                old, _, _ = run('baseline', source, name + '_baseline', minimum, maximum)
                primary = {n: b for n, b in files.items() if '.partial.bounded.' not in n}
                assert primary == old, ('Changed b7 filename or bytes', name, list(primary), list(old))
            assert hashlib.sha256(source.read_bytes()).hexdigest() == before
            checks.append({'name': name, 'status': 'PASS', 'outputs': len(files),
                           'bounded': len(bounded), 'min': minimum, 'max': maximum})
            return source, files, out

        full = padded_jpeg(8192)
        short = full[:-2]
        bad = b'\xff\xe2\x00\x01' + b'foreign container tail' * 50
        # The current b7 primary reaches EOF. The bounded result is exactly
        # the JPEG's existing bytes before the malformed marker, without EOI.
        source, files, first_out = check('invalid_segment', b'PREFIX' + short + bad,
                                         [short])
        with Image.open(io.BytesIO(full)) as im:
            expected_pixels = im.convert('RGB').tobytes()
        with Image.open(io.BytesIO(next(b for n, b in files.items()
                                         if '.partial.bounded.' in n))) as im:
            assert im.convert('RGB').tobytes() == expected_pixels
        # Source-byte exactness, including previously saved primary outputs.
        again = subprocess.run([str(tools['direct']), str(source), str(first_out / 'image'),
                                str(first_out / 'report.txt'), str(200 * 1024 * 1024)],
                               capture_output=True, text=True, timeout=30)
        assert again.returncode == 0, again.stderr
        for name, data in files.items():
            assert (first_out / name).read_bytes() == data
        assert len(list(first_out.glob('*.jpg'))) == len(files) * 2

        check('complete', full)
        check('plain_eof', short)
        check('next_soi', short + full)
        check('complete_metadata', short + b'\xff\xfe\x00\x04AB' + full[-2:])
        check('truncated_metadata', short + b'\xff\xfe\x00\x04AB' + b'non-marker tail', [short])
        check('bad_length_table', short + b'\xff\xdb\x00\x01' + b'tail' * 80, [short])
        check('stuff_tem_restart', short + b'\xff\x00\xff\x01\xff\xd0tail')
        check('fill_before_bad_marker', short + b'\xff\xff\xff\xe2\x00\x01tail', [short])
        check('one_prefix_only', short + bad + bad + bad, [short])
        # Neither an extra output nor an extra size skip may renumber later
        # primary outputs. Include later accepted and rejected candidates.
        check('later_images', short + bad + full + b'\xff\xd8\xff\xc0\x00\x01' + full,
              [short])
        check('max_exact_prefix', short + bad, [short], maximum=len(short))
        check('max_below_prefix', short + bad, maximum=len(short) - 1)
        check('min_exact_prefix', short + bad, [short], minimum=len(short))
        check('min_above_prefix', short + bad, minimum=len(short) + 1)
        check('unlimited', short + bad, [short], minimum=0, maximum=0)
        # Progressive and grayscale real streams exercise legitimate scan
        # transitions; absence of EOI alone must not invent a bounded cut.
        rng = random.Random(8851)
        for progressive in (False, True):
            image = Image.frombytes('RGB', (96, 80), rng.randbytes(96 * 80 * 3))
            stream = io.BytesIO()
            image.save(stream, 'JPEG', quality=90, progressive=progressive)
            jpeg = stream.getvalue()
            check('real_' + str(progressive), jpeg)
            check('real_eof_' + str(progressive), jpeg[:-2])
            check('real_bad_' + str(progressive), jpeg[:-2] + bad, [jpeg[:-2]])

        if 'fault' in tools:
            fault_source = root / 'write_fault.bin'
            fault_source.write_bytes(short + bad + full)
            fault_files, fault_report, _ = run('fault', fault_source, 'fault_result', fault=True)
            control, _, _ = run('direct', fault_source, 'fault_control')
            assert fault_files == {n: b for n, b in control.items() if '.partial.bounded.' not in n}
            assert len(fault_files) == 2 and 'BOUNDED_WRITE_FAILED' in fault_report
            checks.append({'name': 'bounded_write_failure_continues', 'status': 'PASS'})

        # A sparse 200-MiB+ container proves real default-range salvage without
        # copying a huge tail or changing the configured maximum.
        large = root / 'over_200m.bin'
        with large.open('wb') as f:
            f.write(short + bad)
            f.seek(200 * 1024 * 1024 + 8192)
            f.write(full)
        large_files, large_report, _ = run('direct', large, 'large_direct')
        large_indexed, _, _ = run('indexed', large, 'large_indexed')
        assert large_files == large_indexed
        assert Counter(large_files.values()) == Counter([short, full]), large_report
        assert 'SKIPPED_JPG_SIZE_LIMIT' in large_report
        if 'baseline' in tools:
            old, _, _ = run('baseline', large, 'large_baseline')
            assert Counter(old.values()) == Counter([full])
            assert {n: b for n, b in large_files.items() if '.partial.bounded.' not in n} == old
        checks.append({'name': 'default_200m_salvage_and_continuation', 'status': 'PASS',
                       'bounded_bytes': len(short), 'input_bytes': large.stat().st_size})

    report = {'status': 'PASS', 'checks': checks, 'baseline_compared': 'baseline' in tools,
              'write_fault_tested': 'fault' in tools,
              'scope': 'Actual modern JPEG carver; RGB via tolerant libjpeg; no Windows GUI in this script'}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2))
    print('PASS:', len(checks), 'bounded-prefix checks; exact b7 originals:', 'baseline' in tools)


if __name__ == '__main__':
    main()
