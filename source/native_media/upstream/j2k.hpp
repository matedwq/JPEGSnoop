#pragma once
#include "bmp.hpp"
#include <utility>

namespace cpv {
bool has_j2k_signature(std::span<const std::uint8_t> bytes) noexcept;
struct J2kInfo { unsigned width,height,precision; bool highThroughput, alphaConverted, indexed; };
// A non-null partial flag opts into display-only palette recovery.
J2kInfo j2k_info(std::span<const std::uint8_t> bytes,bool* partial=nullptr);
// Part 1 and single-layer HTJ2K, 8-16 bit components. A nonzero edge
// requests wavelet reduction, retaining at least the target resolution.
std::pair<unsigned,unsigned> j2k_size(std::span<const std::uint8_t> bytes);
Image decode_j2k(std::span<const std::uint8_t> bytes,unsigned edge=0,bool* partial=nullptr);
}
