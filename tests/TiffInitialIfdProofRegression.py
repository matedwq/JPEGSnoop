"""Initial-IFD size proof: frozen b11 exports, inclusive limits, sparse witness."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import time

MAXIMUM = 209715200


def make_tiff(first=None, *, little=True, big=False, dng=False):
    order = '<' if little else '>'
    pack = lambda fmt, *args: struct.pack(order + fmt, *args)
    header = 16 if big else 8
    if first is None:
        first = header
    pixels = bytes((i * 17 + 3) % 251 for i in range(8192))
    tags = [(256, 4, 1, 64), (257, 4, 1, 128), (258, 3, 1, 8),
            (259, 3, 1, 1), (262, 3, 1, 1), (273, 16 if big else 4, 1, 0),
            (277, 3, 1, 1), (278, 4, 1, 128), (279, 16 if big else 4, 1, len(pixels))]
    if dng:
        tags.append((50706, 1, 4, b'\1\7\1\0'))
    end = first + (8 if big else 2) + len(tags) * (20 if big else 12) + (8 if big else 4)
    result = bytearray(b'II' if little else b'MM')
    result += pack('HHHQ', 43, 8, 0, first) if big else pack('HI', 42, first)
    result += bytes(first - header) + pack('Q' if big else 'H', len(tags))
    for tag, typ, count, value in sorted(tags):
        if tag == 273:
            value = end
        result += pack('HH', tag, typ) + pack('Q' if big else 'I', count)
        inline = 8 if big else 4
        if isinstance(value, bytes):
            result += value + bytes(inline - len(value))
        elif typ == 3:
            result += pack('H', value) + bytes(inline - 2)
        else:
            result += pack('Q' if big else 'I', value)
    result += pack('Q' if big else 'I', 0) + pixels
    assert len(result) == end + len(pixels)
    return bytes(result)


def witness_spans():
    # Geometry recovered from a thread snapshot, not private input bytes.
    # The source file itself was not supplied. A sparse synthetic replacement
    # demonstrates skipping this candidate and retaining later image signatures.
    source_bytes = 13931404394
    candidate = 2854098472
    first = 318767104
    count = 1231260160
    array_at = 262474
    pointers = b''.join(struct.pack('<I', 0x70000000 + i) for i in range(4096))
    header = struct.pack('<2sHI', b'II', 42, first)
    ifd = struct.pack('<H', 7286) + struct.pack('<HHII', 330, 4, count, array_at) + bytes(7285 * 12 + 4)
    sentinel = make_tiff()
    dng = make_tiff(dng=True)
    offsets = [candidate, candidate + 1024, source_bytes - 32768]
    spans = [(candidate, header), (candidate + array_at, pointers), (candidate + first, ifd),
             (offsets[1], sentinel), (offsets[2], dng), (source_bytes - 1, b'\0')]
    return source_bytes, offsets, spans, [sentinel, dng]


def write_sparse(source, spans):
    if os.name == 'nt':
        from WindowsNativeBatchRegression import write_windows_sparse
        return write_windows_sparse(source, spans)
    with source.open('wb') as stream:
        for offset, data in spans:
            stream.seek(offset)
            stream.write(data)
    return source.stat().st_blocks * 512


def invoke(cli, source, output, maximum, minimum=0, *, env=None, repair=True, indexed=False, select=(1, 1)):
    output.mkdir()
    command = [str(cli), str(source), str(output), str(maximum), str(minimum),
               str(int(repair)), str(int(indexed)), str(select[0]), str(select[1])]
    p = subprocess.run(command, capture_output=True, text=True, timeout=120, env=env)
    assert p.returncode == 0, (command, p.stdout, p.stderr)
    files = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in output.iterdir() if f.is_file()}
    # A proven-impossible first IFD is now counted as skipped-size; it used
    # to be rejected later when no image data were found. Outputs must match.
    records = '\n'.join(line for line in p.stdout.splitlines() if not line.startswith('stats\t'))
    return dict(files=files, records=records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', type=Path, required=True)
    parser.add_argument('--baseline-cli', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--baseline-faults', action='store_true')
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory(prefix='tiff_initial_ifd_') as tmp:
        root = Path(tmp)
        for little in (False, True):
            for big in (False, True):
                for dng in (False, True):
                    header, minimum_ifd = (16, 36) if big else (8, 18)
                    for first in [header, header + 1, 10000, 40000]:
                        data = make_tiff(first, little=little, big=big, dng=dng)
                        source = root / 'source.bin'
                        source.write_bytes(data)
                        for maximum in sorted({0, first + minimum_ifd - 1, first + minimum_ifd,
                                               len(data) - 1, len(data), len(data) + 1, MAXIMUM}):
                            before = invoke(args.baseline_cli, source, root / ('b_' + str(len(results))), maximum)
                            after = invoke(args.cli, source, root / ('a_' + str(len(results))), maximum,
                                           indexed=len(results) % 2 == 0)
                            assert before == after, (little, big, dng, first, maximum, before, after)
                            proof = subprocess.run([str(args.cli), '--initial-proof', str(source), '0', str(maximum)],
                                                   capture_output=True, text=True, check=True).stdout.strip()
                            expected = bool(maximum and first + minimum_ifd > maximum)
                            assert proof == 'proof\t' + str(int(expected)), (proof, expected)
                            results.append(dict(status='PASS', little=little, big=big, dng=dng,
                                                first=first, maximum=maximum, outputs=len(after['files'])))
        # A one-entry DNG reaches the mathematical minimum exactly.
        for little in (False, True):
            for big in (False, True):
                order = '<' if little else '>'
                pack = lambda fmt, *v: struct.pack(order + fmt, *v)
                header = 16 if big else 8
                blob = bytearray(b'II' if little else b'MM')
                blob += pack('HHHQ', 43, 8, 0, header) if big else pack('HI', 42, header)
                blob += pack('Q' if big else 'H', 1) + pack('HH', 50706, 1)
                blob += pack('Q' if big else 'I', 4) + b'\1\7\1\0' + bytes(4 if big else 0)
                blob += pack('Q' if big else 'I', 0)
                source = root / 'minimal_dng.bin'
                source.write_bytes(blob)
                for maximum in [len(blob) - 1, len(blob), len(blob) + 1]:
                    suffix = str(len(results))
                    before = invoke(args.baseline_cli, source, root / ('minimal_b_' + suffix), maximum)
                    after = invoke(args.cli, source, root / ('minimal_a_' + suffix), maximum)
                    assert before == after
                    assert bool(after['files']) == (maximum >= len(blob))
                    results.append(dict(status='PASS', case='minimal_dng', big=big,
                                        little=little, maximum=maximum, outputs=len(after['files'])))

        # The real header and array-count geometry with nested and late images.
        source = root / 'witness.bin'
        logical, hints, spans, expected = witness_spans()
        allocated = write_sparse(source, spans)
        assert source.stat().st_size == logical
        env = dict(os.environ, TIFF_TRAVERSAL_HINTS=','.join(map(str, hints)), TIFF_FAIL_AFTER='0')
        if args.baseline_faults:
            frozen_output = root / 'frozen_witness_injected_failure'
            frozen_output.mkdir()
            frozen = subprocess.run([str(args.baseline_cli), str(source), str(frozen_output),
                str(MAXIMUM), '2048', '0', '0', '1', '1'], env=env,
                capture_output=True, text=True, timeout=10)
            assert frozen.returncode == 6 and 'scratch_cleanup=0' in frozen.stderr, frozen.stderr
            results.append(dict(status='PASS', case='frozen_b11_starts_scratch_for_impossible_root',
                                scope='deliberate scratch failure; huge old traversal not completed'))
        started = time.perf_counter()
        after = invoke(args.cli, source, root / 'witness_output', MAXIMUM, 2048, env=env)
        assert Counter(after['files'].values()) == Counter(hashlib.sha256(x).hexdigest() for x in expected)
        elapsed = time.perf_counter() - started
        results.append(dict(status='PASS', case='synthetic_dump_geometry', logical_bytes=logical,
                            allocated_bytes=allocated, seconds=elapsed, originals=len(after['files']),
                            scratch_fail_after=0, scope='exact test hints; original 12.9GiB user file not supplied; no huge frozen traversal'))
    report = dict(status='PASS', checks=len(results), results=results)
    args.report.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(dict(status='PASS', checks=len(results), witness_seconds=elapsed)))


if __name__ == '__main__':
    main()
