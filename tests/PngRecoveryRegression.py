"""PNG recovery regressions. Usage: SCRIPT FULL_CLI [INDEXED_CLI]
Build PngRecoveryRegressionCli.cpp + PngRecovery.cpp + UnifiedSignatureScanner.cpp;
use -DUNIFIED_SCAN_CLI for the optional second executable.
"""
import collections
import pathlib
import random
import struct
import subprocess
import sys
import tempfile
import time
import zlib

MINIMUM = 2048
MAXIMUM = 200 * 1024 * 1024
MAGIC = b'\x89PNG\r\n\x1a\n'


def chunk(tag, data):
    return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))


def fixture():
    rng = random.Random(1859)
    pixels = bytes(rng.randrange(256) for _ in range(64 * 32 * 3))
    scanlines = b''.join(b'\0' + pixels[y * 192:(y + 1) * 192] for y in range(32))
    ihdr = chunk(b'IHDR', struct.pack('>IIBBBBB', 64, 32, 8, 2, 0, 0, 0))
    payload = zlib.compress(scanlines)
    return ihdr, payload, MAGIC + ihdr + chunk(b'IDAT', payload) + chunk(b'IEND', b'')


def invoke(exe, source, folder, minimum=MINIMUM, maximum=MAXIMUM, label='input'):
    raw, repaired = folder / 'raw', folder / 'repaired'
    raw.mkdir(parents=True, exist_ok=True)
    repaired.mkdir(parents=True, exist_ok=True)
    result = subprocess.run([str(exe), str(source), str(raw / label), str(repaired / label),
                             str(minimum), str(maximum)], capture_output=True, text=True)
    assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)
    images, repairs = [], []
    for line in result.stdout.splitlines():
        parts = line.split('\t')
        if parts[0] == 'original':
            images.append((pathlib.Path(parts[1]), parts[2], int(parts[3]),
                           bool(int(parts[4])), bool(int(parts[5]))))
        elif parts[0] == 'repair':
            repairs.append((parts[1], pathlib.Path(parts[2]) if parts[2] else None))
    return images, repairs


def write(root, label, data):
    path = root / (label + '.bin')
    path.write_bytes(data)
    return path


