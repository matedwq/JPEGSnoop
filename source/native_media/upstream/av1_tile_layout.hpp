#pragma once
#include "av1_frame_prefix.hpp"
#include <vector>
namespace cpv {
struct Av1TileLayout {
    unsigned uniform{},sb_cols{},sb_rows{},cols_log2{},rows_log2{},context_id{},size_bytes{};
    std::vector<unsigned> col_starts,row_starts; // MI units, including final boundary
    std::size_t quant_bit_offset{};
};
// Parse tile_info only; tile group byte extents require the full frame header.
Av1TileLayout parse_av1_tile_layout(std::span<const std::uint8_t> payload,const Av1Sequence& seq,const Av1FramePrefix& frame);
}
