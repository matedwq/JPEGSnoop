#pragma once
#include "bmp.hpp"
namespace cpv {
// All legal static PNG color types/depths, including Adam7, straight BGRA8 output.
// 16-bit samples are rounded to 8-bit; transparency compared at source depth.
Image decode_png(std::span<const std::uint8_t> bytes);
}
