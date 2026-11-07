"""Build original production modules and verify lossless JPEG recovery fixes.

Run: python3 tests/JpegRecoveryRegressionSmoke.py
Needs a GNU C++ compiler and linker with --wrap=fread; no Pillow or network.
Fixtures are genuine JPEGs padded with legal COM segments into 2048B..200MiB.
"""
import argparse
import base64
from collections import Counter
import hashlib
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

MIN_BYTES = 2048
MAX_BYTES = 200 * 1024 * 1024
TINY = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAABAAEDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwC7RRRXunin/9k="
)


def padded_jpeg(size=MIN_BYTES + 256):
    amount = size - len(TINY)
    assert 4 <= amount <= 65537
    comment = b"\xff\xfe" + (amount - 2).to_bytes(2, "big") + b"P" * (amount - 4)
    result = TINY[:2] + comment + TINY[2:]
    assert len(result) == size
    return result


def digests(values):
    return Counter(hashlib.sha256(value).hexdigest() for value in values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--probe-cli", type=Path,
                        help="Use a prebuilt JpegRecoveryRegressionCli instead of invoking g++")
    parser.add_argument("--io-fault-supported", action="store_true",
                        help="The supplied --probe-cli was linked with GNU fread fault injection")
    args = parser.parse_args()
    root = args.source_root.resolve()
    with tempfile.TemporaryDirectory(prefix="jpeg-recovery-regression-") as temporary:
        work = Path(temporary)
        exe = args.probe_cli.resolve() if args.probe_cli else work / "jpeg_regression"
        fault_supported = args.io_fault_supported or not args.probe_cli
        if not args.probe_cli:
            compiler = shlex.split(os.environ.get("CXX", "g++"))
            subprocess.run(compiler + ["-std=c++14", "-O2", "-DJPEG_REGRESSION_WRAP_FREAD",
                str(root / "source/JpegCarver.cpp"), str(root / "source/JpegIntegrity.cpp"),
                str(root / "source/JpegRepair.cpp"), str(root / "source/UnifiedSignatureScanner.cpp"),
                str(root / "tests/JpegRecoveryRegressionCli.cpp"), "-Wl,--wrap=fread", "-o", str(exe)], check=True)

        def command(*args, fault=False, alloc_fault=False):
            env = os.environ.copy()
            env.pop("JPEGSNOOP_REGRESSION_READ_FAULT", None)
            env.pop("JPEGSNOOP_REGRESSION_ALLOC_FAULT", None)
            if fault:
                env["JPEGSNOOP_REGRESSION_READ_FAULT"] = "1"
            if alloc_fault:
                env["JPEGSNOOP_REGRESSION_ALLOC_FAULT"] = "1"
            run = subprocess.run([str(exe), *map(str, args)], capture_output=True,
                                 text=True, timeout=5, check=True, env=env)
            status = dict(field.split("=", 1) for field in run.stdout.splitlines()[0].split())
            paths = [Path(line[5:]) for line in run.stdout.splitlines()[1:] if line.startswith("path=")]
            return status, paths

        def recover(data, name, indexed=False, missing_report=False):
            source = work / (name + ".bin")
            source.write_bytes(data)
            out = work / name
            out.mkdir()
            report = out / "report.txt"
            if missing_report:
                report = out / "missing" / "report.txt"
            result, paths = command("recover", source, out / "image", report,
                                    MIN_BYTES, MAX_BYTES, int(indexed))
            assert result["ok"] == "1", result
            assert source.read_bytes() == data, "Recovery changed its source"
            return result, paths

        platform, _ = command("platform")
        native_wic = platform["native_wic"] == "1"
        full = padded_jpeg()
        truncated = full[:-2]
        tem = full[:2] + b"\xff\x01" + full[2:]
        assert MIN_BYTES <= len(truncated) <= len(tem) <= MAX_BYTES

        boundary = padded_jpeg(MIN_BYTES)
        status, paths = recover(boundary, "exact_minimum")
        assert [p.read_bytes() for p in paths] == [boundary]

        # A final small entropy stream is retained, though the entire JPEG exceeds 2KiB.
        status, paths = recover(truncated, "missing_eoi")
        assert status["partial"] == "1" and status["skipped"] == "0", status
        assert [p.read_bytes() for p in paths] == [truncated]
        source = work / "missing_eoi.bin"
        first, repaired = command("repair", source, work / "fixed", MIN_BYTES, MAX_BYTES)
        assert first["ok"] == "1" and len(repaired) == 1, first
        assert repaired[0].read_bytes() == full, "Repair lost or changed existing bytes"
        second, repaired_again = command("repair", source, work / "fixed", MIN_BYTES, MAX_BYTES)
        assert repaired_again[0] != repaired[0] and repaired_again[0].read_bytes() == full
        assert source.read_bytes() == truncated
        before_alloc_failure = set(work.iterdir())
        allocation, _ = command("repair-alloc-fault", source, work / "allocation_failure",
                                 alloc_fault=True)
        assert allocation["caught_bad_alloc"] == "1", allocation
        assert allocation["injected"] == "1", allocation
        assert 1024 * 1024 <= int(allocation["allocation_bytes"]) <= 1024 * 1024 + 4096, allocation
        assert source.read_bytes() == truncated
        assert set(work.iterdir()) == before_alloc_failure, \
            "Allocation failure leaked a private or published repair file"
        print("Repair allocation fault cleanup passed: requested_bytes=" +
              allocation["allocation_bytes"] + " injected=" + allocation["injected"])
        expected_repair = "REPAIRED" if native_wic else "STRUCTURE_ONLY"
        assert first["status"] == second["status"] == expected_repair, (first, second)
        if native_wic:
            # REPAIRED requires WIC acceptance of the private file without a JPEG extension.
            for result in (first, second):
                assert result["after"] == "DECODE_OK" and result["after_rows"] == "1", result
                assert result["after_decoder"] == "WIC_OK", result
            decoded, _ = command("integrity", repaired[0])
            assert decoded["verdict"] == "DECODE_OK" and decoded["decoder"] == "WIC_OK", decoded
            assert decoded["accepted_rows"] == decoded["decoded_rows"] == "1", decoded
            sta, _ = command("wic-sta-sequence", repaired[0])
            assert sta["init_ok"] == sta["init_fresh"] == sta["ok"] == "1", sta
            assert sta["first"] == sta["again"] == "DECODE_OK", sta
            assert sta["owned_reference"] == "1", \
                "The cached WIC context did not retain its own balanced STA COM reference"

        # Undefined Huffman selectors make pixel decoding impossible without relying on
        # whether WIC tolerates truncated entropy. Marker structure still remains intact.
        impossible = bytearray(full)
        scan = impossible.index(b"\xff\xda")
        impossible[scan + 6] = 0xFF  # DC and AC table 15 are outside JPEG's 0..3 range.
        impossible = bytes(impossible)
        raw_values = [impossible, impossible, impossible[:-2], impossible[:-2]]
        status, raw_paths = recover(b"".join(raw_values), "undecodable_duplicates")
        assert len(raw_paths) == len(set(raw_paths)) == len(raw_values), status
        assert [path.read_bytes() for path in raw_paths] == raw_values
        raw_before = [path.read_bytes() for path in raw_paths]
        inspected, _ = command("integrity", raw_paths[0])
        assert inspected["ok"] == "1" and inspected["complete"] == "1", inspected
        if native_wic:
            assert inspected["verdict"] == "SUSPECT" and inspected["accepted_rows"] == "0", inspected
            assert inspected["decoder"].startswith("WIC_") and \
                inspected["decoder"] not in ("WIC_OK", "WIC_UNAVAILABLE"), inspected
            # Exercise the same thread-local WIC context after a good decode, a failure,
            # and another good decode; neither failure nor cached state may hide an image.
            sequence, _ = command("wic-sequence", repaired[0], raw_paths[0])
            assert sequence["ok"] == "1" and sequence["first"] == sequence["again"] == "DECODE_OK", sequence
            assert sequence["rejected"] == "SUSPECT" and sequence["rejected_rows"] == "0", sequence
            assert sequence["rejected_decoder"].startswith("WIC_") and \
                sequence["rejected_decoder"] not in ("WIC_OK", "WIC_UNAVAILABLE"), sequence

        before_repair = set(work.iterdir())
        doubtful, doubtful_paths = command("repair", raw_paths[-1], work / "undecodable_fixed",
                                           MIN_BYTES, MAX_BYTES)
        assert doubtful["ok"] == "1" and doubtful["after_complete"] == "1", doubtful
        assert len(doubtful_paths) == 1 and doubtful_paths[0].read_bytes() == impossible, doubtful
        assert set(work.iterdir()) - before_repair == {doubtful_paths[0]}, \
            "Repair left a private verification file behind"
        assert [path.read_bytes() for path in raw_paths] == raw_before, \
            "Pixel verification or repair removed or changed raw evidence"
        if native_wic:
            assert doubtful["status"] == "UNVERIFIED" and doubtful["after_rows"] == "0", doubtful
            assert doubtful["after"] == "SUSPECT" and ".unverified." in doubtful_paths[0].name, doubtful
        else:
            assert doubtful["status"] == "STRUCTURE_ONLY", doubtful

        # The report is diagnostic; its failed creation must remain visible without losing exports.
        status, paths = recover(full, "missing_report", missing_report=True)
        assert status["report_warning"] == "1", status
        assert [p.read_bytes() for p in paths] == [full]

        status, paths = recover(tem, "tem")
        assert [p.read_bytes() for p in paths] == [tem]

        # A damaged marker sequence after a credible SOF/SOS remains available as raw evidence.
        dubious = full[:-2] + b"\xff\xdb\x00\x02\x12\xff\xd9"
        bounded_dubious = full[:-2] + b"\xff\xdb\x00\x02"
        status, paths = recover(dubious, "dubious")
        assert status["dubious"] == "1" and len(paths) == 2, status
        assert ".dubious." in paths[0].name and paths[0].read_bytes() == dubious
        assert '.partial.bounded.' in paths[1].name and paths[1].read_bytes() == bounded_dubious

        # Resynchronization keeps the original span through EOI without unrelated trailing bytes.
        status, paths = recover(dubious + b"T" * (2 * 1024 * 1024 + 37), "dubious_trailing")
        assert status["dubious"] == "1" and len(paths) == 2, status
        assert paths[0].read_bytes() == dubious, "Damaged transition swallowed bytes after EOI"
        assert paths[1].read_bytes() == bounded_dubious

        status, paths = recover(dubious, "bounded_missing_report", missing_report=True)
        assert status['report_warning'] == '1'
        assert [p.read_bytes() for p in paths] == [dubious, bounded_dubious]

        # If the damaged transition reaches another SOI, retain both distinct raw spans.
        first_span = dubious[:-2]
        status, paths = recover(first_span + full, "dubious_next_soi")
        assert status["complete"] == "1" and len(paths) == 3, status
        assert [path.read_bytes() for path in paths] == [first_span, bounded_dubious, full], \
            "Damaged transition swallowed the following JPEG or lost its first span"
        assert status["partial"] == "2" and int(status["dubious"]) <= 1, status

        # A frame may defer its height to DNL within the first entropy-coded scan.
        dnl = bytearray(full)
        frame = dnl.index(b"\xff\xc0")
        dnl[frame + 5:frame + 7] = b"\x00\x00"
        dnl = bytes(dnl[:-2]) + b"\xff\xdc\x00\x04\x00\x01" + bytes(dnl[-2:])
        status, paths = recover(dnl, "dnl_height")
        assert status["complete"] == "1" and len(paths) == 1, status
        assert paths[0].read_bytes() == dnl
        inspected, _ = command("integrity", paths[0])
        assert inspected["ok"] == "1" and inspected["complete"] == "1", inspected
        assert inspected["width"] == "1" and inspected["height"] == "1", inspected

        # Three byte-identical instances must remain three instances in both scanners.
        container = b"prefix" + full + b"padding" + full + b"padding" + full
        for indexed in (False, True):
            status, paths = recover(container, "duplicates_" + str(int(indexed)), indexed=indexed)
            assert digests([p.read_bytes() for p in paths]) == digests([full, full, full])
            assert len(paths) == 3 and len(set(paths)) == 3

        # Legal metadata may exceed the former 16384-segment resource cap.
        many_segments = full[:2] + b"\xff\xfe\x00\x02" * 16385 + full[2:]
        assert MIN_BYTES <= len(many_segments) <= MAX_BYTES
        status, paths = recover(many_segments, "many_segments")
        assert [p.read_bytes() for p in paths] == [many_segments], status

        # Control completes; a persistent no-progress read returns IO_ERROR rather than looping.
        long_source = work / "read_failure.jpg"
        long_source.write_bytes(full[:-2] + b"\x00" * 100000 + full[-2:])
        normal, _ = command("integrity", long_source)
        assert normal["ok"] == "1" and normal["complete"] == "1", normal
        if fault_supported:
            failure, _ = command("integrity", long_source, fault=True)
            assert failure["ok"] == "0" and failure["verdict"] == "IO_ERROR", failure
        else:
            print("Read-fault injection skipped: prebuilt probe has no GNU fread wrapper")

    print("JPEG recovery regressions passed: 2KiB..200MiB, exact originals, duplicate instances, "
          "missing EOI, report warning, TEM, dubious raw evidence, transition spans, DNL, marker cap, allocation cleanup" +
          (", persistent read fault" if fault_supported else "") +
          (", native WIC decode and retained unverified repairs" if native_wic else
           "; native WIC checks not run on this platform"))


if __name__ == "__main__":
    main()
