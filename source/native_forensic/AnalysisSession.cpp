// JPEGsnoop native analysis lifetime owner. GPL-2.0-or-later.
// Original report/admission behavior: Copyright (C) 2017 Calvin Hass.
#include "AnalysisSession.h"
#include "Text.h"
#include <stdexcept>
#include <utility>

namespace jpegsnoop::forensic {
AnalysisSession::AnalysisSession(const DecodeOptions& options,
        const SignatureDatabase& signatures, const DecodeHost& host)
    : context_{options, state_, window_, log_, signatures, host},
      image_(std::make_unique<ScanDecoder>(context_, &log_, &window_)),
      decoder_(std::make_unique<JpegDecoder>(context_, &log_, &window_, image_.get())) {
    log_.SetBuffered(true);
    Reset();
}

void AnalysisSession::Close() noexcept {
    window_.BufFileUnset();
    file_.Close();
}

void AnalysisSession::Reset() {
    Close();
    size_ = 0;
    state_ = {};
    analyzed_ = false;
    io_error_ = core::IoError::none;
    decoder_->ImgSrcChanged();
    log_.Clear();
}

bool AnalysisSession::Open(std::wstring path) {
    Close();
    state_.strCurFname = std::move(path);
    size_ = 0;
    if (!file_.Open({state_.strCurFname, {}}, io_error_)) return false;
    size_ = file_.Size();
    // The original owner admits empty files for reporting, but never binds
    // them to WindowBuf or passes them into the forensic parser.
    if (!size_ || size_ > UINT32_MAX) return true;
    if (!window_.BufFileSet(&file_)) {
        io_error_ = core::IoError::invalid_range;
        Close();
        return false;
    }
    window_.BufLoadWindow(0);
    return true;
}

void AnalysisSession::AnalyzeOpenInput(std::uint32_t offset) {
    if (!file_.IsOpen()) throw std::logic_error("analysis requires an open input");
    state_.nPosStart = offset;
    analyzed_ = false;
    log_.SetBuffered(true);
    log_.Clear();
    auto text = [this](std::wstring_view value) { log_.Append(core::AnalysisStyle::text, value); };
    text(L"");
    text(Format(L"JPEGsnoop %s by Calvin Hass", VERSION_STR));
    text(L"  http://www.impulseadventure.com/photo/");
    text(L"  -------------------------------------");
    text(L"");
    text(Format(L"  Filename: [%s]", state_.strCurFname));
    text(Format(L"  Filesize: [%llu] Bytes", static_cast<unsigned long long>(size_)));
    text(L"");
    if (size_ > UINT32_MAX) {
        log_.Append(core::AnalysisStyle::error,
            Format(L"ERROR: File too large for this version of JPEGsnoop. [Size=0x%I64X]",
                   static_cast<unsigned long long>(size_)));
    } else if (!size_) {
        log_.Append(core::AnalysisStyle::error, L"ERROR: File length is zero, no decoding done.");
    } else {
        decoder_->ProcessFile();
        analyzed_ = true;
    }
}

bool AnalysisSession::Analyze(std::wstring path, std::uint32_t offset) {
    if (!Open(std::move(path))) return false;
    try {
        AnalyzeOpenInput(offset);
    } catch (...) {
        Close();
        throw;
    }
    Close();
    return true;
}
} // namespace jpegsnoop::forensic
