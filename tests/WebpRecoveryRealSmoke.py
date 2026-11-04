"""Portable lib-free WebP container carving and conservative repair checks.

Build Release-like with libwebp on Linux:
  g++ -std=c++14 -O2 -DWEBP_BUNDLED_CODEC source/WebpRecovery.cpp tests/WebpRecoveryCli.cpp /lib/x86_64-linux-gnu/libwebp.so.7 /lib/x86_64-linux-gnu/libwebpdemux.so.2 -o /tmp/webp_cli
Run:
  python3 tests/WebpRecoveryRealSmoke.py /tmp/webp_cli --low-stack --large --bundled-codec
Pillow's bundled libwebp is used only to make images and independently decode them.
"""
import pathlib
import subprocess
import sys
import tempfile

from PIL import Image, features


def patch_riff_size(data, delta):
    damaged = bytearray(data)
    length = int.from_bytes(damaged[4:8], "little")
    damaged[4:8] = (length + delta).to_bytes(4, "little")
    return bytes(damaged)


def invoke(exe, source, output_prefix, report, repair_prefix, low_stack=False):
    hook = None
    if low_stack and sys.platform != "win32":
        import resource

        def limit_stack():
            resource.setrlimit(resource.RLIMIT_STACK, (256 * 1024, 256 * 1024))

        hook = limit_stack
    result = subprocess.run(
        [str(exe), str(source), str(output_prefix), str(report), str(repair_prefix)],
        check=True, text=True, capture_output=True, preexec_fn=hook,
    )
    originals, repaired = [], []
    for line in result.stdout.splitlines():
        words = line.split(" ")
        if words[0] == "original":
            originals.append((pathlib.Path(words[1]), words[2],
                              tuple(int(n) for n in words[3:6]), words[6]))
        elif words[0] == "repaired":
            repaired.append((pathlib.Path(words[1]), words[2], words[3]))
    return originals, repaired


def main(exe, low_stack=False, large=False, bundled=False):
    assert features.check("webp"), "Pillow needs WebP to make independent tests"
    with tempfile.TemporaryDirectory(prefix="webp_recovery_") as directory:
        root = pathlib.Path(directory)
        out = root / "out"
        out.mkdir()
        still = Image.new("RGBA", (31, 23), (230, 120, 40, 170))
        lossy_file = root / "lossy.webp"
        lossless_file = root / "lossless.webp"
        still.save(lossy_file, format="WEBP", quality=83)
        still.save(lossless_file, format="WEBP", lossless=True)
        lossy = lossy_file.read_bytes()
        lossless = lossless_file.read_bytes()
        assert b"VP8 " in lossy and b"VP8L" in lossless

        anim_file = root / "animation.webp"
        first = Image.new("RGB", (17, 13), (255, 0, 0))
        second = Image.new("RGB", (17, 13), (0, 250, 0))
        first.save(anim_file, save_all=True, append_images=[second],
                   format="WEBP", duration=[100, 200], loop=0)
        animation = anim_file.read_bytes()
        assert b"VP8X" in animation and b"ANIM" in animation and b"ANMF" in animation

        oversized = patch_riff_size(lossless, +64)
        undersized = patch_riff_size(lossy, -4)
        inputs = [lossy, lossless, animation, oversized, undersized]
        raw = root / "disk_image.bin"
        raw.write_bytes(b"filesystem header\x00" + b"\x05\x15\x25".join(inputs))
        originals, repaired = invoke(exe, raw, out / "batch",
                                     root / "webp.txt", out / "restored")
        assert len(originals) == len(inputs), [(p.name, s) for p, s, _ in originals]
        assert len(repaired) == 2, [(p.name, s) for p, s, _ in repaired]
        for (path, status, dims, decode), expected in zip(originals, inputs):
            assert path.read_bytes() == expected
            assert ".export." in path.name
            assert dims[0] == 31 or dims[0] == 17
            assert status in {"STRUCTURE_OK", "RIFF_LENGTH_ERROR"}, status
            if bundled and expected in (lossy, lossless, animation):
                assert decode == "DECODE_OK", (path, decode)
        assert originals[2][2][2] >= 2, originals[2]
        for path, status, method in repaired:
            assert status == ("REPAIRED" if bundled else "REPAIRED_STRUCTURE_ONLY")
            assert method == "FIX_RIFF_LENGTH"
            with Image.open(path) as result:
                result.load()
                assert result.size == (31, 23)

        repeated, _ = invoke(exe, raw, out / "batch", root / "second.txt",
                             out / "restored")
        assert len(repeated) == len(originals)
        assert all(new[0] != old[0] and new[0].read_bytes() == old[0].read_bytes()
                   for new, old in zip(repeated, originals))

        # A damaged compressed payload is retained, not rewritten as a fake fix.
        cut = root / "truncated.bin"
        cut.write_bytes(lossless[:-9])
        partial, repairs = invoke(exe, cut, out / "partial",
                                  root / "partial.txt", out / "partial_fixed")
        assert len(partial) == 1 and not repairs
        assert partial[0][0].read_bytes() == lossless[:-9]
        assert partial[0][1] == "TRUNCATED"

        # The final chunk has its whole payload, but its one-byte RIFF pad
        # is missing. Appending a zero must preserve all existing bytes.
        metadata = b"XMP " + (1).to_bytes(4, "little") + b"x" + b"\0"
        padded = bytearray(lossless + metadata)
        padded[4:8] = (len(padded) - 8).to_bytes(4, "little")
        padcut = root / "missing_pad.bin"
        padcut.write_bytes(bytes(padded[:-1]))
        pad_originals, pad_repairs = invoke(exe, padcut, out / "missing_pad",
                                            root / "missing_pad.txt",
                                            out / "missing_pad_fixed")
        assert len(pad_originals) == 1 and len(pad_repairs) == 1
        assert pad_originals[0][0].read_bytes() == bytes(padded[:-1])
        assert pad_repairs[0][0].read_bytes() == bytes(padded)
        assert pad_repairs[0][2] == "FIX_RIFF_LENGTH+APPEND_PADDING"

        # A signature at a 1 MiB window boundary must not disappear.
        boundary = root / "boundary.bin"
        boundary.write_bytes(b"\x00" * (1024 * 1024 - 5) + lossy)
        crossed, _ = invoke(exe, boundary, out / "crossing",
                            root / "crossing.txt", out / "crossing_fixed")
        assert len(crossed) == 1 and crossed[0][0].read_bytes() == lossy

        if low_stack and sys.platform != "win32":
            small, _ = invoke(exe, raw, out / "small_stack",
                              root / "small_stack.txt", out / "small_fixed",
                              low_stack=True)
            assert [entry[0].read_bytes() for entry in small] == inputs
            print("WebP at 256 KiB worker stack: no overflow")

        print("WebP: 5 exact originals, 2 RIFF size fixes + padding repair, animation/truncation/no-overwrite OK")
        if large:
            sparse = root / "sparse.bin"
            with sparse.open("wb") as f:
                f.seek((4 << 30) + 512)
                f.write(lossless)
            beyond, _ = invoke(exe, sparse, out / "over_4g",
                               root / "over4g.txt", out / "over4g_recovered")
            assert len(beyond) == 1 and beyond[0][0].read_bytes() == lossless
            assert "offset=4294967808" in (root / "over4g.txt").read_text()
            print("WebP after 4 GiB: exact extraction and 64-bit offset OK")


if __name__ == "__main__":
    main(sys.argv[1], "--low-stack" in sys.argv[2:],
         "--large" in sys.argv[2:], "--bundled-codec" in sys.argv[2:])
