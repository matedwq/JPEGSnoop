#pragma once
#include "hevc_pps.hpp"
namespace cpv {
struct HevcWeight {
    int scale{1},offset{};
    unsigned shift{};
    bool identity()const{return scale==(1<<shift)&&!offset;}
};
struct HevcIdrSlice {
    std::vector<int> reference_deltas;
    std::array<HevcWeight,3> weights{};
    bool b_context{},mvd_l1_zero{},temporal_mvp{};
    unsigned active0{},active1{};
    bool first{},no_output_prior{},output{true},sao_luma{},sao_chroma{},cu_chroma_qp{};
    unsigned pps_id{},address{},colour_plane{},type{};
    int qp_delta{},qp{},cb_delta{},cr_delta{},beta_div2{},tc_div2{};
    bool deblock_override{},deblock_disabled{},across_slices{};
    unsigned entry_width{},poc{},merge_candidates{};
    std::vector<std::uint64_t> entry_sizes_ebsp;
    std::vector<std::uint8_t> extension;
    std::size_t data_rbsp_offset{},data_ebsp_offset{};
};
// Direct IDR or qualified track I/P/B slices, layer/temporal ID zero. Entry sizes are
// encoded EBSP byte counts, not RBSP offsets. CABAC data is not decoded.
HevcIdrSlice parse_hevc_idr_slice(const HevcNal& nal,const HevcSpsCore& sps,const HevcPps& pps,bool intra_track=false);
}
