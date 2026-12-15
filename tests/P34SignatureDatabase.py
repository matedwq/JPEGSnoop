#!/usr/bin/env python3
"""Qualify native signature queries/persistence against frozen real MFC DbSigs.

Expected records are independently constructed from the original immutable
table, explicit DB-001 bytes and format fixtures. Invalid legacy inputs run only
against the bounded native parser; Windows executes the unmodified real old
CString/CFile implementation for valid contracts, with only its UI notice sink
supplied by the test application. This is a component gate, not a product gate.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
LEGACY_BLOBS = {
    "DbSigs.cpp": "45f083a0412706c488b4982d79e92b9efc1171e2",
    "DbSigs.h": "ab8a2d51b362323a567b1dbb57d96b132715159b",
    "Signatures.inl": "8fe881fc55b8f4fda0d7457a15abc271fcb1ce42",
    "General.h": "3a10d5e53155a90f4e542502fcc212d713da3eeb",
    "stdafx.h": "d335d8df8b47b74767e73fde3c4269ff284a0977",
    "snoop.h": "b651a7e717c9250be101ec663534790d7360ce51",
}
MACHINES = {"x64": 0x8664, "ARM64": 0xaa64}
COMMON_CASES = (
    "empty03", "v01_ansi", "v02_ansi", "v03_ansi", "v01_unicode",
    "low_byte_unicode", "low_byte_count", "newline_terminated",
    "trim_normal", "trim_rotated", "trim_then_upgrade", "trailing_bytes",
    "multiple_sections",
)
NATIVE_CASES = (
    "all_db001_prefixes_bounded_and_transactional",
    "reported_legacy_encoding_and_count_quirks", "explicit_nonascii_sbcs_boundary",
    "malformed_editor_version_and_resource_limits", "immediate_persistence_and_const_query_bounds",
    "legacy_upgrade_trim_backup_order", "explicit_io_failures_and_no_malformed_rewrite",
    "legacy_writer_limits_without_partial_publication", "borrowed_host_exceptions_and_parallel_const_queries",
    "native_signature_database",
)
IJG = ("GIMP", "IrfanView", "idImager", "FastStone Image Viewer", "NeatImage",
       "Paint.NET", "Photomatix", "XnView")
DB001_SHA256 = "7f88b8889b6118957921fb0585c3df1cb2a32cb79db8c00435a459aae8e67e84"
EMPTY_SHA256 = "473a63a798a476691dba4bb64f2c72b3b1f772c150c4e65b9cb5452c6d6c938c"
SCHEMA = "jpeg-snoop-p34-signature-database-v1"
# Row = (editor enum, make/model/quality/normal/rotated/subsampling/trim/display).
Row = tuple[int, tuple[str, ...]]


def info(raw: bytes) -> dict:
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def legacy_sources() -> dict[str, bytes]:
    result = {}
    for name, blob in LEGACY_BLOBS.items():
        raw = subprocess.check_output(["git", "-C", str(ROOT), "cat-file", "blob", blob])
        assert hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == blob
        result[name] = raw
    assert info(result["Signatures.inl"])["sha256"] == "d3abe81ff790f4d848f71062e715f40026a3ed8f22bebc28924d66a4d94ad06e"
    # Verify every table and exception literal, not only the queried samples.
    transformed = result["Signatures.inl"].decode("utf-8-sig").replace("\r\n", "\n")
    transformed = transformed.replace('#include "stdafx.h"\n', '').replace('#include "DbSigs.h"\n', '')
    transformed = re.sub(r'_T\(("(?:[^"\\]|\\.)*")\)', r'L\1', transformed)
    transformed = transformed.replace('CDbSigs::', 'SignatureDatabase::').replace('_countof', 'std::size')
    transformed = transformed.replace('static const LPCTSTR kSignatureStrings[]', 'static const wchar_t* const kSignatureStrings[]')
    assert (ROOT / "source/native_forensic/SignatureData.inl").read_bytes() == transformed.encode("utf-8")
    return result


def trial_sources() -> dict:
    # Include the real transitive local headers, including the decode context.
    pending = [ROOT / name for name in (
        "source/native_forensic/SignatureDatabase.h", "source/native_forensic/SignatureDatabase.cpp",
        "source/native_forensic/SignatureData.inl", "tests/P34SignatureDatabaseTest.cpp",
        "tests/P34SignatureDatabase.py")]
    result = {}
    while pending:
        path = pending.pop().resolve()
        name = path.relative_to(ROOT).as_posix()
        if name in result:
            continue
        raw = path.read_bytes()
        result[name] = info(raw)
        for include in re.findall(rb'^\s*#include\s+"([^"]+)"', raw, re.M):
            dependency = (path.parent / include.decode("ascii")).resolve()
            if dependency.is_file():
                assert dependency.is_relative_to(ROOT)
                pending.append(dependency)
    return dict(sorted(result.items()))


def table_rows(original: bytes) -> list[Row]:
    text = original.decode("utf-8-sig")
    pool = text.split("static const LPCTSTR kSignatureStrings[] = {", 1)[1].split("};", 1)[0]
    literals = re.findall(r'_T\(("(?:[^"\\]|\\.)*")\)\s*,', pool)
    strings = [ast.literal_eval(value) for value in literals]
    assert len(strings) == 5969
    table = text.split("const CompSigIndex CDbSigs::m_sSigList[] = {", 1)[1].split("};", 1)[0]
    entries = re.findall(r'\{\s*(ENUM_EDITOR_[A-Z]+)\s*,\s*\{([\d,\s]+)\}\s*\}', table)
    editors = {"ENUM_EDITOR_UNSET": 0, "ENUM_EDITOR_CAM": 1, "ENUM_EDITOR_SW": 2, "ENUM_EDITOR_UNSURE": 3}
    rows = []
    for enum, fields in entries:
        indexes = [int(value.strip()) for value in fields.split(",")]
        assert len(indexes) == 8 and all(0 <= value < len(strings) for value in indexes)
        rows.append((editors[enum], tuple(strings[index] for index in indexes)))
    assert len(rows) == 3348 and rows[-1][1][0] == "*"
    assert all(len(row[1]) == 8 for row in rows)
    return rows[:-1]


def file_bytes(sections: list[list[Row]], version: str = "03", unicode: bool = True,
               terminator: str = "\0", counts: list[int] | None = None) -> bytes:
    encoding = "utf-16-le" if unicode else "latin-1"
    def text(value):
        return (value + terminator).encode(encoding, errors="surrogatepass")
    out = bytearray(text("JPEGsnoop") + text(version))
    for index, rows in enumerate(sections):
        out += text("*DB*") + struct.pack("<I", len(rows) if counts is None else counts[index])
        for editor, fields in rows:
            values = [fields[0], fields[1], str(editor), fields[2], fields[3]]
            if version != "01":
                values.append(fields[4])
            values += list(fields[5:])
            for value in values:
                out += text(value)
    out += text("*Z*")
    return bytes(out)


def fixture_spec(table: list[Row]) -> tuple[dict[str, bytes], dict[str, dict]]:
    fixtures, common = {}, {}
    unique: Row = (3, ("P34 Make", "P34 Model", "q", "p34-normal", "p34-rotated", "1x1", "", "P34 Software"))
    older: Row = (unique[0], unique[1][:4] + ("",) + unique[1][5:])
    empty = file_bytes([[]])
    assert info(empty) == {"bytes": 48, "sha256": EMPTY_SHA256}
    def add(name, source, loaded, *, version=3, trimmed=False):
        encoded = file_bytes([loaded])
        rewritten = encoded if trimmed or version != 3 else source
        backup = (encoded if trimmed else source) if version != 3 else None
        fixtures[name + ".dat"] = source
        common[name] = {"rows": loaded, "loaded": rewritten, "stored": encoded, "backup": backup}
    add("empty03", empty, [])
    for version in ("01", "02", "03"):
        add("v" + version + "_ansi", file_bytes([[unique]], version, False),
            [older if version == "01" else unique], version=int(version))
    add("v01_unicode", file_bytes([[unique]], "01"), [older], version=1)
    wide: Row = (1, ("P34 \u0416\u4e2d", "\u0123", "\u00e9", "wide-normal", "wide-rotated", "1x1", "", ""))
    low: Row = (1, tuple("".join(chr(unit & 255) for unit in struct.unpack("<" + "H" * (len(value.encode("utf-16-le")) // 2), value.encode("utf-16-le")))
                         for value in wide[1]))
    add("low_byte_unicode", file_bytes([[wide]]), [low])
    add("low_byte_count", file_bytes([[unique]], counts=[0x01000101]), [unique])
    add("newline_terminated", file_bytes([[unique]], terminator="\n"), [unique])
    builtin = table[0]
    rotated: Row = (builtin[0], builtin[1][:3] + (builtin[1][4], builtin[1][3]) + builtin[1][5:])
    add("trim_normal", file_bytes([[builtin, unique]]), [unique], trimmed=True)
    add("trim_rotated", file_bytes([[rotated, unique]]), [unique], trimmed=True)
    add("trim_then_upgrade", file_bytes([[builtin, unique]], "02", False), [unique], version=2, trimmed=True)
    add("trailing_bytes", file_bytes([[unique]]) + b"tail!", [unique])
    second: Row = (1, ("P34 Second", "Model", "q2", "second", "second-rotated", "2x1", "", ""))
    add("multiple_sections", file_bytes([[unique], [second]]), [unique, second])
    assert tuple(common) == COMMON_CASES
    db001: Row = (2, ("", "", "Q90-local", "013BA18D5561625796E986FDBC09F846",
                     "01AC57E12793DFA7C46C704625C5AF0F", "1x1", "", "P123F Local Test"))
    fixtures["db001_expected.dat"] = file_bytes([[db001]])
    assert info(fixtures["db001_expected.dat"]) == {"bytes": 252, "sha256": DB001_SHA256}
    ansi: Row = (unique[0], ("P34 \u00e9",) + unique[1][1:])
    fixtures["nonascii_sbcs.dat"] = file_bytes([[ansi]], unicode=False)
    fixtures["unsupported_version.dat"] = file_bytes([[]], "00")
    fixtures["invalid_editor.dat"] = file_bytes([[(99, unique[1])]])
    fixtures["too_many_sections.dat"] = file_bytes([[unique] * 200, [unique] * 101])
    assert all(0 < len(raw) < 131072 for raw in fixtures.values())
    return fixtures, common


def record_string(value: str) -> bytes:
    raw = value.encode("utf-16-le", errors="surrogatepass")
    return struct.pack("<I", len(raw) // 2) + raw


def expected_records(table: list[Row], fixtures: dict, common: dict) -> list[tuple[str, bytes]]:
    result = []
    def numbers(key, *values):
        result.append((key, struct.pack("<" + "Q" * len(values), *values)))
    def entry(key, row, valid=False):
        result.append((key, struct.pack("<II", int(valid), row[0]) + b"".join(record_string(value) for value in row[1])))
    def dump(key, rows):
        numbers(key + "_counts", len(rows), 3347 + len(rows))
        for index, row in enumerate(rows):
            entry(key + "_query_" + str(index), row)
            entry(key + "_extra_" + str(index), row, True)
            numbers(key + "_user_" + str(index), 1)
    numbers("builtin_counts", 3347, 0, 3347, 8)
    for index, row in enumerate(table):
        entry("table_" + str(index), row)
    result.append(("all_normal_rotated_lookups", bytes([1]) * 6694))
    for index, value in enumerate(IJG):
        result.append(("ijg_" + str(index), record_string(value)))
    numbers("exception_queries", 1, 0, 1, 0, 1, 0, 1, 1, 0, 1, 0, 0)
    numbers("embedded_nul_comment", 0)
    for name, case in common.items():
        dump(name, case["rows"])
        result.append((name + "_loaded_file", case["loaded"]))
        numbers(name + "_backup_exists", case["backup"] is not None)
        if case["backup"] is not None:
            result.append((name + "_backup", case["backup"]))
        result.append((name + "_stored_file", case["stored"]))
    result.append(("missing_created", fixtures["empty03.dat"]))
    db001: Row = (2, ("", "", "Q90-local", "013BA18D5561625796E986FDBC09F846",
                     "01AC57E12793DFA7C46C704625C5AF0F", "1x1", "", "P123F Local Test"))
    for name in ("db001_added", "db001_restarted"):
        dump(name, [db001])
        result.append((name + "_file", fixtures["db001_expected.dat"]))
    result.append(("db001_deleted_file", fixtures["empty03.dat"]))
    dump("db001_deleted", [])
    camera: Row = (1, ("P34 Camera", "Model 1") + db001[1][2:7] + ("",))
    unknown: Row = (3, ("P34 Unknown", "Model 2") + db001[1][2:])
    dump("source_mapping", [camera, unknown])
    result.append(("source_mapping_file", file_bytes([[camera, unknown]])))
    wide: Row = (2, db001[1][:-1] + ("\u0416\U0001f5bc",))
    low: Row = (2, db001[1][:-1] + ("\x16=\xbc",))
    dump("unicode_added", [wide])
    result.append(("unicode_added_file", file_bytes([[wide]])))
    dump("unicode_restarted", [low])
    result.append(("unicode_restarted_file", file_bytes([[wide]])))
    result.append(("unicode_rewritten_file", file_bytes([[low]])))
    maximum: list[Row] = [(1, ("P34 Limit", str(index), "q", "normal", "rotated", "1x1", "", "")) for index in range(300)]
    numbers("maximum_300", 300, 0, 300)
    result.append(("maximum_300_file", file_bytes([maximum])))
    numbers("clean_count", 0)
    result.append(("clean_file", fixtures["empty03.dat"]))
    assert len({key for key, _ in result}) == len(result)
    return result


def encode_records(records: list[tuple[str, bytes]]) -> bytes:
    out = bytearray(b"P34SIG01" + struct.pack("<I", len(records)))
    for key, value in records:
        name = key.encode("ascii")
        out += struct.pack("<I", len(name)) + name + struct.pack("<I", len(value)) + value
    return bytes(out)


def decode_records(raw: bytes) -> list[tuple[str, bytes]]:
    assert raw[:8] == b"P34SIG01" and 12 <= len(raw) < 2000000
    count = struct.unpack_from("<I", raw, 8)[0]
    assert 1 <= count <= 4000
    offset, result, names = 12, [], set()
    for _ in range(count):
        assert offset + 4 <= len(raw)
        length = struct.unpack_from("<I", raw, offset)[0]
        offset += 4
        assert 1 <= length < 128 and offset + length + 4 <= len(raw)
        key = raw[offset:offset + length].decode("ascii")
        assert re.fullmatch(r"[a-z][a-z0-9_]*", key) and key not in names
        names.add(key)
        offset += length
        size = struct.unpack_from("<I", raw, offset)[0]
        offset += 4
        assert size < 1000000 and offset + size <= len(raw)
        result.append((key, raw[offset:offset + size]))
        offset += size
    assert offset == len(raw)
    return result


def verify_records(raw: bytes, expected: list[tuple[str, bytes]]) -> dict:
    records = decode_records(raw)
    assert len(records) == len(expected), (len(records), len(expected))
    for actual, wanted in zip(records, expected):
        assert actual == wanted, ("independent record mismatch", actual[0], info(actual[1]), wanted[0], info(wanted[1]))
    assert raw == encode_records(expected)
    return {"records": len(records), **info(raw)}


def parser_self_check() -> None:
    good = encode_records([("a", b"x"), ("b", b"y")])
    assert decode_records(good) == [("a", b"x"), ("b", b"y")]
    invalid = [good[:size] for size in range(len(good))]
    invalid += [good + b"x", encode_records([("a", b"x"), ("a", b"y")]),
                b"wrongmag" + good[8:], good[:8] + struct.pack("<I", 4001) + good[12:]]
    for raw in invalid:
        try:
            decode_records(raw)
        except (AssertionError, UnicodeError, struct.error):
            continue
        raise AssertionError("invalid evidence accepted")
    try:
        verify_records(encode_records([("a", b"changed")]), [("a", b"expected")])
    except AssertionError:
        return
    raise AssertionError("modified payload accepted")


def execute(command: list[str], log: Path, timeout: int = 180) -> bytes:
    run = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    log.write_bytes(run.stdout)
    log.with_suffix(log.suffix + ".stderr").write_bytes(run.stderr)
    assert run.returncode == 0, (command, run.returncode, run.stdout[-6000:], run.stderr[-6000:])
    return run.stdout


def imports_from(raw: bytes) -> list[str]:
    names = sorted(set(re.findall(rb"^\s+([\w.-]+\.dll)\s*$", raw, re.I | re.M)))
    assert names
    return [name.decode("ascii") for name in names]


def verify_pe(image: bytes, arch: str) -> None:
    assert len(image) > 64 and image[:2] == b"MZ"
    pe = struct.unpack_from("<I", image, 0x3c)[0]
    assert pe + 26 <= len(image) and image[pe:pe + 4] == b"PE\0\0"
    assert struct.unpack_from("<H", image, pe + 4)[0] == MACHINES[arch]
    assert struct.unpack_from("<H", image, pe + 24)[0] == 0x20b


def build(folder: Path, arch: str, kind: str, original: dict[str, bytes], sanitize: bool):
    folder.mkdir()
    legacy = kind == "legacy"
    sources = [ROOT / "tests/P34SignatureDatabaseTest.cpp"]
    if legacy:
        for name, raw in original.items():
            (folder / name).write_bytes(raw)
        sources.append(folder / "DbSigs.cpp")
    else:
        sources.append(ROOT / "source/native_forensic/SignatureDatabase.cpp")
    if os.name == "nt":
        assert not sanitize
        include = ";".join(escape(str(path)) for path in (folder, ROOT / "tests", ROOT / "source"))
        items = "".join('<ClCompile Include="' + escape(str(path)) + '"' +
            ('><WarningLevel>Level3</WarningLevel><TreatWarningAsError>false</TreatWarningAsError></ClCompile>'
             if path.name == "DbSigs.cpp" else '/>') for path in sources)
        defines = "NDEBUG;_CONSOLE;UNICODE;_UNICODE;NOMINMAX;" + ("P34_DB_LEGACY;" if legacy else "")
        project = f'''<?xml version="1.0" encoding="utf-8"?>
<Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
<ItemGroup Label="ProjectConfigurations"><ProjectConfiguration Include="Release|{arch}"><Configuration>Release</Configuration><Platform>{arch}</Platform></ProjectConfiguration></ItemGroup>
<PropertyGroup Label="Globals"><ProjectGuid>{{17A3D720-425B-48CD-8D51-C208BC349C77}}</ProjectGuid><WindowsTargetPlatformVersion>10.0</WindowsTargetPlatformVersion></PropertyGroup>
<Import Project="$(VCTargetsPath)\\Microsoft.Cpp.Default.props"/>
<PropertyGroup Label="Configuration"><ConfigurationType>Application</ConfigurationType><PlatformToolset>v145</PlatformToolset><UseOfMfc>{"Static" if legacy else "false"}</UseOfMfc><UseOfAtl>false</UseOfAtl><CharacterSet>Unicode</CharacterSet><UseDebugLibraries>false</UseDebugLibraries></PropertyGroup>
<Import Project="$(VCTargetsPath)\\Microsoft.Cpp.props"/>
<PropertyGroup><OutDir>$(ProjectDir)</OutDir><IntDir>$(ProjectDir)obj\\</IntDir><TargetName>Signature{kind}</TargetName></PropertyGroup>
<ItemDefinitionGroup><ClCompile><PrecompiledHeader>NotUsing</PrecompiledHeader><RuntimeLibrary>MultiThreaded</RuntimeLibrary><LanguageStandard>stdcpp23</LanguageStandard><Optimization>MaxSpeed</Optimization><ExceptionHandling>Sync</ExceptionHandling><WarningLevel>Level4</WarningLevel><TreatWarningAsError>true</TreatWarningAsError><PreprocessorDefinitions>{defines}%(PreprocessorDefinitions)</PreprocessorDefinitions><AdditionalIncludeDirectories>{include};%(AdditionalIncludeDirectories)</AdditionalIncludeDirectories><AdditionalOptions>/utf-8 %(AdditionalOptions)</AdditionalOptions></ClCompile><Link><SubSystem>Console</SubSystem></Link></ItemDefinitionGroup>
<ItemGroup>{items}</ItemGroup><Import Project="$(VCTargetsPath)\\Microsoft.Cpp.targets"/>
</Project>'''
        project_path = folder / "project.vcxproj"
        project_path.write_text(project, encoding="utf-8")
        command = ["msbuild", str(project_path), "/m:2", "/p:Configuration=Release", "/p:Platform=" + arch, "/v:normal"]
        execute(command, folder / "build.log", 300)
        binary = folder / ("Signature" + kind + ".exe")
        verify_pe(binary.read_bytes(), arch)
        imports = imports_from(execute(["dumpbin", "/nologo", "/dependents", str(binary)], folder / "imports.txt", 60))
        if not legacy:
            assert not any(re.match(r"(?:mfc|atl|msvc[pr]|vcruntime|ucrtbase|api-ms-win-crt-)", name, re.I) for name in imports)
        details = {"imports": imports, "uses_real_mfc": legacy}
    else:
        assert kind == "native"
        compiler = shutil.which("g++")
        assert compiler
        binary = folder / "SignatureNative"
        command = [compiler, "-std=c++23", "-O2", "-Wall", "-Wextra", "-Werror", "-pthread"]
        command += [str(path) for path in sources] + ["-o", str(binary)]
        if sanitize:
            command += ["-fsanitize=undefined", "-fno-sanitize-recover=undefined"]
        execute(command, folder / "build.log", 300)
        details = {"uses_real_mfc": False, "portable_ubsan": sanitize}
    return binary, {"binary": {"name": binary.name, **info(binary.read_bytes())}, "command": command, **details}


def verify_disk(folder: Path, common: dict, expected: list[tuple[str, bytes]]) -> dict:
    values = dict(expected)
    wanted = {}
    for name, case in common.items():
        wanted[name + "/JPEGsnoop_db.dat"] = case["stored"]
        if case["backup"] is not None:
            wanted[name + "/JPEGsnoop_db.dat.bak"] = case["backup"]
    wanted.update({"db001/JPEGsnoop_db.dat": values["db001_deleted_file"],
                   "source_mapping/JPEGsnoop_db.dat": values["source_mapping_file"],
                   "unicode_submission/JPEGsnoop_db.dat": values["unicode_rewritten_file"],
                   "maximum/JPEGsnoop_db.dat": values["clean_file"],
                   "records.bin": encode_records(expected)})
    actual = {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*") if path.is_file()}
    assert actual == wanted, ("unexpected or altered owned DB files", set(actual) ^ set(wanted))
    return {name: info(raw) for name, raw in sorted(actual.items())}


def verify_run(folder: Path, require_windows: bool = True) -> dict:
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    windows = report["os"] == "nt"
    assert report["schema"] == SCHEMA and (not require_windows or windows)
    assert report["status"] == ("PASS" if windows else "PASS_NATIVE_PORTABLE")
    original = legacy_sources()
    assert report["legacy_sources"] == {name: {"blob": LEGACY_BLOBS[name], **info(raw)} for name, raw in original.items()}
    assert report["trial_sources"] == trial_sources()
    table = table_rows(original["Signatures.inl"])
    fixtures, common = fixture_spec(table)
    expected = expected_records(table, fixtures, common)
    assert {path.name: path.read_bytes() for path in (folder / "fixtures").iterdir()} == fixtures
    assert report["fixtures"] == {name: info(raw) for name, raw in fixtures.items()}
    assert (folder / "expected.bin").read_bytes() == encode_records(expected)
    assert report["expected"] == verify_records(encode_records(expected), expected)
    kinds = ("native", "legacy") if windows else ("native",)
    assert set(report["builds"]) == set(kinds)
    for kind in kinds:
        details = report["builds"][kind]
        lane = folder / kind
        assert details["records"] == verify_records((lane / "cases/records.bin").read_bytes(), expected)
        assert details["owned_files"] == verify_disk(lane / "cases", common, expected)
        assert (lane / "common.log").read_bytes().splitlines() == [b"PASS signature_database_common"]
        assert not (lane / "common.log.stderr").read_bytes()
        binary = ("Signature" + kind + ".exe") if windows else "SignatureNative"
        image = (lane / binary).read_bytes()
        assert details["binary"] == {"name": binary, **info(image)}
        assert details["uses_real_mfc"] == (kind == "legacy")
        if windows:
            verify_pe(image, report["arch"])
            imports = imports_from((lane / "imports.txt").read_bytes())
            assert imports == details["imports"]
            if kind == "native":
                assert not any(re.match(r"(?:mfc|atl|msvc[pr]|vcruntime|ucrtbase|api-ms-win-crt-)", name, re.I) for name in imports)
        else:
            assert details["portable_ubsan"] is True
        if kind == "legacy":
            for name, raw in original.items():
                assert (lane / name).read_bytes() == raw
    assert report["native_cases"] == list(NATIVE_CASES)
    assert (folder / "native/native-only.log").read_bytes().splitlines() == [("PASS " + name).encode() for name in NATIVE_CASES]
    assert not (folder / "native/native-only.log.stderr").read_bytes()
    return {"status": report["status"], "revision": report["revision"], "arch": report["arch"],
            "records": report["expected"], "trial_sources": report["trial_sources"], "fixtures": report["fixtures"],
            "native_cases": len(NATIVE_CASES) - 1, "runtime_variants": list(kinds)}


def main() -> None:
    parser_self_check()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cross", type=Path)
    parser.add_argument("--arch", choices=MACHINES, default="x64")
    parser.add_argument("--sanitize", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    if args.cross:
        x64 = verify_run(args.cross / "x64")
        arm = verify_run(args.cross / "ARM64")
        portable = verify_run(args.cross / "portable", require_windows=False)
        assert x64["arch"] == "x64" and arm["arch"] == "ARM64" and portable["status"] == "PASS_NATIVE_PORTABLE"
        for key in ("revision", "records", "trial_sources", "fixtures", "native_cases"):
            assert x64[key] == arm[key] == portable[key], key
        result = {"status": "PASS", "gate": "NATIVE_SIGNATURE_DATABASE_COMPONENT_ONLY", "x64": x64,
                  "ARM64": arm, "portable": portable, "frontend_persistence_adapter": "NOT_INTEGRATED"}
        (out / "comparison.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": "PASS", "comparison": str(out / "comparison.json")}, indent=2))
        return
    original = legacy_sources()
    report = {"schema": SCHEMA, "status": "FAIL", "arch": args.arch, "os": os.name,
              "revision": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
              "legacy_sources": {name: {"blob": LEGACY_BLOBS[name], **info(raw)} for name, raw in original.items()},
              "trial_sources": trial_sources(), "builds": {}}
    try:
        table = table_rows(original["Signatures.inl"])
        fixtures, common = fixture_spec(table)
        expected = expected_records(table, fixtures, common)
        (out / "fixtures").mkdir()
        for name, raw in fixtures.items():
            (out / "fixtures" / name).write_bytes(raw)
        report["fixtures"] = {name: info(raw) for name, raw in fixtures.items()}
        (out / "expected.bin").write_bytes(encode_records(expected))
        report["expected"] = verify_records(encode_records(expected), expected)
        for kind in (("native", "legacy") if os.name == "nt" else ("native",)):
            lane = out / kind
            binary, details = build(lane, args.arch, kind, original, args.sanitize)
            report["builds"][kind] = details
            if kind == "legacy":
                assert len(str(lane / "cases/trim_then_upgrade/JPEGsnoop_db.dat.bak")) < 200, "legacy path bound"
            stdout = execute([str(binary), str(out / "fixtures"), str(lane / "cases")], lane / "common.log")
            assert stdout.splitlines() == [b"PASS signature_database_common"]
            assert not (lane / "common.log.stderr").read_bytes()
            details["records"] = verify_records((lane / "cases/records.bin").read_bytes(), expected)
            details["owned_files"] = verify_disk(lane / "cases", common, expected)
            if kind == "native":
                stdout = execute([str(binary), str(out / "fixtures")], lane / "native-only.log")
                assert stdout.splitlines() == [("PASS " + name).encode() for name in NATIVE_CASES]
                assert not (lane / "native-only.log.stderr").read_bytes()
                report["native_cases"] = list(NATIVE_CASES)
            assert {path.name: path.read_bytes() for path in (out / "fixtures").iterdir()} == fixtures
        assert report["trial_sources"] == trial_sources(), "sources changed during qualification"
        report["status"] = "PASS" if os.name == "nt" else "PASS_NATIVE_PORTABLE"
        report["actual_mfc_runtime"] = "PASS" if os.name == "nt" else "NOT_RUN_WINDOWS_REQUIRED"
        report["frontend_persistence_adapter"] = "NOT_INTEGRATED"
    except Exception as error:
        report["error"] = str(error)
        raise
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "report": str(out / "report.json"), "records": report["expected"]}, indent=2))


if __name__ == "__main__":
    main()
