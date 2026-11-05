"""Real modern JPG carver: _report.txt naming, no overwrite on repeat."""
import pathlib
import subprocess
import sys
import tempfile

from PIL import Image


def main(executable):
    with tempfile.TemporaryDirectory(prefix='jpg_report_18647_') as temporary:
        root = pathlib.Path(temporary)
        (root / 'JPG').mkdir()
        (root / 'LOGS').mkdir()
        image = root / 'source.jpeg'
        Image.new('RGB', (80, 60), (32, 146, 244)).save(image, quality=94)
        original = image.read_bytes()
        wanted = root / 'LOGS' / 'source.jpeg_report.txt'
        for index in range(2):
            result = subprocess.run(
                [str(executable), str(image), str(root / 'JPG' / 'photo.export'),
                 str(wanted)], capture_output=True, text=True, check=False)
            assert result.returncode == 0, result.stderr
            reports = sorted((root / 'LOGS').glob('*.txt'))
            assert len(reports) == index + 1, reports
        other = root / 'LOGS' / 'source.jpeg_report.run000001.txt'
        assert wanted.is_file() and other.is_file()
        for log in (wanted, other):
            assert log.read_bytes().startswith(b'JPEGsnoop Modern 64-bit JPEG recovery')
        assert all(p.read_bytes() == original for p in (root / 'JPG').glob('*.jpg'))
        assert len(list((root / 'JPG').glob('*.jpg'))) == 2
        print('JPG: _report.txt and _report.run000001.txt; originals and logs preserved')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python JpegModernReportNamingSmoke.py /path/to/JpegCarverCli')
    main(sys.argv[1])
