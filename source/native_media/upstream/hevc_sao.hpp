#pragma once
#include "hevc_ctu.hpp"
namespace cpv {
// Initial HEVC scope: 8/10-bit, zero range-extension offset scale.
// Source is the immutable deblocked coded plane, with neighbours across
// CTUs available within the single slice. Return dense region raster order.
// Picture edges lacking either EO neighbour are unchanged.
std::vector<std::uint16_t> hevc_sao_region(std::span<const std::uint16_t> source,
    unsigned width,unsigned height,unsigned x,unsigned y,unsigned rw,unsigned rh,
    unsigned depth,const HevcSaoComponent& sao);
} // namespace cpv
