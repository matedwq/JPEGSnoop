#pragma once
#include "av1_filter_header.hpp"
namespace cpv {
struct Av1GrainHeader {
    int reference=-1;
    unsigned apply{},seed{},chroma_from_luma{},scaling_minus8{},lag{},coeff_shift_minus6{},scale_shift{};
    unsigned cb_mult{},cb_luma_mult{},cb_offset{},cr_mult{},cr_luma_mult{},cr_offset{},overlap{},clip{};
    std::vector<unsigned> y_values,y_scaling,cb_values,cb_scaling,cr_values,cr_scaling;
    std::vector<int> ar_y,ar_cb,ar_cr;
    std::size_t syntax_end_bit{},header_bytes{};
};
// Displayed keyframe grain syntax and OBU-specific termination only.
// type 6: zero byte alignment; type 3: trailing one then zero bits.
Av1GrainHeader parse_av1_grain_header(std::span<const std::uint8_t> payload,const Av1Sequence& seq,const Av1FramePrefix& frame,const Av1FilterHeader& filter,unsigned obu_type,bool inter=false);
}
