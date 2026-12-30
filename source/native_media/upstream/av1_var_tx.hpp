#pragma once
#include "av1_range.hpp"
#include <array>
#include <vector>
namespace cpv {
struct Av1VarTxCdf {
    std::array<std::array<std::uint16_t,3>,21> split{};
    Av1VarTxCdf();
};
struct Av1VarTxLeaf { unsigned row{},col{},width{},height{},depth{}; };
struct Av1VarTxResult {
    // MI dimensions and offsets; map stores normative TX enum, -1 for unvisited cells.
    unsigned width{},height{};
    std::vector<int> sizes;
    std::vector<Av1VarTxLeaf> leaves;
    unsigned coded_splits{};
};
// For inter/IntraBC, after mode info. Width/height and visible extents in MI units.
// External edge spans contain effective neighboring TX widths/heights in pixels
// (block dimension for skipped inter); empty span means unavailable (64 pixels).
// CDF bank is tile-owned and persists across calls. No pixel reconstruction.
Av1VarTxResult read_av1_var_tx(Av1RangeDecoder&,Av1VarTxCdf&,unsigned width,unsigned height,
    unsigned visible_width,unsigned visible_height,unsigned tx_mode,bool lossless,bool skip,
    std::span<const unsigned> above={},std::span<const unsigned> left={});
}
