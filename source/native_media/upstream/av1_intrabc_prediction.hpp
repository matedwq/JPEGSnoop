#pragma once
#include "av1_raster_prediction.hpp"
namespace cpv {
// Input starts at the integer source origin. Half-sample phases require
// one additional column/row. Source and tightly packed output must not alias.
void av1_predict_intrabc_samples(unsigned depth,unsigned w,unsigned h,bool half_x,bool half_y,
    std::span<const std::uint16_t> source,std::size_t stride,std::span<std::uint16_t> dst);
struct Av1IntrabcPredictionParams {
    unsigned x{},y{},w{},h{};
    unsigned source_x{},source_y{};
    bool half_x{},half_y{};
};
// Resolve complete plane block (including shared subsampled 4x4 chroma).
Av1IntrabcPredictionParams av1_intrabc_prediction_params(const Av1Sequence&,const Av1LeafPrefix&,
    unsigned plane,unsigned tile_x0,unsigned tile_y0,unsigned tile_x1,unsigned tile_y1);
// Coordinates of the plane are in plane pixels. Every source cell must
// already be reconstructed. Destination is separate caller-owned scratch.
void av1_predict_decoded_intrabc(const Av1PredictionPlane&,const Av1Sequence&,
    const Av1LeafPrefix&,unsigned plane,std::span<std::uint16_t> dst);
}
