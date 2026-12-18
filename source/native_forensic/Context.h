// JPEGsnoop explicit forensic decoder boundaries. GPL-2.0-or-later.
#pragma once

#include <cstdint>
#include <functional>
#include <string>
#include <string_view>

namespace jpegsnoop::core { class NativeWindow; class AnalysisLog; }

namespace jpegsnoop::forensic {
class SignatureDatabase;
struct SignatureSubmission;

struct DecodeOptions {
    bool bInteractive = true;
    bool bDecodeScanImg = true;
    bool bDecodeScanImgAc = false;
    bool bSigSearch = true;
    bool bOutputScanDump = false;
    bool bOutputDHTexpand = false;
    bool bDecodeMaker = false;
    bool bDumpHistoY = false;
    bool bHistoEn = false;
    bool bStatClipEn = false;
    bool bExifHideUnknown = true;
    bool bRelaxedParsing = false;
    bool bDecodeColorConvert = true;
    unsigned nErrMaxDecodeScan = 20;
};

struct AnalysisState {
    std::uint32_t nPosStart = 0;
    std::wstring strCurFname;
};

// Values deliberately preserve Win32 message-box flags/results at the adapter
// boundary. The decoder itself neither includes Windows headers nor opens UI.
struct DecodeHost {
    std::function<void(unsigned, std::wstring_view)> status;
    std::function<int(std::wstring_view, unsigned)> diagnostic;
    std::function<void(std::wstring_view)> debug;
    std::function<bool(const SignatureSubmission&)> submit;

    void Status(unsigned pane, std::wstring_view text) const {
        if (status) status(pane, text);
    }
    int Diagnostic(std::wstring_view text, unsigned flags = 0) const {
        return diagnostic ? diagnostic(text, flags) : 7; // conservative IDNO
    }
    void Debug(std::wstring_view text) const { if (debug) debug(text); }
};

struct DecodeContext {
    const DecodeOptions& options;
    AnalysisState& state;
    core::NativeWindow& input;
    core::AnalysisLog& log;
    const SignatureDatabase& signatures;
    const DecodeHost& host;
};

} // namespace jpegsnoop::forensic
