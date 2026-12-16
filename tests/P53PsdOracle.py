"""Independent PSD fixture/raster oracle: Python stdlib only, never production.

The checked-in generated zlib bytes are frozen so differing host zlib encoder
versions cannot change the cross-architecture inputs. Real fixtures retain
their upstream bytes and separate MIT notice. Expected samples are compared
exactly; no visual tolerance, masking, color management or alpha assumption.
"""
from __future__ import annotations
import base64
import hashlib
import json
from pathlib import Path
import struct
import zlib

ROOT = Path(__file__).resolve().parent
EXTERNAL_PIN = '91e714abc149dd50b0d601d386f39b2ee59fbc24'


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def prediction(raw: bytes, width: int, depth: int, encode: bool) -> bytes:
    step = depth // 8
    row_bytes = width * step
    output = bytearray()
    for at in range(0, len(raw), row_bytes):
        values = [int.from_bytes(raw[i:i + step], 'big') for i in range(at, at + row_bytes, step)]
        previous = 0
        for value in values:
            adjusted = ((value - previous) if encode else (value + previous)) & ((1 << depth) - 1)
            previous = value if encode else adjusted
            output.extend(adjusted.to_bytes(step, 'big'))
    return bytes(output)


def unpack_row(data: bytes, size: int) -> bytes:
    result = bytearray()
    at = 0
    while at < len(data):
        code = int.from_bytes(data[at:at + 1], 'big', signed=True)
        at += 1
        if code == -128:
            continue
        if code >= 0:
            amount = code + 1
            assert amount <= len(data) - at
            result.extend(data[at:at + amount]); at += amount
        else:
            amount = 1 - code
            assert at < len(data)
            result.extend(data[at:at + 1] * amount); at += 1
        assert len(result) <= size
    assert len(result) == size
    return bytes(result)


