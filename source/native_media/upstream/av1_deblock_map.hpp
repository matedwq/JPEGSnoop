#pragma once
#include "av1_deblock.hpp"
#include "av1_tile_residual.hpp"
namespace cpv {
// Independent keyframes only. Order: Y vertical, Y horizontal, U, V.
// Delta LF is applied before segment delta, with clipping at both steps.
std::array<unsigned,4> av1_deblock_levels(const Av1Sequence&,const Av1FramePrefix&,
    const Av1Quantization&,const Av1FilterHeader&,const Av1FirstBlock&);
struct Av1DeblockBoundary {
    unsigned plane{},x{},y{},width{},level{};
    Av1DeblockEdge edge{};
};
// Frame-wide 4x4 TX ownership. Tiles supply native decoded TX in any tile
// order; no filtering here. All cells must be present before edge enumeration.
class Av1DeblockMap {
    struct Cell {unsigned origin_x{},origin_y{},w{},h{};unsigned lv{},lh{};bool skipped_inter{};unsigned block_x{},block_y{};};
    struct Plane {unsigned w{},h{};std::vector<Cell> cells;};
    Av1Sequence s_;Av1FramePrefix f_;Av1Quantization q_;Av1FilterHeader h_;
    std::array<Plane,3> planes_;
    bool finished_{};
public:
    Av1DeblockMap(const Av1Sequence&,const Av1FramePrefix&,const Av1Quantization&,const Av1FilterHeader&);
    void add(const Av1LeafPrefix&,const Av1ResidualTx&);
    std::vector<Av1DeblockBoundary> finish();
};
}
