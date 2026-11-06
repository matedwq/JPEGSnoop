"""Compare frozen/new production carver CLIs by input, offset, bytes and count.

The corpus uses 2048 B..200 MiB outputs, independent identical source files,
within-source duplicates and signatures crossing a 1 MiB scan boundary.
This checks useful originals. Parser-specific corrected invalid spans and the
explicit JP2 dedup exception are checked by their separate targeted regressions.
Usage: python NoLossBaselineRegression.py --reference-bin OLD --candidate-bin NEW
"""
import argparse
from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path
import random
import re
import subprocess
import tempfile

from PIL import Image
from HeifAvifRecoveryRealSmoke import box, brand, iloc_absolute

MIN_BYTES = 2048
MAX_BYTES = 200 * 1024 * 1024
FAMILIES = ('jpeg', 'png', 'webp', 'tiff', 'raw', 'heif', 'extra')


def fixture_images():
    random_bytes = random.Random(18659).randbytes(96 * 80 * 3)
    image = Image.frombytes('RGB', (96, 80), random_bytes)
    images = {}
    for family, kind in [('jpeg', 'JPEG'), ('png', 'PNG'), ('webp', 'WEBP'), ('tiff', 'TIFF'), ('extra', 'GIF')]:
        encoded = io.BytesIO()
        options = {'quality': 91} if kind == 'JPEG' else {'lossless': True} if kind == 'WEBP' else {}
        image.save(encoded, kind, **options)
        images[family] = encoded.getvalue()
    # Structurally complete CR3 and HEIF fixtures with >2 KiB media extents;
    # no platform decoder is needed to prove extraction preserves their bytes.
    media = bytes((i * 19 + 3) % 251 for i in range(4096))
    images['raw'] = (box('ftyp', b'crx \0\0\0\x01crx isom') +
                     box('moov', box('free', b'12345678')) + box('mdat', media))
    ftyp = brand('heic', ('mif1', 'heic'))
    meta = box('meta', b'\0\0\0\0' + iloc_absolute(0, len(media)))
    meta = box('meta', b'\0\0\0\0' + iloc_absolute(len(ftyp) + len(meta) + 8, len(media)))
    images['heif'] = ftyp + meta + box('mdat', media)
    assert all(MIN_BYTES <= len(b) <= MAX_BYTES for b in images.values())
    return images


def executable(directory, family):
    path = directory / (family + ('.exe' if os.name == 'nt' else ''))
    if not path.is_file():
        raise AssertionError(f'Missing CLI: {path}')
    return str(path.resolve())


def invoke(directory, family, source, output):
    output.mkdir(parents=True)
    for kind in ('CR3', 'HEIC', 'HEIF', 'AVIF', 'GIF'):
        (output / kind).mkdir()
    prefix = str(output / 'source.export')
    report = output / 'source_report.txt'
    repair = str(output / 'fix.export')
    arguments = {
        'jpeg': [prefix, str(report), str(MAX_BYTES)],
        'png': [prefix, str(report), repair, '1', '0'],
        'webp': [prefix, str(report), repair],
        'tiff': [prefix, str(output / 'dng.export'), str(report), repair, '1', '1'],
        'raw': [prefix, str(report), repair, 'CR3'],
        'heif': [prefix, str(report), repair, 'HEIC', 'HEIF', 'AVIF'],
        'extra': [prefix, str(report), repair, 'GIF'],
    }
    environment = os.environ.copy()
    environment['JPEGSNOOP_TEST_EXPORT_MIN_BYTES'] = str(MIN_BYTES)
    environment['JPEGSNOOP_TEST_EXPORT_LIMIT_BYTES'] = str(MAX_BYTES)
    result = subprocess.run([executable(directory, family), str(source), *arguments[family]],
                            capture_output=True, text=True, check=True, env=environment)
    if family == 'jpeg':
        paths = sorted(output.glob('*.jpg'))
        offsets = [int(x) for x in re.findall(r'^(?:EOI_FOUND_NOT_PIXEL_VERIFIED|TRUNCATED[^ ]*) start=(\d+)', report.read_text(), re.M)]
    else:
        paths = [Path(line.split(' ', 2)[1]) for line in result.stdout.splitlines() if line.startswith('original ')]
        offsets = [int(x) for x in re.findall(r'^(?:PNG|APNG|WEBP|WEBP_ANIM|TIFF|DNG|CR3|HEIC|HEIF|AVIF|GIF) offset=(\d+)', report.read_text(), re.M)]
        # WebP labels static and animated containers differently in old builds.
        if family == 'webp' and len(offsets) != len(paths):
            offsets = [int(x) for x in re.findall(r'^\S+ offset=(\d+)', report.read_text(), re.M)]
    assert len(offsets) == len(paths), (family, offsets, paths, report.read_text())
    source_bytes = source.read_bytes()
    records = []
    for offset, path in zip(offsets, paths):
        payload = path.read_bytes()
        assert payload == source_bytes[offset:offset + len(payload)], (family, 'original bytes changed', offset)
        assert MIN_BYTES <= len(payload) <= MAX_BYTES, (family, 'range changed')
        records.append({'source_id': source.name, 'source_offset': offset,
                        'engine': family, 'variant': 'original',
                        'bytes': len(payload), 'sha256': hashlib.sha256(payload).hexdigest(),
                        'export_path': str(path.relative_to(output)).replace('\\', '/')})
    return records


