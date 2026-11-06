"""End-to-end PNG and APNG carving, no-overwrite, CRC/IEND repair test.

g++ -std=c++14 -O2 source/PngRecovery.cpp tests/PngRecoveryCli.cpp -o /tmp/png_cli
python3 tests/PngRecoveryRealSmoke.py /tmp/png_cli
Requires Pillow only for creating and independently decoding test pictures.
"""
import pathlib
import subprocess
import sys
import tempfile
import zlib

from PIL import Image


def chunks(data: bytes):
    pos = 8
    while pos + 12 <= len(data):
        size = int.from_bytes(data[pos:pos + 4], "big")
        if pos + 12 + size > len(data):
            break
        yield pos, size, data[pos + 4:pos + 8]
        pos += size + 12


def break_idat_crc(data: bytes):
    damaged = bytearray(data)
    for pos, size, name in chunks(data):
        if name == b"IDAT":
            damaged[pos + 8 + size] ^= 0x40
            return bytes(damaged)
    raise AssertionError("PNG had no IDAT")


def break_fdat_crc(data: bytes):
    damaged = bytearray(data)
    for pos, size, name in chunks(data):
        if name == b"fdAT":
            damaged[pos + 8 + size] ^= 0x20
            return bytes(damaged)
    raise AssertionError("APNG had no fdAT")


def invoke(cli, source, prefix, report, repaired, png=True, apng=True,
           low_stack=False):
    stack_hook = None
    if low_stack and sys.platform != "win32":
        import resource

        def limit_worker_stack():
            # Much smaller than Windows' usual 1 MiB MFC worker stack.
            resource.setrlimit(resource.RLIMIT_STACK, (256 * 1024, 256 * 1024))

        stack_hook = limit_worker_stack
    result = subprocess.run(
        [str(cli), str(source), str(prefix), str(report), str(repaired),
         "1" if png else "0", "1" if apng else "0"],
        check=True, capture_output=True, text=True,
        preexec_fn=stack_hook,
    )
    originals, repairs = [], []
    for line in result.stdout.splitlines():
        words = line.split(" ")
        if words[0] == "original":
            originals.append((pathlib.Path(words[1]), words[2]))
        elif words[0] == "repaired":
            repairs.append((pathlib.Path(words[1]), words[2]))
    return originals, repairs


