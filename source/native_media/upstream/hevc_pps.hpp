#pragma once
#include "hevc_sps.hpp"
namespace cpv {
struct HevcPps {
    unsigned id{},sps_id{},extra_header_bits{},ref_l0_minus1{},ref_l1_minus1{},qp_delta_depth{};
    bool dependent{},output_present{},sign_hiding{},cabac_init{},constrained_intra{},transform_skip{},cu_qp_delta{};
    int init_qp_minus26{},cb_offset{},cr_offset{};
    bool slice_chroma_offsets{},weighted_pred{},weighted_bipred{},transquant_bypass{},tiles{},wpp{},uniform{true};
    std::vector<unsigned> columns,rows; // derived positive CTB counts
    bool across_tiles{true},across_slices{},deblock_control{},deblock_override{},deblock_disabled{};
    int beta_div2{},tc_div2{};
    bool scaling_present{},lists_modification{},slice_header_extension{},extension_present{},range_extension{};
    unsigned parallel_merge_log2{},transform_skip_log2{2},chroma_qp_depth{},sao_luma_scale{},sao_chroma_scale{};
    bool cross_component{},chroma_qp_list{};
    std::vector<HevcScalingSyntax> scaling;
    std::vector<std::array<int,2>> chroma_offsets;
};
// Base and range-extension syntax with linked SPS geometry; no tile execution,
// scaling matrix expansion, or range-extension reconstruction.
HevcPps parse_hevc_pps(const HevcNal& nal,const HevcSpsCore& sps);
}
