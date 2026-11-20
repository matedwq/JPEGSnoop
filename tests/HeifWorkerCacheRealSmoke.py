"""Verify byte-exact repeated HEIF/AVIF carving and per-image codec attempts.

The synthetic containers deliberately have no valid compressed image pixels:
both successful codec initialization and decoder failure paths must be safe.
"""

import base64
import os
import pathlib
import subprocess
import sys
import tempfile

from HeifAvifRecoveryRealSmoke import heic


def main(executable):
    heic_data = heic()
    avif_data = heic("avif", ("mif1", "avif"))
    fixtures = [("HEIC", heic_data), ("AVIF", avif_data)] * 48

    with tempfile.TemporaryDirectory(prefix="heif_worker_cache_") as tmp:
        root = pathlib.Path(tmp)
        source = root / "source.bin"
        # Exercise an image straddling the signature-index block boundary.
        source.write_bytes(b"\x7f" * (1024 * 1024 - 10) +
                           b"\x7f".join(data for _, data in fixtures))
        for kind in ("HEIC", "HEIF", "AVIF"):
            (root / kind).mkdir()

        env = os.environ.copy()
        env["JPEGSNOOP_TEST_VERIFY_EXPORTED_HEIF"] = "1"
        command = [str(executable), str(source), str(root / "carved"),
                   str(root / "report.txt"), str(root / "repaired"),
                   "HEIC", "HEIF", "AVIF"]
        run = subprocess.run(command, env=env, capture_output=True,
                             text=True, check=False)
        assert run.returncode == 0, (run.returncode, run.stdout, run.stderr)

        originals = []
        checks = []
        for line in run.stdout.splitlines():
            fields = line.split()
            if not fields:
                continue
            if fields[0] == "original":
                originals.append((pathlib.Path(fields[1]), fields[2], fields[3]))
            elif fields[0] == "verified":
                checks.append((fields[1], fields[2]))
            elif fields[0] == "repaired":
                raise AssertionError("Unexpected repaired copy in intact container")

        assert len(originals) == len(fixtures) == len(checks), (
            len(originals), len(checks), run.stdout[-2500:])
        assert len({path for path, _, _ in originals}) == len(fixtures)
        status_by_kind = {}
        for (path, kind, verdict), (expected_kind, expected_bytes), check in zip(
                originals, fixtures, checks):
            assert kind == expected_kind, (kind, expected_kind)
            assert path.read_bytes() == expected_bytes, path
            assert verdict == "CONTAINER_OK", verdict
            assert ".export." in path.name, path
            assert check[0] in ("DECODE_OK", "DECODE_FAILED",
                                "CODEC_UNAVAILABLE", "DECODE_SKIPPED_SIZE"), check
            # Repeating exactly the same compressed payload must produce the
            # same image-specific result, irrespective of cached worker init.
            if kind in status_by_kind:
                assert check == status_by_kind[kind], (kind, check, status_by_kind[kind])
            status_by_kind[kind] = check

        # A real 32x24 AVIF encoded with Pillow. The Windows ARM64 wheel
        # may not include the encoder, so use the same bytes on every host.
        actual = base64.b64decode(
            b"AAAAIGZ0eXBhdmlmAAAAAGF2aWZtaWYxbWlhZk1BMUIAAADrbWV0YQAAAAAAAAAhaGRscgAA"
            b"AAAAAAAAcGljdAAAAAAAAAAAAAAAAAAAAAAOcGl0bQAAAAAAAQAAAB5pbG9jAAAAAEQAAAEA"
            b"AQAAAAEAAAETAAAAKgAAAChpaW5mAAAAAAABAAAAGmluZmUCAAAAAAEAAGF2MDFDb2xvcgAA"
            b"AABqaXBycAAAAEtpcGNvAAAAFGlzcGUAAAAAAAAAIAAAABgAAAAQcGl4aQAAAAADCAgIAAAA"
            b"DGF2MUOBAAwAAAAAE2NvbHJuY2x4AAEADQAGgAAAABdpcG1hAAAAAAAAAAEAAQQBAoMEAAAA"
            b"Mm1kYXQSAAoJGBE/dogIaDQgMhsUx4eGZQIIIJ5QAAAARdWbC68QOk68MiDhVWw="
        )
        real_source = root / "real_source.bin"
        real_source.write_bytes(b"\x7f".join([actual] * 24))
        real_command = [str(executable), str(real_source),
                        str(root / "real_carved"), str(root / "real_report.txt"),
                        str(root / "real_repaired"), "AVIF"]
        real_run = subprocess.run(real_command, env=env, capture_output=True,
                                  text=True, check=False)
        assert real_run.returncode == 0, real_run.stderr
        real_paths = [pathlib.Path(line.split()[1])
                      for line in real_run.stdout.splitlines()
                      if line.startswith("original ")]
        real_verdicts = [tuple(line.split()[1:])
                         for line in real_run.stdout.splitlines()
                         if line.startswith("verified ")]
        assert len(real_paths) == len(real_verdicts) == 24, real_run.stdout[-1800:]
        assert all(path.read_bytes() == actual for path in real_paths)
        assert len(set(real_verdicts)) == 1, real_verdicts

    print("HEIF/AVIF worker cache stress: 96 byte-identical images verified")


if __name__ == "__main__":
    main(sys.argv[1])
