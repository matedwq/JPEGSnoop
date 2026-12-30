// JPEGsnoop native document and legacy recovery owner. GPL-2.0-or-later.
// Derived from JPEGsnoopCore.cpp / JPEGsnoopDoc.cpp, Copyright (C) 2017 Calvin Hass.
#include "Document.h"
#include "FileDiagnostics.h"
#include "ImageValidation.h"
#include "CameraIndex.h"
#include "Admission.h"
#include "../native_media/IsoMedia.h"
#include "../native_media/Still.h"
#include "ThreadRuntime.h"
#include "../native_forensic/Text.h"
#include "../native_forensic/TiffExport.h"
#include <algorithm>
#include <limits>
#include <stdexcept>
#include <utility>

namespace jpegsnoop::app {
using forensic::Format;

forensic::DecodeOptions DecodeOptionsFrom(const Configuration& c) noexcept {
    forensic::DecodeOptions o;
    o.bInteractive = c.bInteractive;
    o.bDecodeScanImg = c.bDecodeScanImg;
    o.bDecodeScanImgAc = c.bDecodeScanImgAc;
    o.bSigSearch = c.bSigSearch;
    o.bOutputScanDump = c.bOutputScanDump;
    o.bOutputDHTexpand = c.bOutputDHTexpand;
    o.bDecodeMaker = c.bDecodeMaker;
    o.bDumpHistoY = c.bDumpHistoY;
    o.bHistoEn = c.bHistoEn;
    o.bStatClipEn = c.bStatClipEn;
    o.bExifHideUnknown = c.bExifHideUnknown;
    o.bRelaxedParsing = c.bRelaxedParsing;
    o.bDecodeColorConvert = c.bDecodeColorConvert;
    o.nErrMaxDecodeScan = c.nErrMaxDecodeScan;
    return o;
}

Document::Document(Configuration& configuration,
        const forensic::SignatureDatabase& signatures, forensic::DecodeHost host)
    : configuration_(configuration), options_(DecodeOptionsFrom(configuration)),
      host_(std::move(host)), context_{options_, state_, window_, log_, signatures, host_},
      image_(std::make_unique<forensic::ScanDecoder>(context_, &log_, &window_)),
      decoder_(std::make_unique<forensic::JpegDecoder>(context_, &log_, &window_, image_.get())) {
    RetainThreadCodecApartment();
    Reset();
}

void Document::Close() noexcept {
    window_.BufFileUnset();
    file_.Close();
}

void Document::Reset() {
    ClearDisplay();
    Close();
    size_ = viewStart_ = viewBytes_ = 0;
    state_ = {};
    analyzed_ = false;
    ioError_ = core::IoError::none;
    decoder_->ImgSrcChanged();
    log_.Clear();
    ResetRecoveryMetrics();
}

void Document::SetInputView(std::uint64_t start, std::uint64_t bytes) noexcept {
    viewStart_ = start;
    viewBytes_ = bytes;
}

void Document::ResetGuiDocument() {
    ClearDisplay();
    decoder_->ImgSrcChanged();
    log_.Clear();
}

bool Document::Open(std::wstring path, std::uint64_t start, std::uint64_t bytes) {
    Close();
    state_.strCurFname = std::move(path);
    SetInputView(start, bytes);
    return Reopen();
}

bool Document::Reopen() {
    RetainThreadCodecApartment();
    if (state_.strCurFname.empty()) {
        host_.Diagnostic(L"ERROR: AnalyzeOpen() but m_strPathName empty");
        return false;
    }
    Close();
    size_ = 0;
    if (!file_.Open({state_.strCurFname, {}}, ioError_)) {
        const auto detail = CurrentFileOpenError(state_.strCurFname);
        const auto message = Format(L"ERROR: Couldn't open file: [%s]", detail);
        log_.Append(core::AnalysisStyle::error, message);
        if (configuration_.bInteractive) host_.Diagnostic(message);
        return false;
    }
    size_ = viewBytes_ ? viewBytes_ : file_.Size();
    const core::ByteRange range{viewStart_, size_};
    if ((!viewBytes_ && viewStart_) || !range.Fits(file_.Size())) {
        ioError_ = core::IoError::invalid_range;
        Close();
        return false;
    }
    // Whole-file interactive analysis retains the existing report-only
    // handling of empty or >32-bit inputs. Large recovery uses bounded views.
    if (!size_ || size_ > UINT32_MAX) return true;
    if (!window_.Bind(file_, range)) {
        ioError_ = core::IoError::invalid_range;
        Close();
        return false;
    }
    window_.BufLoadWindow(0);
    return true;
}

void Document::ClearDisplay() noexcept {
    displayHeader_ = {};
    cameraPreview_ = {};
    std::vector<std::uint8_t>().swap(display_);
}

void Document::PrepareDisplay() noexcept {
    // Preserve the original forensic view, channel controls, histogram
    // and report whenever the scan decoder produced a raster.
    if (!options_.bInteractive || !options_.bDecodeScanImg || state_.nPosStart ||
        viewStart_ || viewBytes_ || window_.OverlayGetNum() || image_->GetPreviewSnapshot().imageReady)
        return;
    auto decoded = ImageValidation::DecodeJpeg(file_, {});
    if (!decoded.evidence.complete() &&
        (decoded.evidence.reason == codecs::Reason::UNKNOWN_FORMAT ||
         decoded.evidence.reason == codecs::Reason::LIMIT_EXCEEDED)) {
        const auto index = IndexCamera(file_);
        auto embedded = DecodeCameraPreview(file_,index);
        if (embedded.jpeg.evidence.complete()) {
            cameraPreview_ = embedded.source;
            decoded = std::move(embedded.jpeg);
        } else {
            codecs::Options options;
            options.limits.input_bytes=ImageValidation::InputLimit;
            options.limits.frame_bytes=ImageValidation::RasterLimit;
            admission::Permit display;
            if (!display.Wait(admission::Decoders(),admission::DecodeLimit)) return;
            auto iso=media::DecodeIso(file_,options);
            if (iso.evidence.complete()) {
                SetDisplayRaster(iso.pixels,iso.evidence.width,iso.evidence.height);
            } else if (iso.evidence.reason==codecs::Reason::UNKNOWN_FORMAT) {
                auto still=media::DecodeStill(file_,options);
                if (still.evidence.complete())
                    SetDisplayRaster(still.pixels,still.evidence.width,still.evidence.height);
            }
            return;
        }
    }
    const auto& evidence = decoded.evidence;
    if (evidence.complete()) SetDisplayRaster(decoded.pixels,evidence.width,evidence.height);
}

void Document::SetDisplayRaster(std::vector<std::uint8_t>& pixels,unsigned width,unsigned height) noexcept {
    // Win32 DIB rows are bottom-up. Reorder the decoder's buffer in place.
    const auto stride = static_cast<std::size_t>(width) * 4;
    if (!width || !height || stride>pixels.size()/height || stride*height!=pixels.size()) return;
    for (std::size_t y = 0; y < height / 2; ++y) {
        auto* row = pixels.data() + y * stride;
        std::swap_ranges(row, row + stride, pixels.data() + (height - y - 1) * stride);
    }
    displayHeader_.width = static_cast<std::int32_t>(width);
    displayHeader_.height = static_cast<std::int32_t>(height);
    display_.swap(pixels);
}

forensic::PreviewSnapshot Document::Preview() const noexcept {
    const auto scan = image_->GetPreviewSnapshot();
    if (!HasDisplayRaster() || scan.imageReady) return scan;
    forensic::PreviewSnapshot result;
    result.image = {displayHeader_, display_};
    result.imageBase = {0, 0, displayHeader_.width, displayHeader_.height};
    result.validWidth = static_cast<std::uint32_t>(displayHeader_.width);
    result.validHeight = static_cast<std::uint32_t>(displayHeader_.height);
    result.zoomMode = scan.zoomMode;
    result.zoom = scan.zoom;
    result.imageReady = true;
    return result;
}

void Document::AnalyzeOpenInput(std::uint32_t offset, bool requestPreview) {
    ClearDisplay();
    if (!file_.IsOpen()) throw std::logic_error("analysis requires an open input");
    options_ = DecodeOptionsFrom(configuration_);
    state_.nPosStart = configuration_.nPosStart = offset;
    configuration_.strCurFname = state_.strCurFname;
    analyzed_ = false;
    log_.SetBuffered(true);
    log_.Clear();
    const auto line = [this](std::wstring_view s) { log_.Append(core::AnalysisStyle::text, s); };
    line(L"");
    line(Format(L"JPEGsnoop %s by Calvin Hass", VERSION_STR));
    line(L"  http://www.impulseadventure.com/photo/");
    line(L"  -------------------------------------");
    line(L"");
    line(Format(L"  Filename: [%s]", state_.strCurFname));
    line(Format(L"  Filesize: [%llu] Bytes", static_cast<unsigned long long>(size_)));
    line(L"");
    if (size_ > UINT32_MAX) {
        log_.Append(core::AnalysisStyle::error,
            Format(L"ERROR: File too large for this version of JPEGsnoop. [Size=0x%I64X]",
                   static_cast<unsigned long long>(size_)));
    } else if (!size_) {
        log_.Append(core::AnalysisStyle::error, L"ERROR: File length is zero, no decoding done.");
    } else {
        decoder_->ProcessFile();
        analyzed_ = true;
        if (requestPreview) PrepareDisplay();
    }
}

bool Document::Analyze(std::wstring path, bool requestPreview) {
    ClearDisplay();
    if (requestPreview && state_.strCurFname != path) decoder_->ImgSrcChanged();
    state_.strCurFname = std::move(path);
    if (!Reopen()) { Close(); return false; }
    try { AnalyzeOpenInput(configuration_.nPosStart, requestPreview); }
    catch (...) { Close(); throw; }
    Close();
    return true;
}

bool Document::Reprocess() {
    if (state_.strCurFname.empty()) return false;
    decoder_->ImgSrcChanged();
    return Analyze(state_.strCurFname);
}

bool Document::AnalyzeConfigured(std::wstring path) {
    switch (configuration_.eCmdLineOffset) {
    case OffsetMode::start:
        configuration_.nPosStart = 0;
        return Analyze(std::move(path));
    case OffsetMode::position:
        configuration_.nPosStart = configuration_.nCmdLineOffsetPos;
        return Analyze(std::move(path));
    case OffsetMode::searchFirst:
    case OffsetMode::searchNext: {
        configuration_.nPosStart = 0;
        bool opened = Analyze(path);
        if (opened && (configuration_.eCmdLineOffset == OffsetMode::searchNext ||
                       !decoder_->GetDecodeStatus())) {
            opened = Reopen();
            std::uint32_t found = 0;
            const bool match = opened && window_.BufSearch(configuration_.nPosStart,
                                                          0xffd8ff, 3, true, found);
            Close();
            if (match) {
                configuration_.nPosStart = found;
                opened = Analyze(std::move(path));
            }
        }
        return opened;
    }
    }
    throw std::logic_error("unknown analysis offset mode");
}

bool Document::Search(bool forward, std::uint32_t start, std::uint32_t& found) {
    if (!Reopen()) return false;
    try {
        const bool match = window_.BufSearch(start, 0xffd8ff, 3, forward, found);
        Close();
        return match;
    } catch (...) { Close(); throw; }
}

void Document::ResetRecoveryMetrics() noexcept {
    recoveryMetrics_ = {};
    skippedExports_ = recoveryIoFailures_ = 0;
    window_.ResetSignatureSearchStats();
}

modernjpeg::LegacyStageTimings Document::RecoveryMetrics() const noexcept {
    auto result = recoveryMetrics_;
    result.signatureSkipBytes = window_.GetSignatureSkipBytes();
    return result;
}

bool Document::ExtractJpeg(std::wstring output, const JpegExportOptions& o,
                           std::vector<std::wstring>* exports) {
    return ExtractJpeg(state_.strCurFname, std::move(output), o, exports);
}

bool Document::ExtractJpeg(std::wstring input, std::wstring output, const JpegExportOptions& o,
                           std::vector<std::wstring>* exports) {
    struct CloseInput { Document& d; ~CloseInput() { d.Close(); } } close{*this};
    if (!o.all) {
        state_.strCurFname = input;
        if (!Reopen()) { ++recoveryIoFailures_; return false; }
        AnalyzeOpenInput(configuration_.nPosStart);
        if (!decoder_->ExportJpegPrepare(input, o.forceSoi, o.forceEoi,
                                         o.ignoreMissingEoi)) return false;
        if (size_ > UINT32_MAX) {
            log_.Append(core::AnalysisStyle::error, L"Extract file too large. Skipping.");
            if (configuration_.bInteractive) host_.Diagnostic(L"Extract file too large. Skipping.");
            return false;
        }
        const bool okay = decoder_->ExportJpegDo(input, output,
            static_cast<std::uint32_t>(size_), o.overlay, o.insertAviDht, o.forceSoi, o.forceEoi);
        if (!okay) ++recoveryIoFailures_;
        else if (exports) exports->push_back(std::move(output));
        return okay;
    }

    if (output.empty()) return false;
    configuration_.nPosStart = 0;
    decoder_->Reset();
    if (!Reopen()) { ++recoveryIoFailures_; return false; }
    const auto extension = output.find_last_of(L'.');
    if (extension == std::wstring::npos) {
        const auto message = Format(L"ERROR: Invalid filename [%s]", output);
        log_.Append(core::AnalysisStyle::error, message);
        if (configuration_.bInteractive) host_.Diagnostic(message);
        return false;
    }
    const auto root = output.substr(0, extension);
    bool first = true;
    unsigned exportNumber = 1;
    for (;;) {
        auto destination = Format(L"%s.%06u.jpg", root, exportNumber);
        bool suitable;
        {
            modernjpeg::ScopedMilliseconds timer(recoveryMetrics_.parseMs);
            ++recoveryMetrics_.parseCalls;
            if (first) first = false;
            else window_.BufLoadWindow(0);
            AnalyzeOpenInput(configuration_.nPosStart);
            suitable = decoder_->ExportJpegPrepare(input, o.forceSoi,
                                                  o.forceEoi, o.ignoreMissingEoi);
        }
        if (suitable) {
            const std::uint64_t begin = decoder_->GetPosEmbedStart();
            const std::uint64_t end = decoder_->GetPosEmbedEnd();
            if (end >= begin && ((o.maximumBytes && end - begin > o.maximumBytes) ||
                                (o.minimumBytes && end - begin < o.minimumBytes))) {
                ++skippedExports_;
            } else if (size_ > UINT32_MAX) {
                const auto message = Format(L"ERROR: Extract file too large. Skipping. [Size=0x%I64X]",
                                             static_cast<unsigned long long>(size_));
                log_.Append(core::AnalysisStyle::error, message);
                if (configuration_.bInteractive) host_.Diagnostic(message);
            } else {
                modernjpeg::ScopedMilliseconds timer(recoveryMetrics_.exportMs);
                if (!decoder_->ExportJpegDo(input, destination,
                        static_cast<std::uint32_t>(size_), o.overlay, o.insertAviDht,
                        o.forceSoi, o.forceEoi)) ++recoveryIoFailures_;
                else if (exports) exports->push_back(std::move(destination));
            }
            ++exportNumber; // Original numbering includes size-excluded candidates.
        }
        if (viewBytes_) break;
        decoder_->ImgSrcChanged();
        std::uint32_t found = 0;
        bool match;
        {
            modernjpeg::ScopedMilliseconds timer(recoveryMetrics_.searchMs);
            ++recoveryMetrics_.searchCalls;
            match = window_.BufSearch(configuration_.nPosStart, 0xffd8ff, 3, true, found);
        }
        if (!match) break;
        configuration_.nPosStart = found;
    }
    return recoveryIoFailures_ == 0;
}

bool Document::EncodeTiff(unsigned mode,
        const std::function<bool(std::span<const std::uint8_t>)>& write) {
    if (!write || mode > 2 || !image_->IsPreviewReady()) return false;
    unsigned width = 0, height = 0;
    image_->GetImageSize(width, height);
    const std::uint64_t count = static_cast<std::uint64_t>(width) * height;
    const bool sixteen = mode == 1, ycc = mode == 2;
    const unsigned pixelBytes = sixteen ? 6 : 3;
    if (!width || !height || count > (512ULL * 1024 * 1024) / pixelBytes) return false;
    std::uint8_t* rgb = nullptr;
    short *y = nullptr, *cb = nullptr, *cr = nullptr;
    image_->GetBitmapPtr(rgb);
    image_->GetPixMapPtrs(y, cb, cr);
    if ((!ycc && !rgb) || (ycc && (!y || !cb || !cr))) return false;
    std::vector<std::uint8_t> pixels(static_cast<std::size_t>(count * pixelBytes));
    for (unsigned row = 0; row < height; ++row) {
        for (unsigned column = 0; column < width; ++column) {
            const auto i = static_cast<std::size_t>(row) * width + column;
            const auto out = i * pixelBytes;
            if (ycc) {
                const auto convert = [](short value) {
                    return static_cast<std::uint8_t>((1024 + std::clamp<int>(value, -1024, 1023)) >> 3);
                };
                pixels[out] = convert(y[i]); pixels[out + 1] = convert(cb[i]); pixels[out + 2] = convert(cr[i]);
            } else {
                const auto in = (static_cast<std::size_t>(height - row - 1) * width + column) * 4;
                for (unsigned channel = 0; channel < 3; ++channel) {
                    pixels[out + channel * (sixteen ? 2 : 1)] = rgb[in + 2 - channel];
                    if (sixteen) pixels[out + channel * 2 + 1] = 0;
                }
            }
        }
    }
    forensic::TiffEncoder encoder;
    return encoder.Encode(write, ycc, sixteen, pixels, width, height);
}
} // namespace jpegsnoop::app
