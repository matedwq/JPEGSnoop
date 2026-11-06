"""Large legal BMFF metadata must not hide later image media.

python tests/HeifMetadataRecallRegression.py HEIF_CLI [--indexed-tool HEIF_INDEXED_CLI]
Structural container fixtures, not pixel-decode proof. Every exported file is
inside the unchanged production range of 2048..200 MiB.
"""
import argparse
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile


def box(kind, payload):
    return struct.pack('>I', len(payload) + 8) + kind + payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('heif_cli', type=Path)
    parser.add_argument('--indexed-tool', type=Path)
    args = parser.parse_args()
    ftyp = box(b'ftyp', b'heic\0\0\0\0mif1')
    meta = box(b'meta', b'\0\0\0\0')
    media = box(b'mdat', bytes((i * 7) % 256 for i in range(8192)))
    fixtures = [
        ('brands', box(b'ftyp', b'heic\0\0\0\0' + b'mif1' * 262145) + meta + media, None),
        ('top_boxes', ftyp + box(b'free', b'') * 1000001 + meta + media, None),
        ('meta_boxes', ftyp + box(b'meta', b'\0\0\0\0' + box(b'free', b'') * 1000001) + media, None),
        ('range_fallback', ftyp + meta + media + box(b'free', b'') * 1000001,
         len(ftyp) + len(meta) + len(media) + 999997 * 8 + 1),
    ]
    tools = [('plain', args.heif_cli.resolve())]
    if args.indexed_tool:
        tools.append(('indexed', args.indexed_tool.resolve()))
    env = os.environ.copy()
    env['JPEGSNOOP_TEST_EXPORT_MIN_BYTES'] = '2048'
    env['JPEGSNOOP_TEST_EXPORT_LIMIT_BYTES'] = str(200 * 1024 * 1024)
    baseline = {}
    with tempfile.TemporaryDirectory(prefix='heif_metadata_recall_') as temp:
        root = Path(temp)
        for mode, exe in tools:
            for label, expected, maximum in fixtures:
                folder = root / (mode + '_' + label)
                (folder / 'HEIC').mkdir(parents=True)
                source = folder / 'source.bin'
                source.write_bytes(b'\0' * 17 + expected)
                report = folder / 'report.txt'
                case_env = env.copy()
                if maximum:
                    case_env['JPEGSNOOP_TEST_EXPORT_LIMIT_BYTES'] = str(maximum)
                result = subprocess.run([str(exe), str(source), str(folder / 'origin'),
                    str(report), str(folder / 'repair'), 'HEIC'], text=True,
                    capture_output=True, check=True, env=case_env, timeout=90)
                originals = [Path(line[len('original '):].rsplit(' ', 3)[0]) for line in result.stdout.splitlines()
                             if line.startswith('original ')]
                text = report.read_text()
                assert len(originals) == 1, (mode, label, text[:1500])
                actual = originals[0].read_bytes()
                if maximum:
                    assert actual == expected[:maximum - 1], (mode, label, len(actual), maximum)
                    assert 'EXPORT_RANGE_FALLBACK' in text and '.partial.' in originals[0].name
                else:
                    assert actual == expected, (mode, label, len(actual), len(expected))
                    assert 'verdict=CONTAINER_OK' in text, (mode, label, text[:1500])
                digest = hashlib.sha256(actual).hexdigest()
                if mode == 'plain':
                    baseline[label] = digest
                else:
                    assert baseline[label] == digest, (label, 'index parity')
                print(mode, label, 'PASS', len(actual))
    print('HEIF metadata recall: >1 MiB ftyp and >1 million top/meta boxes retained '
          'without count-based truncation or output-byte changes')


if __name__ == '__main__':
    main()
