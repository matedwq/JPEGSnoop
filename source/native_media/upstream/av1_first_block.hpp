#pragma once
#include "av1_partition.hpp"
#include "av1_restoration.hpp"
namespace cpv {
struct Av1FirstBlock {
    std::vector<unsigned> partition_path;
    unsigned mi_width{},mi_height{},segment{},skip{},lossless{},qindex{};
    bool skip_mode{};
    int cdef_index{-1};
    std::array<int,4> delta_lf{};
    unsigned skip_count{},segment_count{},delta_q_count{},delta_lf_count{};
};
// Only at the first superblock and first block of a tile, after read_lr.
// No neighbors are available; stop before use_intrabc / intra prediction.
Av1FirstBlock read_av1_first_block(Av1RangeDecoder&,const Av1Sequence&,const Av1FramePrefix&,
    const Av1Quantization&,const Av1FilterHeader&,unsigned mi_row,unsigned mi_col);
}
