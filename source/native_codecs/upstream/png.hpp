#pragma once
#include "bmp.hpp"
#include <stdexcept>
namespace cpv {
// Only positive scanline errors have this type. Generic codec errors still
// include unsupported and resource-limited inputs.
struct PngRasterError final : std::runtime_error {
    using std::runtime_error::runtime_error;
};
// All legal static PNG color types/depths, including Adam7, straight BGRA8 output.
// 16-bit samples are rounded to 8-bit; transparency compared at source depth.
Image decode_png(std::span<const std::uint8_t> bytes);

// Number of samples in complete, unfiltered rows, in Adam7 pass order.
// This review-only observation never attests to stream integrity.
std::size_t damaged_png_samples(std::span<const std::uint8_t> bytes, bool missing_end);
}
