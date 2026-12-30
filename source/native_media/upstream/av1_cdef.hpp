#pragma once
#include <array>
#include <cstdint>
#include <span>
namespace cpv {
struct Av1CdefDirection {unsigned direction{},variance{};};
// 64 raster samples, normalized to 8-bit for direction estimation.
Av1CdefDirection av1_cdef_direction(std::span<const std::uint16_t> block,unsigned depth);
// Raster (w+4)*(h+4), 2-pixel halo on each side; unavailable halo
// samples use 65535. Input remains immutable. Strengths are already
// scaled to depth; primary may be variance-adjusted. Damping is effective.
std::array<std::uint16_t,64> av1_cdef_filter(std::span<const std::uint16_t> halo,
    unsigned w,unsigned h,unsigned depth,unsigned dir,unsigned primary,unsigned secondary,unsigned damping);
}
