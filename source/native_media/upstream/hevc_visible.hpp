#pragma once
#include "hevc_picture_sao.hpp"
namespace cpv {
// Visible coded-image samples after the SPS conformance window only.
// VUI is retained for subsequent colour conversion; HEIF clap/irot/imir
// and optional VUI default display window are not applied at this stage.
struct HevcVisiblePicture {
    unsigned bit_depth{},chroma{};
    std::array<HevcSamplePlane,3> planes;
    std::optional<HevcVui> vui;
};
HevcVisiblePicture hevc_conformance_crop(HevcReconstruction image,const HevcSps& sps);
HevcVisiblePicture reconstruct_hevc_visible(const HevcPicture& picture);
} // namespace cpv
