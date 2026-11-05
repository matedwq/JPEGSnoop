"""Compare baseline 1.8.6.4.7.1 vs indexed 1.8.6.4.7.2 bytes.

Pass 14 executable paths: for each of JPEG,PNG,WEBP,TIFF,RAW,HEIF,EXTRA,
first the baseline CLI, then the indexed CLI.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

from BatchCompactReportsRealSmoke import image_bytes, run
from CameraRawRecoveryRealSmoke import tiff_raw
from ExtraImageRecoveryRealSmoke import gif
from HeifAvifRecoveryRealSmoke import heic


def jpeg_run(exe, source, parent):
    parent.mkdir()
    result = subprocess.run(
        [str(exe), str(source), str(parent / "photo.export"),
         str(parent / "source_report.txt")],
        capture_output=True, text=True, check=True)
    assert "Complete=" in result.stdout
    return [path.read_bytes() for path in sorted(parent.glob("*.jpg"))]


def main(paths):
    assert len(paths) == 14, "Expected 14 CLI executables"
    formats = ("jpeg", "png", "webp", "tiff", "raw", "heif", "extra")
    samples = (
        image_bytes("JPEG"), image_bytes("PNG"), image_bytes("WEBP"),
        image_bytes("TIFF"), tiff_raw("CR2"), heic(), gif(),
    )
    with tempfile.TemporaryDirectory(prefix="unified_parity_1872_") as tmp:
        root = Path(tmp)
        for i, (kind, sample) in enumerate(zip(formats, samples)):
            source = root / f"{kind}.bin"
            source.write_bytes(b"\x91" * 89 + sample + b"\x97" * 183)
            old = root / f"{kind}_reference"
            new = root / f"{kind}_indexed"
            if kind == "jpeg":
                base = jpeg_run(paths[2 * i], source, old)
                indexed = jpeg_run(paths[2 * i + 1], source, new)
            else:
                old.mkdir()
                new.mkdir()
                old_dir, base = run(paths[2 * i], source, old, kind, "")
                new_dir, indexed = run(paths[2 * i + 1], source, new, kind, "")
                old_fixed = sorted(p.read_bytes() for p in
                                   (old_dir / "fix").rglob("*") if p.is_file())
                new_fixed = sorted(p.read_bytes() for p in
                                   (new_dir / "fix").rglob("*") if p.is_file())
                assert old_fixed == new_fixed, f"{kind}: repaired copy mismatch"
            assert indexed == base == [sample], f"{kind}: export mismatch"
            print(f"{kind.upper()}: baseline and unified exports byte-identical")


if __name__ == "__main__":
    main(sys.argv[1:])
