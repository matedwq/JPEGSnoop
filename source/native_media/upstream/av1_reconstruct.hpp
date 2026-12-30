#pragma once
#include "av1_raster_prediction.hpp"
#include "av1_dequant.hpp"
namespace cpv {
// Add signed inverse TX to prediction with normative pixel clipping.
// Exact in-place prediction/output alias is allowed.
void av1_reconstruct_samples(unsigned depth,std::span<const std::uint16_t> pred,
    std::span<const std::int32_t> residual,std::span<std::uint16_t> dst);
// Tile-private, pre-loop-filter raster. Absolute plane coordinates, padded
// storage, 4x4 readiness. No external pixel source or production dispatch.
class Av1TileReconstruction {
    struct Plane {
        unsigned w{},h{},x0{},y0{},x1{},y1{};
        std::vector<std::uint16_t> pixels;
        std::vector<std::uint8_t> ready;
        std::vector<std::uint16_t> intrabc;
        unsigned ix{},iy{},iw{},ih{};
    };
    Av1Sequence s_;Av1FramePrefix f_;Av1Quantization q_;
    std::array<Plane,3> planes_;
    std::vector<Av1ResidualTx> plan_;
    unsigned row_{~0u},col_{~0u};std::size_t next_{};
    bool failed_{},finished_{};
    void begin(const Av1LeafPrefix&);
public:
    Av1TileReconstruction(const Av1Sequence&,const Av1FramePrefix&,const Av1Quantization&,
                          unsigned r0,unsigned r1,unsigned c0,unsigned c1);
    Av1TileReconstruction(const Av1TileReconstruction&)=delete;
    Av1TileReconstruction& operator=(const Av1TileReconstruction&)=delete;
    void write(const Av1LeafPrefix&,const Av1ResidualUnit&);
    void finish();
    bool finish_prefix();
    [[nodiscard]] bool finished()const noexcept{return finished_&&!failed_;}
    [[nodiscard]] Av1PredictionPlane plane(unsigned p) const;
};
}
