#pragma once
#include "av1_tile_layout.hpp"
#include <array>
namespace cpv {
struct Av1Quantization {
    unsigned base_q{},diff_uv{},using_qmatrix{},qm_y{},qm_u{},qm_v{};
    int y_dc{},u_dc{},u_ac{},v_dc{},v_ac{};
    unsigned segmentation{},update_map{},temporal_update{},update_data{},pre_skip{},last_active{};
    std::array<unsigned,64> feature_enabled{};
    std::array<int,64> feature_data{};
    unsigned delta_q_present{},delta_q_res{},delta_lf_present{},delta_lf_res{},delta_lf_multi{};
    std::array<unsigned,8> segment_q{},lossless{};
    unsigned coded_lossless{},all_lossless{};
    std::size_t filter_bit_offset{};
};
// Frame-level quantization/segmentation syntax for displayed keyframes only.
// Per-block entropy-coded segment IDs and delta values are later stages.
Av1Quantization parse_av1_quantization(std::span<const std::uint8_t> payload,const Av1Sequence& seq,const Av1FramePrefix& frame,const Av1TileLayout& tile,const Av1Quantization* previous=nullptr);
}
