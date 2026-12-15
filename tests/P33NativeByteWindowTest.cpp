// Actual old WindowBuf differential runner and independent native edge tests.
// GPL-2.0-or-later.
#ifdef P33_LEGACY
#include "stdafx.h"
#include "WindowBuf.h"
#include "JPEGsnoopDoc.h"
CWinApp gP33Application;
#else
#include "../source/native_core/ByteWindow.h"
#include "../source/native_core/AnalysisLog.h"
#endif

#include <algorithm>
#include <array>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <initializer_list>
#include <iostream>
#include <limits>
#include <memory>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
namespace fs = std::filesystem;
using Bytes = std::vector<std::uint8_t>;
#ifdef P33_LEGACY
using Window = CwindowBuf;
using Offset = unsigned long;
#else
namespace core = jpegsnoop::core;
using Window = core::NativeWindow;
using Offset = Window::Offset;
#endif

void Require(bool condition, const char* name) {
    if (!condition) throw std::runtime_error(name);
}
void Pass(const char* name) { std::cout << "PASS " << name << '\n'; }

std::wstring WidePath(const fs::path& path) {
#ifdef _WIN32
    return path.wstring();
#else
    const auto bytes = path.string();
    return {bytes.begin(), bytes.end()}; // qualified POSIX byte-path boundary
#endif
}

void Le(Bytes& out, std::uint64_t value, unsigned count) {
    for (unsigned i = 0; i < count; ++i)
        out.push_back(static_cast<std::uint8_t>(value >> (i * 8)));
}

class Records {
public:
    void Add(std::string_view key, std::span<const std::uint8_t> value) {
        Require(key.size() <= 128 && value.size() < 1000000, "record bounds");
        Le(data_, key.size(), 4);
        data_.insert(data_.end(), key.begin(), key.end());
        Le(data_, value.size(), 4);
        data_.insert(data_.end(), value.begin(), value.end());
        ++count_;
    }
    void Numbers(std::string_view key, std::initializer_list<std::uint64_t> values) {
        Bytes raw;
        for (const auto value : values) Le(raw, value, 8);
        Add(key, raw);
    }
    void Text(std::string_view key, const std::wstring& value) {
        Bytes raw;
        Le(raw, value.size(), 4);
        for (const auto unit : value) {
            Require(static_cast<std::uint32_t>(unit) <= 65535, "UTF-16 unit record");
            Le(raw, static_cast<std::uint32_t>(unit), 2);
        }
        Add(key, raw);
    }
    void State(std::string_view key, Window& window) {
        Numbers(key, {window.GetBufOk(), window.GetPosEof(), window.OverlayGetNum()});
    }
    void Write(const fs::path& path) const {
        Bytes output{'P','3','3','O','U','T','0','1'};
        Le(output, count_, 4);
        output.insert(output.end(), data_.begin(), data_.end());
        std::ofstream file(path, std::ios::binary | std::ios::trunc);
        file.write(reinterpret_cast<const char*>(output.data()),
                   static_cast<std::streamsize>(output.size()));
        Require(static_cast<bool>(file), "write records");
    }
private:
    Bytes data_;
    unsigned count_ = 0;
};

Bytes ReadBytes(Window& window, Offset offset, unsigned count, bool clean = false) {
    Bytes result(count);
    for (unsigned i = 0; i < count; ++i) result[i] = window.Buf(offset + i, clean);
    return result;
}

std::wstring ReadText(Window& window, unsigned method, Offset offset, unsigned length) {
#ifdef P33_LEGACY
    CString value;
#else
    std::wstring value;
#endif
    switch (method) {
    case 0: value = window.BufReadStr(offset); break;
    case 1: value = window.BufReadStrn(offset, length); break;
    case 2: value = window.BufReadUniStr(offset); break;
    case 3: value = window.BufReadUniStr2(offset, length); break;
    default: throw std::runtime_error("string method");
    }
#ifdef P33_LEGACY
    return {value.GetString(), static_cast<std::size_t>(value.GetLength())};
#else
    return value;
#endif
}

