#pragma once
#include "av1_tile_prefix.hpp"
#include "av1_coeff_signs.hpp"
namespace cpv {
// All locations and extents are in 4x4 samples of the indicated plane.
struct Av1ResidualTx {
    unsigned plane{},row{},col{},size{},visible_width{},visible_height{};
    unsigned block_width{},block_height{}; // complete plane block, in pixels
};
// Keep the bounded transform scratch per tile, not per leaf.
void av1_residual_plan_into(std::vector<Av1ResidualTx>&,const Av1Sequence&,const Av1FramePrefix&,const Av1LeafPrefix&);
std::vector<Av1ResidualTx> av1_residual_plan(const Av1Sequence&,const Av1FramePrefix&,const Av1LeafPrefix&);
// Nominal extension permissions for an ordinary intra prediction TX.
// The raster layer separately checks tile boundaries and readiness.
struct Av1TransformEdges {bool top_right{},bottom_left{};};
Av1TransformEdges av1_transform_edges(const Av1Sequence&,const Av1LeafPrefix&,const Av1ResidualTx&);
unsigned av1_residual_qindex(const Av1Quantization&,const Av1FirstBlock&,bool ignore_delta);
struct Av1ResidualUnit {
    Av1ResidualTx geometry;
    Av1SignedCoefficients coeff;
    bool skipped{};
};
class Av1ResidualState {
    friend struct Av1SavedCdfs;
    struct Plane {
        unsigned row0{},col0{},row1{},col1{},sb_height{},sb_row{};
        std::vector<Av1CoeffNeighbor> above,left;
    };
    Av1Sequence s_;Av1FramePrefix f_;Av1Quantization q_;Av1FilterHeader h_;
    unsigned r0_,r1_,c0_,c1_,sb_,next_r_,next_c_,sr_{},sc_{};
    bool active_{},failed_{};
    std::array<Plane,3> planes_;
    Av1ResidualCdfs bank_;
    std::vector<Av1ResidualTx> plan_;
    std::vector<int> types_;
public:
    using Visitor=std::function<void(const Av1LeafPrefix&,const Av1ResidualUnit&)>;
    Av1ResidualState(const Av1Sequence&,const Av1FramePrefix&,const Av1Quantization&,const Av1FilterHeader&,unsigned r0,unsigned r1,unsigned c0,unsigned c1);
    void begin_sb(unsigned row,unsigned col);
    // Leaves must be supplied in partition order by the tile prefix reader.
    void read(Av1RangeDecoder&,const Av1LeafPrefix&,const Visitor&);
};
// Same range decoder for partition, leaf prefix and residual. No reconstruction
// or tile termination claim. IntraBC syntax and residuals are supported.
class Av1TileResidualReader {
    friend struct Av1SavedCdfs;
    Av1TilePrefixReader prefix_;
    Av1ResidualState residual_;
public:
    void segment_maps(std::span<unsigned char> now,std::span<const unsigned char> before){
        prefix_.segment_maps(now,before);
    }
    Av1TileResidualReader(Av1RangeDecoder&,const Av1Sequence&,const Av1FramePrefix&,const Av1Quantization&,const Av1FilterHeader&,unsigned r0,unsigned r1,unsigned c0,unsigned c1);
    bool next(const Av1ResidualState::Visitor&,const Av1TilePrefixReader::RestorationVisitor& = {});
    const Av1PartitionStats& stats()const noexcept{return prefix_.stats();}
};
} // namespace cpv
