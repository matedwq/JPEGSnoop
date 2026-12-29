// JPEGsnoop N1.2. GPL-2.0-or-later.
#pragma once
#include "Validation.h"
#include <vector>

namespace jpegsnoop::codecs {
struct BaselineJpeg {
    Result evidence;
    // Top-down opaque BGRA8, transferred from the decoder only for a
    // complete single image. Never expose a partial or stale preview.
    std::vector<std::uint8_t> pixels;
};

// Same bounded validation and digests as validate(). Only 8-bit SOF0 with
// one or three components is eligible. No implicit tables or OS fallback.
[[nodiscard]] BaselineJpeg decode_baseline_jpeg(std::span<const std::uint8_t> bytes,
                                                const Options& options = {}) noexcept;
} // namespace jpegsnoop::codecs
