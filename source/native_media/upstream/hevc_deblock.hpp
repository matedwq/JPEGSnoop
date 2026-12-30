#pragma once
#include <array>
namespace cpv {
// Canonical edge patch: eight lines along the boundary, each ordered
// p3,p2,p1,p0,q0,q1,q2,q3. Two independent groups of four lines.
// beta and tc are unscaled 8-bit thresholds. Geometry/BS/QP selection
// and placement in the picture are the caller's responsibility.
using HevcDeblockPatch=std::array<int,64>;
struct HevcDeblockConfig {
    unsigned bit_depth{},component{},beta{};
    std::array<unsigned,2> tc{};
    std::array<bool,2> protect_p{},protect_q{};
};
HevcDeblockPatch hevc_deblock_edge(const HevcDeblockPatch& input,const HevcDeblockConfig& cfg);
// Initial all-intra single-slice scope. Luma grid, four-line segments.
unsigned hevc_intra_edge_strength(unsigned w,unsigned h,unsigned x,unsigned y,
    bool vertical,bool prediction_or_transform_edge,bool disabled);
// Unbiased luma QPs; offsets are slice offset_div2 and PPS chroma offset.
// Returned thresholds are unscaled; the sample kernel scales by bit depth.
struct HevcDeblockThresholds {unsigned beta{},tc{};};
HevcDeblockThresholds hevc_deblock_thresholds(unsigned depth,unsigned component,
    int qp_p,int qp_q,unsigned strength,int beta_div2,int tc_div2,int chroma_offset=0,bool full_chroma=false);
} // namespace cpv