void ReportOverlayLines(Window& window, Records& records) {
#ifdef P33_LEGACY
    CDocLog log;
    window.ReportOverlays(&log);
    const auto count = log.GetNumLinesLocal();
    records.Numbers("overlay_report_count", {count});
    for (unsigned i = 0; i < count; ++i) {
        CString line;
        COLORREF color = 0;
        log.GetLineLogLocal(i, line, color);
        records.Text("overlay_report_" + std::to_string(i),
            {line.GetString(), static_cast<std::size_t>(line.GetLength())});
        records.Numbers("overlay_color_" + std::to_string(i), {color});
    }
#else
    core::AnalysisLog log;
    window.ReportOverlays(&log);
    records.Numbers("overlay_report_count", {log.Count()});
    for (std::size_t i = 0; i < log.Count(); ++i) {
        records.Text("overlay_report_" + std::to_string(i), log.Get(i)->text);
        records.Numbers("overlay_color_" + std::to_string(i), {log.Get(i)->color});
    }
#endif
}

void Common(const fs::path& input, const fs::path& output) {
#ifdef P33_LEGACY
    CFile file(WidePath(input).c_str(), CFile::modeRead | CFile::shareDenyNone);
    // The frozen original has new[]/scalar-delete UB. Keep just this one old
    // instance alive to process exit; never execute that known-invalid delete.
    // Native ownership/destruction is exercised separately under UBSan.
#ifdef P33_BRIDGE
    auto storage = std::make_unique<Window>();
#else
    auto* storage = new Window;
#endif
    Window& window = *storage;
    window.BufFileSet(&file);
#else
    core::ReadOnlyFileReader file;
    core::IoError error = core::IoError::none;
    Require(file.Open({WidePath(input), {}}, error), "open common input");
    Window window;
    Require(window.BufFileSet(&file), "bind common input");
#endif
    Records records;
    records.State("initial", window);
    const Offset eof = window.GetPosEof();
    Require(eof == 393473, "fixture length");
    window.BufLoadWindow(0); // initialize the original's otherwise unset bounds
    records.State("loaded", window);
    records.Add("bytes", ReadBytes(window, 64, 8));
    records.Numbers("words", {window.BufX(64, 1), window.BufX(64, 2),
        window.BufX(64, 2, true), window.BufX(64, 4), window.BufX(64, 4, true)});
    Offset advanced = 64;
    const auto one = window.BufRdAdv1(advanced, false);
    const auto two = window.BufRdAdv2(advanced, false);
    const auto four = window.BufRdAdv4(advanced, true);
    records.Numbers("advancing", {one, two, four, advanced});
    unsigned cached = 0xface;
    const bool cachedHit = window.BufReadCachedBE16(64, cached);
    records.Numbers("cached_word_hit", {cachedHit, cached});
    cached = 0xface;
    const bool cachedMiss = window.BufReadCachedBE16(131072, cached);
    records.Numbers("cached_word_miss", {cachedMiss, cached});
    records.Numbers("cross_word", {window.BufX(131071, 4), window.GetBufOk()});
    records.Numbers("backward_refill", {window.Buf(0), window.GetBufOk()});
    records.Numbers("tail", {window.Buf(eof - 1), window.GetBufOk()});
    records.Numbers("eof", {window.Buf(eof), window.GetBufOk()});
    records.Numbers("sticky_byte", {window.Buf(eof - 2), window.GetBufOk()});
    records.Numbers("sticky_word", {window.BufX(eof - 3, 2), window.GetBufOk()});
    std::array<std::uint8_t, 3> tail{};
    const bool tailChecked = window.BufReadExportSpanChecked(eof - 3, tail.data(), 3);
    records.Numbers("checked_tail", {tailChecked, window.GetBufOk()});
    records.Add("checked_tail_bytes", tail);
    std::array<std::uint8_t, 4> permissive{};
    window.BufReadExportSpan(eof - 2, permissive.data(), 4);
    records.Add("permissive_eof", permissive);
    records.State("permissive_eof_state", window);
    std::array<std::uint8_t, 2> rejected{0xcc, 0xcc};
    const bool beyond = window.BufReadExportSpanChecked(eof - 1, rejected.data(), 2);
    records.Numbers("checked_outside", {beyond, window.GetBufOk()});
    records.Add("checked_outside_untouched", rejected);
    const bool empty = window.BufReadExportSpanChecked(eof, rejected.data(), 0);
    const bool nullEmpty = window.BufReadExportSpanChecked(eof, nullptr, 0);
    records.Numbers("checked_empty", {empty, nullEmpty, window.GetBufOk()});
    Bytes span(131091);
    const bool spanOk = window.BufReadExportSpanChecked(131050, span.data(),
                                                       static_cast<Offset>(span.size()));
    records.Numbers("checked_cross_windows", {spanOk, window.GetBufOk()});
    records.Add("checked_cross_bytes", span);

    std::array<std::uint8_t, 4> first{0x11, 0x22, 0x33, 0x44};
    std::array<std::uint8_t, 2> second{0xaa, 0xbb};
    Require(window.OverlayInstall(99, first.data(), 4, 100, 12, 34, 5, 6, -7, 8, -9), "first overlay");
    Require(window.OverlayInstall(0, second.data(), 2, 102, 56, 78, 9, 10, 11, -12, 13), "second overlay");
    records.Add("overlay_overlap", ReadBytes(window, 100, 4));
    records.Add("overlay_clean", ReadBytes(window, 100, 4, true));
    records.Numbers("overlay_word_is_clean", {window.BufX(100, 4)});
    std::uint8_t* overlay = nullptr;
    unsigned length = 0, begin = 0;
    const bool got = window.OverlayGet(0, overlay, length, begin);
    records.Numbers("overlay_get", {got, length, begin, window.OverlayGetNum()});
    Require(got && overlay, "overlay pointer");
    records.Add("overlay_storage", std::span<const std::uint8_t>(overlay, 500));
    overlay[1] = 0x66;
    records.Numbers("overlay_pointer_edit", {window.Buf(101)});
    cached = 0xface;
    const bool disabledCache = window.BufReadCachedBE16(100, cached);
    records.Numbers("overlay_disables_shortcuts", {window.BufSkipNonFF(100), disabledCache, cached});
    ReportOverlayLines(window, records);
    window.OverlayRemove();
    records.Add("overlay_remove_latest", ReadBytes(window, 100, 4));
    std::uint8_t* saved = overlay;
    length = 77; begin = 88;
    const bool removed = window.OverlayGet(1, overlay, length, begin);
    records.Numbers("overlay_get_disabled", {removed, overlay == saved, length, begin});
    window.OverlayRemoveAll();
    records.Add("overlay_remove_all", ReadBytes(window, 100, 4));
    Require(window.OverlayInstall(0, nullptr, 0, 100, 0, 0, 0, 0, 0, 0, 0), "empty overlay");
    records.Numbers("zero_overlay", {window.OverlayGetNum(), window.Buf(100), window.BufSkipNonFF(100)});
    window.OverlayRemoveAll();
    std::array<std::uint8_t, 499> maximum{};
    maximum.fill(0x7f);
    Require(window.OverlayInstall(100, maximum.data(), 499, 1000, 0, 0, 0, 0, 0, 0, 0), "499 bytes");
    Require(window.OverlayGet(0, overlay, length, begin), "499 get");
    records.Numbers("maximum_overlay", {length, begin});
    records.Add("maximum_overlay_storage", std::span<const std::uint8_t>(overlay, 500));
    window.OverlayRemoveAll();
    Require(window.OverlayAlloc(499), "last allocation");
    records.Numbers("allocate_is_inactive", {window.OverlayGetNum()});
    for (unsigned i = 0; i < 500; ++i) {
        const auto value = static_cast<std::uint8_t>(i);
        auto writable = value;
        Require(window.OverlayInstall(0, &writable, 1, 1000 + i, i, 0, 0, 0, 0, 0, 0), "500 entries");
    }
    records.Numbers("five_hundred_overlays", {window.OverlayGetNum(), window.Buf(1000),
        window.Buf(1256), window.Buf(1499)});
    window.OverlayRemoveAll();
    std::array<std::uint8_t, 3> beyondData{9, 8, 7};
    Require(window.OverlayInstall(0, beyondData.data(), 3, static_cast<unsigned>(eof - 1),
        0, 0, 0, 0, 0, 0, 0), "tail overlay");
    window.BufLoadWindow(eof - 1);
    records.Numbers("overlay_beyond_eof", {window.Buf(eof - 1), window.Buf(eof),
        window.Buf(eof + 1), window.GetBufOk()});
    rejected.fill(0xcc);
    const bool outsideOverlay = window.BufReadExportSpanChecked(eof, rejected.data(), 1);
    records.Numbers("overlay_checked_outside", {outsideOverlay, rejected[0], window.GetBufOk()});
    records.Numbers("overlay_clean_eof", {window.Buf(eof, true), window.GetBufOk()});
    window.OverlayRemoveAll();

    records.Text("string_printable", ReadText(window, 0, 100, 0));
    records.Text("string_bounded", ReadText(window, 1, 100, 5));
    records.Text("string_empty", ReadText(window, 1, 100, 0));
    records.Text("string_255", ReadText(window, 0, 500, 0));
    records.Text("low_byte_terminator", ReadText(window, 2, 256, 0));
    records.Text("utf16_nul", ReadText(window, 3, 256, 4));
    records.Text("utf16_surrogates", ReadText(window, 3, 300, 4));
    records.Text("utf16_empty", ReadText(window, 3, 300, 0));
    records.Text("utf16_255", ReadText(window, 3, 4096, 300));
    records.Text("utf16_eof", ReadText(window, 3, eof - 3, 5));
    records.State("utf16_eof_state", window);

    window.BufLoadWindow(0);
    window.ResetSignatureSearchStats();
    Offset found = 0x12345678;
    const bool firstSoi = window.BufSearch(0, 0xffd8ff, 3, true, found);
    records.Numbers("search_excludes_start", {firstSoi, found, window.GetBufOk(),
                                             window.GetSignatureSkipBytes()});
    const bool secondSoi = window.BufSearch(found, 0xffd8ff, 3, true, found);
    records.Numbers("search_across_window", {secondSoi, found, window.GetBufOk()});
    const bool wordForward = window.BufSearch(63, 0x01234567, 4, true, found);
    records.Numbers("search_word_forward", {wordForward, found});
    const bool wordBack = window.BufSearch(65, 0x01234567, 4, false, found);
    records.Numbers("search_word_backward", {wordBack, found});
    const bool noWord = window.BufSearch(64, 0x01234567, 4, true, found);
    records.Numbers("search_final_probe_failure", {noWord, found, window.GetBufOk()});
    const bool paddedWord = window.BufSearch(eof - 4, 0xffd8ff00, 4, true, found);
    records.Numbers("search_permissive_final_probe", {paddedWord, found, window.GetBufOk()});
    const bool atZero = window.BufSearch(0, 0xff, 1, false, found);
    records.Numbers("search_backward_zero", {atZero, found, window.GetBufOk()});
    std::array<std::uint8_t, 5> sequence{'A','B','A','B','C'};
    found = 0x12345678;
    const bool rewound = window.BufSearchX(2047, sequence.data(), 5, true, found);
    records.Numbers("searchx_overlap_rewind", {rewound, found});
    std::array<std::uint8_t, 5> reverse{'C','B','A','B','A'};
    const bool backwards = window.BufSearchX(2055, reverse.data(), 5, false, found);
    records.Numbers("searchx_backward_sequence", {backwards, found});
    std::array<std::uint8_t, 3> soi{0xff, 0xd8, 0xff};
    found = 0x12345678;
    const bool clipped = window.BufSearchX(eof - 4, soi.data(), 3, true, found);
    records.Numbers("searchx_legacy_tail_stop", {clipped, found, window.GetBufOk()});
    std::array<std::uint8_t, 1> ff{0xff};
    const bool last = window.BufSearchX(eof - 2, ff.data(), 1, true, found);
    records.Numbers("searchx_last_byte", {last, found, window.GetBufOk()});
    Offset uninitialized;
    const bool written = window.BufSearch(63, 0x01234567, 4, true, uninitialized);
    Require(written, "search assigns output on success");
    records.Numbers("search_uninitialized_output", {written, uninitialized});
    Offset uninitializedX;
    const bool writtenX = window.BufSearchX(2047, sequence.data(), 5, true, uninitializedX);
    Require(writtenX, "searchx assigns output on success");
    records.Numbers("searchx_uninitialized_output", {writtenX, uninitializedX});
    records.Write(output);
    Pass("byte_window_common");
}

