"""Compare ONLY original extraction bytes with untouched 1.8.6.4.7 CLIs.

python3 tests/RepairBaselineExactSmoke.py \
    /tmp/raw_18647_cli /tmp/raw_186471_cli \
    /tmp/heif_18647_cli /tmp/heif_186471_cli
"""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from CameraRawRecoveryRealSmoke import (  # noqa: E402
    invoke as raw_invoke, tiff_raw, raf_raw, cr3_raw,
)
from HeifAvifRecoveryRealSmoke import (  # noqa: E402
    invoke as heif_invoke, heic, generic_heif, sequence,
)


def original_bytes(items):
    return [file.read_bytes() for file, *_ in items]


def main(raw_old, raw_new, heif_old, heif_new):
    with tempfile.TemporaryDirectory(prefix="repair_no_regression_") as tmp:
        root = Path(tmp)
        formats = ("NEF", "CR2", "ARW", "RAF", "ORF", "RW2", "PEF", "SRW", "CR3")
        entries = [tiff_raw(kind) for kind in formats if kind not in ("RAF", "CR3")]
        entries.insert(3, raf_raw())
        entries.append(cr3_raw())
        raw_data = root / "original_raw_disk.bin"
        raw_data.write_bytes(b"HEAD" + b"\0\0\0".join(entries))
        raw_samples = [raw_data,
                       root / "truncated_fuji.bin",
                       root / "cycled_cr2.bin"]
        raw_samples[1].write_bytes(raf_raw()[:-31])
        raw_samples[2].write_bytes(tiff_raw("CR2", cyclic_next=True))
        for n, sample in enumerate(raw_samples):
            before, _ = raw_invoke(raw_old, sample, root, f"raw_base_{n}")
            after, _ = raw_invoke(raw_new, sample, root, f"raw_new_{n}")
            assert len(before) == len(after)
            assert original_bytes(before) == original_bytes(after), f"RAW input {n}"

        heif_samples = [root / "original_heif_disk.bin",
                        root / "open_ended_heif.bin"]
        heif_samples[0].write_bytes(b"HEAD" + b"\xaa\xbb\xcc".join(
            [heic(), generic_heif(), heic("avif", ("mif1", "avif")), sequence()]))
        heif_samples[1].write_bytes(heic(zero_last_size=True) + b"DISK TAIL")
        for n, sample in enumerate(heif_samples):
            before, _ = heif_invoke(heif_old, sample, root, f"heif_base_{n}")
            after, _ = heif_invoke(heif_new, sample, root, f"heif_new_{n}")
            assert len(before) == len(after)
            assert original_bytes(before) == original_bytes(after), f"HEIF input {n}"
    print("Reference 1.8.6.4.7: RAW/HEIF original counts and every exported byte match")


if __name__ == "__main__":
    main(*sys.argv[1:])