def record_key(record):
    return tuple(record[field] for field in ('source_id', 'source_offset', 'engine', 'variant', 'bytes', 'sha256'))


def compare_records(before, after, allowances=()):
    """No loss; additions allowed. Exceptions require exact hashes and reasons."""
    reference = Counter(map(record_key, before))
    candidate = Counter(map(record_key, after))
    missing = reference - candidate
    allowed = Counter()
    for entry in allowances:
        assert entry.get('reason', '').strip(), 'Each invalid-span allowance needs a specific reason'
        count = entry.get('count', 1)
        assert isinstance(count, int) and count > 0
        allowed[record_key(entry)] += count
    unresolved = missing - allowed
    assert not unresolved, f'LOST ORIGINALS: {dict(unresolved)}'
    return {'reference_outputs': sum(reference.values()), 'candidate_outputs': sum(candidate.values()),
            'added': sum((candidate - reference).values()),
            'explicitly_allowed_invalid_spans': sum(missing.values()),
            'status': 'PASS'}


def comparator_self_checks():
    a = {'source_id': 'disk A', 'source_offset': 19, 'engine': 'png', 'variant': 'original',
         'bytes': 4096, 'sha256': 'a' * 64}
    b = dict(a, source_id='disk B')
    compare_records([a, b], [a, b, dict(a, source_offset=23)])
    for candidate in ([a, a], [dict(a, sha256='b' * 64), b], [a]):
        try:
            compare_records([a, b], candidate)
        except AssertionError:
            pass
        else:
            raise AssertionError('Comparator accepted lost/corrupted input provenance')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference-bin', type=Path, required=True)
    parser.add_argument('--candidate-bin', type=Path, required=True)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--allowances', type=Path,
                        help='Reviewed JSON list of exact invalid-span records with count/reason; no wildcard rules')
    args = parser.parse_args()
    comparator_self_checks()
    allowances = json.loads(args.allowances.read_text()) if args.allowances else []
    results = []
    manifests = {'reference': [], 'candidate': []}
    with tempfile.TemporaryDirectory(prefix='jpeg_no_loss_baseline_') as temporary:
        root = Path(temporary)
        for family, payload in fixture_images().items():
            samples = [('same_a', b'PREFIX' + payload + b'GAP' + payload + b'TAIL', [6, 9 + len(payload)]),
                       ('same_b', b'PREFIX' + payload + b'TAIL', [6]),
                       ('boundary', b'\x97' * ((1 << 20) - 2) + payload + b'TAIL', [(1 << 20) - 2])]
            for name, content, expected_offsets in samples:
                source = root / (family + '_' + name + '.bin')
                source.write_bytes(content)
                old = invoke(args.reference_bin, family, source, root / (family + '_' + name + '_old'))
                new = invoke(args.candidate_bin, family, source, root / (family + '_' + name + '_new'))
                expected_hash = hashlib.sha256(payload).hexdigest()
                assert Counter((r['source_offset'], r['sha256']) for r in old) == Counter((o, expected_hash) for o in expected_offsets), (family, 'baseline fixture was not recovered completely', old)
                result = compare_records(old, new, allowances)
                result.update(engine=family, source_id=source.name)
                results.append(result)
                manifests['reference'].extend(old)
                manifests['candidate'].extend(new)
                print(f"{family.upper()} {name}: retained {len(old)} originals with exact input/offset/hash provenance")
    final = {'status': 'PASS', 'min_bytes': MIN_BYTES, 'max_bytes': MAX_BYTES,
             'cases': results, 'manifests': manifests,
             'scope': 'portable carver originals; Windows MFC/legacy execution is a separate check',
             'allowances': allowances}
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(final, indent=2))
    print('No-loss baseline comparison: 21 cases, all required source/offset/hash multiplicities retained')


if __name__ == '__main__':
    main()
