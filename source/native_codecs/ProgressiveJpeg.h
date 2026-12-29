// JPEGsnoop N1.2. GPL-2.0-or-later.
#pragma once
#include "Validation.h"
#include <vector>

namespace jpegsnoop::codecs {
struct ProgressiveJpeg {
    Result evidence;
    // A progressive JPEG is one image. Publish its scan count and top-down
    // opaque BGRA8 bytes only after complete input and pixel coverage.
    std::uint32_t scans = 0;
    std::vector<std::uint8_t> pixels;
};

// Immutable input, 8-bit Huffman SOF2, one or three components.
[[nodiscard]] ProgressiveJpeg decode_progressive_jpeg(std::span<const std::uint8_t> bytes,
                                                      const Options& options = {}) noexcept;
} // namespace jpegsnoop::codecs
