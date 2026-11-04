"""Exercise export-size gating in all six non-JPEG carvers.

Pass CLI executables in order: PNG WEBP TIFF RAW HEIF EXTRA.
The production batch passes a byte limit; this portable CLI test uses
JPEGSNOOP_TEST_EXPORT_LIMIT_BYTES to set that same argument.
"""
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image
from CameraRawRecoveryRealSmoke import tiff_raw
from ExtraImageRecoveryRealSmoke import gif
from HeifAvifRecoveryRealSmoke import heic


def image_bytes(fmt):
    out = io.BytesIO()
    Image.new("RGB", (23, 17), (52, 83, 199)).save(out, format=fmt)
    return out.getvalue()


def carve(cli, kind, source, target, limit):
    target.mkdir()
    fix = target / "fix"
    fix.mkdir()
    for directory in ("CR2", "HEIC", "GIF"):
        (target / directory).mkdir()
    prefix = str(target / "image")
    report = str(target / "input_report.txt")
    repair = str(fix / "image")
    commands = {
        "png": [str(cli), str(source), prefix, report, repair, "1", "0"],
        "webp": [str(cli), str(source), prefix, report, repair],
        "tiff": [str(cli), str(source), prefix, str(target / "dng"),
                 report, repair, "1", "0"],
        "raw": [str(cli), str(source), prefix, report, repair, "CR2"],
        "heif": [str(cli), str(source), prefix, report, repair, "HEIC"],
        "extra": [str(cli), str(source), prefix, report, repair, "GIF"],
    }
    env = os.environ.copy()
    env["JPEGSNOOP_TEST_EXPORT_LIMIT_BYTES"] = str(limit)
    result = subprocess.run(commands[kind], capture_output=True,
                            text=True, check=True, env=env)
    originals = [Path(line.split(" ", 2)[1]).read_bytes()
                 for line in result.stdout.splitlines()
                 if line.startswith("original ")]
    reports = (target / "input_report.txt").read_text()
    return originals, reports


def main(paths):
    if len(paths) != 6:
        raise ValueError("Expected PNG WEBP TIFF RAW HEIF EXTRA CLIs")
    samples = {
        "png": image_bytes("PNG"),
        "webp": image_bytes("WEBP"),
        "tiff": image_bytes("TIFF"),
        "raw": tiff_raw("CR2"),
        "heif": heic(),
        "extra": gif(),
    }
    with tempfile.TemporaryDirectory(prefix="all_formats_cap_18652_") as tmp:
        base = Path(tmp)
        for (kind, sample), cli in zip(samples.items(), paths):
            parent = base / kind
            parent.mkdir()
            source = parent / "disk.bin"
            source.write_bytes(b"\x90" * 83 + sample + b"\x88" * 43)
            original, reference = carve(cli, kind, source, parent / "unlimited", 0)
            assert original == [sample], (kind, "no limit", len(original))
            exact, report = carve(cli, kind, source, parent / "exact", len(sample))
            assert exact == [sample], (kind, "exact boundary", len(exact))
            assert report == reference, (kind, "no-limit TXT parity")
            skipped, report = carve(cli, kind, source, parent / "blocked", len(sample)-1)
            assert skipped == [], (kind, "oversize retained", len(skipped))
            assert "SKIPPED_SIZE_LIMIT" in report, (kind, "skip not reported")
            assert "SkippedBySizeLimit=1" in report, (kind, "skip count")
            assert not list((parent / "blocked").rglob("*.export.*")), kind
            print(f"{kind.upper()}: no limit/exact match; oversize skipped before output")


if __name__ == "__main__":
    main(sys.argv[1:])
