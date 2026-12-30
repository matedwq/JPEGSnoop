#pragma once
#include "av1_quantization.hpp"
namespace cpv {
struct Av1GlobalMotion {
    unsigned type{};
    std::array<int,6> params{0,0,65536,0,0,65536};
};
struct Av1FilterHeader {
    std::array<Av1GlobalMotion,7> global{};
    std::array<unsigned,4> levels{};
    unsigned sharpness{},delta_enabled{},delta_update{};
    std::array<unsigned,8> ref_update{};
    std::array<int,8> ref_delta{1,0,0,0,-1,0,-1,-1};
    std::array<unsigned,2> mode_update{};
    std::array<int,2> mode_delta{};
    unsigned cdef_damping{3},cdef_bits{};
    std::array<unsigned,8> cdef_y_primary{},cdef_y_secondary{},cdef_uv_primary{},cdef_uv_secondary{};
    // Restoration types in wire order: 0 none, 1 switchable, 2 Wiener, 3 SGRPROJ.
    std::array<unsigned,3> restoration_type{},restoration_size{};
    unsigned restoration_shift{},restoration_uv_shift{};
    // 0 ONLY_4X4, 1 LARGEST, 2 SELECT.
    unsigned tx_mode{},reduced_tx_set{};
    bool warped_motion{},compound{},skip_mode{};
    std::size_t grain_bit_offset{};
};
// Independent displayed keyframe only. Parses syntax, not filtering pixels.
// Stops before film_grain_params; no claim of complete frame validation.
Av1FilterHeader parse_av1_filter_header(std::span<const std::uint8_t> payload,const Av1Sequence& seq,const Av1FramePrefix& frame,const Av1Quantization& quant, bool inter=false,bool skip_allowed=false,const Av1FilterHeader* previous=nullptr,bool high_precision=false);
}
