#pragma once
#include "av1_intra_edges.hpp"
#include "av1_tile_residual.hpp"
#include <cstddef>
namespace cpv {
// Padded plane in pixels, with 4x4 reconstructed-cell readiness.
// Tile coordinates are exclusive at the right/bottom. The caller must
// supply normative partition extension permissions and smooth context.
// Optional saved top row is the complete plane row before in-loop filtering.
struct Av1PredictionPlane {
    std::span<const std::uint16_t> pixels;
    unsigned width{},height{};
    std::size_t stride{};
    std::span<const std::uint8_t> ready;
    unsigned tile_x0{},tile_y0{},tile_x1{},tile_y1{};
    std::span<const std::uint16_t> saved_top;
};
struct Av1RasterPredictionResult {
    Av1PreparedMode mode{};
    int angle{};
};
Av1RasterPredictionResult av1_predict_raster_intra(const Av1PredictionPlane& plane,
    unsigned depth,unsigned x,unsigned y,unsigned w,unsigned h,unsigned coded_mode,
    int delta,bool top_right,bool bottom_left,bool filter,bool smooth,
    std::span<std::uint16_t> dst);
// Metadata adapter for ordinary decoded TX. CfL with zero alpha uses DC.
// Filter Intra uses coded mode 13 for luma only. Palette, active CfL and
// IntraBC must use their own kernels.
struct Av1RasterIntraParams {
    unsigned coded_mode{};
    int delta{};
    bool top_right{},bottom_left{},filter{},smooth{};
};
Av1RasterIntraParams av1_raster_intra_params(const Av1Sequence&,const Av1LeafPrefix&,const Av1ResidualTx&);
Av1RasterPredictionResult av1_predict_decoded_intra(const Av1PredictionPlane&,
    const Av1Sequence&,const Av1LeafPrefix&,const Av1ResidualTx&,std::span<std::uint16_t> dst);
}
