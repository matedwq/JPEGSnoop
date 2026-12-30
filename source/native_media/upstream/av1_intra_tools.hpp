#pragma once
#include "av1_intra_prefix.hpp"
namespace cpv {
struct Av1IntraTools {
    bool deferred_intrabc{};
    std::vector<unsigned> y,u,v;
    int filter_mode{-1};
    unsigned y_cache_size{},y_cache_used{},u_cache_size{},u_cache_used{};
};
struct Av1PaletteNeighbors {
    // Available adjacent palettes (sorted, duplicates permitted), empty if absent.
    std::span<const unsigned> above_y,left_y,above_u,left_u;
};
struct Av1IntraToolCdfs {
    std::array<std::array<std::array<std::uint16_t,3>,3>,7> y_mode{};
    std::array<std::array<std::uint16_t,3>,2> uv_mode{{{32461,32768,0},{21488,32768,0}}};
    std::array<std::array<std::uint16_t,8>,7> y_size{},uv_size{};
    std::array<std::array<std::uint16_t,3>,22> filter_use{};
    std::array<std::uint16_t,6> filter_mode{8949,12776,17211,29558,32768,0};
    Av1IntraToolCdfs();
};
// Caller supplies neighbors from the tile context. MI row controls 64-pixel cache boundary.
Av1IntraTools read_av1_intra_tools(Av1RangeDecoder&,Av1IntraToolCdfs&,const Av1Sequence&,const Av1FramePrefix&,const Av1FirstBlock&,const Av1IntraPrefix&,unsigned mi_row,const Av1PaletteNeighbors&);
// First leaf wrapper with fresh CDF and no available neighbors.
Av1IntraTools read_av1_intra_tools(Av1RangeDecoder&,const Av1Sequence&,const Av1FramePrefix&,const Av1FirstBlock&,const Av1IntraPrefix&);
}
