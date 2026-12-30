// JPEGsnoop N1.2. GPL-2.0-or-later.
#pragma once
#include "Validation.h"
#include <vector>

namespace jpegsnoop::codecs {
struct Jpeg {
    Result evidence;
    std::uint32_t scans = 0;
    std::vector<std::uint8_t> pixels;
};

// All admitted JPEG processes. Return one opaque, top-down BGRA8 image
// and the scan count only after the entire supplied object was verified.
[[nodiscard]] Jpeg decode_jpeg(std::span<const std::uint8_t> bytes,
                               const Options& options = {}) noexcept;
} // namespace jpegsnoop::codecs
