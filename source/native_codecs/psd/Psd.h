// Native PSD/PSB merged-raster validation, P5.3. No product dispatch changes.
#pragma once

#include "../Validation.h"
#include <cstdint>
#include <span>
#include <vector>

namespace jpegsnoop::codecs::psd {

enum class Format { UNKNOWN, PSD, PSB };

struct Limits {
    std::uint64_t input_bytes = 256 * MiB;
    std::uint64_t sample_bytes = 64 * MiB;
    std::uint64_t raster_bytes = 256 * MiB;
    std::uint32_t rows = 1048576; // Sum of rows across every merged channel.
    std::uint32_t resources = 4096;
};
struct Options {
    Limits limits{}; // Positive limits may only narrow the qualified profile.
    bool decode_pixels = true;
};

struct Result {
    Format format = Format::UNKNOWN;
    Status status = Status::CODEC_UNAVAILABLE;
    Reason reason = Reason::UNKNOWN_FORMAT;
    std::uint64_t supplied_bytes = 0, container_bytes = 0, trailing_bytes = 0;
    bool container_extent_known = false;
    std::uint32_t width = 0, height = 0;
    std::uint16_t channels = 0, depth = 0, color_mode = 0, compression = 0;
    std::uint64_t color_data_bytes = 0, resource_bytes = 0, layer_mask_bytes = 0;
    std::uint32_t resource_count = 0, thumbnail_resources = 0, opaque_resources = 0;
    bool icc_profile_present = false;
    bool version_info_present = false, real_merged_data = true;
    // This shallow count is diagnostic only. The layer section is never
    // declared validated merely because its leading count was readable.
    bool layer_count_known = false, merged_alpha_declared = false;
    std::uint32_t declared_layers = 0;
    bool unvalidated_layer_data = false, extra_channels_uninterpreted = false;
    std::uint64_t expected_sample_bytes = 0, decoded_sample_bytes = 0;
    std::uint32_t decoded_channels = 0;
    bool decode_attempted = false, merged_decoded = false;
    bool all_visual_content_covered = false;
    // FNV-1a diagnostic hashes of the full vectors below, without a header.
    std::uint64_t sample_digest = 14695981039346656037ull;
    std::uint64_t bgra_digest = 14695981039346656037ull;
    // Exact channel-planar source samples, with 16-bit samples big-endian.
    std::vector<std::uint8_t> planar_samples;
    // Top-down opaque BGRA8 from gray or RGB base channels. 16-bit display
    // conversion takes the high byte. No ICC transform or alpha inference.
    std::vector<std::uint8_t> bgra;

    bool complete() const noexcept { return status == Status::FULL_DECODE; }
};

// PSD v1 / PSB v2, 8/16-bit RGB or grayscale; raw, row PackBits, zlib ZIP
// and ZIP prediction. All merged channels are decoded, including extra ones,
// but extras, any layer/mask section, thumbnails, unknown resource blocks,
// nonempty color-mode data or trailing bytes retain explicit partial coverage.
// VersionInfo hasRealMergedData=false also forbids a FULL_DECODE result.
// Recognized metadata-only resource payloads are not semantically validated;
// full decoding refers to raster coverage, not universal PSD conformance.
// Generic upstream entropy rejections are inconclusive CODEC_UNAVAILABLE.
// A caller must retain its existing recovery fallback for unavailable/partial
// results. Limits cover retained buffers and input/work, not process peak RSS.
Result decode_merged(std::span<const std::uint8_t> bytes,
                     const Options& options = {}) noexcept;
const char* name(Format) noexcept;

} // namespace jpegsnoop::codecs::psd
