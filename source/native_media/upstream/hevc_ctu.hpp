#pragma once
#include "hevc_cabac.hpp"
#include "hevc_picture.hpp"
#include <array>
namespace cpv {
// I-slice context families for first CTU prefix and subsequent CU syntax.
struct HevcIntraContexts {
    HevcCabacContext sao_merge,sao_type;
    std::array<HevcCabacContext,3> split;
    HevcCabacContext transquant_bypass,part_mode,prev_intra_luma,intra_chroma;
    std::array<HevcCabacContext,3> split_transform;
    std::array<HevcCabacContext,2> cbf_luma;
};
HevcIntraContexts init_hevc_intra_contexts(int qp);
struct HevcSaoComponent {
    unsigned type{},band{},edge{}; // 0 off, 1 band, 2 edge
    std::array<int,4> offsets{}; // signed, before scaling
};
struct HevcFirstCtu {
    std::array<HevcSaoComponent,3> sao;
    bool root_split{},root_split_coded{},merge_left{},merge_up{};
    unsigned closed{}; // Closed filter neighbours, 3x3 bitmap centred on this CTU.
    std::uint64_t lossless_cells{}; // One bit per 8x8 luma region, stride 8.
};
struct HevcFirstCtuConfig {
    unsigned width{},height{},min_cb_log2{},ctb_log2{},chroma{},luma_depth{},chroma_depth{};
    bool sao_luma{},sao_chroma{},allow_bypass{};
};
// Local CTU geometry; neighbour pointers are available in one raster-order slice.
HevcFirstCtu read_hevc_ctu_prefix(HevcCabac& a,HevcIntraContexts& c,const HevcFirstCtuConfig& cfg,
    const HevcFirstCtu* left,const HevcFirstCtu* above,unsigned root_context);
// First picture CTU only: no left/up neighbours or merge flags.
HevcFirstCtu read_hevc_first_ctu(HevcCabac& a,HevcIntraContexts& c,const HevcFirstCtuConfig& cfg);
// Scope-gated integration with existing owned RBSP and slice records.
HevcFirstCtu inspect_hevc_first_ctu(const HevcPicture& picture,std::size_t& bits_read);
}
