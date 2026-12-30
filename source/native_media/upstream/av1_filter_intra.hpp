#pragma once
#include <cstdint>
#include <span>
namespace cpv {
// AV1 Filter Intra, prepared nominal edges, mode index 0..4.
// Output is a tightly packed width*height block, disjoint from inputs.
// Legal transform geometries have power-of-two sides 4..32 and ratio <=4.
void av1_predict_filter_intra(unsigned depth,unsigned width,unsigned height,
    unsigned mode,std::span<const std::uint16_t> top,
    std::span<const std::uint16_t> left,std::uint16_t corner,
    std::span<std::uint16_t> dst);
}
