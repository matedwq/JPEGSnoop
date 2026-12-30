#pragma once
#include <array>
#include <cstdint>
#include <span>
#include <vector>
namespace cpv {
// AV1 self-guided restoration of a single stripe. The immutable halo
// has dimensions (w+6)*(h+6), including replicated picture edges and
// saved pre-CDEF boundary rows. Weights are decoded xqd, not xq.
std::vector<std::uint16_t> av1_sgr_filter(std::span<const std::uint16_t> halo,
    unsigned w,unsigned h,unsigned depth,unsigned set,const std::array<int,2>& xqd);
}
