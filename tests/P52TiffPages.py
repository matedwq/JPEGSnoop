#!/usr/bin/env python3
"""Build and replay the isolated P5.2 all-IFD TIFF validator; no product edits."""
from __future__ import annotations
import argparse
import concurrent.futures
import difflib
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import threading

import P51NativeCodecs as foundation
from P51FoundationEvidence import imports as pe_imports
import NativeCodecRevision as codec_revision

ROOT = Path(__file__).resolve().parents[1]
CODECS = ROOT / "source/native_codecs"
PAGES = CODECS / "tiff_pages"
UPSTREAM_TESTS = {"tiff_tests", "tiff_big_tests", "tiff_lzw_tests", "tiff_packbits_tests",
                  "tiff_predictor_tests", "tiff_fax_tests"}
EXPECTED = {}
for status, reason, names in (
    ("FULL_DECODE", "NONE", "classic-II-mixed-chain classic-MM-mixed-chain bigtiff-II-mixed-chain bigtiff-MM-mixed-chain nested-subifd-tree subifd-next-chain shared-acyclic-ifd bigtiff-subifd-LONG bigtiff-subifd-IFD bigtiff-subifd-LONG8 bigtiff-subifd-IFD8 all-eight-orientations second-page-baseline-JPEG second-page-DEFLATE-alias raster-aliases-original-header max-main-chain-4096 max-SubIFD-depth-4096"),
    ("CODEC_UNAVAILABLE", "UPSTREAM_REJECTION_UNCLASSIFIED", "late-entropy-failure"),
    ("CODEC_UNAVAILABLE", "UNSUPPORTED_VARIANT", "late-unsupported-compression unqualified-null-SubIFD unqualified-SubIFD-type unqualified-nonraster-IFD future-BigTIFF-offset-size"),
    ("STRUCTURE_ONLY", "PARTIAL_IMAGE_COVERAGE", "private-Photoshop-image-payload unknown-typed-IFD-pointer"),
    ("STRUCTURE_ONLY", "STRUCTURE_REQUESTED", "structure-only-complete-graph"),
    ("DECODE_FAILED", "MALFORMED_STRUCTURE", "main-chain-cycle SubIFD-cycle SubIFD-outside-input late-field-outside-input late-duplicate-tag empty-IFD zero-page-width missing-first-IFD truncated-TIFF-header field-size-overflow"),
    ("CODEC_UNAVAILABLE", "UNKNOWN_FORMAT", "not-TIFF"),
    ("CODEC_UNAVAILABLE", "LIMIT_EXCEEDED", "input-budget page-raster-budget aggregate-raster-budget directory-budget entries-per-IFD-budget aggregate-entry-budget edge-budget declared-enormous-raster directory-hard-cap-4097"),
    ("CODEC_UNAVAILABLE", "INVALID_REQUEST", "cannot-expand-qualified-cap zero-budget-invalid"),
):
    EXPECTED.update({name: (status, reason) for name in names.split()})
assert len(EXPECTED) == 48


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sources(current_codec_revision: bool = False) -> dict:
    result = foundation.verify_provenance(current_codec_revision)
    baseline = json.loads((ROOT / "tests/P52Baseline.json").read_text(encoding="utf-8"))
    assert baseline["schema"] == 1 and baseline["commit"] == "ee002543e5672a1790c9c090aea155ae9cc8d294"
    assert len(baseline["files"]) == 106
    revision = codec_revision.admitted(ROOT, baseline, current_codec_revision)
    for path, digest in baseline["files"].items():
        assert ".." not in Path(path).parts and not Path(path).is_absolute()
        assert sha((ROOT / path).read_bytes()) == codec_revision.expected_digest(path, digest, revision), (
            "frozen P51 file changed", path)
    manifest = json.loads((PAGES / "PROVENANCE.json").read_text(encoding="utf-8"))
    assert manifest["upstream_commit"] == foundation.PIN
    original = (CODECS / "upstream/tiff.cpp").read_bytes()
    selected = (PAGES / "SelectedTiff.cpp").read_bytes()
    expected = original.replace(b"Image decode_tiff(View bytes){",
        b"Image decode_tiff_selected(View bytes, std::uint64_t selected_ifd){").replace(
        b"const auto ifd=big?r.u64(8):r.u32(4);", b"const auto ifd=selected_ifd;")
    assert selected == expected and original != selected
    assert sha(original) == manifest["upstream_sha256"]
    assert sha(b"blob " + str(len(original)).encode() + b"\0" + original) == manifest["upstream_git_blob_sha256"]
    assert sha(selected) == manifest["adapted_sha256"]
    patch = "".join(difflib.unified_diff(original.decode().splitlines(True), selected.decode().splitlines(True),
        fromfile="a/upstream/tiff.cpp", tofile="b/tiff_pages/SelectedTiff.cpp"))
    assert patch == (PAGES / "selected-ifd.patch").read_text(encoding="utf-8")
    assert sha(patch.encode()) == manifest["patch_sha256"]
    return result


