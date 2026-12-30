#pragma once
#include <array>
#include <cstdint>
#include <span>
#include <vector>
namespace cpv {
// Coefficients in bitstream order: vertical outer/middle/inner,
// then horizontal outer/middle/inner. Chroma outer taps must be zero.
// Input: (w+6)*(h+6) immutable raster, 3-pixel halo. Caller supplies
// picture-edge replication and the special duplicated restoration stripe
// rows (from saved pre-CDEF data). No frame scheduling in this kernel.
std::vector<std::uint16_t> av1_wiener_filter(std::span<const std::uint16_t> halo,
    unsigned w,unsigned h,unsigned depth,bool chroma,const std::array<int,6>& coefficients);
}
