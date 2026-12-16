#pragma once
#include <cstddef>
#include <cstdint>
#include <span>
namespace cpv {
// In-place TIFF horizontal differencing reversal. Row boundaries reset the
// predictor; stride is samples per pixel (1 for separate planes).
void undo_tiff_predictor2(std::span<std::uint8_t> bytes,std::size_t row_bytes,
    unsigned depth,unsigned stride,bool little);
}