def own_manifest() -> dict:
    paths = [p for p in PAGES.rglob("*") if p.is_file()]
    paths += [p for p in (ROOT / "tests").glob("P52*") if p.is_file()]
    return {p.relative_to(ROOT).as_posix(): sha(p.read_bytes()) for p in sorted(paths)}


def verify_adapter(report: dict) -> None:
    assert report["status"] == "PASS" and report["independent_pixels"] == 8393
    assert report["prefix_fixture_sizes"] == [602, 602, 951, 951]
    assert report["truncated_prefixes"] == 3106 == sum(report["prefix_fixture_sizes"])
    rows = report["cases"]
    assert len(rows) == 48 and {r["name"] for r in rows} == EXPECTED.keys()
    for row in rows:
        r = row["result"]; s = r["summary"]
        assert (s["status"], s["reason"]) == EXPECTED[row["name"]]
        successful = [p for p in r["pages"] if p["status"] == "FULL_DECODE"]
        assert s["decoded_frames"] == len(successful)
        assert s["composited_frames"] == len(successful)
        assert s["decoded_pixel_bytes"] == sum(p["decoded_pixel_bytes"] for p in successful)
        if r["directory_graph_complete"]:
            assert s["frame_count_known"] and s["expected_frames"] == len(r["pages"])
            assert r["main_chain_pages"] + r["subifd_only_pages"] == len(r["pages"])
            assert len({p["ifd_offset"] for p in r["pages"]}) == len(r["pages"])
        if s["status"] == "FULL_DECODE":
            assert r["directory_graph_complete"] and not r["private_image_data_present"]
            assert not s["untraversed_image_graph"] and s["expected_frames"] == len(successful) > 0
            assert all(p["decode_attempted"] and p["reason"] == "NONE" for p in successful)
    lookup = {r["name"]: r["result"] for r in rows}
    assert lookup["shared-acyclic-ifd"]["shared_references"] == 2
    for key in ("max-main-chain-4096", "max-SubIFD-depth-4096"):
        assert lookup[key]["summary"]["expected_frames"] == lookup[key]["summary"]["decoded_frames"] == 4096
    assert lookup["max-main-chain-4096"]["main_chain_pages"] == 4096
    assert lookup["max-SubIFD-depth-4096"]["subifd_only_pages"] == 4095
    for key in ("late-entropy-failure", "late-unsupported-compression", "unqualified-nonraster-IFD"):
        assert lookup[key]["summary"]["expected_frames"] == 4
        assert lookup[key]["summary"]["decoded_frames"] == 3
    assert lookup["late-entropy-failure"]["pages"][1]["decode_attempted"]
    assert not lookup["late-unsupported-compression"]["pages"][1]["decode_attempted"]
    for key in ("private-Photoshop-image-payload", "unknown-typed-IFD-pointer"):
        assert lookup[key]["summary"]["decoded_frames"] == 4
        assert lookup[key]["summary"]["untraversed_image_graph"]


