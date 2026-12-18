#pragma once
#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>
namespace cpv {
// TIFF 6.0 LZW, MSB-first, early width change, exact strip output.
// Legacy reversed-bit LZW streams are not accepted.
std::vector<std::uint8_t> decode_tiff_lzw(std::span<const std::uint8_t> input,std::size_t expected);
}
