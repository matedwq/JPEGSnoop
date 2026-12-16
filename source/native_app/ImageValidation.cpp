// Bounded product use of qualified P5 validators, with the original fallback.
// GPL-2.0-or-later.
#include "ImageValidation.h"
#include "../native_core/ReadOnlyInput.h"
#include "../native_codecs/tiff_pages/TiffPages.h"
#include "../native_codecs/psd/Psd.h"
#include <algorithm>
#include <array>
#include <exception>
#include <new>
#include <span>
#include <vector>

namespace jpegsnoop::app {
namespace {
// Resource admission is shared by simultaneous application owners as well as
// the workers of one Batch. It owns no document/config/log/codec object.
std::atomic_flag nativeBusy = ATOMIC_FLAG_INIT;
class NativeLease {
    bool held_ = false;
    std::atomic<unsigned>& active_;
public:
    explicit NativeLease(std::atomic<unsigned>& active) noexcept : active_(active) {}
    bool Acquire(std::atomic<unsigned>& maximum) noexcept {
        if (nativeBusy.test_and_set(std::memory_order_acquire)) return false;
        held_ = true;
        const auto active = active_.fetch_add(1, std::memory_order_relaxed) + 1;
        auto previous = maximum.load(std::memory_order_relaxed);
        while (previous < active && !maximum.compare_exchange_weak(previous, active,
                std::memory_order_relaxed)) {}
        return true;
    }
    ~NativeLease() {
        if (held_) {
            active_.fetch_sub(1, std::memory_order_relaxed);
            nativeBusy.clear(std::memory_order_release);
        }
    }
};
void Diagnostic(codecs::Result& r, codecs::Reason reason, const char* text) noexcept {
    r.status = codecs::Status::CODEC_UNAVAILABLE;
    r.reason = reason;
    r.diagnostic.fill(0);
    for (std::size_t i = 0; text[i] && i + 1 < r.diagnostic.size(); ++i) r.diagnostic[i] = text[i];
}
bool Matches(ValidationFamily wanted, codecs::Format actual) noexcept {
    switch (wanted) {
    case ValidationFamily::png: return actual == codecs::Format::PNG || actual == codecs::Format::APNG;
    case ValidationFamily::webp: return actual == codecs::Format::WEBP;
    case ValidationFamily::bmp: return actual == codecs::Format::BMP;
    case ValidationFamily::gif: return actual == codecs::Format::GIF;
    default: return false;
    }
}
std::uint64_t RasterDigest(unsigned width, unsigned height, std::span<const std::uint8_t> pixels) noexcept {
    std::uint64_t value = 14695981039346656037ull;
    const auto byte = [&](std::uint8_t b) { value = (value ^ b) * 1099511628211ull; };
    for (auto dimension : {width, height})
        for (unsigned shift = 0; shift < 32; shift += 8) byte(static_cast<std::uint8_t>(dimension >> shift));
    for (auto b : pixels) byte(b);
    return value;
}
codecs::Result PsdEvidence(const codecs::psd::Result& psd) noexcept {
    codecs::Result result;
    result.status = psd.status; result.reason = psd.reason;
    result.inspection = psd.format == codecs::psd::Format::UNKNOWN ?
        codecs::Inspection::SIGNATURE_ONLY : codecs::Inspection::FRAMING;
    result.width = psd.width; result.height = psd.height;
    result.decode_attempted = psd.decode_attempted;
    auto& coverage = result.coverage;
    coverage.supplied_bytes = psd.supplied_bytes;
    coverage.container_bytes = psd.container_bytes;
    coverage.container_extent_known = psd.container_extent_known;
    coverage.unexamined_trailing_bytes = psd.trailing_bytes != 0;
    coverage.expected_frames = psd.format == codecs::psd::Format::UNKNOWN ? 0u : 1u;
    coverage.decoded_frames = coverage.composited_frames = psd.merged_decoded ? 1u : 0u;
    coverage.frame_count_known = psd.all_visual_content_covered;
    coverage.untraversed_image_graph = psd.unvalidated_layer_data || psd.extra_channels_uninterpreted ||
        psd.opaque_resources || psd.thumbnail_resources || psd.color_data_bytes || !psd.real_merged_data;
    result.decoded_pixel_bytes = result.composited_pixel_bytes = psd.bgra.size();
    if (psd.merged_decoded)
        result.rectangle_digest = result.canvas_digest = RasterDigest(psd.width, psd.height, psd.bgra);
    return result;
}
}

NativeValidation ImageValidation::Finish(const std::wstring& path, NativeValidation value) noexcept {
    switch (value.evidence.status) {
    case codecs::Status::FULL_DECODE: complete_.fetch_add(1, std::memory_order_relaxed); break;
    case codecs::Status::STRUCTURE_ONLY: partial_.fetch_add(1, std::memory_order_relaxed); break;
    case codecs::Status::CODEC_UNAVAILABLE: unavailable_.fetch_add(1, std::memory_order_relaxed); break;
    case codecs::Status::DECODE_FAILED: failed_.fetch_add(1, std::memory_order_relaxed); break;
    }
    if (observer_.nativeResult) observer_.nativeResult(observer_.context, path, value);
    return value;
}

NativeValidation ImageValidation::Validate(const std::wstring& path, ValidationFamily family,
                                          unsigned expectedWidth, unsigned expectedHeight) noexcept {
    requests_.fetch_add(1, std::memory_order_relaxed);
    NativeValidation value; value.family = family;
    auto& result = value.evidence;
    NativeLease lease(active_);
    try {
        if (family == ValidationFamily::excluded) {
            Diagnostic(result, codecs::Reason::UNSUPPORTED_VARIANT, "Family retains its original product verifier");
            return Finish(path, value);
        }
        if (!lease.Acquire(maximumActive_)) {
            Diagnostic(result, codecs::Reason::RESOURCE_UNAVAILABLE, "Native admission busy; original fallback remains available");
            return Finish(path, value);
        }
        value.admitted = true;
        admitted_.fetch_add(1, std::memory_order_relaxed);
        core::ReadOnlyInput input;
        core::IoError error = core::IoError::none;
        if (!input.Open({path, {}}, error)) {
            Diagnostic(result, codecs::Reason::RESOURCE_UNAVAILABLE, "Read-only native validation input unavailable");
            return Finish(path, value);
        }
        result.coverage.supplied_bytes = input.Size();
        if (!input.Size() || input.Size() > InputLimit) {
            Diagnostic(result, codecs::Reason::LIMIT_EXCEEDED, "Outside product native input admission limit");
            return Finish(path, value);
        }
        std::vector<std::uint8_t> bytes(static_cast<std::size_t>(input.Size()));
        if (!input.Read({0, input.Size()}, std::as_writable_bytes(std::span(bytes)), error)) {
            Diagnostic(result, codecs::Reason::RESOURCE_UNAVAILABLE, "Read-only native validation input changed or could not be read");
            return Finish(path, value);
        }
        inputBytesRead_.fetch_add(bytes.size(), std::memory_order_relaxed);
        if (family == ValidationFamily::tiff) {
            codecs::tiff_pages::Options options;
            options.limits.input_bytes = InputLimit;
            options.limits.raster_bytes = RasterLimit;
            options.limits.decoded_work_bytes = RasterWorkLimit;
            options.limits.directories = FrameLimit;
            options.limits.entries_per_directory = 512;
            options.limits.total_entries = 4096;
            options.limits.edges = 256;
            result = codecs::tiff_pages::validate_all(bytes, options).summary;
        } else if (family == ValidationFamily::psd || family == ValidationFamily::psb) {
            codecs::psd::Options options;
            options.limits.input_bytes = InputLimit;
            options.limits.sample_bytes = RetainedAnimationLimit;
            options.limits.raster_bytes = RasterLimit;
            options.limits.rows = 262144;
            options.limits.resources = 256;
            const auto decoded = codecs::psd::decode_merged(bytes, options);
            result = PsdEvidence(decoded);
            if ((family == ValidationFamily::psd && decoded.format != codecs::psd::Format::PSD) ||
                (family == ValidationFamily::psb && decoded.format != codecs::psd::Format::PSB))
                Diagnostic(result, codecs::Reason::UNSUPPORTED_VARIANT, "PSD/PSB identity differs from the recovered family");
        } else {
            codecs::Options options;
            options.limits.input_bytes = InputLimit;
            options.limits.frame_bytes = RasterLimit;
            options.limits.retained_animation_bytes = RetainedAnimationLimit;
            options.limits.composited_bytes = RasterWorkLimit;
            options.limits.frames = FrameLimit;
            result = codecs::validate(bytes, options);
            if (!Matches(family, result.format))
                Diagnostic(result, codecs::Reason::UNSUPPORTED_VARIANT, "Native image identity differs from the recovered family");
        }
        if (result.complete() && ((expectedWidth && result.width != expectedWidth) ||
                                 (expectedHeight && result.height != expectedHeight)))
            Diagnostic(result, codecs::Reason::UNSUPPORTED_VARIANT, "Native dimensions differ from the recovered container");
    } catch (const std::bad_alloc&) {
        Diagnostic(result, codecs::Reason::RESOURCE_UNAVAILABLE, "Native validation allocation unavailable");
    } catch (const std::exception&) {
        Diagnostic(result, codecs::Reason::UPSTREAM_REJECTION_UNCLASSIFIED, "Native validation boundary could not complete");
    } catch (...) {
        Diagnostic(result, codecs::Reason::UPSTREAM_REJECTION_UNCLASSIFIED, "Unclassified native validation failure");
    }
    return Finish(path, value);
}

ValidationStatistics ImageValidation::Statistics() const noexcept {
    return {requests_.load(std::memory_order_relaxed), admitted_.load(std::memory_order_relaxed),
        complete_.load(std::memory_order_relaxed), partial_.load(std::memory_order_relaxed),
        unavailable_.load(std::memory_order_relaxed), failed_.load(std::memory_order_relaxed),
        fallbacks_.load(std::memory_order_relaxed), inputBytesRead_.load(std::memory_order_relaxed),
        maximumActive_.load(std::memory_order_relaxed)};
}
}
