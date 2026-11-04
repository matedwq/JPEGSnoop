"""Exercise genuine AVIF pixels through the standalone local libheif decoder.

Requires FFmpeg with libaom-av1 and a local libheif runtime for this Linux test.
On Windows, Setup_Codecs.cmd builds the equivalent libheif HEVC/AV1 DLLs.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def run(codec, original, count=1):
    return subprocess.run([str(codec), str(original), str(count)],
                          capture_output=True, text=True)


def test(executable):
    if not shutil.which("ffmpeg"):
        print("FFmpeg not installed: pixel smoke fixture generation skipped")
        return
    with tempfile.TemporaryDirectory(prefix="heif_builtin_") as name:
        workspace = Path(name)
        image = workspace / "working source.avif"
        completed = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
             "-f", "lavfi", "-i", "testsrc2=s=96x72:d=0.04",
             "-frames:v", "1", "-c:v", "libaom-av1", "-still-picture", "1",
             "-pix_fmt", "yuv420p", "-f", "avif", str(image)],
            capture_output=True, text=True,
        )
        if completed.returncode:
            raise AssertionError(completed.stderr)

        before = image.read_bytes()
        okay = run(executable, image)
        assert okay.returncode == 0, (okay.stdout, okay.stderr)
        assert "status=DECODE_OK backend=LIBHEIF" in okay.stdout, okay.stdout
        assert image.read_bytes() == before  # Checks only; never recompresses.

        concurrent = run(executable, image, 8)
        assert concurrent.returncode == 0, (concurrent.stdout, concurrent.stderr)
        assert concurrent.stdout.count("status=DECODE_OK backend=LIBHEIF") == 8

        broken = workspace / "broken.avif"
        broken.write_bytes(before[:max(24, len(before) // 3)])
        rejected = run(executable, broken)
        assert rejected.returncode != 0 and "status=DECODE_OK" not in rejected.stdout
        assert broken.read_bytes() == before[:max(24, len(before) // 3)]
        print("Built-in libheif: AV1 pixels, 8 concurrent files, damaged data rejection, unchanged originals")


if __name__ == "__main__":
    test(Path(sys.argv[1]).resolve())
