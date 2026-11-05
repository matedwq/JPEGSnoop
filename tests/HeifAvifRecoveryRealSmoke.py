"""Stream-carving regression tests for HEIC/HEIF/AVIF ISO BMFF metadata.

g++ -std=c++14 -O2 source/HeifAvifRecovery.cpp tests/HeifAvifRecoveryCli.cpp -o /tmp/heif_cli
python3 tests/HeifAvifRecoveryRealSmoke.py /tmp/heif_cli --low-stack --large
"""
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile


KINDS = ("HEIC", "HEIF", "AVIF")


def box(name, payload):
    return struct.pack(">I", len(payload) + 8) + name.encode("ascii") + payload


def brand(major, compatible):
    return box("ftyp", major.encode("ascii") + b"\0\0\0\0" +
               b"".join(item.encode("ascii") for item in compatible))


def iloc_absolute(offset, size):
    # Version 0: 4-byte offsets and lengths; 1 item with 1 extent.
    return box("iloc", b"\0\0\0\0\x44\x00" + struct.pack(">H", 1) +
               struct.pack(">HHHII", 1, 0, 1, offset, size))


def iloc_idat(size):
    # Version 1: construction_method=1 => offsets into meta's idat.
    return box("iloc", b"\x01\0\0\0\x44\x00" + struct.pack(">H", 1) +
               struct.pack(">HHHHII", 1, 1, 0, 1, 0, size))


def heic(major="heic", compatible=("mif1", "heic"), bad_last_size=False,
         short_last_size=False, zero_last_size=False):
    media = bytes((i * 7 + 11) % 256 for i in range(511))
    ftyp = brand(major, compatible)
    meta = box("meta", b"\0\0\0\0" + box("hdlr", b"pict" + b"\0" * 8) +
               iloc_absolute(0, len(media)))
    offset = len(ftyp) + len(meta) + 8
    meta = box("meta", b"\0\0\0\0" + box("hdlr", b"pict" + b"\0" * 8) +
               iloc_absolute(offset, len(media)))
    mdat = box("mdat", media)
    if bad_last_size:
        mdat = struct.pack(">I", len(mdat) + 150) + mdat[4:]
    if short_last_size:
        mdat = struct.pack(">I", len(mdat) - 150) + mdat[4:]
    if zero_last_size:
        mdat = b"\0\0\0\0" + mdat[4:]
    return ftyp + meta + mdat


def generic_heif():
    data = bytes((i * 13) % 256 for i in range(260))
    meta = box("meta", b"\0\0\0\0" +
               iloc_idat(len(data)) + box("idat", data))
    return brand("mif1", ("mif1",)) + meta


def sequence():
    # AVIF image sequences may use moov + mdat instead of item meta.
    return (brand("avis", ("avis", "msf1")) +
            box("moov", box("trak", b"a" * 36)) + box("mdat", b"z" * 180))


def invoke(exe, source, root, name, formats=KINDS, low_stack=False):
    directory = root / name
    for kind in KINDS:
        (directory / kind).mkdir(parents=True, exist_ok=True)
    before = None
    if low_stack and sys.platform != "win32":
        import resource

        def limit_stack():
            resource.setrlimit(resource.RLIMIT_STACK, (256 * 1024, 256 * 1024))
        before = limit_stack
    result = subprocess.run(
        [str(exe), str(source), str(directory / "source"),
         str(directory / "input.heif.txt"), str(directory / "HEIC" / "repair"),
         *formats], capture_output=True, text=True, check=False, preexec_fn=before,
    )
    if result.returncode:
        raise AssertionError(f"Carver exit code {result.returncode}:\n{result.stderr}")
    originals, repairs = [], []
    for line in result.stdout.splitlines():
        parts = line.split()
        if parts[0] == "original":
            originals.append((pathlib.Path(parts[1]), parts[2], parts[3], int(parts[4])))
        elif parts[0] == "repaired":
            repairs.append((pathlib.Path(parts[1]), parts[2], parts[3]))
    return originals, repairs


