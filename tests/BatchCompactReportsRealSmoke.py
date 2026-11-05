"""Compare all six independent carvers with and without per-input reports.

Pass six compiled portable CLI executables in this order:
PNG WebP TIFF RAW HEIF EXTRA.
"""
import io
import pathlib
import subprocess
import sys
import tempfile

from PIL import Image
from CameraRawRecoveryRealSmoke import tiff_raw
from ExtraImageRecoveryRealSmoke import gif
from HeifAvifRecoveryRealSmoke import heic
from PngRecoveryRealSmoke import break_idat_crc


def image_bytes(name):
    output = io.BytesIO()
    Image.new('RGB', (21, 15), (33, 128, 212)).save(output, format=name)
    return output.getvalue()


def run(exe, source, root, kind, report):
    folder = root / ('logged' if report else 'quiet')
    folder.mkdir()
    (folder / 'fix').mkdir()
    if kind in ('raw', 'heif', 'extra'):
        for name in ('CR2', 'HEIC', 'HEIF', 'AVIF', 'GIF'):
            (folder / name).mkdir(exist_ok=True)
    prefix = str(folder / 'image')
    repair = str(folder / 'fix' / 'image')
    commands = {
        'png': [str(exe), str(source), prefix, report, repair, '1', '0'],
        'webp': [str(exe), str(source), prefix, report, repair],
        'tiff': [str(exe), str(source), prefix, str(folder / 'dng'),
                 report, repair, '1', '0'],
        'raw': [str(exe), str(source), prefix, report, repair, 'CR2'],
        'heif': [str(exe), str(source), prefix, report, repair, 'HEIC'],
        'extra': [str(exe), str(source), prefix, report, repair, 'GIF'],
    }
    process = subprocess.run(commands[kind], capture_output=True, text=True,
                             check=False)
    if process.returncode:
        raise AssertionError(f'{kind}: {process.stderr}')
    originals = []
    for line in process.stdout.splitlines():
        parts = line.split()
        if parts and parts[0] == 'original':
            originals.append(pathlib.Path(parts[1]).read_bytes())
    return folder, originals


def main(executables):
    samples = {
        'png': image_bytes('PNG'),
        'webp': image_bytes('WEBP'),
        'tiff': image_bytes('TIFF'),
        'raw': tiff_raw('CR2'),
        'heif': heic(),
        'extra': gif(),
    }
    with tempfile.TemporaryDirectory(prefix='compact_18647_') as temporary:
        base = pathlib.Path(temporary)
        for kind, exe in zip(samples, executables):
            root = base / kind
            root.mkdir()
            source = root / 'disk.bin'
            source.write_bytes(b'VOLUME\x00' * 7 + samples[kind])
            log = str(root / 'input_report.txt')
            _, logged = run(exe, source, root, kind, log)
            quiet_dir, quiet = run(exe, source, root, kind, '')
            assert logged == quiet == [samples[kind]], kind
            assert pathlib.Path(log).is_file(), kind
            assert not list(quiet_dir.rglob('*.txt')), kind
            assert not list(quiet_dir.rglob('*.csv')), kind
            print(f'{kind.upper()}: same original bytes; no TXT/CSV')

        for kind, exe, damaged, clean in (
            ('png', executables[0], break_idat_crc(samples['png']), samples['png']),
            ('heif', executables[4], heic(bad_last_size=True), heic()),
            ('extra', executables[5], gif()[:-1], gif()),
        ):
            root = base / f'{kind}_repair'
            root.mkdir()
            source = root / 'damaged.bin'
            source.write_bytes(b'BROKEN\x00' * 7 + damaged)
            quiet_dir, originals = run(exe, source, root, kind, '')
            assert originals == [damaged], kind
            repaired = [p.read_bytes() for p in (quiet_dir / 'fix').rglob('*')
                        if p.is_file()]
            assert clean in repaired, (kind, len(repaired))
            assert not list(quiet_dir.rglob('*.txt'))
            print(f'{kind.upper()} Automatic Repair: second verified copy retained')


if __name__ == '__main__':
    if len(sys.argv) != 7:
        raise SystemExit('Usage: python BatchCompactReportsRealSmoke.py PNG WEBP TIFF RAW HEIF EXTRA')
    main(sys.argv[1:])
