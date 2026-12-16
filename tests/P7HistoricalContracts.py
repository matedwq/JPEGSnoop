"""Exact, already qualified .6 -> .8 dispositions for the ordinary EXE gate.

This does not change any observed inventory.  It constructs the separately
reported expected corrections from pinned input bytes and the historical fix.
Every other output, including every existing recovery, must remain identical.
"""
from __future__ import annotations

import base64
from collections import Counter
import hashlib
import json
from pathlib import PureWindowsPath
import re


CONTRACT_VERSION = 'P7-published-reference-contracts-1'
PROVENANCE = {
    'policy': 'docs/NATIVE_MODERNIZATION_1.8.6.9.md#dual-reference-regression-policy',
    'published_6_source': {
        'x64': '1ff444ebd59c8b6cb2e00d54da660bd05002bec5',
        'ARM64': '49943ad2e939e07ef3d8dee9a01ab5e3c2bc9c79'},
    'published_8_source': '941dc68b7c2b74b283e867c8e57e04f6bca5258a',
    'dht_fix': '49943ad2e939e07ef3d8dee9a01ab5e3c2bc9c79',
    'dht_frozen_source_sha256': '75d2a011e43c4fc12a4b8f4b44370be3dedfb9b38b2f2469130953d1982ba9f0',
    'dht_native_release_run': 44714036763,
    'cr3_fix': 'c148908070d19085b0c1146eab12ea1e39767319',
    'cr3_qualification_run': 48540589117,
    'historical_failed_final_run': 49750524877,
}

# Canonical manifests from the unchanged, deterministic historical generators.
# Preflight regenerates these manifests; their paths and input bytes are binding.
FIXTURE_MANIFESTS = {
    'deep-clean': '54dbcc0e45c6f7a7f44664b933cb254f924b7624f171d33e73042dda94d3d456',
    'deep-damaged': '30685044347c1258b45a36e82555ffd7c1657dcab0bbbda99f9ee7df8e0f57de',
    'extended': '4499aa75ca7018b15049587c316d2f465af22e3113fe48bb198068265b7d8bab',
    'repair': 'ddf4724a81cbdd93cd96e424b8c8c23dc3e8a9ee929e4aa0e6bc9b14b912b46c',
}

# The exact 420-byte table in source/JpegRepair.cpp at dht_fix, not bytes learned
# from a candidate export.  The source fix makes tables explicit even when an
# installed WIC decoder implicitly supplies them.  Published ARM64 .6 already
# includes that fix; published x64 .6 predates it.
STANDARD_DHT = base64.b64decode(
    '/8QBogAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoLAQADAQEBAQEBAQEBAAAAAAAAAQIDBAUGBwgJCgsQ'
    'AAIBAwMCBAMFBQQEAAABfQECAwAEEQUSITFBBhNRYQcicRQygZGhCCNCscEVUtHwJDNicoIJChYXGBka'
    'JSYnKCkqNDU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6g4SFhoeIiYqSk5SVlpeY'
    'mZqio6Slpqeoqaqys7S1tre4ubrCw8TFxsfIycrS09TV1tfY2drh4uPk5ebn6Onq8fLz9PX29/j5+hEA'
    'AgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcY'
    'GRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaX'
    'mJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6')
STANDARD_DHT_SHA256 = '61c9136fec639109467111f35241456fa84980e115cecae6273ae323b0d320bc'

DIAGNOSTIC_COUNTS = {
    'deep-damaged': {
        'Corrupt JPEG data: premature end of data segment': 28,
        'Unsupported marker type 0xf7': 18,
        'Huffman table 0x0f was not defined': 50,
        'Empty JPEG image (DNL not supported)': 2,
        'Corrupt JPEG data: bad Huffman code': 2},
    'extended': {
        'Corrupt JPEG data: premature end of data segment': 26,
        'Unsupported marker type 0xf7': 18,
        'Huffman table 0x0f was not defined': 50,
        'Empty JPEG image (DNL not supported)': 2},
}


