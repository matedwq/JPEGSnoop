"""Byte-exact smoke tests of the independent extra-image carver."""
import pathlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile


KINDS = ("GIF", "BMP", "PSD", "PSB", "JP2", "J2K", "JXL")


def box(tag, payload):
    return struct.pack(">I", len(payload) + 8) + tag.encode("ascii") + payload


def gif():
    return (b"GIF89a\x01\x00\x01\x00\x80\x00\x00" + b"\0\0\0\xff\xff\xff" +
            b"\x2c\0\0\0\0\x01\0\x01\0\0" +
            b"\x02\x02\x44\x01\x00\x3b")


def bmp(bad_size=False):
    pixels = b"\x00\x00\xff\x00"
    size = 14 + 40 + len(pixels)
    file_size = size - 2 if bad_size else size
    return (b"BM" + struct.pack("<IHHI", file_size, 0, 0, 54) +
            struct.pack("<IiiHHIIiiII", 40, 1, 1, 1, 24, 0,
                        len(pixels), 0, 0, 0, 0) + pixels)


def psd(version=1, rle=False):
    header = b"8BPS" + struct.pack(">H", version) + b"\0" * 6
    header += struct.pack(">HIIHH", 3, 1, 1, 8, 3)
    sections = struct.pack(">II", 0, 0) + (b"\0" * (8 if version == 2 else 4))
    if rle:
        widths = (struct.pack(">I", 2) if version == 2 else struct.pack(">H", 2)) * 3
        pixels = widths + b"\x00\x10\x00\x20\x00\x30"
    else:
        pixels = b"\x10\x20\x30"
    return header + sections + struct.pack(">H", 1 if rle else 0) + pixels


def j2k():
    # Valid SOC/SIZ/EOC marker structure; no full wavelet pixel payload.
    siz = (struct.pack(">H", 41) + struct.pack(">H", 0) +
           struct.pack(">8I", 64, 64, 0, 0, 64, 64, 0, 0) +
           struct.pack(">H", 1) + b"\x07\x01\x01")
    return b"\xff\x4f\xff\x51" + siz + b"\xff\xd9"


def jp2():
    sig = b"\0\0\0\x0cjP  \r\n\x87\n"
    return sig + box("ftyp", b"jp2 \0\0\0\0jp2 ") + box("jp2h", box("ihdr", b"\0" * 14)) + box("jp2c", j2k())


def jxl_container():
    sig = b"\0\0\0\x0cJXL \r\n\x87\n"
    return sig + box("ftyp", b"jxl \0\0\0\0jxl ") + box("jxlc", b"\xff\x0a" + b"\xab" * 44)


def invoke(exe, source, root, stem, formats=KINDS, low_stack=False):
    folder = root / stem
    for fmt in KINDS:
        (folder / fmt).mkdir(parents=True, exist_ok=True)
    before = None
    if low_stack and sys.platform != "win32":
        import resource

        def small_stack():
            resource.setrlimit(resource.RLIMIT_STACK, (256 * 1024, 256 * 1024))
        before = small_stack
    result = subprocess.run(
        [str(exe), str(source), str(folder / "input"),
         str(folder / "input.extra.txt"), str(folder / "GIF" / "repair"),
         *formats], capture_output=True, text=True, check=False,
        preexec_fn=before,
    )
    if result.returncode:
        raise AssertionError(f"carver exited {result.returncode}: {result.stderr}")
    originals, repairs = [], []
    for line in result.stdout.splitlines():
        parts = line.split()
        if parts[0] == "original":
            originals.append((pathlib.Path(parts[1]), parts[2], parts[3], int(parts[4])))
        elif parts[0] == "repaired":
            repairs.append((pathlib.Path(parts[1]), parts[2], parts[3]))
    return originals, repairs