#ifndef P33_LEGACY
class FaultReader final : public core::RandomAccessReader {
public:
    explicit FaultReader(std::uint64_t bytes) : size(bytes) {}
    std::uint64_t Size() const noexcept override { return size; }
    core::ReadResult ReadAt(std::uint64_t offset, std::span<std::uint8_t> destination) override {
        ++reads;
        lastOffset = offset;
        lastCount = destination.size();
        if (fail) return {0, core::IoError::read_failed};
        if (oversized) return {destination.size() + 1, core::IoError::none};
        if (offset > size) return {0, core::IoError::invalid_range};
        const auto count = (std::min)(destination.size(),
            static_cast<std::size_t>((std::min)(size - offset, std::uint64_t{131072})));
        const auto actual = shortRead ? (std::min)(count, std::size_t{2}) : count;
        for (std::size_t i = 0; i < actual; ++i) {
            const auto absolute = offset + i;
            destination[i] = static_cast<std::uint8_t>(absolute ^ (absolute >> 8));
        }
        return {actual, core::IoError::none};
    }
    std::uint64_t size;
    bool fail = false, shortRead = false, oversized = false;
    unsigned reads = 0;
    std::uint64_t lastOffset = 0;
    std::size_t lastCount = 0;
};

void NativeOnly(const fs::path& sparse) {
    FaultReader reader(64);
    Window window;
    Require(window.Buf(0) == 0 && !window.GetBufOk(), "unbound parser");
    std::array<std::uint8_t, 64> out{};
    Require(!window.BufReadExportSpanChecked(0, out.data(), 0), "unbound export");
    Require(window.Bind(reader, {0, 64}), "bind normal");
    Require(window.Buf(7) == 7 && window.GetBufOk(), "normal read");
    Require(!window.Bind(reader, {65, 0}) && window.Buf(7) == 7,
            "invalid bind preserves old view");
    Require(!window.Bind(reader, {63, 2}), "range subtraction");
    Require(!window.Bind(reader, {(std::numeric_limits<std::uint64_t>::max)(), 5}), "offset overflow");
    Require(!window.BufFileSet(nullptr) && window.Buf(7) == 7, "null preserves binding");
    window.BufFileUnset();
    Require(!window.IsBound() && window.Buf(7) == 0 && !window.GetBufOk(), "unset invalidates cache");
    Pass("binding_lifetime_and_invalid_ranges");

    FaultReader huge((std::uint64_t{1} << 32) + 8192);
    Require(!window.BufFileSet(&huge) && window.LastIssue() == core::WindowIssue::view_too_large,
            "no 64 to 32 truncation");
    const std::uint64_t base = (std::uint64_t{1} << 32) + 4096;
    Require(window.Bind(huge, {base, 64}), "64-bit bounded view");
    Require(window.Buf(0) == 0x10 && window.Buf(31) == 0x0f, "physical base data");
    Require(huge.lastOffset == base && huge.lastCount == 64, "read bounded physical window");
    Require(window.BufReadExportSpanChecked(0, out.data(), 64), "bounded export span");
    for (unsigned i = 0; i < out.size(); ++i)
        Require(out[i] == static_cast<std::uint8_t>(i ^ 0x10), "independent physical bytes");
    Require(window.Buf(64) == 0 && !window.GetBufOk() && huge.lastCount <= 64, "no view escape");
    Pass("physical_64_bit_parser_32_bit_view");

    reader.shortRead = true;
    Require(window.Bind(reader, {0, 64}), "short bind");
    Require(window.Buf(1) == 1 && window.GetBufOk(), "permissive short prefix");
    Require(!window.BufReadExportSpanChecked(0, out.data(), 1), "strict rejects short refill");
    reader.shortRead = false;
    reader.fail = true;
    window.BufLoadWindow(0);
    Require(!window.GetBufOk() && window.LastIssue() == core::WindowIssue::read_failed,
            "read error exposed");
    Require(!window.BufReadExportSpanChecked(0, out.data(), 1), "strict rejects read error");
    reader.fail = false;
    reader.oversized = true;
    window.BufLoadWindow(0);
    Require(!window.GetBufOk(), "invalid reader count rejected");
    reader.oversized = false;
    Require(window.BufReadExportSpanChecked(0, out.data(), 64), "later independent operation recovers");
    Pass("short_error_and_invalid_reader_counts");

    FaultReader empty(0);
    Require(window.BufFileSet(&empty), "empty native view permitted");
    Require(window.Buf(0) == 0 && !window.GetBufOk() && empty.reads == 0, "empty does not read");
    Require(window.BufReadExportSpanChecked(0, out.data(), 0), "empty range");
    Require(!window.BufReadExportSpanChecked(0, nullptr, 0), "null empty destination");
    Pass("empty_input_and_zero_ranges");

    Require(window.Bind(reader, {0, 64}), "overlay edge bind");
    std::array<std::uint8_t, 500> data{};
    data.fill(0x55);
    Require(!window.OverlayAlloc(500), "overlay index 500 rejected");
    Require(!window.OverlayInstall(0, data.data(), 500, 0, 0, 0, 0, 0, 0, 0, 0), "500 bytes rejected");
    Require(!window.OverlayInstall(0, nullptr, 1, 0, 0, 0, 0, 0, 0, 0, 0), "null overlay rejected");
    Require(!window.OverlayInstall(0, data.data(), 3, 0xfffffffeu, 0, 0, 0, 0, 0, 0, 0), "overlay arithmetic overflow");
    for (unsigned i = 0; i < 500; ++i)
        Require(window.OverlayInstall(i, data.data(), 1, i, 1, 2, 3, 4, -5, 6, -7), "500 overlay slots");
    Require(!window.OverlayInstall(0, data.data(), 1, 0, 0, 0, 0, 0, 0, 0, 0), "501st rejected");
    const auto* metadata = window.OverlayInfo(499);
    Require(metadata && metadata->start == 499 && metadata->length == 1 && metadata->mcuX == 1 &&
        metadata->mcuY == 2 && metadata->deletedMcus == 3 && metadata->insertedMcus == 4 &&
        metadata->dcY == -5 && metadata->dcCb == 6 && metadata->dcCr == -7, "complete overlay metadata");
    std::uint8_t* pointer = data.data();
    unsigned length = 22, begin = 33;
    Require(!window.OverlayGet(500, pointer, length, begin) && pointer == data.data() &&
        length == 22 && begin == 33, "out-of-bounds get leaves outputs");
    window.OverlayRemoveAll();
    Require(!window.OverlayInfo(499) && window.OverlayGetNum() == 0, "deactivate all");
    Require(window.OverlayInstall(0, data.data(), 2, 0xfffffffeu, 0, 0, 0, 0, 0, 0, 0),
            "last representable byte overlay");
    window.OverlayRemoveAll();
    Pass("overlay_500_bounds_metadata_and_overflow");

    Offset found = 123;
    Require(!window.BufSearch(0, 0, 0, true, found) && found == 123, "zero search length");
    Require(!window.BufSearch(65, 0, 1, true, found), "search invalid start");
    Require(!window.BufSearchX(0, nullptr, 1, true, found), "null pattern");
    Require(!window.BufSearchX(0, data.data(), 0, true, found), "empty pattern");
    Require(window.BufX(0, 3) == 0 && window.LastIssue() == core::WindowIssue::invalid_word_size,
            "invalid word size");
    Pass("invalid_searches_and_word_sizes");

    std::stop_source stopped;
    stopped.request_stop();
    window.SetStopToken(stopped.get_token());
    const auto before = reader.reads;
    window.BufLoadWindow(0);
    Require(reader.reads == before && !window.GetBufOk(), "cancel prevents physical read");
    Require(!window.BufReadExportSpanChecked(0, out.data(), 1), "cancel prevents checked span");
    Require(!window.BufSearch(0, 0x1234, 2, true, found), "cancel stops search");
    Require(window.LastIssue() == core::WindowIssue::cancelled, "cancel status");
    window.SetStopToken({});
    Pass("cooperative_cancellation");

    unsigned done = 0;
    window.SetCallbacks({&done, [](void* context, core::WindowProgress progress) {
        if (progress.done) ++*static_cast<unsigned*>(context);
    }, nullptr});
    std::array<std::uint8_t, 2> pattern{1, 2};
    Require(window.BufSearchX(0, pattern.data(), 2, true, found) && found == 1 && done == 1,
            "typed search completion callback");
    window.SetCallbacks({nullptr, nullptr, [](void*, core::WindowIssue) {
        throw std::runtime_error("diagnostic observer");
    }});
    bool threw = false;
    try { window.OverlayAlloc(500); }
    catch (const std::runtime_error& error) { threw = std::string_view(error.what()) == "diagnostic observer"; }
    Require(threw, "observer exception remains visible");
    window.SetCallbacks({});
    Pass("progress_and_diagnostic_boundaries");

    core::ReadOnlyFileReader physical;
    core::IoError error = core::IoError::none;
    Require(physical.Open({WidePath(sparse), (std::uint64_t{1} << 32) + 8}, error), "open real sparse file");
    Require(window.Bind(physical, {std::uint64_t{1} << 32, 8}), "real sparse bounded view");
    std::array<std::uint8_t, 8> tail{};
    Require(window.BufReadExportSpanChecked(0, tail.data(), 8) &&
        tail == std::array<std::uint8_t, 8>{'N','a','t','i','v','e','6','4'}, "actual 64-bit seek bytes");
    const auto atEof = physical.ReadAt(physical.Size(), out);
    Require(atEof.bytes == 0 && atEof.error == core::IoError::none, "EOF read result");
    const auto prefix = physical.ReadAt(physical.Size() - 2, out);
    Require(prefix.bytes == 2 && prefix.error == core::IoError::none && out[0] == '6' && out[1] == '4',
            "read-only reader returns available prefix");
    window.BufFileUnset();
    physical.Close();
    Require(physical.ReadAt(0, out).error == core::IoError::invalid_range, "closed reader fails");
    Pass("actual_read_only_file_above_4_gib");
    Pass("native_byte_window");
}
#endif
} // namespace

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    try {
#ifdef P33_LEGACY
        if (!AfxWinInit(::GetModuleHandleW(nullptr), nullptr, ::GetCommandLineW(), 0))
            throw std::runtime_error("AfxWinInit");
#endif
        if (argc == 3) { Common(fs::path(argv[1]), fs::path(argv[2])); return 0; }
#ifndef P33_LEGACY
        if (argc == 2) { NativeOnly(fs::path(argv[1])); return 0; }
#endif
        return 2;
    } catch (const std::exception& error) {
        std::cerr << "FAIL " << error.what() << '\n';
        return 1;
    }
}
