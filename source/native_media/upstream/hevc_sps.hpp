#pragma once
#include "hevc_parameter_core.hpp"
namespace cpv {
struct HevcVui {
    bool aspect_present{},overscan_present{},overscan_appropriate{},signal_present{},full_range{},color_present{},chroma_location_present{};
    unsigned aspect_idc{},sar_width{},sar_height{},video_format{5},primaries{2},transfer{2},matrix{2},chroma_top{},chroma_bottom{};
    bool neutral_chroma{},field_seq{},frame_field_info{},display_window{},timing{},poc_proportional{};
    std::array<unsigned,4> display_offsets{};
    std::uint32_t units_in_tick{},time_scale{},ticks_minus1{};
    bool restriction{},tiles_fixed{},mv_over_boundaries{true},restricted_refs{};
    unsigned segmentation{},bytes_denom{2},bits_denom{1},mv_horizontal{15},mv_vertical{15};
};
struct HevcSps {
    HevcSpsCore core;
    std::optional<HevcVui> vui;
    bool extension_present{},range_extension{};
    // Nine flags, in syntax order, MSB first. Actual tool execution deferred.
    unsigned range_flags{};
};
// Complete RBSP for the supported base/range-extension syntax subset.
// HRD, multilayer, 3D, SCC, other extensions are explicitly unsupported.
HevcSps parse_hevc_sps(const HevcNal& nal);
}