def verify(report: dict, current_codec_revision: bool = False) -> None:
    assert report["schema"] == 1 and report["status"] == codec_revision.status("PASS_TIFF_PAGES", current_codec_revision)
    assert not report["product_integration"]
    codec_revision.verify_report(ROOT, report, current_codec_revision)
    assert report["platform"] in {"Linux", "Windows"} and report["architecture"] in {"x64", "ARM64"}
    assert report["architecture"] != "ARM64" or not report["avx2_objects"]
    verify_adapter(report["adapter"])
    assert len(report["upstream_tests"]) == 6
    assert {r["test"] for r in report["upstream_tests"]} == UPSTREAM_TESTS
    assert all(r["exit"] == 0 for r in report["upstream_tests"])
    assert len(report["archives"]) == 2 and all(x["bytes"] > 0 for x in report["archives"])
    assert report["binaries"].keys() == UPSTREAM_TESTS | {"P52TiffPagesTest", "P52TiffPagesCli"}
    assert all(x["bytes"] > 0 and len(x["sha256"]) == 64 for x in report["binaries"].values())


def binary_manifest(folder: Path, arch: str, system: str) -> dict:
    suffix = ".exe" if system == "Windows" else ""
    names = UPSTREAM_TESTS | {"P52TiffPagesTest", "P52TiffPagesCli"}
    if suffix:
        assert {p.stem for p in (folder / "bin").glob("*.exe")} == names
    result = {}
    for name in sorted(names):
        raw = (folder / "bin" / (name + suffix)).read_bytes()
        row = {"bytes": len(raw), "sha256": sha(raw)}
        if system == "Windows":
            row["imports"] = pe_imports(raw, arch)
            assert row["imports"] == ["kernel32.dll"]
        else:
            assert len(raw) >= 20 and raw[:6] == b"\x7fELF\x02\x01"
            assert struct.unpack_from("<H", raw, 18)[0] == {"x64": 62, "ARM64": 183}[arch]
        result[name] = row
    return result


