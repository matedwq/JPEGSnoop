"""Repeat GIF/BMP extraction and full WIC verification on one worker thread.

Each duplicate must be independently decoded and exported, with unchanged
bytes even when an image signature crosses the 1-MiB scan boundary.
"""
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image


def main(cli):
    fixtures = {}
    for kind in ("GIF", "BMP"):
        stream = io.BytesIO()
        Image.new("RGB", (7, 9), (25, 80, 177)).save(stream, kind)
        fixtures[kind] = stream.getvalue()

    with tempfile.TemporaryDirectory(prefix="extra_wic_worker_reuse_") as temp:
        root = Path(temp)
        for kind in fixtures:
            (root / kind).mkdir()
        source = root / "ssd_image.bin"
        expected = [("GIF", fixtures["GIF"]), ("BMP", fixtures["BMP"])] * 48
        source.write_bytes(b"\xa7" * ((1 << 20) - 9) +
                           b"\xa7".join(sample for _, sample in expected))

        env = os.environ.copy()
        env["JPEGSNOOP_TEST_VERIFY_EXPORTED_EXTRA"] = "1"
        command = [str(cli), str(source), str(root / "carver"), "",
                   str(root / "repair"), "GIF", "BMP"]
        result = subprocess.run(command, text=True, capture_output=True, env=env)
        assert result.returncode == 0, result.stderr

        originals = [line.split(" ", 4) for line in result.stdout.splitlines()
                     if line.startswith("original ")]
        verified = [line.split(" ", 1)[1] for line in result.stdout.splitlines()
                    if line.startswith("verified ")]
        assert len(originals) == len(verified) == 96, (
            len(originals), len(verified), result.stdout[-2000:])
        expected_status = "DECODE_OK" if sys.platform == "win32" else "CODEC_UNAVAILABLE"
        assert all(value == expected_status for value in verified), verified
        paths = []
        for i, fields in enumerate(originals):
            _, path, kind, *_ = fields
            expected_kind, expected_bytes = expected[i]
            assert kind == expected_kind, (i, kind, expected_kind)
            output = Path(path)
            paths.append(output)
            assert output.read_bytes() == expected_bytes, (i, kind)
        assert len({str(path) for path in paths}) == 96
        print("Extra WIC worker: 96 independent GIF/BMP decodes; 96 byte-exact duplicates")


if __name__ == "__main__":
    main(sys.argv[1])
