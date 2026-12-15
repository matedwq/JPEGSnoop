// JPEGSnoop native TIFF page graph qualification, P5.2. GPL-2.0-or-later.
#pragma once

#include "../Validation.h"
#include <vector>

namespace jpegsnoop::codecs::tiff_pages {

struct Limits {
    std::uint64_t input_bytes = 256 * MiB;
    std::uint64_t raster_bytes = 256 * MiB;
    // Sum of all admitted BGRA rasters; pages are released between decodes.
    std::uint64_t decoded_work_bytes = 512 * MiB;
    std::uint32_t directories = 4096;
    std::uint32_t entries_per_directory = 4096;
    std::uint32_t total_entries = 65536;
    std::uint32_t edges = 16384;
};

struct Options {
    Limits limits{}; // Callers may narrow, but cannot enlarge, this profile.
    bool decode_pixels = true;
};

struct Page {
    std::uint64_t ifd_offset = 0;
    bool main_chain = false;
    std::uint32_t source_width = 0, source_height = 0;
    std::uint32_t width = 0, height = 0; // Returned orientation-adjusted raster.
    Status status = Status::STRUCTURE_ONLY;
    Reason reason = Reason::PARTIAL_IMAGE_COVERAGE;
    bool decode_attempted = false;
    std::uint64_t decoded_pixel_bytes = 0;
    std::uint64_t digest = 14695981039346656037ull;
};

struct Result {
    codecs::Result summary{};
    std::uint32_t main_chain_pages = 0;
    std::uint32_t subifd_only_pages = 0;
    std::uint32_t edges_examined = 0;
    std::uint32_t shared_references = 0;
    std::uint32_t entries_examined = 0;
    // Complete traversal of main NextIFD and tag-330 SubIFD edges. This does
    // not claim to interpret Exif/GPS/MakerNote or other metadata semantics.
    bool directory_graph_complete = false;
    bool private_image_data_present = false;
    // Unique IFDs in deterministic depth-first order: parent, SubIFD array
    // order (including each child's NextIFD chain), then parent's NextIFD.
    // A shared acyclic IFD is decoded once, not counted as a second page.
    std::vector<Page> pages;

    bool complete() const noexcept { return summary.complete(); }
};

// Immutable standalone classic/BigTIFF image-directory validation, II/MM.
// FULL_DECODE requires every indexed raster, including reduced images/masks,
// to decode completely. A successful prefix never qualifies the whole file.
// Unknown/unsupported native codec rejections remain CODEC_UNAVAILABLE;
// only positively identified malformed framing/ranges/cycles produce
// DECODE_FAILED. Retain the established recovery fallback for exclusions.
// Known private image payloads (Photoshop resources/layers or unrecognized
// typed IFD pointers) retain STRUCTURE_ONLY after public IFDs decode.
// TIFF has no declared total object extent; supplied bytes and raster counts
// are honest coverage observations, not claims about every metadata byte.
Result validate_all(std::span<const std::uint8_t> bytes,
                    const Options& options = {}) noexcept;

} // namespace jpegsnoop::codecs::tiff_pages