def main(exe, large=False, low_stack=False):
    samples = [("GIF", gif()), ("BMP", bmp()), ("PSD", psd()),
               ("PSB", psd(2, True)), ("JP2", jp2()),
               ("J2K", j2k()), ("JXL", jxl_container())]
    # JP2 and its J2K codestream remain separate formats. The later raw
    # J2K sample is byte-identical to that embedded codestream and reuses it;
    # all distinct container/codestream bytes must still be preserved.
    expected_outputs = samples[:5] + [("J2K", j2k())] + samples[6:]
    with tempfile.TemporaryDirectory(prefix="extra_image_186466_") as tmp:
        root = pathlib.Path(tmp)
        disk = root / "disk.bin"
        disk.write_bytes(b"HEAD" + b"\xea\x03\x99".join(x[1] for x in samples))
        images, repairs = invoke(exe, disk, root, "all")
        assert len(images) == len(expected_outputs), images
        for actual, (fmt, expected) in zip(images, expected_outputs):
            assert actual[1] == fmt, actual
            assert actual[2] == "CONTAINER_OK", actual
            assert actual[0].read_bytes() == expected, actual
            assert ".export." in actual[0].name
        assert not repairs
        again, _ = invoke(exe, disk, root, "all")
        assert all(a[0] != b[0] and a[0].read_bytes() == b[0].read_bytes()
                   for a, b in zip(images, again))
        selected, _ = invoke(exe, disk, root, "only_psd", ("PSD", "PSB"))
        assert [x[1] for x in selected] == ["PSD", "PSB"]

        noise = root / "random_noise.bin"
        noise.write_bytes(os.urandom(2 * 1024 * 1024) +
                          b"GIF89a" + b"\0" * 50 + b"8BPS" + b"\0" * 50)
        bogus, _ = invoke(exe, noise, root, "noise")
        assert not bogus, bogus

        damaged_gif = root / "missing_trailer.bin"
        damaged_gif.write_bytes(b"SRC!" + gif()[:-1] + b"NEXT FILE")
        damaged, fixed = invoke(exe, damaged_gif, root, "bad_gif", ("GIF",))
        assert len(damaged) == 1 and damaged[0][0].read_bytes() == gif()[:-1]
        assert len(fixed) == 1 and fixed[0][0].read_bytes() == gif()
        assert fixed[0][2] == "APPEND_MISSING_GIF_TRAILER"

        damaged_bmp = root / "wrong_bmp_size.bin"
        damaged_bmp.write_bytes(b"SRC" + bmp(True) + b"ENDING")
        damaged, fixed = invoke(exe, damaged_bmp, root, "bad_bmp", ("BMP",))
        assert len(damaged) == 1 and damaged[0][0].read_bytes() == bmp(True)
        assert len(fixed) == 1 and fixed[0][0].read_bytes() == bmp()
        assert fixed[0][2] == "FIX_BMP_FILESIZE"

        cross = root / "boundary.bin"
        cross.write_bytes(b"a" * (1024 * 1024 - 10) + jp2())
        found, _ = invoke(exe, cross, root, "boundary", ("JP2",))
        assert len(found) == 1 and found[0][0].read_bytes() == jp2()
        if low_stack and sys.platform != "win32":
            small, _ = invoke(exe, disk, root, "small_stack", low_stack=True)
            assert len(small) == len(expected_outputs)
            print("256 KiB worker stack: all seven format families passed")
        if large:
            sparse = root / "after_4gib.bin"
            with sparse.open("wb") as f:
                f.seek((4 << 30) + 1024)
                f.write(jp2())
            far, _ = invoke(exe, sparse, root, "large", ("JP2",))
            assert len(far) == 1 and far[0][3] == (4 << 30) + 1024
            assert far[0][0].read_bytes() == jp2()
            print("JPEG 2000 above 4 GiB: byte-exact extraction passed")

        if shutil.which("ffmpeg"):
            realjxl = root / "photo.jxl"
            encoded = subprocess.run(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                 "-f", "lavfi", "-i", "color=c=blue:s=32x32:d=0.04",
                 "-frames:v", "1", "-c:v", "libjxl", "-f", "image2", str(realjxl)],
                capture_output=True, text=True, check=False,
            )
            if encoded.returncode == 0:
                raw = realjxl.read_bytes()
                found, _ = invoke(exe, realjxl, root, "actual_jxl", ("JXL",))
                assert len(found) == 1 and found[0][0].read_bytes() == raw
                print("Real FFmpeg-encoded JPEG XL: byte-exact standalone extraction")
                if raw.startswith(b"\xff\x0a"):
                    boxed = (b"\0\0\0\x0cJXL \r\n\x87\n" +
                             box("ftyp", b"jxl \0\0\0\0jxl ") +
                             box("jxlc", raw))
                    image = root / "wrapped_real_jxl.bin"
                    image.write_bytes(b"SOURCEMARK" + boxed)
                    found, _ = invoke(exe, image, root, "wrapped_jxl", ("JXL",))
                    assert len(found) == 1 and found[0][0].read_bytes() == boxed
                    print("Real JPEG XL codestream in an embedded JXL container: exact extraction")
        if shutil.which("convert"):
            for fmt in ("GIF", "BMP", "PSD", "JP2", "J2K"):
                image = root / ("real_" + fmt.lower() + "." + fmt.lower())
                encoded = subprocess.run(
                    ["convert", "-size", "12x12", "xc:#2479ab", str(image)],
                    capture_output=True, text=True, check=False,
                )
                if encoded.returncode == 0:
                    original = image.read_bytes()
                    found, _ = invoke(exe, image, root, "actual_" + fmt.lower(), (fmt,))
                    assert len(found) == 1 and found[0][0].read_bytes() == original, (
                        fmt, found)
                    print("Real ImageMagick", fmt, "byte-exact extraction passed")
        print("GIF/BMP/PSD/PSB/JP2/J2K/JXL: 7 unique exports (exact repeated J2K reused), exact bytes, repairs and no-overwrite passed")


if __name__ == "__main__":
    main(sys.argv[1], "--large" in sys.argv[2:], "--low-stack" in sys.argv[2:])
