"""Conservative shared signature index incl. cross-block and sparse >4 GiB."""
from pathlib import Path
import subprocess
import sys
import tempfile


K = 1024 * 1024


def scan(exe, path):
    result = subprocess.run([str(exe), str(path)], capture_output=True,
                            text=True, check=True)
    hits = {}
    families = {}
    for line in result.stdout.splitlines():
        parts = line.split()
        if parts[0] == "hit":
            hits.setdefault(parts[1], []).append(int(parts[2]))
        elif parts[0] == "family":
            families[parts[1]] = tuple(map(int, parts[2:]))
    return hits, families


def main(executable):
    with tempfile.TemporaryDirectory(prefix="unified_1872_") as temporary:
        root = Path(temporary)
        source = root / "case.bin"
        image = bytearray(b"\xa7" * (4 * K + 95))
        patterns = (
            (0, b"\xff\xd8\xff"),
            (K - 1, b"\x89PNG\r\n\x1a\n"),
            (K + 500, b"RIFF" + bytes(4) + b"WEBP"),
            (2 * K + 110, b"II*\x00"),
            (2 * K + 210, b"FUJIFILMCCD-RAW "),
            (3 * K + 17, bytes(4) + b"ftypavif"),
            (3 * K + 117, b"GIF89a"),
            (4 * K + 3, b"\xff\x4f\xff\x51"),
        )
        for pos, magic in patterns:
            image[pos:pos + len(magic)] = magic
        source.write_bytes(image)
        hits, families = scan(executable, source)
        assert hits == {
            "JPEG": [0], "PNG_APNG": [K - 1], "WEBP": [K + 500],
            "TIFF_DNG": [2 * K + 110],
            "CAMERA_RAW": [2 * K + 110, 2 * K + 210],
            "HEIF_AVIF": [3 * K + 17],
            "EXTRA": [3 * K + 117, 4 * K + 3],
        }, hits
        assert families["EXTRA"] == (2, 2, 0), families
        print("Unified signatures: all seven families and cross-MiB offsets passed")

        # The common recovery case is unrelated filesystem/disk data. A
        # complete index with no hits must safely disable every auxiliary
        # family, including on both sides of a scan-window boundary.
        clean = root / "no_image_signatures.bin"
        clean.write_bytes(b"\xa7" * (2 * K + 13))
        empty_hits, empty_families = scan(executable, clean)
        assert empty_hits == {}, empty_hits
        assert all(summary == (0, 0, 0) for summary in empty_families.values()), empty_families
        print("Unified signatures: signature-free input has no false candidates")

        # Dense false positives must degrade to the original scanner without
        # losing any source block; no unbounded vector growth.
        noisy = root / "saturated.bin"
        noisy.write_bytes(b"BM" * (1_000_000 + 10))
        dense_hits, dense = scan(executable, noisy)
        assert dense["EXTRA"][2] == 1 and dense["EXTRA"][0] == 0, dense
        assert not dense_hits.get("EXTRA")
        print("Unified signatures: dense candidate overflow safely falls back")

        # Source offsets retain full 64-bit coordinates. Sparse creation does
        # not allocate multiple gigabytes of RAM.
        if "--large" in sys.argv[2:]:
            sparse = root / "after4GB.bin"
            offset = (4 << 30) + 13
            with sparse.open("wb") as stream:
                stream.seek(offset)
                stream.write(b"\x89PNG\r\n\x1a\n")
            big, _ = scan(executable, sparse)
            assert big["PNG_APNG"] == [offset]
            print("Unified signatures: PNG at offset > 4 GiB passed")


if __name__ == "__main__":
    main(sys.argv[1])
