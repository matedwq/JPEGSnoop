"""Frozen-b5 byte/metadata/repair parity, exact size proofs and no quotas."""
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

from RawRangeBudgetRegression import write_sparse

MINIMUM = 2048
MAXIMUM = 200 * 1024 * 1024


def sha(data):
    return hashlib.sha256(data).hexdigest()


def box(kind, payload):
    return struct.pack('>I', len(payload) + 8) + kind + payload


def ftyp(major=b'heic', compatible=b'mif1'):
    return box(b'ftyp', major + bytes(4) + compatible)


def container(major=b'heic', compatible=b'mif1', damage=None):
    first = ftyp(major, compatible)
    def locations(offset):
        return box(b'iloc', bytes(4) + b'\x44\0' + struct.pack('>HHHHII', 1, 1, 0, 1, offset, 8192))
    meta = box(b'meta', bytes(4) + locations(0))
    meta = box(b'meta', bytes(4) + locations(len(first) + len(meta) + 8))
    data = box(b'mdat', bytes(8192))
    if damage == 'oversized':
        data = struct.pack('>I', len(data) + 512) + data[4:]
    elif damage == 'short':
        data = struct.pack('>I', len(data) - 128) + data[4:]
    elif damage == 'open':
        data = bytes(4) + data[4:] + b'TAIL' * 64
    return first + meta + data


def zero_extents(items, count, *, version=2):
    header = bytes([version, 0, 0, 0, 0, 0]) + struct.pack('>I' if version == 2 else '>H', items)
    item = (struct.pack('>I', 1) if version == 2 else struct.pack('>H', 1))
    if version:
        item += bytes(2)
    item += struct.pack('>HH', 0, count)
    return ftyp() + box(b'meta', bytes(4) + box(b'iloc', header + item * items)) + box(b'mdat', bytes(8192))


def invoke(exe, source, output, maximum=MAXIMUM, minimum=MINIMUM, indexed=False, callback=1, timeout=120):
    started = time.perf_counter()
    result = subprocess.run([str(exe), str(source), str(output), str(minimum), str(maximum),
                             str(int(indexed)), str(callback)], text=True, capture_output=True,
                            timeout=timeout, check=False)
    assert result.returncode == 0, (result.returncode, result.stderr, result.stdout[-4000:])
    originals, repairs, cuts, observed, stats = [], [], [], {}, None
    for line in result.stdout.splitlines():
        parts = line.split('\t')
        if parts[0] == 'original':
            path = Path(parts[1]); payload = path.read_bytes()
            nums = tuple(map(int, parts[5:]))
            assert len(payload) == nums[1] and len(payload) >= minimum
            assert not maximum or len(payload) <= maximum
            with source.open('rb') as handle:
                handle.seek(nums[0]); assert handle.read(len(payload)) == payload
            originals.append((parts[2], parts[3], parts[4], *nums, sha(payload)))
        elif parts[0] == 'repair':
            path = Path(parts[1]); payload = path.read_bytes()
            repairs.append((parts[2], int(parts[3]), len(payload), sha(payload)))
        elif parts[0] == 'cut':
            values = list(map(int, parts[1:])); assert values[2] and values[1] > values[2], values
            cuts.append(values)
        elif parts[0] == 'observe':
            observed = dict(zip(('calls', 'cuts', 'zero_width', 'reads', 'read_bytes', 'brands'), map(int, parts[1:])))
        elif parts[0] == 'stats':
            stats = list(map(int, parts[1:]))
    assert stats is not None
    assert not list(output.rglob('*.jsonl')) and not (output / 'DIAGNOSTICS').exists()
    return dict(originals=originals, repairs=repairs, cuts=cuts, observed=observed,
                stats=stats, seconds=time.perf_counter() - started)


def equal(old, new):
    assert Counter(old['originals']) == Counter(new['originals']), ('Original/metadata difference', old, new)
    assert Counter(old['repairs']) == Counter(new['repairs']), ('Repair difference', old, new)


