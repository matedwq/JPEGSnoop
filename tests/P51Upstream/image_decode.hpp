#pragma once
#include "bmp.hpp"
namespace cpv {
bool has_gif_signature(std::span<const std::uint8_t> bytes) noexcept;
// Detect supported formats from bytes, not the filename extension.
Image decode_image(std::span<const std::uint8_t> bytes);
}
