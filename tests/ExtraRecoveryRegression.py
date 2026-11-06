"""Recovery regressions: marker lengths, EOF, boxed boundaries and exact reuse.
Usage: python ExtraRecoveryRegression.py FULL_CLI [INDEXED_CLI]
Build ExtraRecoveryRegressionCli.cpp, ExtraImageRecovery.cpp and UnifiedSignatureScanner.cpp.
The second CLI uses -DUNIFIED_SCAN_CLI. Fixtures contain real OpenJPEG pixel data.
"""
import base64
import collections
import os
import pathlib
import struct
import subprocess
import sys
import tempfile

# Real OpenJPEG-encoded 12x12 RGB image; new COM metadata makes each main case
# >2 KiB without changing its decoded pixels. No external encoder is required.
BASE_J2K = base64.b64decode(
    '/0//UQAvAAAAAAAMAAAADAAAAAAAAAAAAAAADAAAAAwAAAAAAAAAAAADDwEBDwEBDwEB/1IADAAAAAEBAwQEAAH/XAANQICIiJCIiJCIiJD/ZAAlAAFDcmVhdGVkIGJ5IE9wZW5KUEVHIHZlcnNpb24gMi41LjP/kAAKAAAAAAA7AAH/k8H+AcAIgiRDg+4fx/4MEAHNYFJirtCnz/wwJAiMTR7ReXl5f4CAgICAgICAgP/Z')
JP2_HEAD = base64.b64decode(
    'AAAADGpQICANCocKAAAAFGZ0eXBqcDIgAAAAAGpwMiAAAAAtanAyaAAAABZpaGRyAAAADAAAAAwAAw8HAAAAAAAPY29scgEAAAAAABA=')
RAW_JXL = base64.b64decode(
    '/wpDBgATiAIAwAC1nyAAABUqo4wbvJzr+fJDh8W0jesMbbVtYQljs70wSEg4atCiTfAAMQDDcIBKEgA=')
DEFAULT_MIN = 2048
DEFAULT_MAX = 200 * 1024 * 1024


def box(tag, data, open_ended=False):
    return struct.pack('>I', 0 if open_ended else len(data) + 8) + tag + data


def j2k(label=b'A', zero_psot=False):
    end = 4 + struct.unpack('>H', BASE_J2K[4:6])[0]
    data = label * 3072 + b'\xff\xd9' + b'comment continues; EOC is not here'
    comment = b'\xff\x64' + struct.pack('>HH', len(data) + 4, 0) + data
    result = BASE_J2K[:end] + comment + BASE_J2K[end:]
    if zero_psot:
        sot = result.index(b'\xff\x90\x00\x0a')
        result = result[:sot + 6] + bytes(4) + result[sot + 10:]
    return result


def jp2(stream, open_ended=False):
    return JP2_HEAD + box(b'jp2c', stream, open_ended)


def write(path, data):
    path.write_bytes(data)
    return path


def invoke(exe, output, sources, formats='JP2,J2K', minimum=DEFAULT_MIN):
    env = os.environ.copy()
    env['JPEGSNOOP_TEST_EXPORT_MIN_BYTES'] = str(minimum)
    env['JPEGSNOOP_TEST_EXPORT_LIMIT_BYTES'] = str(DEFAULT_MAX)
    result = subprocess.run([str(exe), str(output), formats, *map(str, sources)],
                            capture_output=True, text=True, env=env)
    assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)
    originals, duplicates = [], 0
    for line in result.stdout.splitlines():
        parts = line.split('\t')
        if parts[0] == 'original':
            originals.append((pathlib.Path(parts[1]), parts[2], parts[3], int(parts[4])))
        elif parts[0] == 'duplicates':
            duplicates += int(parts[1])
    return originals, duplicates


def signature(images):
    return collections.Counter((fmt, path.read_bytes()) for path, fmt, _, _ in images)


