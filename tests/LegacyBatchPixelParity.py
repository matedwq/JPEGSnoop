"""Real MFC Batch: retain every frozen-reference original/partial/repair file.

Uses the same production harness for both source trees. No carver or decoder
is mocked; only GUI startup is replaced. Also measures the JPEG-only workload.
"""
import argparse
from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path
import random
import statistics
import struct
import sys
import time
import traceback

from PIL import Image
import WindowsNativeBatchRegression as native
from JpegRecoveryRegressionSmoke import padded_jpeg


def encoded(rng, mode='RGB', progressive=False):
    width, height = rng.randrange(80, 240), rng.randrange(80, 200)
    image = Image.frombytes('RGB', (width, height), rng.randbytes(width * height * 3)).convert(mode)
    stream = io.BytesIO()
    image.save(stream, 'JPEG', quality=rng.randrange(55, 96), progressive=progressive)
    return stream.getvalue()


def without_dht(jpeg):
    result = bytearray(jpeg[:2]); at = 2
    while at < len(jpeg):
        assert jpeg[at] == 255
        marker = jpeg[at + 1]
        if marker == 0xDA:
            return bytes(result) + jpeg[at:]
        length = int.from_bytes(jpeg[at + 2:at + 4], 'big')
        if marker != 0xC4:
            result += jpeg[at:at + 2 + length]
        at += 2 + length
    raise AssertionError('Missing SOS')


def corpus(root):
    root.mkdir()
    kinds = Counter()
    choices = ['plain', 'truncated', 'tem_header', 'tem_scan', 'f7',
               'flipped', 'bad_huffman', 'no_dht', 'nested', 'exif_thumbnail']
    thumbnail = padded_jpeg(4096)
    # Valid EXIF IFD0 -> IFD1 with JPEGInterchangeFormat/Length at offset 44.
    tiff = (b'II*\0' + struct.pack('<IHI', 8, 0, 14) + struct.pack('<H', 2) +
            struct.pack('<HHII', 513, 4, 1, 44) +
            struct.pack('<HHII', 514, 4, 1, len(thumbnail)) + struct.pack('<I', 0) + thumbnail)
    app1 = b'Exif\0\0' + tiff
    app1 = b'\xff\xe1' + (len(app1) + 2).to_bytes(2, 'big') + app1
    for number in range(256):
        rng = random.Random(700000 + number)
        mode = ('RGB', 'L', 'CMYK')[number % 3]
        jpeg = encoded(rng, mode, progressive=mode != 'CMYK' and number % 4 == 0)
        kind = choices[number % len(choices)]
        scan = jpeg.index(b'\xff\xda')
        entropy = scan + 2 + int.from_bytes(jpeg[scan + 2:scan + 4], 'big')
        if kind == 'truncated':
            jpeg = jpeg[:-2]
        elif kind == 'tem_header':
            jpeg = jpeg[:2] + b'\xff\x01' + jpeg[2:]
        elif kind == 'tem_scan':
            jpeg = jpeg[:entropy + 40] + b'\xff\x01' + jpeg[entropy + 40:]
        elif kind == 'f7':
            jpeg = jpeg[:-2] + b'\xff\xf7\0\x02' + jpeg[-2:]
        elif kind == 'flipped':
            data = bytearray(jpeg); data[rng.randrange(entropy + 40, len(data) - 2)] ^= 1
            jpeg = bytes(data)
        elif kind == 'bad_huffman':
            data = bytearray(jpeg); data[scan + 6] = 255; jpeg = bytes(data)
        elif kind == 'no_dht':
            jpeg = without_dht(jpeg)
        elif kind == 'nested':
            payload = b'embedded' + thumbnail
            jpeg = jpeg[:2] + b'\xff\xe3' + (len(payload) + 2).to_bytes(2, 'big') + payload + jpeg[2:]
        elif kind == 'exif_thumbnail':
            jpeg = jpeg[:2] + app1 + jpeg[2:]
        (root / f'case{number:04d}_{kind}.bin').write_bytes(b'PREFIX' + jpeg + b'TAIL')
        kinds[kind] += 1
    full = padded_jpeg(8192)
    zero = bytearray(full); sof = zero.index(b'\xff\xc0'); zero[sof + 5:sof + 7] = b'\0\0'
    specials = {'short_missing_eoi': full[:-2], 'exact_minimum': padded_jpeg(2048),
                'zero_height': bytes(zero),
                'dnl_height': bytes(zero[:-2]) + b'\xff\xdc\0\x04\0\x01' + bytes(zero[-2:]),
                'duplicates': full + b'GAP' + full,
                'new_soi': full[:-2] + full}
    # Header length 131073 exposes the historical one-byte copy remainder.
    sos = full.index(b'\xff\xda'); remaining = 131073 - sos; comments = bytearray()
    while remaining:
        take = min(65537, remaining)
        if 0 < remaining - take < 4:
            take -= 4
        comments += b'\xff\xfe' + (take - 2).to_bytes(2, 'big') + b'P' * (take - 4)
        remaining -= take
    specials['one_byte_remainder'] = full[:sos] + comments + full[sos:]
    for name, data in specials.items():
        (root / (name + '.bin')).write_bytes(data); kinds[name] += 1
    return kinds