def exercise(exe, root):
    root.mkdir()
    ihdr, data, full = fixture()
    idat = chunk(b'IDAT', data)
    base = MAGIC + ihdr
    assert len(full) > MINIMUM and len(data) // 2 > MINIMUM
    partials = {
        'partial_first_idat': base + idat[:8 + len(data) // 2],
        'partial_crc': base + idat[:-2],
        'partial_second_idat': base + chunk(b'IDAT', data[:1000]) +
            chunk(b'IDAT', data[1000:])[:8 + len(data) // 2],
    }
    observed = collections.Counter()
    for label, raw_bytes in partials.items():
        source = write(root, label, raw_bytes)
        images, repairs = invoke(exe, source, root / label)
        assert len(images) == 1 and images[0][0].read_bytes() == raw_bytes
        assert images[0][3:] == (True, True), images
        assert repairs == [('NO_CHANGE', None)], repairs
        observed[raw_bytes] += 1

    # Retaining a truncated next IDAT must not lose the old eligible prefix
    # exactly at the requested maximum. No arbitrary cut or repair is allowed.
    prefix = base + chunk(b'IDAT', data[:3000])
    tail = chunk(b'IDAT', data[3000:])[:10]
    source = write(root, 'range_fallback', prefix + tail)
    images, repairs = invoke(exe, source, root / 'range_fallback', MINIMUM, len(prefix))
    assert len(prefix) >= MINIMUM and len(images) == 1
    assert images[0][0].read_bytes() == prefix
    assert images[0][1] == 'EXPORT_RANGE_FALLBACK' and repairs == [('NO_CHANGE', None)]
    # Once the full available candidate fits, every surviving byte is kept.
    images, repairs = invoke(exe, source, root / 'range_full', MINIMUM, len(prefix + tail))
    assert len(images) == 1 and images[0][0].read_bytes() == prefix + tail
    assert images[0][1] != 'EXPORT_RANGE_FALLBACK' and repairs == [('NO_CHANGE', None)]
    # A prefix that itself exceeds the range does not bypass the user limit.
    images, repairs = invoke(exe, source, root / 'range_too_small', MINIMUM, len(prefix) - 1)
    assert not images and not repairs

    # Short surviving chunk headers stay in raw, while a separate verified
    # complete-chunk-prefix + IEND repair remains available as before.
    for n in range(1, 8):
        tail = (struct.pack('>I', 15) + b'tEXt')[:n]
        raw_bytes = full[:-12] + tail
        source = write(root, 'short_header' + str(n), raw_bytes)
        images, repairs = invoke(exe, source, root / ('short_header' + str(n)))
        assert len(images) == 1 and images[0][0].read_bytes() == raw_bytes
        assert len(repairs) == 1 and repairs[0][0] == 'REPAIRED', repairs
        assert repairs[0][1].read_bytes() == full

    source = write(root, 'clean', full)
    # Exact binary minimum/maximum boundaries keep their existing meaning.
    for label, minimum, maximum, count in [
        ('default', MINIMUM, MAXIMUM, 1),
        ('exact_min', len(full), MAXIMUM, 1),
        ('exact_max', MINIMUM, len(full), 1),
        ('below_min', len(full) + 1, MAXIMUM, 0),
        ('above_max', MINIMUM, len(full) - 1, 0),
    ]:
        images, _ = invoke(exe, source, root / label, minimum, maximum)
        assert len(images) == count
        if count: assert images[0][0].read_bytes() == full
    # Repair growth respects maximum, while the allowed raw remains intact.
    without_iend = full[:-12]
    source = write(root, 'without_iend', without_iend)
    images, repairs = invoke(exe, source, root / 'repair_limit', MINIMUM, len(without_iend))
    assert len(images) == 1 and images[0][0].read_bytes() == without_iend
    assert repairs == [('SKIPPED_SIZE_LIMIT', None)]

    # CRC correction is verified before publication, and collision names
    # preserve earlier repaired output rather than overwrite it.
    corrupt = bytearray(full)
    corrupt[len(base) + 8 + len(data)] ^= 0x40
    corrupt = bytes(corrupt)
    source = write(root, 'crc', corrupt)
    originals, repaired = invoke(exe, source, root / 'crc')
    assert originals[0][0].read_bytes() == corrupt
    assert repaired[0][0] == 'REPAIRED' and repaired[0][1].read_bytes() == full
    originals2, repaired2 = invoke(exe, source, root / 'crc')
    assert originals2[0][0] != originals[0][0] and originals2[0][0].read_bytes() == corrupt
    assert repaired2[0][1] != repaired[0][1] and repaired2[0][1].read_bytes() == full
    assert not list((root / 'crc' / 'repaired').glob('*.writing*'))

    # A candidate failing structural repair must not delete/change the raw.
    unverified = bytearray(partials['partial_first_idat'])
    unverified[29] ^= 0x20  # IHDR CRC, complete chunk eligible for correction.
    source = write(root, 'unverified', unverified)
    images, repairs = invoke(exe, source, root / 'unverified')
    assert images[0][0].read_bytes() == unverified
    assert repairs == [('UNVERIFIED', None)]
    assert not list((root / 'unverified' / 'repaired').iterdir())

    # A legal image with more than the old million-chunk ceiling is still
    # only about 12 MiB, well within the unchanged 200 MiB export maximum.
    ancillary = chunk(b'npAD', b'')
    many_chunks = base + idat + ancillary * 1000001 + chunk(b'IEND', b'')
    source = write(root, 'many_chunks', many_chunks)
    images, repairs = invoke(exe, source, root / 'many_chunks')
    assert len(images) == 1 and images[0][0].read_bytes() == many_chunks
    assert images[0][1] == 'STRUCTURE_OK' and repairs == [('NO_CHANGE', None)]
    # If the full image now exceeds an explicit maximum, keep the exact old
    # million-chunk prefix, including its image data, rather than lose it.
    old_prefix = base + idat + ancillary * 999998  # IHDR + IDAT + ancillary = 1,000,000
    images, repairs = invoke(exe, source, root / 'many_chunks_range', MINIMUM, len(old_prefix))
    assert len(images) == 1 and images[0][0].read_bytes() == old_prefix
    assert images[0][1] == 'EXPORT_RANGE_FALLBACK' and repairs == [('NO_CHANGE', None)]

    # Crash during a real in-progress repair leaves only a temporary file;
    # the complete forensic raw survives and no unverified PNG is published.
    crash = root / 'interrupted'
    raw, repaired_dir = crash / 'raw', crash / 'repaired'
    raw.mkdir(parents=True)
    repaired_dir.mkdir()
    source = write(root, 'interrupt', corrupt)
    process = subprocess.Popen([str(exe), str(source), str(raw / 'input'),
                                str(repaired_dir / 'input'), str(MINIMUM), str(MAXIMUM),
                                'interrupt'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    seen = False
    deadline = time.monotonic() + 15
    try:
        while time.monotonic() < deadline and process.poll() is None:
            if list(repaired_dir.glob('*.writing.*')):
                seen = True
                process.terminate()
                break
            time.sleep(0.002)
        process.communicate(timeout=10)
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate()
    assert seen, 'Did not observe in-progress repair'
    assert not list(repaired_dir.glob('*.png')), list(repaired_dir.iterdir())
    raw_files = list(raw.glob('*.png'))
    assert len(raw_files) == 1 and raw_files[0].read_bytes() == corrupt
    return observed


def main():
    if len(sys.argv) not in (2, 3): raise SystemExit(__doc__)
    with tempfile.TemporaryDirectory(prefix='png_regression_1859b_') as temporary:
        root = pathlib.Path(temporary)
        full = exercise(pathlib.Path(sys.argv[1]).resolve(), root / 'full')
        if len(sys.argv) == 3:
            indexed = exercise(pathlib.Path(sys.argv[2]).resolve(), root / 'indexed')
            assert full == indexed
            print('PNG regression: full/indexed byte parity passed')
        print('PNG regression: partial IDAT/CRC/header bytes, retained raw, verified repairs, '
              'interrupted publication and inclusive size boundaries passed (main cases >2048 bytes)')


if __name__ == '__main__': main()
