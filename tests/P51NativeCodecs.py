#!/usr/bin/env python3
"""Standalone P5.1 codec archive and qualification; never builds the product.

Windows: run from an x64 or ARM64 MSVC developer environment, --arch explicitly.
Linux: GCC C++20, ar. Optional sanitizers are test-only. No downloaded SDK/runtime.
The vendored native tests retain their exact upstream bytes and expectations.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import difflib
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

import NativeCodecRevision as codec_revision

PIN = "a7a1686ba4ae2ded83943b6e7d5843cebe4f386cd328723a7e88f4b6e6199437"
ROOT = Path(__file__).resolve().parents[1]
CODECS = ROOT / "source/native_codecs"
CASES = {
    "bmp", "png", "apng", "apng-poster", "gif", "jpeg-baseline", "jpeg-progressive",
    "tiff-II", "tiff-MM", "bigtiff-II", "bigtiff-MM", "webp-static", "webp-animated",
    "structure-only", "tiff-two-pages", "tiff-subifd", "tiff-cycle", "tiff-codec-deferred",
    "gif-plain-text", "gif-second-frame-entropy", "png-crc", "bmp-indexed-deferred",
    "jpeg-lossless-deferred", "jpeg-mpf-graph", "jpeg-trailing-bytes", "webp-truncated-riff",
    "heic-deferred", "avif-deferred", "unknown", "input-limit", "raster-limit", "frame-limit",
    "retained-limit", "composite-work-limit", "static-work-limit", "invalid-cap-expansion",
}
EXPECTED = {}
for _status, _reason, _names in (
    ("FULL_DECODE", "NONE", "bmp png apng apng-poster gif jpeg-baseline jpeg-progressive tiff-II tiff-MM bigtiff-II bigtiff-MM webp-static webp-animated"),
    ("STRUCTURE_ONLY", "STRUCTURE_REQUESTED", "structure-only"),
    ("STRUCTURE_ONLY", "PARTIAL_IMAGE_COVERAGE", "tiff-two-pages tiff-subifd jpeg-mpf-graph jpeg-trailing-bytes"),
    ("DECODE_FAILED", "MALFORMED_STRUCTURE", "tiff-cycle png-crc webp-truncated-riff"),
    ("CODEC_UNAVAILABLE", "UNSUPPORTED_VARIANT", "tiff-codec-deferred gif-plain-text bmp-indexed-deferred jpeg-lossless-deferred"),
    ("CODEC_UNAVAILABLE", "UPSTREAM_REJECTION_UNCLASSIFIED", "gif-second-frame-entropy"),
    ("CODEC_UNAVAILABLE", "DEFERRED_CODEC", "heic-deferred avif-deferred"),
    ("CODEC_UNAVAILABLE", "UNKNOWN_FORMAT", "unknown"),
    ("CODEC_UNAVAILABLE", "LIMIT_EXCEEDED", "input-limit raster-limit frame-limit retained-limit composite-work-limit static-work-limit"),
    ("CODEC_UNAVAILABLE", "INVALID_REQUEST", "invalid-cap-expansion"),
):
    EXPECTED.update({name: (_status, _reason) for name in _names.split()})
assert EXPECTED.keys() == CASES


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_provenance(current_codec_revision: bool = False) -> dict:
    assert type(current_codec_revision) is bool
    if current_codec_revision:
        codec_revision.current(ROOT)
    else:
        assert sha((CODECS / "PROVENANCE.json").read_bytes()) == \
            "2151c3578086e47ee44d4873a8a1bd579ef55c70061f0172c1b9b02dd690eb59", \
            "current codec provenance requires explicit admission"
    manifest = json.loads((CODECS / "PROVENANCE.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == 1 and manifest["upstream_commit"] == PIN
    assert manifest["upstream_git_object_format"] == "sha256"
    rows = manifest["files"]
    assert len(rows) == 88 and len({r["destination"] for r in rows}) == 88
    assert len(manifest["production_cpp"]) == 27 and len(manifest["upstream_tests"]) == 34
    patches = []
    current_patches = []
    selected = set()
    for row in rows:
        destination = ROOT / row["destination"]
        assert destination.is_relative_to(ROOT) and ".." not in Path(row["destination"]).parts
        data = destination.read_bytes()
        assert sha(data) == row["local_sha256"], row["destination"]
        original = (ROOT / row["original_snapshot"]).read_bytes() if row["patch"] else data
        assert len(original) == row["upstream_bytes"] and sha(original) == row["upstream_sha256"]
        assert sha(b"blob " + str(len(original)).encode("ascii") + b"\0" + original) == row["upstream_git_blob_sha256"]
        if row["patch"]:
            if row["destination"] in codec_revision.LOCAL_PATCHES:
                original_path, patch_path = codec_revision.LOCAL_PATCHES[row["destination"]]
                assert current_codec_revision and row["patch"] == patch_path
                assert row["original_snapshot"] == original_path
                current_patches.append((destination.name, original, data, patch_path))
            else:
                assert destination.name in {"build_architecture.hpp", "jpeg_idct.cpp"}
                patches.append((destination.name, original, data))
        if row["role"] == "codec-source":
            selected.add(destination.name)
            assert not re.search(rb"#\s*include\s*[<\"](?:windows\.h|atl|afx|wincodec)", data, re.I)
    assert len(selected) == 51 and len(patches) == 2
    assert len(current_patches) == 15 * int(current_codec_revision)
    actual = {p.name for p in (CODECS / "upstream").iterdir() if p.is_file()}
    assert actual == selected
    # Exact dependency closure: every local include is in the selected set.
    for name in selected:
        for include in re.findall(r'^#include "([^"]+)"', (CODECS / "upstream" / name).read_text(encoding="utf-8"), re.M):
            assert include in selected, (name, include)
    expected_patch = "".join("".join(difflib.unified_diff(
        before.decode("utf-8").splitlines(True), after.decode("utf-8").splitlines(True),
        fromfile="a/upstream/" + name, tofile="b/upstream/" + name))
        for name, before, after in sorted(patches))
    assert (CODECS / "patches/arm64-portability.patch").read_text(encoding="utf-8") == expected_patch
    for name, before, after, patch_path in current_patches:
        expected_current_patch = "".join(difflib.unified_diff(
            before.decode("utf-8").splitlines(True), after.decode("utf-8").splitlines(True),
            fromfile="a/upstream/" + name, tofile="b/upstream/" + name)).encode("utf-8")
        assert (ROOT / patch_path).read_bytes() == expected_current_patch
    return manifest


def verify_adapter(report: dict) -> None:
    assert report["status"] == "PASS" and report["prefix_rejections"] == 1770
    rows = report["cases"]
    assert len(rows) == len(CASES) and {r["name"] for r in rows} == CASES
    for row in rows:
        r = row["result"]
        assert (r["status"], r["reason"]) == EXPECTED[row["name"]]
        if r["status"] == "FULL_DECODE":
            assert r["reason"] == "NONE" and r["decode_attempted"] and r["frame_count_known"]
            assert r["expected_frames"] == r["decoded_frames"] == r["composited_frames"] > 0
            assert not r["untraversed_image_graph"] and not r["unexamined_trailing_bytes"]
            assert not r["poster_present"] or r["poster_decoded"]
        if r["reason"] in {"LIMIT_EXCEEDED", "UNSUPPORTED_VARIANT", "DEFERRED_CODEC", "UPSTREAM_REJECTION_UNCLASSIFIED"}:
            assert r["status"] == "CODEC_UNAVAILABLE"
        if r["status"] == "DECODE_FAILED":
            assert r["reason"] == "MALFORMED_STRUCTURE"
    lookup = {r["name"]: r["result"] for r in rows}
    assert lookup["tiff-two-pages"]["decoded_frames"] == 1 and lookup["tiff-two-pages"]["expected_frames"] == 2
    assert lookup["tiff-two-pages"]["status"] == "STRUCTURE_ONLY"
    assert lookup["gif-second-frame-entropy"]["decode_attempted"]
    assert lookup["gif-second-frame-entropy"]["status"] == "CODEC_UNAVAILABLE"


def verify(report: dict, current_codec_revision: bool = False) -> None:
    assert report["schema"] == 1 and report["status"] == codec_revision.status("PASS_FOUNDATION", current_codec_revision)
    codec_revision.verify_report(ROOT, report, current_codec_revision)
    assert report["upstream_commit"] == PIN
    assert report["product_integration"] is False and report["product_files_changed"] is False
    assert report["source_files"] == 51 and report["patched_upstream_files"] == 2 + 15 * int(current_codec_revision)
    if current_codec_revision:
        assert report["historical_portability_patched_files"] == 2
        assert report["current_local_png_patched_files"] == 2
        assert report["current_local_deflate_patched_files"] == 1
        assert report["current_local_gif_patched_files"] == 2
        assert report["current_local_apng_patched_files"] == 2
        assert report["current_local_jpeg_patched_files"] == 2
        assert report["current_local_webp_patched_files"] == 6
    assert len(report["upstream_tests"]) == 34 and all(row["exit"] == 0 for row in report["upstream_tests"])
    assert len({row["test"] for row in report["upstream_tests"]}) == 34
    assert report["archive"]["bytes"] > 0 and len(report["archive"]["sha256"]) == 64
    verify_adapter(report["adapter"])
    if current_codec_revision:
        late, = (row["result"] for row in report["adapter"]["cases"] if row["name"] == "gif-second-frame-entropy")
        assert late["expected_frames"] == 2 and late["decoded_frames"] == late["composited_frames"] == 1
        assert late["decoded_pixel_bytes"] == late["composited_pixel_bytes"] == 4
        assert late["rectangle_digest"] == late["canvas_digest"] == 9092527141525817723


def run(out: Path, arch: str, scalar: bool = False, sanitize: bool = False, jobs: int = 4,
        current_codec_revision: bool = False) -> dict:
    manifest = verify_provenance(current_codec_revision)
    revision_before = codec_revision.current(ROOT) if current_codec_revision else None
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "source"], cwd=ROOT).decode("utf-8").split("\0")
    product_paths = [p for p in tracked if p and not p.startswith("source/native_codecs/")]
    product_before = {p: sha((ROOT / p).read_bytes()) for p in product_paths}
    out = out.resolve()
    assert not out.exists(), "fresh output directory required"
    assert out != ROOT and not ROOT.is_relative_to(out)
    assert not out.is_relative_to(ROOT / "source") and not out.is_relative_to(ROOT / "tests")
    assert 1 <= jobs <= 16
    out.mkdir(parents=True)
    objdir = out / "obj"; objdir.mkdir()
    bindir = out / "bin"; bindir.mkdir()
    logs = out / "logs"; logs.mkdir()
    windows = os.name == "nt"
    assert arch in {"x64", "ARM64"}
    if windows:
        target = os.environ.get("VSCMD_ARG_TGT_ARCH", "").lower()
        if target == "amd64": target = "x64"
        assert target == arch.lower(), ("MSVC developer target must match --arch", target, arch)
        assert not sanitize, "use portable sanitizer run; Windows native qualification is separate"
    else:
        host = platform.machine().lower()
        assert (arch == "x64" and host in {"x86_64", "amd64"}) or (arch == "ARM64" and host in {"aarch64", "arm64"})
    use_avx = arch == "x64" and not scalar
    compiler = shutil.which("cl" if windows else "g++")
    librarian = shutil.which("lib" if windows else "ar")
    assert compiler and librarian, "compiler and static librarian required"
    version = subprocess.run([compiler] if windows else [compiler, "--version"], text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30).stdout
    (out / "compiler.txt").write_text(version, encoding="utf-8")
    includes = [CODECS / "upstream", ROOT / "tests/P51Upstream"]
    if windows:
        common = ["/nologo", "/std:c++20", "/O2", "/EHsc", "/MT", "/W4", "/utf-8", "/fp:strict"]
        common += ["/I" + str(p) for p in includes]
    else:
        common = ["-std=c++20", "-O2", "-ffp-contract=off", "-Wall", "-Wextra", "-Wpedantic"]
        common += ["-I" + str(p) for p in includes]
        if sanitize: common += ["-fsanitize=undefined", "-fno-sanitize-recover=all", "-fno-omit-frame-pointer"]
    if not use_avx: common += ["/DCPV_JPEG_FORCE_SCALAR=1" if windows else "-DCPV_JPEG_FORCE_SCALAR=1"]

    def execute(args, label, cwd=out, timeout=180):
        result = subprocess.run([str(x) for x in args], cwd=cwd, text=True, errors="replace",
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        (logs / (label + ".log")).write_text(result.stdout, encoding="utf-8")
        if result.returncode:
            raise AssertionError(f"{label}: exit {result.returncode}; see {logs / (label + '.log')}\n{result.stdout[-5000:]}")
        return result.stdout

    def compile_one(source, label=None, extra=()):
        source = Path(source)
        label = label or source.stem
        obj = objdir / (label + (".obj" if windows else ".o"))
        flags = list(common) + list(extra)
        if source.name.endswith("_avx2.cpp"):
            assert use_avx
            flags += ["/arch:AVX2" if windows else "-mavx2"]
        if "P51Upstream" not in source.parts and "upstream" not in source.parts:
            flags += ["/WX" if windows else "-Werror"]
        args = [compiler] + flags + (["/c", source, "/Fo" + str(obj)] if windows else ["-c", source, "-o", obj])
        execute(args, "compile-" + label)
        return obj

    sources = [ROOT / p for p in manifest["production_cpp"] if use_avx or not p.endswith("_avx2.cpp")]
    sources.append(CODECS / "Validation.cpp")
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        objects = list(pool.map(compile_one, sources))
    archive = out / ("JpegsnoopNativeCodecs.lib" if windows else "libJpegsnoopNativeCodecs.a")
    execute([librarian, "/nologo", "/OUT:" + str(archive), *objects] if windows else [librarian, "rcs", archive, *objects], "archive")
    shim = compile_one(ROOT / "tests/P51DispatchShim.cpp")
    trap = None if use_avx else compile_one(ROOT / "tests/P51ScalarOnlyKernelStubs.cpp")
    rename = ["CPV_JPEG_FORCE_SCALAR=1", "decode_jpeg=decode_jpeg_scalar", "decode_jpeg_tiff=decode_jpeg_tiff_scalar",
              "decode_checked_jpeg=decode_checked_jpeg_scalar",
              "jpeg_idct=jpeg_idct_scalar", "jpeg_color=jpeg_color_scalar"]
    extra = [("/D" if windows else "-D") + x for x in rename]
    scalar_objects = [compile_one(CODECS / "upstream" / name, "scalar-" + Path(name).stem, extra)
                      for name in ("jpeg.cpp", "jpeg_idct.cpp", "jpeg_color.cpp")]

    def executable(source):
        source = Path(source)
        label = source.stem
        obj = compile_one(source, "test-" + label)
        files = [obj]
        if label in {"png_color_tests", "tiff_tests", "tiff_big_tests"}: files.append(shim)
        if label == "jpeg_final_tests": files.extend(scalar_objects)
        if trap: files.append(trap)
        exe = bindir / (label + (".exe" if windows else ""))
        args = [compiler] + common + files + [archive]
        args += ["/Fe" + str(exe), "/link", "/INCREMENTAL:NO"] if windows else ["-o", exe]
        execute(args, "link-" + label)
        return label, exe

    tests = [ROOT / p for p in manifest["upstream_tests"]]
    tests += [ROOT / "tests/P51NativeCodecsTest.cpp", ROOT / "tests/P51NativeCodecsCli.cpp"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        executables = dict(pool.map(executable, tests))
    native_rows = []
    for source in manifest["upstream_tests"]:
        label = Path(source).stem
        text = execute([executables[label]], "run-" + label, timeout=180)
        native_rows.append({"test": label, "exit": 0, "stdout_sha256": sha(text.encode("utf-8"))})
    text = execute([executables["P51NativeCodecsTest"]], "run-adapter")
    adapter = json.loads(text)
    verify_adapter(adapter)
    assert product_before == {p: sha((ROOT / p).read_bytes()) for p in product_paths}, "existing tracked source changed"
    verify_provenance(current_codec_revision)
    assert revision_before == (codec_revision.current(ROOT) if current_codec_revision else None)
    (out / "adapter.json").write_text(json.dumps(adapter, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    report = {
        "schema": 1, "status": codec_revision.status("PASS_FOUNDATION", current_codec_revision), "upstream_commit": PIN,
        "source_revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        **codec_revision.report_fields(ROOT, current_codec_revision),
        "product_integration": False, "product_files_changed": False,
        "architecture": arch, "platform": platform.system(), "avx2_objects": use_avx,
        "sanitizers": "undefined (non-recovering)" if sanitize else "none",
        "source_files": 51, "patched_upstream_files": 2 + 15 * int(current_codec_revision),
        "historical_portability_patched_files": 2, "current_local_png_patched_files": 2 * int(current_codec_revision),
        **({"current_local_deflate_patched_files": 1, "current_local_jpeg_patched_files": 2,
            "current_local_webp_patched_files": 6} if current_codec_revision else {}),
        **({"current_local_gif_patched_files": 2, "current_local_apng_patched_files": 2} if current_codec_revision else {}),
        "unchanged_tracked_source_files": len(product_paths),
        "unchanged_tracked_source_manifest_sha256": sha(json.dumps(product_before, sort_keys=True).encode("utf-8")),
        "provenance_sha256": sha((CODECS / "PROVENANCE.json").read_bytes()),
        "archive": {"name": archive.name, "bytes": archive.stat().st_size, "sha256": sha(archive.read_bytes())},
        "upstream_tests": native_rows, "adapter": adapter,
        "limitations": [
            "This standalone archive is not integrated into JPEGSnoop recovery or rendering.",
            "Existing qualified fallback paths remain necessary for excluded variants and limits.",
            "No HEIF/AVIF import or qualification in P5.1; limited native implementations exist upstream.",
            "TIFF first top-level IFD only; additional pages/SubIFDs never receive FULL_DECODE.",
            "Generic upstream rejection is non-conclusive; not an invalid-candidate discard signal.",
            "Whole-process peak memory and wall-time qualification remain separate from allocation/work caps.",
            "Upstream JPEG oracle tolerances are unchanged; no new tolerance or mask is introduced.",
        ],
    }
    verify(report, current_codec_revision)
    (out / "report.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--arch", choices=["x64", "ARM64"], default="x64")
    parser.add_argument("--scalar", action="store_true")
    parser.add_argument("--sanitize", action="store_true")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--verify", type=Path)
    parser.add_argument("--provenance-only", action="store_true")
    parser.add_argument("--current-codec-revision", action="store_true",
        help="Require the exact current codec revision and fresh component evidence")
    args = parser.parse_args()
    if args.provenance_only:
        manifest = verify_provenance(args.current_codec_revision)
        print(json.dumps({"status":codec_revision.status("PASS", args.current_codec_revision),
                          "files":len(manifest["files"]), "upstream_commit":PIN,
                          **codec_revision.report_fields(ROOT, args.current_codec_revision)}))
    elif args.verify:
        verify(json.loads(args.verify.read_text(encoding="utf-8")), args.current_codec_revision)
        print("PASS independent report replay")
    else:
        assert args.out, "--out required"
        report = run(args.out, args.arch, args.scalar, args.sanitize, args.jobs, args.current_codec_revision)
        print(json.dumps({"status":report["status"], "upstream_tests":len(report["upstream_tests"]),
                          "adapter_cases":len(report["adapter"]["cases"]), "report":str(args.out / "report.json")}))


if __name__ == "__main__":
    main()
