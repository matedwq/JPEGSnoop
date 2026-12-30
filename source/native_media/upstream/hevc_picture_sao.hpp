#pragma once
#include "hevc_picture_deblock.hpp"
#include "hevc_sao.hpp"
namespace cpv {
struct HevcPictureSaoStats {
    std::array<std::uint64_t,3> band_ctus{},edge_ctus{},band_changed{},edge_changed{};
    unsigned merge_left{},merge_up{};
};
// Parameters are the resolved CTU prefixes in raster order. The initial
// single-slice/no-tile scope has no unavailable internal CTU boundaries.
HevcPictureSaoStats hevc_sao_picture(HevcReconstruction& image,unsigned ctb_log2,
    bool luma_enabled,bool chroma_enabled,std::span<const HevcFirstCtu> ctus);
HevcReconstruction reconstruct_hevc_filtered(const HevcPicture& picture,
    HevcPictureSaoStats* stats=nullptr);
} // namespace cpv