def exercise(exe, root):
    root.mkdir()
    stream_a, stream_b = j2k(b'A'), j2k(b'B')
    image_a, image_b = jp2(stream_a), jp2(stream_b)
    assert all(len(x) >= DEFAULT_MIN for x in (stream_a, stream_b, image_a, image_b))

    # Binary COM FF D9 must be skipped. Include Psot=0 packet scanning as well.
    for label, stream in [('normal', stream_a), ('zero_psot', j2k(b'Z', True))]:
        source = write(root / (label + '.j2k'), stream)
        images, duplicates = invoke(exe, root / label, [source], 'J2K')
        assert len(images) == 1 and images[0][0].read_bytes() == stream, images
        assert images[0][2] == 'CONTAINER_OK' and duplicates == 0

    # Repeated/concatenated containers must not become suffix aggregates.
    joined = write(root / 'concatenated.bin', image_a + image_b + image_a)
    images, duplicates = invoke(exe, root / 'joined', [joined])
    expected = collections.Counter({('JP2', image_a): 1, ('JP2', image_b): 1,
                                    ('J2K', stream_a): 1, ('J2K', stream_b): 1})
    assert signature(images) == expected, [(p, f, p.stat().st_size) for p, f, _, _ in images]
    assert duplicates == 2, duplicates
    generation = images
    for round_number in range(3):
        # Independent input files share one registry, including JP2/J2K
        # contained by multiple parents. Distinct metadata stays distinct.
        generation, _ = invoke(exe, root / ('round' + str(round_number)),
                               [entry[0] for entry in generation])
        assert signature(generation) == expected, (round_number, signature(generation))
    again, duplicates = invoke(exe, root / 'joined', [joined])
    assert not again and duplicates == 6
    assert len(list((root / 'joined').rglob('*.export.*'))) == 4

    # A real nested container inside a UUID payload remains independently found.
    nested = write(root / 'nested.bin', JP2_HEAD + box(b'uuid', bytes(16) + image_b) +
                   box(b'jp2c', stream_a))
    images, _ = invoke(exe, root / 'nested', [nested])
    assert signature(images) == collections.Counter({('JP2', nested.read_bytes()): 1,
        ('JP2', image_b): 1, ('J2K', stream_a): 1, ('J2K', stream_b): 1})

    # JPX explicitly permits multiple codestreams. Do not apply baseline
    # JP2's single-codestream boundary rule to this different container brand.
    jpx = JP2_HEAD.replace(b'jp2 ', b'jpx ') + box(b'jp2c', stream_a) + box(b'jp2c', stream_b)
    source = write(root / 'multiple.jpx', jpx)
    images, _ = invoke(exe, root / 'jpx', [source])
    assert signature(images) == collections.Counter({('JP2', jpx): 1,
        ('J2K', stream_a): 1, ('J2K', stream_b): 1})

    # Legal final zero-sized JP2 and JXL boxes.
    open_jp2 = jp2(stream_a, True)
    source = write(root / 'open.jp2', open_jp2)
    images, _ = invoke(exe, root / 'open_jp2', [source])
    assert signature(images) == collections.Counter({('JP2', open_jp2): 1, ('J2K', stream_a): 1})
    # The next closed image cannot become part of an open jp2c export.
    source = write(root / 'open_concat.bin', open_jp2 + image_b)
    images, _ = invoke(exe, root / 'open_concat', [source])
    assert signature(images) == collections.Counter({('JP2', open_jp2): 1,
        ('JP2', image_b): 1, ('J2K', stream_a): 1, ('J2K', stream_b): 1})
    open_jxl = (b'\0\0\0\x0cJXL \r\n\x87\n' + box(b'ftyp', b'jxl \0\0\0\0jxl ') +
                box(b'free', b'F' * 3072) + box(b'jxlc', RAW_JXL, True))
    source = write(root / 'open.jxl', open_jxl)
    images, _ = invoke(exe, root / 'open_jxl', [source], 'JXL')
    assert len(images) == 1 and images[0][0].read_bytes() == open_jxl

    # Deliberately opt out of the UI minimum only for the small BMP/EOF case.
    core = (b'BM' + struct.pack('<IHHI', 30, 0, 0, 26) +
            struct.pack('<IHHHH', 12, 1, 1, 1, 24) + b'\0\0\xff\0')
    for label, prefix in [('tiny', b''), ('boundary', b'N' * (1024 * 1024 - 1))]:
        source = write(root / (label + '.bmp'), prefix + core)
        images, _ = invoke(exe, root / label, [source], 'BMP', minimum=0)
        assert len(images) == 1 and images[0][0].read_bytes() == core
        assert images[0][3] == len(prefix)
    # Distinct truncated BMP bytes near EOF must not cause out-of-bounds reads.
    for tail in (b'B', b'BM', b'GIF8', b'8BPS', b'\xff', b'\xff\x4f\xff\x51'):
        source = write(root / 'tail.bin', b'x' * (1024 * 1024 - 1) + tail)
        images, _ = invoke(exe, root / ('tail_' + tail.hex()), [source], 'BMP,GIF,PSD,J2K', minimum=0)
        assert not images
    return expected


def main():
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    with tempfile.TemporaryDirectory(prefix='extra_regression_1859b_') as temporary:
        root = pathlib.Path(temporary)
        full = exercise(pathlib.Path(sys.argv[1]).resolve(), root / 'full')
        if len(sys.argv) == 3:
            indexed = exercise(pathlib.Path(sys.argv[2]).resolve(), root / 'indexed')
            assert full == indexed
            print('Extra regression: indexed/full byte parity passed')
        print('Extra regression: JP2/J2K exact reuse, three stable reprocessing rounds, '
              'nested data, open boxes, binary COM and EOF BMP passed (main cases >=2048 bytes)')


if __name__ == '__main__':
    main()
