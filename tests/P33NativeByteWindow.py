#!/usr/bin/env python3
"""Qualify a native parser window against frozen real MFC WindowBuf and bytes.

Only new core/test files are built. An isolated legacy frontend bridge is also
compiled on Windows; the actual tracked frontend is never edited by this test.
Linux exercises the native component under UBSan, not an imitation of MFC.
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
    "WindowBuf.cpp": "abc6181f4e33db9a0958bca8ceeb4d240036719b",
    "WindowBuf.h": "e5ac40c54a47ee00c727f7903ab5b379c11561c7",
    "LegacyScanFast.h": "cd717ad66e154ae3f3bc9cda6d1cc44935b314f6",
    "LegacyExportSpan.h": "263a2e087a0c00237e4043cfa58b32cb54c02a06",
    "DocLog.cpp": "db4267ecfc55efd05a4f1da80db0701c52221981",
    "DocLog.h": "38074b74d824725e14b41af2542da2f2c02c108a",
    "snoop.h": "b651a7e717c9250be101ec663534790d7360ce51",
    "stdafx.h": "d335d8df8b47b74767e73fde3c4269ff284a0977",
}
MACHINES = {"x64": 0x8664, "ARM64": 0xaa64}
TRIAL_SOURCES = (
    "source/native_core/RandomAccess.h", "source/native_core/RandomAccess.cpp",
    "source/native_core/ByteWindow.h", "source/native_core/ByteWindow.cpp",
    "source/native_core/ReadOnlyInput.h", "source/native_core/ReadOnlyInput.cpp",
    "source/native_core/AnalysisLog.h", "source/LegacyScanFast.h",
    "source/LegacyExportSpan.h", "source/SafeExport.h",
    "tests/P33NativeByteWindowTest.cpp", "tests/P33NativeByteWindow.py",
    "tests/P32LegacyLogSink.h",
)
NATIVE_CASES = (
    "binding_lifetime_and_invalid_ranges", "physical_64_bit_parser_32_bit_view",
    "short_error_and_invalid_reader_counts", "empty_input_and_zero_ranges",
    "overlay_500_bounds_metadata_and_overflow", "invalid_searches_and_word_sizes",
    "cooperative_cancellation", "progress_and_diagnostic_boundaries",
    "actual_read_only_file_above_4_gib", "native_byte_window",
)


def info(raw: bytes) -> dict:
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def legacy_sources() -> dict[str, bytes]:
    result = {}
    for name, blob in LEGACY_BLOBS.items():
        raw = subprocess.check_output(["git", "-C", str(ROOT), "cat-file", "blob", blob])
        assert hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == blob
        result[name] = raw
    assert b"delete m_pBuffer;" in result["WindowBuf.cpp"]
    assert b"nLen < MAX_OVERLAY" in result["WindowBuf.cpp"]
    return result


def fixture_bytes() -> bytes:
    data = bytearray(64 + i % 63 for i in range(393473))
    for where in (0, 16383, 131070, 262143, len(data) - 3):
        data[where:where + 3] = b"\xff\xd8\xff"
    data[64:72] = bytes.fromhex("0123456789abcdef")
    text = b"\x01Alpha\nBeta\x7f\0Ignored"
    data[100:100 + len(text)] = text
    data[256:264] = struct.pack("<4H", 65, 0x416, 0, 0x7f)
    data[300:308] = struct.pack("<4H", 0xd83d, 0xde00, 0x416, 0)
    data[2048:2055] = b"ABABABC"
    data[4096:4096 + 512] = b"A\0" * 256
    return bytes(data)


def expected_records(data: bytes) -> list[tuple[str, bytes]]:
    """Literal truth and byte slices, independent of the native implementation."""
    result = []
    eof = len(data)
    def raw(key, value):
        result.append((key, bytes(value)))
    def nums(key, *values):
        raw(key, struct.pack("<" + "Q" * len(values), *values))
    def text(key, value):
        if isinstance(value, str):
            value = value.encode("utf-16le", errors="surrogatepass")
        else:
            value = struct.pack("<" + "H" * len(value), *value)
        raw(key, struct.pack("<I", len(value) // 2) + value)
    def state(key, good, overlays=0):
        nums(key, good, eof, overlays)
    state("initial", 0)
    state("loaded", 1)
    raw("bytes", data[64:72])
    nums("words", 1, 0x0123, 0x2301, 0x01234567, 0x67452301)
    nums("advancing", 1, 0x2345, 0xcdab8967, 71)
    nums("cached_word_hit", 1, 0x0123)
    nums("cached_word_miss", 0, 0xface)
    nums("cross_word", int.from_bytes(data[131071:131075], "big"), 1)
    nums("backward_refill", 0xff, 1)
    nums("tail", 0xff, 1)
    nums("eof", 0, 0)
    nums("sticky_byte", 0xd8, 0)
    nums("sticky_word", 0xffd8, 0)
    nums("checked_tail", 1, 1)
    raw("checked_tail_bytes", b"\xff\xd8\xff")
    raw("permissive_eof", b"\xd8\xff\0\0")
    state("permissive_eof_state", 0)
    nums("checked_outside", 0, 0)
    raw("checked_outside_untouched", b"\xcc\xcc")
    nums("checked_empty", 1, 0, 0)
    nums("checked_cross_windows", 1, 1)
    raw("checked_cross_bytes", data[131050:131050 + 131091])
    raw("overlay_overlap", bytes.fromhex("1122aabb"))
    raw("overlay_clean", data[100:104])
    nums("overlay_word_is_clean", int.from_bytes(data[100:104], "big"))
    nums("overlay_get", 1, 4, 100, 2)
    raw("overlay_storage", bytes.fromhex("11223344") + bytes(496))
    nums("overlay_pointer_edit", 0x66)
    nums("overlay_disables_shortcuts", 0, 0, 0xface)
    lines = [
        "  Buffer Overlays active: 2\n",
        "    000: MCU[  12,  34] MCU DelLen=[ 5] InsLen=[ 6] DC Offset YCC=[   -7,    8,   -9] Overlay Byte Len=[   4]\n",
        "    001: MCU[  56,  78] MCU DelLen=[ 9] InsLen=[10] DC Offset YCC=[   11,  -12,   13] Overlay Byte Len=[   2]\n",
        "\n",
    ]
    nums("overlay_report_count", 4)
    for index, line in enumerate(lines):
        text("overlay_report_" + str(index), line)
        nums("overlay_color_" + str(index), 0x010101)
    raw("overlay_remove_latest", bytes.fromhex("11663344"))
    nums("overlay_get_disabled", 0, 1, 77, 88)
    raw("overlay_remove_all", data[100:104])
    nums("zero_overlay", 1, data[100], 0)
    nums("maximum_overlay", 499, 1000)
    raw("maximum_overlay_storage", b"\x7f" * 499 + b"\0")
    nums("allocate_is_inactive", 0)
    nums("five_hundred_overlays", 500, 0, 0, 243)
    nums("overlay_beyond_eof", 9, 8, 7, 1)
    nums("overlay_checked_outside", 0, 0xcc, 1)
    nums("overlay_clean_eof", 0, 0)
    text("string_printable", "AlphaBeta")
    text("string_bounded", "Alph")
    text("string_empty", "")
    text("string_255", data[500:755].decode("ascii"))
    text("low_byte_terminator", [65, 0x16, 0])
    text("utf16_nul", [65, 0x416])
    text("utf16_surrogates", [0xd83d, 0xde00, 0x416])
    text("utf16_empty", "")
    text("utf16_255", "A" * 255)
    text("utf16_eof", [0xd8ff, 0xff])
    state("utf16_eof_state", 0)
    nums("search_excludes_start", 1, 16383, 1, 16381)
    nums("search_across_window", 1, 131070, 1)
    nums("search_word_forward", 1, 64)
    nums("search_word_backward", 1, 64)
    nums("search_final_probe_failure", 0, eof - 3, 0)
    nums("search_permissive_final_probe", 1, eof - 3, 0)
    nums("search_backward_zero", 1, 0, 1)
    nums("searchx_overlap_rewind", 1, 2050)
    nums("searchx_backward_sequence", 1, 2054)
    nums("searchx_legacy_tail_stop", 0, 0x12345678, 1)
    nums("searchx_last_byte", 1, eof - 1, 1)
    nums("search_uninitialized_output", 1, 64)
    nums("searchx_uninitialized_output", 1, 2050)
    assert len({key for key, _ in result}) == len(result)
    return result


def encode_records(records: list[tuple[str, bytes]]) -> bytes:
    result = bytearray(b"P33OUT01" + struct.pack("<I", len(records)))
    for key, value in records:
        name = key.encode("ascii")
        result += struct.pack("<I", len(name)) + name + struct.pack("<I", len(value)) + value
    return bytes(result)


def decode_records(raw: bytes) -> list[tuple[str, bytes]]:
    assert raw[:8] == b"P33OUT01" and 12 <= len(raw) < 2000000
    count = struct.unpack_from("<I", raw, 8)[0]
    assert 1 <= count <= 200
    offset = 12
    result = []
    for _ in range(count):
        assert offset + 4 <= len(raw)
        length = struct.unpack_from("<I", raw, offset)[0]
        offset += 4
        assert 1 <= length <= 128 and offset + length + 4 <= len(raw)
        name = raw[offset:offset + length].decode("ascii")
        assert re.fullmatch(r"[a-z][a-z0-9_]*", name)
        offset += length
        size = struct.unpack_from("<I", raw, offset)[0]
        offset += 4
        assert size < 1000000 and offset + size <= len(raw)
        result.append((name, raw[offset:offset + size]))
        offset += size
    assert offset == len(raw) and len({name for name, _ in result}) == count
    return result


def verify_records(raw: bytes, data: bytes) -> dict:
    actual = decode_records(raw)
    expected = expected_records(data)
    assert [name for name, _ in actual] == [name for name, _ in expected]
    for (name, actual_bytes), (_, expected_bytes) in zip(actual, expected):
        assert actual_bytes == expected_bytes, (name, info(actual_bytes), info(expected_bytes),
            actual_bytes[:64].hex(), expected_bytes[:64].hex())
    assert raw == encode_records(expected)
    return {"count": len(actual), **info(raw)}


def parser_self_check() -> None:
    valid = encode_records(expected_records(fixture_bytes()))
    invalid_name = bytearray(valid)
    invalid_name[16] = ord("!")
    malformed = [b"", valid[:-1], valid + b"\0", bytes(invalid_name),
                 b"P33OUT01" + struct.pack("<I", 201),
                 encode_records([("duplicate", b""), ("duplicate", b"")])]
    for value in malformed:
        try:
            decode_records(value)
        except (AssertionError, UnicodeDecodeError, struct.error):
            continue
        raise AssertionError("malformed record accepted")
    incorrect = bytearray(valid)
    incorrect[-1] ^= 1
    try:
        verify_records(bytes(incorrect), fixture_bytes())
    except AssertionError:
        return
    raise AssertionError("incorrect semantic record accepted")


def execute(command: list[str], log: Path, timeout: int = 180) -> bytes:
    run = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    log.write_bytes(run.stdout)
    log.with_suffix(log.suffix + ".stderr").write_bytes(run.stderr)
    assert run.returncode == 0, (command, run.returncode, run.stdout[-6000:], run.stderr[-6000:])
    return run.stdout


def make_fixture(folder: Path) -> dict:
    data = fixture_bytes()
    expected = encode_records(expected_records(data))
    (folder / "input.bin").write_bytes(data)
    (folder / "expected.bin").write_bytes(expected)
    return {"input": info(data), "records": verify_records(expected, data)}


def bridge_sources(original: dict[str, bytes]) -> dict[str, bytes]:
    header = original["WindowBuf.h"]
    private = header.index(b"private:\r\n")
    new_header = header[:private] + '''private:
    class FileReader final : public jpegsnoop::core::RandomAccessReader {
    public:
        CFile* file = nullptr;
        std::uint64_t size = 0;
        std::uint64_t Size() const noexcept override { return size; }
        jpegsnoop::core::ReadResult ReadAt(std::uint64_t offset,
            std::span<std::uint8_t> destination) override;
    } m_reader;
    jpegsnoop::core::NativeWindow m_native;
    CStatusBar* m_status = nullptr;
    static void Progress(void* context, jpegsnoop::core::WindowProgress progress);
    static void Diagnostic(void* context, jpegsnoop::core::WindowIssue issue);
};
'''.replace("\n", "\r\n").encode("ascii")
    new_header = new_header.replace(b'#include "DocLog.h"\r\n',
        b'#include "DocLog.h"\r\n#include "native_core/ByteWindow.h"\r\n', 1)
    # The original inline search-stat accessors become the native delegates.
    new_header = new_header.replace(b"{ m_nSignatureSkipBytes = 0; }",
                                    b"{ m_native.ResetSignatureSearchStats(); }")
    new_header = new_header.replace(b"{ return m_nSignatureSkipBytes; }",
                                    b"{ return m_native.GetSignatureSkipBytes(); }")
    prefix = original["WindowBuf.cpp"].split(b'#include "stdafx.h"', 1)[0]
    body = r'''#include "stdafx.h"
#include "WindowBuf.h"
#include "native_core/AnalysisLog.h"

#include <algorithm>
#include <limits>
#include <new>

namespace {
using jpegsnoop::core::IoError;
using jpegsnoop::core::NativeWindow;
using jpegsnoop::core::WindowIssue;
static_assert(MAX_BUF_WINDOW == NativeWindow::WindowBytes);
static_assert(MAX_BUF_WINDOW_REV == NativeWindow::ReverseBytes);
static_assert(NUM_OVERLAYS == NativeWindow::MaximumOverlays);
static_assert(MAX_OVERLAY == NativeWindow::OverlayStorage);

[[noreturn]] void NativeMemoryException() { AfxThrowMemoryException(); }

CString ToCString(const std::wstring& text)
{
    if (text.size() > static_cast<std::size_t>((std::numeric_limits<int>::max)()))
        AfxThrowMemoryException();
    return CString(text.data(), static_cast<int>(text.size()));
}

template<class Function>
decltype(auto) NativeAllocation(Function&& function)
{
    try { return function(); }
    catch (const std::bad_alloc&) { NativeMemoryException(); }
}
}

CwindowBuf::CwindowBuf() try
{
    m_native.SetCallbacks({this, nullptr, &CwindowBuf::Diagnostic});
}
catch (const std::bad_alloc&) { NativeMemoryException(); }

CwindowBuf::~CwindowBuf() = default;

jpegsnoop::core::ReadResult CwindowBuf::FileReader::ReadAt(std::uint64_t offset,
    std::span<std::uint8_t> destination)
{
    if (!file || offset > size) return {0, IoError::invalid_range};
    const auto count = static_cast<UINT>((std::min)(size - offset,
        static_cast<std::uint64_t>(destination.size())));
    if (!count) return {0, IoError::none};
    file->Seek(static_cast<LONGLONG>(offset), CFile::begin);
    // Preserve CFileException for unchecked frontend callers. The checked
    // export wrapper below retains the original explicit exception boundary.
    return {file->Read(destination.data(), count), IoError::none};
}

void CwindowBuf::BufFileSet(CFile* file)
{
    ASSERT(file);
    if (!file) { Diagnostic(this, WindowIssue::unbound); return; }
    const auto size = file->GetLength();
    if (size > (std::numeric_limits<NativeWindow::Offset>::max)()) {
        Diagnostic(this, WindowIssue::view_too_large);
        return;
    }
    m_reader.file = file;
    m_reader.size = size;
    m_native.Bind(m_reader, {0, size});
    if (!size) {
        m_reader.file = nullptr;
        m_native.BufFileUnset();
        AfxMessageBox(_T("ERROR: BufFileSet() File length zero"));
    }
}

void CwindowBuf::BufFileUnset()
{
    m_native.BufFileUnset();
    m_reader.file = nullptr;
}

void CwindowBuf::SetStatusBar(CStatusBar* status)
{
    m_status = status;
    m_native.SetCallbacks({this, status ? &CwindowBuf::Progress : nullptr,
        &CwindowBuf::Diagnostic});
}

void CwindowBuf::Progress(void* context, jpegsnoop::core::WindowProgress progress)
{
    auto* self = static_cast<CwindowBuf*>(context);
    if (!self->m_status) return;
    if (progress.done) { self->m_status->SetPaneText(0, _T("Done")); return; }
    CString text;
    const float percent = progress.total ?
        (static_cast<float>(progress.position) * 100.0f) /
        static_cast<float>(progress.total) : 0.0f;
    text.Format(_T("Searching %3.f%% (%lu of %lu)..."), percent,
        static_cast<unsigned long>(progress.position), static_cast<unsigned long>(progress.total));
    self->m_status->SetPaneText(0, text);
}

void CwindowBuf::Diagnostic(void*, WindowIssue issue)
{
    switch (issue) {
    case WindowIssue::unbound:
        AfxMessageBox(_T("ERROR: BufLoadWindow() and no file open")); break;
    case WindowIssue::view_too_large:
    case WindowIssue::invalid_view:
        AfxMessageBox(_T("ERROR: Input view exceeds the parser's 32-bit range")); break;
    case WindowIssue::invalid_word_size:
        AfxMessageBox(_T("ERROR: BufX() with bad size")); break;
    case WindowIssue::invalid_search:
        AfxMessageBox(_T("ERROR: Unexpected nSearchLen")); break;
    case WindowIssue::overlay_limit:
        AfxMessageBox(_T("ERROR: Maximum number of overlays reached")); break;
    case WindowIssue::overlay_length:
    case WindowIssue::overlay_range:
        AfxMessageBox(_T("ERROR: CwindowBuf:OverlayInstall() overlay too large")); break;
    default: break; // EOF and missing input bytes stay nonmodal.
    }
}

bool CwindowBuf::GetBufOk() { return m_native.GetBufOk(); }
unsigned long CwindowBuf::GetPosEof() { return m_native.GetPosEof(); }
void CwindowBuf::BufLoadWindow(unsigned long position) { m_native.BufLoadWindow(position); }
BYTE CwindowBuf::Buf(unsigned long offset, bool clean) { return m_native.Buf(offset, clean); }
unsigned CwindowBuf::BufX(unsigned long offset, unsigned size, bool swap)
{ return m_native.BufX(offset, size, swap); }
bool CwindowBuf::BufReadCachedBE16(unsigned long offset, unsigned& value) const
{ return m_native.BufReadCachedBE16(offset, value); }
unsigned long CwindowBuf::BufSkipNonFF(unsigned long offset) { return m_native.BufSkipNonFF(offset); }
void CwindowBuf::BufReadExportSpan(unsigned long offset, BYTE* out, unsigned long count, bool clean)
{ m_native.BufReadExportSpan(offset, out, count, clean); }
bool CwindowBuf::BufReadExportSpanChecked(unsigned long offset, BYTE* out, unsigned long count, bool clean)
{
    try { return m_native.BufReadExportSpanChecked(offset, out, count, clean); }
    catch (CFileException* error) { error->Delete(); return false; }
}

unsigned char CwindowBuf::BufRdAdv1(unsigned long& offset, bool swap)
{ auto at = static_cast<NativeWindow::Offset>(offset); const auto value = m_native.BufRdAdv1(at, swap); offset = at; return value; }
unsigned short CwindowBuf::BufRdAdv2(unsigned long& offset, bool swap)
{ auto at = static_cast<NativeWindow::Offset>(offset); const auto value = m_native.BufRdAdv2(at, swap); offset = at; return value; }
unsigned CwindowBuf::BufRdAdv4(unsigned long& offset, bool swap)
{ auto at = static_cast<NativeWindow::Offset>(offset); const auto value = m_native.BufRdAdv4(at, swap); offset = at; return value; }

CString CwindowBuf::BufReadStr(unsigned long position)
{ return NativeAllocation([&] { return ToCString(m_native.BufReadStr(position)); }); }
CString CwindowBuf::BufReadStrn(unsigned long position, unsigned count)
{ return NativeAllocation([&] { return ToCString(m_native.BufReadStrn(position, count)); }); }
CString CwindowBuf::BufReadUniStr(unsigned long position)
{ return NativeAllocation([&] { return ToCString(m_native.BufReadUniStr(position)); }); }
CString CwindowBuf::BufReadUniStr2(unsigned long position, unsigned count)
{ return NativeAllocation([&] { return ToCString(m_native.BufReadUniStr2(position, count)); }); }

bool CwindowBuf::BufSearch(unsigned long start, unsigned value, unsigned length, bool forward, unsigned long& found)
{ NativeWindow::Offset at = 0; const bool ok = m_native.BufSearch(start, value, length, forward, at); found = at; return ok; }
bool CwindowBuf::BufSearchX(unsigned long start, BYTE* value, unsigned length, bool forward, unsigned long& found)
{ NativeWindow::Offset at = 0; const bool ok = m_native.BufSearchX(start, value, length, forward, at); if (ok) found = at; return ok; }
bool CwindowBuf::OverlayAlloc(unsigned index)
{ return NativeAllocation([&] { return m_native.OverlayAlloc(index); }); }
bool CwindowBuf::OverlayInstall(unsigned index, BYTE* data, unsigned length, unsigned begin,
    unsigned mcuX, unsigned mcuY, unsigned deleted, unsigned inserted, int dcY, int dcCb, int dcCr)
{ return NativeAllocation([&] { return m_native.OverlayInstall(index, data, length, begin, mcuX, mcuY, deleted, inserted, dcY, dcCb, dcCr); }); }
void CwindowBuf::OverlayRemove() { m_native.OverlayRemove(); }
void CwindowBuf::OverlayRemoveAll() { m_native.OverlayRemoveAll(); }
bool CwindowBuf::OverlayGet(unsigned index, BYTE*& data, unsigned& length, unsigned& begin)
{ return m_native.OverlayGet(index, data, length, begin); }
unsigned CwindowBuf::OverlayGetNum() { return m_native.OverlayGetNum(); }
void CwindowBuf::ReportOverlays(CDocLog* log)
{
    NativeAllocation([&] {
        jpegsnoop::core::AnalysisLog temporary;
        m_native.ReportOverlays(&temporary);
        for (std::size_t index = 0; index < temporary.Count(); ++index) {
            auto line = temporary.Get(index)->text;
            if (!line.empty() && line.back() == L'\n') line.pop_back();
            log->AddLine(ToCString(line));
        }
    });
}
'''
    return {"WindowBuf.h": new_header,
            "WindowBuf.cpp": prefix + body.replace("\n", "\r\n").encode("ascii")}


def prepare_bridge(folder: Path, original: dict[str, bytes]) -> dict:
    candidate = folder / "candidate/source"
    candidate.mkdir(parents=True)
    changed = bridge_sources(original)
    patch = []
    files = {}
    for name, raw in changed.items():
        (candidate / name).write_bytes(raw)
        patch.extend(difflib.unified_diff(original[name].decode("ascii").splitlines(keepends=True),
            raw.decode("ascii").splitlines(keepends=True), fromfile="a/source/" + name,
            tofile="b/source/" + name))
        files["source/" + name] = {"before": info(original[name]), "after": info(raw)}
    patch_path = folder / "P33ByteWindowBridge.patch"
    patch_path.write_bytes("".join(patch).encode("ascii"))
    replay = folder / "patch-replay"
    (replay / "source").mkdir(parents=True)
    for name in changed:
        (replay / "source" / name).write_bytes(original[name])
    subprocess.run(["git", "init", "-q", str(replay)], check=True)
    command = ["git", "-C", str(replay), "-c", "core.autocrlf=false",
               "-c", "core.whitespace=trailing-space,space-before-tab,cr-at-eol", "apply"]
    subprocess.run(command + ["--check", str(patch_path)], check=True)
    subprocess.run(command + [str(patch_path)], check=True)
    for name, raw in changed.items():
        assert (replay / "source" / name).read_bytes() == raw
    return {"files": files, "patch": {"path": str(patch_path), **info(patch_path.read_bytes())},
            "isolated_patch_replay": True,
            "existing_frontend_edited": False,
            "legacy_known_scalar_delete": "ORACLE_INSTANCE_KEPT_TO_PROCESS_EXIT",
            "native_and_bridge_raii_destructors": "EXECUTED"}


def build(folder: Path, arch: str, kind: str, original: dict[str, bytes], sanitize: bool):
    folder.mkdir()
    legacy = kind != "native"
    sources = [ROOT / "tests/P33NativeByteWindowTest.cpp"]
    if legacy:
        copied = original if kind == "legacy" else {**original, **bridge_sources(original)}
        for name, raw in copied.items():
            (folder / name).write_bytes(raw)
        (folder / "JPEGsnoopDoc.h").write_bytes((ROOT / "tests/P32LegacyLogSink.h").read_bytes())
        sources += [folder / "WindowBuf.cpp", folder / "DocLog.cpp"]
    if kind != "legacy":
        sources += [ROOT / "source/native_core" / name for name in
                    ("ByteWindow.cpp", "RandomAccess.cpp", "ReadOnlyInput.cpp")]
    if os.name == "nt":
        assert not sanitize
        include = ";".join(escape(str(path)) for path in (folder, ROOT / "tests", ROOT / "source"))
        items = "".join('<ClCompile Include="' + escape(str(path)) + '"' +
            ('><WarningLevel>Level3</WarningLevel><TreatWarningAsError>false</TreatWarningAsError></ClCompile>'
             if path.name == "DocLog.cpp" or (path.name == "WindowBuf.cpp" and kind == "legacy") else '/>')
            for path in sources)
        definitions = "NDEBUG;_CONSOLE;UNICODE;_UNICODE;NOMINMAX;"
        if legacy:
            definitions += "P33_LEGACY;"
        if kind == "bridge":
            definitions += "P33_BRIDGE;"
        project = f'''<?xml version="1.0" encoding="utf-8"?>
<Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
<ItemGroup Label="ProjectConfigurations"><ProjectConfiguration Include="Release|{arch}"><Configuration>Release</Configuration><Platform>{arch}</Platform></ProjectConfiguration></ItemGroup>
<PropertyGroup Label="Globals"><ProjectGuid>{{AC405D79-4E37-4815-A52E-A46559EC56B2}}</ProjectGuid><WindowsTargetPlatformVersion>10.0</WindowsTargetPlatformVersion></PropertyGroup>
<Import Project="$(VCTargetsPath)\\Microsoft.Cpp.Default.props"/>
<PropertyGroup Label="Configuration"><ConfigurationType>Application</ConfigurationType><PlatformToolset>v145</PlatformToolset><UseOfMfc>{"Static" if legacy else "false"}</UseOfMfc><UseOfAtl>false</UseOfAtl><CharacterSet>Unicode</CharacterSet><UseDebugLibraries>false</UseDebugLibraries></PropertyGroup>
<Import Project="$(VCTargetsPath)\\Microsoft.Cpp.props"/>
<PropertyGroup><OutDir>$(ProjectDir)</OutDir><IntDir>$(ProjectDir)obj\\</IntDir><TargetName>ByteWindow{kind}</TargetName></PropertyGroup>
<ItemDefinitionGroup><ClCompile><PrecompiledHeader>NotUsing</PrecompiledHeader><RuntimeLibrary>MultiThreaded</RuntimeLibrary><LanguageStandard>stdcpp23</LanguageStandard><Optimization>MaxSpeed</Optimization><ExceptionHandling>Sync</ExceptionHandling><WarningLevel>Level4</WarningLevel><TreatWarningAsError>true</TreatWarningAsError><PreprocessorDefinitions>{definitions}%(PreprocessorDefinitions)</PreprocessorDefinitions><AdditionalIncludeDirectories>{include};%(AdditionalIncludeDirectories)</AdditionalIncludeDirectories><AdditionalOptions>/utf-8 %(AdditionalOptions)</AdditionalOptions></ClCompile><Link><SubSystem>Console</SubSystem></Link></ItemDefinitionGroup>
<ItemGroup>{items}</ItemGroup><Import Project="$(VCTargetsPath)\\Microsoft.Cpp.targets"/>
</Project>'''
        project_path = folder / "project.vcxproj"
        project_path.write_text(project, encoding="utf-8")
        command = ["msbuild", str(project_path), "/m:2", "/p:Configuration=Release",
                   "/p:Platform=" + arch, "/v:normal"]
        execute(command, folder / "build.log", 300)
        binary = folder / ("ByteWindow" + kind + ".exe")
        raw = binary.read_bytes()
        pe = struct.unpack_from("<I", raw, 0x3c)[0]
        assert raw[pe:pe + 4] == b"PE\0\0" and struct.unpack_from("<H", raw, pe + 4)[0] == MACHINES[arch]
        imports = execute(["dumpbin", "/nologo", "/dependents", str(binary)], folder / "imports.txt", 60)
        names = sorted(set(re.findall(rb"^\s+([\w.-]+\.dll)\s*$", imports, re.I | re.M)))
        assert names
        if not legacy:
            assert not any(re.match(rb"(?:mfc|atl|msvc[pr]|vcruntime|ucrtbase|api-ms-win-crt-)", name, re.I) for name in names)
        details = {"imports": [name.decode("ascii") for name in names], "uses_real_mfc": legacy}
    else:
        assert kind == "native"
        compiler = shutil.which("g++")
        assert compiler
        binary = folder / "ByteWindowNative"
        command = [compiler, "-std=c++23", "-O2", "-Wall", "-Wextra", "-Werror"]
        command += [str(path) for path in sources] + ["-o", str(binary)]
        if sanitize:
            command += ["-fsanitize=undefined", "-fno-sanitize-recover=undefined"]
        execute(command, folder / "build.log")
        details = {"uses_real_mfc": False, "portable_ubsan": sanitize}
    return binary, {"binary": {"path": str(binary), **info(binary.read_bytes())},
                    "command": command, **details}


def native_edges(binary: Path, folder: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="jpegsnoop-p33-64bit-") as temporary:
        sparse = Path(temporary) / "input-\u0416-\U0001f5bc.bin"
        with sparse.open("wb") as output:
            output.seek(1 << 32)
            output.write(b"Native64")
        before = sparse.stat()
        stdout = execute([str(binary), str(sparse)], folder / "native-only.log")
        assert stdout.splitlines() == [("PASS " + name).encode() for name in NATIVE_CASES], stdout
        after = sparse.stat()
        assert before.st_size == after.st_size == (1 << 32) + 8
        assert before.st_mtime_ns == after.st_mtime_ns
        with sparse.open("rb") as source:
            assert source.read(32) == bytes(32)
            source.seek(1 << 32)
            assert source.read() == b"Native64"
    return {"cases": list(NATIVE_CASES), "sparse_bytes": (1 << 32) + 8,
            "physical_offset": 1 << 32, "payload": info(b"Native64"),
            "source_size_mtime_payload_unchanged": True,
            "temporary_sparse_source_owned_and_removed": True}


def verify_run(folder: Path, require_windows: bool = True) -> dict:
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    windows = report["os"] == "nt"
    assert not require_windows or windows, "Windows runtime evidence required"
    assert report["status"] == ("PASS" if windows else "PASS_NATIVE_PORTABLE")
    original = legacy_sources()
    assert report["legacy_sources"] == {name: {"blob": LEGACY_BLOBS[name], **info(raw)} for name, raw in original.items()}
    assert report["trial_sources"] == {name: info((ROOT / name).read_bytes()) for name in TRIAL_SOURCES}
    data = fixture_bytes()
    expected = encode_records(expected_records(data))
    assert (folder / "input.bin").read_bytes() == data
    assert (folder / "expected.bin").read_bytes() == expected
    assert report["fixture"] == {"input": info(data), "records": verify_records(expected, data)}
    bridge = bridge_sources(original)
    assert report["bridge"]["isolated_patch_replay"] is True
    assert report["bridge"]["existing_frontend_edited"] is False
    for name, raw in bridge.items():
        assert (folder / "candidate/source" / name).read_bytes() == raw
        assert report["bridge"]["files"]["source/" + name] == {
            "before": info(original[name]), "after": info(raw)}
    assert {key: report["bridge"]["patch"][key] for key in ("bytes", "sha256")} == info((folder / "P33ByteWindowBridge.patch").read_bytes())
    kinds = ("native", "legacy", "bridge") if windows else ("native",)
    assert set(report["builds"]) == set(kinds)
    for kind in kinds:
        built = report["builds"][kind]
        raw = (folder / kind / "records.bin").read_bytes()
        assert built["records"] == verify_records(raw, data)
        assert (folder / kind / "common.log").read_bytes().splitlines() == [b"PASS byte_window_common"]
        assert not (folder / kind / "common.log.stderr").read_bytes()
        filename = ("ByteWindow" + kind + ".exe") if windows else "ByteWindowNative"
        image = (folder / kind / filename).read_bytes()
        assert info(image) == {key: built["binary"][key] for key in ("bytes", "sha256")}
        if windows:
            pe = struct.unpack_from("<I", image, 0x3c)[0]
            assert image[pe:pe + 4] == b"PE\0\0"
            assert struct.unpack_from("<H", image, pe + 4)[0] == MACHINES[report["arch"]]
            imports = (folder / kind / "imports.txt").read_bytes()
            names = sorted(set(re.findall(rb"^\s+([\w.-]+\.dll)\s*$", imports, re.I | re.M)))
            assert built["imports"] == [name.decode("ascii") for name in names]
            assert names and built["uses_real_mfc"] == (kind != "native")
            if kind == "native":
                assert not any(re.match(rb"(?:mfc|atl|msvc[pr]|vcruntime|ucrtbase|api-ms-win-crt-)", name, re.I) for name in names)
        if kind != "native":
            source = original if kind == "legacy" else {**original, **bridge}
            for name, value in source.items():
                assert (folder / kind / name).read_bytes() == value
            assert (folder / kind / "JPEGsnoopDoc.h").read_bytes() == (ROOT / "tests/P32LegacyLogSink.h").read_bytes()
    assert report["native_edges"] == {"cases": list(NATIVE_CASES), "sparse_bytes": (1 << 32) + 8,
        "physical_offset": 1 << 32, "payload": info(b"Native64"),
        "source_size_mtime_payload_unchanged": True,
        "temporary_sparse_source_owned_and_removed": True}
    assert (folder / "native/native-only.log").read_bytes().splitlines() == [
        ("PASS " + name).encode() for name in NATIVE_CASES]
    assert not (folder / "native/native-only.log.stderr").read_bytes()
    return {"status": report["status"], "revision": report["revision"], "arch": report["arch"],
            "records": report["fixture"]["records"], "trial_sources": report["trial_sources"],
            "native_cases": len(NATIVE_CASES), "runtime_variants": list(kinds)}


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
        assert x64["arch"] == "x64" and arm["arch"] == "ARM64"
        for key in ("revision", "records", "trial_sources", "native_cases", "runtime_variants"):
            assert x64[key] == arm[key], key
        comparison = {"status": "PASS", "gate": "NATIVE_BYTE_WINDOW_CONTRACT_ONLY", "x64": x64, "ARM64": arm,
                      "full_product_integration": "NOT_ATTEMPTED"}
        if (args.cross / "portable").is_dir():
            portable = verify_run(args.cross / "portable", require_windows=False)
            assert portable["status"] == "PASS_NATIVE_PORTABLE"
            for key in ("revision", "records", "trial_sources", "native_cases"):
                assert portable[key] == x64[key], key
            comparison["portable"] = portable
        (out / "comparison.json").write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": "PASS", "comparison": str(out / "comparison.json")}, indent=2))
        return
    original = legacy_sources()
    report = {"status": "FAIL", "scope": "Native ByteWindow and isolated existing MFC frontend bridge",
              "revision": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
              "arch": args.arch, "os": os.name,
              "legacy_sources": {name: {"blob": LEGACY_BLOBS[name], **info(raw)} for name, raw in original.items()},
              "trial_sources": {name: info((ROOT / name).read_bytes()) for name in TRIAL_SOURCES}, "builds": {}}
    try:
        report["fixture"] = make_fixture(out)
        report["bridge"] = prepare_bridge(out, original)
        before = (out / "input.bin").read_bytes()
        for kind in (("native", "legacy", "bridge") if os.name == "nt" else ("native",)):
            folder = out / kind
            binary, details = build(folder, args.arch, kind, original, args.sanitize)
            report["builds"][kind] = details
            stdout = execute([str(binary), str(out / "input.bin"), str(folder / "records.bin")], folder / "common.log")
            assert stdout.splitlines() == [b"PASS byte_window_common"]
            details["records"] = verify_records((folder / "records.bin").read_bytes(), before)
            if kind == "native":
                report["native_edges"] = native_edges(binary, folder)
            assert (out / "input.bin").read_bytes() == before, "read-only source content"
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