def cases():
    result = []
    for major in (b'heic', b'mif1', b'avif', b'avis', b'heif'):
        data = container(major, b'heic' if major == b'heif' else major)
        result += [(major.decode() + '_inclusive', data, len(data)),
                   (major.decode() + '_one_over', data, len(data) - 1)]
    for major, compatible in ((b'xxxx', b'heicmif1avif'), (b'heic', b'mif1avif'),
                              (b'mif1', b'mif1' * 262145 + b'avif'),
                              (b'xxxx', b'hevmhevsheimheis'), (b'msf1', b'miaf')):
        result.append(('brand_' + str(len(result)), container(major, compatible), MAXIMUM))
    for damage in ('oversized', 'short', 'open'):
        result.append(('repair_' + damage, container(damage=damage), MAXIMUM))
    for version in (0, 1, 2):
        result.append(('zero_width_v' + str(version), zero_extents(12, 511, version=version), MAXIMUM))
    idat = ftyp(b'mif1', b'mif1') + box(b'meta', bytes(4) + box(b'idat', bytes(8192)))
    result += [('idat_inclusive', idat, len(idat)), ('idat_one_over', idat, len(idat) - 1)]
    for label, payload in [('opaque_iloc_version', b'\x03' + bytes(5)),
                           ('invalid_widths', bytes(4) + b'\x99\x00' + bytes(2)),
                           ('truncated_item_count', b'\x02' + bytes(5) + bytes.fromhex('ffffffff'))]:
        data = ftyp() + box(b'meta', bytes(4) + box(b'iloc', payload)) + box(b'mdat', bytes(8192))
        result.append((label, data, MAXIMUM))
    result.append(('unlimited', container(), 0))
    # Metadata parsing may fail while the old partial prefix remains eligible.
    first = ftyp(); good_meta = box(b'meta', bytes(4))
    media = box(b'mdat', bytes(8192))
    odd_tail = struct.pack('>I', 0xffffffff) + b'free'
    result.append(('out_of_bounds_box_is_not_span', first + good_meta + media + odd_tail,
                   len(first + good_meta + media)))
    # More than the historical million-box bound, with a retained old prefix.
    many = first + good_meta + media + box(b'free', b'') * 1000001
    result.append(('historical_prefix', many, len(first + good_meta + media) + 999997 * 8 + 1))
    return result


def exercise(candidate, baseline, root):
    reports = []
    for name, payload, maximum in cases():
        source = root / (name + '.bin'); source.write_bytes(payload)
        old = invoke(baseline, source, root / (name + '_old'), maximum) if baseline else None
        current = invoke(candidate, source, root / (name + '_new'), maximum)
        if old: equal(old, current)
        for indexed, callback in ((True, 1), (False, 0), (False, 2)):
            checked = invoke(candidate, source, root / (name + '_mode_' + str(indexed) + '_' + str(callback)),
                             maximum, indexed=indexed, callback=callback)
            equal(current, checked)
        assert sha(source.read_bytes()) == sha(payload)
        reports.append({'case': name, 'status': 'PASS', 'originals': len(current['originals']),
                        'repairs': len(current['repairs']), 'frozen_b5_compared': bool(old)})
        print(name, 'PASS')
    for items in (65537, 65538):
        data = zero_extents(items, 65535)
        source = root / ('billions_' + str(items) + '.bin'); source.write_bytes(data)
        new = invoke(candidate, source, root / ('billions_' + str(items)))
        assert len(new['originals']) == 1 and not new['repairs'], new
        record = new['originals'][0]
        assert record[4] == len(data) and record[-1] == sha(data)
        # originals: format/verdict/major + source/bytes + flags + box/meta/extents.
        assert record[14] == (items * 65535) % (1 << 32), record
        assert new['observed']['zero_width'] == items * 65535, new
        reports.append({'case': 'billions_zero_width_' + str(items), 'status': 'PASS',
                        'extents_mathematically_processed': items * 65535,
                        'old_unsigned_counter': record[14], 'seconds': new['seconds'],
                        'scope': 'exact zero-byte loop equivalence; huge frozen loop deliberately not run'})
    return reports


def large(candidate, root):
    logical = (1 << 32) + (1 << 29)
    giant, meta_at, zero_at = 64 * 1024 * 1024, 128 * 1024 * 1024, 512 * 1024 * 1024
    nested = container()
    avif = container(b'avif', b'avifmif1')
    huge = struct.pack('>I4s4sI', 2 * 1024 * 1024 * 1024 + 16, b'ftyp', b'heic', 0)
    huge_meta = ftyp() + struct.pack('>I4s', 300 * 1024 * 1024, b'meta')
    zero = zero_extents(65538, 65535)
    sentinels = [(giant + 65536, nested), (zero_at, zero), ((1 << 32) + 65536, avif)]
    source = root / 'heif_4_5g.bin'
    spans = [(giant, huge), (meta_at, huge_meta)] + sentinels + [(logical - 1, b'\0')]
    allocated = write_sparse(source, spans)
    new = invoke(candidate, source, root / 'large_new', indexed=True, timeout=180)
    assert Counter((r[3], r[4], r[-1]) for r in new['originals']) == Counter(
        (at, len(data), sha(data)) for at, data in sentinels), new
    assert any(c[0] == giant for c in new['cuts']) and any(c[0] == meta_at for c in new['cuts']), new
    assert new['observed']['zero_width'] == 65538 * 65535, new
    return {'case': '4_5g_nested_and_late_images_after_oversized_ftyp_meta', 'status': 'PASS',
            'logical_bytes': logical, 'allocated_bytes': allocated, 'originals': 3,
            'seconds': new['seconds'], 'scope': 'synthetic sparse input; actual user source unavailable'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--baseline-cli', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='heif_budget_b6_') as tmp:
        root = Path(tmp)
        reports = exercise(args.candidate.resolve(), args.baseline_cli.resolve() if args.baseline_cli else None, root)
        reports.append(large(args.candidate.resolve(), root))
    result = {'status': 'PASS', 'cases': reports, 'frozen_b5_compared': bool(args.baseline_cli)}
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print('HEIF budget/cache/zero-width:', len(reports), 'cases PASS')


if __name__ == '__main__':
    main()
