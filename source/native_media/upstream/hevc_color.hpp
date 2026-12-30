#pragma once
#include "hevc_visible.hpp"
#include "bmp.hpp"
#include <functional>
namespace cpv {
// CICP matrix/range and HEVC chroma_sample_loc_type (0..5).
// Unspecified matrix uses explicit BT.601 fallback; unspecified siting uses left.
// The probe preserves nonlinear R'G'B'. Display paths also map tagged wide gamut and HDR.
struct HevcColorConfig {
    unsigned matrix{2},location{},primaries{2},transfer{2};
    bool full_range{};
    bool display{}; // Apply transfer and gamut conversion for the SDR surface.
};
HevcColorConfig hevc_vui_color(const std::optional<HevcVui>& vui);
Image hevc_to_bgra(const HevcVisiblePicture& picture,const HevcColorConfig& cfg,unsigned workers=1,unsigned reduction=1);
Image hevc_to_bgra(const HevcVisiblePicture& picture);
// The consumer sees complete full-width strips in order. Chroma interpolation
// uses the entire picture, including neighbours outside the current strip.
using HevcStripSink=std::function<void(Image&)>;
void hevc_bgra_strips(const HevcVisiblePicture&,const HevcColorConfig&,unsigned workers,const HevcStripSink&);
} // namespace cpv
