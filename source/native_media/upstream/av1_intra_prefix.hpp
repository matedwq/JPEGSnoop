#pragma once
#include "av1_first_block.hpp"
namespace cpv {
struct Av1IntraPrefix {
    unsigned use_intrabc{},has_chroma{},cfl_allowed{};
    int y_mode{-1},uv_mode{-1},angle_y{},angle_uv{},alpha_u{},alpha_v{};
};
// Mutable tile-owned probability bank. Shared angle CDF for both planes.
struct Av1IntraModeCdfs {
    std::array<std::array<std::uint16_t,14>,25> y;
    std::array<std::array<std::uint16_t,8>,8> angles;
    std::array<std::array<std::uint16_t,14>,13> uv0;
    std::array<std::array<std::uint16_t,15>,13> uv1;
    std::array<std::uint16_t,9> sign;
    std::array<std::array<std::uint16_t,17>,6> alpha;
    std::array<std::uint16_t,3> intrabc{30531,32768,0};
    Av1IntraModeCdfs();
};
// Caller supplies immediately adjacent luma modes, -1 for unavailable, 0 for IntraBC.
// Stops before palette/filter-intra or displacement syntax.
Av1IntraPrefix read_av1_intra_modes(Av1RangeDecoder&,Av1IntraModeCdfs&,const Av1Sequence&,const Av1FramePrefix&,
    const Av1FirstBlock&,unsigned mi_row,unsigned mi_col,int above,int left,std::span<std::uint16_t> inter_y={});
// First leaf of an independently displayed keyframe tile only (no neighbors).
// A signaled IntraBC is reported without consuming its motion vector.
// Stops before palette and filter-intra syntax, not pixel prediction.
Av1IntraPrefix read_av1_intra_prefix(Av1RangeDecoder&,const Av1Sequence&,const Av1FramePrefix&,
    const Av1FirstBlock&,unsigned mi_row,unsigned mi_col);
}
