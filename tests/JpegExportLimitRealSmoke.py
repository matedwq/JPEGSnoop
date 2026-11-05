"""JPEG: skip oversize exports, preserve complete originals and reports.

Usage: python JpegExportLimitRealSmoke.py /path/to/JpegCarver_cli
"""
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image


def jpeg_bytes(width, height):
    im = Image.new("RGB", (width, height), (42, 100, 205))
    data = io.BytesIO()
    im.save(data, format="JPEG", quality=98)
    return data.getvalue()


def extract(cli, source, directory, limit, minimum=0):
    directory.mkdir()
    args = [str(cli), str(source), str(directory / "export"),
            str(directory / "input_report.txt"), str(limit)]
    env = os.environ.copy()
    env["JPEGSNOOP_TEST_EXPORT_MIN_BYTES"] = str(minimum)
    result = subprocess.run(args, capture_output=True, text=True, check=True, env=env)
    return ([p.read_bytes() for p in sorted(directory.glob("*.jpg"))],
            (directory / "input_report.txt").read_text(), result.stdout)


def main(cli):
    small, big = jpeg_bytes(5, 5), jpeg_bytes(512, 512)
    assert len(big) > len(small) + 1000
    with tempfile.TemporaryDirectory(prefix="jpeg_export_limit_") as temporary:
        root = Path(temporary)
        source = root / "disk.bin"
        source.write_bytes(b"\xF1" * 37 + big + b"\x82" * 94 + small)
        originals, report, stdout = extract(cli, source, root / "unlimited", 0)
        assert originals == [big, small], stdout
        assert "SKIPPED_JPG_SIZE_LIMIT" not in report

        retained, report, stdout = extract(cli, source, root / "limited", len(small))
        assert retained == [small], stdout
        assert "SkippedSize=1" in stdout
        assert "SKIPPED_JPG_SIZE_LIMIT" in report

        empty, report, stdout = extract(cli, source, root / "too_small", len(small)-1)
        assert empty == [], stdout
        assert "SkippedSize=2" in stdout
        assert "SKIPPED_JPG_SIZE_LIMIT" in report

        min_exact, _, _ = extract(cli, source, root / "min_exact", 0, len(small))
        assert min_exact == [big, small]
        min_filtered, report, stdout = extract(cli, source, root / "min_filtered", 0, len(small)+1)
        assert min_filtered == [big], stdout
        assert "SkippedSize=1" in stdout
        assert "SKIPPED_JPG_SIZE_LIMIT" in report

        print("JPG export size: both limits, exact boundaries and original bytes verified")


if __name__ == "__main__":
    main(sys.argv[1])
