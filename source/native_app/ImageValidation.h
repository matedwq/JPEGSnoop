// Bounded product use of qualified P5 validators, with the original fallback.
// GPL-2.0-or-later.
#pragma once
#include "../native_codecs/Validation.h"
#include "../native_codecs/Jpeg.h"
#include "../native_core/RandomAccess.h"
#include "../JpegRepair.h"
#include "../WebpRecovery.h"
#include "../TiffDngRecovery.h"
#include "ValidationRoutes.h"
#include <atomic>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <utility>

namespace jpegsnoop::app {
namespace admission { class RasterMemo; }

// Recovery counts ANMF chunks. A still has zero ANMF chunks, one visual frame.
struct WebpExpectation {
    bool animated;
    unsigned frames;
};

struct NativeValidation {
    ValidationFamily family = ValidationFamily::excluded;
    // PSD/PSB identity is carried by family: the P5.1 Format enum has no PSD
    // value. All digest fields below use the P5.1 dimension-prefixed contract.
    codecs::Result evidence;
    bool admitted = false;
    bool Complete() const noexcept { return evidence.complete(); }
};
struct ValidationObserver {
    void* context = nullptr;
    // Synchronous borrowed evidence. May run concurrently for fallback routes.
    // Called before the admission lease is released; callbacks must not throw.
    void (*nativeResult)(void*, std::wstring_view, const NativeValidation&) noexcept = nullptr;
};
struct ValidationStatistics {
    std::uint64_t requests = 0, admitted = 0, complete = 0, partial = 0;
    std::uint64_t unavailable = 0, failed = 0, fallbacks = 0, inputBytesRead = 0;
    unsigned maximumNativeConcurrency = 0;
};
struct ImageVerification {
    NativeValidation native;
    // Original status tokens remain the Batch decision boundary. A successful
    // fallback is never upgraded to whole-document native coverage.
    std::string status;
    bool usedFallback = false;
    ValidationRoute route = ValidationRoute::excluded;
    [[nodiscard]] VerifierPath SelectedVerifier() const noexcept {
        return usedFallback ? RouteInfo(route).original : VerifierPath::native;
    }
};

class ImageValidation final {
public:
    static constexpr std::uint64_t InputLimit = 8 * codecs::MiB;
    static constexpr std::uint64_t RasterLimit = 8 * codecs::MiB;
    static constexpr std::uint64_t RetainedAnimationLimit = 8 * codecs::MiB;
    static constexpr std::uint64_t RasterWorkLimit = 16 * codecs::MiB;
    static constexpr unsigned FrameLimit = 64;
    // The low-latency first pass keeps its original single nonblocking
    // permit. The full verifier and previews share weighted decoder limits
    // with this first pass. No separate codec worker threads are created.
    static constexpr unsigned MaximumNativeConcurrency = 1;

    explicit ImageValidation(ValidationObserver observer = {}) noexcept : observer_(observer) {}
    // Shares the process-wide resource pool with Batch. The caller owns the
    // already-open input. No reopening by pathname for a document preview.
    static codecs::Jpeg DecodeJpeg(core::RandomAccessReader& input,
                                   const codecs::Options& options) noexcept;
    static modernjpeg::PixelProof VerifyJpegCandidate(const std::wstring& path,
                                                      const modernjpeg::IntegrityResult& expected) noexcept;
    static modernwebp::PixelProof VerifyWebpCandidate(const std::wstring& path,
                                                      const modernwebp::Inspection& expected) noexcept;
    static moderntiff::PixelProof VerifyTiffCandidate(const std::wstring& path,
                                                      const moderntiff::Inspection& expected) noexcept;
    NativeValidation Validate(const std::wstring& path, ValidationFamily family,
                              unsigned expectedWidth = 0, unsigned expectedHeight = 0,
                              std::optional<WebpExpectation> expectedWebp = {},
                              admission::RasterMemo* repeated = nullptr) noexcept;
    template<class OriginalVerifier>
    ImageVerification Verify(const std::wstring& path, ValidationFamily family,
                             OriginalVerifier&& original,
                             unsigned expectedWidth = 0, unsigned expectedHeight = 0) {
        return Verify(path, DefaultRoute(family), std::forward<OriginalVerifier>(original),
                      expectedWidth, expectedHeight);
    }
    template<class OriginalVerifier>
    ImageVerification Verify(const std::wstring& path, ValidationRoute route,
                             OriginalVerifier&& original,
                             unsigned expectedWidth = 0, unsigned expectedHeight = 0,
                             std::optional<WebpExpectation> expectedWebp = {},
                             admission::RasterMemo* repeated = nullptr) {
        ImageVerification result;
        result.route = route;
        result.native = Validate(path, RouteInfo(route).family, expectedWidth, expectedHeight, expectedWebp,
                                 route == ValidationRoute::apng ? nullptr : repeated);
        if (result.native.Complete()) result.status = "DECODE_OK";
        else {
            fallbacks_.fetch_add(1, std::memory_order_relaxed);
            result.usedFallback = true;
            result.status = std::forward<OriginalVerifier>(original)();
        }
        return result;
    }
    ValidationStatistics Statistics() const noexcept;

private:
    NativeValidation Finish(const std::wstring& path, NativeValidation value) noexcept;
    ValidationObserver observer_;
    std::atomic<std::uint64_t> requests_{0}, admitted_{0}, complete_{0}, partial_{0};
    std::atomic<std::uint64_t> unavailable_{0}, failed_{0}, fallbacks_{0}, inputBytesRead_{0};
    std::atomic<unsigned> active_{0}, maximumActive_{0};
};
}
