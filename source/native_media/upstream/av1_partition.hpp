#pragma once
#include "av1_range.hpp"
#include <array>
namespace cpv {
enum class Av1Partition : unsigned { none,horz,vert,split,horz_a,horz_b,vert_a,vert_b,horz4,vert4 };
// Keyframe partition CDFs from AV1 specification, section 9.3.
// Each tile owns its mutable copy; no sharing of adaptation state.
class Av1PartitionCdfs {
    std::array<std::array<std::uint16_t,11>,20> rows_{};
public:
    Av1PartitionCdfs();
    std::span<std::uint16_t> row(unsigned bsl,unsigned context);
};
// bsl=log2(square MI width); context=2*left_smaller+above_smaller.
// The caller determines neighbor availability and frame edges.
// No block traversal or restoration syntax is performed here.
Av1Partition read_av1_partition(Av1RangeDecoder& decoder,Av1PartitionCdfs& bank,
    unsigned bsl,unsigned context,bool has_rows,bool has_cols);
}
