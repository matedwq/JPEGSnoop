"""RAW/TIFF recall regressions in the production 2048..200 MiB export range.

python tests/RawTiffRecallRegression.py TIFF_CLI RAW_CLI \
    [--indexed-tools TIFF_INDEXED_CLI RAW_INDEXED_CLI]

Pillow writes and reads the real multipage TIFFs. ORF/CR3/legacy-JPEG TIFF
fixtures are structural parser tests, not claims of recovered sensor pixels.
"""
import argparse
from contextlib import closing
import array
import hashlib
import io
import os
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile

from PIL import Image

MIN_EXPORT = 2048
MAX_EXPORT = 200 * 1024 * 1024


def packed_array(values):
    result = array.array('I', values)
    if sys.byteorder != 'little':
        result.byteswap()
    return result.tobytes()


def tiff_like(*, raw=False, little=True, extra_entries=0, large_array=False,
              repeated_subifds=False):
    """Referenced, non-overlapping ranges; all outputs exceed 2048 bytes."""
    order = '<' if little else '>'
    pack = lambda fmt, *values: struct.pack(order + fmt, *values)
    pixels = bytes((i * 17 + 3) % 256 for i in range(8192))
    strip_count = 500001 if large_array else 1
    if large_array:
        assert little
        pixels = bytes((i * 19 + 7) % 256 for i in range(strip_count))
    tags = [(256, 4, 1, 1 if large_array else 64),
            (257, 4, 1, strip_count if large_array else 128),
            (258, 3, 1, 8), (259, 3, 1, 1),
            (262, 3, 1, 32803 if raw else 1),
            (273, 4, strip_count, 0), (277, 3, 1, 1),
            (278, 4, 1, 1 if large_array else 128),
            (279, 4, strip_count, 0)]
    tags.extend((10000 + i, 4, 1, i) for i in range(extra_entries))
    if repeated_subifds:
        tags.extend((330, 4, 500000, 0) for _ in range(32))
    tags.sort()
    table_end = 8 + 2 + len(tags) * 12 + 4
    arrays = bytearray()
    if large_array:
        offsets_at = table_end
        sizes_at = offsets_at + strip_count * 4
        pixel_at = sizes_at + strip_count * 4
        arrays += packed_array(range(pixel_at, pixel_at + strip_count))
        arrays += packed_array([1]) * strip_count
    else:
        offsets_at = table_end + (500000 * 4 if repeated_subifds else 0)
        sizes_at = len(pixels)
        if repeated_subifds:
            arrays += pack('I', 8) * 500000
    magic = (b'IIRO' if little else b'MMOR') if raw else (b'II*\0' if little else b'MM\0*')
    result = bytearray(magic + pack('IH', 8, len(tags)))
    for tag, typ, count, value in tags:
        if tag == 273:
            value = offsets_at
        if tag == 279:
            value = sizes_at
        if tag == 330:
            value = table_end
        result += pack('HHI', tag, typ, count)
        result += pack('H', value) + b'\0\0' if typ == 3 else pack('I', value)
    result += pack('I', 0) + arrays + pixels
    return bytes(result)


def cr3(open_ended=False):
    def box(kind, payload, zero=False):
        return struct.pack('>I', 0 if zero else len(payload) + 8) + kind + payload
    return (box(b'ftyp', b'crx \0\0\0\0crx isom') + box(b'moov', b'') +
            box(b'mdat', bytes((i * 31) % 256 for i in range(8192)), open_ended))


def jpeg_tiff():
    rng = random.Random(907)
    image = Image.frombytes('RGB', (96, 96), bytes(rng.randrange(256) for _ in range(96 * 96 * 3)))
    encoded = io.BytesIO()
    image.save(encoded, 'JPEG', quality=95)
    jpeg = encoded.getvalue()
    tags = [(256, 4, 1, 96), (257, 4, 1, 96),
            (513, 4, 1, 62), (514, 4, 1, len(jpeg))]
    header = bytearray(b'II*\0' + struct.pack('<IH', 8, len(tags)))
    for tag, typ, count, value in tags:
        header += struct.pack('<HHII', tag, typ, count, value)
    header += struct.pack('<I', 0)
    # Leave most of the real JPEG payload; no pixels or missing bytes are synthesized.
    return bytes(header) + jpeg[:-101]


def encoded_multipage(count, varying=False):
    images = [Image.new('L', (8, 8), i % 256) for i in range(count)]
    if varying:
        images = [Image.frombytes('L', (31, 29), bytes((i * 37) % 256 for i in range(31 * 29))),
                  Image.frombytes('L', (47, 43), bytes((i * 13) % 256 for i in range(47 * 43)))]
    encoded = io.BytesIO()
    images[0].save(encoded, 'TIFF', compression='raw', save_all=True,
                   append_images=images[1:])
    data = encoded.getvalue()
    with closing(Image.open(io.BytesIO(data))) as check:
        assert check.n_frames == len(images)
        check.seek(len(images) - 1)
        check.load()
        assert check.tobytes() == images[-1].tobytes()
    return data


