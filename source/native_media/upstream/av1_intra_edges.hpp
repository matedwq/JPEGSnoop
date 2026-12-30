#pragma once
#include <array>
#include <cstdint>
#include <span>
namespace cpv {
// Resolved DSP mode, distinct from the coded intra mode (0..12).
enum class Av1PreparedMode : unsigned {
    dc,vertical,horizontal,dc_left,dc_top,dc_mid,zone1,zone2,zone3,
    smooth,smooth_vertical,smooth_horizontal,paeth,filter
};
struct Av1PreparedEdges {
    Av1PreparedMode mode{};
    int angle{};
    std::uint16_t corner{};
    std::array<std::uint16_t,128> top{},left{};
};
// Top/left spans contain available reconstructed samples, starting at the
// block origin, clipped to at most twice the respective dimension.
// Empty means unavailable. Extensions are consumed only if their flag
// is set. The caller supplies partition/tile availability and any saved
// pre-filter top row. Unused outputs are zero; filter mode 13 is explicit
// filter-intra (not the coded chroma CfL mode).
Av1PreparedEdges av1_prepare_intra_edges(unsigned depth,unsigned width,unsigned height,
    unsigned coded_mode,int delta,std::span<const std::uint16_t> top,
    std::span<const std::uint16_t> left,std::uint16_t corner,
    bool top_right,bool bottom_left,bool filter_edge);
}
