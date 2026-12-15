// JPEGSnoop native codec foundation, P5.1. No product dispatch is changed.
// The independently authored codecs are identified in PROVENANCE.json.
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

namespace jpegsnoop::codecs {

enum class Format { UNKNOWN, BMP, GIF, PNG, APNG, JPEG, TIFF, WEBP, HEIF, AVIF };
enum class Status { STRUCTURE_ONLY, CODEC_UNAVAILABLE, DECODE_FAILED, FULL_DECODE };
enum class Reason {
    NONE, STRUCTURE_REQUESTED, UNKNOWN_FORMAT, DEFERRED_CODEC,
    UNSUPPORTED_VARIANT, LIMIT_EXCEEDED, INVALID_REQUEST,
    MALFORMED_STRUCTURE, UPSTREAM_REJECTION_UNCLASSIFIED,
    RESOURCE_UNAVAILABLE, PARTIAL_IMAGE_COVERAGE
};
// This describes the preflight evidence, not universal format conformance.
enum class Inspection { SIGNATURE_ONLY, HEADER, FRAMING, DIRECTORY_INDEX };

inline constexpr std::uint64_t MiB = 1024u * 1024u;
struct Limits {
    std::uint64_t input_bytes = 256 * MiB;
    std::uint64_t frame_bytes = 256 * MiB;
    std::uint64_t retained_animation_bytes = 128 * MiB;
    // Total work for all displayed canvases, not simultaneously retained memory.
    std::uint64_t composited_bytes = 512 * MiB;
    std::uint32_t frames = 4096;
};
struct Options {
    Limits limits{}; // May lower the limits; cannot enlarge the qualified profile.
    bool decode_pixels = true;
};

struct Coverage {
    std::uint64_t supplied_bytes = 0;
    // Extent of a framed leading object, not a claim that every metadata byte
    // was semantically interpreted. TIFF has no declared whole-file extent.
    std::uint64_t container_bytes = 0;
    bool container_extent_known = false;
    bool unexamined_trailing_bytes = false;
    std::uint32_t expected_frames = 0;
    // Counts confirmed returned rasters. An exception inside an upstream
    // aggregate decoder does not expose its partially decoded internal frames.
    std::uint32_t decoded_frames = 0;
    std::uint32_t composited_frames = 0;
    bool frame_count_known = false;
    bool poster_present = false;
    bool poster_decoded = false;
    // TIFF SubIFDs / JPEG MPF need image-graph traversal beyond this profile.
    bool untraversed_image_graph = false;
};

struct Result {
    Status status = Status::CODEC_UNAVAILABLE;
    Reason reason = Reason::UNKNOWN_FORMAT;
    Format format = Format::UNKNOWN;
    Inspection inspection = Inspection::SIGNATURE_ONLY;
    std::uint32_t width = 0, height = 0;
    Coverage coverage{};
    bool decode_attempted = false;
    std::uint64_t decoded_pixel_bytes = 0, composited_pixel_bytes = 0;
    // Diagnostic, noncryptographic FNV-1a. For each raster in file order:
    // LE32 width, LE32 height, then complete top-down straight BGRA8 bytes.
    // A separate APNG poster precedes its rectangles in rectangle_digest.
    // canvas_digest includes each displayed canvas once; no repeated loops.
    std::uint64_t rectangle_digest = 14695981039346656037ull;
    std::uint64_t canvas_digest = 14695981039346656037ull;
    std::array<char, 192> diagnostic{};

    bool complete() const noexcept { return status == Status::FULL_DECODE; }
};

// Immutable in-memory validation. No files, registry, UI, OS codec, external
// runtime, network or recovery writes. Input lifetime belongs to the caller.
// FULL_DECODE requires every declared visual frame plus any separate poster;
// TIFF currently decodes the first top-level IFD only. More pages/SubIFDs and
// JPEG MPF/trailing data keep a successful primary decode STRUCTURE_ONLY.
// DECODE_FAILED is reserved for positively identified malformed preflight
// structure. Generic upstream exceptions combine invalid/unsupported/limit
// errors and become CODEC_UNAVAILABLE/UPSTREAM_REJECTION_UNCLASSIFIED. Such a
// result is not evidence that a recovery candidate is invalid; retain fallback.
// Limits bound input/rasters/work, not whole-process peak memory or wall time.
Result validate(std::span<const std::uint8_t> bytes, const Options& options = {}) noexcept;

const char* name(Format) noexcept;
const char* name(Status) noexcept;
const char* name(Reason) noexcept;
const char* name(Inspection) noexcept;

} // namespace jpegsnoop::codecs
