#pragma once
#include "av1_first_block.hpp"
#include "av1_partition_walk.hpp"
namespace cpv {
struct Av1VideoFrame;
// Persistent keyframe leaf prefix, before prediction modes. One instance per tile.
// Rolling SB-row band includes the previous bottom row (for above-left).
class Av1BlockState {
    friend struct Av1SavedCdfs;
    struct Cell {int segment{-1};unsigned skip{},predicted{};};
    Av1Sequence seq_;Av1FramePrefix frame_;Av1Quantization q_;Av1FilterHeader h_;
    unsigned r0_,r1_,c0_,c1_,sb_,width_,next_r_,next_c_,sr_{},sc_{},covered_{},qindex_;
    bool active_{},read_deltas_{},failed_{};
    std::vector<Cell> band_;
    std::array<int,4> cdef_{},lf_{};
    std::array<std::array<std::uint16_t,3>,3> skip_{{{31671,32768,0},{16515,32768,0},{4576,32768,0}}};
    std::array<std::array<std::uint16_t,9>,3> seg_{{{5622,7893,16093,18233,27809,28373,32533,32768,0},{14274,18230,22557,24935,29980,30851,32344,32768,0},{27527,28487,28723,28890,32397,32647,32679,32768,0}}};
    std::array<std::uint16_t,5> dq_{28160,32120,32677,32768,0},dlf_{28160,32120,32677,32768,0};
    std::array<std::array<std::uint16_t,5>,4> multi_{{{28160,32120,32677,32768,0},{28160,32120,32677,32768,0},{28160,32120,32677,32768,0},{28160,32120,32677,32768,0}}};
    std::array<std::array<std::uint16_t,3>,3> predicted_{{{16384,32768,0},{16384,32768,0},{16384,32768,0}}};
    std::span<unsigned char> current_;
    std::span<const unsigned char> previous_;
    Cell& cell(unsigned row,unsigned col);
public:
    Av1BlockState(const Av1Sequence&,const Av1FramePrefix&,const Av1Quantization&,const Av1FilterHeader&,unsigned r0,unsigned r1,unsigned c0,unsigned c1);
    void segment_maps(std::span<unsigned char> now,std::span<const unsigned char> before){
        current_=now;previous_=before;
    }
    void begin_sb(unsigned row,unsigned col);
    Av1FirstBlock read(Av1RangeDecoder&,const Av1PartitionLeaf&,Av1VideoFrame* video=nullptr);
};
}
