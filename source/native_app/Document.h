// JPEGsnoop native document and legacy recovery owner. GPL-2.0-or-later.
// Original analysis/extraction flows: Copyright (C) 2017 Calvin Hass.
#pragma once

#include "Configuration.h"
#include "../JpegPerformance.h"
#include "../native_forensic/Context.h"
#include "../native_forensic/JpegDecoder.h"
#include "../native_forensic/ScanDecoder.h"
#include "../native_core/AnalysisLog.h"
#include "../native_core/ByteWindow.h"
#include "../native_core/RandomAccess.h"
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace jpegsnoop::app {

forensic::DecodeOptions DecodeOptionsFrom(const Configuration& configuration) noexcept;

struct JpegExportOptions {
    bool overlay = false;
    bool forceSoi = false;
    bool forceEoi = false;
    bool ignoreMissingEoi = false;
    bool all = false;
    bool insertAviDht = false;
    std::uint64_t minimumBytes = 0;
    std::uint64_t maximumBytes = 0;
};

// Each UI document or batch worker owns one of these. Configuration and the
// immutable signature database outlive it. Neither parser state nor file seeks
// are shared between workers. This is the original forensic flow on explicit
// native owners; the separate new-codec library is not a replacement for it.
class Document final {
public:
    Document(Configuration& configuration, const forensic::SignatureDatabase& signatures,
             forensic::DecodeHost host = {});
    Document(const Document&) = delete;
    Document& operator=(const Document&) = delete;

    bool Open(std::wstring path, std::uint64_t viewStart = 0,
              std::uint64_t viewBytes = 0);
    void AnalyzeOpenInput(std::uint32_t offset, bool requestPreview = false);
    bool Analyze(std::wstring path, bool requestPreview = false);
    // Borrowed UI-thread view. A supplementary display raster has no
    // forensic MCU map or channel buffers. Never retain it across analysis.
    forensic::PreviewSnapshot Preview() const noexcept;
    bool HasDisplayRaster() const noexcept { return !display_.empty(); }
    core::ByteRange CameraPreviewRange() const noexcept { return cameraPreview_; }
    bool AnalyzeConfigured(std::wstring path);
    bool Reprocess();
    void Close() noexcept;
    void Reset();
    // CJPEGsnoopDoc::Reset is distinct from the core construction reset:
    // File New/Open clear the frontend log and mark the source dirty, retaining
    // the existing core analyzed/path/preview state until analysis replaces it.
    void ResetGuiDocument();
    bool Search(bool forward, std::uint32_t start, std::uint32_t& found);

    // Exact legacy candidate sequence, numbering and export flags. A bounded
    // large-file view is a single candidate; the caller enumerates all global
    // SOIs through the qualified LegacyLargeInput adapter.
    bool ExtractJpeg(std::wstring output, const JpegExportOptions& options,
                     std::vector<std::wstring>* exports = nullptr);
    bool ExtractJpeg(std::wstring input, std::wstring output, const JpegExportOptions& options,
                     std::vector<std::wstring>* exports = nullptr);
    void SetInputView(std::uint64_t start, std::uint64_t bytes) noexcept;
    void ResetRecoveryMetrics() noexcept;
    modernjpeg::LegacyStageTimings RecoveryMetrics() const noexcept;
    unsigned SkippedExports() const noexcept { return skippedExports_; }
    unsigned RecoveryIoFailures() const noexcept { return recoveryIoFailures_; }

    // The frontend supplies the file transaction, avoiding any replacement of
    // the input or partial publication. Samples retain the original TIFF byte
    // order: RGB8, high-byte-expanded RGB16, or clipped YCbCr8.
    bool EncodeTiff(unsigned mode,
                    const std::function<bool(std::span<const std::uint8_t>)>& write);

    bool IsAnalyzed() const noexcept { return analyzed_; }
    bool IsOpen() const noexcept { return file_.IsOpen(); }
    std::uint64_t Size() const noexcept { return size_; }
    core::IoError LastIoError() const noexcept { return ioError_; }
    const std::wstring& Path() const noexcept { return state_.strCurFname; }
    core::AnalysisLog& Log() noexcept { return log_; }
    core::NativeWindow& Window() noexcept { return window_; }
    forensic::ScanDecoder& Image() noexcept { return *image_; }
    const forensic::ScanDecoder& Image() const noexcept { return *image_; }
    forensic::JpegDecoder& Decoder() noexcept { return *decoder_; }
    const forensic::JpegDecoder& Decoder() const noexcept { return *decoder_; }

private:
    void PrepareDisplay() noexcept;
    void SetDisplayRaster(std::vector<std::uint8_t>& pixels,unsigned width,unsigned height) noexcept;
    void ClearDisplay() noexcept;
    forensic::RasterHeader displayHeader_;
    core::ByteRange cameraPreview_{};
    std::vector<std::uint8_t> display_;
    bool Reopen();
    Configuration& configuration_;
    forensic::DecodeOptions options_;
    forensic::DecodeHost host_;
    forensic::AnalysisState state_;
    core::AnalysisLog log_;
    core::ReadOnlyFileReader file_;
    core::NativeWindow window_;
    forensic::DecodeContext context_;
    std::unique_ptr<forensic::ScanDecoder> image_;
    std::unique_ptr<forensic::JpegDecoder> decoder_;
    std::uint64_t size_ = 0;
    std::uint64_t viewStart_ = 0;
    std::uint64_t viewBytes_ = 0;
    core::IoError ioError_ = core::IoError::none;
    bool analyzed_ = false;
    modernjpeg::LegacyStageTimings recoveryMetrics_;
    unsigned skippedExports_ = 0;
    unsigned recoveryIoFailures_ = 0;
};

} // namespace jpegsnoop::app