def range_fallback_chain(raw=False):
    # The old 1024-directory span is eligible, while page 1025 crosses a
    # caller-provided maximum. Retain that old partial rather than skip all.
    result = bytearray((b'IIRO' if raw else b'II*\0') + struct.pack('<I', 8))
    for i in range(1025):
        start = len(result)
        tags = [(256, 4, 1, 1), (257, 4, 1, 1), (258, 3, 1, 8),
                (259, 3, 1, 1), (262, 3, 1, 32803 if raw else 1),
                (273, 4, 1, start + 114), (277, 3, 1, 1),
                (278, 4, 1, 1), (279, 4, 1, 1)]
        result += struct.pack('<H', len(tags))
        for tag, typ, count, value in tags:
            result += struct.pack('<HHI', tag, typ, count)
            result += (struct.pack('<H', value) + b'\0\0') if typ == 3 else struct.pack('<I', value)
        result += struct.pack('<I', start + 116 if i < 1024 else 0)
        result += bytes([i % 256, 0])
    legacy_bytes = 8 + 1024 * 116 - 1
    return bytes(result), legacy_bytes


def break_last_link(data):
    result = bytearray(data)
    order = '<' if result[:2] == b'II' else '>'
    offset = struct.unpack_from(order + 'I', result, 4)[0]
    while True:
        count = struct.unpack_from(order + 'H', result, offset)[0]
        link = offset + 2 + count * 12
        next_ifd = struct.unpack_from(order + 'I', result, link)[0]
        if not next_ifd:
            struct.pack_into(order + 'I', result, link, 0xffffff00)
            return bytes(result)
        offset = next_ifd


def memory_limit():
    if sys.platform != 'win32':
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_STACK, (256 * 1024, 256 * 1024))