def inspect(raw: bytes) -> dict:
    signature, version, reserved, channels, height, width, depth, mode = struct.unpack_from('>4sH6sHIIHH', raw)
    assert signature == b'8BPS' and version in (1, 2) and reserved == bytes(6)
    assert depth in (8, 16) and mode in (1, 3)
    at = 26
    color_size = struct.unpack_from('>I', raw, at)[0]; at += 4 + color_size
    resources_size = struct.unpack_from('>I', raw, at)[0]; at += 4
    resources_end = at + resources_size
    resource_ids = []
    while at < resources_end:
        assert raw[at:at + 4] == b'8BIM'
        resource_ids.append(struct.unpack_from('>H', raw, at + 4)[0])
        name = raw[at + 6]
        at += 6 + ((name + 2) & ~1)
        size = struct.unpack_from('>I', raw, at)[0]; at += 4 + size + (size & 1)
        assert at <= resources_end
    assert at == resources_end
    length_width = 4 if version == 1 else 8
    layer_size = int.from_bytes(raw[at:at + length_width], 'big')
    at += length_width + layer_size
    compression = struct.unpack_from('>H', raw, at)[0]; at += 2
    expected = width * height * channels * (depth // 8)
    if compression == 0:
        samples = raw[at:at + expected]
        assert len(samples) == expected
        at += expected
    elif compression == 1:
        count_width = 2 if version == 1 else 4
        counts = [int.from_bytes(raw[i:i + count_width], 'big') for i in range(at, at + height * channels * count_width, count_width)]
        at += height * channels * count_width
        planes = []
        for count in counts:
            planes.append(unpack_row(raw[at:at + count], width * depth // 8))
            at += count
        samples = b''.join(planes)
    else:
        assert compression in (2, 3)
        decoder = zlib.decompressobj()
        samples = decoder.decompress(raw[at:], expected + 1)
        assert decoder.eof and not decoder.unconsumed_tail and len(samples) == expected
        at = len(raw) - len(decoder.unused_data)
        if compression == 3:
            samples = prediction(samples, width, depth, False)
    assert len(samples) == expected and at <= len(raw)
    step = depth // 8
    planes = [samples[c * width * height * step:(c + 1) * width * height * step:step] for c in range(channels)]
    if mode == 1:
        red = green = blue = planes[0]
    else:
        red, green, blue = planes[:3]
    bgra = bytes(component for pixel in zip(blue, green, red) for component in (*pixel, 255))
    return {'format': 'PSD' if version == 1 else 'PSB', 'width': width, 'height': height,
        'channels': channels, 'depth': depth, 'color_mode': mode, 'compression': compression,
        'color_data_bytes': color_size, 'resource_bytes': resources_size, 'resource_count': len(resource_ids),
        'layer_mask_bytes': layer_size, 'supplied_bytes': len(raw), 'container_bytes': at,
        'trailing_bytes': len(raw) - at, 'samples': samples, 'bgra': bgra}


def fixtures() -> list[dict]:
    generated = json.loads((ROOT / 'P53OracleFixtures.json').read_text(encoding='utf-8'))
    assert generated['schema'] == 1 and len(generated['files']) == 36
    external = json.loads((ROOT / 'P53ExternalFixtures.json').read_text(encoding='utf-8'))
    assert external['schema'] == 1 and external['commit'] == EXTERNAL_PIN and len(external['files']) == 5
    assert sha((ROOT / 'P53ExternalLicense.txt').read_bytes()) == '79f7e019a30b97542cce6f6482a75ba26771b4204c374fec305dc8cf558d137f'
    result = []
    for row in generated['files']:
        raw = base64.b64decode(row['base64'], validate=True)
        assert sha(raw) == row['sha256'] and len(raw) == row['bytes']
        expected = inspect(raw)
        assert expected['samples'].hex() == row['expected_samples_hex']
        result.append({'name': row['name'], 'raw': raw, 'expected': expected, 'status': 'FULL_DECODE', 'external': False})
    for row in external['files']:
        raw = base64.b64decode(row['base64'], validate=True)
        assert sha(raw) == row['sha256'] and len(raw) == row['bytes']
        assert hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == row['git_blob_sha1']
        expected = inspect(raw)
        assert expected['layer_mask_bytes'] or expected['resource_count'] or expected['channels'] > 3
        result.append({'name': 'external-' + Path(row['path']).name, 'raw': raw,
            'expected': expected, 'status': 'STRUCTURE_ONLY', 'external': True})
    return result


def fnv(raw: bytes) -> int:
    value = 14695981039346656037
    for byte in raw:
        value = ((value ^ byte) * 1099511628211) & 0xffffffffffffffff
    return value


def verify_result(result: dict, fixture: dict) -> None:
    expected = fixture['expected']
    assert result['status'] == fixture['status'], (fixture['name'], result['status'], result['reason'])
    assert result['reason'] == ('NONE' if fixture['status'] == 'FULL_DECODE' else 'PARTIAL_IMAGE_COVERAGE')
    assert result['merged_decoded'] and result['decode_attempted'] and result['container_extent_known']
    for key, value in expected.items():
        if key not in ('samples', 'bgra'):
            assert result[key] == value, (fixture['name'], key, result[key], value)
    samples = bytes.fromhex(result['planar_samples']); bgra = bytes.fromhex(result['bgra'])
    assert samples == expected['samples'] and bgra == expected['bgra'], fixture['name']
    assert result['decoded_sample_bytes'] == result['expected_sample_bytes'] == len(samples)
    assert result['decoded_channels'] == expected['channels']
    assert result['sample_digest'] == fnv(samples) and result['bgra_digest'] == fnv(bgra)
    assert result['all_visual_content_covered'] == (fixture['status'] == 'FULL_DECODE')


def generate(destination: Path) -> None:
    """Author-time only; the runtime matrix consumes the frozen generated file."""
    files = []
    configs = [(version, mode, depth, method, 7, 3, 'small')
        for version in (1, 2) for mode in (1, 3) for depth in (8, 16) for method in range(4)]
    configs += [(2, 3, 8, 2, 257, 17, kind) for kind in ('stored', 'fixed', 'dynamic')]
    configs += [(2, 1, 16, 3, 65536, 1, 'all-16-bit-values')]
    for version, mode, depth, method, width, height, kind in configs:
        channels = 1 if mode == 1 else 3
        step = depth // 8
        samples = b''.join((p if kind == 'all-16-bit-values' else
            ((p % width) * 3 + (p // width) * 7 + c * 11) % 13 if kind != 'small' else
            (0, 1, (1 << depth) - 1, 255, 256, 32768, 257)[(p + c * 2) % 7] & ((1 << depth) - 1)
            ).to_bytes(step, 'big') for c in range(channels) for p in range(width * height))
        raw = bytearray(struct.pack('>4sH6sHIIHH', b'8BPS', version, bytes(6), channels, height, width, depth, mode))
        raw += bytes(8 + (4 if version == 1 else 8))
        raw += struct.pack('>H', method)
        if method == 0:
            raw += samples
        elif method == 1:
            rows = []
            row_size = width * step
            for at in range(0, len(samples), row_size):
                row = samples[at:at + row_size]
                packed = bytearray([128])
                for p in range(0, len(row), 128):
                    part = row[p:p + 128]; packed += bytes([len(part) - 1]) + part
                packed += bytes([128]); rows.append(packed)
            raw += b''.join(len(row).to_bytes(2 if version == 1 else 4, 'big') for row in rows)
            raw += b''.join(rows)
        else:
            filtered = prediction(samples, width, depth, True) if method == 3 else samples
            encoder = zlib.compressobj(0 if kind == 'stored' else 9, zlib.DEFLATED, 15, 8,
                zlib.Z_FIXED if kind == 'fixed' else zlib.Z_DEFAULT_STRATEGY)
            compressed = encoder.compress(filtered) + encoder.flush()
            if kind in ('stored', 'fixed', 'dynamic'):
                assert (compressed[2] >> 1) & 3 == {'stored': 0, 'fixed': 1, 'dynamic': 2}[kind]
            raw += compressed
        actual = bytes(raw)
        assert inspect(actual)['samples'] == samples
        name = f'generated-v{version}-m{mode}-d{depth}-c{method}-{kind}'
        files.append({'name': name, 'bytes': len(actual), 'sha256': sha(actual),
            'base64': base64.b64encode(actual).decode(), 'expected_samples_hex': samples.hex()})
    output = {'schema': 1, 'author': 'JPEGSnoop P5.3 independent qualification',
        'encoder': 'Python standard-library zlib; test fixture generation only',
        'zlib_version': zlib.ZLIB_VERSION, 'zlib_runtime_version': zlib.ZLIB_RUNTIME_VERSION, 'files': files}
    destination.write_text(json.dumps(output, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--generate', type=Path)
    args = parser.parse_args()
    if args.generate:
        generate(args.generate)
    else:
        cases = fixtures()
        print(json.dumps({'status': 'PASS_INDEPENDENT_FIXTURE_ORACLE', 'cases': len(cases),
            'external_files': sum(x['external'] for x in cases),
            'pixels': sum(len(x['expected']['bgra']) // 4 for x in cases)}))
