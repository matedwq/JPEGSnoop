"""Verify default/unlimited JPEG carving against golden 1.8.6.5.

Usage: python JpegProductionParitySmoke.py GOLDEN_JPEG_CLI NEW_JPEG_CLI
"""
import io
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image


def sample_jpeg(width, height, quality):
    image = Image.new("RGB", (width, height), (width % 255, height % 255, 61))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality)
    return buffer.getvalue()


def recover(exe, source, output):
    output.mkdir()
    result = subprocess.run(
        [str(exe), str(source), str(output / "output.export"),
         str(output / "input_report.txt")],
        check=True, capture_output=True, text=True)
    return ([p.read_bytes() for p in sorted(output.glob("*.jpg"))],
            (output / "input_report.txt").read_bytes(), result.stdout)


def main(golden, modern):
    with tempfile.TemporaryDirectory(prefix="jpeg_golden_1865_") as temporary:
        root = Path(temporary)
        pictures = [sample_jpeg(5, 7, 95), sample_jpeg(250, 150, 91),
                    sample_jpeg(800, 200, 96)]
        source = root / "input.bin"
        source.write_bytes(b"\x8e" * 83 + pictures[0] + b"\x91" * 101 +
                           pictures[1] + b"\x00\xff\xd8\xff\x42\x43" +
                           b"\x97" * 73 + pictures[2])
        old_bytes, old_report, old_status = recover(golden, source, root / "golden")
        new_bytes, new_report, new_status = recover(modern, source, root / "candidate")
        assert old_bytes == new_bytes == pictures, (old_status, new_status)
        assert old_report == new_report, "Input TXT reports changed with no size cap"
    print("JPEG 1.8.6.5 parity: outputs and original input reports byte-identical")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
