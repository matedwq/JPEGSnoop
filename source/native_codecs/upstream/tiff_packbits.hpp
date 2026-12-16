#pragma once
#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>
namespace cpv {
// TIFF PackBits, independent row boundaries, exact output size.
// 0x80 is a no-op; only no-ops may follow the final decoded row.
std::vector<std::uint8_t> decode_tiff_packbits(std::span<const std::uint8_t> input,
    std::size_t row_bytes,std::size_t rows);
}
