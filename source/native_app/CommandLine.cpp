// Derived from CMyCommandParser and DoCmdLineCore. GPL-2.0-or-later.
#include "CommandLine.h"
#include "BatchCatalog.h"
#include "NativePaths.h"
#include <cstdlib>
#include <cwchar>
#include <limits>
#include <utility>

namespace jpegsnoop::app {
CommandLineParseResult ParseCommandLine(std::span<const std::wstring_view> arguments,
                                       Configuration& c) {
    enum class Next { idle, input, output, batch, offset, error } next = Next::idle;
    CommandLineParseResult result;
    for (const auto original : arguments) {
        const bool flag = !original.empty() && (original.front() == L'-' || original.front() == L'/');
        const auto value = flag ? original.substr(1) : original;
        bool command = false;
        switch (next) {
        case Next::idle:
            if (!flag) {
                c.bCmdLineOpenEn = true;
                c.strCmdLineOpenFname = original;
                result.shellAction = CommandLineShellAction::openFile;
                result.guiOpenPath = original;
                break;
            }
            command = true;
            if (value == L"i") next = Next::input;
            else if (value == L"o") next = Next::output;
            else if (value == L"b") next = Next::batch;
            else if (value == L"br") { c.bCmdLineBatchRec = true; next = Next::batch; }
            else if (value == L"help" || value == L"h" || value == L"?") {
                c.bCmdLineHelp = true; result.shellAction = CommandLineShellAction::nothing;
            }
            else if (value == L"offset_start") c.eCmdLineOffset = OffsetMode::start;
            else if (value == L"offset_srch1") c.eCmdLineOffset = OffsetMode::searchFirst;
            else if (value == L"offset_srch2") c.eCmdLineOffset = OffsetMode::searchNext;
            else if (value == L"offset_pos") {
                c.eCmdLineOffset = OffsetMode::position; c.nCmdLineOffsetPos = 0; next = Next::offset;
            } else if (value == L"ext_all") c.bCmdLineExtractEn = true;
            else if (value == L"ext_dht_avi") c.bCmdLineExtractDhtAvi = true;
            else if (value == L"scan") c.bDecodeScanImg = true;
            else if (value == L"maker") c.bDecodeMaker = true;
            else if (value == L"scandump") c.bOutputScanDump = true;
            else if (value == L"histo_y") { c.bHistoEn = true; c.bDumpHistoY = true; }
            else if (value == L"dhtexp") c.bOutputDHTexpand = true;
            else if (value == L"exif_hide_unk") c.bExifHideUnknown = true;
            else if (value == L"done") c.bCmdLineDoneMsg = true;
            else {
                result.diagnostics.push_back(forensic::Format(L"ERROR: Unknown command-line flag [-%s]", std::wstring(value)));
                next = Next::error; c.bCmdLineHelp = true;
                result.shellAction = CommandLineShellAction::nothing;
            }
            break;
        case Next::input:
            c.bCmdLineOpenEn = true; c.strCmdLineOpenFname = original;
            result.shellAction = CommandLineShellAction::nothing;
            result.guiOpenPath.clear(); next = Next::idle; break;
        case Next::output:
            c.bCmdLineOutputEn = true; c.strCmdLineOutputFname = original;
            next = Next::idle; break;
        case Next::batch:
            c.bCmdLineBatchEn = true; c.strCmdLineBatchDirName = original;
            result.shellAction = CommandLineShellAction::nothing;
            result.guiOpenPath.clear(); next = Next::idle; break;
        case Next::offset: {
            const std::wstring number(value); // Original parser sees the stripped flag prefix here.
#ifdef _WIN32
            c.nCmdLineOffsetPos = static_cast<std::uint32_t>(_wtoi(number.c_str()));
#else
            c.nCmdLineOffsetPos = static_cast<std::uint32_t>(std::wcstol(number.c_str(), nullptr, 10));
#endif
            next = Next::idle; break;
        }
        case Next::error: break;
        }
        if (command) { c.bGuiMode = false; c.bInteractive = false; }
    }
    return result;
}

void NormalizeStartupConfiguration(Configuration& c) noexcept {
    if (c.bUpdateAuto) { c.bUpdateAuto = false; c.Dirty(); }
    if (c.bReprocessAuto || c.bDbSubmitNet || c.bCoachReprocessAuto) {
        c.bReprocessAuto = c.bDbSubmitNet = c.bCoachReprocessAuto = false;
        c.Dirty();
    }
}

std::wstring CommandLineHelp() {
    return forensic::Format(L"\nJPEGsnoop v%s\n", VERSION_STR) +
        L"\nJPEGsnoop.exe <parameters>\n\n"
        L" One of the following input parameters:\n"
        L"   -help              : Show command summary\n"
        L"   -i <fname_in>      : Defines input JPEG filename\n"
        L"   -b <dir>           : Batch process directory\n"
        L"   -br <dir>          : Batch process directory (recursive)\n"
        L" Zero or more of the following input parameters:\n"
        L"   -o <fname_log>     : Defines output log filename\n"
        L"   -ext_all           : Extract all from file\n"
        L"   -ext_dht_avi       : Force insert DHT for AVI (-ext_all mode)\n"
        L"   -scan              : Enables Scan Segment decode\n"
        L"   -maker             : Enables Makernote decode\n"
        L"   -scandump          : Enables Scan Segment dumping\n"
        L"   -histo_y           : Enables luminance histogram\n"
        L"   -dhtexp            : Enables DHT table expansion into huffman bitstrings\n"
        L"   -exif_hide_unk     : Disables decoding of unknown makernotes\n"
        L"   -offset_start      : Decode at start of file\n"
        L"   -offset_srch1      : Decode at 1st SOI found in file\n"
        L"   -offset_srch2      : Decode at 1st SOI found after start of file\n"
        L"   -offset_pos <###>  : Decode from byte ### (decimal) in file\n"
        L"   -done              : Indicate when operations complete\n\n";
}

bool SaveLegacyReport(core::AnalysisLog& log, const std::wstring& destination,
                      const std::wstring& inputPath) {
    if (destination.empty()) return false;
    if (!inputPath.empty()) {
        std::error_code error;
        if (std::filesystem::equivalent(FilePath(destination), FilePath(inputPath), error) && !error)
            return false; // The old assertion is enforced in Release too.
    }
    FILE* raw = nullptr;
#ifdef _WIN32
    if (_wfopen_s(&raw, destination.c_str(), L"wt") || !raw) return false;
#else
    raw = std::fopen(FilePath(destination).c_str(), "w");
    if (!raw) return false;
#endif
    safeexport::detail::File file(raw, &std::fclose);
    bool okay = true;
    for (std::size_t i = 0; i < log.Count() && okay; ++i) {
        const auto* line = log.Get(i);
        if (!line) return false;
#ifdef _WIN32
        // CW2A then CString(char*) before CStdioFile::WriteString, exactly as
        // the old command-line core; do not silently switch logs to UTF-8.
        const int size = WideCharToMultiByte(CP_THREAD_ACP, 0, line->text.c_str(), -1,
                                            nullptr, 0, nullptr, nullptr);
        if (size <= 0) return false;
        std::string ansi(static_cast<std::size_t>(size), '\0');
        if (!WideCharToMultiByte(CP_THREAD_ACP, 0, line->text.c_str(), -1,
                                ansi.data(), size, nullptr, nullptr)) return false;
        const auto roundTrip = Wide(ansi.c_str());
        okay = std::fputws(roundTrip.c_str(), file.get()) >= 0;
#else
        const auto text = ToUtf8(line->text);
        okay = std::fwrite(text.data(), 1, text.size(), file.get()) == text.size();
#endif
    }
    if (std::fclose(file.release())) okay = false;
    return okay;
}

CommandLineResult RunCommandLine(Configuration& c, const forensic::SignatureDatabase& signatures,
        forensic::DecodeHost host, const std::function<void(std::wstring_view)>& message) {
    CommandLineResult result;
    Document document(c, signatures, std::move(host));
    const auto error = [&](std::wstring_view text) {
        result.okay = false; ++result.errors;
        if (message) message(text);
    };
    if (c.bCmdLineHelp) {
        if (message) message(CommandLineHelp());
    } else if (c.bCmdLineOpenEn) {
        const bool opened = document.AnalyzeConfigured(c.strCmdLineOpenFname);
        if (!opened) error(forensic::Format(L"ERROR: during open of file [%s]\n", c.strCmdLineOpenFname));
        if (c.bCmdLineOutputEn && !SaveLegacyReport(document.Log(), c.strCmdLineOutputFname, c.strCmdLineOpenFname))
            error(forensic::Format(L"ERROR: Couldn't open file for write [%s]", c.strCmdLineOutputFname));
        if (opened) {
            ++result.processed;
            if (c.bCmdLineExtractEn) {
                auto output = c.strCmdLineOutputFname.empty() ? c.strCmdLineOpenFname + L".export.jpg" : c.strCmdLineOutputFname;
                JpegExportOptions options; options.all = true;
                // The frozen DoCmdLineCore passes insertDht=false even when
                // -ext_dht_avi was parsed. Preserve that existing behavior.
                if (!document.ExtractJpeg(std::move(output), options)) error(L"ERROR: JPEG extraction failed");
            }
        }
    } else if (c.bCmdLineBatchEn) {
        // This is the older command-line batch contract, distinct from the
        // modern GUI Batch: per-input text logs and the original JPEG route.
        // Do not replace it with a differently filtered modern recovery job.
        BatchCatalog catalog;
        catalog.Enumerate(c.strCmdLineBatchDirName, c.strCmdLineBatchDirName,
                          c.bCmdLineBatchRec, c.bCmdLineExtractEn);
        for (unsigned i = 0; i < catalog.Count(); ++i) {
            const auto& file = catalog.File(i);
            document.Decoder().ImgSrcChanged();
            if (!document.AnalyzeConfigured(file)) { error(forensic::Format(L"ERROR: during open of file [%s]\n", file)); continue; }
            ++result.processed;
            const auto log = file + L".txt";
            BuildDirectoryForFile(log);
            if (!SaveLegacyReport(document.Log(), log, file)) error(forensic::Format(L"ERROR: Couldn't open file for write [%s]", log));
            if (c.bCmdLineExtractEn) {
                JpegExportOptions options; options.all = true;
                if (!document.ExtractJpeg(file + L".export.jpg", options)) error(L"ERROR: JPEG extraction failed");
            }
        }
        for (const auto& directory : catalog.Errors()) error(forensic::Format(L"ERROR: Unable to enumerate [%s]", directory));
    }
    if (c.bCmdLineDoneMsg && message) message(L"\nJPEGsnoop operations complete\n\n");
    return result;
}
} // namespace jpegsnoop::app