def manifest(output):
    records = []
    for path in native.originals(output):
        assert '.writing' not in path.name
        data = path.read_bytes()
        assert native.MIN_BYTES <= len(data) <= native.MAX_BYTES, path
        records.append((path.relative_to(output).as_posix(), len(data), hashlib.sha256(data).hexdigest()))
    return Counter(records)


def run_pair(reference, candidate, inputs, root, *, repair=False, workers=1, existing=False,
             allow_bounded=False, reference_pixels_off=False):
    results, timings, statuses = {}, {}, {}
    for tag, exe in [('reference', reference), ('candidate', candidate)]:
        start = time.perf_counter()
        out, _, status = native.invoke(exe, inputs, root / tag, formats='JPG', workers=workers,
                                      auto_repair=repair, repair_existing=existing)
        timings[tag] = time.perf_counter() - start
        expected = '1' if tag == 'reference' and not reference_pixels_off else '0'
        assert f'NATIVE_PIXEL_MODE batch={expected} app_before=1 app_after=1 tls_restored=1' in status, status
        statuses[tag] = status
        results[tag] = manifest(out)
    assert results['reference'], 'Control recovered nothing'
    missing, added = results['reference'] - results['candidate'], results['candidate'] - results['reference']
    unexpected = Counter({key: count for key, count in added.items()
                          if not allow_bounded or '.partial.bounded.' not in key[0]})
    assert not missing and not unexpected, ('Frozen reference byte/name/count difference', missing, unexpected)
    if allow_bounded and not existing:
        assert added, 'Bounded Batch fixture did not produce any additional output'
    repaired = sum(count for (name, _, _), count in results['reference'].items() if 'RECOVERED/' in name)
    if repair or existing:
        assert repaired, 'Repair comparison did not exercise any repaired output'
    return {'status': 'PASS', 'outputs': sum(results['candidate'].values()), 'repaired': repaired,
            'workers': workers, 'auto_repair': repair, 'repair_existing': existing,
            'missing': 0, 'added': sum(added.values()), 'seconds': timings}


