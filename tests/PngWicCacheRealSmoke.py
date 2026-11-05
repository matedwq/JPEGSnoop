"""Verify many independent PNGs in one process, exercising the WIC per-thread
factory and scratch-buffer reuse on Windows. All duplicate outputs must remain.
"""
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image


def main(cli):
    encoded = io.BytesIO()
    Image.new("RGBA", (27, 29), (55, 101, 201, 244)).save(encoded, "PNG")
    sample = encoded.getvalue()
    with tempfile.TemporaryDirectory(prefix="png_wic_worker_reuse_") as temp:
        root = Path(temp)
        source = root / "unformatted_disk.bin"
        source.write_bytes(b"\x77" * 113 + (sample + b"\x42" * 17) * 96)
        originals = root / "originals"
        repairs = root / "repairs"
        originals.mkdir()
        repairs.mkdir()
        report = root / "output.txt"
        env = os.environ.copy()
        env["JPEGSNOOP_TEST_VERIFY_EXPORTED_PNG"] = "1"
        run = subprocess.run([str(cli), str(source), str(originals / "export"),
                              str(report), str(repairs / "repair"), "1", "0"],
                             text=True, capture_output=True, check=True, env=env)
        paths = [Path(line.split(" ", 2)[1]) for line in run.stdout.splitlines()
                 if line.startswith("original ")]
        verified = [line for line in run.stdout.splitlines()
                    if line.startswith("verified ")]
        assert len(paths) == len(verified) == 96, (len(paths), len(verified))
        assert len({str(p) for p in paths}) == 96, "Duplicates must not overwrite"
        assert all(p.read_bytes() == sample for p in paths), "Byte-exact copies"
        assert "Complete=96" in report.read_text() or "Complete=96" in run.stdout
        print("PNG worker reuse: 96 verification calls (WIC on Windows), 96 byte-exact exports")


if __name__ == "__main__":
    main(sys.argv[1])