def main(cli, large=False, low_stack=False):
    with tempfile.TemporaryDirectory(prefix="png_apng_recovery_") as temp:
        root = pathlib.Path(temp)
        static_image = Image.new("RGBA", (19, 17), (120, 45, 230, 255))
        still = root / "clean.png"
        static_image.save(still)
        original = still.read_bytes()

        first = Image.new("RGBA", (13, 11), (255, 0, 0, 255))
        second = Image.new("RGBA", (13, 11), (0, 255, 0, 255))
        animation = root / "animated.png"
        first.save(animation, save_all=True, append_images=[second],
                   duration=[120, 90], loop=0, format="PNG")
        apng = animation.read_bytes()
        assert b"acTL" in apng and b"fcTL" in apng and b"fdAT" in apng

        cases = [
            ("still", original),
            ("apng", apng),
            ("crc", break_idat_crc(original)),
            ("missing_iend", original[:-12]),
            ("apng_missing_iend", apng[:-12]),
        ]
        raw = root / "raw_disk.bin"
        raw.write_bytes(b"volume\0" * 19 +
                        b"\x01\x02\x03".join(data for _, data in cases) +
                        b"\x00\x00\x00\x00")
        output = root / "export"
        restored = root / "repaired"
        output.mkdir()
        restored.mkdir()
        log = root / "per_input.png.txt"
        originals, repairs = invoke(cli, raw, output / "raw", log,
                                    restored / "raw")
        expected_originals = [data for _, data in cases]
        # The surviving four-byte next-chunk prefix at physical EOF is now
        # preserved in raw. A separate complete-prefix + IEND repair remains.
        expected_originals[-1] += b"\0" * 4
        assert len(originals) == 5, originals
        assert len(repairs) == 3, repairs
        assert log.exists() and "Candidates=5" in log.read_text()
        for (path, _), expected in zip(originals, expected_originals):
            assert path.read_bytes() == expected, path
            assert ".export." in path.name, path
        assert "CRC_ERROR" in [status for _, status in originals]
        assert [method for _, method in repairs] == [
            "FIX_CHUNK_CRC", "APPEND_IEND", "APPEND_IEND"
        ]
        for (path, _), reference in zip(repairs, [original, original, apng]):
            with Image.open(path) as image, Image.open(
                    root / ("animated.png" if reference == apng else "clean.png")) as original_image:
                assert image.n_frames == original_image.n_frames
                for frame in range(image.n_frames):
                    image.seek(frame)
                    original_image.seek(frame)
                    assert image.convert("RGBA").tobytes() == original_image.convert("RGBA").tobytes()

        second_pass, _ = invoke(cli, raw, output / "raw", root / "second_report.txt",
                                restored / "repeat")
        assert len(second_pass) == 5
        assert all(a[0] != b[0] for a, b in zip(originals, second_pass))
        assert all(a[0].read_bytes() == b[0].read_bytes()
                   for a, b in zip(originals, second_pass))

        if low_stack and sys.platform != "win32":
            small_stack, _ = invoke(
                cli, raw, output / "low_stack", root / "low_stack_report.txt",
                restored / "low_stack", low_stack=True)
            assert len(small_stack) == len(cases), small_stack
            assert [path.read_bytes() for path, _ in small_stack] == expected_originals
            print("PNG/APNG with 256 KiB worker stack: no stack overflow")

        png_only, _ = invoke(cli, raw, output / "png_only", root / "png_only.txt",
                             restored / "png_only", png=True, apng=False)
        apng_only, _ = invoke(cli, raw, output / "apng_only", root / "apng_only.txt",
                              restored / "apng_only", png=False, apng=True)
        assert len(png_only) == 3, png_only
        assert len(apng_only) == 2, apng_only

        # A bad animated-frame CRC is NOT auto-corrected: WIC cannot verify
        # fdAT decompression, so altering its CRC would conceal damage.
        bad_frame = break_fdat_crc(apng)
        bad_frame_raw = root / "bad_frame.bin"
        bad_frame_raw.write_bytes(b"\x13\x37" + bad_frame)
        bad_frames, unsafe_repairs = invoke(
            cli, bad_frame_raw, output / "bad_frame", root / "bad_frame.txt",
            restored / "bad_frame", png=False, apng=True)
        assert len(bad_frames) == 1 and not unsafe_repairs
        assert bad_frames[0][0].read_bytes() == bad_frame

        # Signature crossing the 1 MiB buffer boundary, with 30k x 30k IHDR.
        huge = bytearray(original)
        huge[16:20] = (30000).to_bytes(4, "big")
        huge[20:24] = (30000).to_bytes(4, "big")
        huge[29:33] = zlib.crc32(huge[12:29]).to_bytes(4, "big")
        boundary = root / "boundary.bin"
        boundary.write_bytes(b"\x00" * (1024 * 1024 - 4) + huge)
        big_exports, _ = invoke(cli, boundary, output / "boundary", root / "boundary.txt",
                                restored / "boundary", png=True, apng=False)
        assert len(big_exports) == 1 and big_exports[0][0].read_bytes() == huge
        assert "size=30000x30000" in (root / "boundary.txt").read_text()
        assert raw.read_bytes() == b"volume\0" * 19 + b"\x01\x02\x03".join(
            data for _, data in cases) + b"\x00\x00\x00\x00"
        print("PNG/APNG: 5 exact originals, 3 repaired, selection and no-overwrite passed")

        if large:
            sparse = root / "sparse_above_4gb.bin"
            with sparse.open("wb") as stream:
                stream.seek((4 << 30) + 256)
                stream.write(original)
            big_offset, _ = invoke(
                cli, sparse, output / "over4gb", root / "over4gb.txt",
                restored / "over4gb", png=True, apng=False)
            assert len(big_offset) == 1
            assert big_offset[0][0].read_bytes() == original
            assert "offset=4294967552" in (root / "over4gb.txt").read_text()
            print("PNG 64-bit offset >4 GiB: extraction and report passed")


if __name__ == "__main__":
    main(sys.argv[1], "--large" in sys.argv[2:],
         "--low-stack" in sys.argv[2:])
