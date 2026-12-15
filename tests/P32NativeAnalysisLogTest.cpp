// Shared byte-record harness for native, actual legacy and MFC bridge logs.
// GPL-2.0-or-later. Native compilation has no MFC or Windows header dependency.
#ifdef P32_LEGACY
#include "P32LegacyLogSink.h"
#include "DocLog.h"
#else
#include "../source/native_core/AnalysisLog.h"
#endif

#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

#ifdef P32_LEGACY
// The console oracle owns a real MFC application/thread state for CDocument.
CWinApp gP32Application;
#endif

namespace {
struct RawLine {
    std::wstring text;
    std::uint32_t color = 0;
};
void Require(bool okay, const char* message) {
    if (!okay) throw std::runtime_error(message);
}
void Capture(void* destination, const wchar_t* text, std::size_t count, std::uint32_t color) {
    static_cast<std::vector<RawLine>*>(destination)->push_back({std::wstring(text, count), color});
}

class TestLog {
public:
    std::vector<RawLine> delivered;
#ifdef P32_LEGACY
    CDocLog log;
    CJPEGsnoopDoc document;
    TestLog() { document.observer = &delivered; document.receive = Capture; }
    void Enabled(bool value) { if (value) log.Enable(); else log.Disable(); }
    void Buffered(bool value) { log.SetQuickMode(value); }
    bool Buffered() { return log.GetQuickMode(); }
    void Sink(bool value) { log.SetDoc(value ? &document : nullptr); }
    void Clear() { log.Clear(); }
    std::size_t Count() { return log.GetNumLinesLocal(); }
    bool Get(std::uint32_t index, RawLine& output) {
        CString text(output.text.data(), static_cast<int>(output.text.size()));
        COLORREF color = output.color;
        const bool found = log.GetLineLogLocal(index, text, color);
        output = {std::wstring(text.GetString(), static_cast<std::size_t>(text.GetLength())),
                  static_cast<std::uint32_t>(color)};
        return found;
    }
    void Append(unsigned style, const std::wstring& text) {
        Require(text.size() <= static_cast<std::size_t>((std::numeric_limits<int>::max)()), "CString length");
        const CString value(text.data(), static_cast<int>(text.size()));
        switch (style) {
        case 0: log.AddLine(value); break;
        case 1: log.AddLineHdr(value); break;
        case 2: log.AddLineHdrDesc(value); break;
        case 3: log.AddLineWarn(value); break;
        case 4: log.AddLineErr(value); break;
        case 5: log.AddLineGood(value); break;
        default: throw std::runtime_error("unknown style");
        }
    }
#else
    jpegsnoop::core::AnalysisLog log;
    void Enabled(bool value) { log.SetEnabled(value); }
    void Buffered(bool value) { log.SetBuffered(value); }
    bool Buffered() const { return log.Buffered(); }
    void Sink(bool value) {
        log.SetSink(value ? jpegsnoop::core::AnalysisSink{&delivered,
            [](void* context, std::wstring_view text, std::uint32_t color) {
                Capture(context, text.data(), text.size(), color);
            }} : jpegsnoop::core::AnalysisSink{});
    }
    void Clear() { log.Clear(); }
    std::size_t Count() const { return log.Count(); }
    bool Get(std::uint32_t index, RawLine& output) const {
        const auto* line = log.Get(index);
        if (!line) return false;
        output = {line->text, line->color};
        return true;
    }
    void Append(unsigned style, const std::wstring& text) {
        Require(style <= 5, "unknown style");
        log.Append(static_cast<jpegsnoop::core::AnalysisStyle>(style), text);
    }
#endif
};

std::uint32_t Read32(std::istream& stream) {
    std::uint32_t value = 0;
    for (unsigned shift = 0; shift < 32; shift += 8) {
        const int byte = stream.get();
        Require(byte != std::char_traits<char>::eof(), "short fixture integer");
        value |= static_cast<std::uint32_t>(static_cast<unsigned char>(byte)) << shift;
    }
    return value;
}
void Write32(std::ostream& stream, std::uint32_t value) {
    for (unsigned shift = 0; shift < 32; shift += 8)
        stream.put(static_cast<char>((value >> shift) & 255));
}
void WriteLine(std::ostream& stream, const RawLine& line) {
    Require(line.text.size() <= std::numeric_limits<std::uint32_t>::max(), "line schema length");
    Write32(stream, line.color);
    Write32(stream, static_cast<std::uint32_t>(line.text.size()));
    for (const wchar_t unit : line.text) {
        const auto value = static_cast<std::uint32_t>(unit);
        Require(value <= 0xffff, "fixture uses explicit UTF16 code units");
        stream.put(static_cast<char>(value & 255));
        stream.put(static_cast<char>((value >> 8) & 255));
    }
}
struct Operation { std::uint32_t code; std::uint32_t argument; std::wstring text; };

void Common(const std::filesystem::path& fixture, const std::filesystem::path& output) {
    std::ifstream source(fixture, std::ios::binary);
    Require(static_cast<bool>(source), "fixture open");
    char magic[8]{};
    source.read(magic, 8);
    Require(std::string_view(magic, 8) == "P32LOG01", "fixture magic");
    const auto count = Read32(source);
    Require(count <= 200000, "fixture operation budget");
    std::vector<Operation> operations;
    operations.reserve(count);
    std::uint32_t snapshots = 0;
    for (std::uint32_t index = 0; index < count; ++index) {
        Operation operation{Read32(source), Read32(source), {}};
        const auto units = Read32(source);
        Require(units <= 1024 * 1024 && operation.code <= 5, "fixture operation bounds");
        operation.text.reserve(units);
        for (std::uint32_t i = 0; i < units; ++i) {
            const int low = source.get(), high = source.get();
            Require(low != std::char_traits<char>::eof() && high != std::char_traits<char>::eof(),
                    "short fixture UTF16");
            const auto unit = static_cast<unsigned>(static_cast<unsigned char>(low)) |
                              (static_cast<unsigned>(static_cast<unsigned char>(high)) << 8);
            operation.text.push_back(static_cast<wchar_t>(unit));
        }
        if (operation.code == 5) ++snapshots;
        operations.push_back(std::move(operation));
    }
    Require(source.peek() == std::char_traits<char>::eof(), "fixture trailing bytes");
    std::ofstream destination(output, std::ios::binary | std::ios::trunc);
    Require(static_cast<bool>(destination), "record output open");
    destination.write("P32OUT01", 8);
    Write32(destination, snapshots);
    TestLog log;
    for (const auto& operation : operations) {
        switch (operation.code) {
        case 0: log.Clear(); break;
        case 1: Require(operation.argument <= 1, "enabled flag"); log.Enabled(operation.argument != 0); break;
        case 2: Require(operation.argument <= 1, "buffered flag"); log.Buffered(operation.argument != 0); break;
        case 3: Require(operation.argument <= 1, "sink flag"); log.Sink(operation.argument != 0); break;
        case 4: log.Append(operation.argument, operation.text); break;
        case 5: {
            Require(log.Count() <= 30001 && log.delivered.size() <= 200000, "record count budget");
            Write32(destination, operation.argument);
            Write32(destination, log.Buffered() ? 1u : 0u);
            Write32(destination, static_cast<std::uint32_t>(log.Count()));
            Write32(destination, static_cast<std::uint32_t>(log.delivered.size()));
            RawLine line;
            for (std::uint32_t i = 0; i < log.Count(); ++i) {
                Require(log.Get(i, line), "local line retrieval");
                WriteLine(destination, line);
            }
            for (const auto& item : log.delivered) WriteLine(destination, item);
            RawLine unchanged{L"unchanged", 0x00123456};
            Require(!log.Get(static_cast<std::uint32_t>(log.Count()), unchanged) &&
                    unchanged.text == L"unchanged" && unchanged.color == 0x00123456,
                    "out-of-range retrieval preserves output");
            break;
        }
        default: throw std::runtime_error("unknown fixture operation");
        }
    }
    destination.flush();
    Require(static_cast<bool>(destination), "record output write");
    destination.close();
    Require(!destination.fail(), "record output close");
    std::cout << "PASS analysis_log_common\n";
}

#ifndef P32_LEGACY
void NativeOnly() {
    using namespace jpegsnoop::core;
    AnalysisLog first, second(false);
    first.Append(AnalysisStyle::warning, L"first");
    Require(first.Count() == 1 && second.Count() == 0, "independent instances");
    second.SetSink({nullptr, [](void*, std::wstring_view, std::uint32_t) {
        throw std::runtime_error("sink rejection");
    }});
    bool threw = false;
    try { second.Append(AnalysisStyle::error, L"not buffered"); }
    catch (const std::runtime_error&) { threw = true; }
    Require(threw && second.Count() == 0 && second.Enabled() && !second.Buffered(),
            "sink exception propagates with consistent state");
    second.SetEnabled(false);
    second.Append(AnalysisStyle::error, L"disabled sink must not run");
    second.SetSink({});
    second.SetEnabled(true);
    second.Append(AnalysisStyle::good, L"local again");
    Require(second.Count() == 1 && first.Get(0)->text == L"first\n", "detached local independence");
    first.Clear();
    Require(first.Count() == 0 && first.Get(0) == nullptr, "clear owned lines");
    std::cout << "PASS native_analysis_log_ownership_and_exceptions\n";
}
#endif
} // namespace

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    try {
#ifdef P32_LEGACY
        Require(AfxWinInit(GetModuleHandleW(nullptr), nullptr, GetCommandLineW(), 0) != FALSE,
                "MFC oracle initialization");
#endif
        if (argc == 3) {
            Common(std::filesystem::path(argv[1]), std::filesystem::path(argv[2]));
            return 0;
        }
#ifndef P32_LEGACY
        if (argc == 1) { NativeOnly(); return 0; }
#endif
        return 2;
    } catch (const std::exception& error) {
        std::cerr << "FAIL " << error.what() << '\n';
        return 1;
    }
}
