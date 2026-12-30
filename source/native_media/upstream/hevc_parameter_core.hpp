#pragma once
#include "hevc_parameters.hpp"
namespace cpv {
struct HevcVps {
    HevcVpsPrefix prefix;
    bool timing{},poc_proportional{};
    std::uint32_t units_in_tick{},time_scale{},ticks_minus1{};
};
struct HevcScalingSyntax {
    unsigned size_id{},matrix_id{},pred_delta{};
    bool explicit_mode{};
    int dc_minus8{};
    std::vector<int> deltas;
};
std::vector<HevcScalingSyntax> read_hevc_scaling_lists(HevcBits& bits);
struct HevcRefDelta {int delta{};bool used{};};
struct HevcShortTerm {
    bool predicted{};
    int shift{};
    std::vector<HevcRefDelta> refs; // negative nearest first, then positive nearest first
};
struct HevcLongTerm {unsigned poc_lsb{};bool used{};};
struct HevcSpsCore {
    HevcSpsPrefix prefix;
    bool scaling_enabled{},scaling_present{},amp{},sao{},pcm{},pcm_filter_disabled{};
    unsigned pcm_luma_depth{},pcm_chroma_depth{},pcm_min_log2{},pcm_max_log2{};
    std::vector<HevcScalingSyntax> scaling;
    std::vector<HevcShortTerm> short_term;
    bool long_term_present{},temporal_mvp{},strong_smoothing{},vui_present{};
    std::vector<HevcLongTerm> long_term;
    std::size_t consumed_bits{};
};
// VPS single-layer base syntax, HRD and extensions explicitly unsupported.
// SPS core ends immediately after vui_parameters_present_flag.
// No scaling matrix expansion, VUI, SPS extensions or pixel decode yet.
HevcShortTerm read_hevc_slice_rps(HevcBits&,const HevcSpsCore&);
HevcVps parse_hevc_vps(const HevcNal& nal);
HevcSpsCore parse_hevc_sps_core(const HevcNal& nal);
}