def identity(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def manifest_digest(inputs):
    return hashlib.sha256(json.dumps(inputs, sort_keys=True, separators=(',', ':'),
                                    ensure_ascii=True).encode('ascii')).hexdigest()


def require_fixture(key, inputs):
    assert key in FIXTURE_MANIFESTS and manifest_digest(inputs) == FIXTURE_MANIFESTS[key], key


def read_blob(blobs, entry):
    raw = (blobs / entry['sha256']).read_bytes()
    assert identity(raw) == entry
    return raw


def fixture_key(case):
    label = case['label']
    if re.fullmatch(r'deep-clean-w[124]', label): return 'deep-clean'
    if re.fullmatch(r'deep-damaged-on-w[124]', label): return 'deep-damaged'
    if re.fullmatch(r'extended-r1-w[124]', label): return 'extended'
    if re.fullmatch(r'repair-(?:on|standalone)-w[124]', label): return 'repair'
    return None


def diagnostic_cohort(case):
    key = fixture_key(case)
    return key if key in DIAGNOSTIC_COUNTS else None


def stream_inventory(stdout, stderr):
    # Preserve the actual bytes separately.  Reject malformed/mixed line endings
    # instead of normalizing them into an accepted diagnostic record.
    assert not stderr or stderr.endswith(b'\r\n')
    lines = stderr.split(b'\r\n')[:-1] if stderr else []
    assert all(b'\r' not in line and b'\n' not in line for line in lines)
    return {'stdout': identity(stdout), 'stderr': identity(stderr),
            'stderr_records': dict(sorted(Counter(line.decode('ascii') for line in lines).items()))}


def require_diagnostics(cohort, inputs, streams):
    assert streams['stdout'] == identity(b''), 'unexpected product stdout'
    if cohort is None:
        assert streams['stderr'] == identity(b'') and streams['stderr_records'] == {}
        return
    assert cohort in DIAGNOSTIC_COUNTS
    require_fixture(cohort, inputs)
    expected = DIAGNOSTIC_COUNTS[cohort]
    assert streams['stderr_records'] == expected, ('unexpected product stderr records', streams)
    assert streams['stderr']['bytes'] == sum((len(line.encode('ascii')) + 2) * count
                                             for line, count in expected.items())


def compare_diagnostics(left, right, workers):
    assert left['stdout'] == right['stdout'] == identity(b'')
    assert left['stderr_records'] == right['stderr_records']
    assert left['stderr']['bytes'] == right['stderr']['bytes']
    raw_equal = left['stderr'] == right['stderr']
    if workers == 1: assert raw_equal, 'single-worker diagnostic order changed'
    return {'status': 'PASS', 'exact_record_multiplicity': True, 'raw_bytes_equal': raw_equal,
            'single_worker_exact_order_required': workers == 1}


# Existing R3.1/R3.2 disposition: only these five overlong CR3 spans from the
# three named sources.  All paths, offsets, lengths and hashes are explicit.
CR3_ROWS = (
    ('nested/raw_sector_input.dat', 19, 1, 510, 8365),
    ('nested/raw_sector_input.dat', 19, 2, 4695, 4180),
    ('top/raw_block_input.raw', 46, 1, 1048574, 8365),
    ('top/raw_block_input.raw', 46, 2, 1052759, 4180),
    ('top/raw_start_input.bin', 47, 1, 0, 4180),
)
CR3_HASHES = {
    8365: '90a7c7d36d7dab3ea82c5f1240e2873c3550e2e7764932dbf1aecc6b4ae43e01',
    4180: 'b47640c8accc235c7cdc9e05bed496c2808ac100ba2daec28c3522c64931381e',
    4152: '73bb670071ef00f8633541f76e6ad083cb7a86e4f784d704b801bd9471d26bdf',
}


def cr3_contract(inputs, blobs):
    from P12HistoricalExtended import exact_offsets
    require_fixture('deep-clean', inputs)
    before, after = {}, {}
    for source, ordinal, sequence, offset, size in CR3_ROWS:
        data = read_blob(blobs, inputs[source]); name = PureWindowsPath(source).name
        stem = f'CR3/{ordinal:08d}_{name}.export.{sequence:06d}'
        for result, length, suffix in ((before, size, '.partial.cr3'), (after, 4152, '.cr3')):
            raw = data[offset:offset + length]
            assert identity(raw) == {'bytes': length, 'sha256': CR3_HASHES[length]}
            result[stem + suffix] = dict(identity(raw), source=source, source_id=name,
                                        offsets=exact_offsets(data, raw), engine='CR3')
    return before, after


def require_old_cr3_truth(case, value, observed, blobs, misses):
    before, _after = cr3_contract(observed['inputs'], blobs)
    sources = {row['source'] for row in before.values()}
    assert {key: row for key, row in value['images'].items() if row['source'] in sources} == before
    expected = []
    for source, count in (('raw_start_input.bin', 1), ('raw_sector_input.dat', 2), ('raw_block_input.raw', 2)):
        expected.append({'source': source, 'engine': 'any', 'bytes': 4152,
                         'sha256': CR3_HASHES[4152], 'offset': None, 'required': count, 'found': 0})
    assert misses == expected
    return {'status': 'PASS_HISTORICAL_CONTRACT', 'disposition': 'R3.1_CR3_BOUNDARY_CORRECTION',
            'actual_known_object_misses': misses, 'source_fix': PROVENANCE['cr3_fix']}


def insert_standard_dht(raw):
    assert len(STANDARD_DHT) == 420 and identity(STANDARD_DHT)['sha256'] == STANDARD_DHT_SHA256
    assert raw.startswith(b'\xff\xd8') and raw.endswith(b'\xff\xd9')
    at, baseline, quantization = 2, 0, 0
    while at + 4 <= len(raw):
        assert raw[at] == 0xff
        marker = raw[at + 1]
        if marker == 0xda:
            assert baseline == 1 and quantization > 0
            return raw[:at] + STANDARD_DHT + raw[at:]
        assert marker not in (0xc4, 0xd8, 0xd9) and not 0xd0 <= marker <= 0xd7
        if 0xc0 <= marker <= 0xcf and marker not in (0xc4, 0xc8, 0xcc):
            assert marker == 0xc0
            baseline += 1
        if marker == 0xdb: quantization += 1
        size = int.from_bytes(raw[at + 2:at + 4], 'big')
        assert size >= 2 and at + 2 + size <= len(raw)
        at += 2 + size
    raise AssertionError('missing baseline SOS')


def dht_contract(case, observed, blobs):
    from P12HistoricalExtended import decode_rgb, exact_offsets
    key = fixture_key(case)
    assert key in ('deep-damaged', 'extended', 'repair')
    inputs = observed['inputs']; require_fixture(key, inputs)
    names = {'missing_dht.jpg'} if key == 'repair' else {
        f'case{number:04d}_no_dht.bin' for number in range(7, 256, 10)}
    sources = [name for name in inputs if PureWindowsPath(name).name in names]
    assert {PureWindowsPath(source).name for source in sources} == names and len(sources) == len(names)
    ordered = sorted(inputs, key=str.casefold)
    parents, outputs, proofs = {}, {}, []
    standalone = case.get('mode') == 'standalone'
    for source in sources:
        data = read_blob(blobs, inputs[source]); name = PureWindowsPath(source).name
        if key == 'repair': raw = data
        else:
            assert data.startswith(b'PREFIX') and data.endswith(b'TAIL')
            raw = data[6:-4]
        corrected = insert_standard_dht(raw)
        decoded = decode_rgb(corrected); assert decoded['status'] == 'DECODED'
        stem = f'{ordered.index(source):08d}_{name}'
        for engine in ((None,) if standalone else ('carver', 'legacy')):
            parent = stem if engine is None else stem + f'.{engine}.export.000001.jpg'
            if engine is not None:
                parents['JPG/' + parent] = dict(identity(raw), source=source, source_id=name,
                    offsets=exact_offsets(data, raw), engine='modern-jpeg' if engine == 'carver' else 'legacy-jpeg')
            output = 'JPG_RECOVERED/' + parent + '.recovered.export.dht.jpg'
            outputs[output] = dict(identity(corrected), source=source, source_id=name, decode=decoded)
            proofs.append({'source': source, 'input': inputs[source],
                           'original_span': identity(raw), 'offsets': exact_offsets(data, raw),
                           'parent': None if engine is None else 'JPG/' + parent,
                           'output': output, 'corrected': identity(corrected),
                           'transformation': 'insert pinned 420-byte standard DHT before baseline SOS'})
    assert len(outputs) == (1 if standalone else 2) * len(names)
    return parents, outputs, proofs


def require_old_x64_repair_truth(case, value, observed, blobs):
    """Prove the old supported outputs directly; do not invent missing files."""
    from P12HistoricalExtended import decode_rgb
    inputs = observed['inputs']; require_fixture('repair', inputs)
    data = {name: read_blob(blobs, entry) for name, entry in inputs.items()}
    assert set(data) == {'valid.jpg', 'missing_eoi.jpg', 'missing_dht.jpg', 'missing_both.jpg'}
    expected = {'images': {}, 'repairs': {}, 'journals': {}, 'video': {}}
    standalone = case['mode'] == 'standalone'; assert case['mode'] in ('on', 'standalone')
    valid_pixels = decode_rgb(data['valid.jpg'])
    assert valid_pixels['status'] == 'DECODED' and valid_pixels['rgb_sha256'] == case['pixel_sha256']
    for index, name in enumerate(sorted(data)):
        raw = data[name]; stem = f'{index:08d}_{name}'
        if not standalone:
            suffix = '.jpg' if raw.endswith(b'\xff\xd9') else '.partial.jpg'
            for engine in (('carver', 'legacy') if name in ('valid.jpg', 'missing_dht.jpg') else ('carver',)):
                path = 'JPG/' + stem + f'.{engine}.export.000001' + suffix
                expected['images'][path] = dict(identity(raw), source=name, source_id=name,
                    offsets=[0], engine='modern-jpeg' if engine == 'carver' else 'legacy-jpeg')
        if name not in ('missing_both.jpg', 'missing_eoi.jpg'): continue
        repaired = raw + b'\xff\xd9'
        method = 'eoi'
        if name == 'missing_both.jpg': repaired = insert_standard_dht(repaired); method = 'dht_eoi'
        decoded = decode_rgb(repaired); assert decoded == valid_pixels
        parent = stem if standalone else stem + '.carver.export.000001.partial.jpg'
        expected['repairs']['JPG_RECOVERED/' + parent + f'.recovered.export.{method}.jpg'] = dict(
            identity(repaired), source=name, source_id=name, decode=decoded)
    assert value == expected, 'historical x64 .6 supported repair output changed'
    _parents, omitted, proofs = dht_contract(case, observed, blobs)
    return {'status': 'PASS_HISTORICAL_CONTRACT', 'disposition': 'PRE_DHT_FIX_X64_1.8.6.6',
            'actual_repaired_count': 2, 'known_omitted_recoveries': omitted,
            'correction_proofs': proofs, 'source_fix': PROVENANCE['dht_fix']}


def compare_historical(case, left, right, observed, blobs, arch, *, cross_architecture=False):
    from P12HistoricalRepair import difference
    expected = {kind: dict(rows) for kind, rows in left.items()}
    dispositions = []
    key = fixture_key(case)
    if key == 'deep-clean' and not cross_architecture:
        before, after = cr3_contract(observed['inputs'], blobs)
        sources = {row['source'] for row in before.values()}
        assert {path: row for path, row in left['images'].items() if row['source'] in sources} == before
        for path, row in before.items(): assert expected['images'].pop(path) == row
        assert not any(path in expected['images'] for path in after)
        expected['images'].update(after)
        dispositions.append({'name': 'R3.1_CR3_BOUNDARY_CORRECTION',
                             'before': before, 'after': after, 'source_fix': PROVENANCE['cr3_fix']})
    if arch == 'x64' and key in ('deep-damaged', 'extended', 'repair'):
        parents, additions, proofs = dht_contract(case, observed, blobs)
        assert all(left['images'].get(path) == row for path, row in parents.items())
        assert not (additions.keys() & left['repairs'].keys()), 'unexpected historical DHT contract'
        expected['repairs'].update(additions)
        dispositions.append({'name': 'PRE_DHT_FIX_X64_1.8.6.6', 'added_recoveries': additions,
                             'correction_proofs': proofs, 'source_fix': PROVENANCE['dht_fix']})
    result = difference(expected, right)
    return dict(result, raw_difference=difference(left, right), documented_dispositions=dispositions)


def standalone_count(role, arch):
    return 2 if role == '1.8.6.6' and arch == 'x64' else 3
