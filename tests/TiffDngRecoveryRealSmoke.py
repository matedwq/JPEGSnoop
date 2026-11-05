"""End-to-end TIFF, BigTIFF and DNG carving with byte-for-byte verification.

g++ -std=c++14 -O2 source/TiffDngRecovery.cpp tests/TiffDngRecoveryCli.cpp -o /tmp/tiff_cli
python3 tests/TiffDngRecoveryRealSmoke.py /tmp/tiff_cli --low-stack --large
"""
import io
import pathlib
import struct
import subprocess
import sys
import tempfile

from PIL import Image


def make_tiff(*, little=True, big=False, dng=False, bad_next=False):
    order = "<" if little else ">"
    pack = lambda fmt, *values: struct.pack(order + fmt, *values)
    pixels = bytes((i * 17) % 256 for i in range(13 * 11))
    tags = [
        (256, 4, 1, 13),     # ImageWidth
        (257, 4, 1, 11),     # ImageLength
        (258, 3, 1, 8),      # BitsPerSample
        (259, 3, 1, 1),      # Compression=uncompressed
        (262, 3, 1, 1),      # Photometric=min-is-black
        (273, 16 if big else 4, 1, 0),  # StripOffsets
        (277, 3, 1, 1),      # SamplesPerPixel
        (278, 4, 1, 11),     # RowsPerStrip
        (279, 16 if big else 4, 1, len(pixels)),
    ]
    if dng:
        tags.append((50706, 1, 4, bytes((1, 7, 1, 0))))
    tags.sort()
    ifd_start = 16 if big else 8
    pixel_offset = ifd_start + (8 if big else 2) + len(tags) * (20 if big else 12) + (8 if big else 4)
    if big:
        result = bytearray(b"II" if little else b"MM")
        result += pack("HHHQ", 43, 8, 0, ifd_start)
        result += pack("Q", len(tags))
    else:
        result = bytearray(b"II" if little else b"MM")
        result += pack("HIH", 42, ifd_start, len(tags))
    for tag, typ, count, value in tags:
        if tag == 273:
            value = pixel_offset
        result += pack("HH", tag, typ)
        result += pack("Q" if big else "I", count)
        if isinstance(value, bytes):
            result += value + bytes((8 if big else 4) - len(value))
        elif typ == 3:
            result += pack("H", value) + b"\x00" * (6 if big else 2)
        else:
            result += pack("Q" if big else "I", value)
    result += pack("Q" if big else "I", 0xffffff00 if bad_next else 0)
    assert len(result) == pixel_offset
    result += pixels
    return bytes(result)


def invoke(exe, source, tiff_prefix, dng_prefix, report, repaired,
           tiff=True, dng=True, low_stack=False):
    before = None
    if low_stack and sys.platform != "win32":
        import resource

        def limit_stack():
            resource.setrlimit(resource.RLIMIT_STACK, (256 * 1024, 256 * 1024))

        before = limit_stack
    result = subprocess.run(
        [str(exe), str(source), str(tiff_prefix), str(dng_prefix),
         str(report), str(repaired), "1" if tiff else "0", "1" if dng else "0"],
        check=True, text=True, capture_output=True, preexec_fn=before,
    )
    originals, repairs = [], []
    for line in result.stdout.splitlines():
        cols = line.split(" ")
        if cols[0] == "original":
            originals.append((pathlib.Path(cols[1]), cols[2], cols[3]))
        elif cols[0] == "repaired":
            repairs.append((pathlib.Path(cols[1]), cols[2], cols[3]))
    return originals, repairs