def run(out: Path, arch: str, scalar: bool, sanitize: bool, jobs: int,
        current_codec_revision: bool = False) -> dict:
    manifest = sources(current_codec_revision)
    revision_before = codec_revision.current(ROOT) if current_codec_revision else None
    source_before = own_manifest()
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "source"], cwd=ROOT).decode().split("\0")
    protected = [p for p in tracked if p and not p.startswith("source/native_codecs/tiff_pages/")]
    before = {p: sha((ROOT / p).read_bytes()) for p in protected}
    out = out.resolve()
    assert not out.exists() and out != ROOT and not ROOT.is_relative_to(out)
    assert not out.is_relative_to(ROOT / "source") and not out.is_relative_to(ROOT / "tests")
    assert 1 <= jobs <= 16
    out.mkdir(parents=True)
    objdir = out / "obj"; objdir.mkdir()
    bindir = out / "bin"; bindir.mkdir()
    logs = out / "logs"; logs.mkdir()
    windows = os.name == "nt"
    if windows:
        target = os.environ.get("VSCMD_ARG_TGT_ARCH", "").lower()
        if target == "amd64": target = "x64"
        assert target == arch.lower() and not sanitize
    else:
        assert (arch == "x64" and platform.machine().lower() in {"x86_64", "amd64"}) or (
            arch == "ARM64" and platform.machine().lower() in {"arm64", "aarch64"})
    automatic = arch == "x64" and not scalar
    compiler = shutil.which("cl" if windows else "g++")
    librarian = shutil.which("lib" if windows else "ar")
    assert compiler and librarian
    version = subprocess.run([compiler] if windows else [compiler, "--version"], text=True,
        errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30).stdout
    (out / "compiler.txt").write_text(version, encoding="utf-8")
    includes = [CODECS / "upstream", ROOT / "tests/P51Upstream"]
    if windows:
        common = ["/nologo", "/std:c++20", "/O2", "/EHsc", "/MT", "/W4", "/utf-8", "/fp:strict"]
        common += ["/I" + str(x) for x in includes]
    else:
        common = ["-std=c++20", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-ffp-contract=off"]
        common += ["-I" + str(x) for x in includes]
        if sanitize: common += ["-fsanitize=undefined", "-fno-sanitize-recover=all", "-fno-omit-frame-pointer"]
    if not automatic: common += ["/DCPV_JPEG_FORCE_SCALAR=1" if windows else "-DCPV_JPEG_FORCE_SCALAR=1"]
    commands = []
    command_lock = threading.Lock()

    def execute(args, label, timeout=180):
        command = [str(x) for x in args]
        result = subprocess.run(command, cwd=out, text=True, errors="replace",
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        (logs / (label + ".log")).write_text(result.stdout, encoding="utf-8")
        with command_lock:
            commands.append({"label": label, "args": command, "exit": result.returncode})
            (out / "commands.json").write_text(json.dumps(commands, indent=2) + "\n", encoding="utf-8")
        if result.returncode: raise AssertionError(f"{label}: exit {result.returncode}\n{result.stdout[-5000:]}")
        return result.stdout

    def compile_one(path, label=None, vendor=False):
        path = Path(path); label = label or path.stem
        obj = objdir / (label + (".obj" if windows else ".o"))
        flags = list(common)
        if path.name.endswith("_avx2.cpp"):
            assert automatic
            flags += ["/arch:AVX2" if windows else "-mavx2"]
        if not vendor: flags += ["/WX" if windows else "-Werror"]
        execute([compiler] + flags + (["/c", path, "/Fo" + str(obj)] if windows else ["-c", path, "-o", obj]),
                "compile-" + label)
        return obj

    foundational = [ROOT / p for p in manifest["production_cpp"] if automatic or not p.endswith("_avx2.cpp")]
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        objects = list(pool.map(lambda p: compile_one(p, vendor=True), foundational))
    objects.append(compile_one(CODECS / "Validation.cpp"))
    extension = [compile_one(PAGES / "SelectedTiff.cpp", vendor=True), compile_one(PAGES / "TiffPages.cpp")]
    archives = []
    for name, files in (("JpegsnoopNativeCodecs", objects), ("JpegsnoopNativeTiffPages", extension)):
        archive = out / (name + ".lib" if windows else "lib" + name + ".a")
        execute([librarian, "/nologo", "/OUT:" + str(archive), *files] if windows else [librarian, "rcs", archive, *files],
                "archive-" + name)
        archives.append(archive)
    shim = compile_one(ROOT / "tests/P52FirstIfdShim.cpp")
    dispatch = compile_one(ROOT / "tests/P51DispatchShim.cpp", "P51DispatchShim")

    def executable(path, upstream=False):
        path = Path(path)
        obj = compile_one(path, "test-" + path.stem, vendor=upstream)
        extra = [shim, dispatch] if path.stem in {"tiff_tests", "tiff_big_tests"} else []
        exe = bindir / (path.stem + (".exe" if windows else ""))
        files = [obj, *extra, archives[1], archives[0]]
        execute([compiler, "/nologo", "/EHsc", "/MT", *files, "/Fe:" + str(exe), "/link", "/INCREMENTAL:NO"] if windows else
                [compiler, *files, *(["-fsanitize=undefined"] if sanitize else []), "-o", exe], "link-" + path.stem)
        return exe

    test = executable(ROOT / "tests/P52TiffPagesTest.cpp")
    executable(ROOT / "tests/P52TiffPagesCli.cpp")
    adapter = json.loads(execute([test], "run-P52TiffPagesTest"))
    verify_adapter(adapter)
    (out / "adapter.json").write_text(json.dumps(adapter, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    suites = []
    for name in sorted(UPSTREAM_TESTS):
        exe = executable(ROOT / "tests/P51Upstream" / (name + ".cpp"), upstream=True)
        text = execute([exe], "run-" + name)
        assert "PASS" in text
        suites.append({"test": name, "exit": 0, "stdout_sha256": sha(text.encode())})
    assert source_before == own_manifest()
    assert before == {p: sha((ROOT / p).read_bytes()) for p in protected}
    sources(current_codec_revision)
    assert revision_before == (codec_revision.current(ROOT) if current_codec_revision else None)
    report = {"schema": 1, "status": codec_revision.status("PASS_TIFF_PAGES", current_codec_revision), "source_revision": subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(), "platform": platform.system(), "architecture": arch,
        "avx2_objects": automatic, "sanitizers": "undefined (non-recovering)" if sanitize else "none",
        "product_integration": False, **codec_revision.report_fields(ROOT, current_codec_revision), "source_files": source_before,
        "protected_source_sha256": sha(json.dumps(before, sort_keys=True).encode()),
        "baseline_sha256": sha((ROOT / "tests/P52Baseline.json").read_bytes()),
        "archives": [{"name": p.name, "bytes": p.stat().st_size, "sha256": sha(p.read_bytes())} for p in archives],
        "binaries": binary_manifest(out, arch, platform.system()),
        "adapter": adapter, "upstream_tests": suites}
    verify(report, current_codec_revision)
    (out / "report.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    replay(out, current_codec_revision)
    return report


def replay(folder: Path, current_codec_revision: bool = False) -> dict:
    sources(current_codec_revision)
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    verify(report, current_codec_revision)
    assert report["source_files"] == own_manifest()
    assert report["baseline_sha256"] == sha((ROOT / "tests/P52Baseline.json").read_bytes())
    assert json.loads((folder / "adapter.json").read_text(encoding="utf-8")) == report["adapter"]
    assert json.loads((folder / "logs/run-P52TiffPagesTest.log").read_text(encoding="utf-8")) == report["adapter"]
    for row in report["archives"]:
        path = folder / row["name"]
        assert path.parent == folder and path.stat().st_size == row["bytes"]
        assert sha(path.read_bytes()) == row["sha256"]
    for row in report["upstream_tests"]:
        text = (folder / "logs" / ("run-" + row["test"] + ".log")).read_text(encoding="utf-8")
        assert sha(text.encode()) == row["stdout_sha256"] and "runtime error:" not in text
    assert binary_manifest(folder, report["architecture"], report["platform"]) == report["binaries"]
    commands = json.loads((folder / "commands.json").read_text(encoding="utf-8"))
    assert commands and all(c["exit"] == 0 for c in commands)
    return report


def compare(folders: list[Path], out: Path, current_codec_revision: bool = False) -> dict:
    assert len(folders) >= 2
    rows = [replay(p, current_codec_revision) for p in folders]
    first = rows[0]
    for row in rows[1:]:
        for key in ("source_revision", "source_files", "protected_source_sha256", "baseline_sha256", "adapter"):
            assert row[key] == first[key], (key, row["architecture"])
    result = {"status": codec_revision.status("PASS_EXACT_TIFF_PAGES_PARITY", current_codec_revision), "source_revision": first["source_revision"],
        "configurations": [{k: r[k] for k in ("platform", "architecture", "sanitizers", "avx2_objects")} for r in rows],
        "cases": 48, "independent_pixels": 8393, "truncated_prefixes": 3106,
        "upstream_suites_per_configuration": 6, "product_integration": False,
        "native_arm64_present": any(r["platform"] == "Windows" and r["architecture"] == "ARM64" for r in rows)}
    if current_codec_revision:
        result.update(codec_revision.report_fields(ROOT, True))
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    build = sub.add_parser("run"); build.add_argument("--out", required=True, type=Path)
    build.add_argument("--arch", choices=("x64", "ARM64"), required=True)
    build.add_argument("--scalar", action="store_true"); build.add_argument("--sanitize", action="store_true")
    build.add_argument("--jobs", type=int, default=4)
    replay_parser = sub.add_parser("replay"); replay_parser.add_argument("folder", type=Path)
    compare_parser = sub.add_parser("compare"); compare_parser.add_argument("folders", nargs="+", type=Path)
    compare_parser.add_argument("--out", required=True, type=Path)
    for command in (build, replay_parser, compare_parser):
        command.add_argument("--current-codec-revision", action="store_true",
            help="Require the exact current R5 codec revision and fresh component evidence")
    args = parser.parse_args()
    if args.action == "run":
        result = run(args.out, args.arch, args.scalar, args.sanitize, args.jobs, args.current_codec_revision)
    elif args.action == "replay": result = replay(args.folder.resolve(), args.current_codec_revision)
    else: result = compare([p.resolve() for p in args.folders], args.out.resolve(), args.current_codec_revision)
    print(json.dumps({k: v for k, v in result.items() if k in {"status", "configurations", "architecture", "platform", "cases", "truncated_prefixes", "native_arm64_present"}}))


if __name__ == "__main__":
    main()