def invoke(exe, source, destination, raw, bounded=False, max_export=MAX_EXPORT):
    destination.mkdir()
    report = destination / 'report.txt'
    if raw:
        for kind in ['ORF', 'CR3']:
            (destination / kind).mkdir()
        command = [str(exe), str(source), str(destination / 'origin'), str(report),
                   str(destination / 'repair'), 'ORF', 'CR3']
    else:
        command = [str(exe), str(source), str(destination / 'origin'),
                   str(destination / 'origin_dng'), str(report),
                   str(destination / 'repair'), '1', '1']
    env = os.environ.copy()
    env['JPEGSNOOP_TEST_EXPORT_LIMIT_BYTES'] = str(max_export)
    env['JPEGSNOOP_TEST_EXPORT_MIN_BYTES'] = str(MIN_EXPORT)
    result = subprocess.run(command, text=True, capture_output=True, check=True,
                            env=env, timeout=60,
                            preexec_fn=memory_limit if bounded and sys.platform != 'win32' else None)
    outputs, repairs = [], []
    for line in result.stdout.splitlines():
        if line.startswith('original '):
            outputs.append(Path(line[len('original '):].rsplit(' ', 3 if raw else 4)[0]))
        elif line.startswith('repaired '):
            repairs.append(Path(line[len('repaired '):].rsplit(' ', 2)[0]))
    return outputs, repairs, report.read_text(), result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tiff_cli', type=Path)
    parser.add_argument('raw_cli', type=Path)
    parser.add_argument('--indexed-tools', nargs=2, type=Path,
                        metavar=('TIFF_INDEXED_CLI', 'RAW_INDEXED_CLI'))
    args = parser.parse_args()
    real_pages = encoded_multipage(1025)
    real_varying = encoded_multipage(2, varying=True)
    cases = [
        ('orf_be', tiff_like(raw=True, little=False), True, False),
        ('orf_be_sr', b'MMSR' + tiff_like(raw=True, little=False)[4:], True, False),
        ('cr3_zero', cr3(True), True, False),
        ('jpeg_partial', jpeg_tiff(), False, False),
        ('tiff_1025', real_pages, False, False),
        ('tiff_dimensions', break_last_link(real_varying), False, False),
        ('tiff_entries', tiff_like(extra_entries=8200), False, False),
        ('raw_entries', tiff_like(raw=True, extra_entries=8200), True, False),
        ('tiff_array', tiff_like(large_array=True), False, True),
        ('raw_array', tiff_like(raw=True, large_array=True), True, True),
        ('tiff_alias_queue', tiff_like(repeated_subifds=True), False, True),
        ('raw_alias_queue', tiff_like(raw=True, repeated_subifds=True), True, True),
    ]
    with tempfile.TemporaryDirectory(prefix='raw_tiff_recall_') as temp:
        root = Path(temp)
        expected_hashes = {}
        modes = [('plain', args.tiff_cli.resolve(), args.raw_cli.resolve())]
        if args.indexed_tools:
            modes.append(('indexed', *(p.resolve() for p in args.indexed_tools)))
        for mode, tiff_cli, raw_cli in modes:
            for label, expected, raw, bounded in cases:
                assert MIN_EXPORT <= len(expected) <= MAX_EXPORT, (label, len(expected))
                source = root / (mode + '_' + label + '.bin')
                # Exercise the corrected MMOR prefilter across a block boundary.
                prefix = b'\0' * (1024 * 1024 - 5) if label.startswith('orf_be') else b'\0' * 19
                source.write_bytes(prefix + expected)
                outputs, repairs, report, stdout = invoke(raw_cli if raw else tiff_cli,
                    source, root / (mode + '_' + label), raw, bounded)
                assert outputs, (mode, label, report[:1500], stdout[:1000])
                if label not in ('tiff_1025', 'tiff_dimensions'):
                    assert len(outputs) == 1, (mode, label, len(outputs), report[:1500])
                # TIFF may omit unreferenced alignment padding after the final
                # strip. It must retain every referenced pixel and directory.
                actual = outputs[0].read_bytes()
                if label in ('tiff_1025', 'tiff_dimensions'):
                    assert expected.startswith(actual) and len(expected) - len(actual) <= 15
                else:
                    assert actual == expected, (mode, label, len(actual), len(expected))
                if label == 'tiff_1025':
                    assert 'ifds=1025 ' in report, report
                    with closing(Image.open(outputs[0])) as image:
                        assert image.n_frames == 1025
                        image.seek(1024)
                        image.load()
                    # ImageFile.__exit__ closes fp but may retain a raw TIFF
                    # mmap/image core. Full close must release both before
                    # TemporaryDirectory removes the files on Windows.
                    assert image.fp is None and getattr(image, 'map', None) is None
                if label == 'tiff_dimensions':
                    assert 'size=31x29 ' in report and 'BAD_NEXT_IFD' in report, report
                    canonical_repairs = [p for p in repairs if real_varying.startswith(p.read_bytes())]
                    assert canonical_repairs, (report[:1500], stdout[:1000])
                    with closing(Image.open(canonical_repairs[0])) as image:
                        assert image.n_frames == 2
                        image.seek(1)
                        image.load()
                        assert image.size == (47, 43)
                    assert image.fp is None and getattr(image, 'map', None) is None
                if label == 'cr3_zero':
                    assert 'PARTIAL_RAW' in report and '.partial.' in outputs[0].name
                if label == 'jpeg_partial':
                    assert 'STRUCTURE_ERROR' in report and '.partial.' in outputs[0].name
                if label.endswith('array'):
                    assert 'segments=500001 ' in report
                hashes = (tuple(sorted(hashlib.sha256(p.read_bytes()).hexdigest() for p in outputs)),
                          tuple(sorted(hashlib.sha256(p.read_bytes()).hexdigest() for p in repairs)))
                if mode == 'plain':
                    expected_hashes[label] = hashes
                else:
                    assert expected_hashes[label] == hashes, (label, 'index parity')
                print(mode, label, 'PASS', len(actual))
            for raw in (False, True):
                label = 'raw_range_fallback' if raw else 'tiff_range_fallback'
                expected, legacy_bytes = range_fallback_chain(raw)
                source = root / (mode + '_' + label + '.bin')
                source.write_bytes(b'\0' * 19 + expected)
                outputs, repairs, report, _ = invoke(raw_cli if raw else tiff_cli,
                    source, root / (mode + '_' + label), raw, max_export=legacy_bytes + 1)
                assert len(outputs) == 1 and not repairs, (mode, label, report[:1500])
                actual = outputs[0].read_bytes()
                assert actual == expected[:legacy_bytes], (mode, label, len(actual))
                assert 'EXPORT_RANGE_FALLBACK' in report and '.partial.' in outputs[0].name
                digest = hashlib.sha256(actual).hexdigest()
                if mode == 'plain':
                    expected_hashes[label] = digest
                else:
                    assert expected_hashes[label] == digest, (label, 'index parity')
                print(mode, label, 'PASS', len(actual))
    print('RAW/TIFF recall: real 1025-page and mixed-size TIFF, MMOR, open-ended CR3, '
          'partial JPEG, streamed metadata and duplicate queue passed in 2048..200 MiB range')


if __name__ == '__main__':
    main()
