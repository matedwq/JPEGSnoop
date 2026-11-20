"""Compare native Batch exports across Windows hosts using identical inputs."""
import argparse
import json
from pathlib import Path

import LegacyBatchPixelParity as jpeg
import WindowsNativeBatchRegression as native


def run(exe, root, reference):
    inputs = root / 'inputs'
    if reference:
        root.mkdir(parents=True)
        jpeg.corpus(inputs)
        mixed = root / 'mixed'
        mixed.mkdir()
        for family, payload in native.fixture_images().items():
            (mixed / f'{family}.bin').write_bytes(
                b'\x97' * ((1 << 20) - 2) + payload + b'GAP' + payload)
        fixtures = Path(__file__).resolve().parent / 'fixtures/video'
        for name in ('avc.mp4', 'hevc.hevc', 'vp9.webm'):
            (mixed / f'{name}.bin').write_bytes((fixtures / name).read_bytes())

    cases = {
        'all-formats': (root / 'mixed', '*', False, 1),
        'jpeg': (inputs, 'JPG', False, 1),
        'jpeg-repair': (inputs, 'JPG', True, 1),
        'jpeg-repair-parallel': (inputs, 'JPG', True, 2),
    }
    result = {}
    for name, (source, formats, repair, workers) in cases.items():
        output, _, status = native.invoke(
            exe, source, root.parent / f'{name}-outputs',
            formats=formats, auto_repair=repair, workers=workers)
        assert 'batch=0 app_before=1 app_after=1 tls_restored=1' in status, status
        rows = sorted((p.relative_to(output).as_posix(), p.stat().st_size,
                       native.digest(p.read_bytes())) for p in native.originals(output))
        assert rows, name
        if repair:
            assert any('RECOVERED/' in row[0] for row in rows), name
        result[name] = rows
        print(f'{name}: {len(rows)} outputs')
    baseline = root / 'expected.json'
    if reference:
        baseline.write_text(json.dumps(result, indent=2), encoding='utf-8')
    else:
        expected = json.loads(baseline.read_text(encoding='utf-8'))
        for name, rows in result.items():
            before = {tuple(row) for row in expected[name]}
            after = set(rows)
            assert rows == sorted(before), (name, 'missing', sorted(before - after)[:10],
                                             'extra', sorted(after - before)[:10])
        print('Native ARM64 Batch matches x64 by path, size and SHA-256.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, required=True)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--reference', action='store_true')
    args = parser.parse_args()
    run(args.exe.resolve(), args.root.resolve(), args.reference)
