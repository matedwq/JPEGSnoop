#pragma once
#include <cstdint>
#include <span>
#include <stdexcept>
namespace cpv {
struct Av1SequenceUnsupported : std::runtime_error {using std::runtime_error::runtime_error;};
struct Av1Sequence {
    unsigned profile{},level{},tier{},still_picture{},reduced{},width_bits{},height_bits{},max_width{},max_height{};
    unsigned initial_delay_present{},initial_delay_minus_one{},frame_id_present{},delta_frame_id_length{},frame_id_length{};
    unsigned sb128{},filter_intra{},intra_edge_filter{},interintra{},masked_compound{},warped_motion{},dual_filter{},order_hint{},jnt_comp{},ref_frame_mvs{};
    unsigned screen_tools{2},integer_mv{2},order_hint_bits{},superres{},cdef{},restoration{};
    unsigned operating_mask{}, presentation_bits{}, removal_bits{}, model_present{};
    unsigned depth{},mono{},color_description{},primaries{2},transfer{2},matrix{2},full_range{},sx{},sy{},chroma_position{},separate_uv_delta_q{},film_grain{};
};
// Select an operating point and count decoder-model timestamps applicable
// to this OBU. Other points can share the same temporal/spatial layers.
Av1Sequence av1_layer_sequence(std::span<const std::uint8_t>,unsigned point,unsigned spatial,unsigned temporal);
// Decode the complete first operating point. Read timing and per-point startup delays. Both reduced and
// ordinary headers. Syntax only, not full AV1 conformance or frame admission.
Av1Sequence parse_av1_sequence(std::span<const std::uint8_t> payload);
}
