#pragma once
#include "av1_block_state.hpp"
#include "av1_first_tx_size.hpp"
#include "av1_intrabc.hpp"
#include "av1_var_tx.hpp"
namespace cpv {
struct Av1VideoFrame;
struct Av1NativeRaster;
struct Av1LeafPrefix {
    Av1PartitionLeaf geometry;
    Av1FirstBlock block;
    Av1IntraPrefix modes;
    Av1IntraTools tools;
    Av1PaletteMaps maps;
    Av1FirstTxSize tx;
    Av1Displacement displacement{},predictor{};
    Av1VarTxResult inter_tx; // authoritative luma TX map for IntraBC
    const Av1NativeRaster* reference{}; // borrowed until the current block has been reconstructed
    unsigned ref_id{};
    const Av1VideoFrame* overlap{};
    struct Warp {
        int x{},y{},a{},b{},c{},d{};
        int alpha{},beta{},gamma{},delta{};
        bool valid{},selected{};
    } warp,warp2;
    bool global_mv{},skip_mode{};
    const Av1NativeRaster* second{};
    Av1Displacement mv2{};
    int pair_weight{32},pair_wedge{-1};
    bool difference_mask{},invert_mask{};
    int blend_mode{-1},wedge{-1};
    std::array<unsigned char,2> interpolation{};
    bool smooth_y{},smooth_uv{}; // neighbor context before this leaf updates it
};
// Keyframe tile prefix orchestration. Not a complete decoder.
// A real residual reader must consume ALL remaining leaf syntax before returning.
// Active IntraBC prefix includes displacement and variable TX. The caller
// must supply a matching inter residual reader; no pixel reconstruction here.
class Av1TilePrefixReader {
    friend struct Av1SavedCdfs;
    struct Edge {
        unsigned end{},tx{},var_tx{},ny{},nu{};
        int mode{-1};
        std::array<std::uint16_t,8> y{},u{};
    };
    // Public palette routines accept unsigned spans; expand bounded edge records on demand.
    Av1VideoFrame* video_{};
    Av1RangeDecoder& d_;
    Av1Sequence s_;Av1FramePrefix f_;Av1FilterHeader h_;
    unsigned r0_,r1_,c0_,c1_,sb_,sr_{};
    Av1PartitionWalker walker_;
    Av1BlockState blocks_;
    Av1RestorationState restoration_;
    Av1IntraModeCdfs modes_;
    Av1IntraToolCdfs tools_;
    Av1PaletteMapCdfs maps_;
    Av1IntraTxCdfs tx_;
    Av1IntrabcCdf dv_;
    Av1VarTxCdf var_tx_;
    std::vector<Edge> above_,left_;
    // Chroma context is indexed in chroma MI units, not luma units.
    // Non-chroma leaves must not overwrite shared chroma context.
    std::vector<std::uint8_t> smooth_uv_above_,smooth_uv_left_;
    // Current SB row plus five prior MI rows. Only allocated when IntraBC is allowed.
    std::vector<Av1IntrabcNeighbor> mv_band_;
    Av1IntrabcNeighbor& mv_cell(unsigned row,unsigned col);
public:
    using ResidualReader=std::function<void(Av1RangeDecoder&,const Av1LeafPrefix&)>;
    using RestorationVisitor=std::function<void(unsigned,unsigned,std::span<const Av1RestorationUnit>)>;
    void segment_maps(std::span<unsigned char> now,std::span<const unsigned char> before){
        blocks_.segment_maps(now,before);
    }
    Av1TilePrefixReader(Av1RangeDecoder&,const Av1Sequence&,const Av1FramePrefix&,const Av1Quantization&,const Av1FilterHeader&,unsigned r0,unsigned r1,unsigned c0,unsigned c1);
    Av1TilePrefixReader(const Av1TilePrefixReader&)=delete;
    Av1TilePrefixReader& operator=(const Av1TilePrefixReader&)=delete;
    // Exactly one SB, in raster order. False only at tile geometry completion.
    // Does not call range finish: caller must qualify tile termination separately.
    bool next(const ResidualReader&,const RestorationVisitor& = {});
    [[nodiscard]] const Av1PartitionStats& stats()const noexcept{return walker_.stats();}
};
}
