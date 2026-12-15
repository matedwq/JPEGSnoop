// JPEGsnoop native analysis lifetime owner. GPL-2.0-or-later.
// Report framing and admission rules are preserved from JPEGsnoopCore.cpp.
#pragma once
#include "Context.h"
#include "JpegDecoder.h"
#include "ScanDecoder.h"
#include "../native_core/AnalysisLog.h"
#include "../native_core/ByteWindow.h"
#include "../native_core/RandomAccess.h"
#include <memory>
#include <string>

namespace jpegsnoop::forensic {

// One session belongs to one application/worker owner. Dependencies outlive
// the session. Its decoder and raster state remain available after Close().
class AnalysisSession final {
public:
    AnalysisSession(const DecodeOptions& options, const SignatureDatabase& signatures,
                    const DecodeHost& host);
    ~AnalysisSession() = default;
    AnalysisSession(const AnalysisSession&) = delete;
    AnalysisSession& operator=(const AnalysisSession&) = delete;

    // Success means the input opened, matching the established analysis API.
    // Empty/oversized files produce their original report and remain unanalyzed.
    bool Analyze(std::wstring path, std::uint32_t offset = 0);
    bool Open(std::wstring path);
    void AnalyzeOpenInput(std::uint32_t offset = 0);
    void Close() noexcept;
    void Reset();
    bool IsAnalyzed() const noexcept { return analyzed_; }
    bool IsOpen() const noexcept { return file_.IsOpen(); }
    std::uint64_t Size() const noexcept { return size_; }
    core::IoError LastIoError() const noexcept { return io_error_; }
    const std::wstring& Path() const noexcept { return state_.strCurFname; }
    core::AnalysisLog& Log() noexcept { return log_; }
    core::NativeWindow& Window() noexcept { return window_; }
    ScanDecoder& Image() noexcept { return *image_; }
    JpegDecoder& Decoder() noexcept { return *decoder_; }

private:
    AnalysisState state_;
    core::AnalysisLog log_;
    core::ReadOnlyFileReader file_;
    core::NativeWindow window_;
    DecodeContext context_;
    std::unique_ptr<ScanDecoder> image_;
    std::unique_ptr<JpegDecoder> decoder_;
    std::uint64_t size_ = 0;
    core::IoError io_error_ = core::IoError::none;
    bool analyzed_ = false;
};
} // namespace jpegsnoop::forensic
