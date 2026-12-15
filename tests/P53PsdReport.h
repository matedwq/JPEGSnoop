#pragma once
#include "../source/native_codecs/psd/Psd.h"
#include <iomanip>
#include <ostream>
#include <span>

namespace p53 {
inline const char* status(jpegsnoop::codecs::Status v) {
    using S = jpegsnoop::codecs::Status;
    switch (v) {
    case S::STRUCTURE_ONLY: return "STRUCTURE_ONLY";
    case S::CODEC_UNAVAILABLE: return "CODEC_UNAVAILABLE";
    case S::DECODE_FAILED: return "DECODE_FAILED";
    case S::FULL_DECODE: return "FULL_DECODE";
    }
    return "UNKNOWN";
}
inline const char* reason(jpegsnoop::codecs::Reason v) {
    using R = jpegsnoop::codecs::Reason;
    switch (v) {
    case R::NONE: return "NONE";
    case R::STRUCTURE_REQUESTED: return "STRUCTURE_REQUESTED";
    case R::UNKNOWN_FORMAT: return "UNKNOWN_FORMAT";
    case R::DEFERRED_CODEC: return "DEFERRED_CODEC";
    case R::UNSUPPORTED_VARIANT: return "UNSUPPORTED_VARIANT";
    case R::LIMIT_EXCEEDED: return "LIMIT_EXCEEDED";
    case R::INVALID_REQUEST: return "INVALID_REQUEST";
    case R::MALFORMED_STRUCTURE: return "MALFORMED_STRUCTURE";
    case R::UPSTREAM_REJECTION_UNCLASSIFIED: return "UPSTREAM_REJECTION_UNCLASSIFIED";
    case R::RESOURCE_UNAVAILABLE: return "RESOURCE_UNAVAILABLE";
    case R::PARTIAL_IMAGE_COVERAGE: return "PARTIAL_IMAGE_COVERAGE";
    }
    return "UNKNOWN";
}
inline void hex(std::ostream& out, std::span<const std::uint8_t> bytes) {
    constexpr char digits[] = "0123456789abcdef";
    out << '"';
    for (auto b : bytes) out << digits[b >> 4] << digits[b & 15];
    out << '"';
}
inline void report(std::ostream& out, const jpegsnoop::codecs::psd::Result& r) {
    using jpegsnoop::codecs::psd::name;
    out << std::boolalpha << "{\"status\":\"" << status(r.status) << "\",\"reason\":\"" << reason(r.reason)
        << "\",\"format\":\"" << name(r.format) << '"';
#define P53_FIELD(f) out << ",\"" #f "\":" << r.f
    P53_FIELD(supplied_bytes); P53_FIELD(container_bytes); P53_FIELD(trailing_bytes); P53_FIELD(container_extent_known);
    P53_FIELD(width); P53_FIELD(height); P53_FIELD(channels); P53_FIELD(depth); P53_FIELD(color_mode); P53_FIELD(compression);
    P53_FIELD(color_data_bytes); P53_FIELD(resource_bytes); P53_FIELD(layer_mask_bytes); P53_FIELD(resource_count);
    P53_FIELD(thumbnail_resources); P53_FIELD(opaque_resources); P53_FIELD(icc_profile_present);
    P53_FIELD(version_info_present); P53_FIELD(real_merged_data); P53_FIELD(layer_count_known);
    P53_FIELD(merged_alpha_declared); P53_FIELD(declared_layers); P53_FIELD(unvalidated_layer_data);
    P53_FIELD(extra_channels_uninterpreted); P53_FIELD(expected_sample_bytes); P53_FIELD(decoded_sample_bytes);
    P53_FIELD(decoded_channels); P53_FIELD(decode_attempted); P53_FIELD(merged_decoded); P53_FIELD(all_visual_content_covered);
    P53_FIELD(sample_digest); P53_FIELD(bgra_digest);
#undef P53_FIELD
    out << ",\"planar_samples\":"; hex(out, r.planar_samples);
    out << ",\"bgra\":"; hex(out, r.bgra); out << '}';
}
} // namespace p53
