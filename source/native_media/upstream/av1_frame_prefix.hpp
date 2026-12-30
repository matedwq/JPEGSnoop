#pragma once
#include "av1_sequence.hpp"
#include <cstddef>
namespace cpv {
struct Av1FrameUnsupported : std::runtime_error {using std::runtime_error::runtime_error;};
struct Av1FramePrefix {
    unsigned show_existing{},frame_type{},show_frame{1},showable{},error_resilient{1};
    unsigned disable_cdf{},screen_tools{},integer_mv_signaled{},integer_mv{1};
    unsigned current_frame_id{},size_override{},order_hint{},primary_ref{7},refresh_flags{255};
    unsigned upscaled_width{},width{},height{},use_superres{},superres_denom{8};
    unsigned render_different{},render_width{},render_height{},mi_cols{},mi_rows{};
    unsigned intrabc{},disable_end_cdf{};
    std::size_t tile_info_bit_offset{};
};
// Prefix of uncompressed_header through disable_frame_end_update_cdf.
// Displayed KEY_FRAME only, one operating point without timing model.
// The returned bit offset points to tile_info; no claim of full frame validity.
Av1FramePrefix parse_av1_frame_prefix(std::span<const std::uint8_t> payload,const Av1Sequence& seq);
}
