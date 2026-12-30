// JPEGsnoop N1.2. GPL-2.0-or-later.
#pragma once
#include "Validation.h"
#include <vector>

namespace jpegsnoop::codecs {
struct CmykJpeg {
    Result evidence;
    // Complete documents only. One opaque top-down BGRA8 image, regardless
    // of the number of scans. Device-color conversion without ICC matching.
    std::uint32_t scans = 0;
    std::vector<std::uint8_t> pixels;
};

// 8-bit Huffman SOF0/SOF1/SOF2. Straight named CMYK, Adobe CMYK or Adobe YCCK.
[[nodiscard]] CmykJpeg decode_cmyk_jpeg(std::span<const std::uint8_t> bytes,
                                        const Options& options = {}) noexcept;
} // namespace jpegsnoop::codecs