def main(exe, large=False, low_stack=False):
    samples = [
        ("HEIC", heic()),
        ("HEIC", heic("mif1", ("mif1", "heix"))),
        ("HEIF", generic_heif()),
        ("AVIF", heic("avif", ("mif1", "avif"))),
        ("AVIF", sequence()),
    ]
    with tempfile.TemporaryDirectory(prefix="heif_avif_recovery_") as tmp:
        root = pathlib.Path(tmp)
        input_file = root / "disk.bin"
        input_file.write_bytes(b"FSHEAD\0" + b"\xf1\xf2\xf3".join(x for _, x in samples))
        originals, repairs = invoke(exe, input_file, root, "all")
        assert len(originals) == len(samples), originals
        for (path, kind, verdict, _), (expected_kind, data) in zip(originals, samples):
            assert kind == expected_kind and path.read_bytes() == data, (kind, path)
            assert verdict == "CONTAINER_OK" and ".export." in path.name
        assert not repairs
        again, _ = invoke(exe, input_file, root, "all")
        assert all(a[0] != b[0] and a[0].read_bytes() == b[0].read_bytes()
                   for a, b in zip(originals, again))
        selected, _ = invoke(exe, input_file, root, "avif_only", ("AVIF",))
        assert len(selected) == 2 and all(x[1] == "AVIF" for x in selected)

        damaged_input = root / "damaged.bin"
        broken = heic(bad_last_size=True)
        damaged_input.write_bytes(b"\0" * 31 + broken)
        partial, fixed = invoke(exe, damaged_input, root, "damaged")
        assert len(partial) == 1 and partial[0][2] == "BAD_LAST_BOX_SIZE", partial
        assert partial[0][0].read_bytes() == broken
        assert ".partial." in partial[0][0].name
        assert len(fixed) == 1 and fixed[0][1] in (
            "REPAIRED_STRUCTURE_ONLY", "REPAIRED"), fixed
        assert fixed[0][2] == "FIX_FINAL_MDAT_SIZE"
        assert fixed[0][0].read_bytes() == heic()

        short_input = root / "undersized_mdat.bin"
        short_original = heic(short_last_size=True)
        short_input.write_bytes(b"INDEX\0" + short_original)
        short_outputs, short_repaired = invoke(exe, short_input, root, "short_mdat")
        assert len(short_outputs) == 1, short_outputs
        assert short_outputs[0][0].read_bytes() == short_original
        assert short_outputs[0][2] == "BAD_LAST_BOX_SIZE"
        assert len(short_repaired) == 1, short_repaired
        assert short_repaired[0][1] in ("REPAIRED_STRUCTURE_ONLY", "REPAIRED")
        assert short_repaired[0][2] == "EXTEND_FINAL_MDAT_TO_ILOC_EXTENT"
        assert short_repaired[0][0].read_bytes() == heic()

        # A second intact image immediately after the damaged one must not
        # be swallowed into the repaired output or silently deduplicated.
        neighbors = root / "neighboring_images.bin"
        neighbors.write_bytes(b"PREFIX" + short_original + samples[3][1])
        outputs, repairs_next = invoke(exe, neighbors, root, "neighbors")
        assert [x[0].read_bytes() for x in outputs] == [short_original, samples[3][1]]
        assert len(repairs_next) == 1 and repairs_next[0][0].read_bytes() == heic()

        # Box size 0 means EOF, which is unknown inside a disk image.
        # Preserve ALL original bytes including trailing unallocated bytes;
        # additionally bound a copy using the explicit iloc media extent.
        zero_source = root / "open_ended_mdat.bin"
        open_ended = heic(zero_last_size=True) + b"UNALLOCATED-DISK-TAIL"
        zero_source.write_bytes(b"HEAD" + open_ended)
        zero_original, zero_fixed = invoke(exe, zero_source, root, "zero_mdat")
        assert len(zero_original) == 1 and zero_original[0][0].read_bytes() == open_ended
        assert zero_original[0][2] == "BAD_LAST_BOX_SIZE"
        assert len(zero_fixed) == 1, zero_fixed
        assert zero_fixed[0][2] == "BOUND_ZERO_MDAT_TO_ILOC_EXTENT"
        assert zero_fixed[0][0].read_bytes() == heic()

        # An unbounded box with no valid iloc media extent must never be
        # "repaired" by guessing how many bytes belong to the image.
        no_extent = bytearray(heic(zero_last_size=True))
        iloc_tag = no_extent.find(b"iloc")
        assert iloc_tag > 0
        struct.pack_into(">I", no_extent, iloc_tag + 18, 0x7FFFFFF0)
        no_extent_source = root / "invalid_iloc_zero_mdat.bin"
        no_extent_source.write_bytes(bytes(no_extent) + b"DISK TAIL")
        _, no_extent_fix = invoke(exe, no_extent_source, root, "invalid_iloc")
        assert not no_extent_fix
        # A known-good zero-sized image at the source's own EOF needs no
        # normalization; converting it would create a needless duplicate.
        zero_eof = root / "zero_mdat_eof.bin"
        zero_eof.write_bytes(heic(zero_last_size=True))
        _, end_fixed = invoke(exe, zero_eof, root, "zero_eof")
        assert not end_fixed

        false_input = root / "false.bin"
        false_input.write_bytes(b"a" * 17 + brand("mp42", ("isom",)) +
                               brand("avif", ("mif1",)) + b"\0" * 99)
        rejected, _ = invoke(exe, false_input, root, "false")
        assert not rejected

        cross_input = root / "cross.bin"
        cross_input.write_bytes(b"\0" * (1024 * 1024 - 10) + samples[0][1])
        crossed, _ = invoke(exe, cross_input, root, "cross")
        assert len(crossed) == 1 and crossed[0][0].read_bytes() == samples[0][1]

        # Optional actual AV1 image, generated by the installed FFmpeg AVIF muxer.
        if shutil.which("ffmpeg"):
            actual_avif = root / "encoder.avif"
            encoded = subprocess.run(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                 "-f", "lavfi", "-i", "color=c=red:s=64x64:d=0.04",
                 "-frames:v", "1", "-c:v", "libaom-av1", "-still-picture", "1",
                 "-pix_fmt", "yuv420p", "-f", "avif", str(actual_avif)],
                capture_output=True, text=True, check=False,
            )
            if encoded.returncode == 0:
                image_bytes = actual_avif.read_bytes()
                recovered, _ = invoke(exe, actual_avif, root, "real_avif", ("AVIF",))
                assert len(recovered) == 1, recovered
                assert recovered[0][0].read_bytes() == image_bytes
                assert recovered[0][2] == "CONTAINER_OK"
                print("Real FFmpeg-encoded AVIF: byte-exact extraction passed")
                marker = image_bytes.rfind(b"mdat")
                if marker >= 4:
                    mdat_start = marker - 4
                    declared = struct.unpack(">I", image_bytes[mdat_start:marker])[0]
                    if declared >= 32 and mdat_start + declared == len(image_bytes):
                        changed = (image_bytes[:mdat_start] +
                                   struct.pack(">I", declared - 16) +
                                   image_bytes[marker + 0:])
                        altered = root / "real_avif_short_mdat.bin"
                        altered.write_bytes(changed)
                        old, repaired = invoke(exe, altered, root, "real_avif_fixed", ("AVIF",))
                        assert len(old) == 1 and old[0][0].read_bytes() == changed
                        assert len(repaired) == 1, repaired
                        assert repaired[0][0].read_bytes() == image_bytes
                        print("Real AVIF with shortened mdat: byte-exact repaired version passed")

                        open_end = (image_bytes[:mdat_start] + b"\0\0\0\0" +
                                    image_bytes[marker:] + b"DISK TAIL")
                        open_avif_source = root / "real_avif_open_mdat.bin"
                        open_avif_source.write_bytes(open_end)
                        originals_open, repairs_open = invoke(
                            exe, open_avif_source, root, "real_avif_open", ("AVIF",))
                        assert len(originals_open) == 1
                        assert originals_open[0][0].read_bytes() == open_end
                        assert len(repairs_open) == 1, repairs_open
                        assert repairs_open[0][2] == "BOUND_ZERO_MDAT_TO_ILOC_EXTENT"
                        assert repairs_open[0][0].read_bytes() == image_bytes
                        print("Real AVIF with open-ended mdat: bounded repair exact passed")

        if low_stack and sys.platform != "win32":
            small, _ = invoke(exe, input_file, root, "small", low_stack=True)
            assert [x[0].read_bytes() for x in small] == [data for _, data in samples]
            print("HEIF/AVIF 256 KiB worker stack: passed")
        print("HEIC/HEIF/AVIF: 5 exact originals, meta/iloc/idat, AVIF sequence, no overwrite, oversized and undersized mdat repair passed")

        if large:
            sparse = root / "after4GiB.bin"
            with sparse.open("wb") as f:
                f.seek((4 << 30) + 1024)
                f.write(samples[3][1])
            big, _ = invoke(exe, sparse, root, "big", ("AVIF",))
            assert len(big) == 1 and big[0][3] == (4 << 30) + 1024
            assert big[0][0].read_bytes() == samples[3][1]
            print("AVIF at offset > 4 GiB: exact extraction passed")


if __name__ == "__main__":
    main(sys.argv[1], "--large" in sys.argv[2:], "--low-stack" in sys.argv[2:])
