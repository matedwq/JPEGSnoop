// Native owner of the original legacy JPEG batch route. GPL-2.0-or-later.
// Original flow: JPEGsnoopCore.cpp, Copyright (C) 2017 Calvin Hass.
#include "LegacyBatchDecoder.h"
#include "NativePaths.h"

namespace jpegsnoop::app {
LegacyBatchDecoder::LegacyBatchDecoder(const Configuration& configuration,
        const forensic::SignatureDatabase& signatures)
    : configuration_(configuration), document_(configuration_, signatures) {
    configuration_.bInteractive = false;
    configuration_.bDecodeScanImg = false;
    document_.Log().SetEnabled(false);
}

void LegacyBatchDecoder::SetInput(const std::wstring& input, const std::wstring& logFile,
                                 std::uint64_t start, std::uint64_t bytes) {
    input_ = input; logFile_ = logFile;
    viewStart_ = start; viewBytes_ = bytes;
    document_.SetInputView(start, bytes);
}

void LegacyBatchDecoder::Process(const std::wstring& root, const std::wstring& formats,
        unsigned recoveryId, std::vector<std::wstring>* exports,
        std::uint64_t maximumBytes, std::uint64_t minimumBytes) {
    document_.ResetRecoveryMetrics();
    initialMs_ = 0; initialFailures_ = 0;
    document_.Decoder().ImgSrcChanged();
    bool opened;
    {
        modernjpeg::ScopedMilliseconds timer(initialMs_);
        opened = document_.AnalyzeConfigured(input_);
    }
    if (!opened) { ++initialFailures_; return; }
    BuildDirectoryForFile(logFile_);
    auto selection = L"," + formats + L",";
    forensic::MakeUpper(selection);
    if (formats != L"*" && selection.find(L",JPG,") == std::wstring::npos &&
        selection.find(L",JPEG,") == std::wstring::npos) return;
    std::wstring wanted;
    if (root.empty()) {
        wanted = logFile_;
        if (forensic::CompareNoCase(forensic::Right(wanted, 4), L".txt") == 0) wanted.resize(wanted.size() - 4);
        wanted += L".export.jpg";
    } else if (viewBytes_) {
        wanted = forensic::Format(L"%s\\JPG\\%08u_%s.at%016I64X.legacy.export.jpg",
            root, recoveryId, PathFileName(input_), static_cast<unsigned long long>(viewStart_));
    } else {
        wanted = forensic::Format(L"%s\\JPG\\%08u_%s.legacy.export.jpg", root, recoveryId, PathFileName(input_));
    }
    BuildDirectoryForFile(wanted);
    JpegExportOptions options;
    options.all = true;
    options.maximumBytes = maximumBytes;
    options.minimumBytes = minimumBytes;
    document_.ExtractJpeg(std::move(wanted), options, exports);
}

modernjpeg::LegacyStageTimings LegacyBatchDecoder::Timings() const noexcept {
    auto result = document_.RecoveryMetrics();
    result.initialMs = initialMs_;
    return result;
}
} // namespace jpegsnoop::app
