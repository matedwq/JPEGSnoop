// Native owner of the original legacy JPEG batch route. GPL-2.0-or-later.
#pragma once
#include "Document.h"

namespace jpegsnoop::app {
class LegacyBatchDecoder final {
public:
    LegacyBatchDecoder(const Configuration& configuration,
                       const forensic::SignatureDatabase& signatures);
    void SetInput(const std::wstring& input, const std::wstring& logFile,
                  std::uint64_t viewStart = 0, std::uint64_t viewBytes = 0);
    void Process(const std::wstring& extractRoot, const std::wstring& formats,
                 unsigned recoveryId, std::vector<std::wstring>* exports,
                 std::uint64_t maximumBytes, std::uint64_t minimumBytes);
    bool UsesAvx2Idct() const { return document_.Image().UsesAvx2Idct(); }
    unsigned Skipped() const noexcept { return document_.SkippedExports(); }
    unsigned IoFailures() const noexcept { return initialFailures_ + document_.RecoveryIoFailures(); }
    modernjpeg::LegacyStageTimings Timings() const noexcept;

private:
    Configuration configuration_;
    mutable Document document_;
    std::wstring input_, logFile_;
    std::uint64_t viewStart_ = 0, viewBytes_ = 0;
    double initialMs_ = 0;
    unsigned initialFailures_ = 0;
};
} // namespace jpegsnoop::app