def main(exe, low_stack=False, large=False):
    cases = [
        ("little", make_tiff()),
        ("big", make_tiff(little=False)),
        ("bigtiff", make_tiff(big=True)),
        ("dng", make_tiff(dng=True)),
        ("broken_next", make_tiff(bad_next=True)),
    ]
    with tempfile.TemporaryDirectory(prefix="tiff_dng_carve_") as temp:
        root = pathlib.Path(temp)
        out = root / "out"
        out.mkdir()
        raw = root / "disk.bin"
        raw.write_bytes(b"filesystem\0" + b"\xf1\xe2\xd3".join(d for _, d in cases))
        originals, repairs = invoke(exe, raw, out / "tiff", out / "dng",
                                    root / "report.txt", out / "repaired")
        assert len(originals) == 5, originals
        assert len(repairs) == 1, repairs
        for (path, format_name, verdict), (_, expected) in zip(originals, cases):
            assert path.read_bytes() == expected, (path, format_name, verdict)
            assert ".export." in path.name
            assert (format_name == "DNG") == (expected == cases[3][1])
            assert verdict == ("BAD_NEXT_IFD" if expected == cases[4][1] else "STRUCTURE_OK")
        # Windows WIC may independently decode the repaired TIFF, upgrading
        # its verdict from structural verification to full decoded proof.
        assert repairs[0][1] in ("REPAIRED_STRUCTURE_ONLY", "REPAIRED")
        assert repairs[0][2] == "ZERO_DANGLING_NEXT_IFD"
        assert repairs[0][0].read_bytes() == cases[0][1]
        with Image.open(repairs[0][0]) as image:
            image.load()
            assert image.size == (13, 11)

        again, _ = invoke(exe, raw, out / "tiff", out / "dng",
                          root / "repeat.txt", out / "repaired")
        assert len(again) == len(originals)
        assert all(a[0] != b[0] and a[0].read_bytes() == b[0].read_bytes()
                   for a, b in zip(again, originals))
        only_dng, _ = invoke(exe, raw, out / "dng_only_tiff", out / "dng_only",
                             root / "dng_only.txt", out / "dng_repair",
                             tiff=False, dng=True)
        assert len(only_dng) == 1 and only_dng[0][1] == "DNG"
        only_tiff, _ = invoke(exe, raw, out / "tiff_only", out / "tiff_only_dng",
                              root / "tiff_only.txt", out / "tiff_repair",
                              tiff=True, dng=False)
        assert len(only_tiff) == 4 and all(a[1] == "TIFF" for a in only_tiff)

        boundary = root / "boundary.bin"
        boundary.write_bytes(b"\x00" * (1024 * 1024 - 5) + cases[0][1])
        crossed, _ = invoke(exe, boundary, out / "cross", out / "cross_dng",
                            root / "cross.txt", out / "cross_repair")
        assert len(crossed) == 1 and crossed[0][0].read_bytes() == cases[0][1]

        damaged = root / "damaged.bin"
        damaged_tiff = cases[0][1][:-31]
        damaged.write_bytes(b"\xff" * 19 + damaged_tiff)
        partial, partial_repair = invoke(exe, damaged, out / "partial",
                                        out / "partial_dng", root / "partial.txt",
                                        out / "partial_repair")
        assert len(partial) == 1 and partial[0][2] == "STRUCTURE_ERROR", partial
        assert partial[0][0].read_bytes() == damaged_tiff
        assert ".partial." in partial[0][0].name
        assert not partial_repair

        # Real encoder-produced TIFFs, including compression and an IFD chain.
        image = Image.frombytes("L", (13, 11),
                                bytes((i * 17) % 256 for i in range(13 * 11)))
        for compression in ("raw", "tiff_lzw", "tiff_adobe_deflate"):
            buffer = io.BytesIO()
            image.save(buffer, format="TIFF", compression=compression)
            encoded = buffer.getvalue()
            fixture = root / (compression + ".bin")
            fixture.write_bytes(b"\xff\xf0" + encoded)
            real, _ = invoke(exe, fixture, out / compression,
                             out / (compression + "_dng"), root / (compression + ".txt"),
                             out / (compression + "_recovered"))
            assert len(real) == 1, (compression, real)
            with Image.open(real[0][0]) as decoded:
                decoded.load()
                assert decoded.tobytes() == image.tobytes()

        multi_buffer = io.BytesIO()
        image.save(multi_buffer, format="TIFF", save_all=True,
                   append_images=[image.copy()])
        multi_fixture = root / "multipage.bin"
        multi_fixture.write_bytes(b"\x00" * 23 + multi_buffer.getvalue())
        multipage, _ = invoke(exe, multi_fixture, out / "multipage",
                              out / "multipage_dng", root / "multipage.txt",
                              out / "multipage_recovered")
        assert len(multipage) == 1, multipage
        with Image.open(multipage[0][0]) as decoded:
            assert decoded.n_frames == 2

        if low_stack and sys.platform != "win32":
            small, _ = invoke(exe, raw, out / "low_stack", out / "low_stack_dng",
                              root / "low_stack.txt", out / "low_stack_repair", low_stack=True)
            assert [p.read_bytes() for p, _, _ in small] == [d for _, d in cases]
            print("TIFF/DNG 256 KiB stack: no overflow")
        print("TIFF/DNG: 5 exact originals, truncated salvage, LZW/Deflate, multipage IFD, BigTIFF, byte order, DNG, no-overwrite and repair passed")
        if large:
            sparse = root / "sparse.bin"
            with sparse.open("wb") as stream:
                stream.seek((4 << 30) + 8192)
                stream.write(cases[3][1])
            bigger, _ = invoke(exe, sparse, out / "big_offset_tif",
                               out / "big_offset_dng", root / "big_offset.txt",
                               out / "big_offset_repair", tiff=False, dng=True)
            assert len(bigger) == 1 and bigger[0][0].read_bytes() == cases[3][1]
            assert "offset=4294975488" in (root / "big_offset.txt").read_text()
            print("TIFF/DNG after 4 GiB: exact extraction and 64-bit offset passed")


if __name__ == "__main__":
    main(sys.argv[1], "--low-stack" in sys.argv[2:], "--large" in sys.argv[2:])
