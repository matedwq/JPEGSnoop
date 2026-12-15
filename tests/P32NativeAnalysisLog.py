#!/usr/bin/env python3
"""P3 native colored-log contract and isolated MFC bridge trial.

Native and legacy runners consume one independently modelled binary operation
fixture. On Windows the original DocLog source is byte-identical; a real MFC
CDocument test subclass replaces only the GUI sink. The native runner never
includes MFC. Existing product source and report-writer encoding are untouched.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
from xml.sax.saxutils import escape


ROOT = Path(__file__).resolve().parents[1]
LEGACY_BLOBS = {
    "DocLog.cpp": "db4267ecfc55efd05a4f1da80db0701c52221981",
    "DocLog.h": "38074b74d824725e14b41af2542da2f2c02c108a",
    "snoop.h": "b651a7e717c9250be101ec663534790d7360ce51",
    "stdafx.h": "d335d8df8b47b74767e73fde3c4269ff284a0977",
}
MACHINES = {"x64": 0x8664, "ARM64": 0xaa64}
TRIAL_SOURCES = ("source/native_core/AnalysisLog.h", "tests/P32NativeAnalysisLog.py",
                 "tests/P32NativeAnalysisLogTest.cpp", "tests/P32LegacyLogSink.h")


def info(raw: bytes) -> dict:
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def legacy_sources() -> dict[str, bytes]:
    result = {}
    for name, blob in LEGACY_BLOBS.items():
        raw = subprocess.check_output(["git", "-C", str(ROOT), "cat-file", "blob", blob])
        assert hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest() == blob
        result[name] = raw
    assert re.search(rb"^#define QUICKLOG\s*$", result["snoop.h"], re.M)
    assert result["DocLog.cpp"].count(b"DOCLOG_MAX_LINES") == 2
    return result


def utf16(text: str) -> tuple[int, ...]:
    raw = text.encode("utf-16le", errors="surrogatepass")
    return struct.unpack("<" + "H" * (len(raw) // 2), raw)


def operations() -> tuple[list[tuple], dict[int, str]]:
    result = []
    names = {}
    def add(code, argument=0, text=""):
        result.append((code, argument, utf16(text)))
    def snap(label):
        number = len(names)
        names[number] = label
        add(5, number)
    snap("initial_quick_local")
    for style in range(6):
        add(4, style, "style " + str(style))
    add(4, 0, "")
    add(4, 2, "already\n")
    add(4, 1, "\u0416\u4e2d\U0001f5bc\0tail")
    add(4, 4, "unpaired \ud800 end")
    add(4, 5, "long " + "x" * 8192)
    snap("colors_newlines_utf16_nul_and_long_line")
    add(1, 0)
    add(4, 3, "disabled local")
    add(2, 0)
    snap("disabled_and_quick_toggle_no_flush")
    add(1, 1)
    add(4, 3, "local even when quick is off")
    add(3, 1)
    snap("attachment_clears_local")
    for style in range(6):
        add(4, style, "sink " + str(style))
    add(1, 0)
    add(4, 4, "disabled sink")
    add(1, 1)
    snap("immediate_six_colors_and_disabled_sink")
    add(2, 1)
    add(4, 2, "buffered while attached")
    snap("attached_quick_buffers")
    add(2, 0)
    add(4, 5, "immediate after quick off")
    snap("quick_off_preserves_buffer_without_flush")
    add(3, 0)
    add(4, 0, "detached local")
    snap("detach_preserves_buffer")
    add(3, 1)
    add(2, 1)
    add(4, 1, "will be cleared by same attachment")
    add(3, 1)
    snap("reattachment_clears_buffer")
    add(3, 0)
    add(1, 0)
    add(0)
    add(4, 4, "clear does not enable")
    snap("clear_preserves_flags_and_sink_history")
    add(1, 1)
    for index in range(30000):
        add(4, index % 6, "line " + str(index))
    snap("exact_30000_lines")
    add(4, 3, "first rejected line")
    snap("one_warning_colored_sentinel_without_newline")
    add(4, 4, "second rejected line")
    add(4, 0, "third rejected line")
    snap("later_rejections_do_not_replace_sentinel")
    add(0)
    add(4, 5, "after clear")
    snap("clear_restarts_local_budget")
    add(3, 1)
    add(2, 0)
    for index in range(30002):
        add(4, index % 6, "direct")
    snap("local_cap_does_not_truncate_immediate_sink")
    return result, names


def make_fixture(folder: Path) -> dict:
    sequence, names = operations()
    fixture = bytearray(b"P32LOG01" + struct.pack("<I", len(sequence)))
    for code, argument, text in sequence:
        fixture += struct.pack("<III", code, argument, len(text))
        fixture += struct.pack("<" + "H" * len(text), *text)
    # Independent model: fixed RGB triples and literal limit, no C++ parser,
    # header constants, generated native results or adapter helpers as oracle.
    colors = [(1, 1, 1), (1, 1, 255), (32, 32, 255),
              (128, 1, 1), (255, 1, 1), (16, 128, 16)]
    colors = [red | (green << 8) | (blue << 16) for red, green, blue in colors]
    enabled, buffered, attached = True, True, False
    local, sink = [], []
    expected = bytearray(b"P32OUT01" + struct.pack("<I", len(names)))
    counts = []
    for code, argument, text in sequence:
        if code == 0:
            local = []
        elif code == 1:
            enabled = bool(argument)
        elif code == 2:
            buffered = bool(argument)
        elif code == 3:
            attached = bool(argument)
            if attached:
                local = []
        elif code == 4 and enabled:
            color = colors[argument]
            if attached and not buffered:
                sink.append((color, text + (10,)))
            elif len(local) < 30000:
                local.append((color, text + (10,)))
            elif len(local) == 30000:
                local.append((color, utf16("*** TOO MANY LINES IN REPORT -- TRUNCATING ***")))
        elif code == 5:
            expected += struct.pack("<IIII", argument, int(buffered), len(local), len(sink))
            for color, units in local + sink:
                expected += struct.pack("<II", color, len(units))
                expected += struct.pack("<" + "H" * len(units), *units)
            counts.append({"id": argument, "name": names[argument], "local": len(local),
                           "delivered": len(sink), "quick": buffered})
    fixture_path = folder / "operations.bin"
    expected_path = folder / "expected.bin"
    fixture_path.write_bytes(fixture)
    expected_path.write_bytes(expected)
    return {"operations": len(sequence), "snapshots": counts,
            "fixture": info(fixture), "expected": info(expected)}


def bridge_sources(original: dict[str, bytes]) -> dict[str, bytes]:
    header = original["DocLog.h"]
    private = header.index(b"private:\r\n")
    new_header = header[:private] + (
        b"private:\r\n\tjpegsnoop::core::AnalysisLog m_log;\r\n};\r\n")
    new_header = new_header.replace(b"#pragma once\r\n", b"#pragma once\r\n\r\n#include \"native_core/AnalysisLog.h\"\r\n", 1)
    old_source = original["DocLog.cpp"]
    prefix = old_source[:old_source.index(b"//\r\n// Initialize the log")]
    writer = old_source[old_source.index(b"// Save the current log to text file"):]
    implementation = '''#include <limits>
#include <new>
#include <string_view>

namespace {
using jpegsnoop::core::AnalysisLog;
using jpegsnoop::core::AnalysisStyle;
static_assert(DOCLOG_MAX_LINES == AnalysisLog::MaximumLines);

void AppendToDocument(void* context, std::wstring_view text, std::uint32_t color)
{
    if (text.size() > static_cast<std::size_t>((std::numeric_limits<int>::max)()))
        AfxThrowMemoryException();
    auto* document = static_cast<CJPEGsnoopDoc*>(static_cast<CDocument*>(context));
    document->AppendToLog(CString(text.data(), static_cast<int>(text.size())),
        static_cast<COLORREF>(color));
}

void AppendAnalysisLine(AnalysisLog& log, AnalysisStyle style, const CString& text)
{
    try {
        log.Append(style, std::wstring_view(text.GetString(),
            static_cast<std::size_t>(text.GetLength())));
    } catch (const std::bad_alloc&) {
        AfxThrowMemoryException();
    }
}
} // namespace

CDocLog::CDocLog() : m_log(false)
{
#ifdef QUICKLOG
    m_log.SetBuffered(true);
#endif
}
CDocLog::~CDocLog(void) = default;
void CDocLog::Enable() { m_log.SetEnabled(true); }
void CDocLog::Disable() { m_log.SetEnabled(false); }
void CDocLog::SetQuickMode(bool value) { m_log.SetBuffered(value); }
bool CDocLog::GetQuickMode() { return m_log.Buffered(); }
void CDocLog::Clear() { m_log.Clear(); }
void CDocLog::SetDoc(CDocument* document)
{
    m_log.SetSink(document ? jpegsnoop::core::AnalysisSink{document, AppendToDocument}
                          : jpegsnoop::core::AnalysisSink{});
}
'''
    for method, style in (("AddLine", "text"), ("AddLineHdr", "header"),
                          ("AddLineHdrDesc", "description"), ("AddLineWarn", "warning"),
                          ("AddLineErr", "error"), ("AddLineGood", "good")):
        implementation += f"void CDocLog::{method}(CString text) {{ AppendAnalysisLine(m_log, AnalysisStyle::{style}, text); }}\n"
    implementation += '''
unsigned CDocLog::GetNumLinesLocal() { return static_cast<unsigned>(m_log.Count()); }
bool CDocLog::GetLineLogLocal(unsigned index, CString& text, COLORREF& color)
{
    const auto* line = m_log.Get(index);
    if (!line) return false;
    if (line->text.size() > static_cast<std::size_t>((std::numeric_limits<int>::max)()))
        AfxThrowMemoryException();
    text = CString(line->text.data(), static_cast<int>(line->text.size()));
    color = static_cast<COLORREF>(line->color);
    return true;
}

'''
    new_source = prefix + implementation.replace("\n", "\r\n").encode("ascii") + writer
    original_writer = old_source[old_source.index(b"void CDocLog::DoLogSave"):]
    assert new_source[new_source.index(b"void CDocLog::DoLogSave"):] == original_writer
    return {"DocLog.h": new_header, "DocLog.cpp": new_source}


def prepare_bridge(folder: Path, original: dict[str, bytes]) -> dict:
    candidate = folder / "candidate/source"
    candidate.mkdir(parents=True)
    bridge = bridge_sources(original)
    patch = bytearray()
    manifest = {}
    for name in ("DocLog.h", "DocLog.cpp"):
        (candidate / name).write_bytes(bridge[name])
        path = "source/" + name
        patch += f"diff --git a/{path} b/{path}\n".encode("ascii")
        patch += "".join(difflib.unified_diff(original[name].decode("latin1").splitlines(keepends=True),
            bridge[name].decode("latin1").splitlines(keepends=True),
            fromfile="a/" + path, tofile="b/" + path)).encode("latin1")
        manifest[path] = {"before": info(original[name]), "after": info(bridge[name])}
    patch_path = folder / "P32AnalysisLogBridge.patch"
    patch_path.write_bytes(patch)
    native = ROOT / "source/native_core/AnalysisLog.h"
    (candidate / "native_core").mkdir()
    (candidate / "native_core/AnalysisLog.h").write_bytes(native.read_bytes())
    # Verify the review patch in an isolated two-file checkout, never in the
    # shared product tree. No commits, branch moves or production modifications.
    replay = folder / "patch-replay"
    (replay / "source").mkdir(parents=True)
    for name in ("DocLog.h", "DocLog.cpp"):
        (replay / "source" / name).write_bytes(original[name])
    subprocess.run(["git", "init", "--quiet", str(replay)], check=True)
    apply = ["git", "-C", str(replay), "-c", "core.autocrlf=false", "-c",
             "core.whitespace=trailing-space,space-before-tab,cr-at-eol", "apply"]
    subprocess.run([*apply, "--check", str(patch_path.resolve())], check=True)
    subprocess.run([*apply, str(patch_path.resolve())], check=True)
    for name in ("DocLog.h", "DocLog.cpp"):
        assert (replay / "source" / name).read_bytes() == bridge[name]
    return {"files": manifest, "patch": {"path": str(patch_path), **info(patch)},
            "native_header": info(native.read_bytes()), "writer_body_identical": True,
            "isolated_patch_replay": True}


def execute(command: list[str], log: Path, timeout=180) -> bytes:
    completed = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, timeout=timeout)
    log.write_bytes(completed.stdout)
    log.with_suffix(log.suffix + ".stderr").write_bytes(completed.stderr)
    if completed.returncode:
        raise RuntimeError(f"command failed ({completed.returncode}): {command!r}\n"
            + (completed.stdout + completed.stderr).decode("utf-8", errors="replace")[-12000:])
    return completed.stdout


def build(folder: Path, arch: str, kind: str, original: dict[str, bytes], sanitize: bool) -> tuple[Path, dict]:
    folder.mkdir()
    legacy = kind != "native"
    sources = [ROOT / "tests/P32NativeAnalysisLogTest.cpp"]
    if legacy:
        copied = original if kind == "legacy" else {**original, **bridge_sources(original)}
        for name in ("DocLog.cpp", "DocLog.h", "snoop.h", "stdafx.h"):
            (folder / name).write_bytes(copied[name])
        (folder / "JPEGsnoopDoc.h").write_bytes((ROOT / "tests/P32LegacyLogSink.h").read_bytes())
        sources.append(folder / "DocLog.cpp")
    if os.name == "nt":
        assert not sanitize
        include = ";".join(escape(str(path)) for path in (folder, ROOT / "tests", ROOT / "source"))
        items = "".join('<ClCompile Include="' + escape(str(path)) + '"' +
            ('><WarningLevel>Level3</WarningLevel><TreatWarningAsError>false</TreatWarningAsError></ClCompile>'
             if path.name == "DocLog.cpp" else '/>') for path in sources)
        definitions = "NDEBUG;_CONSOLE;UNICODE;_UNICODE;NOMINMAX;" + ("P32_LEGACY;" if legacy else "")
        project = f'''<?xml version="1.0" encoding="utf-8"?>
<Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
<ItemGroup Label="ProjectConfigurations"><ProjectConfiguration Include="Release|{arch}"><Configuration>Release</Configuration><Platform>{arch}</Platform></ProjectConfiguration></ItemGroup>
<PropertyGroup Label="Globals"><ProjectGuid>{{BD2BAA63-0926-4C5F-9887-B18236FD69EF}}</ProjectGuid><WindowsTargetPlatformVersion>10.0</WindowsTargetPlatformVersion></PropertyGroup>
<Import Project="$(VCTargetsPath)\\Microsoft.Cpp.Default.props"/>
<PropertyGroup Label="Configuration"><ConfigurationType>Application</ConfigurationType><PlatformToolset>v145</PlatformToolset><UseOfMfc>{"Static" if legacy else "false"}</UseOfMfc><UseOfAtl>false</UseOfAtl><CharacterSet>Unicode</CharacterSet><UseDebugLibraries>false</UseDebugLibraries></PropertyGroup>
<Import Project="$(VCTargetsPath)\\Microsoft.Cpp.props"/>
<PropertyGroup><OutDir>$(ProjectDir)</OutDir><IntDir>$(ProjectDir)obj\\</IntDir><TargetName>AnalysisLog{kind}</TargetName></PropertyGroup>
<ItemDefinitionGroup><ClCompile><PrecompiledHeader>NotUsing</PrecompiledHeader><RuntimeLibrary>MultiThreaded</RuntimeLibrary><LanguageStandard>stdcpp23</LanguageStandard><Optimization>MaxSpeed</Optimization><ExceptionHandling>Sync</ExceptionHandling><WarningLevel>Level4</WarningLevel><TreatWarningAsError>true</TreatWarningAsError><PreprocessorDefinitions>{definitions}%(PreprocessorDefinitions)</PreprocessorDefinitions><AdditionalIncludeDirectories>{include};%(AdditionalIncludeDirectories)</AdditionalIncludeDirectories><AdditionalOptions>/utf-8 %(AdditionalOptions)</AdditionalOptions></ClCompile><Link><SubSystem>Console</SubSystem></Link></ItemDefinitionGroup>
<ItemGroup>{items}</ItemGroup><Import Project="$(VCTargetsPath)\\Microsoft.Cpp.targets"/>
</Project>'''
        project_path = folder / "project.vcxproj"
        project_path.write_text(project, encoding="utf-8")
        command = ["msbuild", str(project_path), "/m:2", "/p:Configuration=Release",
                   "/p:Platform=" + arch, "/v:normal"]
        execute(command, folder / "build.log", 300)
        binary = folder / ("AnalysisLog" + kind + ".exe")
        raw = binary.read_bytes()
        pe = struct.unpack_from("<I", raw, 0x3C)[0]
        assert raw[pe:pe + 4] == b"PE\0\0" and struct.unpack_from("<H", raw, pe + 4)[0] == MACHINES[arch]
        imports = execute(["dumpbin", "/nologo", "/dependents", str(binary)], folder / "imports.txt", 60)
        names = sorted(set(re.findall(rb"^\s+([\w.-]+\.dll)\s*$", imports, re.I | re.M)))
        assert names
        if not legacy:
            assert not any(re.match(rb"(?:mfc|atl|msvc[pr]|vcruntime|ucrtbase|api-ms-win-crt-)", name, re.I) for name in names), names
        details = {"imports": [name.decode("ascii") for name in names], "uses_real_mfc": legacy}
    else:
        assert kind == "native"
        compiler = shutil.which("g++")
        assert compiler
        binary = folder / "AnalysisLogNative"
        command = [compiler, "-std=c++23", "-O2", "-Wall", "-Wextra", "-Werror",
                   str(sources[0]), "-o", str(binary)]
        if sanitize:
            command += ["-fsanitize=undefined", "-fno-sanitize-recover=undefined"]
        execute(command, folder / "build.log")
        details = {"uses_real_mfc": False, "portable_ubsan": sanitize}
    return binary, {"binary": {"path": str(binary), **info(binary.read_bytes())},
                    "command": command, **details}


def verify_run(folder: Path, require_windows: bool = True) -> dict:
    """Replay archived bytes against a newly regenerated independent oracle."""
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    windows = report["os"] == "nt"
    assert not require_windows or windows, "Windows runtime evidence required"
    assert report["status"] == ("PASS" if windows else "PASS_NATIVE_PORTABLE")
    original = legacy_sources()
    expected_legacy = {name: {"blob": LEGACY_BLOBS[name], **info(raw)} for name, raw in original.items()}
    assert report["legacy_sources"] == expected_legacy
    assert report["trial_sources"] == {name: info((ROOT / name).read_bytes()) for name in TRIAL_SOURCES}
    assert report["native_header"] == info((ROOT / "source/native_core/AnalysisLog.h").read_bytes())
    with tempfile.TemporaryDirectory(prefix="jpegsnoop-p32-oracle-") as temporary:
        regenerated = Path(temporary)
        metadata = make_fixture(regenerated)
        assert report["fixture"] == metadata
        fixture = (regenerated / "operations.bin").read_bytes()
        expected = (regenerated / "expected.bin").read_bytes()
    assert (folder / "operations.bin").read_bytes() == fixture
    assert (folder / "expected.bin").read_bytes() == expected
    assert report["bridge"]["writer_body_identical"] is True
    assert report["bridge"]["isolated_patch_replay"] is True
    bridge = bridge_sources(original)
    for name in ("DocLog.h", "DocLog.cpp"):
        raw = (folder / "candidate/source" / name).read_bytes()
        assert raw == bridge[name]
        assert report["bridge"]["files"]["source/" + name] == {
            "before": info(original[name]), "after": info(raw)}
    assert report["bridge"]["patch"]["sha256"] == info((folder / "P32AnalysisLogBridge.patch").read_bytes())["sha256"]
    kinds = ("native", "legacy", "bridge") if windows else ("native",)
    assert set(report["builds"]) == set(kinds)
    for kind in kinds:
        built = report["builds"][kind]
        raw = (folder / kind / "records.bin").read_bytes()
        assert raw == expected and built["records"] == info(raw), kind
        assert (folder / kind / "common.log").read_bytes().splitlines() == [b"PASS analysis_log_common"]
        assert not (folder / kind / "common.log.stderr").read_bytes()
        filename = ("AnalysisLog" + kind + ".exe") if windows else "AnalysisLogNative"
        image = (folder / kind / filename).read_bytes()
        assert info(image) == {key: built["binary"][key] for key in ("bytes", "sha256")}
        if windows:
            pe = struct.unpack_from("<I", image, 0x3C)[0]
            assert image[pe:pe + 4] == b"PE\0\0"
            assert struct.unpack_from("<H", image, pe + 4)[0] == MACHINES[report["arch"]]
        if kind != "native":
            expected_source = original if kind == "legacy" else {**original, **bridge}
            for name in ("DocLog.h", "DocLog.cpp", "snoop.h", "stdafx.h"):
                assert (folder / kind / name).read_bytes() == expected_source[name]
            assert (folder / kind / "JPEGsnoopDoc.h").read_bytes() == (ROOT / "tests/P32LegacyLogSink.h").read_bytes()
    assert (folder / "native/native-only.log").read_bytes().splitlines() == [b"PASS native_analysis_log_ownership_and_exceptions"]
    assert not (folder / "native/native-only.log.stderr").read_bytes()
    return {"status": report["status"], "arch": report["arch"], "revision": report["revision"],
            "operations": metadata["operations"], "snapshots": len(metadata["snapshots"]),
            "records": metadata["expected"], "runtime_variants": list(kinds),
            "trial_sources": report["trial_sources"]}


def main() -> None:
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
        arm64 = verify_run(args.cross / "ARM64")
        assert x64["arch"] == "x64" and arm64["arch"] == "ARM64"
        assert x64["revision"] == arm64["revision"]
        assert x64["records"] == arm64["records"]
        assert x64["trial_sources"] == arm64["trial_sources"]
        result = {"status": "PASS", "gate": "NATIVE_ANALYSIS_LOG_CONTRACT_ONLY",
                  "x64": x64, "ARM64": arm64, "full_product_integration": "NOT_ATTEMPTED"}
        if (args.cross / "portable").is_dir():
            portable = verify_run(args.cross / "portable", require_windows=False)
            assert portable["status"] == "PASS_NATIVE_PORTABLE"
            assert portable["records"] == x64["records"]
            assert portable["trial_sources"] == x64["trial_sources"]
            assert portable["revision"] == x64["revision"]
            result["portable"] = portable
        (out / "comparison.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": "PASS", "comparison": str(out / "comparison.json")}, indent=2))
        return
    original = legacy_sources()
    report = {"status": "FAIL", "scope": "Native AnalysisLog and isolated MFC bridge only",
              "legacy_sources": {name: {"blob": LEGACY_BLOBS[name], **info(raw)} for name, raw in original.items()},
              "native_header": info((ROOT / "source/native_core/AnalysisLog.h").read_bytes()),
              "trial_sources": {name: info((ROOT / name).read_bytes()) for name in TRIAL_SOURCES},
              "revision": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
              "arch": args.arch, "os": os.name, "builds": {}}
    try:
        report["fixture"] = make_fixture(out)
        report["bridge"] = prepare_bridge(out, original)
        expected = (out / "expected.bin").read_bytes()
        kinds = ("native", "legacy", "bridge") if os.name == "nt" else ("native",)
        for kind in kinds:
            folder = out / kind
            binary, details = build(folder, args.arch, kind, original, args.sanitize)
            report["builds"][kind] = details
            stdout = execute([str(binary), str(out / "operations.bin"), str(folder / "records.bin")],
                             folder / "common.log", 90)
            assert stdout.splitlines() == [b"PASS analysis_log_common"], stdout
            actual = (folder / "records.bin").read_bytes()
            assert actual == expected, (kind, "independent line/color/state oracle mismatch", info(actual), info(expected))
            details["records"] = info(actual)
            if kind == "native":
                stdout = execute([str(binary)], folder / "native-only.log")
                assert stdout.splitlines() == [b"PASS native_analysis_log_ownership_and_exceptions"], stdout
        report["status"] = "PASS" if os.name == "nt" else "PASS_NATIVE_PORTABLE"
        report["legacy_and_bridge_runtime"] = "PASS" if os.name == "nt" else "NOT_RUN_WINDOWS_REQUIRED"
        report["full_product_integration"] = "NOT_ATTEMPTED"
    except Exception as error:
        report["error"] = str(error)
        raise
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "report": str(out / "report.json"),
                      "bridge_patch": report["bridge"]["patch"]["path"]}, indent=2))


if __name__ == "__main__":
    main()
