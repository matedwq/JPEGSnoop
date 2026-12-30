#pragma once
#include "av1_range.hpp"
#include <array>
#include <functional>
namespace cpv {
// Motion vectors in eighth-luma-pixel units, row then column.
struct Av1Displacement { int row{},col{}; };
struct Av1IntrabcCdf {
    std::array<std::uint16_t,5> joint{4096,11264,19328,32768,0};
    struct Component {
        std::array<std::uint16_t,3> sign{16384,32768,0},class0{27648,32768,0};
        std::array<std::uint16_t,12> cls{28672,30976,31858,32320,32551,32656,32740,32757,32762,32767,32768,0};
        std::array<std::array<std::uint16_t,3>,10> bits{{{17408,32768,0},{17920,32768,0},{18944,32768,0},{20480,32768,0},{22528,32768,0},{24576,32768,0},{28672,32768,0},{29952,32768,0},{29952,32768,0},{30720,32768,0}}};
    };
    std::array<Component,2> component{};
};
struct Av1IntrabcGeometry {
    unsigned row{},col{},width{},height{}; // row/col in MI units; block size in pixels
    unsigned row_start{},row_end{},col_start{},col_end{}; // tile MI bounds
    bool sb128{},has_chroma{},sx{},sy{};
};
// The lookup exposes only already decoded MI records. Nominal block sizes are
// in MI units; an unavailable record has decoded=false.
struct Av1IntrabcNeighbor {
    bool decoded{},intrabc{};
    unsigned width{},height{};
    Av1Displacement mv{};
};
struct Av1IntrabcCandidate { Av1Displacement mv{};unsigned weight{}; };
struct Av1IntrabcStack {
    std::array<Av1IntrabcCandidate,8> entries{};
    unsigned count{},nearest{};
};
using Av1IntrabcLookup=std::function<Av1IntrabcNeighbor(unsigned row,unsigned col)>;
// Keyframe-only specialization of AV1 find_mv_stack(0), INTRA_FRAME reference.
// No temporal/foreign-reference candidates; global vector is zero. The lookup
// must not expose future partitions. Frame dimensions are MI, not tile dimensions.
Av1IntrabcStack av1_intrabc_stack(const Av1IntrabcGeometry&,unsigned frame_rows,unsigned frame_cols,const Av1IntrabcLookup&);
// Persistent tile CDF bank; caller supplies candidate stack entries from traversal.
Av1Displacement read_av1_intrabc_difference(Av1RangeDecoder&,Av1IntrabcCdf&);
Av1Displacement av1_intrabc_predictor(const Av1IntrabcGeometry&,Av1Displacement nearest,Av1Displacement near);
Av1Displacement av1_intrabc_add(Av1Displacement predictor,Av1Displacement difference);
bool av1_intrabc_valid(const Av1IntrabcGeometry&,Av1Displacement) noexcept;
}
