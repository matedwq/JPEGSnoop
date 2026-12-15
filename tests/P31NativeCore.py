#!/usr/bin/env python3
"""Build and exercise the limited P3.1 native archive, without the MFC product.

Windows uses the actual new .vcxproj with /MT; Linux builds the same source
inventory into an ar archive. Pillow is a test-fixture generator only. This is
not P3 closure, a codec qualification, or a replacement for the product suite.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
PRODUCTION = (
    "source/JpegCarver.cpp", "source/PngRecovery.cpp",
    "source/TiffDngRecovery.cpp", "source/UnifiedSignatureScanner.cpp",
)
FOUNDATION = (
    "source/native_core/ReadOnlyInput.cpp", "source/native_core/Recovery.cpp",
)
PINNED_READS = PRODUCTION + (
    "source/JpegCarver.h", "source/PngRecovery.h", "source/TiffDngRecovery.h",
    "source/UnifiedSignatureScanner.h", "source/SafeExport.h",
    "source/ExportSizeRange.h", "source/JpegPerformance.h", "source/JpegAvx2.cpp",
)
CONTRACT_CASES = (
    "bounded_read_and_overflow", "stale_size_and_path_contract",
    "input_handle_ownership", "sparse_64bit_read",
    "safe_export_commit_collision_failure", "worker_budget_validation",
    "worker_budget_1", "worker_budget_2", "worker_budget_4", "worker_budget_128",
    "native_core_contracts",
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command: list[str], log: Path, timeout: int = 180) -> str:
    process = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=timeout)
    output = process.stdout + process.stderr
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_bytes(output)
    if process.returncode:
        raise RuntimeError(f"command failed ({process.returncode}): {command!r}\n"
                           + output.decode("utf-8", errors="replace")[-12000:])
    return process.stdout.decode("utf-8", errors="strict")


def project_inventory() -> None:
    namespace = {"v": "http://schemas.microsoft.com/developer/msbuild/2003"}
    project = ET.parse(ROOT / "source/native_core/NativeRecovery.vcxproj")
    sources = {(ROOT / "source/native_core" / node.attrib["Include"].replace("\\", "/"))
               .resolve().relative_to(ROOT.resolve()).as_posix()
               for node in project.findall(".//v:ClCompile[@Include]", namespace)}
    assert sources == set(PRODUCTION + FOUNDATION + ("source/JpegAvx2.cpp",)), sources
    for tag, expected in (("UseOfMfc", "false"), ("UseOfAtl", "false"),
                          ("RuntimeLibrary", "MultiThreaded"),
                          ("PrecompiledHeader", "NotUsing"),
                          ("LanguageStandard", "stdcpp23")):
        values = [node.text for node in project.findall(f".//v:{tag}", namespace)]
        assert values and all(value == expected for value in values), (tag, values)


def build(output: Path, arch: str, sanitize: bool) -> tuple[Path, Path, dict]:
    project_inventory()
    binary = output / "bin"
    objects = output / "objects"
    logs = output / "build-logs"
    for folder in (binary, objects, logs):
        folder.mkdir(parents=True, exist_ok=True)
    commands = []
    if os.name == "nt":
        assert not sanitize, "UBSan mode is the portable Linux check"
        compiler = shutil.which("cl.exe")
        msbuild = shutil.which("MSBuild.exe")
        if not msbuild and os.environ.get("VSINSTALLDIR"):
            candidate = Path(os.environ["VSINSTALLDIR"]) / "MSBuild/Current/Bin/MSBuild.exe"
            if candidate.is_file():
                msbuild = str(candidate)
        assert compiler and msbuild, "MSVC / MSBuild developer environment required"
        target = os.environ.get("VSCMD_ARG_TGT_ARCH", "").lower()
        assert target == arch.lower(), ("compiler target mismatch", target, arch)
        library = binary / "JpegsnoopNativeRecovery.lib"
        command = [msbuild, str(ROOT / "source/native_core/NativeRecovery.vcxproj"),
                   "/nologo", "/m:2", "/v:minimal", "/p:Configuration=Release",
                   f"/p:Platform={arch}", f"/p:OutDir={binary}{os.sep}",
                   f"/p:IntDir={objects}{os.sep}"]
        commands.append(command)
        run(command, logs / "native-project.txt", 300)
        cli = binary / "P31NativeCoreCli.exe"
        contracts = binary / "P31NativeCoreTest.exe"
        for source, target_file in (("P31NativeCoreCli.cpp", cli),
                                    ("P31NativeCoreTest.cpp", contracts)):
            command = [compiler, "/nologo", "/EHsc", "/std:c++23", "/MT", "/O2", "/W4", "/WX",
                       "/DUNICODE", "/D_UNICODE", "/DNOMINMAX", str(ROOT / "tests" / source),
                       f"/Fo{objects / (Path(source).stem + '.obj')}", f"/Fe{target_file}", str(library),
                       "/link", "/SUBSYSTEM:CONSOLE", "ole32.lib", "windowscodecs.lib"]
            commands.append(command)
            run(command, logs / (Path(source).stem + ".txt"))
        dumpbin = shutil.which("dumpbin.exe")
        assert dumpbin, "dumpbin required for actual native import/directive evidence"
        directives = run([dumpbin, "/nologo", "/directives", str(library)], logs / "archive-directives.txt")
        import_text = run([dumpbin, "/nologo", "/imports", str(cli)], logs / "cli-imports.txt")
        import re
        default_libraries = re.findall(r"DEFAULTLIB:[\"']?([^\s\"']+)", directives, re.I)
        imports = re.findall(r"^\s+([^\s]+\.dll)\s*$", import_text, re.I | re.M)
        assert imports, "empty import evidence"
        assert not any(re.match(r"(?:mfc|mfcs|atls|atlthunk)", name, re.I)
                       for name in default_libraries), default_libraries
        assert not any(re.match(r"(?:mfc|atl|msvc[pr]|vcruntime|ucrtbase|api-ms-win-crt-)", name, re.I)
                       for name in imports), imports
        platform_evidence = {"default_libraries": sorted(set(default_libraries)),
                             "imports": sorted(set(imports))}
    else:
        compiler = shutil.which("g++")
        archiver = shutil.which("ar")
        assert compiler and archiver, "g++ and ar required"
        flags = ["-std=c++23", "-O2", "-pthread", "-D_FILE_OFFSET_BITS=64", "-Wall", "-Wextra"]
        if sanitize:
            flags += ["-fsanitize=undefined", "-fno-sanitize-recover=undefined"]
        jobs = []
        for source in PRODUCTION + FOUNDATION:
            target_file = objects / (Path(source).stem + ".o")
            strict = ["-Werror"] if source in FOUNDATION else []
            command = [compiler, *flags, *strict, "-c", str(ROOT / source), "-o", str(target_file)]
            commands.append(command)
            jobs.append((command, logs / (Path(source).stem + ".txt"), target_file))
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(run, command, log) for command, log, _ in jobs]
            for future in futures:
                future.result()
        library = binary / "libJpegsnoopNativeRecovery.a"
        command = [archiver, "rcs", str(library), *[str(item[2]) for item in jobs]]
        commands.append(command)
        run(command, logs / "archive.txt")
        cli = binary / "P31NativeCoreCli"
        contracts = binary / "P31NativeCoreTest"
        for source, target_file in (("P31NativeCoreCli.cpp", cli),
                                    ("P31NativeCoreTest.cpp", contracts)):
            command = [compiler, *flags, "-Werror", str(ROOT / "tests" / source), str(library),
                       "-o", str(target_file)]
            commands.append(command)
            run(command, logs / (Path(source).stem + ".txt"))
        platform_evidence = {"portable_ubsan": sanitize}
    assert library.is_file() and cli.is_file() and contracts.is_file()
    return cli, contracts, {
        "archive": {"path": str(library), "bytes": library.stat().st_size, "sha256": digest(library)},
        "cli": {"path": str(cli), "bytes": cli.stat().st_size, "sha256": digest(cli)},
        "contracts": {"path": str(contracts), "bytes": contracts.stat().st_size, "sha256": digest(contracts)},
        "commands": commands, **platform_evidence,
    }


def tiff(dng: bool) -> bytes:
    width, height = 17, 13
    count = 11 if dng else 10
    data_offset = 8 + 2 + count * 12 + 4
    entries = [(256, 4, 1, width), (257, 4, 1, height), (258, 3, 1, 8),
               (259, 3, 1, 1), (262, 3, 1, 1), (273, 4, 1, data_offset),
               (277, 3, 1, 1), (278, 4, 1, height), (279, 4, 1, width * height),
               (284, 3, 1, 1)]
    if dng:
        entries.append((50706, 1, 4, 0x00000401))
    header = b"II*\x00" + struct.pack("<I", 8) + struct.pack("<H", count)
    table = b"".join(struct.pack("<HHII", *entry) for entry in entries) + b"\x00" * 4
    pixels = bytes((index * 43 + 19) % 256 for index in range(width * height))
    return header + table + pixels


def fixtures(output: Path) -> tuple[Path, Path, list[dict]]:
    from PIL import Image
    folder = output / "fixtures"
    folder.mkdir()
    width, height = 64, 48
    # Locally seeded integer recurrence, independent of decoder output.
    state = 0x31415926
    pixels = bytearray()
    for _ in range(width * height * 3):
        state = (1664525 * state + 1013904223) & 0xFFFFFFFF
        pixels.append(state >> 24)
    image = Image.frombytes("RGB", (width, height), bytes(pixels))
    encoded = io.BytesIO()
    image.save(encoded, format="JPEG", quality=83, optimize=False, progressive=False)
    jpeg = encoded.getvalue()
    encoded = io.BytesIO()
    image.save(encoded, format="PNG")
    png = encoded.getvalue()
    encoded = io.BytesIO()
    image.save(encoded, format="PNG", save_all=True,
               append_images=[Image.frombytes("RGB", (width, height), bytes(reversed(pixels)))],
               duration=[70, 110], loop=2, disposal=[0, 1], blend=[0, 0])
    apng = encoded.getvalue()
    assert b"acTL" in apng and b"fdAT" in apng
    objects = (("jpeg", jpeg), ("png", png), ("apng", apng),
               ("tiff", tiff(False)), ("dng", tiff(True)))
    mixed = bytearray(b"P31 independent known-object fixture\n")
    truth = []
    for number, (format_name, data) in enumerate(objects):
        mixed += bytes([0x41 + number]) * (73 + number * 11)
        offset = len(mixed)
        mixed += data
        (folder / (format_name + ".bin")).write_bytes(data)
        truth.append({"format": format_name, "offset": offset, "bytes": len(data),
                      "sha256": hashlib.sha256(data).hexdigest()})
    mixed += b"P31 tail without an image signature"
    source = folder / "known-mixed.bin"
    source.write_bytes(mixed)
    (folder / "jpeg-truncated.bin").write_bytes(jpeg[:-2])
    (folder / "png-truncated.bin").write_bytes(png[:-12])
    sparse = folder / "sparse-64bit.bin"
    with sparse.open("wb") as file:
        file.seek((1 << 32) + 13)
        file.write(b"P31-64BIT-RANGE!")
    # The native marker contract deliberately verifies 16 exact bytes.
    assert len(b"P31-64BIT-RANGE!") == 16
    (folder / "truth.json").write_text(json.dumps(truth, indent=2) + "\n", encoding="utf-8")
    return source, sparse, truth


def exercise(cli: Path, contracts: Path, output: Path) -> dict:
    source, sparse, truth = fixtures(output)
    original_sha = digest(source)
    checks = []
    cases = output / "cases"
    cases.mkdir()

    def invoke(name: str, *, mode="run", selected=31, minimum=0, maximum=0,
               indexed=True, cancel="none", input_file=source, destination=None,
               stem="fixture", expected=None) -> tuple[dict, Path]:
        folder = cases / name
        folder.mkdir()
        destination = destination or folder / "exports"
        command = [str(cli), mode, str(input_file), str(destination), stem,
                   str(selected), str(minimum), str(maximum), str(int(indexed)), cancel]
        if expected is not None:
            command.append(str(expected))
        text = run(command, folder / "stdout.json", 45)
        result = json.loads(text)
        (folder / "request.json").write_text(json.dumps({"command": command}, indent=2) + "\n", encoding="utf-8")
        assert result["active_workers"] == 0 and not result["observer_overflow"], result
        if mode == "run":
            assert result["export_notices"] == len(result["exports"]), result
        assert digest(source) == original_sha, "input changed"
        return result, destination

    def manifest(result: dict, directory: Path) -> list[dict]:
        files = []
        for entry in result["exports"]:
            path = Path(entry["path"])
            relative = path.resolve().relative_to(directory.resolve()).as_posix()
            assert path.stat().st_size == entry["bytes"]
            files.append({"name": relative, "format": entry["format"], "bytes": entry["bytes"],
                          "sha256": digest(path), "source_offset": entry["source_offset"],
                          "structure": entry["structure"]})
        assert len({entry["name"] for entry in files}) == len(files), "duplicate exported record"
        return sorted(files, key=lambda item: item["name"])

    actual, actual_root = invoke("all-indexed")
    direct, direct_root = invoke("direct-indexed", mode="direct")
    assert actual["completion"] == direct["completion"] == "completed"
    actual_manifest = manifest(actual, actual_root)
    assert actual_manifest == manifest(direct, direct_root), "direct production routing parity"
    expected_objects = sorted((entry["format"], entry["bytes"], entry["sha256"]) for entry in truth)
    assert sorted((entry["format"], entry["bytes"], entry["sha256"]) for entry in actual_manifest) == expected_objects
    for entry in actual_manifest:
        if entry["format"] in ("tiff", "dng"):
            expected_offset = next(item["offset"] for item in truth if item["format"] == entry["format"])
            assert entry["source_offset"] == expected_offset
        else:
            assert entry["source_offset"] is None, "do not invent absent source offsets"
    checks.append("known_objects_bytes_ranges_and_direct_parity")

    exhaustive, exhaustive_root = invoke("all-exhaustive", indexed=False)
    assert exhaustive["completion"] == "completed" and manifest(exhaustive, exhaustive_root) == actual_manifest
    checks.append("indexed_exhaustive_parity")
    for bit, format_name in ((1, "jpeg"), (2, "png"), (4, "apng"), (8, "tiff"), (16, "dng")):
        result, directory = invoke("selection-" + format_name, selected=bit)
        assert result["completion"] == "completed"
        selected_manifest = manifest(result, directory)
        assert len(selected_manifest) == 1 and selected_manifest[0]["format"] == format_name
        assert selected_manifest[0]["sha256"] == next(item["sha256"] for item in truth if item["format"] == format_name)
    checks.append("all_five_independent_selections")

    unicode_input = source.parent / "\u0432\u0445\u043e\u0434_\U0001f5bc.bin"
    unicode_input.write_bytes(source.read_bytes())
    unicode_result, unicode_root = invoke("unicode-paths", input_file=unicode_input,
        destination=cases / "\u0432\u044b\u0445\u043e\u0434_\U0001f5bc",
        stem="\u043a\u043e\u043f\u0438\u044f_\U0001f5bc")
    assert unicode_result["completion"] == "completed"
    assert sorted((entry["format"], entry["bytes"], entry["sha256"])
                  for entry in manifest(unicode_result, unicode_root)) == expected_objects
    assert digest(unicode_input) == original_sha
    checks.append("unicode_and_astral_input_output_stem")

    jpeg_size = truth[0]["bytes"]
    for name, minimum, maximum, expected_count in (
            ("exact-size", jpeg_size, jpeg_size, 1),
            ("below-minimum", jpeg_size + 1, 0, 0),
            ("above-maximum", 0, jpeg_size - 1, 0)):
        result, directory = invoke(name, selected=1, minimum=minimum, maximum=maximum)
        assert result["completion"] == "completed" and len(result["exports"]) == expected_count
        manifest(result, directory)
    result, directory = invoke("product-default-limits", minimum=2048, maximum=200 * 1024 * 1024)
    assert result["completion"] == "completed"
    assert sorted(entry["format"] for entry in result["exports"]) == sorted(
        entry["format"] for entry in truth if 2048 <= entry["bytes"] <= 200 * 1024 * 1024)
    checks.append("inclusive_size_bounds_and_defaults")

    before_files = {path.relative_to(actual_root).as_posix(): digest(path)
                    for path in actual_root.rglob("*") if path.is_file()}
    repeated, repeated_root = invoke("repeat-no-overwrite", destination=actual_root)
    assert repeated["completion"] == "completed" and len(repeated["exports"]) == len(truth)
    old_names = {entry["name"] for entry in actual_manifest}
    assert old_names.isdisjoint({entry["name"] for entry in manifest(repeated, repeated_root)})
    for name, sha in before_files.items():
        assert digest(actual_root / name) == sha, name
    checks.append("exclusive_exports_and_reports")

    for point in ("before", "signatures", "jpeg"):
        result, directory = invoke("cancel-" + point, cancel=point)
        assert result["completion"] == "cancelled"
        if point in ("before", "signatures"):
            assert not directory.exists() and not result["exports"]
        else:
            assert len(result["exports"]) == 1 and result["exports"][0]["format"] == "jpeg"
            assert not (directory / "PNG").exists() and not (directory / "TIFF").exists()
            assert digest(Path(result["exports"][0]["path"])) == truth[0]["sha256"]
    checks.append("cancel_before_effects_and_between_stages")

    for name, parameters, expected_state in (
            ("empty-selection", {"selected": 0}, "invalid_request"),
            ("unknown-selection", {"selected": 32}, "invalid_request"),
            ("reversed-bounds", {"minimum": 10, "maximum": 9}, "invalid_request"),
            ("path-in-stem", {"stem": "../escape"}, "invalid_request"),
            ("stale-size", {"expected": source.stat().st_size + 1}, "input_error"),
            ("missing-source", {"input_file": source.parent / "missing.bin"}, "input_error")):
        result, directory = invoke(name, **parameters)
        assert result["completion"] == expected_state and not directory.exists() and not result["exports"], result
    blocked = cases / "existing-file"
    blocked.write_bytes(b"must not change")
    result, _ = invoke("output-failure", destination=blocked / "child")
    assert result["completion"] == "output_error" and blocked.read_bytes() == b"must not change"
    checks.append("invalid_input_options_and_output_failures")

    for format_name, bit in (("jpeg", 1), ("png", 2)):
        damaged = source.parent / (format_name + "-truncated.bin")
        result, directory = invoke(format_name + "-truncated", selected=bit, input_file=damaged)
        baseline, baseline_root = invoke(format_name + "-truncated-direct", mode="direct", selected=bit, input_file=damaged)
        assert result["completion"] == baseline["completion"] == "completed"
        assert manifest(result, directory) == manifest(baseline, baseline_root)
        assert len(result["exports"]) >= 1 and any(stage["partial"] for stage in result["stages"])
    checks.append("truncated_objects_keep_existing_semantics")

    log = run([str(contracts), str(source), str(sparse), str(output / "contract-exports")],
              output / "contracts.txt", 120)
    assert log.splitlines() == ["PASS " + name for name in CONTRACT_CASES], log
    assert digest(source) == original_sha
    with sparse.open("rb") as file:
        file.seek((1 << 32) + 13)
        assert file.read() == b"P31-64BIT-RANGE!"
    assert not list(output.rglob(".jpegsnoop.writing.*")), "uncommitted temporary export left behind"
    return {"checks": checks, "contracts": list(CONTRACT_CASES),
            "input": {"bytes": source.stat().st_size, "sha256": original_sha},
            "truth": truth, "known_exports": actual_manifest,
            "source_unchanged": True, "no_uncommitted_exports": True}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--arch", choices=("x64", "ARM64"), default="x64")
    parser.add_argument("--sanitize", action="store_true")
    args = parser.parse_args()
    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=False)
    before = {name: digest(ROOT / name) for name in PINNED_READS}
    report = {"scope": "P3.1 limited independent recovery foundation", "status": "FAIL",
              "arch": args.arch, "os": os.name, "production_sources": before,
              "limits": ["No legacy engine or full Batch/frontend integration",
                         "Cancellation is between unchanged scanner/carver calls",
                         "No new codec or complete pixel-validation claim"]}
    try:
        cli, contracts, evidence = build(output, args.arch, args.sanitize)
        report["build"] = evidence
        report["verification"] = exercise(cli, contracts, output)
        after = {name: digest(ROOT / name) for name in PINNED_READS}
        assert after == before, "existing production source changed during the run"
        report["status"] = "PASS"
    except Exception as error:
        report["error"] = str(error)
        raise
    finally:
        (output / "report.json").write_text(json.dumps(report, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "report": str(output / "report.json")}, indent=2))


if __name__ == "__main__":
    main()