def benchmark(reference, candidate, root):
    root.mkdir(); inputs = root / 'inputs'; inputs.mkdir()
    image = Image.frombytes('RGB', (1536, 1024), random.Random(123).randbytes(1536 * 1024 * 3))
    encoded = io.BytesIO(); image.save(encoded, 'JPEG', quality=92); jpeg = encoded.getvalue()
    (inputs / 'photos.bin').write_bytes(b'\x33'.join([jpeg] * 12))
    scenarios = {}
    for repair in (False, True):
        times = {'reference': [], 'candidate': []}
        for repeat in range(3):
            for tag, exe in [('reference', reference), ('candidate', candidate)]:
                start = time.perf_counter()
                out, _, _ = native.invoke(exe, inputs, root / f'{repair}_{repeat}_{tag}', formats='JPG', auto_repair=repair)
                times[tag].append(time.perf_counter() - start)
                files = native.originals(out)
                assert len(files) == 24 and all(p.read_bytes() == jpeg for p in files)
        medians = {tag: statistics.median(values) for tag, values in times.items()}
        scenarios['repair_on' if repair else 'repair_off'] = {
            'seconds': times, 'median': medians, 'speedup': medians['reference'] / medians['candidate'], 'outputs': 24}
    return {'status': 'PASS', 'input_bytes': len(jpeg) * 12 + 11, 'scenarios': scenarios,
            'scope': 'synthetic JPEG-only Batch, 12 JPEGs, one worker, original and legacy copies'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference-exe', type=Path, required=True)
    parser.add_argument('--candidate-exe', type=Path, required=True)
    parser.add_argument('--work-dir', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--allow-bounded', action='store_true')
    parser.add_argument('--bounded-fixture', action='store_true')
    parser.add_argument('--reference-pixels-off', action='store_true')
    args = parser.parse_args()
    assert os.name == 'nt'
    root = args.work_dir.resolve(); root.mkdir(parents=True, exist_ok=False)
    reference, candidate = args.reference_exe.resolve(), args.candidate_exe.resolve()
    inputs = root / 'inputs'; kinds = corpus(inputs)
    if args.allow_bounded or args.bounded_fixture:
        full = padded_jpeg(8192)
        (inputs / 'bounded_with_later.bin').write_bytes(
            full[:-2] + b'\xff\xe2\0\x01' + b'foreign tail' * 80 + full)
        kinds['bounded_with_later'] += 1
    source_hashes = {p.name: native.digest(p.read_bytes()) for p in inputs.iterdir()}
    result = {'status': 'PENDING', 'min_bytes': native.MIN_BYTES, 'max_bytes': native.MAX_BYTES,
              'input_files': len(source_hashes), 'corpus': dict(kinds), 'checks': {}}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    def check(name, action):
        try:
            result['checks'][name] = action()
        except Exception:
            result['checks'][name] = {'status': 'FAIL', 'traceback': traceback.format_exc()}
        args.report.write_text(json.dumps(result, indent=2), encoding='utf-8')
        print(name, result['checks'][name]['status'], flush=True)
    common = root / 'all_formats'; common.mkdir()
    check('all_formats_reference_parity', lambda: native.compare_native(reference, candidate, common))
    for repair in (False, True):
        for workers in (1, 2):
            name = f'jpeg_repair_{int(repair)}_workers_{workers}'
            check(name, lambda r=repair, w=workers, n=name: run_pair(reference, candidate, inputs, root / n,
                repair=r, workers=w, allow_bounded=args.allow_bounded,
                reference_pixels_off=args.reference_pixels_off))
    existing = root / 'existing_inputs'; existing.mkdir()
    (existing / 'truncated.jpg').write_bytes(padded_jpeg(8192)[:-2])
    (existing / 'complete.jpg').write_bytes(padded_jpeg(8192))
    check('standalone_repair_existing', lambda: run_pair(reference, candidate, existing, root / 'repair_existing',
        existing=True, reference_pixels_off=args.reference_pixels_off))
    check('jpeg_batch_benchmark', lambda: benchmark(reference, candidate, root / 'benchmark'))
    assert source_hashes == {p.name: native.digest(p.read_bytes()) for p in inputs.iterdir()}, 'Inputs changed'
    result['status'] = 'PASS' if all(v['status'] == 'PASS' for v in result['checks'].values()) else 'FAIL'
    args.report.write_text(json.dumps(result, indent=2), encoding='utf-8')
    if result['status'] != 'PASS':
        raise SystemExit('Frozen-reference Batch parity failed')


if __name__ == '__main__':
    main()
