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


def jpeg_run(exe, source, parent, expect_empty=False):
    parent.mkdir()
    result = subprocess.run(
        [str(exe), str(source), str(parent / "photo.export"),
         str(parent / "source_report.txt")],
        capture_output=True, text=True, check=False)
    # This diagnostic CLI deliberately uses exit code 1 for *zero* JPEG
    # candidates, unlike Batch where an empty input is a normal success.
    assert result.returncode == (1 if expect_empty else 0), result.stderr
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

        # A disk-recovery Batch contains many unrelated inputs. The completed
        # index must yield the same *zero* exports as exhaustive scanning for
        # every engine, including an input crossing the 1-MiB boundary.
        no_signatures = root / "no_images.bin"
        no_signatures.write_bytes(b"\xa7" * ((1 << 20) + 41))
        for i, kind in enumerate(formats):
            old = root / f"{kind}_empty_reference"
            new = root / f"{kind}_empty_indexed"
            if kind == "jpeg":
                base = jpeg_run(paths[2 * i], no_signatures, old, expect_empty=True)
                indexed = jpeg_run(paths[2 * i + 1], no_signatures, new, expect_empty=True)
            else:
                old.mkdir()
                new.mkdir()
                _, base = run(paths[2 * i], no_signatures, old, kind, "")
                _, indexed = run(paths[2 * i + 1], no_signatures, new, kind, "")
            assert base == indexed == [], f"{kind}: empty-input parity mismatch"
        print("All seven engines: signature-free inputs produce identical empty exports")


if __name__ == "__main__":
    main(sys.argv[1:])
