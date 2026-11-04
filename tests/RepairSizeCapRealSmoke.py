"""Check that automatic repair never writes a copy larger than the cap.

Usage: python RepairSizeCapRealSmoke.py PNG_CLI EXTRA_CLI JPEG_REPAIR_CLI
"""
import io
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image
from AllFormatsExportLimitRealSmoke import carve
from ExtraImageRecoveryRealSmoke import gif


def jpeg_missing_eoi():
    image = Image.new("RGB", (17, 11), (91, 109, 37))
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=88)
    assert output.getvalue().endswith(b"\xff\xd9")
    return output.getvalue()[:-2]


def png_missing_iend():
    image = Image.new("RGB", (17, 11), (91, 109, 37))
    output = io.BytesIO()
    image.save(output, format="PNG")
    assert output.getvalue()[-8:-4] == b"IEND"
    return output.getvalue()[:-12]


def run_module(cli, kind, sample, root):
    root.mkdir()
    source = root / "disk.bin"
    source.write_bytes(b"DATA" * 19 + sample)
    unlimited = root / "unlimited"
    originals, _ = carve(cli, kind, source, unlimited, 0)
    assert originals == [sample], (kind, "original not preserved")
    assert list((unlimited / "fix").rglob("*.export.*")), kind
    limited = root / "limited"
    originals, _ = carve(cli, kind, source, limited, len(sample))
    assert originals == [sample], (kind, "original changed")
    assert not list((limited / "fix").rglob("*.export.*")), kind
    print(kind.upper() + ": original kept; oversize repaired version not created")


def run_jpeg_repair(cli, sample, root):
    root.mkdir()
    src = root / "bad.jpg"
    src.write_bytes(sample)
    unlimited = subprocess.run([str(cli), str(src), str(root / "unlimited")],
                               check=True, capture_output=True, text=True)
    assert "saved=" in unlimited.stdout, unlimited.stdout
    limited = subprocess.run([str(cli), str(src), str(root / "limited"),
                              str(len(sample))],
                             check=True, capture_output=True, text=True)
    assert "status=SKIPPED_SIZE_LIMIT" in limited.stdout, limited.stdout
    assert "saved=" not in limited.stdout, limited.stdout
    assert src.read_bytes() == sample
    print("JPEG REPAIR: candidate larger than cap not written")


def main(png_cli, extra_cli, jpeg_cli):
    with tempfile.TemporaryDirectory(prefix="image_repair_limit_18652_") as tmp:
        root = Path(tmp)
        run_module(png_cli, "png", png_missing_iend(), root / "png")
        run_module(extra_cli, "extra", gif()[:-1], root / "gif")
        run_jpeg_repair(jpeg_cli, jpeg_missing_eoi(), root / "jpeg")


if __name__ == "__main__":
    main(*sys.argv[1:])
