#pragma once
#include "heif_raster.hpp"
#include "hevc_color.hpp"
#include <stdexcept>
namespace cpv {
Image render_heif_srgb(const HevcVisiblePicture& samples,HevcColorConfig color,
    std::span<const std::uint8_t> bytes,const HeifColor* profile,unsigned workers);
void render_heif_srgb_strips(const HevcVisiblePicture&,HevcColorConfig,std::span<const std::uint8_t>,
    const HeifColor*,unsigned workers,const HevcStripSink&);
struct HeifDirectProperties {
    const HevcConfig* config{};
    const HeifSpatial* spatial{};
    const HeifPixelInfo* pixel_info{};
    const HeifColor* nclx{};
    const HeifColor* icc{};
    std::vector<const HeifValue*> transforms; // association order, borrowed
};
// A valid but unsupported feature is distinct from malformed input.
struct HeifUnsupported : std::runtime_error {using std::runtime_error::runtime_error;};
// Shared property selection only; caller must validate item dependencies.
HeifDirectProperties select_heif_image_properties(const HeifTyped& typed,std::uint32_t id,bool grid);
// Extract the clean aperture in source coordinates, leaving rotations and
// reflections to be applied to the selected region after resampling.
HeifWindow take_heif_window(unsigned width,unsigned height,HeifDirectProperties& props);
Image apply_heif_transforms(Image image,const HeifDirectProperties& props);
// Select one direct hvc1 item. No derived/auxiliary composition yet.
HeifDirectProperties select_heif_direct(const HeifTyped& typed,std::uint32_t id);
HevcColorConfig resolve_heif_color(const std::optional<HevcVui>& vui,const HeifColor* nclx);
void validate_heif_direct_geometry(const HeifDirectProperties& props,const HevcSpsPrefix& sps);
// Only after select_heif_prediction_poster has checked the pred relation
// and selected its independent anchor. The requested id remains the master.
Image decode_heif_prediction(std::span<const std::uint8_t>,const HeifTyped&,std::uint32_t id,unsigned workers);
Image decode_heif_direct(std::span<const std::uint8_t> bytes,const HeifTyped& typed,std::uint32_t id,unsigned workers=1);
Image decode_heif_direct_primary(std::span<const std::uint8_t> bytes);
} // namespace cpv
